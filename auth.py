# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import base64
import hashlib
import ipaddress
import json
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from flask import Blueprint, Response, g, jsonify, redirect, request, session, send_file
from werkzeug.security import check_password_hash, generate_password_hash

import config
import db
import skills as skills_mod

PAGES_DIR = Path(__file__).parent / 'pages'

# Rechtsdokumente (Markdown, im Repo-/App-Wurzelverzeichnis, per Dockerfile ins Image kopiert).
# Ausgeliefert über GET /api/legal/<doc> — gerendert im „Über diese App"-Dialog (Impressum,
# Lizenzbedingungen, fremde Bestandteile) und im Erst-Login-Onboarding (Lizenzbedingungen).
_APP_ROOT = Path(__file__).parent
LEGAL_DOCS = {
    'terms':     'LICENSE-AND-NOTICES.md',
    'license':   'LICENSE',   # amtlicher AGPL-Text, unverändert
    'impressum': 'Impressum.md',
    'thirdparty': 'THIRD-PARTY-NOTICES.md',
}
# Deutsche Fassungen (maßgeblich bleibt die englische; gleiche Abschnitte: tests/test_legal.py)
LEGAL_DOCS_DE = {'terms': 'LICENSE-AND-NOTICES.de.md'}

auth_bp = Blueprint('auth', __name__)


# ── Login-Lockout ────────────────────────────────────────────────────────────
# In-Memory (1 gunicorn-Worker → ein Prozess, siehe CLAUDE.md); Neustart setzt
# die Sperren zurück — bewusst simpel, es geht nur ums Ausbremsen von
# Passwort-Raten. Zwei Zähler:
#   (benutzername, client-ip) — 5 Fehlversuche → 5 Minuten Sperre für genau dieses Paar.
#   ('*', client-ip)          — 20 Fehlversuche über beliebige Benutzernamen → die IP
#                               ist 5 Minuten gesperrt (bremst Password-Spraying).
# Die IP kommt aus client_ip(), NICHT aus remote_addr: hinter Caddy/cloudflared ist
# remote_addr immer die Proxy-Adresse, der Schlüssel wäre dann faktisch nur der
# Benutzername — und jeder könnte jeden aussperren.

_LOCK_MAX_FAILS = 5      # Fehlversuche bis zur Sperre (Benutzer + IP)
_LOCK_MAX_IP    = 20     # Fehlversuche bis zur Sperre (IP über alle Benutzer)
_LOCK_SECONDS   = 300    # Sperrdauer
_fail_lock  = threading.Lock()
_fail_state = {}         # key → {'fails': n, 'until': ts, 'ts': letzter Versuch}


def _lockout_key(username):
    return (username.lower(), client_ip() or '?')


def _ip_key(key):
    return ('*', key[1])


def _lockout_active(key):
    """Restsperre in Sekunden, 0 = nicht gesperrt."""
    now = time.time()
    with _fail_lock:
        until = max((_fail_state.get(k) or {}).get('until', 0) for k in (key, _ip_key(key)))
    return int(until - now) + 1 if until > now else 0


def _lockout_fail(key):
    now = time.time()
    with _fail_lock:
        # Aufräumen, damit die Map nicht unbegrenzt wächst
        if len(_fail_state) > 500:
            cutoff = now - _LOCK_SECONDS
            for k in [k for k, v in _fail_state.items() if v['until'] < now and v['ts'] < cutoff]:
                del _fail_state[k]
        for k, limit in ((key, _LOCK_MAX_FAILS), (_ip_key(key), _LOCK_MAX_IP)):
            st = _fail_state.setdefault(k, {'fails': 0, 'until': 0, 'ts': now})
            # Zähler verfällt nach einer ruhigen Sperrdauer, sonst summieren sich
            # vereinzelte Tippfehler über Tage zu einer Sperre.
            if now - st['ts'] > _LOCK_SECONDS:
                st['fails'] = 0
            st['fails'] += 1
            st['ts'] = now
            if st['fails'] >= limit:
                st['fails'] = 0
                st['until'] = now + _LOCK_SECONDS


def _lockout_clear(key):
    with _fail_lock:
        _fail_state.pop(key, None)


# Dritte Sperre: nur pro Benutzername, OHNE IP. Die IP-Schlüssel oben sind über
# X-Forwarded-For fälschbar, wenn kein TRUSTED_PROXIES gesetzt ist — dieser Zähler
# nicht. Gilt bewusst für das Konto selbst (10 Fehlversuche → 5 Min.).
_LOCK_MAX_USER = 10


def _user_lock_key(username):
    return ('user', (username or '').lower())


def _user_lock_active(username):
    now = time.time()
    with _fail_lock:
        until = (_fail_state.get(_user_lock_key(username)) or {}).get('until', 0)
    return int(until - now) + 1 if until > now else 0


def _user_lock_fail(username):
    now = time.time()
    k = _user_lock_key(username)
    with _fail_lock:
        st = _fail_state.setdefault(k, {'fails': 0, 'until': 0, 'ts': now})
        if now - st['ts'] > _LOCK_SECONDS:
            st['fails'] = 0
        st['fails'] += 1
        st['ts'] = now
        if st['fails'] >= _LOCK_MAX_USER:
            st['fails'] = 0
            st['until'] = now + _LOCK_SECONDS


def _user_lock_clear(username):
    with _fail_lock:
        _fail_state.pop(_user_lock_key(username), None)


# Vergleichs-Hash für unbekannte Benutzernamen: die Antwort braucht dann genauso lange
# wie bei einem falschen Passwort, sonst verrät die Laufzeit, welche Namen existieren.
_DUMMY_HASH = None


def password_ok(user, password):
    """Passwort prüfen — auch ohne Benutzer mit gleichem Rechenaufwand."""
    global _DUMMY_HASH
    if user:
        return check_password_hash(user['password_hash'], password)
    if _DUMMY_HASH is None:
        _DUMMY_HASH = generate_password_hash('timing-dummy')
    check_password_hash(_DUMMY_HASH, password or '')
    return False


