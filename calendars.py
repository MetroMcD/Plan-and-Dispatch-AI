# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Persönliche Kalender: Zugriffsarten (Admin), Verbinden (Mitarbeiter), Abruf im Hintergrund,
Anzeige und Verknüpfung mit Aufgaben. Quellen: calendar_sources.py, Rechnung: db.calendar_*.

Arten: m365_app (zentral, vom Admin je Mitarbeiter) · m365_user (Mitarbeiter verbindet selbst) ·
google (private iCal-Adresse). Alle anfangs aus; abgeschaltete Arten verlieren Zugang und Termine."""
import hmac
import logging
import secrets
import threading
import time
from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, jsonify, redirect, request, session

import account
import auth
import calendar_sources as src
import db
import twofa
from auth import admin_required, login_required

calendars_bp = Blueprint('calendars', __name__)
log = logging.getLogger(__name__)

INTERVAL = 15 * 60
PAST_DAYS, FUTURE_DAYS = 7, 60
TYPES = {'m365_app': 'calendar_m365_app', 'm365_user': 'calendar_m365_user', 'google': 'calendar_google'}
_ALLOW = {'m365_app': 'central', 'm365_user': 'self_ok', 'google': 'google_ok'}
_sync_lock = threading.Lock()
_enforce_lock = threading.Lock()   # sonst legen zwei Läufe dieselbe zentrale Verbindung doppelt an


def _error(message, status=400, **extra):
    return jsonify({'error': message, **extra}), status


def _body():
    return request.get_json(silent=True) or {}


def _enabled(kind, settings=None):
    return (settings or db.get_settings()).get(TYPES[kind]) == '1'


def _m365_ready(cfg):
    return all(cfg[k] for k in ('tenant', 'client_id', 'client_secret'))


def _allowed(kind, role, settings=None, access=None):
    access = access if access is not None else db.calendar_access()
    return _enabled(kind, settings) and bool(access.get(role, db.CALENDAR_ACCESS_DEFAULT)[_ALLOW[kind]])


# ── Regeln durchsetzen und abrufen ───────────────────────────────────────────

def enforce():
    """Verbindungen an die Vorgaben angleichen: Nicht mehr Erlaubtes samt Terminen löschen,
    zentrale Verbindungen für freigegebene Mitarbeiter mit E-Mail anlegen."""
    with _enforce_lock:
        _enforce()
    db.rebuild_calendar_loss()


def _enforce():
    settings, access, emps = db.get_settings(), db.calendar_access(), db.get_employees()
    central = set()
    for c in db.calendar_connections():
        role = c['role']
        if c['user_id']:
            user = db.get_user(c['user_id']) or {}
            now = user.get('employee_role') or ''
            if now and now != role and now in emps:
                db.move_calendar_connection(c['id'], now)
                role = now
            elif now != role:
                role = ''
        keep = bool(role) and role in emps and _allowed(c['kind'], role, settings, access)
        if keep and c['kind'] == 'm365_app':
            keep = c['account'] == (emps[role].get('email') or '').strip()
            if keep:
                central.add(role)
        if not keep:
            db.delete_calendar_connection(c['id'])
    for role, emp in emps.items():
        mail = (emp.get('email') or '').strip()
        if role != 'inbox' and mail and role not in central and _allowed('m365_app', role, settings, access):
            db.add_calendar_connection('', role, 'm365_app', mail, '')


def _window():
    today = date.today()
    return today - timedelta(days=PAST_DAYS), today + timedelta(days=FUTURE_DAYS)


def _fetch(conn, app_secret, cfg, tokens):
    first, last = _window()
    secret = twofa.decrypt(app_secret, conn['secret'])
    if conn['kind'] != 'm365_app' and not secret:
        raise src.SourceError('Zugangsdaten nicht lesbar. Bitte neu verbinden.', reauth=True)
    if conn['kind'] == 'google':
        return src.google_events(secret, first, last)
    if not _m365_ready(cfg):
        raise src.SourceError('Die Microsoft-365-Verbindung ist nicht eingerichtet '
                              '(Admin → Benutzer → E-Mail).')
    if conn['kind'] == 'm365_app':
        if 'app' not in tokens:
            tokens['app'] = src.app_token(cfg)
        return src.graph_events(tokens['app'], conn['account'], first, last)
    token, new = src.user_token(cfg, secret)
    if new != secret:   # Microsoft tauscht das Token aus; das alte verfällt
        db.set_calendar_secret(conn['id'], twofa.encrypt(app_secret, new))
    return src.graph_events(token, '', first, last)


def sync_one(conn, app_secret, cfg, tokens=None):
    """Einen Kalender abrufen. Bei Fehlern bleibt der letzte Stand stehen. '' oder Fehlertext."""
    try:
        events = _fetch(conn, app_secret, cfg, tokens if tokens is not None else {})
    except src.SourceError as e:
        db.calendar_sync_failed(conn['id'], str(e), e.reauth)
        return str(e)
    except Exception as e:   # unerwartete Antwort — eine Quelle darf die übrigen nicht stoppen
        log.exception('Kalenderabruf %s', conn['id'])
        db.calendar_sync_failed(conn['id'], f'Unerwarteter Fehler ({type(e).__name__}).', False)
        return 'error'
    db.store_calendar_events(conn['id'], conn['role'], events)
    return ''


def sync_all(app_secret, cfg):
    with _sync_lock:
        enforce()
        tokens = {}
        for conn in db.calendar_connections(with_secret=True):
            if not (conn['reauth'] and conn['kind'] == 'm365_user'):   # abgelaufen bis zum Neuverbinden
                sync_one(conn, app_secret, cfg, tokens)
        db.rebuild_calendar_loss()


def _run_sync(app):
    with app.app_context():
        try:
            sync_all(app.config['SECRET_KEY'], account.m365_config())
        except Exception as e:
            log.warning('Kalenderabruf: %s: %s', type(e).__name__, e)


def _sync_soon():
    account._in_background(_run_sync, current_app._get_current_object())


_started = False


def start_poller(app):
    global _started
    if _started:
        return
    _started = True

    def loop():
        last = 0.0
        while True:
            time.sleep(30)
            try:
                if app.config.get('TESTING') or (last and time.monotonic() - last < INTERVAL):
                    continue
                if any(_enabled(k) for k in TYPES):
                    last = time.monotonic()
                    _run_sync(app)
            except Exception as e:   # z. B. Wartungsmodus während einer Rücksicherung
                log.warning('Kalenderabruf: %s: %s', type(e).__name__, e)

    threading.Thread(target=loop, daemon=True, name='calendar-poller').start()


# ── Eigene Verbindung ────────────────────────────────────────────────────────

def _own_role():
    return (auth.current_user() or {}).get('employee_role') or ''


def _connect(kind, acc, secret):
    """Neue eigene Verbindung, sofort abgerufen; sie ersetzt die bisherige derselben Art. Ein
    Google-Link, der nicht funktioniert, wird verworfen und lässt die bisherige stehen."""
    role, uid = _own_role(), session['user_id']
    old = [c['id'] for c in db.calendar_connections() if c['user_id'] == uid and c['kind'] == kind]
    app_secret = current_app.config['SECRET_KEY']
    cid = db.add_calendar_connection(uid, role, kind, acc, twofa.encrypt(app_secret, secret))
    conn = next(c for c in db.calendar_connections(with_secret=True) if c['id'] == cid)
    error = sync_one(conn, app_secret, account.m365_config())
    for dead in [cid] if error and kind == 'google' else old:
        db.delete_calendar_connection(dead)
    db.rebuild_calendar_loss()
    return error


def _redirect_uri():
    return account.public_url() + '/calendar/microsoft/callback'


def _self_ready():
    """Microsoft leitet nur auf https (oder localhost) zurück."""
    url = account.public_url()
    return (_m365_ready(account.m365_config())
            and (url.startswith('https://') or url.startswith('http://localhost')))


@calendars_bp.get('/api/me/calendar')
@login_required
def my_calendar():
    role = _own_role()
    conns = [c for c in db.calendar_connections() if role and c['role'] == role]
    return jsonify({
        'role': role,
        'microsoft': bool(role) and _allowed('m365_user', role) and _self_ready(),
        'google': bool(role) and _allowed('google', role),
        'connections': [{k: c[k] for k in ('id', 'kind', 'account', 'last_ok_at', 'last_error', 'reauth')}
                        for c in conns if not c['user_id'] or c['user_id'] == session['user_id']]})


@calendars_bp.post('/api/me/calendar/google')
@login_required
def connect_google():
    if not _own_role() or not _allowed('google', _own_role()):
        return _error('Diese Kalenderart ist nicht freigegeben.', 409)
    url = str(_body().get('url') or '').strip()
    try:
        acc = src.google_account(url)
    except src.SourceError as e:
        return _error(str(e))
    error = _connect('google', acc, url)
    if error:
        return _error(error)
    return jsonify({'ok': True})


@calendars_bp.post('/api/me/calendar/microsoft')
@login_required
def connect_microsoft():
    if not _own_role() or not _allowed('m365_user', _own_role()) or not _self_ready():
        return _error('Diese Kalenderart ist nicht freigegeben.', 409)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    session['ms_oauth'] = [state, twofa.encrypt(current_app.config['SECRET_KEY'], verifier)]
    return jsonify({'url': src.login_url(account.m365_config(), _redirect_uri(), state, verifier)})


@calendars_bp.get('/calendar/microsoft/callback')
@login_required
def microsoft_callback():
    state, verifier = session.pop('ms_oauth', None) or ('', '')
    code = request.args.get('code') or ''
    if not state or not hmac.compare_digest(
            state.encode(), (request.args.get('state') or '').encode()) or not code:
        return redirect('/?calendar=error')
    if not _own_role() or not _allowed('m365_user', _own_role()):
        return redirect('/?calendar=error')
    try:
        refresh, acc = src.redeem_code(account.m365_config(), code, _redirect_uri(),
                                       twofa.decrypt(current_app.config['SECRET_KEY'], verifier))
    except src.SourceError as e:
        log.warning('Kalender verbinden: %s', e)
        return redirect('/?calendar=error')
    error = _connect('m365_user', acc, refresh)
    return redirect('/?calendar=' + ('error' if error else 'ok'))


@calendars_bp.delete('/api/me/calendar/<int:conn_id>')
@login_required
def disconnect(conn_id):
    conn = next((c for c in db.calendar_connections() if c['id'] == conn_id), None)
    if not conn or conn['user_id'] != session['user_id']:
        return _error('Nicht gefunden', 404)
    db.delete_calendar_connection(conn_id)
    db.rebuild_calendar_loss()
    return jsonify({'ok': True})


# ── Anzeige und Verknüpfung ──────────────────────────────────────────────────

def _access_to(role):
    """(sichtbar, darf Betreff sehen und verknüpfen, ist die Person selbst)"""
    import routes   # routes importiert admin/ingest — erst zur Laufzeit
    vis = routes._visible_roles()
    if not role or role == 'inbox' or (vis is not None and role not in vis):
        return False, False, False
    own = role == _own_role()
    return True, own or auth.can_plan(auth.current_user()), own


def hours_of(e):
    return (datetime.fromisoformat(e['end']) - datetime.fromisoformat(e['start'])).total_seconds() / 3600


def _freq(days):
    """Rhythmus einer Kalenderserie aus dem üblichen Abstand ihrer Termine; '' = öfter als
    wöchentlich oder zu wenige Termine."""
    tage = sorted(date.fromisoformat(d) for d in days)
    gaps = sorted((b - a).days for a, b in zip(tage, tage[1:]))
    gap = gaps[len(gaps) // 2] if gaps else 0
    return '' if gap < 5 else 'weekly' if gap < 11 else 'biweekly' if gap < 21 else 'monthly'


@calendars_bp.get('/api/calendar-events')
@login_required
def list_events():
    role = str(request.args.get('role') or '').strip()
    visible, details, own = _access_to(role)
    if not visible:
        return _error('Nicht gefunden', 404)
    first, last = (d.isoformat() for d in _window())
    frm = str(request.args.get('from') or first)[:10]
    to = str(request.args.get('to') or last)[:10]
    events = db.calendar_events(role)
    series = {}
    today = date.today().isoformat()
    for e in events:
        if e['series'] and e['start'][:10] >= today and not e['all_day']:
            s = series.setdefault(e['series'], {'hours': 0.0, 'last': '', 'days': set()})
            s['days'].add(e['start'][:10])
            s['hours'] += hours_of(e)
            s['last'] = max(s['last'], e['start'][:10])
    items = []
    for e in events:
        if e['start'][:10] > to or e['end'] <= frm or (e['status'] == 'free' and not details):
            continue
        item = {'start': e['start'], 'end': e['end'], 'all_day': bool(e['all_day']), 'subject': '',
                'status': e['status'] if details else 'busy',   # Kollegen: nur „Belegt“
                'private': details and bool(e['private']), 'manage': False}
        if details and (own or not e['private']):
            s = series.get(e['series'], {})
            item.update(subject=e['subject'], manage=True, uid=e['uid'], series=bool(e['series']),
                        hours=round(hours_of(e), 2), series_hours=round(s.get('hours', 0), 2),
                        series_last=s.get('last', ''), series_freq=_freq(s.get('days', ())),
                        task_id=e['task_id'], task_title=e['task_title'],
                        own=bool(e['own']))
        items.append(item)
    conns = [c for c in db.calendar_connections() if c['role'] == role]
    return jsonify({'items': items, 'stale': bool(conns) and any(c['last_error'] for c in conns),
                    'as_of': min((c['last_ok_at'] for c in conns if c['last_ok_at']), default='')})


@calendars_bp.post('/api/calendar-links')
@login_required
def link_event():
    """{role, uid, series, task_id}: Termin (oder die ganze Serie) zählt nur noch über die
    Aufgabe. task_id '' löst die Verknüpfung."""
    import routes
    body = _body()
    role = str(body.get('role') or '')
    visible, details, own = _access_to(role)
    event = next((e for e in db.calendar_events(role) if e['uid'] == str(body.get('uid') or '')), None) \
        if visible and details else None
    if not event or (event['private'] and not own):
        return _error('Termin nicht gefunden', 404)
    task_id = str(body.get('task_id') or '')
    if task_id:
        task, err = routes._task_or_404(task_id)
        if err:
            return err
        if task.get('role') != role:
            return _error('Die Aufgabe gehört einem anderen Mitarbeiter.')
    db.set_calendar_link(role, event['uid'], event['series'],
                         task_id, bool(body.get('series')) and bool(event['series']))
    db.rebuild_calendar_loss()
    return jsonify({'ok': True, 'calendar_loss': db.get_employees().get(role, {}).get('calendar_loss', {})})


# ── Admin ────────────────────────────────────────────────────────────────────

@calendars_bp.get('/api/admin/calendars')
@admin_required
def admin_get():
    s, access = db.get_settings(), db.calendar_access()
    conns = {}
    for c in db.calendar_connections():
        conns.setdefault(c['role'], []).append(
            {k: c[k] for k in ('id', 'kind', 'account', 'last_ok_at', 'last_error', 'reauth')})
    return jsonify({
        'types': {k: _enabled(k, s) for k in TYPES},
        'planning': s.get('calendar_planning') == '1', 'mode': s.get('calendar_mode') or 'buffer',
        'm365_ready': _m365_ready(account.m365_config()), 'self_ready': _self_ready(),
        'redirect_uri': _redirect_uri() if account.public_url() else '',
        'employees': [{'role': r, 'name': e.get('name') or r, 'email': e.get('email') or '',
                       **access.get(r, db.CALENDAR_ACCESS_DEFAULT), 'connections': conns.get(r, [])}
                      for r, e in db.get_employees().items() if r != 'inbox']})


@calendars_bp.put('/api/admin/calendars')
@admin_required
def admin_put():
    body = _body()
    updates = {TYPES[k]: '1' if v else '0' for k, v in (body.get('types') or {}).items() if k in TYPES}
    if 'planning' in body:
        updates['calendar_planning'] = '1' if body['planning'] else '0'
    if 'mode' in body:
        if body['mode'] not in db.CALENDAR_MODES:
            return _error('Unbekannte Puffer-Regel.')
        updates['calendar_mode'] = body['mode']
    emps = db.get_employees()
    for role, a in (body.get('access') or {}).items():
        if role not in emps or not isinstance(a, dict) or a.get('mode', '') not in ('', *db.CALENDAR_MODES):
            return _error('Ungültige Angaben zum Mitarbeiter.')
    if updates:
        db.set_settings(updates)
    for role, a in (body.get('access') or {}).items():
        db.set_calendar_access(role, a)
    enforce()   # ein laufender Abruf schreibt Gelöschtes nicht zurück (db.store_calendar_events)
    if any(_enabled(k) for k in TYPES):
        _sync_soon()
    return admin_get()


@calendars_bp.post('/api/admin/calendars/sync')
@admin_required
def admin_sync():
    _run_sync(current_app._get_current_object())
    return admin_get()


@calendars_bp.delete('/api/admin/calendars/<int:conn_id>')
@admin_required
def admin_disconnect(conn_id):
    """Trennen. Zentrale Verbindungen legt enforce() neu an — dort das Häkchen entfernen."""
    db.delete_calendar_connection(conn_id)
    db.rebuild_calendar_loss()
    return admin_get()


@calendars_bp.get('/api/admin/calendars/preview')
@admin_required
def admin_preview():
    """Planbare Stunden der nächsten 4 Wochen je Puffer-Regel, ohne etwas zu ändern."""
    today = date.today()
    return jsonify({'items': db.calendar_preview(today, today + timedelta(days=27))})
