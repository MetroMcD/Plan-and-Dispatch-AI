# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import json
import re
import secrets
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from flask import Blueprint, jsonify, request, session, send_file
from werkzeug.security import generate_password_hash

import agents
import ai_classifier
import prompt_guard
import skills as skills_mod
import account
import auth
import backup
import briefings
import calendars
import config
import db
import mailer
import holidays_de
import offsite
import outlook
import series
from auth import admin_required, api_key_required
from export_xlsx import png_bytes

PAGES_DIR   = Path(__file__).parent / 'pages'
API_DOC_MD  = Path(__file__).parent / 'API_INGEST.md'
API_DOC_MD_EN = Path(__file__).parent / 'API_INGEST.en.md'

admin_bp = Blueprint('admin', __name__)
# Abruf der Sicherung durch eigene Werkzeuge: top-level (nicht /api/…, wie /mcp) — kein Sitzungs-Login,
# stattdessen X-API-Key mit Geltungsbereich 'backup'.
backup_pull_bp = Blueprint('backup_pull', __name__)

# Editierbare Prompt-Keys (Freitext, nur .strip()). Sichtbare Systemprompts +
# Hintergrund-Prompts; milestone_template hat einen eigenen Endpoint und bleibt
# hier bewusst außen vor (wird nicht über /ai-settings gespeichert).
_PROMPT_EDIT_KEYS = ('spellcheck_prompt', 'classify_prompt', 'dispatch_guide',
                     'suggest_prompt', 'briefing_prompt', 'offer_prompt', 'agreement_prompt',
                     'overbooking_review_prompt',
                     'overbooking_signal_words') + config.BG_PROMPT_KEYS
# Nur diese Keys dürfen über die Admin-API geändert werden
_AI_SETTING_KEYS = ('ai_provider', 'ai_base_url', 'ai_api_key', 'ai_model',
                    'ai_timeout', 'ingest_auto_classify', 'milestone_auto_assign',
                    'estimate_auto', 'estimate_guide', 'time_text_prompt',
                    'step_activity_prompt',
                    'dispatch_default_days', 'prio_schedule_days', 'title_spellcheck',
                    'dispatch_assign_employee',
                    'dispatch_fill_priority', 'dispatch_fill_tags',
                    'dispatch_fill_description', 'dispatch_fill_estimate',
                    'dispatch_fill_milestone', 'dispatch_fill_task_type',
                    'prompt_guard_mode', 'prompt_guard_llm') + _PROMPT_EDIT_KEYS
_PROVIDERS = ('openai', 'anthropic', 'disabled')
_PROMPT_LANGS = ('de', 'en')


@admin_bp.get('/admin')
@admin_required
def admin_page():
    from pageutil import render_page
    return render_page('admin.html')


# ── Benutzer ─────────────────────────────────────────────────────────────────

@admin_bp.get('/api/admin/task-links')
@admin_required
def task_links_report():
    """Kunden-/Projektnamen, die sich nicht eindeutig einer ID zuordnen lassen (ADR 0001)."""
    return jsonify(db.task_link_report())


@admin_bp.get('/api/admin/help-questions')
@admin_required
def help_questions():
    """Hilfe-Bot: unbeantwortete/negativ bewertete Fragen dieser Installation (Doku-Lücken)."""
    return jsonify(db.help_question_gaps())


@admin_bp.delete('/api/admin/help-questions')
@admin_required
def clear_help_questions():
    db.clear_help_questions()
    return jsonify({'ok': True})


@admin_bp.get('/api/admin/help-settings')
@admin_required
def get_help_settings():
    return jsonify({'help_feedback_mail': db.get_settings().get('help_feedback_mail') == '1',
                    'email': config.HELP_FEEDBACK_EMAIL})


@admin_bp.put('/api/admin/help-settings')
@admin_required
def put_help_settings():
    """Opt-in: Benutzer dürfen unklare Antworten des Hilfe-Assistenten per E-Mail melden."""
    body = request.get_json(silent=True) or {}
    db.set_settings({'help_feedback_mail': '1' if body.get('help_feedback_mail') else '0'})
    return get_help_settings()


@admin_bp.get('/api/admin/users')
@admin_required
def list_users():
    users, with_avatar = db.get_users(), db.avatar_user_ids()
    modes, days = db.user_settings_by_key('briefing_mode'), db.user_settings_by_key('briefing_days')
    for u in users:
        u['has_avatar'] = u['id'] in with_avatar
        u['briefing'] = briefings.settings_from({'briefing_mode': modes.get(u['id']),
                                                 'briefing_days': days.get(u['id'])})
        u['briefing']['on_demand'] = (u['briefing']['mode'] == 'auto'
                                      and briefings.mostly_on_demand(u['id']))
    return jsonify(users)


@admin_bp.delete('/api/admin/users/<user_id>/avatar')
@admin_required
def delete_user_avatar(user_id):
    """Admins können ein Profilbild entfernen (nicht setzen)."""
    if not db.get_user(user_id):
        return jsonify({'error': 'Benutzer nicht gefunden'}), 404
    db.delete_avatar(user_id)
    return jsonify({'ok': True})


@admin_bp.post('/api/admin/users')
@admin_required
def create_user():
    body     = request.get_json(silent=True) or {}
    username = (body.get('username') or '').strip()
    password = body.get('password') or ''
    email    = str(body.get('email') or '').strip()
    invite   = bool(body.get('invite'))
    if email and not mailer.valid_address(email):
        return jsonify({'error': 'Ungültige E-Mail-Adresse'}), 400
    if invite:
        if not email or not account.invite_ready():
            return jsonify({'error': 'Einladen braucht eine E-Mail-Adresse und ein '
                                     'eingerichtetes Mailkonto (Admin → E-Mail).'}), 400
        password = secrets.token_urlsafe(32)   # unbekannt; gesetzt wird per Link
    if not username or not password:
        return jsonify({'error': 'Benutzername und Passwort erforderlich'}), 400
    problem = auth.password_problem(password)
    if problem:
        return jsonify({'error': problem}), 400
    if db.get_user_by_username(username):
        return jsonify({'error': 'Benutzername existiert bereits'}), 409
    user = db.create_user(username, generate_password_hash(password),
                          is_admin=bool(body.get('is_admin')))
    db.set_user_settings(user['id'], {'greetGuide': '1'})      # Begrüßungszeile „Neu hier?“
    # Admin-vergebenes Passwort ist nur ein Startpasswort
    db.update_user(user['id'], {'must_change_password': 0 if invite else 1, 'email': email})
    if invite:
        # Sprache noch unbekannt (DB-Vorgabe 'en') → die des einladenden Admins
        db.update_user(user['id'], {'language': (auth.current_user() or {}).get('language') or 'en'})
        try:
            account.send_invite(db.get_user(user['id']))
        except mailer.MailError as e:   # Konto steht; der Link lässt sich erneut senden
            user['invite_error'] = str(e)
    return jsonify(user), 201


@admin_bp.put('/api/admin/users/<user_id>')
@admin_required
def update_user(user_id):
    body = request.get_json(silent=True) or {}
    user = db.get_user(user_id)
    if not user:
        return jsonify({'error': 'Benutzer nicht gefunden'}), 404

    updates = {}
    if body.get('username'):
        other = db.get_user_by_username(body['username'].strip())
        if other and other['id'] != user_id:
            return jsonify({'error': 'Benutzername existiert bereits'}), 409
        updates['username'] = body['username'].strip()
    if body.get('password'):
        problem = auth.password_problem(body['password'])
        if problem:
            return jsonify({'error': problem}), 400
        updates['password_hash'] = generate_password_hash(body['password'])
        updates['must_change_password'] = 1   # vom Admin gesetztes Passwort ist temporär
        # Ein Passwort-Reset muss auch die Add-in-Tokens des Benutzers entwerten —
        # sonst käme ein verlorenes Gerät weiter ans Board.
        db.delete_client_tokens_for_user(user_id)
        db.delete_auth_tokens(user_id, 'apppw', 'invite', 'reset')
    if 'email' in body:
        email = str(body.get('email') or '').strip()
        if email and not mailer.valid_address(email):
            return jsonify({'error': 'Ungültige E-Mail-Adresse'}), 400
        if email != (user.get('email') or ''):
            db.delete_auth_tokens(user_id, 'invite', 'reset')   # Link ging an die alte Adresse
        updates['email'] = email
    if 'is_admin' in body:
        # Den letzten Admin nie degradieren (auch nicht sich selbst)
        if user['is_admin'] and not body['is_admin'] and db.count_admins() <= 1:
            return jsonify({'error': 'Der letzte Admin kann nicht degradiert werden'}), 400
        updates['is_admin'] = int(bool(body['is_admin']))
    if 'employee_role' in body:
        # Verknüpfung Benutzer ↔ Mitarbeiter-Spalte ('' = keine)
        role = (body.get('employee_role') or '').strip()
        if role and (role == 'inbox' or role not in db.get_employees()):
            return jsonify({'error': 'Unbekannter Mitarbeiter'}), 400
        updates['employee_role'] = role
    # Sichtbarkeit: Multiselect Team-/Standort-IDs (beide leer = sieht alles)
    if 'visible_teams' in body:
        valid = {t['id'] for t in db.get_teams()}
        ids = body['visible_teams'] if isinstance(body['visible_teams'], list) \
            else str(body['visible_teams'] or '').split(',')
        updates['visible_teams'] = ','.join(sorted({i.strip() for i in ids if i.strip() in valid}))
    if 'visible_locations' in body:
        valid = {l['id'] for l in db.get_locations()}
        ids = body['visible_locations'] if isinstance(body['visible_locations'], list) \
            else str(body['visible_locations'] or '').split(',')
        updates['visible_locations'] = ','.join(sorted({i.strip() for i in ids if i.strip() in valid}))
    if 'customer_scope' in body:
        if (body['customer_scope'] or '') not in auth.CUSTOMER_SCOPES:
            return jsonify({'error': 'Unbekannte Auswahl für „Kunden sehen“'}), 400
        updates['customer_scope'] = body['customer_scope'] or ''
    if 'customer_locations' in body:
        valid = {l['id'] for l in db.get_locations()}
        ids = body['customer_locations'] if isinstance(body['customer_locations'], list) \
            else str(body['customer_locations'] or '').split(',')
        updates['customer_locations'] = ','.join(sorted({str(i).strip() for i in ids if str(i).strip() in valid}))
    # Berechtigungen v2: Sichtbarkeitsstufe ('' = wie Team) + Teams der Stufe `teams`,
    # Zuweisungsrechte (assign_override 0 = wie Team, 1 = eigene Häkchen).
    if 'vis_scope' in body:
        scope = str(body.get('vis_scope') or '').strip()
        if scope and scope not in db.VIS_SCOPES:
            return jsonify({'error': 'Unbekannte Sichtbarkeitsstufe'}), 400
        updates['vis_scope'] = scope
    if 'scope_teams' in body:
        valid = {t['id'] for t in db.get_teams()}
        ids = body['scope_teams'] if isinstance(body['scope_teams'], list) \
            else str(body['scope_teams'] or '').split(',')
        updates['scope_teams'] = ','.join(sorted({str(i).strip() for i in ids if str(i).strip() in valid}))
    if 'assign_override' in body:
        updates['assign_override'] = int(bool(body['assign_override']))
    for r in db.ASSIGN_RIGHTS:
        if r in body:
            updates[r] = int(bool(body[r]))
    # Alt-Felder (vor v2.170, z. B. ältere Config-Exporte): „keine Fremdeinträge" = Stufe self
    if ('app_see_foreign' in body or 'web_see_foreign' in body) and 'vis_scope' not in body:
        if not (body.get('app_see_foreign', 1) and body.get('web_see_foreign', 1)):
            updates['vis_scope'] = 'self'
    # Stammdaten-Pflege-Berechtigung (0/1) — Admins dürfen ohnehin immer
    if 'may_edit_master_data' in body:
        updates['may_edit_master_data'] = int(bool(body['may_edit_master_data']))
    # Zusatzrechte (0/1): Planer, Nur lesen, Aufgaben löschen — Admins haben sie implizit
    for flag in ('may_plan', 'read_only', 'may_delete_tasks', 'may_birdview'):
        if flag in body:
            updates[flag] = int(bool(body[flag]))

    if 'briefing_mode' in body or 'briefing_days' in body:
        try:
            briefings.save_settings(user_id, body.get('briefing_mode'), body.get('briefing_days'), by_admin=True)
        except briefings.BriefingError as e:
            return jsonify({'error': str(e)}), 400
    updated = db.update_user(user_id, updates)
    # Passwort-Reset und Admin-Rechteänderung machen bestehende Sitzungen dieses
    # Kontos sofort ungültig (auth.validate_session) — sonst bliebe ein
    # herabgestufter/zurückgesetzter Benutzer bis zu 30 Tage mit alten Rechten
    # angemeldet (Audit 2026-10).
    if 'password_hash' in updates or 'is_admin' in updates:
        updated = db.bump_session_version(user_id)
    if 'employee_role' in updates:
        calendars.enforce()   # verbundene Kalender ziehen mit zum neuen Mitarbeiter
    if user_id == session.get('user_id'):
        session['username'] = updated['username']
        session['is_admin'] = bool(updated['is_admin'])
        session['sv'] = updated.get('session_version') or 0
    for secret_field in ('password_hash', 'totp_secret', 'totp_pending'):
        updated.pop(secret_field, None)
    return jsonify(updated)


