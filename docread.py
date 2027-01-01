# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dateien lesen: E-Mail (.eml/.msg), PDF, Word, Excel, Text → Klartext mit Fundstellen.

Flask- und db-frei. Alle Eingaben sind fremd: der Typ wird am INHALT erkannt (nie an der
Endung), Entpacktes, Seiten, Text, Tiefe und Anzahl der Anlagen sind begrenzt, externe
Inhalte (Bilder, Verweise in HTML-Mails) werden nie geladen. Keine Texterkennung: ein
gescanntes PDF meldet `no_text`.

`pypdf`/`olefile` werden erst beim Gebrauch importiert; fehlt eine Bibliothek, meldet die
Datei `unsupported`, der Rest der App läuft weiter.
"""
import email
import email.policy
import email.utils
import hashlib
import io
import re
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

import config

MAX_TEXT     = 400_000     # Zeichen je Datei
MAX_PAGES    = 300
MAX_DEPTH    = 4           # Mail in Mail in Mail …
MAX_FILES    = 60          # je eingelesener Datei, Anlagen eingeschlossen
MAX_SECONDS  = 45          # je PDF — Python-Parser blockiert sonst die übrigen Threads
_INLINE_IMG  = 60_000      # kleinere Bilder in Mails sind Signaturlogos

# error: encrypted | no_text | unsupported | old_office | damaged | too_large | limit
MIMES = {'pdf': 'application/pdf', 'eml': 'message/rfc822', 'msg': 'application/vnd.ms-outlook',
         'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
         'html': 'text/html', 'text': 'text/plain', '': 'application/octet-stream'}


class ReadError(Exception):
    """Datei nicht lesbar; args[0] = Fehlercode (Oberfläche übersetzt ihn)."""


class _State:
    """Grenzen über eine ganze Datei samt Anlagen."""

    def __init__(self):
        self.files = 0
        self.end = time.monotonic() + 2 * MAX_SECONDS


# ── Einstieg ──────────────────────────────────────────────────────────────────

def read(name, data):
    """Flache Liste: die Datei selbst, dahinter ihre (verschachtelten) Anlagen.

    Eintrag: {name, kind, mime, data, sha256, parts: [{page|sheet?, text}], meta, error, parent}
    `parent` = Index des enthaltenden Eintrags oder None. `kind` '' = nicht lesbar."""
    out = []
    _read_into(out, _State(), name, data, None, 0)
    return out


def _read_into(out, state, name, data, parent, depth):
    state.files += 1
    if state.files > MAX_FILES:
        return
    item = {'name': clean_name(name), 'kind': '', 'mime': MIMES[''], 'data': data,
            'sha256': hashlib.sha256(data).hexdigest(), 'parts': [], 'meta': {}, 'error': '',
            'parent': parent}
    out.append(item)
    attachments = []
    try:
        kind = sniff(item['name'], data)
        item.update(kind=kind, mime=MIMES[kind])
        parts, item['meta'], attachments = _READERS[kind](data)
        item['parts'] = _limit(parts, item['meta'])
        if not any(p['text'].strip() for p in item['parts']) and not attachments:
            raise ReadError('no_text')
    except ReadError as e:
        item['error'] = e.args[0]
    except ImportError as e:
        print(f'docread: {e}')
        item['error'] = 'unsupported'
    except Exception as e:      # defekte Fremddatei — nie ein 500
        print(f'docread: {type(e).__name__}')
        item['error'] = 'damaged'
    index = len(out) - 1
    if attachments and depth >= MAX_DEPTH:
        item['error'] = item['error'] or 'limit'
        return
    for att_name, att_data in attachments:
        if state.files >= MAX_FILES or time.monotonic() > state.end:
            item['error'] = item['error'] or 'limit'
            break
        _read_into(out, state, att_name, att_data, index, depth + 1)


def clean_name(name):
    """Anzeigename ohne Pfad und Steuerzeichen."""
    n = re.sub(r'[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]', '', str(name or ''))
    return re.split(r'[\\/]', n)[-1].strip()[:150] or 'Datei'


def _limit(parts, meta):
    left, out = MAX_TEXT, []
    for p in parts:
        text = re.sub(r'\n{3,}', '\n\n', p['text'].replace('\r\n', '\n').replace('\r', '\n').replace('\x00', ''))
        if len(text) > left:
            meta['truncated'] = True
        out.append({**p, 'text': text[:left]})
        left -= min(left, len(text))
        if left <= 0:
            break
    return out


_MAIL_HEADER = re.compile(rb'^(received|return-path|mime-version|message-id|from|delivered-to|x-[\w-]+):', re.I | re.M)


def sniff(name, data):
    if not data:
        raise ReadError('no_text')
    if b'%PDF-' in data[:1024]:
        return 'pdf'
    if data[:4] == b'PK\x03\x04':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
        for kind, marker in (('docx', 'word/document.xml'), ('xlsx', 'xl/workbook.xml')):
            if marker in names:
                return kind
        raise ReadError('unsupported')
    if data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        import olefile
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            if ole.exists('__properties_version1.0'):
                return 'msg'
            raise ReadError('encrypted' if ole.exists('EncryptedPackage') else 'old_office')
    head = data[:4096]
    if b'\x00' in head and head[:2] not in (b'\xff\xfe', b'\xfe\xff'):
        raise ReadError('unsupported')
    if len(set(m.group(1).lower() for m in _MAIL_HEADER.finditer(head.split(b'\n\n')[0].split(b'\r\n\r\n')[0]))) >= 2:
        return 'eml'
    if re.search(rb'<!doctype html|<html[\s>]', head, re.I):
        return 'html'
    if head[:4] in (b'\x89PNG', b'GIF8') or head[:3] == b'\xff\xd8\xff':
        raise ReadError('unsupported')
    return 'text'


def _decode(data):
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16', 'replace')
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode('latin-1')


# ── HTML → Text ───────────────────────────────────────────────────────────────

class _Html(HTMLParser):
    _BLOCK = {'p', 'div', 'br', 'tr', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'table', 'blockquote', 'hr'}
    _SKIP = {'script', 'style', 'head', 'title'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self.skip += 1
        elif tag in self._BLOCK:
            self.out.append('\n')
        elif tag in ('td', 'th'):
            self.out.append(' | ')

    def handle_endtag(self, tag):
        if tag in self._SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self._BLOCK:
            self.out.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r'\s+', ' ', data))


def html_to_text(html):
    p = _Html()
    p.feed(html[:4 * MAX_TEXT])
    p.close()
    lines = [re.sub(r'[ \t\xa0]+', ' ', l).strip(' |') for l in ''.join(p.out).split('\n')]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


# ── Formate ───────────────────────────────────────────────────────────────────

def _read_text(data):
    return [{'text': _decode(data)}], {}, []


def _read_html(data):
    return [{'text': html_to_text(_decode(data))}], {}, []


def _iso(dt):
    return dt.astimezone().isoformat(timespec='minutes') if dt and dt.tzinfo else (
        dt.isoformat(timespec='minutes') if dt else '')


def _read_eml(data):
    msg = email.message_from_bytes(data, policy=email.policy.default)
    return _from_message(msg)


def _header(msg, key):
    try:
        return re.sub(r'\s+', ' ', str(msg.get(key) or '')).strip()[:500]
    except Exception:
        return ''


def _from_message(msg):
    try:
        sent = email.utils.parsedate_to_datetime(_header(msg, 'date'))
    except (TypeError, ValueError, IndexError):
        sent = None
    name, addr = email.utils.parseaddr(_header(msg, 'from'))
    meta = {'subject': _header(msg, 'subject'), 'from_name': name, 'from_addr': addr,
            'to': _header(msg, 'to'), 'date': _iso(sent), 'message_id': _header(msg, 'message-id')}
    plain, html, atts = [], [], []

    def walk(part, depth=0):
        ctype = part.get_content_type()
        fname = part.get_filename()
        if ctype == 'message/rfc822':
            inner = part.get_payload()
            inner = inner[0] if isinstance(inner, list) and inner else None
            if inner is not None:
                atts.append(((fname or _header(inner, 'subject') or 'E-Mail') + ('' if (fname or '').lower().endswith('.eml') else '.eml'),
                             inner.as_bytes()))
            return
        if part.is_multipart():
            if depth < 20:
                for p in part.iter_parts():
                    walk(p, depth + 1)
            return
        raw = part.get_payload(decode=True) or b''
        if ctype in ('text/plain', 'text/html') and not fname and part.get_content_disposition() != 'attachment':
            try:
                text = raw.decode(part.get_content_charset() or 'utf-8')
            except (LookupError, UnicodeDecodeError):
                text = _decode(raw)
            (plain if ctype == 'text/plain' else html).append(text)
        elif ctype.startswith('image/') and len(raw) < _INLINE_IMG:
            return
        elif raw:
            atts.append((fname or 'Anlage', raw))
    walk(msg)
    text = '\n\n'.join(t for t in plain if t.strip()) or '\n\n'.join(html_to_text(h) for h in html)
    return [{'text': text}], meta, atts


# .msg: MS-OXMSG — jede Eigenschaft ist ein Stream __substg1.0_<ID><Typ>
def _read_msg(data):
    import olefile
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        return _msg_storage(ole, [], 0)


def _msg_prop(ole, base, prop, binary=False):
    for typ in (('0102',) if binary else ('001F', '001E')):
        path = [*base, f'__substg1.0_{prop}{typ}']
        if ole.exists(path):
            raw = ole.openstream(path).read()
            if binary:
                return raw
            return (raw.decode('utf-16-le', 'replace') if typ == '001F' else _decode(raw)).rstrip('\x00')
    return b'' if binary else ''


def _msg_date(ole, base):
    path = [*base, '__properties_version1.0']
    if not ole.exists(path):
        return None
    raw = ole.openstream(path).read()
    found = {}
    for off in range(24 if base else 32, len(raw) - 15, 16):
        tag = int.from_bytes(raw[off:off + 4], 'little')
        if tag in (0x00390040, 0x0E060040):       # gesendet, empfangen
            found[tag] = int.from_bytes(raw[off + 8:off + 16], 'little')
    ticks = found.get(0x00390040) or found.get(0x0E060040)
    try:
        return datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ticks // 10) if ticks else None
    except OverflowError:
        return None


def _msg_storage(ole, base, depth):
    get = lambda prop: re.sub(r'\s+', ' ', _msg_prop(ole, base, prop)).strip()[:500]
    addr = get('5D01') or get('0C1F')
    meta = {'subject': get('0037'), 'from_name': get('0C1A'), 'from_addr': addr if '@' in addr else '',
            'to': get('0E04'), 'date': _iso(_msg_date(ole, base)), 'message_id': get('1035')}
    text = _msg_prop(ole, base, '1000')
    if not text.strip():
        html = _msg_prop(ole, base, '1013', binary=True)
        text = html_to_text(_decode(html)) if html else html_to_text(_msg_prop(ole, base, '1013'))
    atts = []
    stores = sorted({p[len(base)] for p in ole.listdir(streams=True, storages=True)
                     if len(p) > len(base) and p[:len(base)] == base
                     and p[len(base)].startswith('__attach_version1.0_')})
    for s in stores[:MAX_FILES]:
        sub = [*base, s]
        name = _msg_prop(ole, sub, '3707') or _msg_prop(ole, sub, '3704') or _msg_prop(ole, sub, '3001')
        raw = _msg_prop(ole, sub, '3701', binary=True)
        if raw:
            if len(raw) < _INLINE_IMG and re.search(r'\.(png|jpe?g|gif|bmp)$', name, re.I):
                continue
            atts.append((name or 'Anlage', raw))
        elif depth < MAX_DEPTH and ole.exists([*sub, '__substg1.0_3701000D']):
            atts.append(_msg_embedded(ole, [*sub, '__substg1.0_3701000D'], name, depth + 1))
    return [{'text': text}], meta, atts


def _msg_embedded(ole, base, name, depth):
    """Eingebettete Outlook-Nachricht: hat keine eigenständigen Dateibytes → als .eml nachbauen."""
    from email.message import EmailMessage
    parts, meta, atts = _msg_storage(ole, base, depth)
    m = EmailMessage()
    for key, value in (('From', email.utils.formataddr((meta['from_name'], meta['from_addr']))),
                       ('To', meta['to']), ('Subject', meta['subject']), ('Message-ID', meta['message_id'])):
        if value:
            try:
                m[key] = re.sub(r'[\r\n]+', ' ', value)
            except Exception:
                pass
    if meta['date']:
        m['Date'] = email.utils.format_datetime(datetime.fromisoformat(meta['date']))
    m['MIME-Version'] = '1.0'
    m.set_content(parts[0]['text'] or ' ')
    for n, raw in atts:
        m.add_attachment(raw, maintype='application', subtype='octet-stream', filename=clean_name(n))
    return clean_name(meta['subject'] or name or 'E-Mail') + '.eml', m.as_bytes()


def _read_pdf(data):
    import pypdf
    from pypdf.errors import FileNotDecryptedError
    reader = pypdf.PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(''):
        raise ReadError('encrypted')
    parts, meta, size, end = [], {}, 0, time.monotonic() + MAX_SECONDS
    try:
        meta['pages'] = len(reader.pages)
        for i, page in enumerate(reader.pages):
            if i >= MAX_PAGES or time.monotonic() > end or size > MAX_TEXT:
                meta['truncated'] = True
                break
            text = _layout(page)
            size += len(text)
            parts.append({'page': i + 1, 'text': text})
    except FileNotDecryptedError:
        raise ReadError('encrypted')
    return parts, meta, []


def _layout(page):
    """Seitentext zeilentreu (Tabellenzeilen eines Angebots bleiben zusammen)."""
    try:
        text = page.extract_text(extraction_mode='layout')
    except Exception:
        text = ''
    text = text if text and text.strip() else (page.extract_text() or '')
    return '\n'.join(re.sub(r'[ \t\xa0]{2,}', '  ', l).strip() for l in text.split('\n'))


def _unzipped_ok(data):
    """Zip-Bomben-Schutz vor jedem Entpacken (wie /api/import/parse)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > config.MAX_UNZIPPED_BYTES:
            raise ReadError('too_large')