def _is_private(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_private or a.is_loopback or a.is_link_local


def _parse_proxy_list(entries):
    nets = []
    for e in entries:
        try:
            nets.append(ipaddress.ip_network(e, strict=False))
        except ValueError:
            print(f'auth: TRUSTED_PROXIES-Eintrag ignoriert (kein IP/CIDR): {e!r}', flush=True)
    return nets


_TRUSTED_NETS = _parse_proxy_list(config.TRUSTED_PROXIES)


def is_trusted_proxy(ip):
    """Gilt diese Adresse als eigener Proxy (Caddy/cloudflared)? Mit TRUSTED_PROXIES nur
    die dort gelisteten Netze, sonst — wie bisher — jede private/Loopback-Adresse."""
    if not _TRUSTED_NETS:
        return _is_private(ip)
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in _TRUSTED_NETS)


def client_ip():
    """Reale Client-IP — die EINZIGE Stelle, die X-Forwarded-For auswertet.

    X-Forwarded-For wird nur geglaubt, wenn die Anfrage von einem vertrauenswürdigen Proxy
    kommt (`is_trusted_proxy`). Dann zählt der LETZTE Eintrag, der selbst kein eigener Proxy
    ist: den hat der eigene Proxy angehängt, alles davor kann der Client frei hineinschreiben.
    Direkter Zugriff (:5050 aus dem Internet) → remote_addr."""
    remote = request.remote_addr or ''
    xff = request.headers.get('X-Forwarded-For', '')
    if not xff or not is_trusted_proxy(remote):
        return remote
    hops = [h.strip() for h in xff.split(',') if h.strip()]
    for hop in reversed(hops):
        # Ohne feste Liste gilt „privat" als Proxy (LAN-Clients bleiben dann sichtbar bis zum
        # ersten nicht-privaten Hop); mit Liste zählt nur, was dort steht.
        if not is_trusted_proxy(hop):
            return hop
    # Nur Proxy-/private Adressen (LAN-Zugriff über Caddy) → der Client ist der erste Eintrag
    return hops[0] if hops else remote


# ── Decorators ───────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Nicht angemeldet'}), 401
            # Ziel merken (z.B. /?task=… aus dem Outlook-Add-in), damit der Direktlink
            # die Anmeldung überlebt. Nur für die Board-Startseite — mehr braucht es nicht.
            if request.path == '/' and request.query_string:
                return redirect('/login?' + urlencode(
                    {'next': '/?' + request.query_string.decode('utf-8', 'ignore')}))
            return redirect('/login')
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Nicht angemeldet'}), 401
            return redirect('/login')
        if not session.get('is_admin'):
            return jsonify({'error': 'Keine Admin-Berechtigung'}), 403
        return f(*args, **kwargs)
    return wrapper


def can_plan(user):
    """Darf der Benutzer Aufgaben planen? Einzige Stelle für diese Frage: Admins und
    Benutzer mit dem Häkchen „Planer" (`may_plan`). Gilt für Planer-Hinweise (Glocke
    „manuell zu planen", Agent-Fehler), KI-/Auto-Dispatch, Planung/Abwesenheit für
    andere Mitarbeiter und alle Überbuchungs-Freigaben. `user` = users-Zeile."""
    return bool(user and (user.get('is_admin') or user.get('may_plan')))


def can_import_orders(user):
    """„Auftrag einlesen": Admins, Planer und wer mindestens ein Projekt als Owner führt."""
    if not user or is_read_only(user):
        return False
    if can_plan(user):
        return True
    own = user.get('employee_role') or ''
    return bool(own) and any((p.get('owner_role') or '') == own for p in db.get_projects())


def can_delete_tasks(user):
    """Aufgaben löschen: Admins und Benutzer mit dem Häkchen „Aufgaben löschen"."""
    return bool(user and (user.get('is_admin') or user.get('may_delete_tasks')))


def can_birdview(user):
    """Birdview-Übersicht (Management, unternehmensweit): Admins und Benutzer mit dem
    Häkchen „Birdview" (`may_birdview`). Eigenes Recht, unabhängig von Planer/Löschen."""
    return bool(user and (user.get('is_admin') or user.get('may_birdview')))


def is_read_only(user):
    """„Nur lesen": Admins nie (Admin impliziert alle Rechte)."""
    return bool(user and user.get('read_only') and not user.get('is_admin'))


def _member_team(user):
    """(Mitarbeiter-Rolle, Team-Zeile oder None) des verknüpften Mitarbeiters."""
    own = (user.get('employee_role') or '').strip()
    emp = db.get_employees().get(own) if own else None
    tid = (emp or {}).get('team_id') or ''
    team = next((t for t in db.get_teams() if t['id'] == tid), None) if tid else None
    return (own if emp else ''), team


def vis_scope(user):
    """Effektive Sichtbarkeitsstufe (Berechtigungen v2): (Stufe, Set zusätzlicher Team-IDs).
    Benutzer-Abweichung › Team-Wert › 'all'. Die Team-IDs gelten nur für die Stufe `teams`.
    Admins: ('all', set())."""
    if not user or user.get('is_admin'):
        return 'all', set()
    if (user.get('vis_scope') or '') in db.VIS_SCOPES:
        return user['vis_scope'], {x for x in (user.get('scope_teams') or '').split(',') if x}
    _, team = _member_team(user)
    if team and (team.get('vis_scope') or '') in db.VIS_SCOPES:
        return team['vis_scope'], {x for x in (team.get('visible_teams') or '').split(',') if x}
    return 'all', set()


CUSTOMER_SCOPES = ('', 'own', 'selected')


