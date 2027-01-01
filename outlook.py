# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Outlook-Add-in-Schnittstelle: eine E-Mail als Aufgabe ins Board übernehmen.

Zwei Wege im Add-in, ein Endpunkt: `assign='me'` legt die Aufgabe direkt in der Spalte
des angemeldeten Mitarbeiters an, `assign='inbox'` im Eingang. Die Mail geht **roh**
rein (Betreff → Titel, Klartext → Beschreibung, Absender → Ansprechpartner); der Kunde
wird über die Absenderdomain abgeleitet (customer_match). Inhaltlich klassifiziert wird
später über den bestehenden Auto-Dispatch.

Eigener Blueprint mit Prefix `/api/outlook` — `routes._require_login` hängt blueprint-lokal
an `api_bp` und greift hier deshalb nicht; `auth.enforce_password_change` lässt den Prefix
ausdrücklich durch. Auth läuft über persönliche Bearer-Tokens (auth.client_token_required),
nicht über Session-Cookies: der Aufgabenbereich ist ein eingebetteter Rahmen in Outlook.
Vollständiger Vertrag: OUTLOOK_API.md
"""

import base64
import binascii
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from flask import Blueprint, g, jsonify, request

import auth
import config
import customer_match
import db
import ingest
import routes

outlook_bp = Blueprint('outlook', __name__, url_prefix='/api/outlook')

# Längen-Limits: dieselben Grenzen wie beim ERP-Ingest, damit eine Mail keine
# abweichenden Größen ins Board bringt.
_MAX_SUBJECT = ingest._MAX_TITLE     # 300
_MAX_BODY    = ingest._MAX_TEXT      # 20000
_MAX_FIELD   = ingest._MAX_FIELD     # 200
_MAX_MSGID   = 512
_MAX_RECIPIENTS = 20                 # so viele Empfänger landen im Kopfblock

# ── Installationspaket ────────────────────────────────────────────────────────
# Der gebaute Aufgabenbereich, aus dem Add-in-Repo übernommen (tools/addin-holen.sh)
# und per COPY im Dockerfile im Image. app.py liefert das Verzeichnis unter
# /outlook-addin/ aus und importiert diese Konstante.
ADDIN_DIR = Path(__file__).resolve().parent / 'outlook-addin'

# manifest.xml ist die Vorlage: die Adresse und die Version setzt addin_manifest() ein.
# Bewusst das XML-Format („add-in only manifest“): das Unified Manifest (JSON/ZIP) läuft
# weder in Outlook für Mac noch mit privaten Microsoft-Konten.
_ADDIN_PLATZHALTER = 'dispatcher.example.com'
_VERSION_PLATZHALTER = '<Version>0.0.0</Version>'


def addin_vorhanden():
    """Liegt ein Add-in-Build im Image? Ohne ihn gibt es kein Manifest."""
    return all((ADDIN_DIR / n).is_file()
               for n in ('manifest.xml', 'manifest.json', 'taskpane.html'))


def addin_basisversion():
    """Version des eingespielten Add-in-Builds laut Manifest ('' ohne Build)."""
    try:
        return json.loads((ADDIN_DIR / 'manifest.json').read_text(encoding='utf-8')).get('version', '')
    except (OSError, ValueError):
        return ''


def _manifest_version(basis, rev):
    """Build-Version + Revision dieser Installation, dreiteilig wie vom Manifest-Schema
    verlangt: 1.3.0 mit Revision 2 → 1.3.2, 1.3.1 mit Revision 2 → 1.3.102.

    Die Revision steigt mit jeder Adressänderung (Setting outlook_manifest_rev). So nimmt
    das M365 Admin Center ein neu heruntergeladenes Paket als Update an — mit derselben
    Versionsnummer würde es abgelehnt. Die Formel steigt sowohl mit einem neueren Build
    als auch mit einer höheren Revision."""
    teile = [int(x) if x.isdigit() else 0 for x in (basis or '1.0.0').split('.')[:3]]
    teile += [0] * (3 - len(teile))
    rev = max(0, min(int(rev or 0), 99))
    return f'{teile[0]}.{teile[1]}.{teile[2] * 100 + rev}'


def addin_manifest_version(rev=None):
    """Version, die im Manifest dieser Installation steht."""
    if rev is None:
        rev = db.get_settings().get('outlook_manifest_rev', '0')
    return _manifest_version(addin_basisversion(), rev)


def addin_manifest(basis_url, rev=None):
    """Das Manifest für genau diese Installation als XML-Bytes. `basis_url` ist
    'https://host[:port]'. Bleibt der Platzhalter irgendwo stehen (geänderte Vorlage) oder
    ist das Ergebnis kein gültiges XML, bricht das hier ab, statt eine kaputte Datei
    auszuliefern."""
    roh = (ADDIN_DIR / 'manifest.xml').read_text(encoding='utf-8')
    if _VERSION_PLATZHALTER not in roh:
        raise ValueError('In der Add-in-Vorlage fehlt die Stelle für die Version.')
    roh = re.sub(r'<!--.*?-->\s*', '', roh, flags=re.DOTALL)
    roh = roh.replace(_VERSION_PLATZHALTER, f'<Version>{addin_manifest_version(rev)}</Version>')
    roh = roh.replace(f'https://{_ADDIN_PLATZHALTER}', escape(basis_url, {'"': '&quot;'}))
    if _ADDIN_PLATZHALTER in roh:
        raise ValueError('Die Add-in-Vorlage enthält den Platzhalter an einer unbekannten '
                         'Stelle — bitte den Add-in-Build prüfen.')
    daten = roh.encode('utf-8')
    try:
        ElementTree.fromstring(daten)
    except ElementTree.ParseError as e:
        raise ValueError('Die Add-in-Vorlage ergibt kein gültiges XML.') from e
    return daten


def _enabled():
    return db.get_settings().get('outlook_enabled') == '1'


# Obergrenze für eine einzelne Anfrage — pro Route statt global (MAX_CONTENT_LENGTH
# träfe auch Excel-Import und Logo-Uploads). Der Text wird ohnehin auf _MAX_BODY gekappt.
_MAX_REQUEST = 2 * 1024 * 1024

# Prüfen + Anlegen einer Mail muss unteilbar sein: zwei gleichzeitige Klicks (Doppelklick,
# zwei Kollegen in CC) würden sonst beide „noch nicht da" sehen. Ein Prozess-Lock reicht,
# weil gunicorn genau einen Worker fährt (CLAUDE.md, Concurrency).
_mail_lock = threading.Lock()

# Antwort-/Weiterleitungs-Präfixe und Kennzeichnungen externer Mail im Betreff.
_SUBJECT_PREFIX_RE = re.compile(
    r'^\s*(?:(?:aw|wg|re|fw|fwd|tr|antw|wtr|sv|vs|rif|r)\s*(?:\[\d+\])?\s*:'
    r'|\[\s*(?:extern|external|ext)[^\]]*\]|\(\s*(?:extern|external)\s*\))\s*',
    re.IGNORECASE)
_CTRL_RE = re.compile(r'[\x00-\x1f\x7f]+')


def _clean_subject(raw):
    s = _CTRL_RE.sub(' ', str(raw or '')).strip()
    prev = None
    while prev != s:
        prev, s = s, _SUBJECT_PREFIX_RE.sub('', s, count=1).strip()
    return s[:_MAX_SUBJECT]


def _validate(body):
    """Typprüfung der Mail-Felder. Rückgabe: Fehlermeldung oder ''."""
    for f in ('message_id', 'conversation_id', 'subject', 'body_text', 'from_addr',
              'from_name', 'received_at', 'assign', 'client_version'):
        if body.get(f) is not None and not isinstance(body[f], str):
            return f'{f} muss ein Text sein'
    for f in ('to', 'cc'):
        v = body.get(f)
        if v is None:
            continue
        if not isinstance(v, list) or not all(isinstance(x, (dict, str)) for x in v):
            return f'{f} muss eine Liste von Adressen sein'
    if body.get('attach_to') is not None and not isinstance(body['attach_to'], str):
        return 'attach_to muss eine Aufgaben-ID sein'
    return ''


def _read_body():
    """(body, error_response). Größe, JSON und Typen in einem Schritt."""
    if (request.content_length or 0) > _MAX_REQUEST:
        return None, (jsonify({'error': 'Die E-Mail ist zu groß (max. 2 MB)'}), 413)
    body = request.get_json(silent=True)
    if body is None or not isinstance(body, dict):
        return None, (jsonify({'error': 'Ungültiges oder fehlendes JSON'}), 400)
    err = _validate(body)
    if err:
        return None, (jsonify({'error': err}), 400)
    return body, None


def _fmt_addr(name, addr):
    name, addr = (name or '').strip(), (addr or '').strip()
    if name and addr and name.lower() != addr.lower():
        return f'{name} <{addr}>'
    return addr or name


def _recipient_line(values):
    out = []
    for v in (values or [])[:_MAX_RECIPIENTS]:
        if isinstance(v, dict):
            out.append(_fmt_addr(v.get('name'), v.get('address') or v.get('email')))
        else:
            out.append(str(v or '').strip())
    line = ', '.join([x for x in out if x])
    more = len(values or []) - _MAX_RECIPIENTS
    if more > 0:
        line += f' (+{more} weitere)'
    return line[:_MAX_FIELD * 2]


def _fmt_received(raw):
    """ISO-Zeitstempel des Add-ins → „30.09.2026 14:05" in Ortszeit (TZ des Containers)."""
    raw = str(raw or '').strip()[:_MAX_FIELD]
    if not raw:
        return ''
    try:
        dt = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime('%d.%m.%Y %H:%M')
    except ValueError:
        return raw


