# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konto-Sicherheit: Einladungslink (Magic Link), Passwort vergessen, Zwei-Faktor-Anmeldung, App-Passwörter
und die Admin-Einstellungen für das Mailkonto (Microsoft 365, Gmail, SMTP)."""
import logging
import secrets
import threading
import time
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import auth
import db
import mailer
import twofa
from auth import admin_required, login_required

account_bp = Blueprint('account', __name__)
log = logging.getLogger(__name__)

INVITE_HOURS = 72
RESET_HOURS = 1
RESET_PER_USER = 3    # Mails je Konto und Stunde
RESET_PER_IP = 10     # Anfragen je IP und Stunde
TRUST_DAYS = 30
TRUST_COOKIE = 'pnd_trusted'
APP_PASSWORD_MAX = 10


def _secret():
    return current_app.config['SECRET_KEY']


def _body():
    return request.get_json(silent=True) or {}


def _error(message, status=400, **extra):
    return jsonify({'error': message, **extra}), status


# ── Prüfungen für die Anmeldung (auth.login, outlook.login) ──────────────────

def app_password_ok(user, password):
    """App-Passwort statt Kennwort + Code (iOS-App, Outlook-Add-in). Nur bei aktiver 2FA."""
    if not user or not user.get('totp_enabled') or not password:
        return False
    row = db.find_auth_token('apppw', twofa.code_hash(password))
    if not row or row['user_id'] != user['id']:
        return False
    db.touch_auth_token(row['id'])
    return True


def second_factor_ok(user, code):
    """TOTP-Code oder Wiederherstellungscode; beides wird dabei verbraucht."""
    secret = twofa.decrypt(_secret(), user.get('totp_secret') or '')
    step = twofa.matching_step(secret, code) if secret else None
    if step is not None:
        return db.use_totp_step(user['id'], step)
    if len(twofa.normalize_code(code)) < 12:
        return False
    row = db.find_auth_token('recovery', twofa.code_hash(code))
    return bool(row and row['user_id'] == user['id']
                and db.delete_auth_token(row['id'], user['id'], 'recovery'))


def trusted_device(user):
    """ID des gemerkten Geräts, mit dem die Anfrage kommt, sonst None."""
    raw = request.cookies.get(TRUST_COOKIE, '')
    row = db.find_auth_token('trusted', auth.hash_token(raw)) if raw else None
    if (not row or row['user_id'] != user['id']
            or row['sv'] != (user.get('session_version') or 0)):
        return None
    db.touch_auth_token(row['id'])
    return row['id']


def _device_name(user_agent):
    ua = user_agent or ''
    browser = next((name for mark, name in (
        ('Edg', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('FxiOS', 'Firefox'),
        ('Chrome/', 'Chrome'), ('CriOS', 'Chrome'), ('Safari/', 'Safari')) if mark in ua), '')
    system = next((name for mark, name in (
        ('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'),
        ('Mac OS X', 'macOS'), ('Linux', 'Linux')) if mark in ua), '')
    return ' · '.join(x for x in (browser, system) if x) or ua[:60] or '?'


def remember_device(response, user):
    raw = secrets.token_urlsafe(32)
    device_id = db.add_auth_token(
        user['id'], 'trusted', auth.hash_token(raw),
        name=_device_name(request.headers.get('User-Agent', '')),
        sv=user.get('session_version') or 0,
        expires_at=(datetime.now() + timedelta(days=TRUST_DAYS)).isoformat())
    response.set_cookie(TRUST_COOKIE, raw, max_age=TRUST_DAYS * 86400, httponly=True,
                        samesite='Lax', path='/api/login',
                        secure=current_app.config.get('SESSION_COOKIE_SECURE', False))
    return device_id


# ── Eigene 2FA ───────────────────────────────────────────────────────────────

def _me():
    return db.get_user(session['user_id'])


def _password_check(user):
    """Vor jeder Änderung an der 2FA das Kennwort erneut — mit derselben Sperre wie beim
    Anmelden. None = in Ordnung, sonst die Fehlerantwort."""
    key = auth._lockout_key(user['username'])
    wait = max(auth._lockout_active(key), auth._user_lock_active(user['username']))
    if wait:
        return _error(f'Zu viele Fehlversuche — bitte {wait} Sekunden warten', 429)
    if not check_password_hash(user['password_hash'], str(_body().get('password') or '')):
        auth._lockout_fail(key)
        auth._user_lock_fail(user['username'])
        return _error('Aktuelles Passwort ist falsch')
    return None


def _end_other_sessions(user_id):
    updated = db.bump_session_version(user_id)
    session['sv'] = updated.get('session_version') or 0
    session.pop('td', None)   # die eigene Sitzung soll den Wechsel überleben


def _new_recovery_codes(user_id):
    db.delete_auth_tokens(user_id, 'recovery')
    codes = [twofa.random_code(3) for _ in range(twofa.RECOVERY_COUNT)]
    for code in codes:
        db.add_auth_token(user_id, 'recovery', twofa.code_hash(code))
    return codes


@account_bp.get('/api/me/2fa')
@login_required
def status():
    user = _me()
    return jsonify({'enabled': bool(user.get('totp_enabled')),
                    'recovery_left': len(db.get_auth_tokens(user['id'], 'recovery')),
                    'app_passwords': db.get_auth_tokens(user['id'], 'apppw'),
                    'devices': [{**d, 'current': d['id'] == session.get('td')}
                                for d in db.get_auth_tokens(user['id'], 'trusted')
                                if d['sv'] == (user.get('session_version') or 0)]})


@account_bp.post('/api/me/2fa/recovery-codes')
@login_required
def renew_recovery_codes():
    user = _me()
    if not user.get('totp_enabled'):
        return _error('Die Zwei-Faktor-Anmeldung ist nicht aktiv.', 409)
    failed = _password_check(user)
    if failed:
        return failed
    return jsonify({'recovery_codes': _new_recovery_codes(user['id'])})


@account_bp.delete('/api/me/2fa/devices/<int:device_id>')
@login_required
def delete_device(device_id):
    """Gemerktes Gerät abmelden: Seine Sitzung endet (auth.validate_session prüft
    session['td']), und es braucht beim nächsten Mal wieder den Code."""
    if not db.delete_auth_token(device_id, session['user_id'], 'trusted'):
        return _error('Nicht gefunden', 404)
    return jsonify({'ok': True})


@account_bp.post('/api/me/2fa/setup')
@login_required
def setup():
    user = _me()
    if user.get('totp_enabled'):
        return _error('Die Zwei-Faktor-Anmeldung ist bereits aktiv.', 409)
    failed = _password_check(user)
    if failed:
        return failed
    secret = twofa.new_secret()
    db.set_totp_pending(user['id'], twofa.encrypt(_secret(), secret))
    uri = twofa.otpauth_uri(secret, user['username'])
    return jsonify({'secret': secret, 'uri': uri, 'qr': twofa.qr_data_url(uri)})


@account_bp.post('/api/me/2fa/enable')
@login_required
def enable():
    user = _me()
    enc = user.get('totp_pending') or ''
    secret = twofa.decrypt(_secret(), enc)
    if user.get('totp_enabled') or not secret:
        return _error('Bitte die Einrichtung neu starten.', 409)
    step = twofa.matching_step(secret, _body().get('code'))
    if step is None:
        return _error('Der Code stimmt nicht. Uhrzeit am Telefon prüfen.')
    db.enable_totp(user['id'], enc, step)
    db.delete_auth_tokens(user['id'], 'trusted', 'apppw')
    codes = _new_recovery_codes(user['id'])
    # Bisherige Sitzungen und Geräte-Tokens entstanden ohne zweiten Faktor
    db.delete_client_tokens_for_user(user['id'])
    _end_other_sessions(user['id'])
    return jsonify({'recovery_codes': codes})


@account_bp.post('/api/me/2fa/disable')
@login_required
def disable():
    user = _me()
    failed = _password_check(user)
    if failed:
        return failed
    db.reset_totp(user['id'])
    _end_other_sessions(user['id'])
    return jsonify({'ok': True})


@account_bp.post('/api/me/2fa/app-passwords')
@login_required
def create_app_password():
    user = _me()
    if not user.get('totp_enabled'):
        return _error('App-Passwörter gibt es nur mit aktiver Zwei-Faktor-Anmeldung.', 409)
    failed = _password_check(user)
    if failed:
        return failed
    name = str(_body().get('name') or '').strip()[:60]
    if not name:
        return _error('Bitte einen Namen für das Gerät angeben.')
    if len(db.get_auth_tokens(user['id'], 'apppw')) >= APP_PASSWORD_MAX:
        return _error(f'Höchstens {APP_PASSWORD_MAX} App-Passwörter.')
    password = twofa.random_code(4)
    db.add_auth_token(user['id'], 'apppw', twofa.code_hash(password), name=name)
    return jsonify({'password': password}), 201


@account_bp.delete('/api/me/2fa/app-passwords/<int:token_id>')
@login_required
def delete_app_password(token_id):
    user = _me()
    if not db.delete_auth_token(token_id, user['id'], 'apppw'):
        return _error('Nicht gefunden', 404)
    # Das Gerät soll wirklich draußen sein: Sitzungen und Add-in-Tokens mit beenden
    db.delete_client_tokens_for_user(user['id'])
    _end_other_sessions(user['id'])
    return jsonify({'ok': True})


@account_bp.delete('/api/admin/users/<user_id>/2fa')
@admin_required
def admin_reset(user_id):
    if not db.get_user(user_id):
        return _error('Benutzer nicht gefunden', 404)
    db.reset_totp(user_id)
    db.delete_client_tokens_for_user(user_id)
    updated = db.bump_session_version(user_id)
    if user_id == session.get('user_id'):
        session['sv'] = updated.get('session_version') or 0
        session.pop('td', None)
    return jsonify({'ok': True})


# ── Mailkonto ────────────────────────────────────────────────────────────────

def mail_provider(s):
    """Gewählter Versandweg. Ohne Auswahl (vor 2.216 eingerichtet) gilt Microsoft 365."""
    return s.get('mail_provider') or ('m365' if s.get('mail_client_id') else 'none')


def mail_config():
    """Angaben des gewählten Versandwegs für mailer.send."""
    s = db.get_settings()
    provider = mail_provider(s)
    if provider == 'm365':
        return {'provider': provider, **m365_config()}
    if provider == 'gmail':
        return {'provider': provider, 'host': mailer.GMAIL_HOST, 'port': mailer.GMAIL_PORT,
                'security': 'starttls', 'user': s.get('mail_gmail_user', ''),
                'password': twofa.decrypt(_secret(), s.get('mail_gmail_password', '')),
                'sender': s.get('mail_gmail_user', '')}
    if provider == 'smtp':
        return {'provider': provider, 'host': s.get('mail_smtp_host', ''),
                'port': int(s.get('mail_smtp_port') or 587),
                'security': s.get('mail_smtp_security') or 'starttls', 'user': s.get('mail_smtp_user', ''),
                'password': twofa.decrypt(_secret(), s.get('mail_smtp_password', '')),
                'sender': s.get('mail_smtp_sender', '')}
    return {'provider': 'none'}


def m365_config():
    """App-Registrierung in Entra ID. Nutzt auch der Kalender, unabhängig vom Versandweg."""
    s = db.get_settings()
    return {'tenant': s.get('mail_tenant_id', ''), 'client_id': s.get('mail_client_id', ''),
            'client_secret': twofa.decrypt(_secret(), s.get('mail_client_secret', '')),
            'sender': s.get('mail_sender', '')}


def public_url():
    """Fest eingestellte Adresse für Links in Mails — NIE aus dem Host-Header."""
    s = db.get_settings()
    return (s.get('app_public_url') or s.get('outlook_public_url') or '').rstrip('/')


def invite_ready():
    return mailer.ready(mail_config()) and bool(public_url())


@account_bp.get('/api/admin/mail-settings')
@admin_required
def get_mail_settings():
    s = db.get_settings()
    cfg = m365_config()
    return jsonify({'provider': mail_provider(s),
                    'gmail_user': s.get('mail_gmail_user', ''),
                    'has_gmail_password': bool(twofa.decrypt(_secret(), s.get('mail_gmail_password', ''))),
                    **{k: s.get('mail_' + k, '') for k in ('smtp_host', 'smtp_user', 'smtp_sender')},
                    'smtp_port': s.get('mail_smtp_port') or '587',
                    'smtp_security': s.get('mail_smtp_security') or 'starttls',
                    'has_smtp_password': bool(twofa.decrypt(_secret(), s.get('mail_smtp_password', ''))),
                    'tenant_id': cfg['tenant'], 'client_id': cfg['client_id'],
                    'sender': cfg['sender'], 'public_url': s.get('app_public_url', ''),
                    'effective_url': public_url(),
                    'has_secret': bool(cfg['client_secret']), 'ready': invite_ready()})


@account_bp.put('/api/admin/mail-settings')
@admin_required
def put_mail_settings():
    body = _body()
    updates = {}
    fields = {'tenant_id': 'mail_tenant_id', 'client_id': 'mail_client_id',
              'sender': 'mail_sender', 'public_url': 'app_public_url', 'provider': 'mail_provider',
              'gmail_user': 'mail_gmail_user', 'smtp_host': 'mail_smtp_host', 'smtp_port': 'mail_smtp_port',
              'smtp_security': 'mail_smtp_security', 'smtp_user': 'mail_smtp_user',
              'smtp_sender': 'mail_smtp_sender'}
    for key, setting in fields.items():
        if key in body:
            updates[setting] = str(body[key] or '').strip()[:300]
    for setting in ('mail_tenant_id', 'mail_client_id'):
        if updates.get(setting) and not mailer.TENANT_RE.match(updates[setting]):
            return _error('Mandanten- und Anwendungs-ID: nur Buchstaben, Ziffern, Punkt, Strich.')
    for setting in ('mail_sender', 'mail_gmail_user', 'mail_smtp_sender'):
        if updates.get(setting) and not mailer.valid_address(updates[setting]):
            return _error('Absender ist keine gültige E-Mail-Adresse.')
    problem = _smtp_problem(updates)
    if problem:
        return _error(problem)
    url = updates.get('app_public_url', '').rstrip('/')
    if url and not (url.startswith(('https://', 'http://')) and ' ' not in url
                    and '#' not in url and '?' not in url):
        return _error('Die Adresse muss mit https:// oder http:// beginnen.')
    if 'app_public_url' in updates:
        updates['app_public_url'] = url
    if body.get('client_secret'):   # leer = gespeichertes Geheimnis behalten
        updates['mail_client_secret'] = twofa.encrypt(_secret(), str(body['client_secret']).strip())
    before = db.get_settings()
    for field, owners in (('gmail_password', ('mail_gmail_user',)),
                          ('smtp_password', ('mail_smtp_host', 'mail_smtp_user'))):
        value = str(body.get(field) or '')
        if field == 'gmail_password':
            value = ''.join(value.split())   # Google zeigt es in Vierergruppen
        if value:
            updates['mail_' + field] = twofa.encrypt(_secret(), value)
        elif any(k in updates and updates[k] != before.get(k, '') for k in owners):
            # Ein gespeichertes Passwort geht nie an einen anderen Server oder ein anderes Konto
            updates['mail_' + field] = ''
    if updates:
        db.set_settings(updates)
    return get_mail_settings()


def _smtp_problem(updates):
    if 'mail_provider' in updates and updates['mail_provider'] not in mailer.PROVIDERS:
        return 'Unbekannter Versandweg.'
    if updates.get('mail_smtp_host') and not mailer.HOST_RE.match(updates['mail_smtp_host']):
        return 'SMTP-Server: nur den Servernamen eintragen, z. B. smtp.firma.de.'
    port = updates.get('mail_smtp_port')
    if port and not (port.isascii() and port.isdigit() and 1 <= int(port) <= 65535):
        return 'Der Port muss eine Zahl von 1 bis 65535 sein.'
    if updates.get('mail_smtp_security') and updates['mail_smtp_security'] not in mailer.SECURITIES:
        return 'Unbekannte Verschlüsselung.'
    s = {**db.get_settings(), **updates}
    if s.get('mail_smtp_security') == 'none' and s.get('mail_smtp_user') and s.get('mail_provider') == 'smtp':
        return ('Ohne Verschlüsselung wird kein Passwort übertragen. '
                'STARTTLS oder SSL/TLS wählen oder den Benutzernamen leer lassen.')
    return ''


@account_bp.post('/api/admin/mail-test')
@admin_required
def mail_test():
    to = str(_body().get('to') or '').strip()
    if not mailer.valid_address(to):
        return _error('Bitte eine gültige Empfängeradresse angeben.')
    try:
        mailer.send(mail_config(), to, 'Plan and Dispatch: Testmail',
                    'Das Mailkonto ist richtig eingerichtet.')
    except mailer.MailError as e:
        # 400 statt 502: Cloudflare ersetzt 502-Antworten durch eine eigene Fehlerseite
        log.warning('Testmail fehlgeschlagen: %s', e)
        return _error(str(e))
    return jsonify({'ok': True})


# ── Einladungslink ───────────────────────────────────────────────────────────

_MAIL_TEXTS = {
    ('invite', 'de'): ('Dein Zugang zu Plan and Dispatch',
                       'Hallo,\n\nfür dich gibt es einen Zugang. Benutzername: {name}\n\n'
                       'Passwort festlegen (einmalig, {hours} Stunden gültig):\n{link}\n'),
    ('invite', 'en'): ('Your Plan and Dispatch account',
                       'Hello,\n\nthere is an account for you. Username: {name}\n\n'
                       'Set your password (single use, valid for {hours} hours):\n{link}\n'),
    ('reset', 'de'): ('Neues Passwort für Plan and Dispatch',
                      'Hallo,\n\nfür dein Konto {name} wurde ein neues Passwort angefordert.\n\n'
                      'Neues Passwort festlegen (einmalig, {hours} Stunde gültig):\n{link}\n\n'
                      'Warst du das nicht, ignoriere diese Mail. Dein Passwort bleibt unverändert.\n'),
    ('reset', 'en'): ('New password for Plan and Dispatch',
                      'Hello,\n\na new password was requested for your account {name}.\n\n'
                      'Set a new password (single use, valid for {hours} hour):\n{link}\n\n'
                      'If this was not you, ignore this email. Your password stays unchanged.\n'),
}


def _send_link(user, kind, hours):
    """Einmal-Link ausgeben und mailen. Wirft MailError."""
    if not mailer.valid_address(user.get('email')):
        raise mailer.MailError('Beim Benutzer fehlt eine gültige E-Mail-Adresse.')
    if not invite_ready():
        raise mailer.MailError('Mailkonto oder öffentliche Adresse ist nicht eingerichtet '
                               '(Admin → Benutzer → E-Mail).')
    raw = secrets.token_urlsafe(32)
    db.add_auth_token(user['id'], kind, auth.hash_token(raw),
                      expires_at=(datetime.now() + timedelta(hours=hours)).isoformat())
    # Token im Fragment: landet weder in Server- noch in Proxy-Protokollen
    link = f'{public_url()}/invite#{raw}'
    subject, text = _MAIL_TEXTS[kind, 'de' if user.get('language') == 'de' else 'en']
    try:
        mailer.send(mail_config(), user['email'], subject,
                    text.format(name=user['username'], hours=hours, link=link))
    except mailer.MailError as e:
        log.warning('Mail (%s) an Benutzer %s fehlgeschlagen: %s', kind, user['id'], e)
        raise


def send_invite(user):
    db.delete_auth_tokens(user['id'], 'invite')   # ältere Einladungen verfallen
    _send_link(user, 'invite', INVITE_HOURS)


# ── Passwort vergessen ───────────────────────────────────────────────────────

_reset_lock = threading.Lock()
_reset_times = {}   # Schlüssel → Zeitpunkte der letzten Stunde (1 Worker, wie auth._fail_state)


def _reset_allowed(key, limit):
    now = time.time()
    with _reset_lock:
        for k in [k for k, v in _reset_times.items() if v[-1] < now - 3600]:
            del _reset_times[k]
        times = [t for t in _reset_times.get(key, []) if t > now - 3600]
        if len(times) >= limit:
            return False
        _reset_times[key] = times + [now]
        return True


def _in_background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def _process_forgot(app, login):
    """Im Hintergrund: Die Antwort ist schon weg, ihre Dauer verrät also kein Konto."""
    with app.app_context():
        user = db.get_user_by_username(login)
        if not user:
            matches = db.get_users_by_email(login)
            user = matches[0] if len(matches) == 1 else None
        if not user or not user.get('email') or not _reset_allowed(('user', user['id']), RESET_PER_USER):
            return
        try:
            _send_link(user, 'reset', RESET_HOURS)
        except mailer.MailError:
            pass   # steht im Log


@account_bp.get('/api/password/forgot')
def forgot_available():
    return jsonify({'available': invite_ready()})


@account_bp.post('/api/password/forgot')
def forgot():
    """Antwortet immer gleich, egal ob es das Konto gibt (kein Enumerations-Orakel)."""
    login = str(_body().get('login') or '').strip()[:200]
    if not login:
        return _error('Bitte Benutzername oder E-Mail-Adresse eingeben.')
    if not _reset_allowed(('ip', auth.client_ip()), RESET_PER_IP):
        return _error('Zu viele Anfragen — bitte später erneut versuchen.', 429)
    if invite_ready():
        _in_background(_process_forgot, current_app._get_current_object(), login)
    return jsonify({'ok': True})


@account_bp.post('/api/admin/users/<user_id>/invite')
@admin_required
def invite(user_id):
    user = db.get_user(user_id)
    if not user:
        return _error('Benutzer nicht gefunden', 404)
    try:
        send_invite(user)
    except mailer.MailError as e:
        return _error(str(e))
    return jsonify({'ok': True})


@account_bp.get('/invite')
def invite_page():
    from pageutil import render_page
    response = render_page('invite.html')
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def _invited_user():
    raw = str(_body().get('token') or '')
    row = None
    if raw:
        token_hash = auth.hash_token(raw)
        row = db.find_auth_token('invite', token_hash) or db.find_auth_token('reset', token_hash)
    user = db.get_user(row['user_id']) if row else None
    return (row, user) if user else (None, None)


_INVITE_INVALID = 'Der Link ist ungültig, abgelaufen oder wurde schon benutzt.'


@account_bp.post('/api/invite/check')
def invite_check():
    _, user = _invited_user()
    if not user:
        return _error(_INVITE_INVALID, 404)
    return jsonify({'username': user['username']})


@account_bp.post('/api/invite/accept')
def invite_accept():
    """Erst dieses POST verbraucht den Link — ein Mail-Scanner, der ihn nur öffnet, nicht."""
    row, user = _invited_user()
    if not user:
        return _error(_INVITE_INVALID, 404)
    password = str(_body().get('password') or '')
    problem = auth.password_problem(password)
    if problem:
        return _error(problem)
    if not db.delete_auth_token(row['id'], user['id'], row['kind']):
        return _error(_INVITE_INVALID, 404)
    db.update_user(user['id'], {'password_hash': generate_password_hash(password),
                                'must_change_password': 0})
    if user['is_admin']:
        db.clear_initial_admin_password()
    db.delete_client_tokens_for_user(user['id'])
    db.delete_auth_tokens(user['id'], 'apppw', 'invite', 'reset')
    if not user.get('totp_enabled'):
        # Wer sich ausgesperrt hat, soll sich gleich anmelden können. Mit 2FA bleibt die
        # Sperre: Sonst ließen sich über neue Links weitere Codes raten.
        auth._lockout_clear(auth._lockout_key(user['username']))
        auth._user_lock_clear(user['username'])
    db.bump_session_version(user['id'])
    session.clear()
    return jsonify({'ok': True})   # 2FA bleibt bestehen: danach normal anmelden