def customer_locations(user):
    """Standorte, deren Kunden der Benutzer sieht: None = alle, sonst Menge von Standort-IDs
    (leer = nur Kunden, die für alle Standorte gelten). Admins: None."""
    if not user:
        return set()
    scope = user.get('customer_scope') or ''
    if user.get('is_admin') or not scope:
        return None
    if scope == 'own':
        emp = db.get_employees().get(user.get('employee_role') or '') or {}
        return {emp.get('location_id') or ''} - {''}
    return {x for x in (user.get('customer_locations') or '').split(',') if x}


def customer_visible(allowed, *rows):
    """rows = Kunde und optional die Adresse. Jede Zeile mit `location_ids` engt weiter ein;
    sichtbar, wenn danach noch ein Standort des Benutzers übrig ist."""
    if allowed is None:
        return True
    limits = [set(r['location_ids'].split(',')) for r in rows if r and r.get('location_ids')]
    return not limits or bool(set(allowed).intersection(*limits))


def assign_rights(user):
    """Zuweisungsrechte (Berechtigungen v2): None = unbeschränkt (Admins, Planer und
    Benutzer ohne Mitarbeiter-Verknüpfung — ohne „ich" gibt es kein Nehmen/Abgeben),
    sonst {Recht: bool} für db.ASSIGN_RIGHTS. Quelle: eigene Rechte am Benutzer
    (`assign_override`) › Team › alle an. Umhängen zwischen Dritten regelt
    routes.assign_allowed (nur Planer)."""
    if not user or can_plan(user):
        return None
    own, team = _member_team(user)
    if not own:
        return None
    src = user if user.get('assign_override') else (team or {})
    return {r: bool(src.get(r, 1)) for r in db.ASSIGN_RIGHTS}


def reassign_locked(user):
    """Kompatibilität (iOS-App, /api/me): True, sobald dem Benutzer irgendein
    Zuweisungsrecht fehlt — die App beschränkt dann konservativ auf Eingang und eigene
    Spalte; die genaue Prüfung macht immer der Server (routes._assign_ok)."""
    rights = assign_rights(user)
    return rights is not None and not all(rights.values())


def current_user():
    """users-Zeile der laufenden Anfrage (von validate_session in g abgelegt)."""
    return getattr(g, 'current_user', None) or db.get_user(session.get('user_id') or '') or {}


def planner_required(f):
    """KI-/Auto-Dispatch und andere Planer-Aktionen: Admins + Planer (`can_plan`)."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            return jsonify({'error': 'Nicht angemeldet'}), 401
        if not can_plan(current_user()):
            return jsonify({'error': 'Nur Planer dürfen Aufgaben automatisch verteilen',
                            'code': 'not_planner'}), 403
        return f(*args, **kwargs)
    return wrapper


def birdview_required(f):
    """Birdview-Übersicht: Admins + Benutzer mit `may_birdview` (`can_birdview`)."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            return jsonify({'error': 'Nicht angemeldet'}), 401
        if not can_birdview(current_user()):
            return jsonify({'error': 'Keine Berechtigung für die Portfolio-Übersicht',
                            'code': 'not_birdview'}), 403
        return f(*args, **kwargs)
    return wrapper


def master_data_required(f):
    """Stammdaten-Pflege: Admins immer, Nicht-Admins nur mit may_edit_master_data.
    Flag wird frisch aus der DB gelesen, damit erteilte Rechte ohne Re-Login greifen."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Nicht angemeldet'}), 401
            return redirect('/login')
        if session.get('is_admin'):
            return f(*args, **kwargs)
        user = db.get_user(session['user_id']) or {}
        if user.get('may_edit_master_data'):
            return f(*args, **kwargs)
        return jsonify({'error': 'Keine Berechtigung für Stammdaten'}), 403
    return wrapper


def api_key_required(f=None, *, scope='ingest'):
    """Auth über X-API-Key — strikt getrennt von der Session-Auth. `scope` trennt die
    Schlüsselarten: 'ingest' (Schnittstellen, MCP) und 'backup' (nur Sicherungs-Abruf)."""
    def deco(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            raw = request.headers.get('X-API-Key', '')
            if raw:
                key_hash = hashlib.sha256(raw.encode()).hexdigest()
                if db.find_api_key_by_hash(key_hash, scope):
                    return func(*args, **kwargs)
            return jsonify({'error': 'Ungültiger API-Key'}), 401
        return wrapper
    return deco(f) if f else deco


# Passwort-Richtlinie (Audit): mindestens PASSWORD_MIN Zeichen, nicht trivial. Gilt für
# Selbstwechsel, Admin-Anlage und Admin-Reset gleichermaßen.
PASSWORD_MIN = 10
_TRIVIAL_PASSWORDS = {
    'passwort', 'password', 'passwort1234', 'password1234', 'admin', 'admin1234',
    'admin12345', '1234567890', '12345678910', 'qwertzuiop', 'qwertyuiop', 'geheim123',
    'willkommen', 'welcome1234', 'changeme123', 'letmein1234',
}


def password_problem(pw):
    """Fehlermeldung für ein zu schwaches Passwort, sonst ''."""
    pw = pw or ''
    if len(pw) < PASSWORD_MIN:
        return f'Passwort muss mindestens {PASSWORD_MIN} Zeichen haben'
    if pw.strip().lower() in _TRIVIAL_PASSWORDS or len(set(pw)) < 4:
        return 'Passwort ist zu einfach — bitte ein weniger naheliegendes wählen'
    return ''


def hash_token(raw):
    return hashlib.sha256(str(raw or '').encode()).hexdigest()


# Ein Client-Token verfällt, wenn es so lange nicht benutzt wurde. Wer das Add-in
# regelmäßig nutzt, bleibt angemeldet; ein vergessenes oder abgeflossenes Token stirbt.
TOKEN_IDLE_DAYS = 90


def token_expires_at(row):
    """Ablaufzeitpunkt (datetime) eines Token-Datensatzes."""
    ref = row.get('last_used_at') or row.get('created_at') or ''
    try:
        return datetime.fromisoformat(ref) + timedelta(days=TOKEN_IDLE_DAYS)
    except ValueError:
        return datetime.now()


def token_expired(row):
    return token_expires_at(row) <= datetime.now()


def client_token_required(f):
    """Auth für persönliche Client-Tokens (Outlook-Add-in): `Authorization: Bearer <token>`.

    Bewusst kein Session-Cookie: der Aufgabenbereich läuft als eingebetteter Rahmen in
    Outlook, dort werden Cookies mit SameSite=Lax nicht mitgeschickt. Das Token hängt
    an genau einem Benutzer — daran hängt „Aufgabe für mich". Der Benutzer landet für
    die Route in `g.token_user`, der Token-Datensatz in `g.token_row`."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        raw = header[7:].strip() if header[:7].lower() == 'bearer ' else ''
        if raw:
            row = db.find_client_token_by_hash(hash_token(raw))
            if row:
                if token_expired(row):
                    db.delete_client_token(row['id'])
                    return jsonify({'error': 'Anmeldung abgelaufen — bitte im Add-in neu '
                                             'anmelden', 'expired': True}), 401
                user = db.get_user(row['user_id'])
                if user:
                    db.touch_client_token(row['id'], row.get('last_used_at') or '')
                    g.token_row  = row
                    g.token_user = user
                    return f(*args, **kwargs)
                # Benutzer gelöscht → verwaistes Token entsorgen
                db.delete_client_token(row['id'])
        return jsonify({'error': 'Nicht angemeldet — bitte im Add-in neu anmelden'}), 401
    return wrapper