def _mail_text(body, marker='[E-Mail aus Outlook]'):
    """Kopfblock (Von/An/Cc/Datum) + Klartext, gekappt mit sichtbarem Hinweis."""
    sender = _fmt_addr(body.get('from_name'), body.get('from_addr'))
    header = [marker]
    if sender:
        header.append(f'Von: {sender}')
    to_line = _recipient_line(body.get('to'))
    if to_line:
        header.append(f'An: {to_line}')
    cc_line = _recipient_line(body.get('cc'))
    if cc_line:
        header.append(f'Cc: {cc_line}')
    received = _fmt_received(body.get('received_at'))
    if received:
        header.append(f'Datum: {received}')
    text = str(body.get('body_text') or '').strip()
    combined = '\n'.join(header) + ('\n\n' + text if text else '')
    if len(combined) > _MAX_BODY:
        hint = '\n\n[… gekürzt — vollständiger Text in Outlook]'
        combined = combined[:_MAX_BODY - len(hint)] + hint
    return combined, sender


def _build_description(body):
    """Beschreibung der neuen Aufgabe. Der Absender geht zusätzlich als `contact` durch
    ingest._build_description, das die Zeile „Ansprechpartner: …" gewohnt anhängt."""
    combined, sender = _mail_text(body)
    return ingest._build_description({'description': combined, 'contact': sender})


