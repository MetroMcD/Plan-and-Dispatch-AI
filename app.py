# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import threading
import secrets
import sqlite3
import time
from collections import deque
from datetime import timedelta
from pathlib import Path

from flask import Flask, g, jsonify, request, session, send_file, send_from_directory, redirect, Response

import backup
import config
import db
import auth
import calendar_feed
from admin import admin_bp, backup_pull_bp
from account import account_bp
from auth import (auth_bp, enforce_password_change, enforce_read_only, enforce_same_origin,
                  login_required, touch_activity, validate_session)
from config import DATA_DIR
from ingest import ingest_bp
from mcp import mcp_bp
import outlook
from orders import orders_bp
from outlook import outlook_bp
from routes import api_bp

BASE_DIR   = Path(__file__).parent
STATIC_DIR = BASE_DIR / 'static'
PAGES_DIR  = BASE_DIR / 'pages'    # HTML-Shells: nur über authentifizierte Routen erreichbar

# Handbuch und Anleitung „So funktioniert's“: im Docker-Image nach /app/help bzw. /app/guide kopiert
# (Dockerfile), lokal (python3 app.py) direkt aus docs/site/… serviert.
def _bundle_dir(name):
    baked = BASE_DIR / name
    return baked if baked.exists() else BASE_DIR / 'docs' / 'site' / name
HELP_DIR       = _bundle_dir('help')
GUIDE_DIR      = _bundle_dir('guide')
# Outlook-Add-in: statische Office.js-Oberfläche, aus dem eigenen Add-in-Repo gebaut und
# hier eingecheckt (tools/addin-holen.sh). Same-Origin-Auslieferung → kein CORS nötig.
# Das Verzeichnis ist in outlook.py definiert, weil dort auch Manifest und Paket entstehen.
ADDIN_DIR      = outlook.ADDIN_DIR

# Outlook bettet den Aufgabenbereich als Rahmen ein — die globale Sperre
# „X-Frame-Options: DENY" würde das blockieren. Für diesen einen Pfad steht deshalb
# frame-ancestors mit den Microsoft-Hosts statt der harten Sperre.
_ADDIN_FRAME_ANCESTORS = (
    "frame-ancestors 'self' https://outlook.office.com https://outlook.office365.com "
    "https://outlook.live.com https://outlook-sdf.office.com "
    "https://*.officeapps.live.com https://*.office.com https://*.microsoft365.com "
    "https://*.cloud.microsoft"
)

# Content-Security-Policy — durchgesetzt (Issue #3): Skripte nur aus eigenen Dateien, KEIN
# 'unsafe-inline' und kein eval. Ereignisse laufen über data-on-*-Attribute und
# static/events.js (kein onclick=…), Inline-<script>-Blöcke gibt es nicht mehr
# (tools/check_handlers.mjs, tests/test_csp.py). Stile dürfen weiter inline sein
# (style-Attribute). Verstöße landen zusätzlich über `report-uri` in /csp-report (Log).
_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'none'; report-uri /csp-report"
)
_PERMISSIONS_POLICY = ('camera=(), microphone=(), geolocation=(), payment=(), usb=(), '
                       'interest-cohort=()')

# Pro Route angehobene Größengrenzen (die allgemeine steht in config.MAX_REQUEST_BYTES).
_ROUTE_LIMITS = {
    '/api/admin/restore/upload': config.MAX_RESTORE_BYTES + 1024 * 1024,  # + Formular-Overhead
    '/api/import/parse':         config.MAX_UPLOAD_BYTES,
    '/api/order-imports':        config.MAX_ORDER_IMPORT_BYTES + 1024 * 1024,
    '/api/outlook/order-import': config.MAX_ORDER_IMPORT_BYTES * 4 // 3 + 4 * 1024 * 1024,   # Base64
}