# ── Sitzungsgültigkeit gegen die Datenbank prüfen ────────────────────────────
# Rechte lagen bisher ausschließlich im signierten Cookie (bis zu 30 Tage
# gültig) — Herabstufung, Passwortwechsel oder Löschung eines Kontos wirkten
# dadurch erst nach Ablauf des Cookies, nie sofort (Audit 2026-10, bestätigt:
# ein herabgestufter/gelöschter Admin blieb über GET /api/admin/users aktiv).
# Lädt den Benutzer bei jeder Anfrage mit einer Sitzung einmal aus der DB,
# gleicht session['sv'] gegen users.session_version ab (s. db.bump_session_version)
# und frischt is_admin/username auf — eine Umbenennung oder ein Rechteentzug
# greift damit ohne Re-Login. Muss als ERSTER before_request laufen (app.py),
# vor enforce_password_change/touch_activity, die beide einen gültigen Benutzer
# voraussetzen. g.current_user spart diesen beiden den doppelten DB-Read.
# Der Einladungslink gilt unabhängig von einer Sitzung im selben Browser: eine abgelaufene
# würde sonst nach /login umleiten, ein offener Passwortzwang das Festlegen blockieren.
_INVITE_PATHS = ('/invite', '/api/invite/check', '/api/invite/accept', '/api/password/forgot')


def validate_session():
    uid = session.get('user_id')
    if not uid or request.path in _INVITE_PATHS:
        return None
    user = db.get_user(uid)
    # session['td'] = gemerktes Gerät (30 Tage): einzeln widerrufen ⇒ diese Sitzung endet
    if (not user or (session.get('sv') or 0) != (user.get('session_version') or 0)
            or (session.get('td') and not db.auth_token_valid(session['td'], uid))
            or (session.get('sid') and db.session_revoked(hash_token(session['sid'])))):
        session.clear()
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Sitzung abgelaufen — bitte neu anmelden'}), 401
        return redirect('/login')
    if not session.get('sid'):   # Sitzung von vor v2.221
        session['sid'] = secrets.token_urlsafe(16)
    session['is_admin'] = bool(user['is_admin'])
    session['username'] = user['username']
    g.current_user = user
    return None


# ── Herkunftsprüfung für schreibende Anfragen (CSRF) ─────────────────────────
# SameSite=Lax hält fremde Websites ab, aber nicht Seiten derselben Domain (andere
# Subdomains zählen als „same-site"). Browser senden bei POST/PUT/PATCH/DELETE immer
# Sec-Fetch-Site und/oder Origin — passt die Herkunft nicht, wird abgewiesen. Ohne
# beide Header (native App, curl, Skripte) gibt es nichts zu prüfen: Solche Clients
# sind kein Browser, der die Sitzung eines Opfers mitschicken könnte.
# Token-Pfade (kein Session-Cookie) sind ausgenommen. Neuer Token-Pfad ⇒ hier eintragen.
_ORIGIN_EXEMPT = ('/api/ingest/', '/mcp', '/api/outlook/', '/backup-api/', '/csp-report', '/calendar/')
_SAFE_METHODS = ('GET', 'HEAD', 'OPTIONS')


def enforce_same_origin():
    if request.method in _SAFE_METHODS or request.path.startswith(_ORIGIN_EXEMPT):
        return None
    sfs = (request.headers.get('Sec-Fetch-Site') or '').strip().lower()
    origin = (request.headers.get('Origin') or '').strip()
    bad = False
    if sfs and sfs not in ('same-origin', 'none'):
        bad = True
    elif origin:
        from urllib.parse import urlsplit
        try:
            host = urlsplit(origin).netloc.lower()
        except ValueError:
            host = ''
        bad = origin == 'null' or host != (request.host or '').lower()
    if not bad:
        return None
    print(f'cross-origin abgewiesen: {request.method} {request.path} '
          f'origin={origin[:100]!r} sec-fetch-site={sfs!r} ip={client_ip()}', flush=True)
    if request.path.startswith('/api/') or request.path.startswith('/mcp'):
        return jsonify({'error': 'Anfrage von fremder Herkunft abgewiesen.', 'code': 'cross_origin'}), 403
    return Response('Anfrage von fremder Herkunft abgewiesen.', status=403, mimetype='text/plain')