def _task_url(task_id):
    base = (db.get_settings().get('outlook_public_url') or '').rstrip('/')
    return f'{base}/?task={task_id}' if base and task_id else ''


def _order_url(import_id):
    base = (db.get_settings().get('outlook_public_url') or '').rstrip('/')
    return f'{base}/?order={import_id}' if base else ''


def _customer_filter(user):
    allowed = auth.customer_locations(user)
    return lambda c: auth.customer_visible(allowed, c)


def _related_customer(related, user):
    """Kunde der zugehörigen Aufgabe — nur, wenn der Benutzer Aufgabe oder Kunden sehen darf."""
    name = ((related or {}).get('customer') or '').strip()
    if not name or _brief(related, user)['visible']:
        return name
    row = next((c for c in db.get_customers() if c['name'].lower() == name.lower()), None)
    return name if row and _customer_filter(user)(row) else ''


def _brief(task, user, extra=None):
    """Aufgabe für die Antwort ans Add-in — nur so viel, wie der Benutzer sehen darf.
    Außerhalb seiner Sichtbarkeit bleibt es bei der Ticketnummer: er erfährt, DASS es
    die Aufgabe gibt (sonst legte er eine Dublette an), aber nicht, was drinsteht."""
    import routes
    vis = routes.visible_roles_for(user)
    role = task.get('role') or 'inbox'
    out = {'task_id': task['id'], 'ticket_id': task.get('ticket_id', ''),
           'visible': vis is None or role in vis}
    if out['visible']:
        out.update({
            'title':     task.get('title', ''),
            'customer':  task.get('customer', ''),
            'status':    task.get('status', ''),
            'role':      role,
            'role_name': _role_name(role),
            'archived':  bool(task.get('archived')),
            'task_url':  _task_url(task['id']),
        })
    else:
        out['task_id'] = ''
    if extra:
        out.update(extra)
    return out