@admin_bp.delete('/api/admin/users/<user_id>')
@admin_required
def delete_user(user_id):
    user = db.get_user(user_id)
    if not user:
        return jsonify({'error': 'Benutzer nicht gefunden'}), 404
    if user_id == session.get('user_id'):
        return jsonify({'error': 'Du kannst dich nicht selbst löschen'}), 400
    if user['is_admin'] and db.count_admins() <= 1:
        return jsonify({'error': 'Der letzte Admin kann nicht gelöscht werden'}), 400
    db.delete_client_tokens_for_user(user_id)
    db.delete_user(user_id)
    return jsonify({'ok': True})


# ── Mitarbeiter ──────────────────────────────────────────────────────────────

@admin_bp.put('/api/admin/employees/<role>')
@admin_required
def update_employee(role):
    body = request.get_json(silent=True) or {}
    if 'color' in body and not _valid_color(body.get('color')):
        return jsonify({'error': 'Farbe muss im Format #rrggbb angegeben werden.'}), 400
    if 'work_days' in body and not _valid_work_days(body.get('work_days')):
        return jsonify({'error': 'Arbeitstage: leer (= Mo–Fr) oder Wochentage 1–7.'}), 400
    for k in ('work_start', 'work_end'):
        if k in body and not _valid_hhmm(body.get(k)):
            return jsonify({'error': 'Arbeitszeit: Uhrzeit im Format HH:MM oder leer.'}), 400
    if 'work_start' in body or 'work_end' in body:
        cur = db.get_employees().get(role, {})
        s_ = str(body.get('work_start', cur.get('work_start', '')) or '')
        e_ = str(body.get('work_end',   cur.get('work_end', '')) or '')
        if bool(s_) != bool(e_) or (s_ and s_ >= e_):
            return jsonify({'error': 'Arbeitszeit: Beginn und Ende angeben, Beginn vor Ende.'}), 400
    return jsonify(db.update_employee(role, body))


# ── Änderungsanträge zu Fähigkeiten (Glocke) ─────────────────────────────────

@admin_bp.get('/api/admin/skill-requests/<int:req_id>')
@admin_required
def skill_request_detail(req_id):
    r = db.get_skill_request(req_id)
    if not r:
        return jsonify({'error': 'Nicht gefunden'}), 404
    emp = db.get_employees().get(r['role']) or {}
    current = emp.get('skills') or ''
    preview, reason = '', ''
    if r['ops']:
        try:
            preview = skills_mod.apply_ops(current, r['ops'])
        except skills_mod.SkillError as e:
            reason = e.message
    return jsonify({'id': r['id'], 'status': r['status'], 'mode': r['mode'], 'user': r['username'],
                    'role': r['role'], 'employee_name': emp.get('name', ''), 'text': r['request_text'],
                    'ops': r['ops'], 'summary': skills_mod.describe_ops(r['ops']),
                    'comment': r['ai_comment'], 'current': current, 'preview': preview,
                    'can_apply': bool(preview) and not reason, 'reason': reason,
                    'decided_by': r['decided_by'], 'decided_at': r['decided_at'],
                    'note': r['decision_note'], 'created_at': r['created_at']})