# ── Passwortwechsel serverseitig erzwingen ───────────────────────────────────
# Solange users.must_change_password gesetzt ist, sind nur die Endpunkte
# erlaubt, die der erzwungene Dialog braucht — der Zwang ist damit nicht mehr
# per direktem API-Aufruf umgehbar. Registriert als app.before_request.

# Harmlose Präferenz-Endpunkte bleiben auch bei erzwungenem Passwortwechsel erreichbar
# (Sprache/Theme sollen sich vor dem Wechsel einstellen lassen — sperren würde nur nerven).
_PW_CHANGE_ALLOWED = {'/api/me', '/api/change-password', '/api/logout', '/api/login',
                      '/api/set-language', '/api/user-settings', '/api/accept-terms'}


def enforce_password_change():
    p = request.path
    # /api/legal/* (Lizenz-/Impressum-Markdown) bleibt erreichbar: die Lizenzbedingungen
    # werden VOR dem erzwungenen Passwortwechsel angezeigt (Flag noch gesetzt).
    # /api/outlook/* läuft über Token-Auth ohne Session; der Passwortzwang wird dort
    # eigenständig geprüft (Anmeldung im Add-in wird abgelehnt, solange er offen ist).
    if (not p.startswith('/api/') or p in _PW_CHANGE_ALLOWED or p in _INVITE_PATHS
            or p.startswith('/api/ingest/') or p.startswith('/api/legal/')
            or p.startswith('/api/outlook/')):
        return None
    uid = session.get('user_id')
    if not uid:
        return None
    user = getattr(g, 'current_user', None) or db.get_user(uid)
    if user and user.get('must_change_password'):
        return jsonify({'error': 'Passwortwechsel erforderlich'}), 403
    return None


# ── „Nur lesen" serverseitig erzwingen ───────────────────────────────────────
# Benutzer mit read_only dürfen keine schreibenden /api/*-Aufrufe machen — außer
# eigene Zeiten/Kommentare (Eigentum prüfen die Routen selbst), persönliche
# Einstellungen/Benachrichtigungen, eigene Abwesenheit und reine KI-Texthilfen.
# Registriert als app.before_request (nach validate_session).
_READ_ONLY_ALLOWED = [re.compile(p) for p in (
    r'^/api/(login|logout|change-password|accept-terms|me/calendar-feed|me/avatar)$',
    r'^/api/(user-settings|set-language)$',
    r'^/api/me/(2fa|calendar)(/.*)?$',
    r'^/api/(invite/(check|accept)|password/forgot)$',
    r'^/api/(bell-notices|task-assignments)/(mark-seen|[^/]+)$',
    r'^/api/help/(ask|report)$',
    r'^/api/(ai/correct-text|briefing(/.*)?)$',
    r'^/api/tasks/[^/]+/(comments|time-entries)$',
    r'^/api/(comments|time-entries)/[^/]+$',
    r'^/api/absences(/[^/]+)?$',
)]


def enforce_read_only():
    p = request.path
    if (request.method in ('GET', 'HEAD', 'OPTIONS') or not p.startswith('/api/')
            or p.startswith('/api/ingest/') or p.startswith('/api/outlook/')
            or p.startswith('/api/admin/')):
        return None
    if not session.get('user_id'):
        return None
    if not is_read_only(current_user()):
        return None
    if any(rx.match(p) for rx in _READ_ONLY_ALLOWED):
        return None
    return jsonify({'error': 'Ihr Konto hat nur Leserechte', 'code': 'read_only'}), 403


# ── Aktivitätsverfolgung („Aktuell angemeldet") ──────────────────────────────
# Hält users.last_activity aktuell, gedrosselt: höchstens ein DB-Write pro
# Benutzer und _ACTIVITY_THROTTLE Sekunden (sonst 1 SQLite-Write je Request).
# In-Memory-Drossel ok, weil genau 1 gunicorn-Worker läuft (wie _fail_state);
# ein Neustart ist unkritisch (schlimmstenfalls ein zusätzlicher Write danach).
_ACTIVITY_THROTTLE = 60
_activity_lock = threading.Lock()
_activity_seen = {}   # user_id → monotonic-Zeit des letzten Writes


def touch_activity():
    uid = session.get('user_id')
    if not uid:
        return None
    now = time.monotonic()
    with _activity_lock:
        if now - _activity_seen.get(uid, 0) < _ACTIVITY_THROTTLE:
            return None
        _activity_seen[uid] = now
        if len(_activity_seen) > 1000:   # Deckel gegen unbegrenztes Wachstum
            for k in [k for k, v in _activity_seen.items()
                      if now - v > _ACTIVITY_THROTTLE * 5]:
                del _activity_seen[k]
    try:
        db.touch_user_activity(uid)
    except Exception:
        pass
    return None


# ── Routes ───────────────────────────────────────────────────────────────────

@auth_bp.get('/login')
def login_page():
    if session.get('user_id'):
        return redirect('/')
    from pageutil import render_page
    return render_page('login.html')