def _ticket_ids_in(text):
    """Ticketnummern im Text: kanonisch/beschriftet (routes._find_ticket_id) und — bei
    aktivem internem Nummernkreis mit Präfix — Nummern dieses Kreises („SV-0042")."""
    import routes
    out = []
    tid = routes._find_ticket_id(text)
    if tid:
        out.append(tid)
    s = db.get_settings()
    prefix = (s.get('ticket_number_prefix') or '').strip()
    if s.get('ticket_autonumber_enabled') == '1' and prefix:
        for m in re.finditer(rf'(?<![\w-]){re.escape(prefix)}\d+(?!\w)', text or '', re.IGNORECASE):
            cand = prefix + m.group(0)[len(prefix):]
            if cand not in out:
                out.append(cand)
    return out


def _related_task(body, exclude_id=''):
    """Aufgabe, zu der diese Mail vermutlich gehört: erst die Ticketnummer (Betreff vor
    Text — im zitierten Verlauf stehen oft fremde Nummern), dann der Mail-Verlauf.
    Rückgabe (task, grund) oder (None, '')."""
    subject = str(body.get('subject') or '')
    for text in (subject, str(body.get('body_text') or '')[:4000]):
        for tid in _ticket_ids_in(text):
            task = db.get_task_by_ticket_id(tid)
            if task and task['id'] != exclude_id and not task.get('parent_task_id'):
                return task, 'ticket'
    task = db.get_task_by_conversation(body.get('conversation_id'))
    if task and task['id'] != exclude_id:
        return task, 'conversation'
    return None, ''


def _after_create_async(task_id, mail, need_ai, classify, visible=None):
    """Hintergrund nach dem Anlegen, in fester Reihenfolge: erst der KI-Rückfall für den
    Kunden, DANN die Klassifizierung — sonst sähe sie den Kunden noch nicht und könnte
    Projekt/Meilenstein nicht zuordnen. Schreibt den Kunden nur, wenn er noch leer ist
    (der Benutzer kann ihn inzwischen im Board gesetzt haben)."""
    try:
        if need_ai:
            res = customer_match.resolve_customer(mail, use_ai=True, visible=visible)
            task = db.get_task(task_id)
            if res['customer'] and res['method'] == 'ai' and task \
                    and not (task.get('customer') or '').strip():
                db.update_task(task_id, {'customer': res['customer']}, username='Outlook')
                src = db.get_email_source_by_task(task_id)
                if src:
                    db.update_email_source_match(src['id'], res['customer'], 'ai')
                db.log_activity(task_id, 'Outlook',
                                f"AI — Kunde aus Absenderdomain: {res['domain']} → {res['customer']}")
            elif res['error']:
                db.log_activity(task_id, 'Outlook',
                                'AI-Kundenzuordnung fehlgeschlagen — bitte Kunde von Hand setzen')
    except Exception as e:
        print(f'outlook customer match {task_id}: {type(e).__name__}')
    if classify:
        ingest._classify_async([task_id])


# ── Anmeldung ────────────────────────────────────────────────────────────────

