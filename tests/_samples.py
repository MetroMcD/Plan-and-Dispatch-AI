# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Erzeugte Beispieldateien für docread/orders — keine echten Dokumente im Repo."""
import io
import struct
import zipfile
from email.message import EmailMessage


def pdf(pages):
    """Kleinstes lesbares PDF: je Seite eine Liste von Zeilen."""
    objs, kids, n = [], [], 4
    for lines in pages:
        body = 'BT /F1 11 Tf 14 TL 50 780 Td ' + ' '.join(
            '({}) Tj T*'.format(l.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')) for l in lines) + ' ET'
        raw = body.encode('cp1252')
        objs.append((n, f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {n + 1} 0 R '
                        '/Resources << /Font << /F1 3 0 R >> >> >>'.encode()))
        objs.append((n + 1, b'<< /Length %d >>\nstream\n%s\nendstream' % (len(raw), raw)))
        kids.append(f'{n} 0 R')
        n += 2
    objs = [(1, b'<< /Type /Catalog /Pages 2 0 R >>'),
            (2, f'<< /Type /Pages /Kids [{" ".join(kids)}] /Count {len(kids)} >>'.encode()),
            (3, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>')] + objs
    out, offsets = b'%PDF-1.4\n', []
    for num, data in objs:
        offsets.append(len(out))
        out += b'%d 0 obj\n%s\nendobj\n' % (num, data)
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)
    out += b''.join(b'%010d 00000 n \n' % o for o in offsets)
    return out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)


def encrypted_pdf(pages):
    import pypdf
    w = pypdf.PdfWriter()
    for p in pypdf.PdfReader(io.BytesIO(pdf(pages))).pages:
        w.add_page(p)
    w.encrypt('geheim', algorithm='RC4-128')
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def docx(paragraphs, table=()):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    p = lambda t: f'<w:p><w:r><w:t>{t}</w:t></w:r></w:p>'
    rows = ''.join('<w:tr>' + ''.join(f'<w:tc>{p(c)}</w:tc>' for c in r) + '</w:tr>' for r in table)
    xml = f'<w:document {ns}><w:body>{"".join(map(p, paragraphs))}<w:tbl>{rows}</w:tbl></w:body></w:document>'
    return zipped({'word/document.xml': xml.encode()})


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def xlsx(rows):
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def eml(subject='Auftrag', body='Hallo', sender='Anna Kunde <anna@kunde.example>', date='Mon, 02 Mar 2026 10:00:00 +0100',
        attachments=(), html=None, inner=None):
    m = EmailMessage()
    m['From'], m['To'], m['Subject'], m['Date'] = sender, 'vertrieb@beratung.example', subject, date
    m['Message-ID'] = f'<{abs(hash((subject, date, body)))}@kunde.example>'
    if html:
        m.set_content(html, subtype='html')
    else:
        m.set_content(body)
    for name, data in attachments:
        m.add_attachment(data, maintype='application', subtype='octet-stream', filename=name)
    if inner:
        m.add_attachment(inner)
    return m.as_bytes()


def ole(tree):
    """Kleines OLE-Verbundformat: {name: bytes | {…}}. Jeder Stream wird auf ≥ 4096 Byte
    aufgefüllt, damit kein Ministream nötig ist."""
    entries, data, fat = [], [], []

    def chain(raw):
        raw += b'\0' * (-len(raw) % 512)
        start, count = len(fat), len(raw) // 512
        fat.extend(range(start + 1, start + count))
        fat.append(0xFFFFFFFE)
        data.append(raw)
        return start

    def add(name, node):
        idx = len(entries)
        entries.append(None)
        kids = [add(k, v) for k, v in node.items()] if isinstance(node, dict) else []
        for a, b in zip(kids, kids[1:]):
            entries[a]['right'] = b
        raw = b'' if isinstance(node, dict) else node + b'\0' * max(0, 4096 - len(node))
        entries[idx] = {'name': name, 'type': 5 if idx == 0 else 1 if isinstance(node, dict) else 2,
                        'right': 0xFFFFFFFF, 'child': kids[0] if kids else 0xFFFFFFFF,
                        'start': chain(raw) if raw else 0xFFFFFFFE if idx == 0 else 0, 'size': len(raw)}
        return idx
    add('Root Entry', tree)
    blob = b''
    for e in entries:
        n = (e['name'] + '\0').encode('utf-16-le')
        blob += n.ljust(64, b'\0') + struct.pack('<HBBIII', len(n), e['type'], 1, 0xFFFFFFFF, e['right'], e['child'])
        blob += b'\0' * 36 + struct.pack('<IQ', e['start'], e['size'])
    blob += (b'\0' * 68 + b'\xff' * 12 + b'\0' * 48) * (-(len(blob) // 128) % 4)
    dir_start = chain(blob)
    n_fat = 1
    while (len(fat) + n_fat) > n_fat * 128:
        n_fat += 1
    fat_start = len(fat)
    table = fat + [0xFFFFFFFD] * n_fat
    table += [0xFFFFFFFF] * (n_fat * 128 - len(table))
    difat = list(range(fat_start, fat_start + n_fat)) + [0xFFFFFFFF] * (109 - n_fat)
    head = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\0' * 16 + struct.pack('<HHHHH', 0x3E, 3, 0xFFFE, 9, 6) + b'\0' * 6
    head += struct.pack('<IIIIIIIII', 0, n_fat, dir_start, 0, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0)
    return head + struct.pack('<109I', *difat) + b''.join(data) + struct.pack(f'<{len(table)}I', *table)


def msg(subject='Auftrag', body='Hallo', name='Anna Kunde', addr='anna@kunde.example', attachments=(), inner=None):
    u = lambda s: s.encode('utf-16-le')

    def node(subject, body, attachments, inner, header):
        ticks = 134_000_000_000_000_000
        props = b'\0' * header + struct.pack('<IIQ', 0x00390040, 6, ticks)
        out = {'__properties_version1.0': props, '__substg1.0_0037001F': u(subject), '__substg1.0_1000001F': u(body),
               '__substg1.0_0C1A001F': u(name), '__substg1.0_5D01001F': u(addr)}
        for i, (fname, raw) in enumerate(attachments):
            out[f'__attach_version1.0_#{i:08X}'] = {'__substg1.0_3707001F': u(fname), '__substg1.0_37010102': raw}
        if inner:
            out['__attach_version1.0_#000000FF'] = {
                '__substg1.0_3001001F': u(inner['subject']),
                '__substg1.0_3701000D': node(inner['subject'], inner['body'], inner.get('attachments', ()), None, 24)}
        return out
    return ole(node(subject, body, attachments, inner, 32))