@auth_bp.post('/api/login')
def login():
    body = request.get_json(silent=True) or {}
    username = (body.get('username') or '').strip()
    password = body.get('password') or ''
    key  = _lockout_key(username)
    wait = max(_lockout_active(key), _user_lock_active(username))
    if wait:
        return jsonify({'error': f'Zu viele Fehlversuche — bitte {wait} Sekunden warten'}), 429
    user = db.get_user_by_username(username) if username else None
    ip, ua = client_ip(), request.headers.get('User-Agent', '')
    import account   # account importiert auth — deshalb erst hier
    code = str(body.get('code') or '').strip()
    by_app_password = account.app_password_ok(user, password)
    if not by_app_password and not password_ok(user, password):
        _lockout_fail(key)
        _user_lock_fail(username)
        db.log_login(user['id'] if user else '', username, 0, ip, ua)
        time.sleep(0.3)   # Brute-Force bremsen
        return jsonify({'error': 'Benutzername oder Passwort falsch'}), 401
    remember, device_id = False, None
    if user.get('totp_enabled') and not by_app_password:
        device_id = account.trusted_device(user)
    if user.get('totp_enabled') and not by_app_password and not device_id:
        # Die Sperre wird hier NICHT aufgehoben, sonst ließen sich Codes endlos raten.
        if not code:
            return jsonify({'error': 'Bitte den Code aus der Authenticator-App eingeben. '
                                     'In der iOS-App stattdessen ein App-Passwort verwenden.',
                            'code': 'otp_required'}), 401
        if not account.second_factor_ok(user, code):
            _lockout_fail(key)
            _user_lock_fail(username)
            db.log_login(user['id'], username, 0, ip, ua)
            time.sleep(0.3)
            return jsonify({'error': 'Der Code ist falsch oder wurde schon benutzt.',
                            'code': 'otp_invalid'}), 401
        remember = bool(body.get('remember'))
    _lockout_clear(key)
    _user_lock_clear(username)
    db.log_login(user['id'], user['username'], 1, ip, ua)
    session.permanent = True
    session['user_id']  = user['id']
    session['username'] = user['username']
    session['is_admin'] = bool(user['is_admin'])
    session['sv']        = user.get('session_version') or 0
    session['sid']       = secrets.token_urlsafe(16)   # einzeln sperrbar (Abmelden)
    response = jsonify({'ok': True, 'username': user['username'],
                        'is_admin': bool(user['is_admin'])})
    if remember:
        device_id = account.remember_device(response, user)
    session.pop('td', None)
    if device_id:
        session['td'] = device_id
    return response


@auth_bp.post('/api/logout')
def logout():
    if session.get('user_id') and session.get('sid'):
        db.revoke_session(hash_token(session['sid']))
    session.clear()
    return jsonify({'ok': True})


@auth_bp.get('/api/me')
@login_required
def me():
    user = db.get_user(session['user_id']) or {}
    # Prompt-Sprache noch nicht gewählt → Admin bekommt beim ersten Login den
    # Setup-Sprachdialog (setzt Presets + UI-Sprache). Nur für Admins relevant.
    settings = db.get_settings()
    prompt_setup_needed = (bool(session.get('is_admin'))
                           and not (settings.get('prompt_language') or ''))
    # Lizenzhinweise noch nicht bestätigt → Admin bekommt beim ersten Login den
    # Terms-Dialog (erster Onboarding-Schritt, vor Passwortwechsel + Sprachwahl).
    terms_needed = (bool(session.get('is_admin'))
                    and not (settings.get('terms_accepted') or ''))
    return jsonify({
        'username':             session.get('username', ''),
        'is_admin':             bool(session.get('is_admin')),
        'must_change_password': bool(user.get('must_change_password')),
        'employee_role':        user.get('employee_role') or '',
        # Sichtbarkeitsstufe (Berechtigungen v2). app/web_see_foreign bleiben für die
        # iOS-App abgeleitet erhalten: false = Stufe „nur eigene".
        'vis_scope':            vis_scope(user)[0],
        # Standorte, deren Kunden sichtbar sind; null = alle
        'customer_locations':   None if customer_locations(user) is None else sorted(customer_locations(user)),
        'app_see_foreign':      vis_scope(user)[0] != 'self',
        'web_see_foreign':      vis_scope(user)[0] != 'self',
        # Zuweisungsrechte: null = unbeschränkt, sonst {take_inbox, take_team, …}
        'assign':               assign_rights(user),
        # Stammdaten-Pflege: Admins immer; sonst pro Benutzer erteilt
        'may_edit_master_data': bool(session.get('is_admin')) or bool(user.get('may_edit_master_data')),
        'can_plan':             can_plan(user),
        'can_delete_tasks':     can_delete_tasks(user),
        'can_import_orders':    can_import_orders(user),
        'can_birdview':         can_birdview(user),
        # Zeitauswertung (Issue #23): Admins, Planer und Projektleiter eines Projekts
        'can_time_report':      bool(session.get('is_admin')) or can_plan(user) or bool(
            (user.get('employee_role') or '') and any((p.get('owner_role') or '') == user.get('employee_role')
                                                      for p in db.get_projects())),
        'read_only':            is_read_only(user),
        'reassign_locked':      reassign_locked(user),
        'language':             user.get('language') or 'en',
        'prompt_setup_needed':  prompt_setup_needed,
        'terms_needed':         terms_needed,
        'source_url':           config.SOURCE_CODE_URL,   # AGPL § 13: Quellcode der laufenden Version
        'calendar_feed_active': bool(user.get('calendar_feed_token_hash')),
        **_avatar_state(session['user_id']),
    })


# ── Profilfoto (eigenes) ─────────────────────────────────────────────────────
# Der Client liefert ein quadratisch zugeschnittenes, verkleinertes JPEG/PNG als
# data-URL. Geprüft werden Präfix UND Signatur; ausgeliefert wird mit dem daraus
# abgeleiteten Typ (nie mit einem vom Client genannten).
_AVATAR_MAX_BYTES = 150 * 1024
_AVATAR_TYPES = (('data:image/jpeg;base64,', b'\xff\xd8\xff', 'image/jpeg'),
                 ('data:image/png;base64,', b'\x89PNG\r\n\x1a\n', 'image/png'))


def _avatar_bytes(data_url):
    """(mime, bytes) eines gültigen Profilfotos, sonst None."""
    s = str(data_url or '')
    for prefix, magic, mime in _AVATAR_TYPES:
        if s.startswith(prefix):
            if len(s) > len(prefix) + _AVATAR_MAX_BYTES * 4 // 3 + 4:
                return None
            try:
                raw = base64.b64decode(s[len(prefix):], validate=True)
            except (ValueError, TypeError):
                return None
            return (mime, raw) if raw.startswith(magic) and len(raw) <= _AVATAR_MAX_BYTES else None
    return None