@outlook_bp.post('/login')
def login():
    """Benutzername + Passwort gegen ein persönliches Token tauschen.

    Nutzt bewusst dieselbe Absicherung wie die Web-Anmeldung: Lockout nach 5 Fehlversuchen
    je (Benutzer, IP) und ein Eintrag in der Login-Historie."""
    if not _enabled():
        return jsonify({'error': 'Die Outlook-Schnittstelle ist deaktiviert '
                                 '(Admin-Bereich → Schnittstellen)'}), 403
    body     = request.get_json(silent=True) or {}
    username = str(body.get('username') or '').strip()
    password = str(body.get('password') or '')
    device   = str(body.get('device') or 'Outlook').strip()[:100]

    key  = auth._lockout_key(username)
    wait = max(auth._lockout_active(key), auth._user_lock_active(username))
    if wait:
        return jsonify({'error': f'Zu viele Fehlversuche — bitte {wait} Sekunden warten'}), 429

    user = db.get_user_by_username(username) if username else None
    ip   = auth.client_ip()
    ua   = f'Outlook-Add-in ({device})'
    import account
    by_app_password = account.app_password_ok(user, password)
    if not by_app_password and not auth.password_ok(user, password):
        auth._lockout_fail(key)
        auth._user_lock_fail(username)
        db.log_login(user['id'] if user else '', username, 0, ip, ua)
        time.sleep(0.3)
        return jsonify({'error': 'Benutzername oder Passwort falsch'}), 401
    if user.get('totp_enabled') and not by_app_password:
        # Das Add-in kennt kein Code-Feld — App-Passwort aus den Benutzereinstellungen
        return jsonify({'error': 'Für dieses Konto ist die Zwei-Faktor-Anmeldung aktiv. '
                                 'Bitte ein App-Passwort eingeben (im Browser: '
                                 'Benutzereinstellungen → Zwei Faktoren).'}), 403
    if user.get('must_change_password'):
        return jsonify({'error': 'Bitte zuerst im Browser anmelden und das Passwort ändern.'}), 403

    auth._lockout_clear(key)
    auth._user_lock_clear(username)
    db.log_login(user['id'], user['username'], 1, ip, ua)
    # Das Add-in legt sein Token in den roamingSettings des Postfachs ab — die gelten für
    # alle Geräte. Eine Neuanmeldung überschreibt dort das alte Token; schickt das Add-in
    # es mit, wird es hier widerrufen, statt als unsichtbare Leiche weiterzuleben.
    header = request.headers.get('Authorization', '')
    old_raw = header[7:].strip() if header[:7].lower() == 'bearer ' else ''
    if old_raw:
        old = db.find_client_token_by_hash(auth.hash_token(old_raw))
        if old:
            db.delete_client_token(old['id'])
    # Ein Gerät = ein Token: eine erneute Anmeldung desselben Geräts ersetzt das alte,
    # damit die Geräteliste nicht bei jedem Neuinstallieren wächst.
    for row in db.get_client_tokens(user['id']):
        if row.get('client') == 'outlook' and row.get('name') == device:
            db.delete_client_token(row['id'])
    token = secrets.token_urlsafe(32)
    db.create_client_token(user['id'], device, auth.hash_token(token), token[:8], 'outlook')
    return jsonify({'token': token, **_identity(user),
                    'token_idle_days': auth.TOKEN_IDLE_DAYS}), 201


def _identity(user):
    role = (user.get('employee_role') or '').strip()
    emp  = db.get_employees().get(role) if role else None
    return {
        'username':       user.get('username', ''),
        'employee_role':  role,
        'employee_name':  (emp or {}).get('name', '') or role,
        'has_employee':   bool(emp),
        'version':        config.APP_VERSION,
    }


@outlook_bp.get('/me')
@auth.client_token_required
def me():
    """Identität + Serverzustand — das Add-in prüft damit die Verbindung."""
    return jsonify({**_identity(g.token_user), 'enabled': _enabled(),
                    'token_expires_at': auth.token_expires_at(
                        {**g.token_row, 'last_used_at': datetime.now().isoformat()}
                    ).isoformat(timespec='seconds'),
                    'features': ['lookup', 'attach', 'task_url']
                    + (['order_import'] if auth.can_import_orders(g.token_user) else [])})


@outlook_bp.post('/logout')
@auth.client_token_required
def logout():
    db.delete_client_token(g.token_row['id'])
    return jsonify({'ok': True})


# ── Mail prüfen (liest nur) ──────────────────────────────────────────────────

@outlook_bp.post('/lookup')
@auth.client_token_required
def lookup():
    """Was weiß der Dispatcher schon über diese Mail? Schreibt nichts.

    existing — genau diese Mail wurde schon übernommen (als Aufgabe oder Kommentar);
    related  — eine Aufgabe, zu der sie vermutlich gehört (Ticketnummer/Verlauf);
    customer — welcher Kunde bei einer Neuanlage erkannt würde (ohne KI-Stufe)."""
    if not _enabled():
        return jsonify({'error': 'Die Outlook-Schnittstelle ist deaktiviert '
                                 '(Admin-Bereich → Schnittstellen)'}), 403
    body, err = _read_body()
    if err:
        return err
    user = g.token_user
    out = {'existing': None, 'related': None, 'customer': None}

    src = db.get_email_source_by_message_id(
        str(body.get('message_id') or '').strip()[:_MAX_MSGID])
    task = db.get_task(src['task_id']) if src else None
    if task:
        out['existing'] = _brief(task, user, {'kind': src.get('kind') or 'task'})

    related, reason = _related_task(body, exclude_id=task['id'] if task else '')
    if related:
        out['related'] = _brief(related, user, {'reason': reason})

    if _related_customer(related, user):
        out['customer'] = {'name': related['customer'], 'method': 'ticket',
                           'source': reason, 'domain': ''}
    else:
        res = customer_match.resolve_customer(body, use_ai=False, visible=_customer_filter(user))
        out['customer'] = {'name': res['customer'], 'method': res['method'],
                           'source': res['source'], 'domain': res['domain']}
    return jsonify(out)


