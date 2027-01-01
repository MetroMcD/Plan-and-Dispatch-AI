# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Excel-Export des Projektplans (openpyxl).

Erzeugt eine professionell formatierte Arbeitsmappe im App-Design:
Titelblock, Meilenstein-Tabelle mit Fortschritt, Aufgaben-Tabelle mit
Prioritäts-/Statusfarben, überfällige Termine rot, Zebra-Streifen,
Autofilter, fixierte Kopfzeile, Druck-Layout quer.
Blatt 2 „Zeitstrahl": Wochenraster (eine Spalte je KW), eine Zeile je
Aufgabe, gruppiert unter Meilenstein-Balken.
"""

import base64
from datetime import date, datetime, timedelta
from io import BytesIO

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils.units import pixels_to_EMU
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import column_index_from_string, get_column_letter

def _defuse_formulas(wb):
    """Excel-Formula-Injection-Guard: die Exporte schreiben nie absichtlich
    Formeln — Zellwerte, die mit '=' beginnen (z.B. ein Ticket-Titel aus dem
    Ingest), würde openpyxl aber als Formel speichern und Excel beim Öffnen
    ausführen. Daher vor dem Speichern alle Formel-Zellen auf Text zurückstufen."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == 'f':
                    c.data_type = 's'


# App-Farbwelt
DARK    = '1B1A19'
ACCENT  = '0078D4'
LIGHT   = 'F3F2F1'
MUTED   = '605E5C'
WHITE   = 'FFFFFF'

PRIO_COLORS = {
    'Kritisch': 'C8392B',
    'Hoch':     'CA5010',
    'Mittel':   '9A7B00',
    'Niedrig':  '107C10',
}
STATUS_COLORS = {
    'Erledigt':       '107C10',
    'In Bearbeitung': '0078D4',
    'Zurückgestellt': '8A8886',
    'Neu':            '201F1E',
}

_thin   = Side(style='thin', color='D0CECC')
_border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
_FONT   = 'Segoe UI'


_PNG_PREFIX = 'data:image/png;base64,'
_PNG_MAGIC  = b'\x89PNG\r\n\x1a\n'


def png_bytes(logo):
    """Bytes eines Logos, aber nur, wenn es wirklich ein PNG ist (data-URL-Präfix
    UND Signatur), sonst None. Pillow erkennt das Format am Inhalt, nicht am
    Präfix — ohne diese Prüfung gingen TIFF/FPX/… in Pillows Decoder (die
    Upload-Wege im Client erzeugen ohnehin immer PNG). Genutzt beim Export und
    beim Speichern in admin.py."""
    s = str(logo or '')
    if not s.startswith(_PNG_PREFIX):
        return None
    try:
        raw = base64.b64decode(s[len(_PNG_PREFIX):], validate=True)
    except (ValueError, TypeError):
        return None
    return raw if raw.startswith(_PNG_MAGIC) else None


_HEAD_ROWS_PT = (34, 22)        # Höhe Zeile 1/2 des Titelblocks (Platz fürs Logo)
_LOGO_H, _LOC_LOGO_H = 56, 40   # Anzeigehöhe in px; die Bildpixel bleiben voll aufgelöst
_LOGO_MAX_W = 260
_FOOTER_TEXT = 'Plan and Dispatch AI'


def _col_px(ws, idx):
    w = ws.column_dimensions[get_column_letter(idx)].width
    return int((w if w else 8.43) * 7 + 5)


def _prep_logo(logo, height):
    """(XLImage, Breite, Höhe) in Anzeige-Pixeln oder None. Das Bild wird nur über
    width/height verkleinert, nicht neu gerechnet → die volle Auflösung steckt
    weiter in der Datei und der Druck bleibt scharf."""
    raw = png_bytes(logo)
    if raw is None:
        return None
    try:
        img = XLImage(BytesIO(raw))
        if not (img.height and img.width):
            return None
        scale = min(height / img.height, _LOGO_MAX_W / img.width)
        w, h = max(1, int(img.width * scale)), max(1, int(img.height * scale))
        return img, w, h
    except Exception:
        return None


def _add_brand(ws, logo, loc_logos, company_name, last_col):
    """Kopf rechts im Titelblock: Firmenlogo rechtsbündig an der letzten
    Tabellenspalte, Standort-Logos links daneben. Ohne gültiges Logo steht der
    Firmenname als Text (letzte zwei Spalten, Zeile 1). Muss NACH dem Setzen der
    Spaltenbreiten laufen. Fehler werden geschluckt, damit der Export nie am
    Branding scheitert."""
    ws.row_dimensions[1].height, ws.row_dimensions[2].height = _HEAD_ROWS_PT
    items = []
    main = _prep_logo(logo, _LOGO_H)
    if main:
        items.append(main)
        for lg in (loc_logos or [])[:6]:            # max 6, damit der Kopf nicht überläuft
            it = _prep_logo(lg, _LOC_LOGO_H)
            if it:
                items.append(it)
    elif company_name:
        _add_company_text(ws, company_name, last_col)
    if not items:
        return
    try:
        widths = [_col_px(ws, i) for i in range(1, last_col + 1)]
        x_right = sum(widths)
        for img, w, h in items:
            x_right -= w
            x, col = x_right, 0
            while col < last_col - 1 and x >= sum(widths[:col + 1]):
                col += 1
            off_x = x - sum(widths[:col])
            img.anchor = OneCellAnchor(
                _from=AnchorMarker(col=col, colOff=pixels_to_EMU(max(0, off_x)),
                                   row=0, rowOff=pixels_to_EMU(3)),
                ext=XDRPositiveSize2D(pixels_to_EMU(w), pixels_to_EMU(h)))
            ws.add_image(img)
            x_right -= 12                           # Abstand zum nächsten Logo
    except Exception:
        pass


def _add_company_text(ws, name, last_col):
    first = max(2, last_col - 1)
    # Titel-Merge in Zeile 1 kürzen, damit der Name rechts Platz hat
    for rng in list(ws.merged_cells.ranges):
        if rng.min_row == 1 and rng.max_row == 1 and rng.min_col == 1 and rng.max_col >= first:
            ws.unmerge_cells(str(rng))
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=first - 1)
    ws.merge_cells(start_row=1, start_column=first, end_row=1, end_column=last_col)
    c = ws.cell(row=1, column=first, value=str(name).strip())
    c.font = Font(name=_FONT, bold=True, size=14, color=DARK)
    c.alignment = Alignment(horizontal='right', vertical='center', wrap_text=True, shrink_to_fit=False)


def _print_setup(ws, title_row=None):
    """Druck-Layout: A4 quer, eine Seite breit (fitToPage ist nötig, sonst
    ignoriert Excel fitToWidth), schmale Ränder, Kopfzeile je Seite wiederholt,
    Fußzeile mit Seitenzahl links und Produktname rechts."""
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize   = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth  = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = 0.6
    ws.page_margins.top = 0.6
    ws.page_margins.bottom = 0.75
    ws.print_options.horizontalCentered = True
    if title_row:
        ws.print_title_rows = f'{title_row}:{title_row}'
    ws.oddFooter.left.text = 'Seite &P von &N'
    ws.oddFooter.left.size = 8
    ws.oddFooter.left.color = '808080'
    ws.oddFooter.right.text = _FOOTER_TEXT
    ws.oddFooter.right.size = 8
    ws.oddFooter.right.color = '808080'