@admin_bp.post('/api/admin/skill-requests/<int:req_id>/decide')
@admin_required
def skill_request_decide(req_id):
    """apply = in die Stammdaten übernehmen (nur wenn die Änderung jetzt noch eindeutig ist),
    done = von Hand in Admin → Mitarbeiter erledigt, reject = ablehnen."""
    r = db.get_skill_request(req_id)
    if not r:
        return jsonify({'error': 'Nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    action = str(body.get('action') or '')
    note = str(body.get('note') or '').strip()[:500]
    if action not in ('apply', 'done', 'reject'):
        return jsonify({'error': 'Ungültige Aktion.', 'code': 'bad_action'}), 400
    if r['status'] not in ('clear', 'manual'):
        return jsonify({'error': 'Der Antrag ist schon entschieden.', 'code': 'decided'}), 409
    admin_name = session.get('username', '')
    if action == 'apply':
        emp = db.get_employees().get(r['role'])
        if not emp:
            return jsonify({'error': 'Der Mitarbeiter existiert nicht mehr.', 'code': 'no_employee'}), 409
        try:
            new = skills_mod.apply_ops(emp.get('skills') or '', r['ops'])
        except skills_mod.SkillError as e:
            # Stand hat sich geändert: nie still anwenden, sondern zur Handarbeit herabstufen
            db.downgrade_skill_request(req_id, e.message)
            return jsonify({'error': 'Nicht mehr eindeutig: ' + e.message, 'code': 'stale'}), 409
        db.update_employee(r['role'], {'skills': new})
        status = 'applied'
    else:
        status = 'done' if action == 'done' else 'rejected'
    if not db.set_skill_request_status(req_id, status, admin_name, note):
        return jsonify({'error': 'Der Antrag ist schon entschieden.', 'code': 'decided'}), 409
    db.delete_notices_by_key('skill_req', req_id)
    summary = skills_mod.describe_ops(r['ops']) or r['request_text']
    db.add_notice(r['user_id'], 'skill_req_done', 1,
                  json.dumps({'status': status, 'note': note, 'summary': summary[:300]},
                             ensure_ascii=False), str(req_id))
    return jsonify({'ok': True, 'status': status})


@admin_bp.delete('/api/admin/employees/<role>')
@admin_required
def delete_employee(role):
    db.delete_employee(role)
    return jsonify({'ok': True})


# ── Teams ────────────────────────────────────────────────────────────────────

def _valid_hhmm(value):
    import re as _re
    v = str(value or '').strip()
    return v == '' or bool(_re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', v))


def _valid_work_days(value):
    """Leer (= Mo–Fr) oder eine Liste von Wochentagen 1–7. Die eigentliche
    Normalisierung macht db.normalize_work_days; hier wird nur abgewiesen, was
    danach gar nichts mehr übrig ließe — sonst würde aus einem Tippfehler still
    „Mo–Fr" statt einer Fehlermeldung."""
    roh = str(value or '').strip()
    return roh == '' or db.normalize_work_days(roh) != ''


def _valid_color(value):
    """Leer (= Farbe entfernen) oder #rrggbb."""
    import re as _re
    v = str(value or '').strip()
    return v == '' or bool(_re.fullmatch(r'#[0-9a-fA-F]{6}', v))


@admin_bp.post('/api/admin/teams')
@admin_required
def create_team():
    body = request.get_json(silent=True) or {}
    name = (body.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    team = db.create_team(name)
    if _valid_color(body.get('color')) and str(body.get('color') or '').strip():
        team = db.update_team(team['id'], color=str(body['color']).strip())
    return jsonify(team), 201


@admin_bp.put('/api/admin/teams/<tid>')
@admin_required
def update_team(tid):
    body = request.get_json(silent=True) or {}
    logo = None
    if 'logo' in body:
        logo = str(body.get('logo') or '')
        # data-URL eines kleinen Bilds; Größe deckeln, damit die teams-Tabelle
        # (wird bei jedem Board-Load mitgeladen) nicht aufgebläht wird
        if logo and (len(logo) > 80000 or png_bytes(logo) is None):
            return jsonify({'error': 'Logo muss ein kleines PNG-Bild sein (max. ~60 KB).'}), 400
    color = None
    if 'color' in body:
        if not _valid_color(body.get('color')):
            return jsonify({'error': 'Farbe muss im Format #rrggbb angegeben werden.'}), 400
        color = str(body.get('color') or '').strip()
    # Berechtigungen v2 — Sichtbarkeitsstufe der Mitglieder ('' = alle) und die Teams der
    # Stufe `teams` (das eigene Team gehört immer dazu).
    visible, scope = None, None
    if 'vis_scope' in body:
        scope = str(body.get('vis_scope') or '').strip()
        if scope == 'all':
            scope = ''
        if scope and scope not in db.VIS_SCOPES:
            return jsonify({'error': 'Unbekannte Sichtbarkeitsstufe'}), 400
    if 'visible_teams' in body:
        valid = {t['id'] for t in db.get_teams()} - {tid}
        ids = body['visible_teams'] if isinstance(body['visible_teams'], list) \
            else str(body['visible_teams'] or '').split(',')
        chosen = {str(i).strip() for i in ids if str(i).strip() in valid}
        if scope is None:   # Alt-API (vor v2.170): visible_restricted bzw. Liste = Stufe teams
            scope = 'teams' if body.get('visible_restricted', bool(chosen)) else ''
        visible = ','.join(sorted(chosen | {tid})) if scope == 'teams' else ''
    rights = {r: bool(body[r]) for r in db.ASSIGN_RIGHTS if r in body}
    if 'no_reassign' in body and not rights:   # Alt-API: Sperre = nur aus dem Eingang nehmen
        rights = {r: (r == 'take_inbox' or not body['no_reassign']) for r in db.ASSIGN_RIGHTS}
    return jsonify(db.update_team(tid, body.get('name'), logo, color, visible, scope, rights))


@admin_bp.delete('/api/admin/teams/<tid>')
@admin_required
def delete_team(tid):
    db.delete_team(tid)
    return jsonify({'ok': True})


# ── Standorte ────────────────────────────────────────────────────────────────

@admin_bp.post('/api/admin/locations')
@admin_required
def create_location():
    body = request.get_json(silent=True) or {}
    name = (body.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    loc = db.create_location(name)
    if _valid_color(body.get('color')) and str(body.get('color') or '').strip():
        loc = db.update_location(loc['id'], color=str(body['color']).strip())
    return jsonify(loc), 201


@admin_bp.put('/api/admin/locations/<lid>')
@admin_required
def update_location(lid):
    body = request.get_json(silent=True) or {}
    color = None
    if 'color' in body:
        if not _valid_color(body.get('color')):
            return jsonify({'error': 'Farbe muss im Format #rrggbb angegeben werden.'}), 400
        color = str(body.get('color') or '').strip()
    logo = None
    if 'logo' in body:
        logo = str(body.get('logo') or '')
        # data-URL eines kleinen Bilds; Größe deckeln, damit die locations-Tabelle
        # (wird bei jedem Board-Load mitgeladen) nicht aufgebläht wird
        if logo and (len(logo) > 80000 or png_bytes(logo) is None):
            return jsonify({'error': 'Logo muss ein kleines PNG-Bild sein (max. ~60 KB).'}), 400
    return jsonify(db.update_location(lid, body.get('name'), color, logo))


@admin_bp.delete('/api/admin/locations/<lid>')
@admin_required
def delete_location(lid):
    used = db.location_usage(lid)
    if any(used.values()):
        return jsonify({'error': 'Der Standort ist noch als Freigabe eingetragen: '
                                 f"{used['customers']} Kunden, {used['customer_addresses']} Adressen, "
                                 f"{used['users']} Benutzer. Bitte dort zuerst ändern.", 'usage': used}), 409
    db.delete_location(lid)
    return jsonify({'ok': True})


# ── Feiertage ────────────────────────────────────────────────────────────────

def _holiday_scope(body):
    """location_id aus dem Body: '' = alle Standorte, sonst muss der Standort existieren."""
    loc = str(body.get('location_id') or '').strip()
    if loc and loc not in {l['id'] for l in db.get_locations()}:
        return None
    return loc


@admin_bp.get('/api/admin/holidays')
@admin_required
def list_holidays():
    year = request.args.get('year', type=int) or date.today().year
    return jsonify({'items': db.get_holidays(from_=f'{year}-01-01', to=f'{year}-12-31'),
                    'states': list(holidays_de.STATES)})


@admin_bp.post('/api/admin/holidays')
@admin_required
def create_holiday():
    body = request.get_json(silent=True) or {}
    tag = str(body.get('date') or '').strip()
    name = str(body.get('name') or '').strip()[:100]
    try:
        date.fromisoformat(tag)
    except ValueError:
        return jsonify({'error': 'Datum muss im Format JJJJ-MM-TT angegeben werden.'}), 400
    if not name:
        return jsonify({'error': 'Bezeichnung erforderlich'}), 400
    loc = _holiday_scope(body)
    if loc is None:
        return jsonify({'error': 'Unbekannter Standort'}), 400
    h = db.create_holiday(tag, name, loc)
    if h is None:
        return jsonify({'error': 'Für dieses Datum gibt es hier schon einen Feiertag.'}), 409
    series.refresh_role()
    return jsonify(h), 201


@admin_bp.delete('/api/admin/holidays/<hid>')
@admin_required
def delete_holiday(hid):
    if not db.delete_holiday(hid):
        return jsonify({'error': 'Nicht gefunden'}), 404
    series.refresh_role()
    return jsonify({'ok': True})


@admin_bp.post('/api/admin/holidays/generate')
@admin_required
def generate_holidays():
    """Gesetzliche Feiertage eines Bundeslands für ein Jahr anlegen. Bestehende
    Einträge (gleiches Datum am selben Standort) bleiben unangetastet."""
    body = request.get_json(silent=True) or {}
    state = str(body.get('state') or '').strip().upper()
    if state not in holidays_de.STATES:
        return jsonify({'error': 'Unbekanntes Bundesland'}), 400
    try:
        year = int(body.get('year'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Jahr erforderlich'}), 400
    if not 2000 <= year <= 2100:
        return jsonify({'error': 'Jahr außerhalb des unterstützten Bereichs (2000–2100)'}), 400
    loc = _holiday_scope(body)
    if loc is None:
        return jsonify({'error': 'Unbekannter Standort'}), 400
    sprache = 'en' if body.get('language') == 'en' else 'de'
    neu = vorhanden = 0
    for tag, name in holidays_de.holidays_for(year, state, sprache):
        if db.create_holiday(tag, name, loc):
            neu += 1
        else:
            vorhanden += 1
    if neu:
        series.refresh_role()
    return jsonify({'added': neu, 'existing': vorhanden})


@admin_bp.get('/api/admin/appearance')
@admin_required
def get_appearance():
    s = db.get_settings()
    return jsonify({'company_color': s.get('company_color', ''),
                    'accent_color':  s.get('accent_color', ''),
                    'company_logo':  s.get('company_logo', ''),
                    'company_name':  s.get('company_name', '')})


@admin_bp.put('/api/admin/appearance')
@admin_required
def update_appearance():
    """Company-Farbe (Header-Verlauf) + Akzentfarbe (Buttons) + Company-Logo
    (für Excel-Export-Header). Jeweils leer = entfernt/Standard. Zwei getrennte
    Farben mit Absicht: die Header-Farbe ist ein Helligkeitsverlauf und wäre auf
    einer Buttonfläche (kein Verlauf, kleine Fläche) unpassend — und ein dunkel
    gewähltes Headerblau muss nicht automatisch auch als Button-Akzent taugen."""
    import re as _re
    body = request.get_json(silent=True) or {}
    updates = {}
    if 'company_color' in body:
        color = str(body.get('company_color') or '').strip()
        if color and not _re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            return jsonify({'error': 'Farbe muss im Format #rrggbb angegeben werden.'}), 400
        updates['company_color'] = color
    if 'accent_color' in body:
        accent = str(body.get('accent_color') or '').strip()
        if accent and not _re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
            return jsonify({'error': 'Farbe muss im Format #rrggbb angegeben werden.'}), 400
        updates['accent_color'] = accent
    if 'company_logo' in body:
        logo = str(body.get('company_logo') or '')
        # data-URL eines Bildes; Größe deckeln (Logo wird clientseitig auf max. 240 px Höhe verkleinert)
        if logo and (len(logo) > 700000 or png_bytes(logo) is None):
            return jsonify({'error': 'Logo muss ein PNG-Bild sein (max. ~500 KB).'}), 400
        updates['company_logo'] = logo
    if 'company_name' in body:
        name = ' '.join(str(body.get('company_name') or '').split())
        if len(name) > 120:
            return jsonify({'error': 'Firmenname darf höchstens 120 Zeichen lang sein.'}), 400
        updates['company_name'] = name
    if updates:
        db.set_settings(updates)
    s = db.get_settings()
    return jsonify({'company_color': s.get('company_color', ''),
                    'accent_color':  s.get('accent_color', ''),
                    'company_logo':  s.get('company_logo', ''),
                    'company_name':  s.get('company_name', '')})


@admin_bp.get('/api/admin/time-settings')
@admin_required
def get_time_settings():
    """Zeiterfassung: Schwelle der Budgetprüfung in Prozent (0 = jede Überschreitung
    des geschätzten Aufwands verlangt eine Begründung)."""
    try:
        pct = int(float(db.get_settings().get('time_budget_pct') or 0))
    except ValueError:
        pct = 0
    return jsonify({'time_budget_pct': pct, 'time_unreleased_mode': db.unreleased_mode(),
                    **_list_settings()})


def _list_settings():
    """Einstellbare Listen (Issue #18)."""
    try:
        custom = json.loads(db.get_settings().get('absence_kinds_custom') or '[]')
    except (ValueError, TypeError):
        custom = []
    return {'activity_types': db.activity_types(),
            'activity_type_warranty': db.warranty_activity_type(),
            'activity_types_in_use': db.activity_types_in_use(),
            'absence_kinds_custom': custom if isinstance(custom, list) else [],
            'hours_per_day': db.hours_per_day(),
            'time_locked_months': db.locked_months(),
            'time_periods': db.time_periods()}


def _save_list_settings(body):
    """Prüft und schreibt die Listen; Rückgabe Fehlertext oder None. Umbenennen einer
    Leistungsart ({name, old}) zieht bestehende Zeiteinträge mit; eine benutzte Art darf
    nicht verschwinden."""
    updates, renames = {}, []
    if 'activity_types' in body:
        items = body['activity_types']
        if not isinstance(items, list) or not items or len(items) > 30:
            return 'Leistungsarten: 1 bis 30 Einträge.'
        clean, seen = [], set()
        for t in items:
            if not isinstance(t, dict):
                continue
            name = str(t.get('name') or '').strip()[:60]
            if not name or name in seen:
                return 'Leistungsarten brauchen eindeutige Namen.'
            seen.add(name)
            clean.append({'name': name, 'budget': bool(t.get('budget', True))})
            old = str(t.get('old') or '').strip()
            if old and old != name:
                renames.append((old, name))
        kept = seen | {o for o, _n in renames}
        gone = [n for n in db.activity_types_in_use() if n not in kept]
        if gone:
            return f"Leistungsart wird noch in Zeiteinträgen verwendet: {', '.join(gone)}"
        updates['activity_types'] = json.dumps(clean, ensure_ascii=False)
        if 'activity_type_warranty' in body:
            warranty = str(body.get('activity_type_warranty') or '').strip()
        else:
            warranty = (db.get_settings().get('activity_type_warranty') or '').strip()
        warranty = dict(renames).get(warranty, warranty)
        if warranty and warranty not in seen:
            if 'activity_type_warranty' in body:
                return 'Die Leistungsart für Gewährleistung muss in der Liste stehen.'
            warranty = ''   # bisherige Art entfernt → Fallback: erste, die nicht gegen das Budget zählt
        updates['activity_type_warranty'] = warranty
    if 'absence_kinds_custom' in body:
        kinds = body['absence_kinds_custom']
        if not isinstance(kinds, list) or len(kinds) > 30:
            return 'Höchstens 30 eigene Abwesenheitsarten.'
        clean = []
        for k in kinds:
            k = str(k or '').strip()[:40]
            if k and k.lower() not in db.ABSENCE_KINDS and k not in clean:
                clean.append(k)
        used = db.absence_kinds_in_use()
        gone = [k for k in used if k not in db.ABSENCE_KINDS and k not in clean]
        if gone:
            return f"Abwesenheitsart wird noch verwendet: {', '.join(gone)}"
        updates['absence_kinds_custom'] = json.dumps(clean, ensure_ascii=False)
    if 'hours_per_day' in body:
        try:
            h = float(str(body['hours_per_day']).replace(',', '.'))
        except (TypeError, ValueError):
            return 'Stunden je Personentag muss eine Zahl sein.'
        if not 1 <= h <= 24:
            return 'Stunden je Personentag: 1 bis 24.'
        updates['hours_per_day'] = f'{h:g}'
    if 'time_locked_months' in body:   # Monatssperre (Issue #23)
        months = body['time_locked_months']
        if not isinstance(months, list) or len(months) > 600:
            return 'Gesperrte Monate: Liste im Format JJJJ-MM.'
        bad = [m for m in months if not (isinstance(m, str) and db._MONTH_RE.match(m))]
        if bad:
            return f'Ungültiger Monat: {bad[0]} (Format JJJJ-MM).'
        updates['time_locked_months'] = json.dumps(sorted(set(months)))
    for old, new in renames:
        db.rename_activity_type(old, new)
    if updates:
        db.set_settings(updates)
    return None


@admin_bp.put('/api/admin/time-settings')
@admin_required
def update_time_settings():
    body = request.get_json(silent=True) or {}
    # Fehlende Schlüssel bleiben unverändert
    mode = body.get('time_unreleased_mode', db.unreleased_mode())
    if mode not in db.UNRELEASED_MODES:
        return jsonify({'error': 'Unbekannte Einstellung für nicht freigegebene Budgets.'}), 400
    try:
        pct = int(float(str(body.get('time_budget_pct', db.get_settings().get('time_budget_pct') or 0))
                        .replace(',', '.')))
    except (ValueError, TypeError):
        return jsonify({'error': 'Schwelle muss eine Zahl sein.'}), 400
    if pct < 0 or pct > 500:
        return jsonify({'error': 'Schwelle muss zwischen 0 und 500 % liegen.'}), 400
    err = _save_list_settings(body)
    if err:
        return jsonify({'error': err}), 400
    db.set_settings({'time_budget_pct': str(pct), 'time_unreleased_mode': mode})
    return jsonify({'time_budget_pct': pct, 'time_unreleased_mode': mode, **_list_settings()})


@admin_bp.get('/api/admin/project-settings')
@admin_required
def get_project_settings():
    """Projekte: Aufgaben ohne Frist übernehmen den Termin ihres Meilensteins
    (db.inherit_milestone_due, an den zentralen Schreibpunkten)."""
    return jsonify({'milestone_due_inherit':
                    db.get_settings().get('milestone_due_inherit', '1') == '1'})


@admin_bp.put('/api/admin/project-settings')
@admin_required
def update_project_settings():
    body = request.get_json(silent=True) or {}
    on = bool(body.get('milestone_due_inherit'))
    db.set_settings({'milestone_due_inherit': '1' if on else '0'})
    return jsonify({'milestone_due_inherit': on})


@admin_bp.get('/api/admin/reminder-settings')
@admin_required
def get_reminder_settings():
    """Erinnerung an überfällige Aufgaben beim Öffnen des Boards (Standard aus —
    dann nur über ☰ → Status-Mail an Mitarbeiter)."""
    return jsonify({'overdue_remind_enabled':
                    db.get_settings().get('overdue_remind_enabled', '0') == '1'})


@admin_bp.put('/api/admin/reminder-settings')
@admin_required
def update_reminder_settings():
    body = request.get_json(silent=True) or {}
    on = bool(body.get('overdue_remind_enabled'))
    db.set_settings({'overdue_remind_enabled': '1' if on else '0'})
    return jsonify({'overdue_remind_enabled': on})


# ── Ticketnummern (interner Nummernkreis) ────────────────────────────────────

def _valid_ticket_prefix(value):
    """Leeres oder alphanumerisches Präfix (plus . _ - /), max. 16 Zeichen, keine Leerzeichen."""
    s = str(value or '')
    if len(s) > 16:
        return False
    return all(c.isalnum() or c in '._-/' for c in s)


# ── AI Agents (Hintergrund-Agents, agents.py) ────────────────────────────────

def _agent_payload(agent_id):
    cfg  = agents.AGENTS[agent_id]['config']()
    cfg.pop('owner', None)   # interne user_id, gehört nicht in die Oberfläche
    return {
        'id':      agent_id,
        'config':  cfg,
        'running': agents.is_running(agent_id),
        'window':  agents.window_state(cfg) if agent_id == 'dispatch' else None,
        'sources': [{'key': k} for k in config.CREATED_VIA] if agent_id == 'dispatch' else [],
        'runs':    db.list_agent_runs(agent_id, 10),
    }


@admin_bp.get('/api/admin/agents')
@admin_required
def get_agents():
    return jsonify({'agents': [_agent_payload(a) for a in agents.AGENTS]})


@admin_bp.put('/api/admin/agents/<agent_id>')
@admin_required
def update_agent(agent_id):
    if agent_id not in agents.AGENTS:
        return jsonify({'error': 'Unbekannter Agent'}), 404
    body = request.get_json(silent=True) or {}
    updates, err = agents.AGENTS[agent_id]['validate'](body)
    if err:
        return jsonify({'error': err}), 400
    mode = updates.get('agent_dispatch_mode', db.get_settings().get('agent_dispatch_mode', 'direct'))
    if agent_id == 'dispatch' and mode == 'propose':
        # Vorschläge gehen an den Admin, der den Modus speichert (Glocke + Bestätigungsmaske).
        updates['agent_dispatch_owner'] = session.get('user_id', '')
    if updates:
        db.set_settings(updates)
    return jsonify(_agent_payload(agent_id))


@admin_bp.post('/api/admin/agents/<agent_id>/resume')
@admin_required
def resume_agent(agent_id):
    if agent_id not in agents.AGENTS:
        return jsonify({'error': 'Unbekannter Agent'}), 404
    agents.resume(agent_id)
    return jsonify(_agent_payload(agent_id))


@admin_bp.post('/api/admin/agents/<agent_id>/run')
@admin_required
def run_agent(agent_id):
    if agent_id not in agents.AGENTS:
        return jsonify({'error': 'Unbekannter Agent'}), 404
    if not agents.run_async(agent_id, 'manual'):
        return jsonify({'error': 'Der Agent läuft bereits'}), 409
    return jsonify({'ok': True}), 202


@admin_bp.get('/api/admin/ticket-settings')
@admin_required
def get_ticket_settings():
    s = db.get_settings()
    try:
        nxt = int(s.get('ticket_number_next') or 1000)
    except (ValueError, TypeError):
        nxt = 1000
    try:
        pad = int(s.get('ticket_number_padding') or 0)
    except (ValueError, TypeError):
        pad = 0
    return jsonify({
        'ticket_autonumber_enabled': s.get('ticket_autonumber_enabled', '0') == '1',
        'ticket_number_prefix':      s.get('ticket_number_prefix', ''),
        'ticket_number_next':        nxt,
        'ticket_number_padding':     pad,
    })


@admin_bp.put('/api/admin/ticket-settings')
@admin_required
def update_ticket_settings():
    body = request.get_json(silent=True) or {}
    prefix = str(body.get('ticket_number_prefix', '') or '').strip()
    if not _valid_ticket_prefix(prefix):
        return jsonify({'error': 'Präfix darf nur Buchstaben, Ziffern und . _ - / enthalten (max. 16 Zeichen, keine Leerzeichen).'}), 400
    try:
        nxt = int(float(str(body.get('ticket_number_next', 1000)).replace(',', '.')))
    except (ValueError, TypeError):
        return jsonify({'error': 'Nächste Nummer muss eine Zahl sein.'}), 400
    if nxt < 0:
        return jsonify({'error': 'Nächste Nummer darf nicht negativ sein.'}), 400
    try:
        pad = int(float(str(body.get('ticket_number_padding', 0)).replace(',', '.')))
    except (ValueError, TypeError):
        return jsonify({'error': 'Stellen muss eine Zahl sein.'}), 400
    if pad < 0 or pad > 12:
        return jsonify({'error': 'Stellen muss zwischen 0 und 12 liegen.'}), 400
    db.set_settings({
        'ticket_autonumber_enabled': '1' if body.get('ticket_autonumber_enabled') else '0',
        'ticket_number_prefix':      prefix,
        'ticket_number_next':        str(nxt),
        'ticket_number_padding':     str(pad),
    })
    return get_ticket_settings()


# ── Meilenstein-Vorlage ──────────────────────────────────────────────────────

@admin_bp.get('/api/admin/milestone-template')
@admin_required
def get_milestone_template():
    """Meilensteine einer Projektvorlage (?template=it|general, Standard it) plus der
    Standard für neue Projekte (Issue #17). Liste [{name, description, ai_keywords}]."""
    key = _TEMPLATE_KEYS.get(request.args.get('template') or 'it')
    if not key:
        return jsonify({'error': 'Unbekannte Projektvorlage'}), 400
    raw = db.get_settings().get(key, '')
    try:
        data = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        data = []
    items = [{'name': str(m.get('name') or ''),
              'description': str(m.get('description') or ''),
              'ai_keywords': str(m.get('ai_keywords') or ''),
              'golive_offset_weeks': db.clean_offset_weeks(m.get('golive_offset_weeks'))}
             for m in data if isinstance(m, dict)]
    return jsonify({'template': items, 'default': db.default_project_template()})


_TEMPLATE_KEYS = {'it': 'milestone_template', 'general': 'project_template_general'}


@admin_bp.put('/api/admin/milestone-template')
@admin_required
def update_milestone_template():
    body = request.get_json(silent=True) or {}
    key = _TEMPLATE_KEYS.get(request.args.get('template') or 'it')
    if not key:
        return jsonify({'error': 'Unbekannte Projektvorlage'}), 400
    if 'default' in body:
        if body['default'] not in config.PROJECT_TEMPLATES:
            return jsonify({'error': 'Unbekannte Projektvorlage'}), 400
        db.set_settings({'project_template_default': body['default']})
    items = body.get('template')
    if items is None and 'default' in body:
        return jsonify({'default': db.default_project_template()})
    if not isinstance(items, list):
        return jsonify({'error': 'template muss eine Liste sein.'}), 400
    if len(items) > 100:
        return jsonify({'error': 'Höchstens 100 Meilensteine erlaubt.'}), 400
    clean = []
    for m in items:
        if not isinstance(m, dict):
            continue
        name = str(m.get('name') or '').strip()
        if not name:
            continue   # namenlose Zeilen verwerfen
        row = {'name': name[:200],
               'description': str(m.get('description') or '').strip()[:2000],
               'ai_keywords': str(m.get('ai_keywords') or '').strip()[:2000]}
        off = db.clean_offset_weeks(m.get('golive_offset_weeks'))
        if off is not None:
            row['golive_offset_weeks'] = off
        clean.append(row)
    db.set_settings({key: json.dumps(clean, ensure_ascii=False)})
    return jsonify({'template': clean, 'default': db.default_project_template()})


# ── KI-Einstellungen ─────────────────────────────────────────────────────────

@admin_bp.get('/api/admin/ai-settings')
@admin_required
def get_ai_settings():
    s = db.get_settings()
    result = {k: s.get(k, '') for k in _AI_SETTING_KEYS}
    # prompt_language ist nicht über diesen PUT schreibbar (nur via presets/apply),
    # wird aber fürs UI (Dropdown-Vorbelegung) mitgeliefert.
    result['prompt_language'] = s.get('prompt_language', '') or config.DEFAULT_PROMPT_LANG
    # API-Key nie im Klartext ausliefern
    result['ai_api_key'] = '••••••••' if db.secret_value(s.get('ai_api_key')) else ''
    return jsonify(result)


@admin_bp.put('/api/admin/ai-settings')
@admin_required
def update_ai_settings():
    body = request.get_json(silent=True) or {}
    updates = {}
    for key in _AI_SETTING_KEYS:
        if key not in body:
            continue
        value = str(body[key]).strip()
        if key == 'ai_provider' and value not in _PROVIDERS:
            return jsonify({'error': f'Ungültiger Provider: {value}'}), 400
        if key == 'ai_api_key' and (not value or value == '••••••••'):
            continue   # leer/maskiert = bestehenden Key behalten
        if key == 'prompt_guard_mode' and value not in prompt_guard.MODES:
            return jsonify({'error': f'Ungültiger Wächter-Modus: {value}'}), 400
        if key == 'prompt_guard_llm' and value not in prompt_guard.LLM_MODES:
            return jsonify({'error': f'Ungültige Wächter-Zweitprüfung: {value}'}), 400
        if key == 'dispatch_default_days':
            try:
                value = str(min(365, max(1, int(float(value.replace(',', '.'))))))
            except (TypeError, ValueError):
                return jsonify({'error': 'Standard-Planungszeitraum muss 1–365 Tage sein'}), 400
        if key == 'prio_schedule_days':
            try:
                value = str(min(30, max(1, int(float(value.replace(',', '.'))))))
            except (TypeError, ValueError):
                return jsonify({'error': 'Prio-Zeitfenster muss 1–30 Werktage sein'}), 400
        if key == 'ai_base_url':
            provider = str(body.get('ai_provider', '')) or db.get_settings().get('ai_provider', 'openai')
            value = ai_classifier.normalize_base_url(value, provider)
        updates[key] = value
    if updates:
        db.set_settings(updates)
        ai_classifier._openai_model_cache.clear()   # Auto-Detect neu ausführen
    return get_ai_settings()


@admin_bp.get('/api/admin/ai-guard-log')
@admin_required
def get_ai_guard_log():
    """KI-Wächter: die letzten erkannten möglichen Prompt-Injections."""
    return jsonify(db.get_guard_log(100))


@admin_bp.delete('/api/admin/ai-guard-log')
@admin_required
def clear_ai_guard_log():
    db.clear_guard_log()
    return jsonify({'ok': True})


@admin_bp.post('/api/admin/ai-settings/test')
@admin_required
def test_ai_settings():
    return jsonify(ai_classifier.test_connection())


@admin_bp.post('/api/admin/prompt-presets/apply')
@admin_required
def apply_prompt_presets():
    """Setzt ALLE Prompts auf den Standard einer Sprache zurück und merkt sich die
    gewählte Preset-Sprache (prompt_language). Bedient sowohl den „Alle Prompts
    zurücksetzen"-Button im Admin als auch die Sprachwahl bei der Ersteinrichtung.
    Sichtbare Prompts folgen der Sprache, Hintergrund-Prompts sind englisch-only."""
    body = request.get_json(silent=True) or {}
    lang = str(body.get('language', '')).strip().lower()
    if lang not in _PROMPT_LANGS:
        return jsonify({'error': f'Ungültige Sprache: {lang}'}), 400
    updates = dict(config.PROMPT_PRESETS[lang])          # sichtbare Prompts (DE/EN)
    updates.update(config.BG_PROMPT_SEEDS)               # Hintergrund-Prompts (immer EN)
    updates['prompt_language'] = lang
    db.set_settings(updates)
    ai_classifier._openai_model_cache.clear()
    return get_ai_settings()


# ── Schnittstellen-Schalter (Ingest) ─────────────────────────────────────────

_INGEST_KEYS = ('ingest_enabled', 'ingest_updates_enabled', 'ingest_status_enabled')


@admin_bp.get('/api/admin/ingest-settings')
@admin_required
def get_ingest_settings():
    s = db.get_settings()
    result = {k: s.get(k, '0') for k in _INGEST_KEYS}
    result['ingest_close_behavior'] = s.get('ingest_close_behavior', 'mark')
    # Issue #7: Dubletten im Bestand verhindern die Eindeutigkeitsregel — Hinweis im Admin
    result['ticket_duplicates'] = db.ticket_duplicates()
    result['ticket_unique'] = db.ticket_unique_enforced()
    return jsonify(result)


@admin_bp.put('/api/admin/ingest-settings')
@admin_required
def update_ingest_settings():
    body = request.get_json(silent=True) or {}
    updates = {}
    for key in _INGEST_KEYS:
        if key in body:
            updates[key] = '1' if str(body[key]) in ('1', 'True', 'true') else '0'
    if 'ingest_close_behavior' in body:
        if body['ingest_close_behavior'] not in ('mark', 'done'):
            return jsonify({'error': 'Ungültiges Schließen-Verhalten'}), 400
        updates['ingest_close_behavior'] = body['ingest_close_behavior']
    if updates:
        db.set_settings(updates)
    return get_ingest_settings()


# ── Outlook-Add-in ───────────────────────────────────────────────────────────

_OUTLOOK_FLAGS = ('outlook_enabled', 'outlook_auto_classify',
                  'outlook_learn_domains', 'outlook_domain_ai_fallback')


def _addin_url(roh):
    """Normalisiert die öffentliche Adresse auf 'https://host[:port]'.

    Wirft ValueError mit einem Text, der direkt dem Admin gezeigt wird.
    """
    roh = (roh or '').strip()
    if not roh:
        return ''
    if '://' not in roh:
        roh = 'https://' + roh              # bequem: reiner Hostname genügt
    teile = urlsplit(roh)
    if teile.scheme != 'https':
        raise ValueError('Die Adresse muss mit https:// beginnen — Outlook lädt '
                         'keine Add-ins über HTTP.')
    if not teile.hostname:
        raise ValueError('Die Adresse enthält keinen Hostnamen.')
    # .strip('/') lässt einen einzelnen Schrägstrich am Ende durchgehen, ein echter
    # Pfad fliegt raus. Nicht vorab rstrip('/'): aus "https://" würde sonst "https:",
    # das Schema wäre weg und ein zweites davorgesetzt.
    if teile.path.strip('/') or teile.query or teile.fragment:
        raise ValueError('Nur die Adresse ohne Pfad angeben, '
                         'z.B. https://dispatch.meinefirma.de')
    # Aus hostname+port statt netloc zusammensetzen: netloc würde eine mitgegebene
    # Benutzerangabe ("https://user@host") ins Manifest tragen.
    hostport = teile.hostname
    if teile.port:
        hostport = f'{hostport}:{teile.port}'
    return f'https://{hostport}'


_OUTLOOK_DOMAIN_LISTS = ('outlook_domain_blocklist', 'outlook_internal_domains',
                         'outlook_ambiguous_domains')


@admin_bp.get('/api/admin/outlook-settings')
@admin_required
def get_outlook_settings():
    s = db.get_settings()
    result = {k: s.get(k, '0') == '1' for k in _OUTLOOK_FLAGS}
    blocklist = s.get('outlook_domain_blocklist')
    if blocklist is None:
        blocklist = config.OUTLOOK_DOMAIN_BLOCKLIST_SEED
    result['outlook_domain_blocklist'] = blocklist
    result['outlook_internal_domains'] = s.get('outlook_internal_domains', '')
    result['outlook_ambiguous_domains'] = s.get('outlook_ambiguous_domains', '')
    result['outlook_public_url'] = s.get('outlook_public_url', '')
    # Zustand für die Warnhinweise im Admin-Bereich
    result['addin_available'] = outlook.addin_vorhanden()
    result['addin_version'] = outlook.addin_basisversion()
    result['manifest_version'] = (
        outlook.addin_manifest_version(s.get('outlook_manifest_rev', '0'))
        if result['addin_version'] else '')
    # Domains der Mitarbeiter-Adressen zählen automatisch als intern — anzeigen, damit
    # der Admin sieht, was er nicht mehr eintragen muss (und was fehlt).
    result['employee_domains'] = sorted({db.normalize_domain(e.get('email') or '')
                                         for e in db.get_employees().values()} - {''})
    return jsonify(result)


@admin_bp.put('/api/admin/outlook-settings')
@admin_required
def update_outlook_settings():
    body    = request.get_json(silent=True) or {}
    updates = {}
    for key in _OUTLOOK_FLAGS:
        if key in body:
            updates[key] = '1' if str(body[key]) in ('1', 'True', 'true') else '0'
    for key in _OUTLOOK_DOMAIN_LISTS:
        if key in body:
            # Über db.parse_domains normalisieren (klein, ohne „www.", doppelfrei) — so steht
            # in den Settings dasselbe Format, das die Zuordnung später vergleicht.
            domains = db.parse_domains(body[key])
            if len(domains) > 500:
                return jsonify({'error': 'Maximal 500 Domains je Liste'}), 400
            updates[key] = ','.join(domains)
    if 'outlook_public_url' in body:
        try:
            url = _addin_url(body['outlook_public_url'])
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        s = db.get_settings()
        if url != s.get('outlook_public_url', ''):
            updates['outlook_public_url'] = url
            # Neue Adresse = neues Paket; ohne höhere Version lehnt das Admin Center es ab.
            if s.get('outlook_public_url'):
                updates['outlook_manifest_rev'] = str(
                    int(s.get('outlook_manifest_rev') or 0) + 1)
    if updates:
        db.set_settings(updates)
    return get_outlook_settings()


@admin_bp.get('/api/admin/outlook-stats')
@admin_required
def outlook_stats():
    """Übernommene Mails der letzten 30 Tage — je Art und je Zuordnungsmethode."""
    since = (datetime.now() - timedelta(days=30)).isoformat()
    return jsonify(db.email_source_stats(since))


@admin_bp.get('/api/admin/outlook-addin-package')
@admin_required
def download_outlook_addin_package():
    """Die Installationsdatei (XML-Manifest) für genau diese Installation.

    Eine Datei je Installation ist keine Umständlichkeit, sondern Vorgabe: das Manifest
    muss die absolute Adresse des Aufgabenbereichs nennen, und die ist überall anders.
    """
    basis = db.get_settings().get('outlook_public_url', '')
    if not basis:
        return jsonify({'error': 'Bitte zuerst die öffentliche Adresse eintragen '
                                 'und speichern.'}), 400
    if not outlook.addin_vorhanden():
        return jsonify({'error': 'Der Add-in-Build fehlt auf dem Server '
                                 '(outlook-addin/ im Image).'}), 404
    try:
        vers  = outlook.addin_manifest_version()
        daten = outlook.addin_manifest(basis)
    except ValueError as e:
        return jsonify({'error': str(e)}), 500
    host  = urlsplit(basis).hostname
    return send_file(
        BytesIO(daten),
        as_attachment=True,
        download_name=f'plan-and-dispatch-outlook-{host}-{vers}.xml',
        mimetype='application/xml',
    )


@admin_bp.get('/api/admin/client-tokens')
@admin_required
def list_client_tokens():
    rows = db.get_client_tokens()
    for r in rows:
        r['expires_at'] = auth.token_expires_at(r).isoformat(timespec='seconds')
    return jsonify(rows)


@admin_bp.delete('/api/admin/client-tokens/<tid>')
@admin_required
def delete_client_token(tid):
    db.delete_client_token(tid)
    return jsonify({'ok': True})


@admin_bp.delete('/api/admin/client-tokens/user/<user_id>')
@admin_required
def delete_client_tokens_of_user(user_id):
    """Alle Add-in-Anmeldungen eines Benutzers widerrufen (Austritt, verlorenes Gerät)."""
    db.delete_client_tokens_for_user(user_id)
    return jsonify({'ok': True})


# ── Stammdaten-Führung (welches System ist für Kundenstammdaten führend) ──────

_MASTER_SYSTEMS = ('none', 'erp', 'hubspot')


@admin_bp.get('/api/admin/master-data-settings')
@admin_required
def get_master_data_settings():
    return jsonify({'customer_master_system': db.get_settings().get('customer_master_system', 'none')})


@admin_bp.put('/api/admin/master-data-settings')
@admin_required
def update_master_data_settings():
    body = request.get_json(silent=True) or {}
    val = body.get('customer_master_system')
    if val not in _MASTER_SYSTEMS:
        return jsonify({'error': 'Ungültiges führendes System'}), 400
    db.set_settings({'customer_master_system': val})
    return get_master_data_settings()


# ── HubSpot ──────────────────────────────────────────────────────────────────

def _json_or_none(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


@admin_bp.get('/api/admin/hubspot-settings')
@admin_required
def get_hubspot_settings():
    s = db.get_settings()
    return jsonify({
        'hubspot_enabled':       s.get('hubspot_enabled', '0'),
        'hubspot_token':         '••••••••' if db.secret_value(s.get('hubspot_token')) else '',
        'hubspot_poll_interval': s.get('hubspot_poll_interval', '300'),
        'hubspot_last_sync':     s.get('hubspot_last_sync', ''),
        'hubspot_updates_enabled':    s.get('hubspot_updates_enabled', '0'),
        'hubspot_last_modified_sync': s.get('hubspot_last_modified_sync', ''),
        'hubspot_customers_enabled':   s.get('hubspot_customers_enabled', '0'),
        'hubspot_customers_last_sync': s.get('hubspot_customers_last_sync', ''),
        'hubspot_last_result':   _json_or_none(s.get('hubspot_last_result')),
    })


@admin_bp.put('/api/admin/hubspot-settings')
@admin_required
def update_hubspot_settings():
    body = request.get_json(silent=True) or {}
    updates = {}
    if 'hubspot_enabled' in body:
        updates['hubspot_enabled'] = '1' if str(body['hubspot_enabled']) in ('1', 'True', 'true') else '0'
    if 'hubspot_updates_enabled' in body:
        on = str(body['hubspot_updates_enabled']) in ('1', 'True', 'true')
        updates['hubspot_updates_enabled'] = '1' if on else '0'
        if not on:
            updates['hubspot_last_modified_sync'] = ''   # Wiedereinschalten startet frisch, kein Rückwirkend-Überschreiben
    if 'hubspot_customers_enabled' in body:
        # Bewusst KEIN Wasserzeichen-Reset beim Ausschalten (anders als oben) — reines
        # Stammdaten-Lesen ist nie destruktiv, Fortsetzen erspart einen kompletten Neu-Scan.
        updates['hubspot_customers_enabled'] = '1' if str(body['hubspot_customers_enabled']) in ('1', 'True', 'true') else '0'
    if 'hubspot_poll_interval' in body:
        try:
            updates['hubspot_poll_interval'] = str(max(60, int(body['hubspot_poll_interval'])))
        except (TypeError, ValueError):
            return jsonify({'error': 'Ungültiges Abfrage-Intervall'}), 400
    token = str(body.get('hubspot_token') or '').strip()
    if token and token != '••••••••':
        updates['hubspot_token'] = token
    if updates:
        db.set_settings(updates)
    return get_hubspot_settings()


@admin_bp.post('/api/admin/hubspot/test')
@admin_required
def test_hubspot():
    import hubspot
    return jsonify(hubspot.test_connection())


@admin_bp.post('/api/admin/hubspot/sync')
@admin_required
def sync_hubspot():
    import hubspot
    return jsonify(hubspot.sync())


# ── API-Keys (Ingest) ────────────────────────────────────────────────────────

@admin_bp.get('/api/admin/api-keys')
@admin_required
def list_api_keys():
    return jsonify(db.get_api_keys(None))


@admin_bp.post('/api/admin/api-keys')
@admin_required
def create_api_key():
    body = request.get_json(silent=True) or {}
    name = (body.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    scope = str(body.get('scope') or 'ingest').strip()
    if scope not in ('ingest', 'mcp-read', 'mcp-write'):
        return jsonify({'error': 'Unbekannter Schlüssel-Typ'}), 400
    token    = secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(token.encode()).hexdigest()
    entry    = db.create_api_key(name, key_hash, token[:8], scope=scope)
    entry['scope'] = scope
    entry['token'] = token   # Klartext nur in dieser einen Response
    return jsonify(entry), 201


@admin_bp.delete('/api/admin/api-keys/<kid>')
@admin_required
def delete_api_key(kid):
    db.delete_api_key(kid)
    return jsonify({'ok': True})


# ── API-Dokumentation (Ingest-Schnittstelle) ─────────────────────────────────
# Quelle der Wahrheit ist API_INGEST.md im App-Verzeichnis (liegt im Docker-
# Image) — so zeigt jeder Deploy automatisch den zur Version passenden Stand.

@admin_bp.get('/api/admin/api-doc')
@admin_required
def get_api_doc():
    # ?lang=en liefert die englische Fassung (API_INGEST.en.md); fehlt sie, gilt die deutsche.
    en = str(request.args.get('lang') or '').lower().startswith('en')
    path = API_DOC_MD_EN if en and API_DOC_MD_EN.exists() else API_DOC_MD
    if not path.exists():
        return jsonify({'error': 'API_INGEST.md nicht gefunden (fehlt im Image?).'}), 404
    if request.args.get('download'):
        return send_file(path, as_attachment=True,
                         download_name=path.name, mimetype='text/markdown')
    return jsonify({'markdown': path.read_text(encoding='utf-8'), 'lang': 'en' if path == API_DOC_MD_EN else 'de',
                    'mtime': datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec='seconds')})


# ── Auswertung: Aufgaben-Anlagen ─────────────────────────────────────────────

@admin_bp.get('/api/admin/task-creations')
@admin_required
def task_creations():
    try:
        days = min(365, max(1, int(request.args.get('days', 30))))
    except ValueError:
        days = 30
    since = (datetime.now() - timedelta(days=days)).isoformat()
    return jsonify({'days': days, **db.get_task_creations(since)})


# ── Login-Historie ───────────────────────────────────────────────────────────

@admin_bp.get('/api/admin/online-users')
@admin_required
def online_users():
    return jsonify({'users': db.get_online_users(10)})


@admin_bp.get('/api/admin/login-history')
@admin_required
def login_history():
    user_id = request.args.get('user_id', '')
    if not user_id:
        return jsonify({'rows': []})
    try:
        limit = min(500, max(1, int(request.args.get('limit', 200))))
    except ValueError:
        limit = 200
    return jsonify({'rows': db.get_login_history(user_id, limit)})


# ── Datenbank-Einblick (read-only, Admin) ────────────────────────────────────
# Nur-Lese-Sicht auf die Rohdaten. Kein freies SQL, keine Änderungen — Korrektur
# läuft über die Fach-Tabs bzw. den dokumentierten Server-Weg (INSTALL.md).

@admin_bp.get('/api/admin/db/tables')
@admin_required
def db_tables():
    return jsonify({'tables': db.list_table_counts()})


@admin_bp.get('/api/admin/db/rows')
@admin_required
def db_rows():
    table = request.args.get('table', '')
    try:
        limit  = int(request.args.get('limit', 50))
        offset = int(request.args.get('offset', 0))
    except ValueError:
        limit, offset = 50, 0
    # Spaltenfilter als JSON {"Spalte": "Text"} — gedeckelt, Werte werden in db.py geprüft
    try:
        filters = json.loads(request.args.get('filters') or '{}')
    except ValueError:
        return jsonify({'error': 'Ungültiger Filter'}), 400
    if not isinstance(filters, dict) or len(filters) > 80:
        return jsonify({'error': 'Ungültiger Filter'}), 400
    filters = {str(k)[:100]: str(v)[:200] for k, v in filters.items()}
    try:
        data = db.get_table_rows(table, limit=limit, offset=offset,
                                 q=request.args.get('q', '')[:200], filters=filters,
                                 sort=request.args.get('sort', '')[:100],
                                 desc=request.args.get('dir') == 'desc')
    except ValueError:
        return jsonify({'error': 'Unbekannte Tabelle'}), 400
    return jsonify({'table': table, 'limit': max(1, min(limit, 200)),
                    'offset': max(0, offset), **data})


# ── Sicherung & Rücksicherung (Admin) ────────────────────────────────────────
# Die Sicherungsdateien liegen im Daten-Volume unter /data/backups und werden vom
# nächtlichen `backup`-Service und von hier aus gemeinsam genutzt. Zurückgesichert
# wird über die SQLite-Backup-API (backup.restore_from) — kein Dateitausch, kein
# Container-Neustart nötig. Siehe INSTALL.md §6.

_MAX_RESTORE_BYTES = config.MAX_RESTORE_BYTES   # 1 GB


def _finde_sicherung(name):
    """Dateinamen gegen die tatsächliche Liste prüfen — nur exakte Treffer.

    Bewusst kein Pfad-Zusammenbauen aus Benutzereingaben: was nicht in
    list_backups() steht, existiert für diese Routen nicht.
    """
    if any(b['name'] == name for b in backup.list_backups()):
        return backup.BACKUP_DIR / name
    return None


@admin_bp.get('/api/admin/backups')
@admin_required
def list_backups():
    return jsonify({'backups': backup.list_backups(), 'project_files': db.project_files_size(),
                    'keep_days': backup.KEEP_DAYS,
                    'keep_manual': backup.KEEP_MANUAL})


@admin_bp.post('/api/admin/backups')
@admin_required
def create_backup():
    try:
        pfad = backup.make_backup('manuell')
    except Exception as e:
        return jsonify({'error': f'Sicherung fehlgeschlagen ({type(e).__name__}).'}), 500
    if not pfad:
        return jsonify({'error': 'Keine Datenbank gefunden.'}), 500
    offsite.push_async(pfad)   # no-op, wenn die externe Kopie nicht eingerichtet ist
    return jsonify({'backup': next((b for b in backup.list_backups()
                                    if b['name'] == pfad.name), {'name': pfad.name})})


@admin_bp.get('/api/admin/backups/<name>')
@admin_required
def download_backup(name):
    pfad = _finde_sicherung(name)
    if not pfad:
        return jsonify({'error': 'Sicherung nicht gefunden.'}), 404
    return send_file(pfad, as_attachment=True, download_name=name,
                     mimetype='application/octet-stream')


@admin_bp.delete('/api/admin/backups/<name>')
@admin_required
def delete_backup(name):
    pfad = _finde_sicherung(name)
    if not pfad:
        return jsonify({'error': 'Sicherung nicht gefunden.'}), 404
    pfad.unlink()
    return jsonify({'ok': True, 'backups': backup.list_backups()})


def _ruecksichern(kandidat, quelle):
    """Gemeinsamer Kern beider Restore-Wege.

    Reihenfolge ist Absicht: erst prüfen, dann eine Sicherheitskopie des aktuellen
    Standes, dann erst überschreiben. Danach hebt init_db() eine ältere
    zurückgesicherte DB per _migrate() auf den aktuellen Schemastand.

    Der Überschreib-Teil läuft im **Wartungsfenster** (`backup.maintenance`): neue
    Anfragen bekommen 503, Hintergrundjobs verlieren den Datenbankzugriff, bis der Stand
    wieder konsistent ist. Scheitert `init_db()` (Migration) nach der Kopie, wird die
    Sicherheitskopie zurückgespielt — der Ablauf endet nie in einem halben Zustand.
    """
    try:
        backup.pruefe_sicherung(kandidat)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    try:
        window = backup.maintenance.window()
        window.__enter__()
    except backup.MaintenanceBusy as e:
        return jsonify({'error': str(e), 'code': 'maintenance_busy'}), 409
    try:
        try:
            sicherheitskopie = backup.make_backup('vor-restore')
        except Exception as e:
            return jsonify({'error': f'Sicherheitskopie fehlgeschlagen — abgebrochen '
                                     f'({type(e).__name__}).'}), 500

        try:
            backup.restore_from(kandidat)
        except Exception as e:
            return jsonify({'error': f'Rücksicherung fehlgeschlagen ({type(e).__name__}). '
                                     f'Der bisherige Stand liegt unverändert vor.'}), 500

        try:
            db.init_db()
            # Alle Sitzungen entwerten: die zurückgesicherte DB kennt die user_id aus dem
            # Cookie womöglich nicht — und ihre session_version kann zufällig passen.
            db.bump_all_session_versions()
        except Exception as e:
            # Migration der zurückgesicherten DB gescheitert → Rückweg auf den Stand
            # vor dem Restore, damit das System in einem bekannten Zustand bleibt.
            name = sicherheitskopie.name if sicherheitskopie else ''
            print(f'admin: init_db nach Restore gescheitert ({type(e).__name__}: {e}) — '
                  f'Rückweg auf {name}', flush=True)
            try:
                if not sicherheitskopie:
                    raise RuntimeError('keine Sicherheitskopie')
                backup.restore_from(sicherheitskopie)
                db.init_db()
            except Exception as e2:
                return jsonify({'error': f'Die Sicherung ließ sich nicht aktivieren '
                                         f'({type(e).__name__}) und der automatische Rückweg '
                                         f'scheiterte ({type(e2).__name__}). Bitte manuell aus '
                                         f'„{name}" zurücksichern.',
                                'code': 'restore_rollback_failed'}), 500
            session.clear()
            return jsonify({'error': f'Die Sicherung ließ sich nicht aktivieren '
                                     f'({type(e).__name__}) — der bisherige Stand wurde '
                                     f'wiederhergestellt.',
                            'code': 'restore_migration_failed', 'abmelden': True}), 500
    finally:
        window.__exit__(None, None, None)

    session.clear()
    return jsonify({'ok': True, 'quelle': quelle, 'abmelden': True,
                    'sicherheitskopie': sicherheitskopie.name if sicherheitskopie else ''})


@admin_bp.post('/api/admin/restore')
@admin_required
def restore_backup():
    name = str((request.get_json(silent=True) or {}).get('name') or '')
    pfad = _finde_sicherung(name)
    if not pfad:
        return jsonify({'error': 'Sicherung nicht gefunden.'}), 404
    return _ruecksichern(pfad, name)


@admin_bp.post('/api/admin/restore/upload')
@admin_required
def restore_upload():
    if (request.content_length or 0) > _MAX_RESTORE_BYTES:
        return jsonify({'error': 'Die Datei ist zu groß (maximal 1 GB).'}), 413
    f = request.files.get('file')
    if not f:
        return jsonify({'error': 'Keine Datei übermittelt.'}), 400

    # In DATA_DIR zwischenspeichern (gleiches Dateisystem wie die DB, und werkzeug
    # streamt beim save — die Datei landet nicht komplett im Arbeitsspeicher).
    tmp = config.DATA_DIR / f'restore-upload-{secrets.token_hex(8)}.tmp'
    try:
        f.save(str(tmp))
        if tmp.stat().st_size > _MAX_RESTORE_BYTES:
            return jsonify({'error': 'Die Datei ist zu groß (maximal 1 GB).'}), 413
        if offsite.is_encrypted_file(tmp):
            # Verschlüsselte Kopie: Passphrase aus dem Formular, sonst die hinterlegte. Bei einer
            # Neuinstallation (Notfall) ist die hinterlegte nicht da → Feld im Dialog.
            pw = (request.form.get('passphrase') or '').strip() or offsite.load_config().get('offsite_passphrase', '')
            if not pw:
                return jsonify({'error': 'Die Sicherung ist verschlüsselt — bitte die Passphrase angeben.',
                                'code': 'passphrase_required'}), 400
            plain = config.DATA_DIR / f'restore-plain-{secrets.token_hex(8)}.tmp'
            try:
                offsite.decrypt_file(tmp, plain, pw)
            except offsite.OffsiteError as e:
                plain.unlink(missing_ok=True)
                return jsonify({'error': str(e), 'code': 'passphrase_wrong'}), 400
            except ImportError:
                plain.unlink(missing_ok=True)
                return jsonify({'error': 'Entschlüsselung nicht verfügbar (Bibliothek fehlt).'}), 500
            tmp.unlink()
            tmp = plain
        return _ruecksichern(tmp, f.filename or 'Upload')
    finally:
        if tmp.exists():
            tmp.unlink()


# ── Externe Kopie (WebDAV / S3 / SFTP) + Abruf-Schnittstelle ───────────────────

def _offsite_public(cfg):
    """Konfiguration für den Client — Geheimnisse nie im Klartext, nur ob sie gesetzt sind."""
    out = {k.replace('offsite_', ''): cfg.get(k, '') for k in offsite.PLAIN_KEYS}
    out.update(has_secret=bool(cfg.get('offsite_secret')), has_privkey=bool(cfg.get('offsite_privkey')),
               has_passphrase=bool(cfg.get('offsite_passphrase')), hostkey=cfg.get('offsite_hostkey', ''),
               configured=offsite.is_configured(cfg))
    # Issue #6: liegt eine Kopie außer Haus? Externer Speicher aktiv ODER ein aktiver
    # Abruf-Schlüssel (dann holt ein fremdes Programm die Sicherung ab).
    out['has_fetch_key'] = any(k.get('active', 1) for k in db.get_api_keys('backup'))
    out['offsite_ok'] = bool((cfg.get('offsite_enabled') == '1' and out['configured'])
                             or out['has_fetch_key'])
    try:
        out['last'] = json.loads(cfg.get('offsite_last_result') or 'null')
    except ValueError:
        out['last'] = None
    return out


@admin_bp.get('/api/admin/offsite')
@admin_required
def get_offsite():
    return jsonify(_offsite_public(offsite.load_config()))


@admin_bp.put('/api/admin/offsite')
@admin_required
def update_offsite():
    b = request.get_json(silent=True) or {}
    cur = offsite.load_config()
    typ = str(b.get('type') or '').strip()
    if typ and typ not in offsite.TYPES:
        return jsonify({'error': 'Unbekannter Speichertyp.'}), 400
    url = str(b.get('url') or '').strip()[:300]
    if typ == 'sftp':
        url = url.replace('sftp://', '').strip('/')
    elif url and not url.lower().startswith(('http://', 'https://')):
        url = 'https://' + url
    if typ in ('webdav',) and not url:
        return jsonify({'error': 'Bitte die WebDAV-Adresse eintragen.'}), 400
    if typ == 'sftp' and not url:
        return jsonify({'error': 'Bitte den SFTP-Server eintragen.'}), 400
    try:
        port = int(b.get('port') or 0) if typ == 'sftp' else 0
    except (TypeError, ValueError):
        return jsonify({'error': 'Port muss eine Zahl sein.'}), 400
    if port < 0 or port > 65535:
        return jsonify({'error': 'Port muss zwischen 1 und 65535 liegen.'}), 400
    path = '/'.join(s for s in str(b.get('path') or '').replace('\\', '/').split('/')
                    if s and s not in ('.', '..'))[:200]
    upd = {
        'offsite_enabled': '1' if b.get('enabled') else '0',
        'offsite_type': typ, 'offsite_url': url, 'offsite_port': str(port or ''),
        'offsite_user': str(b.get('user') or '').strip()[:200],
        'offsite_bucket': str(b.get('bucket') or '').strip()[:100],
        'offsite_region': str(b.get('region') or '').strip()[:40],
        'offsite_path': path,
        'offsite_verify_tls': '0' if b.get('verify_tls') is False or b.get('verify_tls') == '0' else '1',
        'offsite_encrypt': '1' if b.get('encrypt') else '0',
    }
    for field, key, cap in (('secret', 'offsite_secret', 1000), ('privkey', 'offsite_privkey', 12000)):
        val = str(b.get(field) or '').strip()
        if val:
            upd[key] = val[:cap]
    if b.get('clear_privkey'):
        upd['offsite_privkey'] = ''
    pw = str(b.get('passphrase') or '').strip()
    if pw:
        if len(pw) < 8:
            return jsonify({'error': 'Die Passphrase braucht mindestens 8 Zeichen.'}), 400
        upd['offsite_passphrase'] = pw[:200]
    if upd['offsite_encrypt'] == '1' and not (pw or cur.get('offsite_passphrase')):
        return jsonify({'error': 'Für die Verschlüsselung bitte eine Passphrase festlegen.'}), 400
    # Anderer Server → gemerkter SFTP-Host-Schlüssel gilt nicht mehr
    if (typ, url, upd['offsite_port']) != (cur['offsite_type'], cur['offsite_url'], cur['offsite_port']):
        upd['offsite_hostkey'] = ''
    db.set_settings(upd)
    return jsonify(_offsite_public(offsite.load_config()))


@admin_bp.post('/api/admin/offsite/test')
@admin_required
def test_offsite():
    b = request.get_json(silent=True) or {}
    if b.get('reset_hostkey'):
        db.set_settings({'offsite_hostkey': ''})
    try:
        return jsonify(offsite.test())
    except ImportError as e:
        return jsonify({'ok': False, 'message': f'Benötigte Bibliothek fehlt ({e.name}).'})


@admin_bp.post('/api/admin/offsite/push')
@admin_required
def push_offsite():
    """Überträgt eine vorhandene Sicherung (Name) oder die neueste jetzt an den externen Speicher."""
    name = str((request.get_json(silent=True) or {}).get('name') or '')
    pfad = _finde_sicherung(name) if name else None
    if not pfad:
        liste = backup.list_backups()
        pfad = backup.BACKUP_DIR / liste[0]['name'] if liste else None
    if not pfad:
        return jsonify({'ok': False, 'message': 'Noch keine Sicherung vorhanden.'}), 404
    cfg = offsite.load_config()
    return jsonify(offsite.push(pfad, {**cfg, 'offsite_enabled': '1'}))


@admin_bp.get('/api/admin/backup-keys')
@admin_required
def list_backup_keys():
    return jsonify(db.get_api_keys('backup'))


@admin_bp.post('/api/admin/backup-keys')
@admin_required
def create_backup_key():
    name = ((request.get_json(silent=True) or {}).get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    token = secrets.token_urlsafe(32)
    entry = db.create_api_key(name, hashlib.sha256(token.encode()).hexdigest(), token[:8], 'backup')
    entry['token'] = token   # Klartext nur in dieser einen Antwort
    return jsonify(entry), 201


@admin_bp.delete('/api/admin/backup-keys/<kid>')
@admin_required
def delete_backup_key(kid):
    db.delete_api_key(kid, 'backup')
    return jsonify({'ok': True})


def _newest_backup():
    liste = backup.list_backups()
    return liste[0] if liste else None


@backup_pull_bp.get('/backup-api/status')
@api_key_required(scope='backup')
def pull_status():
    """Metadaten der neuesten Sicherung — zum Prüfen, ob sich ein Abruf lohnt."""
    b = _newest_backup()
    if not b:
        return jsonify({'error': 'Noch keine Sicherung vorhanden.'}), 404
    sha = hashlib.sha256()
    with open(backup.BACKUP_DIR / b['name'], 'rb') as f:
        for blk in iter(lambda: f.read(1024 * 1024), b''):
            sha.update(blk)
    cfg = offsite.load_config()
    enc = offsite.encryption_on(cfg)
    out = {**b, 'sha256': sha.hexdigest(), 'encrypted': enc, 'app_version': config.APP_VERSION}
    if not enc:
        # Unverschlüsselt enthält die Kopie Passwort-Hashes und Zugangstoken — Warnung für
        # den Abrufer; Verschlüsselung aktiviert der Admin unter Datensicherung → Externer Speicher.
        out['warning'] = ('Unverschlüsselte Sicherung: enthält Passwort-Hashes und Tokens. '
                          'Verschlüsselung unter Datensicherung → Externer Speicher aktivieren.')
    return jsonify(out)


@backup_pull_bp.get('/backup-api/latest')
@api_key_required(scope='backup')
def pull_latest():
    """Lädt die neueste Sicherung. Ist die Verschlüsselung aktiviert (Datensicherung →
    Externer Speicher), kommt die Datei ausschließlich verschlüsselt (`.db.enc`)."""
    from flask import after_this_request
    b = _newest_backup()
    if not b:
        return jsonify({'error': 'Noch keine Sicherung vorhanden.'}), 404
    pfad = backup.BACKUP_DIR / b['name']
    cfg = offsite.load_config()
    name, cleanup = b['name'], None
    if offsite.encryption_on(cfg):
        try:
            pfad, name, cleanup = offsite.prepare_upload(pfad, cfg)
        except Exception as e:   # noqa: BLE001
            return jsonify({'error': f'Verschlüsselung fehlgeschlagen ({type(e).__name__}).'}), 500
        @after_this_request
        def _aufraeumen(resp):
            cleanup.unlink(missing_ok=True)
            return resp
    resp = send_file(pfad, as_attachment=True, download_name=name, mimetype='application/octet-stream')
    resp.headers['X-Backup-Name'] = b['name']
    resp.headers['X-Backup-Created'] = b['created']
    resp.headers['X-Backup-Encrypted'] = '1' if cleanup else '0'
    return resp


# ── Konfigurations-Export/-Import (Benutzer + globale Einstellungen, ohne Geheimnisse) ──
# Bewusst KEIN vollständiger Klon: keine Aufgaben, Kunden oder Zeiten (dafür ist die
# .db-Sicherung da) und keine Geheimnisse — die Datei soll gefahrlos ablegbar sein.

_CFG_TYP     = 'plan-and-dispatch-konfiguration'
_CFG_VERSION = 1

# Aus dem Export ausgenommen: Geheimnisse + instanzgebundene bzw. gefährliche Werte.
# ticket_number_next ist der wichtigste Fall — importiert auf eine laufende
# Installation würde er den Nummernkreis zurückdrehen und Ticketnummern doppeln.
_CFG_SETTINGS_EXCLUDED = set(db._DB_SECRET_SETTINGS) | set(offsite.ALL_KEYS) | {
    'company_logo',          # bis ~500 KB Binärdaten, in Sekunden neu hochgeladen
    'agent_dispatch_owner',  # user_id, installationsspezifisch
    'agent_dispatch_fail_streak', 'agent_dispatch_paused',   # Laufzustand
    'hubspot_last_sync',
    'hubspot_last_modified_sync',
    'hubspot_customers_last_sync',
    'hubspot_last_result',   # Laufprotokoll, installationsspezifisch
    'outlook_public_url',    # hostabhängig
    'app_public_url',        # hostabhängig
    'outlook_manifest_rev',  # gehört zur Adresse dieser Installation
    'outlook_blocklist_v2',  # Migrationsmarker
    'task_schedule_backfilled',  # Migrationsmarker
    'terms_accepted',
    'terms_accepted_migrated',
    'estimate_guide_seeded',
    'milestone_golive_seeded',   # Migrationsmarker (v2.166)
    'milestone_texts_neutral',   # Migrationsmarker (v2.235)
    'perm_v2_migrated',          # Migrationsmarker (v2.170)
    'ticket_number_next',
}

# Benutzerfelder, die übertragen werden (username/password_hash bleiben außen vor)
_CFG_USER_FLAGS  = ('is_admin', 'app_see_foreign', 'web_see_foreign', 'may_edit_master_data',
                    'may_plan', 'read_only', 'may_delete_tasks', 'may_birdview',
                    'assign_override', *db.ASSIGN_RIGHTS)
_CFG_USER_TEXTS  = ('employee_role', 'language', 'vis_scope', 'email')


def _cfg_settings():
    return {k: v for k, v in db.get_settings().items()
            if k not in _CFG_SETTINGS_EXCLUDED}


def _cfg_wert_ok(key, value):
    default = str(config.AI_DEFAULTS.get(key, ''))
    if not re.fullmatch(r'\d+(\.\d+)?', default):
        return True
    return bool(re.fullmatch(r'\d{1,6}([.,]\d{1,6})?', value.strip()))


def _cfg_erlaubte_keys():
    """Schlüssel, die ein Import schreiben darf — exakt die, die ein Export liefert.

    Bewusst symmetrisch zu _cfg_settings(): sonst käme ein Wert zwar in die Datei,
    ließe sich aber nicht zurückspielen.
    """
    return (set(config.AI_DEFAULTS) | set(db.get_settings())) - _CFG_SETTINGS_EXCLUDED


@admin_bp.get('/api/admin/config-export')
@admin_required
def config_export():
    teams     = {t['id']: t['name'] for t in db.get_teams()}
    locations = {l['id']: l['name'] for l in db.get_locations()}

    def namen(ids, tabelle):
        return [tabelle[i] for i in (ids or '').split(',') if i.strip() and i.strip() in tabelle]

    benutzer = []
    for u in db.get_users():
        voll = db.get_user(u['id']) or {}
        eintrag = {'username': voll.get('username', '')}
        eintrag.update({k: bool(voll.get(k)) for k in _CFG_USER_FLAGS})
        eintrag.update({k: voll.get(k) or '' for k in _CFG_USER_TEXTS})
        # Sichtbarkeiten als NAMEN — IDs zeigen auf einer anderen Installation
        # auf andere Teams/Standorte
        eintrag['sichtbare_teams']     = namen(voll.get('visible_teams'), teams)
        eintrag['sichtbare_standorte'] = namen(voll.get('visible_locations'), locations)
        eintrag['kunden_sehen']        = voll.get('customer_scope') or ''
        eintrag['kunden_standorte']    = namen(voll.get('customer_locations'), locations)
        eintrag['stufe_teams']         = namen(voll.get('scope_teams'), teams)
        layout = db.get_user_settings(u['id'])
        eintrag['wochenbriefing'] = briefings.settings_from(layout)
        eintrag['board_layout'] = {k: v for k, v in layout.items()
                                   if k in config.USER_SETTING_KEYS}
        benutzer.append(eintrag)

    dok = {
        'typ':         _CFG_TYP,
        'version':     _CFG_VERSION,
        'app_version': config.APP_VERSION,
        'erstellt_am': datetime.now().isoformat(timespec='seconds'),
        'benutzer':    benutzer,
        'einstellungen': _cfg_settings(),
    }
    daten = json.dumps(dok, indent=2, ensure_ascii=False).encode('utf-8')
    return send_file(BytesIO(daten), as_attachment=True,
                     download_name=f'plan-and-dispatch-konfiguration-{date.today():%Y-%m-%d}.json',
                     mimetype='application/json')


@admin_bp.post('/api/admin/config-import')
@admin_required
def config_import():
    """Konfiguration einspielen. `dry_run` liefert nur die Vorschau.

    Grundsätze: nie löschen, nie den importierenden Admin herabstufen, nie ohne
    Admin enden, und nur Schlüssel schreiben, die auch exportiert würden.
    """
    body    = request.get_json(silent=True) or {}
    dry_run = bool(body.get('dry_run'))
    daten   = body.get('daten')
    if not isinstance(daten, dict):
        return jsonify({'error': 'Keine Konfigurationsdaten übermittelt.'}), 400
    if daten.get('typ') != _CFG_TYP:
        return jsonify({'error': 'Das ist keine Plan-and-Dispatch-Konfigurationsdatei.'}), 400
    try:
        version = int(daten.get('version') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Das ist keine Plan-and-Dispatch-Konfigurationsdatei.'}), 400
    if version > _CFG_VERSION:
        return jsonify({'error': 'Die Datei stammt aus einer neueren App-Version.'}), 400

    teams     = {t['name'].casefold(): t['id'] for t in db.get_teams()}
    locations = {l['name'].casefold(): l['id'] for l in db.get_locations()}
    unbek_teams, unbek_orte = set(), set()

    def ids(namen, tabelle, sammler):
        treffer = []
        for n in namen or []:
            key = str(n).casefold()
            if key in tabelle:
                treffer.append(tabelle[key])
            else:
                sammler.add(str(n))
        return ','.join(treffer)

    benutzer = [b for b in (daten.get('benutzer') or []) if isinstance(b, dict)
                and str(b.get('username') or '').strip()]

    neu, aktualisiert = [], []
    for b in benutzer:
        (aktualisiert if db.get_user_by_username(str(b['username']).strip()) else neu).append(
            str(b['username']).strip())

    erlaubt = _cfg_erlaubte_keys()
    einstellungen = {k: str(v) for k, v in (daten.get('einstellungen') or {}).items()
                     if k in erlaubt}
    # Zahlenfelder (laut Vorgabe) müssen Zahlen bleiben — „abc“ als ai_timeout legte die KI lahm
    ungueltig = sorted(k for k, v in einstellungen.items() if not _cfg_wert_ok(k, v))
    for k in ungueltig:
        del einstellungen[k]

    # Vorschau: Sichtbarkeitsnamen einmal durchrechnen, damit die Warnung stimmt
    for b in benutzer:
        ids(b.get('sichtbare_teams'), teams, unbek_teams)
        ids(b.get('sichtbare_standorte'), locations, unbek_orte)
        ids(b.get('kunden_standorte'), locations, unbek_orte)

    vorschau = {'neu': neu, 'aktualisiert': aktualisiert,
                'einstellungen': len(einstellungen),
                'ungueltige_einstellungen': ungueltig,
                'unbekannte_teams': sorted(unbek_teams),
                'unbekannte_standorte': sorted(unbek_orte)}
    if dry_run:
        return jsonify({'dry_run': True, **vorschau})

    # Muss vor dem Schreiben feststehen: nur wenn das eigene Konto noch existiert,
    # kann die Regel „der importierende Admin bleibt Admin" greifen — und nur dann
    # ist garantiert, dass am Ende überhaupt jemand Administrator ist.
    eigene_id = session.get('user_id')
    if not db.get_user(eigene_id):
        return jsonify({'error': 'Ihr Benutzerkonto existiert nicht mehr — bitte neu anmelden.'}), 403

    passwoerter = {}
    for b in benutzer:
        name      = str(b['username']).strip()
        vorhanden = db.get_user_by_username(name)
        felder = {k: (1 if b.get(k) else 0) for k in _CFG_USER_FLAGS if k in b}
        felder.update({k: str(b.get(k) or '') for k in _CFG_USER_TEXTS if k in b})
        if 'sichtbare_teams' in b:
            felder['visible_teams'] = ids(b['sichtbare_teams'], teams, unbek_teams)
        if 'sichtbare_standorte' in b:
            felder['visible_locations'] = ids(b['sichtbare_standorte'], locations, unbek_orte)
        if b.get('kunden_sehen') in auth.CUSTOMER_SCOPES:
            felder['customer_scope'] = b['kunden_sehen']
        if 'kunden_standorte' in b:
            felder['customer_locations'] = ids(b['kunden_standorte'], locations, unbek_orte)
        if 'stufe_teams' in b:
            felder['scope_teams'] = ids(b['stufe_teams'], teams, unbek_teams)
        if felder.get('vis_scope') and felder['vis_scope'] not in db.VIS_SCOPES:
            felder['vis_scope'] = ''
        # Datei vor v2.170: „keine Fremdeinträge" (App oder Web) = Stufe „nur eigene"
        if 'vis_scope' not in b and ('app_see_foreign' in b or 'web_see_foreign' in b) \
                and not (b.get('app_see_foreign', True) and b.get('web_see_foreign', True)):
            felder['vis_scope'] = 'self'

        if vorhanden:
            # Der importierende Admin darf sich nicht selbst aussperren
            if vorhanden['id'] == eigene_id:
                felder['is_admin'] = 1
            db.update_user(vorhanden['id'], felder)
            uid = vorhanden['id']
        else:
            klartext = secrets.token_urlsafe(12)
            angelegt = db.create_user(name, generate_password_hash(klartext),
                                      bool(b.get('is_admin')))
            uid = angelegt['id']
            felder['must_change_password'] = 1
            felder.pop('is_admin', None)
            db.update_user(uid, felder)
            passwoerter[name] = klartext

        layout = {k: str(v)[:5000] for k, v in (b.get('board_layout') or {}).items()
                  if k in config.USER_SETTING_KEYS}
        if layout:
            db.set_user_settings(uid, layout)
        wb = b.get('wochenbriefing')
        if isinstance(wb, dict):
            try:
                briefings.save_settings(uid, wb.get('mode'), wb.get('days'), by_admin=True)
            except briefings.BriefingError:
                pass   # unbrauchbarer Eintrag: Benutzer bleibt auf seinem Stand

    if not db.count_admins():
        return jsonify({'error': 'Import abgebrochen: danach gäbe es keinen Administrator mehr.'}), 400

    if einstellungen:
        db.set_settings(einstellungen)

    return jsonify({'ok': True, **vorschau, 'passwoerter': passwoerter})