# ── Mail übernehmen ──────────────────────────────────────────────────────────

@outlook_bp.post('/email')
@auth.client_token_required
def create_from_email():
    if not _enabled():
        return jsonify({'error': 'Die Outlook-Schnittstelle ist deaktiviert '
                                 '(Admin-Bereich → Schnittstellen)'}), 403
    body, err = _read_body()
    if err:
        return err

    message_id = str(body.get('message_id') or '').strip()[:_MAX_MSGID]
    if not message_id:
        return jsonify({'error': 'message_id fehlt'}), 400
    conversation_id = str(body.get('conversation_id') or '').strip()[:_MAX_MSGID]
    user = g.token_user

    attach_to = str(body.get('attach_to') or '').strip()
    if attach_to:
        return _attach(body, message_id, conversation_id, attach_to, user)

    # „Nur lesen"-Konten legen keine Aufgaben an (Anhängen an Bestehende = Kommentar, ok)
    if auth.is_read_only(user):
        return jsonify({'error': 'Ihr Konto hat nur Leserechte', 'code': 'read_only'}), 403

    assign = str(body.get('assign') or 'inbox').strip().lower()
    if assign not in ('me', 'inbox'):
        return jsonify({'error': "assign muss 'me' oder 'inbox' sein"}), 400
    role = 'inbox'
    if assign == 'me':
        role = (user.get('employee_role') or '').strip()
        if not role:
            return jsonify({'error': 'Deinem Benutzer ist kein Mitarbeiter zugeordnet — '
                                     'bitte im Admin-Bereich nachtragen oder die Aufgabe '
                                     'in den Eingang legen.'}), 400
        if role not in db.get_employees():
            return jsonify({'error': f'Der zugeordnete Mitarbeiter „{role}" existiert nicht mehr — '
                                     'bitte im Admin-Bereich prüfen.'}), 400

    title     = _clean_subject(body.get('subject')) or '(ohne Betreff)'
    from_addr = str(body.get('from_addr') or '').strip()[:_MAX_FIELD]
    from_name = str(body.get('from_name') or '').strip()[:_MAX_FIELD]

    # Kunde: Ticketbezug zuerst (die Folgemail gehört zum Kunden der bestehenden Aufgabe),
    # dann die billigen Stufen synchron. Der KI-Rückfall zieht im Hintergrund nach.
    related, _reason = _related_task(body)
    if _related_customer(related, user):
        res = {'customer': related['customer'], 'method': 'ticket',
               'addr': from_addr, 'domain': db.normalize_domain(from_addr), 'source': 'from'}
    else:
        res = customer_match.resolve_customer({**body, 'subject': title}, use_ai=False,
                                              visible=_customer_filter(user))
    customer, method = res['customer'], res['method']

    with _mail_lock:
        dup = _duplicate_response(message_id, user)
        if dup:
            return dup
        task = db.create_task({
            'title':       title,
            'description': _build_description(body),
            'customer':    customer,
            'status':      'Neu',
            'role':        role,
            'priority':    'Mittel',
            'created_by':  user.get('username', ''),
            'created_via': 'outlook',
        })
        try:
            db.create_email_source(task['id'], message_id, from_addr, from_name,
                                   res['domain'], customer, method,
                                   conversation_id=conversation_id, kind='task',
                                   match_addr=res['addr'])
        except sqlite3.IntegrityError:
            # Kann nur noch von außerhalb des Locks kommen (zweiter Prozess) — die eben
            # angelegte Aufgabe wieder entfernen und wie eine Dublette antworten.
            db.delete_task(task['id'])
            return _duplicate_response(message_id, user) or (
                jsonify({'error': 'Die E-Mail wird gerade schon übernommen'}), 409)

    sender = _fmt_addr(from_name, from_addr) or '(unbekannt)'
    username = user.get('username', '')
    routes._log_task_created(task, username, f'Aufgabe erstellt (Outlook: {sender})')   # Issue #4
    if customer:
        how = {'domain': f"Absenderdomain {res['domain']}",
               'number': 'Kundennummer im Text', 'text': 'Kundenname im Text',
               'heuristic': f"Absenderdomain {res['domain']} (Namensabgleich)",
               'ticket': 'Ticketbezug'}.get(method, method)
        via = {'forwarded': ' (Originalabsender der Weiterleitung)',
               'recipient': ' (Empfänger der gesendeten Mail)'}.get(res.get('source'), '')
        db.log_activity(task['id'], 'Outlook', f'Kunde aus {how}{via} → {customer}')

    settings = db.get_settings()
    need_ai = (not customer and bool(res['domain']) and not res.get('hidden')
               and not customer_match.is_excluded(res['domain'])
               and settings.get('outlook_domain_ai_fallback') == '1'
               and settings.get('ai_provider') != 'disabled')
    classify = settings.get('outlook_auto_classify') == '1'
    if need_ai or classify:
        threading.Thread(target=_after_create_async,
                         args=(task['id'], {**body, 'subject': title}, need_ai, classify, _customer_filter(user)),
                         daemon=True).start()

    return jsonify({
        'duplicate':        False,
        'attached':         False,
        'task_id':          task['id'],
        'ticket_id':        task.get('ticket_id', ''),
        'title':            task['title'],
        'customer':         customer,
        'customer_matched': bool(customer),
        'customer_pending': need_ai,
        'match_method':     method,
        'match_source':     res.get('source', 'from'),
        'role':             role,
        'role_name':        _role_name(role),
        'task_url':         _task_url(task['id']),
        'related':          _brief(related, user, {'reason': _reason}) if related else None,
    }), 201