def _header_row(ws, row, labels, widths=None):
    for col, label in enumerate(labels, start=1):
        c = ws.cell(row=row, column=col, value=label)
        c.font      = Font(name=_FONT, bold=True, size=10, color=WHITE)
        c.fill      = PatternFill('solid', fgColor=DARK)
        c.alignment = Alignment(vertical='center')
        c.border    = _border
    ws.row_dimensions[row].height = 20
    if widths:
        for col, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(col)].width = w


def _section_title(ws, row, text):
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name=_FONT, bold=True, size=12, color=ACCENT)
    ws.row_dimensions[row].height = 22
    return row + 1


def _date_cell(ws, row, col, iso, overdue=False):
    # Datum bewusst als vorformatierter Text (TT.MM.JJJJ) statt als echter
    # Datumswert mit Zahlenformat: ein Zahlenformat wie 'DD.MM.YYYY' wird von
    # manchen Readern (Apple Numbers, LibreOffice mit deutschem Gebietsschema)
    # falsch interpretiert — sie erkennen nur 'M' (Monat), 'D'/'Y' bleiben als
    # Literal stehen ("DD.08.YYYY"). Als Text zeigt jeder Reader das gleiche.
    c = ws.cell(row=row, column=col)
    if iso:
        try:
            c.value = datetime.strptime(iso[:10], '%Y-%m-%d').strftime('%d.%m.%Y')
        except ValueError:
            c.value = iso
    c.font   = Font(name=_FONT, size=10,
                    color='C8392B' if overdue else '201F1E',
                    bold=overdue)
    c.border = _border
    return c


_RISK_LABEL = {'late': 'Zieltermin gefährdet', 'ms': 'Meilenstein gefährdet',
               'wish': 'Wunschtermin gefährdet', 'unplanned': 'nicht bewertbar', 'ok': 'im Plan'}
_RISK_COLOR = {'late': 'C8392B', 'ms': 'CA5010', 'wish': 'B58A00', 'unplanned': '8A8886',
               'ok': '107C10'}
_STATUS_LABEL = {'red': 'Rot', 'yellow': 'Gelb', 'green': 'Grün', 'none': '—'}
_GOLIVE_RED = 'A4262C'


def _fmt_de(iso):
    d = _parse_iso(iso)
    return f'{d:%d.%m.%Y}' if d else ''


def _golive_line(health):
    """Kopfzeile 4: Go-Live, Wunschtermin, Fortschritt Ist/Soll, Ampel, Prognose."""
    if not health:
        return ''
    s, p = health.get('summary') or {}, health.get('progress') or {}
    parts = []
    if health.get('go_live'):
        parts.append(f'Zieltermin geplant: {_fmt_de(health["go_live"])}')
    if health.get('go_live_wish'):
        parts.append(f'Wunschtermin: {_fmt_de(health["go_live_wish"])}')
    if p.get('tasks'):
        unit = '' if p.get('basis') == 'hours' else ' (nach Anzahl)'
        parts.append(f'Fortschritt Ist {p.get("ist_pct", 0)} % · Soll {p.get("soll_pct", 0)} %{unit}')
    b = health.get('baseline') or {}
    if b.get('go_live'):
        slip = b.get('slip_days')
        parts.append(f'Basisplan: {_fmt_de(b["go_live"])}'
                     + (f' ({"+" if slip > 0 else ""}{slip} AT)' if slip else ''))
    if health.get('ref'):
        parts.append(f'Risiko: {_STATUS_LABEL.get(s.get("status"), "—")}')
        if s.get('forecast_end'):
            parts.append(f'Prognose fertig: {_fmt_de(s["forecast_end"])}')
    return '   ·   '.join(parts)