# Config-Injektion: dieselben Dateien laufen im Container (inApp: Theme, Hilfe-Assistent, Links in
# die Ansichten) UND auf der Webseite (tools/export_guide.py, dort ohne Injektion).
_PND_CFG_JS = ('window.PND_CFG={guideUrl:"/guide",inApp:true};\n')
_PND_CFG = '<script src="/pnd-cfg.js"></script>'   # als Datei, die CSP verbietet Inline-Skripte

def _serve_doc_index(directory):
    html = (directory / 'index.html').read_text(encoding='utf-8')
    html = html.replace('<script ', _PND_CFG + '<script ', 1)  # vor dem ersten Script
    return Response(html, mimetype='text/html')


def _maintenance_gate():
    """Während einer Rücksicherung keine neuen Anfragen annehmen (503 + Retry-After).
    Zählt zugleich die laufenden Anfragen, damit der Restore auf sie warten kann."""
    if request.path == '/healthz' or request.path.startswith('/static/'):
        return None
    if backup.maintenance.enter_request():
        g._maint_counted = True
        return None
    msg = 'Wartung läuft (Rücksicherung) — bitte in wenigen Sekunden erneut versuchen.'
    if request.path.startswith(('/api/', '/mcp')):
        resp = jsonify({'error': msg, 'code': 'maintenance'})
    else:
        resp = Response(msg, mimetype='text/plain')
    resp.status_code = 503
    resp.headers['Retry-After'] = '10'
    return resp


def _maintenance_leave(_exc=None):
    if g.pop('_maint_counted', False):
        backup.maintenance.leave_request()


def _request_limits():
    """Allgemeine Größengrenze (MAX_CONTENT_LENGTH) gilt überall; einzelne Routen heben sie an."""
    limit = _ROUTE_LIMITS.get(request.path)
    if limit:
        request.max_content_length = limit


_csp_reports = deque(maxlen=200)   # Zeitstempel — Log-Flut durch /csp-report begrenzen


def _secret_key():
    """env SECRET_KEY oder einmalig generierter, persistierter Schlüssel —
    nie pro Start neu, sonst fliegen bei jedem Restart alle Sessions raus."""
    env = os.environ.get('SECRET_KEY', '')
    if env:
        return env
    key_file = DATA_DIR / 'secret_key'
    if key_file.exists():
        return key_file.read_text().strip()
    key = secrets.token_hex(32)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_file.write_text(key)
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return key