_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def _read_docx(data):
    from defusedxml import ElementTree
    _unzipped_ok(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.getinfo('word/document.xml').file_size > 64 * 1024 * 1024:
            raise ReadError('too_large')
        root = ElementTree.fromstring(z.read('word/document.xml'))

    def para(p):
        out = []
        for el in p.iter():
            if el.tag == _W + 't':
                out.append(el.text or '')
            elif el.tag in (_W + 'tab',):
                out.append(' ')
            elif el.tag in (_W + 'br', _W + 'cr'):
                out.append('\n')
        return ''.join(out)

    def blocks(node):
        for el in node:
            if el.tag == _W + 'p':
                yield para(el)
            elif el.tag == _W + 'tbl':
                for row in el.iter(_W + 'tr'):
                    cells = [' '.join(para(p) for p in c.iter(_W + 'p')).strip() for c in row.iter(_W + 'tc')]
                    if any(cells):
                        yield ' | '.join(cells)
            elif el.tag in (_W + 'sdt', _W + 'sdtContent', _W + 'ins'):
                yield from blocks(el)
    body = root.find(_W + 'body')
    return [{'text': '\n'.join(blocks(body if body is not None else root))}], {}, []


def _read_xlsx(data):
    from openpyxl import load_workbook
    _unzipped_ok(data)
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts = []
    try:
        for ws in wb.worksheets[:20]:
            rows = []
            for row in ws.iter_rows(min_row=1, max_row=2000, max_col=40, values_only=True):
                cells = [_cell(v) for v in row]
                if any(cells):
                    rows.append(re.sub(r'( \|)+$', '', ' | '.join(cells)).strip())
            if rows:
                parts.append({'sheet': ws.title[:60], 'text': '\n'.join(rows)})
    finally:
        wb.close()
    return parts, {}, []


def _cell(v):
    if v is None:
        return ''
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return f'{v:.10g}'.replace('.', ',')
    return re.sub(r'\s+', ' ', str(v)).strip()


_READERS = {'pdf': _read_pdf, 'eml': _read_eml, 'msg': _read_msg, 'docx': _read_docx,
            'xlsx': _read_xlsx, 'html': _read_html, 'text': _read_text}


# ── Verlauf zusammenfassen ────────────────────────────────────────────────────

def dedupe_thread(texts):
    """Mehrere Mails eines Verlaufs (älteste zuerst): Absätze, die wörtlich schon in einer
    früheren Mail stehen (Zitate), entfallen. Kurze Zeilen („Ja, passt so.") bleiben immer —
    ohne das Zitat davor wären sie zwar knapp, aber nie verloren."""
    seen, out = set(), []
    for text in texts:
        keep, fresh = [], set()
        for line in text.split('\n'):
            key = re.sub(r'[\s>|]+', ' ', line).strip().lower()
            if len(key) >= 30 and key in seen:
                continue
            if len(key) >= 30:
                fresh.add(key)
            keep.append(line)
        seen |= fresh
        out.append(re.sub(r'\n{3,}', '\n\n', '\n'.join(keep)).strip())
    return out