def project_plan_xlsx(customer, project, tasks, milestones, employees, logo='', loc_logos=(), owner='', contact='', company_name='', health=None):
    """Returns xlsx bytes. health = routes._project_health (Go-Live/Risiko/Fortschritt)."""
    risk_of = (health or {}).get('tasks') or {}
    wb = Workbook()
    ws = wb.active
    ws.title = 'Projektplan'
    ws.sheet_properties.tabColor = ACCENT
    ws.sheet_view.showGridLines = False
    _print_setup(ws)

    today     = date.today()
    ms_by_id  = {m['id']: m for m in milestones}
    done      = sum(1 for t in tasks if t.get('status') == 'Erledigt')
    overdue_n = sum(1 for t in tasks
                    if t.get('due_date') and t['due_date'] < today.isoformat()
                    and t.get('status') != 'Erledigt')

    # ── Titelblock ───────────────────────────────────────────────────────────
    ws.merge_cells('A1:I1')
    c = ws.cell(row=1, column=1, value='Projektplan')
    c.font = Font(name=_FONT, bold=True, size=18, color=DARK)
    ws.row_dimensions[1].height = 30

    ws.merge_cells('A2:I2')
    c = ws.cell(row=2, column=1, value=f'{customer}  —  {project or "(ohne Projekt)"}')
    c.font = Font(name=_FONT, bold=True, size=13, color=ACCENT)
    ws.row_dimensions[2].height = 22

    ws.merge_cells('A3:I3')
    parts = [f'Stand: {today:%d.%m.%Y}',
             f'{len(tasks)} Aufgaben ({done} erledigt)']
    if overdue_n:
        parts.append(f'{overdue_n} überfällig')
    if milestones:
        parts.append(f'{len(milestones)} Meilensteine')
    if owner:
        parts.append(f'Projektleiter: {owner}')
    if contact:
        parts.append(f'Ansprechpartner: {contact}')
    c = ws.cell(row=3, column=1, value='   ·   '.join(parts))
    c.font = Font(name=_FONT, size=10, color=MUTED)

    gl = _golive_line(health)
    if gl:
        ws.merge_cells('A4:J4')
        status = ((health or {}).get('summary') or {}).get('status')
        c = ws.cell(row=4, column=1, value=gl)
        c.font = Font(name=_FONT, size=10, bold=True,
                      color={'red': _GOLIVE_RED, 'yellow': 'B58A00',
                             'green': _DONE_GREEN}.get(status, DARK))

    row = 6 if gl else 5

    # ── Meilensteine ─────────────────────────────────────────────────────────
    if milestones:
        row = _section_title(ws, row, 'Meilensteine')
        ms_health = (health or {}).get('milestones') or {}
        has_base = any((ms_health.get(m['id']) or {}).get('baseline_due') for m in milestones)
        _header_row(ws, row, ['Nr.', 'Meilenstein', 'Beschreibung', 'Termin', 'Aufgaben', 'Erledigt']
                    + (['Basisplan', 'Abweichung (AT)'] if has_base else []))
        row += 1
        for i, m in enumerate(milestones, start=1):
            ms_tasks = [t for t in tasks if t.get('milestone_id') == m['id']]
            ms_done  = sum(1 for t in ms_tasks if t.get('status') == 'Erledigt')
            over     = bool(m.get('due_date')) and m['due_date'] < today.isoformat() \
                       and ms_done < len(ms_tasks)
            vals = [i, m['name'], m.get('description', '')]
            for col, v in enumerate(vals, start=1):
                c = ws.cell(row=row, column=col, value=v)
                c.font   = Font(name=_FONT, size=10)
                c.border = _border
                if col == 2:
                    c.font = Font(name=_FONT, size=10, bold=True)
            _date_cell(ws, row, 4, m.get('due_date', ''), overdue=over)
            for col, v in ((5, len(ms_tasks)), (6, ms_done)):
                c = ws.cell(row=row, column=col, value=v)
                c.font      = Font(name=_FONT, size=10)
                c.alignment = Alignment(horizontal='center')
                c.border    = _border
                if col == 6 and ms_tasks and ms_done == len(ms_tasks):
                    c.font = Font(name=_FONT, size=10, bold=True, color=STATUS_COLORS['Erledigt'])
            if has_base:
                mh = ms_health.get(m['id']) or {}
                _date_cell(ws, row, 7, mh.get('baseline_due', ''))
                slip = mh.get('slip_days')
                c = ws.cell(row=row, column=8, value=(f'+{slip}' if slip and slip > 0 else slip)
                            if slip is not None else '')
                c.font = Font(name=_FONT, size=10, bold=bool(slip),
                              color=_GOLIVE_RED if slip and slip > 0 else
                              (_DONE_GREEN if slip and slip < 0 else '201F1E'))
                c.alignment = Alignment(horizontal='center')
                c.border = _border
            if row % 2 == 0:
                for col in range(1, 9 if has_base else 7):
                    ws.cell(row=row, column=col).fill = PatternFill('solid', fgColor=LIGHT)
            row += 1
        row += 1

    # ── Aufgaben ─────────────────────────────────────────────────────────────
    row = _section_title(ws, row, 'Aufgaben')
    header_row = row
    _header_row(ws, row,
                ['Nummer', 'Titel', 'Typ', 'Meilenstein', 'Bearbeiter',
                 'Priorität', 'Status', 'Fällig am', 'Nächster Schritt', 'Zieltermin-Risiko',
                 'Nachtrag'],
                widths=[18, 46, 14, 24, 16, 11, 15, 12, 36, 22, 16])
    row += 1

    ms_order = {m['id']: m.get('sort_order', 0) for m in milestones}

    def _sort_key(t):
        return (ms_order.get(t.get('milestone_id'), 999),
                t.get('due_date') or '9999-12-31',
                t.get('title', ''))

    first_task_row = row
    for t in sorted(tasks, key=_sort_key):
        emp   = employees.get(t.get('role', ''), {})
        over  = bool(t.get('due_date')) and t['due_date'] < today.isoformat() \
                and t.get('status') != 'Erledigt'
        is_done = t.get('status') == 'Erledigt'

        def _cell(col, value, color='201F1E', bold=False, center=False):
            c = ws.cell(row=row, column=col, value=value)
            c.font      = Font(name=_FONT, size=10, color=color, bold=bold,
                               strike=is_done and col == 2)
            c.border    = _border
            c.alignment = Alignment(horizontal='center' if center else 'left',
                                    vertical='top', wrap_text=col in (2, 9))
            return c

        _cell(1, t.get('ticket_id', ''), color=MUTED)
        _cell(2, t.get('title', ''), color=MUTED if is_done else '201F1E', bold=not is_done)
        _cell(3, t.get('task_type', ''))
        _cell(4, ms_by_id.get(t.get('milestone_id'), {}).get('name', ''))
        _cell(5, emp.get('name') or t.get('role', ''))
        _cell(6, t.get('priority', ''), color=PRIO_COLORS.get(t.get('priority'), '201F1E'),
              bold=t.get('priority') in ('Kritisch', 'Hoch'), center=True)
        _cell(7, t.get('status', ''), color=STATUS_COLORS.get(t.get('status'), '201F1E'), center=True)
        _date_cell(ws, row, 8, t.get('due_date', ''), overdue=over)
        _cell(9, t.get('next_step', ''))
        rk = risk_of.get(t['id']) if t.get('id') else None
        if rk:
            txt = _RISK_LABEL.get(rk['risk'], '')
            if rk.get('forecast') and rk['risk'] in ('late', 'ms', 'wish'):
                txt += f' (Prognose {_fmt_de(rk["forecast"])})'
            _cell(10, txt, color=_RISK_COLOR.get(rk['risk'], '201F1E'),
                  bold=rk['risk'] == 'late')
        else:
            _cell(10, '')
        _cell(11, 'ja' if t.get('change_request') else '', center=True)

        if (row - first_task_row) % 2 == 1:
            for col in range(1, 12):
                cur = ws.cell(row=row, column=col)
                if cur.fill.fgColor.rgb in (None, '00000000'):
                    cur.fill = PatternFill('solid', fgColor=LIGHT)
        row += 1

    ws.auto_filter.ref = f'A{header_row}:K{row - 1}'
    ws.freeze_panes = f'A{header_row + 1}'

    # ── Fußzeile ─────────────────────────────────────────────────────────────
    row += 1
    c = ws.cell(row=row, column=1,
                value=f'Erstellt mit Plan & Dispatch am {datetime.now():%d.%m.%Y %H:%M}')
    c.font = Font(name=_FONT, size=8, color=MUTED, italic=True)

    _add_timeline_sheet(wb, customer, project, tasks, milestones, today, health)

    _add_brand(ws, logo, loc_logos, company_name, 9)
    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Blatt 2: Zeitstrahl ──────────────────────────────────────────────────────

_MONTHS_DE = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun',
              'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez']
_MAX_WEEKS = 60          # Sicherheitsgrenze, damit die Mappe nicht ausufert
_DONE_GREEN = '107C10'
_OVER_RED   = 'C8392B'
_BLOCK_GREY = '8A8886'


def _monday(d):
    return d - timedelta(days=d.weekday())


