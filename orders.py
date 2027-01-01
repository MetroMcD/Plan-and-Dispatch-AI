# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Auftrag einlesen: E-Mail-Verlauf und Angebot → geprüfte Aufgabenliste (docs/dev/orders.md).

Das Angebot führt: je Position eine Aufgabe mit den Stunden aus dem Angebot. E-Mails ergänzen
Absprachen. Die AI schlägt nur vor — `_check_row` prüft jeden Auszug und jede Stundenzahl gegen
den Originaltext, und ohne Bestätigung (`confirm`) entsteht nichts.

Sichtbar nur für Admins, Planer und Projekt-Owner, weil Angebote Preise enthalten.
"""
import io
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import getaddresses

from flask import Blueprint, jsonify, request, send_file, session

import ai_classifier
import auth
import config
import customer_match
import db
import docread
import prompt_guard
import routes

orders_bp = Blueprint('orders', __name__, url_prefix='/api')

# Stunden je Personentag: db.hours_per_day() (Einstellung, Issue #18)
_BLOCK = 12000          # Zeichen je AI-Aufruf (deutlich unter prompt_guard._SCAN_MAX)
_WORKERS = 3
_MAX_FILES = 100        # je Import, Anlagen eingeschlossen
_OPEN = ('draft', 'ready', 'error')


@orders_bp.before_request
def _require_login():
    if not session.get('user_id'):
        return jsonify({'error': 'Nicht angemeldet'}), 401


# ── Rechte ────────────────────────────────────────────────────────────────────

def may_see_files(user, project):
    """Dateien eines Projekts (Angebote mit Preisen): Admins, Planer, Projekt-Owner."""
    if not user or not project:
        return False
    cust = db.get_customer(project.get('customer_id') or '')
    if cust and not auth.customer_visible(auth.customer_locations(user), cust):
        return False
    own = user.get('employee_role') or ''
    return auth.can_plan(user) or (bool(own) and (project.get('owner_role') or '') == own)


def _import_or_404(import_id):
    user = auth.current_user()
    if not auth.can_import_orders(user):
        return None, (jsonify({'error': 'Keine Berechtigung'}), 403)
    imp = db.get_order_import(import_id, session.get('user_id', ''))
    if not imp:
        return None, (jsonify({'error': 'Nicht gefunden'}), 404)
    return imp, None


# ── Dateien ───────────────────────────────────────────────────────────────────

def store_upload(import_id, name, data, username, parent_id=''):
    """Eine Datei lesen und samt Anlagen am Import ablegen. Fehlertext oder ''.
    parent_id = E-Mail, zu der die Datei einzeln übertragen wurde (Outlook)."""
    files = db.list_order_files(import_id)
    if len(data) > config.MAX_ORDER_FILE_BYTES:
        return f'{docread.clean_name(name)}: zu groß (höchstens 20 MB je Datei).'
    # Ausgepackte Anlagen stecken schon in ihrer E-Mail — gezählt wird nur Hochgeladenes
    if sum(f['size'] for f in files if not f['parent_id'] or f['meta'].get('uploaded')) + len(data) > config.MAX_ORDER_IMPORT_BYTES:
        return f'{docread.clean_name(name)}: zusammen höchstens 60 MB je Import.'
    if len(files) >= _MAX_FILES:
        return f'Höchstens {_MAX_FILES} Dateien je Import.'
    ids = []
    for item in docread.read(name, data):
        parent = ids[item['parent']] if item['parent'] is not None else parent_id
        if parent_id and item['parent'] is None:
            item['meta']['uploaded'] = True
        fid, _new = db.add_order_file(import_id, item, parent_id=parent, username=username)
        ids.append(fid)
    return ''


_OFFER_WORDS = re.compile(r'angebot|auftragsbest|offer|quotation|quote|proposal|order.?confirm', re.I)


def _suggest_offer(files):
    """Wahrscheinlichste Angebotsdatei: Dokument mit passendem Namen, davon die neueste
    (Datum der E-Mail, in der sie hing; ohne E-Mail die zuletzt hinzugefügte)."""
    by_id = {f['id']: f for f in files}
    docs = [(i, f) for i, f in enumerate(files) if f['kind'] in ('pdf', 'docx', 'xlsx') and not f['error']]
    named = [d for d in docs if _OFFER_WORDS.search(d[1]['name'])]
    pool = named or (docs if len(docs) == 1 else [])
    if not pool:
        return ''
    mail_date = lambda f: (by_id.get(f['parent_id']) or {}).get('meta', {}).get('date', '') or f['created_at']
    return max(pool, key=lambda d: (mail_date(d[1]), d[0]))[1]['id']


def _suggest_customer(import_id):
    allowed = auth.customer_locations(auth.current_user())
    visible = lambda c: auth.customer_visible(allowed, c)
    files = db.list_order_files(import_id, with_text=True)
    text_of = lambda f: '\n'.join(p['text'] for p in f['parts'])[:8000]
    for f in files:
        if f['kind'] in ('eml', 'msg'):
            m = f['meta']
            hit = customer_match.resolve_customer(
                {'from_addr': m.get('from_addr'), 'from_name': m.get('from_name'), 'subject': m.get('subject'),
                 'to': [a for _n, a in getaddresses([m.get('to') or '']) if a], 'body_text': text_of(f)},
                use_ai=False, visible=visible)
            if hit['customer'] or hit['hidden']:
                return hit['customer']
    customers = [c for c in db.get_customers() if visible(c)]
    for f in files:
        name = customer_match.find_customer_in_text(text_of(f), customers)
        if name:
            return name
    return ''


# ── Textblöcke ────────────────────────────────────────────────────────────────

def _split(text, size):
    """An Zeilengrenzen teilen; überlange Zeilen hart."""
    out, cur = [], ''
    for line in text.split('\n'):
        while len(line) > size:
            if cur:
                out.append(cur)
                cur = ''
            out.append(line[:size])
            line = line[size:]
        if cur and len(cur) + len(line) + 1 > size:
            out.append(cur)
            cur = ''
        cur = f'{cur}\n{line}' if cur else line
    if cur.strip():
        out.append(cur)
    return out


def _pack(segments):
    """[(label, text)] → Blöcke bis _BLOCK Zeichen, Reihenfolge bleibt."""
    blocks, cur, label = [], '', ''
    for seg_label, text in segments:
        for piece in _split(text, _BLOCK):
            if cur and len(cur) + len(piece) + 2 > _BLOCK:
                blocks.append({'label': label, 'text': cur})
                cur = ''
            if not cur:
                label = seg_label
            cur = f'{cur}\n\n{piece}' if cur else piece
    if cur.strip():
        blocks.append({'label': label, 'text': cur})
    return blocks


def _file_date(f, by_id):
    return f['meta'].get('date') or (by_id.get(f['parent_id']) or {}).get('meta', {}).get('date', '')


def _blocks(files):
    """Deterministisch aus den Dateien (Wiederholung einzelner Blöcke nach Nummer möglich)."""
    by_id = {f['id']: f for f in files}
    offer, thread = [], []
    for f in files:
        if f['use'] == 'offer':
            for p in f['parts']:
                if p['text'].strip():
                    offer.append((f['name'] + (f" · S. {p['page']}" if p.get('page') else ''), p['text']))
    docs = sorted((f for f in files if f['use'] == 'thread' and any(p['text'].strip() for p in f['parts'])),
                  key=lambda f: _file_date(f, by_id))
    texts = docread.dedupe_thread(['\n'.join(p['text'] for p in f['parts']) for f in docs])
    for f, text in zip(docs, texts):
        if not text:
            continue
        m, day = f['meta'], _file_date(f, by_id)[:10]
        head = ' · '.join(x for x in (f"E-Mail vom {day}" if day and f['kind'] in ('eml', 'msg') else f"Datei {f['name']}",
                                      f"von {m['from_name'] or m['from_addr']}" if m.get('from_name') or m.get('from_addr') else '',
                                      f"Betreff: {m['subject']}" if m.get('subject') else '') if x)
        thread.append((head, f'### {head}\n{text}'))
    return _pack(offer), _pack(thread)


# ── Prüfung der AI-Antwort gegen den Originaltext ─────────────────────────────

_PRICE = re.compile(r'(?:€|\bEUR\b|\bEuro\b)\s*-?\d[\d.,]*|-?\d[\d.,]*\s*(?:€|EUR\b|Euro\b)', re.I)
_HOUR_WORD = r'h|std|stdn|stunden?|ph|hours?|hrs?|arbeitsstunden?'
_DAY_WORD = r'pt|mt|at|tw|tage?|tagen|days?|personentagen?|personentage?|manntagen?|manntage?|arbeitstagen?|arbeitstage?'
_WORD = lambda words: re.compile(rf'(?<![a-zäöüß])(?:{words})(?![a-zäöüß])', re.I)
_UNIT_RE = {'hours': _WORD(_HOUR_WORD), 'days': _WORD(_DAY_WORD)}


def _norm(text):
    return re.sub(r'[\s|\xad>*_]+', ' ', str(text or '')).strip().lower()


def _numbers(text):
    """Alle Zahlen eines Auszugs, deutsche und englische Schreibweise."""
    out = set()
    for raw in re.findall(r'\d[\d.,]*', text):
        raw = raw.rstrip('.,')
        for variant in (raw.replace('.', '').replace(',', '.'), raw.replace(',', '')):
            try:
                out.add(round(float(variant), 2))
            except ValueError:
                pass
    return out


def _no_prices(text):
    return re.sub(r'[ \t]{2,}', ' ', _PRICE.sub('', text or '')).strip()


def _locate(quote, files, by_id):
    """Fundstelle eines wörtlichen Auszugs oder None."""
    needle = _norm(quote)
    if len(needle) < 8:
        return None
    for f in files:
        for p in f['parts']:
            if needle in _norm(p['text']):
                return {'file_id': f['id'], 'file_name': f['name'], 'page': p.get('page', 0),
                        'sheet': p.get('sheet', ''), 'date': _file_date(f, by_id)[:10],
                        'mail': f['kind'] in ('eml', 'msg')}
    return None


def _iso_day(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date().isoformat()
    except (TypeError, ValueError):
        return ''


def _check_row(row, files, by_id):
    """Auszug muss wörtlich im Text stehen, Stunden (mit Einheit) und Termin müssen darin
    vorkommen. Jede Abweichung steht in `checks` — solche Zeilen sind nie vorausgewählt."""
    checks = []
    quote = row['quote']
    row['place'] = _locate(quote, files, by_id) or {}
    if not row['place']:
        checks.append('quote')
    unit, qty = row['unit'], row['quantity']
    hours = qty * (db.hours_per_day() if unit == 'days' else 1) if unit in _UNIT_RE else 0
    if hours:
        if not row['place'] or round(qty, 2) not in _numbers(quote) or not _UNIT_RE[unit].search(quote):
            checks.append('hours')
        if hours > 1000:
            checks.append('hours_max')
    row['hours'] = round(hours, 2)
    if row.get('due_date'):
        day = _iso_day(row['due_date'])
        if not day or not {float(int(day[8:])), float(int(day[5:7]))} & _date_numbers(quote):
            checks.append('due')
        row['due_date'] = day
    for k in ('title', 'description'):
        row[k] = _no_prices(row[k])
    row['checks'] = checks
    return row


def _date_numbers(quote):
    return {float(n) for n in re.findall(r'\d{1,2}', quote)}


def _offer_rows(index, data, files, by_id):
    rows = []
    for i, p in enumerate(data['positions']):
        row = _check_row({**p, 'id': f'o{index}-{i}', 'kind': 'offer', 'action': 'task', 'due_date': ''},
                         files, by_id)
        if not row['title']:
            continue
        rows.append(row)
    return rows


def _mark_offer_rows(rows):
    """Dubletten (Übersicht + Einzelseiten) erkennen und Vorauswahl setzen — über alle Blöcke."""
    seen = set()
    for r in rows:
        if r['kind'] != 'offer':
            continue
        key = (r['pos'], _norm(r['title']), r['hours'])
        r['checks'] = [c for c in r['checks'] if c != 'duplicate'] + (['duplicate'] if key in seen else [])
        seen.add(key)
        r['selected'] = r['hours'] > 0 and not r['optional'] and not r['checks']
    return rows


def _agreement_rows(index, items, positions, files, by_id, has_offer):
    rows = []
    for i, it in enumerate(items):
        ref = positions[it['position_no'] - 1]['id'] if it['position_no'] else ''
        row = _check_row({**it, 'id': f'a{index}-{i}', 'kind': 'agreement', 'pos': '', 'optional': False,
                          'ref': ref}, files, by_id)
        if not row['title']:
            continue
        row.pop('position_no')
        # Zu einer Position → Ergänzung; ohne Angebot → Aufgabe; sonst entscheidet der Benutzer.
        row['action'] = 'note' if ref else '' if has_offer else 'task'
        row['selected'] = bool(row['action']) and not row['checks']
        rows.append(row)
    return rows


def _offer_total(totals):
    """Im Angebot genannte Summe in Stunden; nur belegt, sonst None. Letzte Nennung zählt."""
    hit = None
    for t in totals:
        if t['ok'] and t['hours']:
            hit = t['hours']
    return hit


# ── Auswertung im Hintergrund ─────────────────────────────────────────────────

def _run_block(fn, text, depth=0):
    """AI-Aufruf; abgeschnittene Antwort → Block halbieren (höchstens zweimal)."""
    try:
        return [fn(text)]
    except ai_classifier.TruncatedAnswer:
        if depth >= 2 or len(text) < 1500:
            raise
        out = []
        for half in _split(text, len(text) // 2 + 1):
            out += _run_block(fn, half, depth + 1)
        return out


def _analyze(import_id, only=None):
    """only = fehlgeschlagene Blöcke [(kind, index)] einer Wiederholung; None = alles neu.
    REINE Hintergrundfunktion (kein session/request)."""
    files = db.list_order_files(import_id, with_text=True)
    by_id = {f['id']: f for f in files}
    offer_files = [f for f in files if f['use'] == 'offer']
    thread_files = [f for f in files if f['use'] == 'thread']
    offer_blocks, thread_blocks = _blocks(files)
    imp = db.get_order_import(import_id)
    rows = imp['rows'] if only else []
    totals = imp['offer'].get('totals', []) if only else []
    todo_o = [i for i in range(len(offer_blocks)) if not only or ('offer', i) in only]
    # Neu gelesene Positionen ändern die Liste, gegen die Absprachen zugeordnet werden → alle neu
    todo_a = [i for i in range(len(thread_blocks)) if not only or todo_o or ('thread', i) in only]
    errors, state = [], {'done': 0}
    lock = threading.Lock()

    def alive(**fields):
        return bool(db.update_order_import(import_id, only_status=('running',), **fields))

    if not alive(total=len(todo_o) + len(todo_a), analyzed=0):
        return
    cfg = ai_classifier._ai_config()

    def work(kind, i, blocks, fn):
        res = None
        if alive():
            try:
                res = _run_block(fn, blocks[i]['text'])
            except Exception as e:
                guard = ai_classifier.is_guard_error(str(e)) or isinstance(e, prompt_guard.PromptInjectionError)
                msg = str(e) if isinstance(e, ai_classifier.TruncatedAnswer) else ai_classifier._lm_error_message(e, cfg)
                with lock:
                    errors.append({'kind': kind, 'index': i, 'label': blocks[i]['label'][:200],
                                   'error': str(msg)[:300], **({'code': prompt_guard.CODE} if guard else {})})
        with lock:
            state['done'] += 1
            alive(analyzed=state['done'])
        return i, res

    with ThreadPoolExecutor(_WORKERS) as pool:
        found = [r for r in pool.map(lambda i: work('offer', i, offer_blocks, ai_classifier.extract_offer), todo_o)
                 if r[1] is not None]
    for i, parts in found:
        data = {'positions': [p for d in parts for p in d['positions']]}
        rows = [r for r in rows if not r['id'].startswith(f'o{i}-')] + _offer_rows(i, data, offer_files, by_id)
        totals = [t for t in totals if t['block'] != i]
        for d in parts:
            t = _check_row({**d['total'], 'title': '', 'description': ''}, offer_files, by_id)
            totals.append({'block': i, 'hours': t['hours'], 'ok': not t['checks'], 'quote': t['quote']})
    order = lambda r: (r['kind'] != 'offer', *map(int, r['id'][1:].split('-')))
    rows = _mark_offer_rows(sorted(rows, key=order))
    totals.sort(key=lambda t: t['block'])

    positions = [r for r in rows if r['kind'] == 'offer' and 'duplicate' not in r['checks']]
    titles = [f"{r['pos']} {r['title']}".strip() for r in positions]
    today = datetime.now().date().isoformat()
    with ThreadPoolExecutor(_WORKERS) as pool:
        found = [r for r in pool.map(lambda i: work(
            'thread', i, thread_blocks, lambda text: ai_classifier.extract_agreements(text, titles, today)), todo_a)
                 if r[1] is not None]
    if todo_o or not only:
        rows = [r for r in rows if r['kind'] == 'offer']
    for i, parts in found:
        rows = [r for r in rows if not r['id'].startswith(f'a{i}-')]
        rows += _agreement_rows(i, [it for d in parts for it in d], positions, thread_files, by_id, bool(offer_files))
    rows.sort(key=order)
    alive(rows=rows, errors=sorted(errors, key=lambda e: (e['kind'], e['index'])), status='ready', seen=0,
          offer={'totals': totals, 'stated': _offer_total(totals), 'has_offer': bool(offer_files)})


def _analyze_async(import_id, only=None):
    def run():
        try:
            _analyze(import_id, only)
        except Exception as e:
            print(f'order import {import_id}: {type(e).__name__}: {e}')
            db.update_order_import(import_id, only_status=('running',), status='error',
                                   error='Die Auswertung ist fehlgeschlagen.')
    threading.Thread(target=run, daemon=True).start()


# ── Ausgabe ───────────────────────────────────────────────────────────────────

def _file_json(f):
    return {k: f[k] for k in ('id', 'parent_id', 'name', 'kind', 'size', 'use', 'error', 'created_by', 'created_at')} | {
        'meta': {k: f['meta'].get(k) for k in ('subject', 'from_name', 'from_addr', 'date', 'pages', 'truncated')
                 if f['meta'].get(k)}}


def _compare(imp):
    """Abgleich: Summen rechnet der Server, nie die AI."""
    offer = [r for r in imp['rows'] if r['kind'] == 'offer' and 'duplicate' not in r['checks']]
    # Unbelegtes (erfundene Position, falsche Stunden) zählt nicht als gelesen
    read = round(sum(r['hours'] for r in offer if not r['optional'] and not r['checks']), 2)
    stated = imp['offer'].get('stated')
    return {'has_offer': bool(imp['offer'].get('has_offer')), 'stated': stated, 'read': read,
            'optional': round(sum(r['hours'] for r in offer if r['optional']), 2),
            'diff': None if stated is None else round(stated - read, 2),
            'without_hours': sum(1 for r in offer if not r['hours']),
            'extra': sum(1 for r in imp['rows'] if r['kind'] == 'agreement' and not r['ref'])}


def _import_json(imp):
    files = db.list_order_files(imp['id'])
    out = {k: imp[k] for k in ('id', 'status', 'customer', 'project', 'project_id', 'total', 'analyzed', 'rows',
                               'errors', 'result', 'error', 'created_at')}
    out['files'] = [_file_json(f) for f in files]
    out['compare'] = _compare(imp)
    out['ai_host'] = ai_classifier.service_host()
    if imp['status'] == 'draft':
        out['suggested_offer'] = _suggest_offer(files)
        out['customer'] = out['customer'] or _suggest_customer(imp['id'])
    return out


# ── Routen ────────────────────────────────────────────────────────────────────

@orders_bp.get('/order-imports/open')
def open_draft():
    """Offener Entwurf des Benutzers (z. B. aus Outlook begonnen) — zum Fortsetzen."""
    if not auth.can_import_orders(auth.current_user()):
        return jsonify({'error': 'Keine Berechtigung'}), 403
    return jsonify({'draft': db.open_order_draft(session['user_id'], hours=30 * 24)})


@orders_bp.post('/order-imports')
def upload():
    """Dateien (multipart `files`) und/oder eingefügten Text ablegen; mit `import_id` ergänzen."""
    user = auth.current_user()
    if not auth.can_import_orders(user):
        return jsonify({'error': 'Keine Berechtigung'}), 403
    import_id = request.form.get('import_id') or ''
    if import_id:
        imp, err = _import_or_404(import_id)
        if err:
            return err
        if imp['status'] not in _OPEN:
            return jsonify({'error': 'Dieser Import nimmt keine Dateien mehr an.', 'code': 'closed'}), 409
    uploads = [(f.filename or 'Datei', f.read(config.MAX_ORDER_FILE_BYTES + 1))
               for f in request.files.getlist('files')[:_MAX_FILES]]
    text = (request.form.get('text') or '').strip()
    if text:
        stamp = datetime.now().strftime('%Y-%m-%d %H.%M')
        uploads.append((f'Text {stamp}.txt', text.encode('utf-8')))
    if not uploads:
        return jsonify({'error': 'Keine Datei übermittelt.'}), 400
    db.purge_order_imports(30)
    import_id = import_id or db.create_order_import(session['user_id'], session.get('username', ''))
    problems = [p for p in (store_upload(import_id, n, d, session.get('username', '')) for n, d in uploads) if p]
    return jsonify({**_import_json(db.get_order_import(import_id)), 'problems': problems})


@orders_bp.get('/order-imports/<import_id>')
def get_import(import_id):
    imp, err = _import_or_404(import_id)
    if err:
        return err
    if imp['status'] in ('ready', 'error') and not imp['seen']:
        db.update_order_import(import_id, seen=1)
    return jsonify(_import_json(imp))


@orders_bp.delete('/order-imports/<import_id>/files/<file_id>')
def remove_file(import_id, file_id):
    imp, err = _import_or_404(import_id)
    if err:
        return err
    f = db.get_project_file(file_id)
    if not f or f['import_id'] != import_id or f['project_id'] or imp['status'] not in _OPEN:
        return jsonify({'error': 'Nicht gefunden'}), 404
    doomed, files = {file_id}, db.list_order_files(import_id)
    for x in files:                         # Anlagen stehen immer hinter ihrer E-Mail
        if x['parent_id'] in doomed:
            doomed.add(x['id'])
    for fid in doomed:
        db.delete_project_file(fid)
    return jsonify(_import_json(db.get_order_import(import_id)))


@orders_bp.post('/order-imports/<import_id>/analyze')
@routes._ai_limited('order')
def analyze(import_id):
    """Auswertung starten. Body: {uses: {datei-id: offer|thread|ignore}, customer, project}
    oder {retry: true} für die fehlgeschlagenen Blöcke."""
    imp, err = _import_or_404(import_id)
    if err:
        return err
    if not ai_classifier.service_host():
        return jsonify({'error': 'KI ist deaktiviert', 'code': 'ai_disabled'}), 409
    body = request.get_json(silent=True) or {}
    if body.get('retry'):
        only = {(e['kind'], e['index']) for e in imp['errors']}
        if not only or imp['status'] != 'ready':
            return jsonify({'error': 'Es gibt nichts zu wiederholen.'}), 409
        fields, allowed = {}, ('ready',)
    else:
        only, allowed = None, _OPEN
        if (imp['result'] or {}).get('created'):
            return jsonify({'error': 'Ein Teil ist schon übernommen — bitte die Übernahme abschließen.'}), 409
        uses = body.get('uses') if isinstance(body.get('uses'), dict) else {}
        files = db.list_order_files(import_id)
        uses = {f['id']: uses[f['id']] if uses.get(f['id']) in ('offer', 'thread', 'ignore') else f['use'] for f in files}
        readable = [f for f in files if not f['error'] or f['error'] == 'limit']
        if not any(uses[f['id']] != 'ignore' for f in readable):
            return jsonify({'error': 'Keine lesbare Datei ausgewählt.'}), 400
        fields = {'customer': str(body.get('customer') or '')[:200], 'project': str(body.get('project') or '')[:200]}
        db.set_file_use(import_id, uses)
    if not db.update_order_import(import_id, only_status=allowed, status='running', error='', total=0,
                                  analyzed=0, **fields):
        return jsonify({'error': 'Die Auswertung läuft bereits.', 'code': 'running'}), 409
    _analyze_async(import_id, only)
    return jsonify({'ok': True})


@orders_bp.delete('/order-imports/<import_id>')
def discard(import_id):
    """Verwerfen: Entwurf samt Dateien löschen. Übernommen → nur der Eintrag verschwindet."""
    imp, err = _import_or_404(import_id)
    if err:
        return err
    if imp['status'] == 'writing':
        return jsonify({'error': 'Die Übernahme läuft gerade.'}), 409
    if not db.update_order_import(import_id, only_status=('draft', 'running', 'ready', 'error', 'done'),
                                  status='cancelled'):
        return jsonify({'error': 'Nicht gefunden'}), 404
    db.purge_order_imports(30)
    return jsonify({'ok': True})


def _target(body, user):
    """(customer, project_row|None, project_name, error) — Rechte und Ziel prüfen."""
    bad = lambda msg, code=400, **kw: (None, None, '', (jsonify({'error': msg, **kw}), code))
    allowed = auth.customer_locations(user)
    customer = next((c for c in db.get_customers() if auth.customer_visible(allowed, c)
                     and c['name'].lower() == str(body.get('customer') or '').strip().lower()), None)
    if not customer:
        return bad('Bitte einen vorhandenen Kunden wählen.')
    name = re.sub(r'\s+', ' ', str(body.get('project') or '')).strip()[:200]
    if not name:
        return bad('Bitte ein Projekt angeben.')
    row = next((p for p in db.get_projects(customer['id']) if p['name'].lower() == name.lower()), None)
    own = user.get('employee_role') or ''
    if not auth.can_plan(user) and not (row and own and (row.get('owner_role') or '') == own):
        return bad('Ohne Planer-Recht nur für Projekte, die du als Owner führst.', 403)
    return customer, row, (row or {}).get('name') or name, None


def _clean_rows(body, imp):
    """Bestätigte Zeilen gegen den gespeicherten Vorschlag prüfen. (tasks, notes, error)"""
    known = {r['id']: r for r in imp['rows']}
    tasks, notes = [], {}
    for raw in body.get('rows') if isinstance(body.get('rows'), list) else []:
        base = known.get(str((raw or {}).get('id') or '')) if isinstance(raw, dict) else None
        action = (raw or {}).get('action') if isinstance(raw, dict) else ''
        if not base or action == 'skip':
            continue
        title = re.sub(r'\s+', ' ', str(raw.get('title') or base['title'])).strip()[:300]
        if action not in ('task', 'request', 'note') or (action == 'note' and not base.get('ref')):
            return None, None, f'„{title}“: bitte entscheiden, was daraus wird.'
        due = str(raw.get('due_date') if raw.get('due_date') is not None else base.get('due_date') or '').strip()
        if due and not _iso_day(due):
            return None, None, f'„{title}“: ungültiges Datum.'
        try:
            hours = round(float(str(raw.get('hours') if raw.get('hours') not in (None, '') else 0).replace(',', '.')), 2)
        except ValueError:
            hours = -1
        if not 0 <= hours <= 1000:
            return None, None, f'„{title}“: Stunden müssen zwischen 0 und 1000 liegen.'
        row = {**base, 'title': title, 'due_date': due, 'hours': hours, 'action': action,
               'description': str(raw.get('description') if raw.get('description') is not None else base['description'])[:20000]}
        if action == 'note':
            notes.setdefault(base['ref'], []).append(row)
        else:
            if action == 'request' and not hours:
                return None, None, f'„{title}“: Ein Nachtrag braucht Stunden.'
            tasks.append(row)
    missing = [n['title'] for ref, ns in notes.items() if ref not in {t['id'] for t in tasks} for n in ns]
    if missing:
        return None, None, f'„{missing[0]}“ ergänzt eine Position, die nicht ausgewählt ist.'
    return tasks, notes, None


def _note_text(n, german):
    """Absprache als Ergänzung der Aufgabenbeschreibung, mit Herkunft."""
    p = n.get('place') or {}
    src = p.get('file_name', '')
    if p.get('mail') and p.get('date'):
        day = '.'.join(reversed(p['date'].split('-')))
        src = f'E-Mail vom {day}' if german else f'e-mail of {day}'
    body = n['title'] + (f": {n['description']}" if n['description'] and n['description'] != n['title'] else '')
    return f"{'Absprache' if german else 'Agreement'}{f' ({src})' if src else ''}: {body}"


@orders_bp.post('/order-imports/<import_id>/confirm')
def confirm(import_id):
    """Übernehmen: Projekt → Dateien → Budget → Aufgaben (so greift die automatische Freigabe).
    Einmalig: der Statuswechsel ready→writing ist die Sperre. Bricht es mittendrin ab, steht in
    `result.created`, was schon angelegt ist; erneutes Bestätigen setzt dort fort.

    Ohne Auswertung (AI aus) legt der Aufruf nur die Dateien am Projekt ab."""
    imp, err = _import_or_404(import_id)
    if err:
        return err
    user, body = auth.current_user(), request.get_json(silent=True) or {}
    customer, project, project_name, err = _target(body, user)
    if err:
        return err
    if (imp['result'] or {}).get('created') and imp['project_id'] != (project or {}).get('id'):
        return jsonify({'error': 'Ein Teil ist schon in einem anderen Projekt angelegt — bitte dasselbe Projekt wählen.'}), 409
    tasks, notes, problem = _clean_rows(body, imp)
    if problem:
        return jsonify({'error': problem}), 400
    budget = routes._UNSET
    if body.get('set_budget'):
        budget, err = routes._project_budget_body({'budget_hours': body.get('budget_hours')},
                                                  (project or {}).get('budget_hours'))
        if err:
            return err
        if (budget is not routes._UNSET and (project or {}).get('budget_hours') is not None
                and not body.get('replace_budget')):
            return jsonify({'error': 'Das Projekt hat schon ein Budget — bitte das Überschreiben bestätigen.',
                            'code': 'budget_exists', 'budget_hours': project['budget_hours']}), 409
    if not db.update_order_import(import_id, only_status=_OPEN, status='writing'):
        return jsonify({'error': 'Dieser Import ist bereits übernommen.', 'code': 'closed'}), 409

    username, uid = session.get('username', ''), session.get('user_id', '')
    german = (user.get('language') or 'en') == 'de'
    result = dict(imp['result'] or {})
    created = result.setdefault('created', {})       # Zeilen-id → Aufgaben-id
    try:
        if not project:
            project = db.create_project(customer['id'], project_name)
        db.update_order_import(import_id, project_id=project['id'])
        senders = {f['id']: (f['meta'].get('from_addr') or '').lower() for f in db.list_order_files(import_id)}
        file_ids = db.assign_files_to_project(import_id, project['id'])
        if budget is not routes._UNSET:
            db.set_project_budget(project['id'], budget, username=username, user_id=uid)
        contacts = {(c.get('email') or '').strip().lower(): c['id'] for c in db.get_contacts(customer['id'])
                    if (c.get('email') or '').strip()}
        for row in tasks:
            if row['id'] in created:
                continue
            extra = notes.get(row['id'], [])
            description = '\n\n'.join(x for x in [row['description'].strip(), *(_note_text(n, german) for n in extra)] if x)
            sources = [row, *extra]
            contact = next((contacts[senders[fid]] for fid in
                            ((r.get('place') or {}).get('file_id') for r in sources)
                            if senders.get(fid) in contacts), '')
            task = db.create_task({
                'title': row['title'], 'description': description, 'customer': customer['name'],
                'project': project['name'], 'contact_id': contact, 'role': 'inbox', 'status': 'Neu',
                'estimated_hours': row['hours'], 'change_request': 1 if row['action'] == 'request' else 0,
                'due_date': row['due_date'] or min((n['due_date'] for n in extra if n['due_date']), default=''),
                'created_by': username, 'created_via': 'angebot'})
            created[row['id']] = task['id']
            db.update_order_import(import_id, result=result)
            for r in sources:
                p = r.get('place') or {}
                db.add_task_source(task['id'], file_ids.get(p.get('file_id'), ''), p.get('file_name', ''),
                                   {k: p[k] for k in ('page', 'sheet', 'date', 'mail') if p.get(k)}, r['quote'])
            place = row.get('place') or {}
            routes._log_task_created(task, username, 'aus Auftrag eingelesen'   # Issue #4
                                     + (f" ({place['file_name']})" if place.get('file_name') else ''))
    except Exception as e:
        print(f'order confirm {import_id}: {type(e).__name__}: {e}')
        db.update_order_import(import_id, status='ready', result=result)
        return jsonify({'error': 'Die Übernahme ist unterbrochen. Bereits Angelegtes bleibt — bitte erneut '
                                 'übernehmen, es entsteht nichts doppelt.', 'created': len(created)}), 500
    result['tasks'] = len(created)
    db.update_order_import(import_id, status='done', seen=1, customer=customer['name'], project=project['name'],
                           project_id=project['id'], result=result, rows=[])
    return jsonify({'ok': True, 'tasks': len(created), 'task_ids': list(created.values()),
                    'project_id': project['id'], 'project': project['name'], 'customer': customer['name'],
                    'budget': db.project_budget_summary(customer['name'], project['name'])})


# ── Dateien am Projekt und Quelle an der Aufgabe ──────────────────────────────

def _file_or_404(file_id, content=False):
    f = db.get_project_file(file_id, with_content=content)
    user = auth.current_user()
    if f and f['project_id']:
        ok = may_see_files(user, db.get_project(f['project_id']))
    else:                                   # noch nicht übernommen: nur der eigene Import
        ok = bool(f) and bool(db.get_order_import(f['import_id'], session.get('user_id', '')))
    return f if ok else None


@orders_bp.get('/project-files/<file_id>')
def download(file_id):
    f = _file_or_404(file_id, content=True)
    if not f:
        return jsonify({'error': 'Nicht gefunden'}), 404
    # Nie im Browser darstellen: fremde Datei, gleiche Herkunft wie die App
    resp = send_file(io.BytesIO(f['content'] or b''), mimetype='application/octet-stream',
                     as_attachment=True, download_name=f['name'])
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp


@orders_bp.delete('/project-files/<file_id>')
def delete_file(file_id):
    f = _file_or_404(file_id)
    if not f or not f['project_id'] or auth.is_read_only(auth.current_user()):
        return jsonify({'error': 'Nicht gefunden'}), 404
    db.delete_project_file(file_id)
    return jsonify({'ok': True})


@orders_bp.get('/project-master/<pid>/files')
def project_files(pid):
    if not may_see_files(auth.current_user(), db.get_project(pid)):
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify({'files': [_file_json(f) for f in db.list_project_files(pid)]})


@orders_bp.get('/tasks/<task_id>/sources')
def task_sources(task_id):
    """Herkunft einer Aufgabe. Auszug und Datei nur mit Dateirecht (Preise)."""
    task, err = routes._task_or_404(task_id)
    if err:
        return err
    may = may_see_files(auth.current_user(),
                        db.get_project_by_names(task.get('customer', ''), task.get('project', '')))
    return jsonify({'sources': [
        {'file_name': s['file_name'], 'place': s['place'],
         'file_id': s['file_id'] if may and s['project_id'] else '', 'quote': s['quote'] if may else ''}
        for s in db.get_task_sources(task_id)]})