def _avatar_state(user_id):
    meta = db.avatar_meta(user_id)
    return {'avatar_url':    db.avatar_url(user_id, meta['version']) if meta else '',
            'avatar_public': bool(meta and meta['is_public'])}


@auth_bp.put('/api/me/avatar')
@login_required
def put_avatar():
    """Body {image?: data-URL, public?: bool} — Foto setzen und/oder für Kollegen freigeben."""
    body = request.get_json(silent=True) or {}
    uid = session['user_id']
    if 'image' in body:
        parsed = _avatar_bytes(body.get('image'))
        if not parsed:
            return jsonify({'error': 'Das Profilbild muss ein JPEG- oder PNG-Bild sein (max. 150 KB).',
                            'code': 'bad_image'}), 400
        db.set_avatar(uid, *parsed)
    if 'public' in body and not db.set_avatar_public(uid, bool(body.get('public'))):
        return jsonify({'error': 'Bitte zuerst ein Profilbild hochladen.', 'code': 'no_avatar'}), 400
    return jsonify(_avatar_state(uid))


@auth_bp.delete('/api/me/avatar')
@login_required
def delete_avatar():
    db.delete_avatar(session['user_id'])
    return jsonify(_avatar_state(session['user_id']))


# ── Eigene Fähigkeiten ergänzen ──────────────────────────────────────────────
# Nur ANHÄNGEN an employees.skills des verknüpften Mitarbeiters: der Client
# schickt ausschließlich neue Einträge, den Bestand pflegt weiter nur der Admin.
_SKILL_MAX_NEW, _SKILLS_MAX_TOTAL = skills_mod.SKILL_MAX_NEW, skills_mod.SKILLS_MAX_TOTAL


@auth_bp.post('/api/me/skills')
@login_required
def add_my_skills():
    user = db.get_user(session['user_id']) or {}
    role = user.get('employee_role') or ''
    emp = db.get_employees().get(role) if role else None
    if not emp:
        return jsonify({'error': 'Dein Benutzer ist keinem Mitarbeiter zugeordnet.',
                        'code': 'no_employee'}), 400
    body = request.get_json(silent=True) or {}
    current = (emp.get('skills') or '').strip()
    seen = {p.strip().casefold() for p in re.split(r'[,\n]', current) if p.strip()}
    added = []
    for part in re.split(r'[,;\n]', str(body.get('skills') or '')):
        item = re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f]', ' ', part)).strip()
        if not item or item.casefold() in seen:
            continue
        try:
            skills_mod.validate_item(item)
        except skills_mod.SkillError as e:
            return jsonify({'error': e.message, 'code': e.code}), 400
        seen.add(item.casefold())
        added.append(item)
    if len(added) > _SKILL_MAX_NEW:
        return jsonify({'error': f'Höchstens {_SKILL_MAX_NEW} Fähigkeiten auf einmal.',
                        'code': 'too_many_skills'}), 400
    if added:
        sep = '' if not current else (' ' if current.endswith(',') else ', ')
        new = current + sep + ', '.join(added)
        if len(new) > _SKILLS_MAX_TOTAL:
            return jsonify({'error': 'Das Fähigkeiten-Profil ist voll — bitte an den Administrator wenden.',
                            'code': 'skills_full'}), 400
        db.update_employee(role, {'skills': new})
        current = new
    return jsonify({'skills': current, 'added': added})


# ── Änderungsanträge zu Fähigkeiten ──────────────────────────────────────────
# Bestehende Einträge darf der Benutzer nicht selbst ändern: er beantragt es, der
# Admin entscheidet (Glocke). Eindeutige Anträge (jeder Bezug genau einmal im Profil,
# neue Texte zulässig) übernimmt ein Admin-Klick direkt; alle anderen bearbeitet der
# Admin von Hand. Die KI schlägt bei Freitext nur vor — geprüft wird immer serverseitig.
_SKILL_REQ_OPEN_MAX = 5


def _own_employee():
    user = db.get_user(session['user_id']) or {}
    role = user.get('employee_role') or ''
    return user, role, (db.get_employees().get(role) if role else None)


def _skill_req_public(r):
    return {'id': r['id'], 'status': r['status'], 'mode': r['mode'], 'ops': r['ops'],
            'text': r['request_text'], 'comment': r['ai_comment'], 'note': r['decision_note'],
            'created_at': r['created_at'], 'decided_at': r['decided_at']}


@auth_bp.get('/api/me/skill-requests')
@login_required
def my_skill_requests():
    rows = db.list_skill_requests(user_id=session['user_id'], limit=10)
    return jsonify({'requests': [_skill_req_public(r) for r in rows]})