def _parse_iso(s):
    try:
        return datetime.strptime(str(s)[:10], '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def _add_timeline_sheet(wb, customer, project, tasks, milestones, today, health=None):
    """Wochenraster: Spalte je KW (schmal, nur die KW-Nummer passt rein),
    Zeile je Aufgabe, gruppiert unter Meilenstein-Balken. Mit `health`: Go-Live-KW
    rot markiert (Kopf + Linie), Aufgaben mit Go-Live-Risiko rot umrandet."""
    ws = wb.create_sheet('Zeitstrahl')
    ws.sheet_properties.tabColor = DARK
    ws.sheet_view.showGridLines = False
    _print_setup(ws)
    health = health or {}
    risk_of = health.get('tasks') or {}
    go_live = _parse_iso(health.get('go_live') or health.get('ref'))

    # ── Wochenbereich bestimmen: alle Fristen + heute, etwas Luft davor/danach ─
    dates = [today]
    dates += [d for d in (_parse_iso(t.get('due_date')) for t in tasks) if d]
    dates += [d for d in (_parse_iso(m.get('due_date')) for m in milestones) if d]
    if go_live:
        dates.append(go_live)
    start = _monday(min(dates)) - timedelta(weeks=1)
    end   = _monday(max(dates)) + timedelta(weeks=2)
    n_weeks = min((end - start).days // 7 + 1, _MAX_WEEKS)
    mondays = [start + timedelta(weeks=i) for i in range(n_weeks)]

    def week_col(d):
        """Spalte einer Frist; außerhalb des Rasters → an den Rand geklemmt."""
        idx = (_monday(d) - start).days // 7
        return 2 + max(0, min(idx, n_weeks - 1))

    # ── Titel + Kopf (Monatszeile, KW-Zeile) ─────────────────────────────────
    c = ws.cell(row=1, column=1, value=f'Zeitstrahl — {customer}  ·  {project or "(ohne Projekt)"}')
    c.font = Font(name=_FONT, bold=True, size=14, color=DARK)
    ws.row_dimensions[1].height = 24
    gl = _golive_line(health)
    if gl:
        c = ws.cell(row=2, column=1, value=gl)
        c.font = Font(name=_FONT, size=9, bold=True, color=_GOLIVE_RED)
    gl_col = week_col(go_live) if go_live else None
    gl_side = Side(style='medium', color=_GOLIVE_RED)
    late_side = Side(style='medium', color=_GOLIVE_RED)

    def _gl_border(cell):
        """Go-Live-Woche als durchgehende rote Linie (rechter Rand der Spalte)."""
        b = cell.border
        cell.border = Border(left=b.left, right=gl_side, top=b.top, bottom=b.bottom)

    month_row, kw_row = 3, 4
    ws.column_dimensions['A'].width = 46
    for i, mo in enumerate(mondays):
        col = 2 + i
        ws.column_dimensions[get_column_letter(col)].width = 4.2   # KW-Nummer passt rein

        is_today = _monday(today) == mo
        is_gl = bool(go_live) and _monday(go_live) == mo
        c = ws.cell(row=kw_row, column=col, value=mo.isocalendar()[1])
        c.font      = Font(name=_FONT, size=8, bold=True,
                           color=WHITE if (is_today or is_gl) else MUTED)
        c.fill      = PatternFill('solid', fgColor=_GOLIVE_RED if is_gl
                                  else ACCENT if is_today else LIGHT)
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border    = _border

    c = ws.cell(row=kw_row, column=1, value='KW →   Aufgabe ↓')
    c.font   = Font(name=_FONT, size=8, bold=True, color=MUTED)
    c.border = _border

    # Monatszeile: zusammenhängende Wochen desselben Monats mergen
    i = 0
    while i < n_weeks:
        j = i
        while j + 1 < n_weeks and (mondays[j + 1].year, mondays[j + 1].month) == (mondays[i].year, mondays[i].month):
            j += 1
        c = ws.cell(row=month_row, column=2 + i,
                    value=f'{_MONTHS_DE[mondays[i].month - 1]} {mondays[i]:%y}')
        if j > i:
            ws.merge_cells(start_row=month_row, start_column=2 + i,
                           end_row=month_row, end_column=2 + j)
        c.font      = Font(name=_FONT, size=8, bold=True, color=WHITE)
        c.fill      = PatternFill('solid', fgColor=DARK)
        c.alignment = Alignment(horizontal='center', vertical='center')
        i = j + 1

    # ── Gruppen: Meilensteine (Balken) + Aufgaben-Zeilen darunter ────────────
    ms_ids   = {m['id'] for m in milestones}
    groups   = [(m, [t for t in tasks if t.get('milestone_id') == m['id']]) for m in milestones]
    rest     = [t for t in tasks if t.get('milestone_id') not in ms_ids]
    if rest:
        groups.append(({'name': 'Ohne Meilenstein', 'due_date': ''}, rest))

    def _task_color(t):
        if t.get('status') == 'Erledigt':
            return _DONE_GREEN
        if t.get('due_date') and t['due_date'] < today.isoformat():
            return _OVER_RED
        if t.get('status') == 'Zurückgestellt':
            return _BLOCK_GREY
        return ACCENT

    row = kw_row + 1
    group_start_col = 2   # Meilenstein-Balken laufen aneinander anschließend
    for ms, ms_tasks in groups:
        # Meilenstein-Zeile: Label dunkel, Balken bis zur Meilenstein-Frist
        label = ms['name'] + (f'  ({_parse_iso(ms.get("due_date")):%d.%m.%y})' if _parse_iso(ms.get('due_date')) else '')
        c = ws.cell(row=row, column=1, value=label)
        c.font = Font(name=_FONT, size=9, bold=True, color=WHITE)
        c.fill = PatternFill('solid', fgColor=DARK)
        ws.row_dimensions[row].height = 16
        ms_due = _parse_iso(ms.get('due_date'))
        for col in range(2, 2 + n_weeks):
            cell = ws.cell(row=row, column=col)
            cell.border = _border
            if ms_due and group_start_col <= col <= week_col(ms_due):
                cell.fill = PatternFill('solid', fgColor=ACCENT)
            if col == gl_col:
                _gl_border(cell)
        if ms_due:
            group_start_col = min(week_col(ms_due) + 1, 2 + n_weeks - 1)
        row += 1

        # Aufgaben: eine Zeile pro Ticket, Marker in der Fällig-Woche
        for t in sorted(ms_tasks, key=lambda x: (x.get('due_date') or '9999-12-31', x.get('title', ''))):
            due     = _parse_iso(t.get('due_date'))
            is_done = t.get('status') == 'Erledigt'
            name    = ' '.join(x for x in (t.get('ticket_id', ''), t.get('title', '')) if x)[:70]
            c = ws.cell(row=row, column=1, value=name + ('' if due else '  · ohne Frist'))
            c.font   = Font(name=_FONT, size=9, color=MUTED if is_done else '201F1E',
                            strike=is_done, italic=not due)
            c.border = _border
            for col in range(2, 2 + n_weeks):
                ws.cell(row=row, column=col).border = _border
                if col == gl_col:
                    _gl_border(ws.cell(row=row, column=col))
            if due:
                mc = ws.cell(row=row, column=week_col(due))
                mc.fill = PatternFill('solid', fgColor=_task_color(t))
                if (risk_of.get(t.get('id')) or {}).get('risk') == 'late':
                    mc.border = Border(left=late_side, right=late_side,
                                       top=late_side, bottom=late_side)
                    c.font = Font(name=_FONT, size=9, bold=True, color=_GOLIVE_RED)
            row += 1

    # ── Legende ──────────────────────────────────────────────────────────────
    row += 1
    legend = [(ACCENT, 'geplant / Meilenstein-Zeitraum'), (_DONE_GREEN, 'erledigt'),
              (_OVER_RED, 'überfällig'), (_BLOCK_GREY, 'zurückgestellt')]
    if go_live:
        legend.append((_GOLIVE_RED, 'Woche des Zieltermins / gefährdet den Zieltermin (rot umrandet)'))
    col = 2
    for color, text in legend:
        ws.cell(row=row, column=col).fill = PatternFill('solid', fgColor=color)
        c = ws.cell(row=row, column=col + 1, value=text)
        c.font = Font(name=_FONT, size=8, color=MUTED)
        col += 5

    ws.freeze_panes = f'B{kw_row + 1}'


def board_xlsx(tasks, employees, filter_desc='', logo='', loc_logos=(), company_name=''):
    """Aufgabenliste des Boards als formatierte Excel-Datei (Bytes)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Aufgaben'
    ws.sheet_properties.tabColor = ACCENT
    ws.sheet_view.showGridLines = False
    _print_setup(ws)

    today = date.today()

    ws.merge_cells('A1:L1')
    c = ws.cell(row=1, column=1, value='Plan & Dispatch — Aufgabenliste')
    c.font = Font(name=_FONT, bold=True, size=18, color=DARK)
    ws.row_dimensions[1].height = 30

    ws.merge_cells('A2:L2')
    open_n    = sum(1 for t in tasks if t.get('status') != 'Erledigt')
    overdue_n = sum(1 for t in tasks
                    if t.get('due_date') and t['due_date'] < today.isoformat()
                    and t.get('status') != 'Erledigt')
    est_sum   = sum(float(t.get('estimated_hours') or 0) for t in tasks if t.get('status') != 'Erledigt')
    parts = [f'Stand: {today:%d.%m.%Y}', f'{len(tasks)} Aufgaben', f'{open_n} offen',
             f'{overdue_n} überfällig', f'{est_sum:g} h geschätzter Restaufwand']
    if filter_desc:
        parts.append(f'Filter: {filter_desc}')
    c = ws.cell(row=2, column=1, value='   ·   '.join(parts))
    c.font = Font(name=_FONT, size=10, color=MUTED)
    ws.row_dimensions[2].height = 18

    header = 4
    labels = ['Nummer', 'Titel', 'Kunde', 'Projekt', 'Typ', 'Priorität', 'Status',
              'Zugewiesen', 'Fällig', 'Wiedervorlage', 'Aufwand (h)', 'Nächster Schritt']
    widths = [17, 42, 22, 24, 14, 11, 14, 16, 12, 13, 11, 34]
    _header_row(ws, header, labels, widths)

    row = header + 1
    for i, t in enumerate(tasks):
        emp_name = (employees.get(t.get('role'), {}) or {}).get('name') or t.get('role', '')
        overdue  = bool(t.get('due_date')) and t['due_date'] < today.isoformat() \
            and t.get('status') != 'Erledigt'
        zebra = PatternFill('solid', fgColor=LIGHT) if i % 2 else None

        values = [t.get('ticket_id', ''), t.get('title', ''), t.get('customer', ''),
                  t.get('project', ''), t.get('task_type', '')]
        for col, v in enumerate(values, start=1):
            c = ws.cell(row=row, column=col, value=v)
            c.font   = Font(name=_FONT, size=10, bold=(col == 2))
            c.border = _border
            if zebra: c.fill = zebra

        c = ws.cell(row=row, column=6, value=t.get('priority', ''))
        c.font   = Font(name=_FONT, size=10, bold=True,
                        color=PRIO_COLORS.get(t.get('priority'), '201F1E'))
        c.border = _border
        if zebra: c.fill = zebra

        c = ws.cell(row=row, column=7, value=t.get('status', ''))
        c.font   = Font(name=_FONT, size=10,
                        color=STATUS_COLORS.get(t.get('status'), '201F1E'))
        c.border = _border
        if zebra: c.fill = zebra

        c = ws.cell(row=row, column=8, value=emp_name)
        c.font   = Font(name=_FONT, size=10)
        c.border = _border
        if zebra: c.fill = zebra

        c = _date_cell(ws, row, 9, t.get('due_date', ''), overdue=overdue)
        if zebra: c.fill = zebra
        c = _date_cell(ws, row, 10, t.get('followup_date', ''))
        if zebra: c.fill = zebra

        c = ws.cell(row=row, column=11)
        est = float(t.get('estimated_hours') or 0)
        if est:
            c.value = est
            c.number_format = '0.#'
        c.font   = Font(name=_FONT, size=10)
        c.border = _border
        c.alignment = Alignment(horizontal='right')
        if zebra: c.fill = zebra

        c = ws.cell(row=row, column=12, value=t.get('next_step', ''))
        c.font   = Font(name=_FONT, size=10, color=MUTED)
        c.border = _border
        if zebra: c.fill = zebra

        row += 1

    if row > header + 1:
        ws.auto_filter.ref = f'A{header}:L{row - 1}'
    ws.freeze_panes = f'A{header + 1}'

    _print_setup(ws, 4)
    _add_brand(ws, logo, loc_logos, company_name, 12)
    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Soll/Ist-Vergleich (Budget vs. erfasste Zeit) ────────────────────────────

def _si_num(ws, row, col, value, *, bold=False, over=False, zebra=None, pct=False):
    """Zahl-Zelle (Stunden oder Prozent). over=True → rot (Budget überschritten)."""
    c = ws.cell(row=row, column=col)
    if value is not None:
        c.value = value
        c.number_format = '0.0"%"' if pct else '0.0'
    elif pct:
        c.value = '–'
    c.font = Font(name=_FONT, size=10, bold=bold,
                  color='C8392B' if over else '201F1E')
    c.alignment = Alignment(horizontal='right')
    c.border = _border
    if zebra:
        c.fill = zebra
    return c


def _si_text(ws, row, col, value, *, bold=False, color='201F1E', zebra=None, muted=False):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name=_FONT, size=10, bold=bold, color=MUTED if muted else color)
    c.border = _border
    c.alignment = Alignment(vertical='top', wrap_text=(col in (7, 8)))
    if zebra:
        c.fill = zebra
    return c


def soll_ist_xlsx(customer, project, agg, entries, employees, logo='', loc_logos=(), company_name='',
                  date_from='', date_to=''):
    """Soll/Ist-Vergleich (Bytes). Blatt 1: drei Ebenen (Gesamt/Meilenstein/Aufgabe);
    Blatt 2: alle erfassten Zeiten inkl. Leistungstext + Über-Budget-Begründung."""
    def _over(row):
        return row.get('soll', 0) > 0 and row.get('ist', 0) > row['soll']

    wb = Workbook()

    # ── Blatt 1: Soll-Ist ────────────────────────────────────────────────────
    ws = wb.active
    ws.title = 'Soll-Ist'
    ws.sheet_properties.tabColor = ACCENT
    ws.sheet_view.showGridLines = False
    _print_setup(ws)

    widths = [40, 18, 16, 12, 12, 12, 14]
    for col, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = w

    ws.merge_cells('A1:G1')
    c = ws.cell(row=1, column=1, value='Plan & Dispatch — Soll/Ist-Vergleich')
    c.font = Font(name=_FONT, bold=True, size=18, color=DARK)
    ws.row_dimensions[1].height = 30

    ws.merge_cells('A2:G2')
    t = agg['totals']
    subtitle = f'{customer or "—"}'
    if project:
        subtitle += f'  ·  Projekt: {project}'
    if date_from or date_to:
        _d = lambda v: f'{date.fromisoformat(v):%d.%m.%Y}' if v else '…'
        subtitle += f'  ·  Zeitraum: {_d(date_from)} – {_d(date_to)}'
    subtitle += (f'   ·   Stand: {date.today():%d.%m.%Y}'
                 f'   ·   Soll {t["soll"]:g} h · Ist {t["ist"]:g} h · Diff {t["diff"]:+g} h')
    c = ws.cell(row=2, column=1, value=subtitle)
    c.font = Font(name=_FONT, size=10, color=MUTED)
    ws.row_dimensions[2].height = 18

    row = 4
    # Ebene a: Gesamtprojekt
    row = _section_title(ws, row, 'Gesamtprojekt')
    def _fc_over(r):
        return r.get('soll', 0) > 0 and (r.get('forecast') or 0) > r['soll']

    _header_row(ws, row, ['', 'Soll (h)', 'Ist (h)', 'Differenz (h)', 'Auslastung %',
                          'Restaufwand (h)', 'Prognose (h)'])
    row += 1
    _si_text(ws, row, 1, 'Alle Aufgaben kumuliert', bold=True)
    _si_num(ws, row, 2, t['soll'], bold=True)
    _si_num(ws, row, 3, t['ist'], bold=True, over=_over(t))
    _si_num(ws, row, 4, t['diff'], bold=True, over=_over(t))
    _si_num(ws, row, 5, t['pct'], bold=True, over=_over(t), pct=True)
    _si_num(ws, row, 6, t.get('remaining'), bold=True)
    _si_num(ws, row, 7, t.get('forecast'), bold=True, over=_fc_over(t))
    cr = agg.get('change_requests') or {}
    if cr.get('count'):
        row += 1
        _si_text(ws, row, 1, f'davon Nachträge ({cr["count"]})')
        for col, key in ((2, 'soll'), (3, 'ist'), (4, 'diff'), (5, 'pct')):
            _si_num(ws, row, col, cr[key], over=col > 2 and _over(cr), pct=col == 5)
    row += 2

    # Ebene b: je Meilenstein
    row = _section_title(ws, row, 'Je Meilenstein')
    _header_row(ws, row, ['Meilenstein', 'Soll (h)', 'Ist (h)', 'Differenz (h)', 'Auslastung %',
                          'Restaufwand (h)', 'Prognose (h)'])
    row += 1
    ms_rows = list(agg['milestones'])
    if agg['unassigned']['tasks']:
        ms_rows.append({'name': 'Ohne Meilenstein', **agg['unassigned']})
    for i, m in enumerate(ms_rows):
        zebra = PatternFill('solid', fgColor=LIGHT) if i % 2 else None
        _si_text(ws, row, 1, m['name'], zebra=zebra)
        _si_num(ws, row, 2, m['soll'], zebra=zebra)
        _si_num(ws, row, 3, m['ist'], over=_over(m), zebra=zebra)
        _si_num(ws, row, 4, m['diff'], over=_over(m), zebra=zebra)
        _si_num(ws, row, 5, m['pct'], over=_over(m), zebra=zebra, pct=True)
        _si_num(ws, row, 6, m.get('remaining'), zebra=zebra)
        _si_num(ws, row, 7, m.get('forecast'), over=_fc_over(m), zebra=zebra)
        row += 1
    row += 1

    # Ebene c: je Aufgabe (gruppiert unter Meilenstein)
    row = _section_title(ws, row, 'Je Aufgabe')
    _header_row(ws, row, ['Meilenstein / Nummer', 'Titel', 'Zugewiesen',
                          'Status', 'Soll (h)', 'Ist (h)', 'Auslastung %', 'Nachtrag',
                          'Restaufwand (h)', 'Prognose (h)'])
    ws.column_dimensions['B'].width = 42
    ws.column_dimensions['H'].width = 16
    ws.column_dimensions['I'].width = 16
    ws.column_dimensions['J'].width = 14
    row += 1
    groups = [(m['name'], m['tasks']) for m in agg['milestones']]
    if agg['unassigned']['tasks']:
        groups.append(('Ohne Meilenstein', agg['unassigned']['tasks']))
    zi = 0
    for gname, gtasks in groups:
        if not gtasks:
            continue
        gc = ws.cell(row=row, column=1, value=gname)
        gc.font = Font(name=_FONT, bold=True, size=10, color=ACCENT)
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=7)
        row += 1
        for task in gtasks:
            zebra = PatternFill('solid', fgColor=LIGHT) if zi % 2 else None
            zi += 1
            emp = (employees.get(task.get('role'), {}) or {}).get('name') or task.get('role', '')
            _si_text(ws, row, 1, task.get('ticket_id', ''), zebra=zebra, muted=True)
            _si_text(ws, row, 2, task.get('title', ''), zebra=zebra)
            _si_text(ws, row, 3, emp, zebra=zebra)
            _si_text(ws, row, 4, task.get('status', ''), zebra=zebra,
                     color=STATUS_COLORS.get(task.get('status'), '201F1E'))
            _si_num(ws, row, 5, task.get('soll'), zebra=zebra)
            _si_num(ws, row, 6, task.get('ist'), over=_over(task), zebra=zebra)
            _si_num(ws, row, 7, task.get('pct'), over=_over(task), zebra=zebra, pct=True)
            _si_text(ws, row, 8, 'ja' if task.get('change_request') else '', zebra=zebra)
            _si_num(ws, row, 9, task.get('remaining'), zebra=zebra)
            _si_num(ws, row, 10, task.get('forecast'), over=_fc_over(task), zebra=zebra)
            row += 1
            # Gekennzeichnete Unteraufgaben (Teil des Budgets der Hauptaufgabe)
            for sub in task.get('subtasks') or ():
                if not sub.get('change_request'):
                    continue
                sub_emp = (employees.get(sub.get('role'), {}) or {}).get('name') or sub.get('role', '')
                _si_text(ws, row, 2, f'↳ {sub.get("title", "")}', zebra=zebra, muted=True)
                _si_text(ws, row, 3, sub_emp, zebra=zebra, muted=True)
                _si_text(ws, row, 4, sub.get('status', ''), zebra=zebra, muted=True)
                _si_num(ws, row, 5, sub.get('soll'), zebra=zebra)
                _si_num(ws, row, 6, sub.get('ist'), over=_over(sub), zebra=zebra)
                _si_num(ws, row, 7, sub.get('pct'), over=_over(sub), zebra=zebra, pct=True)
                _si_text(ws, row, 8, 'ja', zebra=zebra)
                row += 1
    ws.freeze_panes = 'A5'

    # ── Blatt 2: Zeiterfassung ───────────────────────────────────────────────
    ws2 = wb.create_sheet('Zeiterfassung')
    ws2.sheet_view.showGridLines = False
    _print_setup(ws2)

    ws2.merge_cells('A1:H1')
    c = ws2.cell(row=1, column=1, value='Erfasste Zeiten')
    c.font = Font(name=_FONT, bold=True, size=16, color=DARK)
    ws2.row_dimensions[1].height = 26
    total_h = round(sum(float(e.get('hours') or 0) for e in entries), 2)
    ws2.merge_cells('A2:H2')
    c = ws2.cell(row=2, column=1,
                 value=f'{len(entries)} Einträge · {total_h:g} h gesamt')
    c.font = Font(name=_FONT, size=10, color=MUTED)

    e_header = 4
    _header_row(ws2, e_header,
                ['Datum', 'Nummer', 'Aufgabe', 'Mitarbeiter', 'Leistungsart',
                 'Stunden', 'Leistungstext', 'Über-Budget-Begründung'],
                [12, 17, 34, 16, 15, 10, 60, 45])
    r = e_header + 1
    for i, e in enumerate(entries):
        zebra = PatternFill('solid', fgColor=LIGHT) if i % 2 else None
        emp = (employees.get(e.get('employee_role'), {}) or {}).get('name') or e.get('employee_role', '')
        _date_cell(ws2, r, 1, e.get('entry_date', ''))
        if zebra: ws2.cell(row=r, column=1).fill = zebra
        _si_text(ws2, r, 2, e.get('ticket_id', ''), zebra=zebra, muted=True)
        _si_text(ws2, r, 3, e.get('task_title', ''), zebra=zebra)
        _si_text(ws2, r, 4, emp, zebra=zebra)
        _si_text(ws2, r, 5, e.get('activity_type', ''), zebra=zebra)
        _si_num(ws2, r, 6, round(float(e.get('hours') or 0), 2), zebra=zebra)
        _si_text(ws2, r, 7, e.get('text', ''), zebra=zebra, muted=True)
        _si_text(ws2, r, 8, e.get('over_budget_reason', ''), zebra=zebra,
                 color='C8392B' if e.get('over_budget_reason') else '201F1E')
        r += 1
    if r > e_header + 1:
        ws2.auto_filter.ref = f'A{e_header}:H{r - 1}'
    ws2.freeze_panes = f'A{e_header + 1}'

    _add_brand(ws, logo, loc_logos, company_name, 7)
    _add_brand(ws2, logo, loc_logos, company_name, 8)
    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


_BV_REASON = {
    'after_golive': 'Ende nach dem Zieltermin', 'overdue': 'Frist überschritten',
    'pred_late': 'startet erst nach dem Vorgänger', 'after_milestone': 'Ende nach dem Meilenstein',
    'after_wish': 'Ende nach dem Wunschtermin', 'unassigned': 'nicht zugewiesen',
    'no_date': 'ohne Termin', 'no_estimate': 'ohne Aufwand',
}
_BV_STATUS = {'red': 'Gefährdet', 'yellow': 'Beobachten', 'green': 'Im Plan', 'none': 'Kein Zieltermin'}


def birdview_xlsx(data, filter_desc='', logo='', company_name=''):
    """Birdview als Excel (Bytes): Blatt Übersicht (Kennzahlen, Filter, Stand), Projekte,
    Kritische Themen. Eingabe = Datenbasis aus routes._birdview_data (ein Rechenweg)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Übersicht'
    ws.sheet_properties.tabColor = ACCENT
    ws.sheet_view.showGridLines = False
    _print_setup(ws)
    ws.column_dimensions['A'].width = 38
    ws.column_dimensions['B'].width = 16
    ws.merge_cells('A1:B1')
    c = ws.cell(row=1, column=1, value='Plan & Dispatch — Portfolio')
    c.font = Font(name=_FONT, bold=True, size=18, color=DARK)
    ws.row_dimensions[1].height = 30
    ws.merge_cells('A2:B2')
    stand = data.get('generated_at', '').replace('T', ' ')
    sub = f'Stand {stand}  ·  Unternehmensweit'
    if filter_desc:
        sub += f'  ·  {filter_desc}'
    c = ws.cell(row=2, column=1, value=sub)
    c.font = Font(name=_FONT, size=10, color=MUTED)
    k = data['kpis']
    rows = [('Offene Projekte', k['open_projects']), ('Offene Aufgaben', k['open_tasks']),
            ('Kritische Aufgaben (Verzug)', k['critical']), ('Projekte in Rot', k['red_projects']),
            ('Projekte in Gelb', k['yellow_projects']), ('Ohne Zuordnung (Eingang)', k['unassigned'])]
    _header_row(ws, 4, ['Kennzahl', 'Wert'])
    for i, (label, val) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=label).font = Font(name=_FONT, size=10)
        ws.cell(row=i, column=2, value=val).font = Font(name=_FONT, size=10, bold=True)

    # Blatt 2: Projekte
    wp = wb.create_sheet('Projekte')
    wp.sheet_properties.tabColor = ACCENT
    wp.sheet_view.showGridLines = False
    _print_setup(wp)
    head = ['Kunde', 'Projekt', 'Status', 'Fortschritt', 'Offene Aufgaben', 'Kritisch', 'Zieltermin', 'Tage bis Zieltermin',
            'Prognose (h)', 'Budget (h)']
    _header_row(wp, 1, head, widths=[28, 32, 16, 13, 16, 11, 13, 16, 13, 12])
    for r, p in enumerate(data['projects'], start=2):
        wp.cell(row=r, column=1, value=p['customer'])
        wp.cell(row=r, column=2, value=p['name'])
        wp.cell(row=r, column=3, value=_BV_STATUS.get(p['status'], p['status']))
        pct = (p.get('progress') or {}).get('ist_pct')
        cp = wp.cell(row=r, column=4, value=(pct / 100) if pct is not None else None)
        cp.number_format = '0%'
        wp.cell(row=r, column=5, value=p['open_tasks'])
        wp.cell(row=r, column=6, value=p['critical'])
        wp.cell(row=r, column=7, value=_fmt_de(p['ref']) if p.get('ref') else '')
        wp.cell(row=r, column=8, value=p['days_to_golive'] if p.get('days_to_golive') is not None else '')
        fc, bud = p.get('forecast'), p.get('budget')
        cf = wp.cell(row=r, column=9, value=fc)
        cf.number_format = '0.0'
        if fc is not None and bud not in (None, '') and fc > float(bud):
            cf.font = Font(name=_FONT, size=10, bold=True, color='C8392B')
        wp.cell(row=r, column=10, value=float(bud) if bud not in (None, '') else None).number_format = '0.0'
        for col in range(1, 9):
            wp.cell(row=r, column=col).font = Font(name=_FONT, size=10)
    wp.freeze_panes = 'A2'

    # Blatt 3: Kritische Themen
    wc = wb.create_sheet('Kritische Themen')
    wc.sheet_properties.tabColor = ACCENT
    wc.sheet_view.showGridLines = False
    _print_setup(wc)
    head = ['Nummer', 'Kunde', 'Projekt', 'Priorität', 'Zuständig', 'Grund', 'Prognose', 'Zieltermin']
    _header_row(wc, 1, head, widths=[44, 26, 28, 12, 18, 36, 13, 13])
    for r, x in enumerate(data['critical'], start=2):
        wc.cell(row=r, column=1, value=x['title'])
        wc.cell(row=r, column=2, value=x['customer'])
        wc.cell(row=r, column=3, value=x['project'])
        wc.cell(row=r, column=4, value=x.get('priority', ''))
        wc.cell(row=r, column=5, value='Eingang' if x.get('role') == 'inbox' else x.get('role', ''))
        wc.cell(row=r, column=6, value=_BV_REASON.get(x['reason'], x['reason']))
        wc.cell(row=r, column=7, value=_fmt_de(x['forecast']) if x.get('forecast') else '')
        wc.cell(row=r, column=8, value=_fmt_de(x['ref']) if x.get('ref') else '')
        for col in range(1, 9):
            wc.cell(row=r, column=col).font = Font(name=_FONT, size=10)
    wc.freeze_panes = 'A2'

    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def time_entries_xlsx(entries, employees, filter_desc='', logo='', company_name=''):
    """Eigenständiger Zeiterfassungs-Export (☰ → Zeiterfassungs-Export):
    alle Zeiteinträge übergreifend inkl. Ticket-Kontext und Über-Budget-Begründung.
    `entries` aus db.get_all_time_entries (Unteraufgaben-Zeit läuft unterm
    Eltern-Ticket, Unteraufgaben-Titel als eigene Spalte)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Zeiterfassung'
    ws.sheet_properties.tabColor = ACCENT
    ws.sheet_view.showGridLines = False
    _print_setup(ws)

    ws.merge_cells('A1:M1')
    c = ws.cell(row=1, column=1, value='Plan & Dispatch — Zeiterfassung')
    c.font = Font(name=_FONT, bold=True, size=18, color=DARK)
    ws.row_dimensions[1].height = 30

    total_h = round(sum(float(e.get('hours') or 0) for e in entries), 2)
    over_n  = sum(1 for e in entries if e.get('over_budget_reason'))
    parts = [f'Stand: {date.today():%d.%m.%Y}', f'{len(entries)} Einträge',
             f'{total_h:g} h gesamt']
    if over_n:
        parts.append(f'{over_n} über Budget')
    if filter_desc:
        parts.append(f'Filter: {filter_desc}')
    ws.merge_cells('A2:M2')
    c = ws.cell(row=2, column=1, value='   ·   '.join(parts))
    c.font = Font(name=_FONT, size=10, color=MUTED)
    ws.row_dimensions[2].height = 18

    header = 4
    _header_row(ws, header,
                ['Datum', 'Nummer', 'Aufgabe', 'Unteraufgabe', 'Kunde', 'Projekt',
                 'Mitarbeiter', 'Leistungsart', 'Von', 'Bis', 'Stunden',
                 'Leistungstext', 'Über-Budget-Begründung'],
                [12, 17, 34, 22, 20, 20, 16, 14, 8, 8, 9, 50, 40])
    r = header + 1
    for i, e in enumerate(entries):
        zebra = PatternFill('solid', fgColor=LIGHT) if i % 2 else None
        emp = (employees.get(e.get('employee_role'), {}) or {}).get('name') or e.get('employee_role', '')
        _date_cell(ws, r, 1, e.get('entry_date', ''))
        if zebra: ws.cell(row=r, column=1).fill = zebra
        _si_text(ws, r, 2,  e.get('ticket_id', ''), zebra=zebra, muted=True)
        _si_text(ws, r, 3,  e.get('task_title', ''), zebra=zebra)
        _si_text(ws, r, 4,  e.get('subtask_title', ''), zebra=zebra, muted=True)
        _si_text(ws, r, 5,  e.get('customer', ''), zebra=zebra)
        _si_text(ws, r, 6,  e.get('project', ''), zebra=zebra)
        _si_text(ws, r, 7,  emp, zebra=zebra)
        _si_text(ws, r, 8,  e.get('activity_type', ''), zebra=zebra)
        _si_text(ws, r, 9,  e.get('start_time', ''), zebra=zebra, muted=True)
        _si_text(ws, r, 10, e.get('end_time', ''), zebra=zebra, muted=True)
        _si_num(ws, r, 11, round(float(e.get('hours') or 0), 2), zebra=zebra)
        _si_text(ws, r, 12, e.get('text', ''), zebra=zebra, muted=True)
        _si_text(ws, r, 13, e.get('over_budget_reason', ''), zebra=zebra,
                 color='C8392B' if e.get('over_budget_reason') else '201F1E')
        r += 1
    if r > header + 1:
        ws.auto_filter.ref = f'A{header}:M{r - 1}'
    ws.freeze_panes = f'A{header + 1}'

    _print_setup(ws, 4)
    _add_brand(ws, logo, (), company_name, 13)
    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def time_report_xlsx(report, entries, since, until, employees, lang='de'):
    """Monatsauswertung (Issue #23): je Projekt, Auftraggeber, Mitarbeiter und Leistungsart
    eine Tabelle (Stunden gesamt + davon gegen Budget) und die Einträge als letztes Blatt."""
    from openpyxl import load_workbook
    span = f"{since or '…'} bis {until or '…'}"
    wb = load_workbook(BytesIO(time_entries_xlsx(entries, employees, span)))
    wb.active.title = 'Einträge'
    sheets = [
        ('Projekte', ['Auftraggeber', 'Projekt'], lambda x: [x['customer'] or '—', x['project'] or '—'], 'project'),
        ('Auftraggeber', ['Auftraggeber'], lambda x: [x['customer'] or '—'], 'customer'),
        ('Mitarbeiter', ['Mitarbeiter'], lambda x: [x['name'] or '—'], 'employee'),
        ('Leistungsarten', ['Leistungsart', 'Zählt gegen Budget'],
         lambda x: [x['activity_type'] or '—', 'ja' if x['counts'] else 'nein'], 'activity'),
    ]
    for idx, (title, labels, cols, key) in enumerate(sheets):
        ws = wb.create_sheet(title, idx)
        ws.sheet_view.showGridLines = False
        c = ws.cell(row=1, column=1, value=f'Zeitauswertung — {title}')
        c.font = Font(name=_FONT, bold=True, size=16, color=DARK)
        c = ws.cell(row=2, column=1, value=f"Zeitraum: {span}   ·   {report['total']:g} h gesamt   ·   "
                                           f"{report['entries']} Einträge")
        c.font = Font(name=_FONT, size=10, color=MUTED)
        header = 4
        _header_row(ws, header, labels + ['Stunden', 'davon gegen Budget'],
                    [28] * len(labels) + [12, 18])
        r = header + 1
        for i, x in enumerate(report[key]):
            zebra = PatternFill('solid', fgColor=LIGHT) if i % 2 else None
            for j, v in enumerate(cols(x)):
                _si_text(ws, r, j + 1, v, zebra=zebra)
            _si_num(ws, r, len(labels) + 1, x['hours'], zebra=zebra)
            _si_num(ws, r, len(labels) + 2, x['counting'], zebra=zebra)
            r += 1
        tot = ws.cell(row=r, column=1, value='Summe')
        tot.font = Font(name=_FONT, bold=True)
        _si_num(ws, r, len(labels) + 1, report['total'])
        ws.cell(row=r, column=len(labels) + 1).font = Font(name=_FONT, bold=True)
        ws.freeze_panes = f'A{header + 1}'
    wb.active = 0
    _defuse_formulas(wb)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