def _secure_cookies():
    """Session-Cookie nur über https senden — env SESSION_COOKIE_SECURE.

    Default aus, weil der LAN-Betrieb über http://<host>:5050 läuft und ein
    Secure-Cookie dort schlicht nie ankäme (Anmeldung unmöglich). Wer
    ausschließlich hinter einem TLS-Proxy betreibt — bei öffentlich erreichbaren
    Installationen der Normalfall — schaltet es ein, ohne das Image anzufassen.
    """
    return (os.environ.get('SESSION_COOKIE_SECURE', '') or '').strip().lower() in (
        '1', 'true', 'yes', 'on')


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path='/static')
    app.config.update(
        SECRET_KEY=_secret_key(),
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=_secure_cookies(),
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=config.MAX_REQUEST_BYTES,
    )
    if config.TRUSTED_HOSTS:
        # Optionaler Schalter (Default aus): nur die konfigurierten Hostnamen werden bedient.
        # localhost/127.0.0.1 bleiben erlaubt — der Docker-HEALTHCHECK ruft sie auf.
        app.config['TRUSTED_HOSTS'] = sorted(set(config.TRUSTED_HOSTS) | {'localhost', '127.0.0.1'})

    db.set_app_secret(app.config['SECRET_KEY'])
    db.init_db()
    # Alte Klartext-Schlüssel erst nach 10 Minuten umstellen: kommt ein Update nicht hoch und
    # die Vorversion läuft wieder an, könnte sie die verschlüsselten Werte nicht lesen.
    seal = threading.Timer(600, db.encrypt_stored_secrets)
    seal.daemon = True
    seal.start()

    from hubspot import start_poller
    start_poller()
    import calendars
    calendars.start_poller(app)
    import agents
    agents.start_scheduler()
    from routes import start_golive_watch
    start_golive_watch()   # Go-Live-Ampel springt auf Rot → Meldung an den Projekt-Owner
    from routes import start_project_archive_watch
    start_project_archive_watch()   # erledigte Projekte: Aufgaben nach 8 Wochen archivieren

    app.register_blueprint(auth_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(calendars.calendars_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(backup_pull_bp)
    app.register_blueprint(ingest_bp)
    app.register_blueprint(mcp_bp)
    app.register_blueprint(outlook_bp)
    app.register_blueprint(orders_bp)

    # Wartungsmodus (Rücksicherung) und Größengrenzen noch VOR der Sitzungsprüfung
    app.before_request(_maintenance_gate)
    app.teardown_request(_maintenance_leave)
    app.before_request(_request_limits)
    # Sitzung gegen die DB prüfen (session_version) — muss als Erstes laufen,
    # bevor ein ungültig gewordener Benutzer irgendeine andere Logik erreicht.
    app.before_request(validate_session)
    # Schreibende Anfragen nur von der eigenen Herkunft (CSRF, auch gegen Nachbar-Subdomains)
    app.before_request(enforce_same_origin)
    # Solange must_change_password gesetzt ist: nur Passwortwechsel-Endpunkte
    app.before_request(enforce_password_change)
    # „Nur lesen"-Konten: schreibende /api/*-Aufrufe sperren (Whitelist in auth.py)
    app.before_request(enforce_read_only)
    # last_activity je Benutzer aktuell halten (gedrosselt) → „Aktuell angemeldet"
    app.before_request(touch_activity)

    @app.get('/')
    @login_required
    def index():
        from pageutil import render_page
        return render_page('index.html')

    # ── Handbuch und Anleitung „So funktioniert's“ (authentifiziert) ─────────────
    @app.get('/pnd-cfg.js')
    def pnd_cfg():
        # Konfiguration von Handbuch und Anleitung in der App (statt Inline-Skript)
        return Response(_PND_CFG_JS, mimetype='text/javascript')

    @app.get('/help/')
    @login_required
    def help_index():
        return _serve_doc_index(HELP_DIR)

    @app.get('/help/<path:p>')
    @login_required
    def help_asset(p):
        if p == 'index.html':
            return redirect('/help/')
        return send_from_directory(HELP_DIR, p)

    def _guide_url():
        lang = request.args.get('lang') or (auth.current_user() or {}).get('language') or 'en'
        return '/guide/en/' if lang == 'en' else '/guide/?lang=de'

    @app.get('/guide/')
    @login_required
    def guide_index():
        # Deutsch liegt oben, Englisch unter en/; ohne Angabe entscheidet die Sprache des Kontos
        if request.args.get('lang') != 'de':
            return redirect(_guide_url())
        return _serve_doc_index(GUIDE_DIR)

    @app.get('/guide/en/')
    @login_required
    def guide_index_en():
        return _serve_doc_index(GUIDE_DIR / 'en')

    @app.get('/guide/<path:p>')
    @login_required
    def guide_asset(p):
        if p in ('index.html', 'en/index.html'):
            return redirect('/guide/en/' if p.startswith('en/') else '/guide/?lang=de')
        return send_from_directory(GUIDE_DIR, p)

    @app.get('/onboarding/')
    @app.get('/onboarding/<path:_p>')
    @login_required
    def onboarding(_p=''):
        return redirect(_guide_url())          # alte Adresse (bis 2.229)

    # ── Outlook-Add-in (statisch, bewusst ohne Login) ───────────────────────────
    # Outlook lädt Manifest und Aufgabenbereich, bevor sich jemand angemeldet hat —
    # die Anmeldung passiert erst IM Add-in gegen /api/outlook/login. Hier liegen nur
    # die Oberflächen-Dateien, keine Daten.
    @app.get('/outlook-addin/')
    def addin_index():
        return send_from_directory(ADDIN_DIR, 'taskpane.html')

    @app.get('/outlook-addin/manifest.json')
    def addin_build_info():
        # Liegt nur für die Build-Version im Verzeichnis und enthält den Platzhalter.
        return {'error': 'Nicht verfügbar — die Installationsdatei ist manifest.xml.'}, 404

    @app.get('/outlook-addin/manifest.xml')
    def addin_manifest_datei():
        # Die Datei im Verzeichnis ist nur die Vorlage mit dem Platzhalter. Ausgeliefert
        # wird die Fassung für diese Installation; ohne konfigurierte Adresse gar nichts.
        # Diese Regel schlägt addin_asset — Werkzeug sortiert nach Genauigkeit, eine
        # vollständig statische Regel gewinnt immer gegen <path:p>.
        basis = db.get_settings().get('outlook_public_url', '')
        if not basis or not outlook.addin_vorhanden():
            return {'error': 'Noch keine öffentliche Adresse hinterlegt '
                             '(Admin-Bereich → Schnittstellen → 4 · Outlook-Add-in).'}, 404
        try:
            return Response(outlook.addin_manifest(basis), content_type='application/xml; charset=utf-8')
        except ValueError as e:
            return {'error': str(e)}, 500

    @app.get('/outlook-addin/<path:p>')
    def addin_asset(p):
        return send_from_directory(ADDIN_DIR, p)

    # ── Kalender-Abo (iCalendar, bewusst ohne Login) ────────────────────────────
    # Kalender-Clients (Outlook/Google/Apple) senden keine Session-Cookies, nur
    # einen periodischen GET auf diese URL — Auth läuft über das Geheim-Token im
    # Pfad selbst (auth.generate_calendar_feed erzeugt es, nur der Hash wird
    # gespeichert). Route bewusst außerhalb von api_bp: dessen before_request
    # würde jede Anfrage ohne Session mit 401 abweisen.
    @app.get('/calendar/<token>.ics')
    def calendar_feed_route(token):
        user = db.find_user_by_calendar_token_hash(auth.hash_token(token))
        if not user:
            return {'error': 'Unbekanntes oder deaktiviertes Kalender-Abo'}, 404
        role = (user.get('employee_role') or '').strip()
        tasks = db.get_calendar_feed_tasks(role) if role and role != 'inbox' else []
        employee = db.get_employees().get(role, {})
        app_url = db.get_settings().get('outlook_public_url', '')
        body = calendar_feed.build_ics(tasks, employee.get('name') or user.get('username', ''), app_url)
        return Response(body, content_type='text/calendar; charset=utf-8')

    @app.get('/favicon.ico')
    def favicon():
        # Fallback für Browser, die /favicon.ico direkt anfragen
        return send_file(STATIC_DIR / 'favicon.png', mimetype='image/png')

    @app.get('/healthz')
    def healthz():
        # Unauthentifiziert, für Docker-HEALTHCHECK/Monitoring. Die Version nur für
        # Abfragen aus dem Container selbst (Healthcheck, docker exec) und für
        # Angemeldete: öffentlich verriete sie jedem, welche bekannten Lücken passen.
        # „Lokal" heißt: die Verbindung selbst kommt von loopback (remote_addr — ein
        # LAN-Client kann sonst per X-Forwarded-For „127.0.0.1" vortäuschen, weil
        # client_ip() ohne feste Proxy-Liste private Adressen als Proxy gelten lässt)
        # UND auth.client_ip() ist loopback (ein Proxy im Host-Netz reicht die echte
        # Client-IP weiter, die dann nicht loopback ist).
        import ipaddress
        from config import APP_VERSION
        body = {'status': 'ok'}
        try:
            local = all(ipaddress.ip_address(ip).is_loopback
                        for ip in (request.remote_addr or '', auth.client_ip()))
        except ValueError:
            local = False
        if local or session.get('user_id'):
            body['version'] = APP_VERSION
        return body

    @app.post('/csp-report')
    def csp_report():
        # Unauthentifiziert (Browser senden Reports ohne Zutun der Seite). Nur protokollieren,
        # gekappt und gedrosselt (max. 100 Zeilen/Stunde), nichts wird gespeichert.
        now = time.time()
        while _csp_reports and now - _csp_reports[0] > 3600:
            _csp_reports.popleft()
        if len(_csp_reports) < 100:
            _csp_reports.append(now)
            raw = request.get_data(cache=False)[:600].decode('utf-8', 'replace')
            print('csp-report: ' + ' '.join(raw.split()), flush=True)
        return ('', 204)

    @app.errorhandler(sqlite3.IntegrityError)
    def integrity_conflict(_e):
        # Sicherheitsnetz (Issue #7): eine Eindeutigkeitsregel der Datenbank greift auf
        # einem Pfad ohne eigene Behandlung — Konflikt statt Serverfehler.
        msg = 'Der Eintrag widerspricht einem vorhandenen (z. B. gleiche Ticketnummer).'
        if request.path.startswith(('/api/', '/mcp')):
            return jsonify({'error': msg, 'code': 'conflict'}), 409
        return Response(msg, status=409, mimetype='text/plain')

    @app.errorhandler(413)
    def too_large(_e):
        msg = 'Die Anfrage ist zu groß.'
        if request.path.startswith(('/api/', '/mcp')):
            return jsonify({'error': msg, 'code': 'too_large'}), 413
        return Response(msg, status=413, mimetype='text/plain')

    @app.after_request
    def no_store(resp):
        # HTML/JS/CSS nie cachen — sonst liefert der Browser altes JS aus (Sprach-/
        # UI-Bugs nach Updates). Wichtig: neuere Python-Versionen mappen .js auf
        # text/javascript (nicht application/javascript) — daher beide Varianten.
        if resp.mimetype in ('text/html', 'text/javascript', 'application/javascript',
                             'application/x-javascript', 'text/css'):
            resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
            resp.headers['Pragma'] = 'no-cache'
            resp.headers['Expires'] = '0'
        # Basis-Härtung: kein MIME-Sniffing, kein Framing durch fremde Seiten, kein Referrer-Leak
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        if request.path.startswith('/outlook-addin/'):
            # Der Aufgabenbereich MUSS von Outlook eingebettet werden können — statt der
            # harten Sperre eine Positivliste der Microsoft-Hosts (CSP schlägt XFO).
            resp.headers.setdefault('Content-Security-Policy', _ADDIN_FRAME_ANCESTORS)
        else:
            resp.headers.setdefault('X-Frame-Options', 'DENY')
        resp.headers.setdefault('Referrer-Policy', 'same-origin')
        resp.headers.setdefault('Permissions-Policy', _PERMISSIONS_POLICY)
        # HSTS nur, wenn der Betrieb ausdrücklich https-only ist (gleicher Schalter wie das
        # Secure-Cookie) — im LAN-Betrieb über http würde der Header sonst nichts bewirken
        # bzw. bei https:5443 den Rückweg auf http sperren. Ohne includeSubDomains.
        if app.config.get('SESSION_COOKIE_SECURE'):
            resp.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
        # Die Add-in-Seiten haben ihre eigene Policy (frame-ancestors-Positivliste, s. o.).
        if not request.path.startswith('/outlook-addin/'):
            resp.headers.setdefault('Content-Security-Policy', _CSP)
        return resp

    return app


if __name__ == '__main__':
    from config import PORT
    create_app().run(host='0.0.0.0', port=PORT, threaded=True)
