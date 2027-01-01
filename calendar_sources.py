# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Persönliche Kalender lesen: Microsoft 365 (Graph) und Google (private iCal-Adresse).

Flask- und db-frei. Jede Quelle liefert dieselbe Form, Zeiten in Ortszeit des Servers:
{uid, series, start, end, all_day, status, subject, private, own}
  start/end  'YYYY-MM-DDTHH:MM' (ganztägig: 00:00 bis 00:00 des Folgetags)
  status     busy | oof | tentative | elsewhere | free
  own        1 = vom Dispatcher exportiert (Kategorie bzw. UID)
Inhalt, Ort und Teilnehmer werden nie übernommen.
"""
import base64
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, unquote, urlencode, urlsplit

import requests

import mailer
from calendar_feed import EXPORT_CATEGORY

AUTHORITY = 'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/'
GRAPH = 'https://graph.microsoft.com/v1.0/'
USER_SCOPE = 'openid email profile offline_access https://graph.microsoft.com/Calendars.Read'
TIMEOUT = 20
MAX_ICS_BYTES = 10 * 1024 * 1024
MAX_PAGES = 20
SUBJECT_MAX = 200
_SHOW_AS = {'busy': 'busy', 'oof': 'oof', 'tentative': 'tentative',
            'workingElsewhere': 'elsewhere', 'free': 'free'}
_UID_OWN = ('@plananddispatch-export', '@plananddispatch')
_TOO_FREQUENT = ('SECONDLY', 'MINUTELY', 'HOURLY')


class SourceError(Exception):
    """Klartext für die Oberfläche. reauth=True: Der Mitarbeiter muss neu verbinden."""

    def __init__(self, message, reauth=False):
        super().__init__(message)
        self.reauth = reauth


def _local(dt):
    """datetime mit Zeitzone → Ortszeit ohne Zeitzone (ohne Zeitzone: schon Ortszeit)."""
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def _iso(dt):
    return dt.strftime('%Y-%m-%dT%H:%M')


# ── Microsoft 365 ────────────────────────────────────────────────────────────

def _token_request(cfg, data):
    if not mailer.TENANT_RE.match(cfg.get('tenant') or ''):
        raise SourceError('Ungültige Mandanten-ID.')
    try:
        r = requests.post(AUTHORITY.format(tenant=cfg['tenant']) + 'token', data={
            'client_id': cfg['client_id'], 'client_secret': cfg['client_secret'], **data},
            timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException as e:
        raise SourceError(f'Microsoft nicht erreichbar ({type(e).__name__}).') from e
    if r.status_code != 200:
        detail = mailer._detail(r)
        raise SourceError(f'Anmeldung bei Microsoft fehlgeschlagen — {detail}',
                          reauth='invalid_grant' in r.text)
    return r.json()


def app_token(cfg):
    return _token_request(cfg, {'grant_type': 'client_credentials',
                                'scope': 'https://graph.microsoft.com/.default'})['access_token']


def login_url(cfg, redirect_uri, state, verifier):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    return AUTHORITY.format(tenant=quote(cfg['tenant'], safe='')) + 'authorize?' + urlencode({
        'client_id': cfg['client_id'], 'response_type': 'code', 'redirect_uri': redirect_uri,
        'scope': USER_SCOPE, 'state': state, 'code_challenge': challenge,
        'code_challenge_method': 'S256', 'prompt': 'select_account'})


def _account(id_token):
    """Anzeigename des Kontos aus dem ID-Token (direkt von Microsoft über TLS geholt)."""
    try:
        part = id_token.split('.')[1]
        data = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
        return str(data.get('preferred_username') or data.get('email') or '')[:200]
    except (AttributeError, IndexError, ValueError):
        return ''


def redeem_code(cfg, code, redirect_uri, verifier):
    """(refresh_token, konto)"""
    data = _token_request(cfg, {'grant_type': 'authorization_code', 'code': code,
                                'redirect_uri': redirect_uri, 'code_verifier': verifier,
                                'scope': USER_SCOPE})
    if not data.get('refresh_token'):
        raise SourceError('Microsoft hat keinen dauerhaften Zugriff erteilt.')
    return data['refresh_token'], _account(data.get('id_token'))


def user_token(cfg, refresh_token):
    """(access_token, neuer refresh_token)"""
    data = _token_request(cfg, {'grant_type': 'refresh_token', 'refresh_token': refresh_token,
                                'scope': USER_SCOPE})
    return data['access_token'], data.get('refresh_token') or refresh_token


def _graph_event(e):
    if e.get('isCancelled') or (e.get('responseStatus') or {}).get('response') == 'declined':
        return None
    all_day = bool(e.get('isAllDay'))
    start, end = (datetime.fromisoformat(e[k]['dateTime'][:19]) for k in ('start', 'end'))
    if all_day:   # ganztägig ist ein Datum, keine Uhrzeit — nie umrechnen
        start, end = (datetime.combine(d.date(), datetime.min.time()) for d in (start, end))
    else:         # angefordert in UTC (Prefer-Kopf)
        start, end = (_local(d.replace(tzinfo=timezone.utc)) for d in (start, end))
    return {'uid': str(e.get('iCalUId') or e['id']), 'series': str(e.get('seriesMasterId') or ''),
            'start': _iso(start), 'end': _iso(end), 'all_day': int(all_day),
            'status': _SHOW_AS.get(e.get('showAs'), 'busy'),
            'subject': str(e.get('subject') or '').strip()[:SUBJECT_MAX],
            'private': int(e.get('sensitivity') in ('private', 'confidential', 'personal')),
            'own': int(EXPORT_CATEGORY in (e.get('categories') or []))}


def graph_events(token, mailbox, first, last):
    """Termine von first bis last (date, einschließlich). mailbox '' = eigenes Postfach."""
    who = f'users/{quote(mailbox, safe="@")}' if mailbox else 'me'
    frm, to = (datetime.combine(d, datetime.min.time()).astimezone(timezone.utc)
               .strftime('%Y-%m-%dT%H:%M:%SZ') for d in (first, last + timedelta(days=1)))
    url = f'{GRAPH}{who}/calendarView?' + urlencode({
        'startDateTime': frm, 'endDateTime': to, '$top': 200,
        '$select': 'id,iCalUId,seriesMasterId,subject,start,end,isAllDay,showAs,sensitivity,'
                   'isCancelled,responseStatus,categories'})
    out = []
    for _ in range(MAX_PAGES):
        try:
            r = requests.get(url, headers={'Authorization': f'Bearer {token}',
                                           'Prefer': 'outlook.timezone="UTC"'},
                             timeout=TIMEOUT, allow_redirects=False)
        except requests.RequestException as e:
            raise SourceError(f'Microsoft nicht erreichbar ({type(e).__name__}).') from e
        if r.status_code in (403, 404):
            raise SourceError(f'Kein Zugriff auf den Kalender {mailbox} — {mailer._detail(r)}'.replace('  ', ' '))
        if r.status_code != 200:
            raise SourceError(f'Kalender nicht lesbar — {mailer._detail(r)}')
        data = r.json()
        out += [x for x in map(_graph_event, data.get('value') or []) if x]
        url = data.get('@odata.nextLink') or ''
        if not url:
            return out
        if not url.startswith('https://graph.microsoft.com/'):
            raise SourceError('Unerwartete Antwort von Microsoft.')
    raise SourceError('Zu viele Termine im Zeitraum.')


# ── Google (private iCal-Adresse) ────────────────────────────────────────────

_GOOGLE_PATH = re.compile(r'^/calendar/ical/([^/]+)/(?:public|private-[A-Za-z0-9]+)/(?:basic|full)\.ics$')


def google_account(url):
    """Kalender-ID einer gültigen Adresse. Nur calendar.google.com: Der Server ruft die Adresse
    selbst ab, eine beliebige wäre ein Weg ins interne Netz."""
    try:
        u = urlsplit(str(url or '').strip())
        port = u.port
    except ValueError:
        u, port = None, None
    m = _GOOGLE_PATH.match(u.path) if u else None
    if (not m or u.scheme != 'https' or u.hostname != 'calendar.google.com' or port
            or u.username or u.password or u.query or u.fragment):
        raise SourceError('Bitte die „Privatadresse im iCal-Format“ aus den Google-Kalender-'
                          'Einstellungen einfügen (https://calendar.google.com/calendar/ical/…).')
    return unquote(m.group(1))[:200]


def google_events(url, first, last):
    account = google_account(url)
    deadline = time.monotonic() + 45
    try:
        with requests.get(url, timeout=TIMEOUT, allow_redirects=False, stream=True) as r:
            if r.status_code != 200:
                raise SourceError('Google liefert den Kalender nicht. Adresse prüfen oder neu '
                                  f'erzeugen (HTTP {r.status_code}).', reauth=r.status_code in (401, 403, 404))
            raw = b''
            for chunk in r.iter_content(65536):
                raw += chunk
                if len(raw) > MAX_ICS_BYTES or time.monotonic() > deadline:
                    raise SourceError('Der Kalender ist zu groß.')
    except requests.RequestException as e:
        # Fehlertext der Bibliothek enthält die geheime Adresse — nie weiterreichen
        raise SourceError(f'Google nicht erreichbar ({type(e).__name__}).') from None
    return parse_ics(raw, first, last, account)


def _declined(event, account):
    attendees = event.get('ATTENDEE') or []
    for a in attendees if isinstance(attendees, list) else [attendees]:
        if (str(a).lower().replace('mailto:', '') == account.lower()
                and str(a.params.get('PARTSTAT', '')).upper() == 'DECLINED'):
            return True
    return False


def parse_ics(raw, first, last, account=''):
    """Serien werden aufgelöst (Ausnahmen, verschobene und gelöschte Termine inbegriffen)."""
    import icalendar
    import recurring_ical_events
    try:
        cal = icalendar.Calendar.from_ical(raw)
        for e in list(cal.subcomponents):
            rules = e.get('RRULE') or []
            for rule in rules if isinstance(rules, list) else [rules]:
                if any(str(f).upper() in _TOO_FREQUENT for f in rule.get('FREQ', [])):
                    cal.subcomponents.remove(e)   # würde Millionen Termine erzeugen
                    break
        found = recurring_ical_events.of(cal, skip_bad_series=True).between(
            first, last + timedelta(days=1))
    except Exception as e:
        raise SourceError(f'Der Kalender ist nicht lesbar ({type(e).__name__}).') from e
    out = []
    for e in found:
        state = str(e.get('STATUS') or '').upper()
        if state == 'CANCELLED' or 'DTSTART' not in e or _declined(e, account):
            continue
        start, end = e.start, e.end
        all_day = isinstance(start, date) and not isinstance(start, datetime)
        if all_day:
            start, end = (datetime.combine(d, datetime.min.time()) for d in (start, end))
        else:
            start, end = _local(start), _local(end)
        uid = str(e.get('UID') or '')
        rec = e.get('RECURRENCE-ID')
        rid = rec.dt.isoformat() if rec is not None else ''
        is_free = str(e.get('TRANSP') or '').upper() == 'TRANSPARENT'
        cats = e.get('CATEGORIES') or []
        names = [str(x) for c in (cats if isinstance(cats, list) else [cats])
                 for x in getattr(c, 'cats', [])]
        out.append({'uid': f'{uid}|{rid}' if rid else uid, 'series': uid if rid else '',
                    'start': _iso(start), 'end': _iso(end), 'all_day': int(all_day),
                    'status': 'free' if is_free else 'tentative' if state == 'TENTATIVE' else 'busy',
                    'subject': str(e.get('SUMMARY') or '').strip()[:SUBJECT_MAX],
                    'private': int(str(e.get('CLASS') or '').upper() in ('PRIVATE', 'CONFIDENTIAL')),
                    'own': int(uid.endswith(_UID_OWN) or EXPORT_CATEGORY in names)})
    return out