def _duplicate_response(message_id, user):
    """Antwort, wenn genau diese Mail schon übernommen wurde — sonst None.
    Eine Herkunftszeile ohne Aufgabe (Aufgabe gelöscht) wird aufgeräumt."""
    existing = db.get_email_source_by_message_id(message_id)
    if not existing:
        return None
    task = db.get_task(existing['task_id'])
    if not task:
        db.delete_email_source(existing['id'])
        return None
    brief = _brief(task, user)
    return jsonify({
        'duplicate':        True,
        'attached':         (existing.get('kind') or 'task') == 'comment',
        **brief,
        'customer_matched': bool((task.get('customer') or '').strip()) if brief['visible'] else False,
        'match_method':     existing.get('match_method', '') if brief['visible'] else '',
    }), 200


def _attach(body, message_id, conversation_id, task_id, user):
    """Mail als Kommentar an eine bestehende Aufgabe hängen — eine Folgemail ist kein
    neuer Vorgang. Eine erledigte Aufgabe wird wieder geöffnet, eine archivierte
    zurückgeholt: die Mail heißt, dass der Kunde sich erneut gemeldet hat. Konten mit
    „Nur lesen“ hängen nur den Kommentar an."""
    import routes
    task = db.get_task(task_id)
    vis = routes.visible_roles_for(user)
    if not task or (vis is not None and (task.get('role') or 'inbox') not in vis):
        return jsonify({'error': 'Aufgabe nicht gefunden'}), 404
    username = user.get('username', '')
    # Nur lesen: der Kommentar ist erlaubt, Status und Archiv bleiben, wie sie sind
    reopen = not auth.is_read_only(user)
    text, sender = _mail_text(body, marker='[E-Mail aus Outlook angehängt]')
    subject = _clean_subject(body.get('subject'))
    if subject:
        text = text.replace('\n', f'\nBetreff: {subject}\n', 1)

    with _mail_lock:
        dup = _duplicate_response(message_id, user)
        if dup:
            return dup
        try:
            db.create_email_source(task['id'], message_id,
                                   str(body.get('from_addr') or '').strip()[:_MAX_FIELD],
                                   str(body.get('from_name') or '').strip()[:_MAX_FIELD],
                                   db.normalize_domain(body.get('from_addr') or ''),
                                   task.get('customer', ''), 'attached',
                                   conversation_id=conversation_id, kind='comment')
        except sqlite3.IntegrityError:
            return _duplicate_response(message_id, user) or (
                jsonify({'error': 'Die E-Mail wird gerade schon übernommen'}), 409)
        db.create_comment(task['id'], text, username)

    db.log_activity(task['id'], username, f'E-Mail angehängt (Outlook: {sender or "(unbekannt)"})')
    updates, notes = {}, []
    if reopen and task.get('archived'):
        updates['archived'] = 0
        notes.append('aus dem Archiv geholt')
    if reopen and task.get('status') == 'Erledigt':
        updates['status'] = 'In Bearbeitung'
        notes.append('wieder geöffnet')
    if updates:
        db.log_activity(task['id'], username, 'Neue E-Mail — Aufgabe ' + ' und '.join(notes))
        new = db.update_task(task['id'], updates, username=username)
        if new:
            routes._log_task_changes(task, new, username)   # „Status → In Bearbeitung“ (Issue #4)
    task = db.get_task(task['id'])
    return jsonify({
        'duplicate': False,
        'attached':  True,
        'reopened':  'status' in updates,
        'unarchived': 'archived' in updates,
        **_brief(task, user),
    }), 201


