# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""KI-Wochenbriefing: Erzeugung im Hintergrund, Automatik je Benutzer, Rückfrage bei Nichtnutzung.

Tabelle `briefings` (db.py): je Benutzer die letzten 10, höchstens 90 Tage.
Einstellungen je Benutzer in `user_settings` (bewusst NICHT in config.USER_SETTING_KEYS — der
Benutzer darf sie nur über die Regeln hier ändern):
  briefing_mode          manual | auto. Auf `auto` stellt nur ein Admin.
  briefing_days          Wochentage der Automatik, kommagetrennt (1 = Montag … 5 = Freitag)
  briefing_unused_since  Datum des ersten automatischen Briefings seit der letzten Nutzung;
                         leer = es gibt nichts Ungenutztes. Nach UNUSED_DAYS fragt die Glocke nach.

Session-frei: läuft auch im Agent-Thread. Der Agent „briefing" steht in agents.AGENTS."""
import json
import re
import threading
from datetime import date, datetime, timedelta

import ai_classifier
import db

DAYS = (1, 2, 3, 4, 5)
UNUSED_DAYS = 28
NOTICE_READY, NOTICE_UNUSED = 'briefing', 'briefing_unused'

_HHMM = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
_start_lock = threading.Lock()


class BriefingError(ValueError):
    pass


# ── Einstellungen je Benutzer ────────────────────────────────────────────────

def _parse_days(raw):
    if not isinstance(raw, (list, tuple)):
        raw = str(raw or '').split(',')
    out = set()
    for d in raw:
        try:
            n = int(d)
        except (TypeError, ValueError):
            continue
        if n in DAYS:
            out.add(n)
    return sorted(out)


def settings_from(stored):
    """{mode, days} aus den gespeicherten user_settings eines Benutzers."""
    return {'mode': 'auto' if stored.get('briefing_mode') == 'auto' else 'manual',
            'days': _parse_days(stored.get('briefing_days'))}


def settings(user_id):
    out = settings_from(db.get_user_settings(user_id))
    out['on_demand'] = out['mode'] == 'auto' and mostly_on_demand(user_id)
    return out


def mostly_on_demand(user_id):
    """Erzeugt der Benutzer trotz Automatik überwiegend selbst? (letzte 4 Wochen, nur Empfehlung)"""
    seit = (datetime.now() - timedelta(days=UNUSED_DAYS)).isoformat()
    rows = [b for b in db.list_briefings(user_id) if b['created_at'] >= seit]
    manual = sum(1 for b in rows if b['trigger'] == 'manual')
    return manual >= 2 and manual > len(rows) - manual


def save_settings(user_id, mode=None, days=None, by_admin=False):
    """Einstellung ändern. Wirft BriefingError (Text für die Oberfläche)."""
    cur = settings_from(db.get_user_settings(user_id))
    new_mode = cur['mode'] if mode is None else mode
    if new_mode not in ('manual', 'auto'):
        raise BriefingError('Wochenbriefing: manual oder auto')
    if new_mode == 'auto' and cur['mode'] != 'auto' and not by_admin:
        raise BriefingError('Die Automatik schaltet nur ein Administrator ein')
    new_days = cur['days'] if days is None else _parse_days(days)
    if new_mode == 'auto' and not new_days:
        raise BriefingError('Wochenbriefing: mindestens einen Wochentag wählen')
    db.set_user_settings(user_id, {'briefing_mode': new_mode,
                                   'briefing_days': ','.join(str(d) for d in new_days)})
    if new_mode != cur['mode']:   # Umstellung: Nichtnutzung zählt von vorn, offene Frage ist erledigt
        _reset_unused(user_id)
    return settings(user_id)


# ── Nutzung und Rückfrage nach vier Wochen ───────────────────────────────────

def _reset_unused(user_id):
    db.set_user_settings(user_id, {'briefing_unused_since': ''})
    db.delete_user_notices(user_id, NOTICE_UNUSED)


def _track_unused(user_id, today):
    """Beim Erzeugen eines automatischen Briefings: Frist starten bzw. nach UNUSED_DAYS fragen."""
    since = db.get_user_settings(user_id).get('briefing_unused_since') or ''
    try:
        start = date.fromisoformat(since)
    except ValueError:
        db.set_user_settings(user_id, {'briefing_unused_since': today.isoformat()})
        return
    if (today - start).days >= UNUSED_DAYS and not db.has_notice(user_id, NOTICE_UNUSED):
        db.add_notice(user_id, NOTICE_UNUSED, 1, '')


def answer_unused(user_id, to_manual):
    """Ja/Nein an der Glocken-Meldung. Nein: Frist beginnt mit dem nächsten automatischen Briefing neu."""
    if to_manual:
        return save_settings(user_id, mode='manual')
    _reset_unused(user_id)
    return settings(user_id)


def open_briefing(briefing_id, user_id):
    """Briefing anzeigen = nutzen. None, wenn fremd/nicht vorhanden."""
    b = db.get_briefing(briefing_id, user_id)
    if not b:
        return None
    if b['status'] != 'running':
        db.mark_briefing_opened(briefing_id)
        db.delete_user_notices(user_id, NOTICE_READY)
        _reset_unused(user_id)
    return db.get_briefing(briefing_id, user_id)