@auth_bp.post('/api/me/skill-requests')
@login_required
def create_skill_request():
    user, role, emp = _own_employee()
    if not emp:
        return jsonify({'error': 'Dein Benutzer ist keinem Mitarbeiter zugeordnet.',
                        'code': 'no_employee'}), 400
    if len(db.list_skill_requests(user_id=session['user_id'], open_only=True)) >= _SKILL_REQ_OPEN_MAX:
        return jsonify({'error': f'Es sind schon {_SKILL_REQ_OPEN_MAX} Anträge offen — bitte erst die Entscheidung abwarten.',
                        'code': 'too_many_requests'}), 400
    body = request.get_json(silent=True) or {}
    current = (emp.get('skills') or '').strip()
    mode = 'free' if body.get('mode') == 'free' else 'struct'
    text, comment = '', ''
    if mode == 'free':
        text = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', ' ', str(body.get('text') or '')).strip()[:500]
        if len(text) < 3:
            return jsonify({'error': 'Bitte den gewünschten Änderungswunsch beschreiben.', 'code': 'empty'}), 400
        import ai_classifier
        verdict, ops, comment, err = ai_classifier.propose_skill_change(current, text)
        ok = False
        if verdict == 'clear':
            ok, reason = skills_mod.check_ops(current, ops)
            if not ok:
                comment = (comment + ' ' if comment else '') + reason
        elif err and not comment:
            comment = err
    else:
        ops = skills_mod.normalize_ops(body.get('ops'))
        if not ops:
            return jsonify({'error': 'Keine Änderung angegeben.', 'code': 'no_ops'}), 400
        ok, reason = skills_mod.check_ops(current, ops)
        if not ok:
            comment = reason
    status = 'clear' if ok else 'manual'
    rid = db.create_skill_request(role, session['user_id'], user.get('username', ''), mode, ops,
                                  text, status, comment)
    detail = json.dumps({'user': user.get('username', ''), 'role': role, 'status': status,
                         'summary': (skills_mod.describe_ops(ops) if ops else text)[:300]},
                        ensure_ascii=False)
    for u in db.get_users():
        if u.get('is_admin'):
            db.add_notice(u['id'], 'skill_req', 1, detail, str(rid))
    return jsonify({'id': rid, 'status': status, 'comment': comment, 'ops': ops})


@auth_bp.delete('/api/me/skill-requests/<int:req_id>')
@login_required
def withdraw_skill_request(req_id):
    r = db.get_skill_request(req_id)
    if not r or r['user_id'] != session['user_id']:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if not db.set_skill_request_status(req_id, 'withdrawn', session.get('username', '')):
        return jsonify({'error': 'Der Antrag ist schon entschieden.', 'code': 'decided'}), 409
    db.delete_notices_by_key('skill_req', req_id)
    return jsonify({'ok': True})


@auth_bp.post('/api/me/calendar-feed')
@login_required
def generate_calendar_feed():
    """Erzeugt/erneuert das persönliche Kalender-Abo-Token. Gespeichert wird nur
    der Hash (gleiches Verfahren wie client_tokens/api_keys) — das Klartext-Token
    erscheint ausschließlich in dieser Antwort und muss sofort kopiert werden."""
    token = secrets.token_urlsafe(32)
    db.set_calendar_feed_token_hash(session['user_id'], hash_token(token))
    return jsonify({'token': token})


@auth_bp.delete('/api/me/calendar-feed')
@login_required
def revoke_calendar_feed():
    db.set_calendar_feed_token_hash(session['user_id'], '')
    return jsonify({'ok': True})


@auth_bp.post('/api/change-password')
@login_required
def change_password():
    body = request.get_json(silent=True) or {}
    old  = body.get('old_password') or ''
    new  = body.get('new_password') or ''
    user = db.get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'Aktuelles Passwort ist falsch'}), 400
    # dieselbe Sperre wie beim Anmelden — sonst ließe sich das Passwort an einer offenen Sitzung raten
    key = _lockout_key(user['username'])
    wait = max(_lockout_active(key), _user_lock_active(user['username']))
    if wait:
        return jsonify({'error': f'Zu viele Fehlversuche — bitte {wait} Sekunden warten'}), 429
    if not check_password_hash(user['password_hash'], old):
        _lockout_fail(key)
        _user_lock_fail(user['username'])
        return jsonify({'error': 'Aktuelles Passwort ist falsch'}), 400
    problem = password_problem(new)
    if problem:
        return jsonify({'error': problem}), 400
    if new == old:
        return jsonify({'error': 'Neues Passwort darf nicht dem alten entsprechen'}), 400
    db.update_user(user['id'], {
        'password_hash':        generate_password_hash(new),
        'must_change_password': 0,
    })
    db.clear_initial_admin_password()
    # Wer sein Passwort ändert, will im Zweifel auch fremde Zugänge aussperren —
    # die Add-in-Anmeldungen hängen nicht am Passwort, deshalb hier mit entwerten.
    db.delete_client_tokens_for_user(user['id'])
    db.delete_auth_tokens(user['id'], 'apppw', 'invite', 'reset')
    # Andere Browser-Sitzungen desselben Kontos ebenfalls aussperren; die eigene,
    # gerade aktive Sitzung sofort auf den neuen Stand ziehen (sonst würde sie
    # sich beim nächsten Request selbst aussperren).
    updated = db.bump_session_version(user['id'])
    session['sv'] = updated.get('session_version') or 0
    session.pop('td', None)
    return jsonify({'ok': True})


@auth_bp.get('/api/legal/<doc>')
@login_required
def legal_doc(doc):
    """Rechtsdokument als Markdown ausliefern; `?lang=de` liefert die deutsche Fassung, falls es
    eine gibt. `other_lang` nennt die jeweils andere Sprache für den Umschalter."""
    fname, other = LEGAL_DOCS.get(doc), None
    if doc in LEGAL_DOCS_DE:
        other = 'de'
        if request.args.get('lang') == 'de':
            fname, other = LEGAL_DOCS_DE[doc], 'en'
    if not fname:
        return jsonify({'error': 'Unbekanntes Dokument'}), 404
    path = _APP_ROOT / fname
    if not path.exists():
        return jsonify({'error': 'Dokument nicht gefunden'}), 404
    kind = 'markdown' if fname.endswith('.md') else 'text'
    return jsonify({kind: path.read_text(encoding='utf-8'), 'other_lang': other})


@auth_bp.post('/api/accept-terms')
@login_required
def accept_terms():
    """Lizenzhinweise zur Kenntnis genommen (nur Admin — globaler Onboarding-Schritt)."""
    if not session.get('is_admin'):
        return jsonify({'error': 'Keine Admin-Berechtigung'}), 403
    db.set_settings({'terms_accepted': '1'})
    return jsonify({'ok': True})