def _role_name(role):
    if not role or role == 'inbox':
        return 'Eingang'
    emp = db.get_employees().get(role) or {}
    return emp.get('name', '') or role


# ── Auftrag einlesen: Mail samt Anlagen in den offenen Import legen ──────────

def _mail_as_eml(body):
    """Mail-Felder des Add-ins als .eml — so liegt sie wie jede andere E-Mail am Projekt."""
    msg = EmailMessage()
    clean = lambda v, n: re.sub(r'[\r\n]+', ' ', str(v or '')).strip()[:n]
    addr = lambda a: a if isinstance(a, dict) else {'address': str(a)}
    to = ', '.join(formataddr((clean(a.get('name'), 120), clean(a.get('address') or a.get('email'), 200)))
                   for a in map(addr, (body.get('to') or [])[:_MAX_RECIPIENTS]))
    sent = None
    try:
        sent = datetime.fromisoformat(str(body.get('received_at') or '').replace('Z', '+00:00'))
    except ValueError:
        pass
    for key, value in (('From', formataddr((clean(body.get('from_name'), 200), clean(body.get('from_addr'), 200)))),
                       ('To', to), ('Subject', clean(body.get('subject'), 300)),
                       ('Date', format_datetime(sent.astimezone()) if sent else ''),
                       ('Message-ID', clean(body.get('message_id'), _MAX_MSGID))):
        if value:
            try:
                msg[key] = value
            except (ValueError, UnicodeError):
                pass
    msg['MIME-Version'] = '1.0'
    msg.set_content(str(body.get('body_text') or '') or ' ')
    return msg.as_bytes()


@outlook_bp.post('/order-import')
@auth.client_token_required
def order_import():
    """Mail und Anlagen in den offenen Entwurf „Auftrag einlesen" des Benutzers legen (weitere
    Mails sammeln sich im selben). Ausgewertet und bestätigt wird im Browser."""
    import orders
    if not _enabled():
        return jsonify({'error': 'Die Outlook-Schnittstelle ist deaktiviert '
                                 '(Admin-Bereich → Schnittstellen)'}), 403
    user = g.token_user
    if not auth.can_import_orders(user):
        return jsonify({'error': 'Auftrag einlesen dürfen nur Planer, Admins und Projektleiter.'}), 403
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({'error': 'Ungültiges oder fehlendes JSON'}), 400
    raw = body.get('attachments') or []
    err = _validate(body) or ('' if isinstance(raw, list) and len(raw) <= 50 and all(
        isinstance(a, dict) and isinstance(a.get('name'), str) and isinstance(a.get('content_base64'), str)
        for a in raw) else 'attachments muss eine Liste aus name und content_base64 sein (höchstens 50)')
    if err:
        return jsonify({'error': err}), 400
    try:
        attachments = [(a['name'], base64.b64decode(a['content_base64'], validate=True)) for a in raw]
    except (binascii.Error, ValueError):
        return jsonify({'error': 'Eine Anlage ist nicht gültig Base64-kodiert'}), 400

    username = user.get('username', '')
    with _mail_lock:                       # zwei Klicks kurz nacheinander → derselbe Entwurf
        db.purge_order_imports(30)
        draft = db.open_order_draft(user['id'])
        import_id = draft['id'] if draft else db.create_order_import(user['id'], username, via='outlook')
        subject = _clean_subject(body.get('subject')) or 'E-Mail'
        eml = _mail_as_eml(body)
        problems = [orders.store_upload(import_id, f'{subject}.eml', eml, username)]
        mail_id = db.find_order_file(import_id, hashlib.sha256(eml).hexdigest())
        problems += [orders.store_upload(import_id, n, d, username, parent_id=mail_id) for n, d in attachments]
    files = db.list_order_files(import_id)
    return jsonify({'import_id': import_id, 'problems': [p for p in problems if p],
                    'files': [{'name': f['name'], 'size': f['size'], 'error': f['error']} for f in files],
                    'url': _order_url(import_id)})