# ── Erzeugen ─────────────────────────────────────────────────────────────────

def _allowed_role(role, vis, emps):
    """Gültige, sichtbare Mitarbeiterrolle oder None (= alle sichtbaren)."""
    if not role or role == 'inbox' or role not in emps or (vis is not None and role not in vis):
        return None
    return role


def _generate(briefing_id, user_id, role, vis, trigger):
    """Text erzeugen, ablegen, Glocke melden. Rückgabe: Fehlertext ('' = mit KI erzeugt)."""
    import routes
    try:
        emps = db.get_employees()
        data = routes._briefing_data(role, vis)
        intro = (f'Board-Daten für das Wochenbriefing zu {emps[role].get("name") or role}:\n\n'
                 if role else 'Board-Daten für das Wochenbriefing:\n\n')
        text, err = ai_classifier.write_briefing(
            intro + data + '\n\nSchreibe daraus jetzt das Wochenbriefing.',
            projects='MEINE PROJEKTE ALS PROJEKTLEITER' in data)
        # KI nicht verfügbar → Rohdaten als brauchbarer Fallback
        code = routes._guard_code({}, err).get('code', '') if err else ''
        db.finish_briefing(briefing_id, 'ready', text or data, bool(text), '' if text else err, code)
        err = '' if text else (err or 'KI nicht verfügbar')
        failed = False
    except Exception as e:
        err, failed = f'{type(e).__name__}: {e}', True
        print(f'briefing: {err}')
        try:
            db.finish_briefing(briefing_id, 'error', '', False, err, '')
        except Exception as e2:   # z. B. Wartungsmodus — db.stale_briefings räumt später auf
            print(f'briefing: {type(e2).__name__}: {e2}')
            return err
    db.delete_user_notices(user_id, NOTICE_READY)   # nur das neueste zählt
    db.add_notice(user_id, NOTICE_READY, 1, json.dumps(
        {'id': briefing_id, 'trigger': trigger, 'ai': not err, 'failed': failed}))
    return err


def start_manual(user_id, role, vis):
    """„Neu erzeugen": Hintergrundlauf starten. Rückgabe Briefing-ID; wirft BriefingError, wenn
    für den Benutzer schon eines entsteht. Selbst erzeugen zählt als Nutzung."""
    role = _allowed_role(role, vis, db.get_employees())
    with _start_lock:
        if db.running_briefing(user_id):
            raise BriefingError('Es wird bereits ein Briefing erstellt')
        bid = db.create_briefing(user_id, role or '', 'manual')
    _reset_unused(user_id)
    threading.Thread(target=_generate, args=(bid, user_id, role, vis, 'manual'),
                     daemon=True, name='briefing').start()
    return bid


# ── Agent „Wochenbriefing" ───────────────────────────────────────────────────

def due_users(start='07:00', now=None, force=False):
    """Benutzer, für die jetzt ein automatisches Briefing ansteht: Automatik an, gewählter
    Wochentag, Tagesbeginn erreicht (Arbeitsbeginn des Mitarbeiters, sonst `start`), kein
    Feiertag, nicht ganztägig abwesend. `force` („Jetzt ausführen") lässt Tag, Uhrzeit und
    Abwesenheit außer Acht. In jedem Fall höchstens eines je Benutzer und Tag."""
    now = now or datetime.now()
    iso = now.date().isoformat()
    modes = db.user_settings_by_key('briefing_mode')
    users = [u for u in db.get_users() if modes.get(u['id']) == 'auto']
    if not users:
        return []
    days = db.user_settings_by_key('briefing_days')
    done = db.auto_briefing_users(iso)
    emps = db.get_employees()
    holidays = db.get_holidays(iso, iso)
    absences = db.absences_by_role(from_=iso, to=iso)
    out = []
    for u in users:
        if u['id'] in done:
            continue
        if not force:
            if now.isoweekday() not in _parse_days(days.get(u['id'])):
                continue
            role = u.get('employee_role') or ''
            emp = emps.get(role) or {}
            begin = emp.get('work_start') or ''
            if not _HHMM.fullmatch(begin):
                begin = start
            if now.strftime('%H:%M') < begin or iso in db.holiday_dates(emp, holidays):
                continue
            if role and db.absence_factor(now.date(), absences.get(role)) >= 1:
                continue
        out.append(u)
    return out


def run_agent(start='07:00', force=False):
    """Ein Agent-Lauf. Fehler bei einem Benutzer halten die übrigen nicht auf."""
    import routes
    out = {'checked': 0, 'placed': 0, 'errors': 0, 'error': '', 'failed': False, 'busy': False}
    msgs = []
    for u in due_users(start, force=force):
        out['checked'] += 1
        try:
            vis = routes.visible_roles_for(u)
            role = _allowed_role(u.get('employee_role'), vis, db.get_employees())
            bid = db.create_briefing(u['id'], role or '', 'auto')
            err = _generate(bid, u['id'], role, vis, 'auto')
            _track_unused(u['id'], date.today())
        except Exception as e:
            err = f'{type(e).__name__}: {e}'
        if err:
            out['errors'] += 1
            msgs.append(f'{u["username"]}: {err[:120]}')
        else:
            out['placed'] += 1
    out['error'] = '; '.join(msgs[:3])
    return out
