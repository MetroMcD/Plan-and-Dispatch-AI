# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""iCalendar-Abo (RFC 5545), einseitig: eine Aufgabe im Dispatcher wird zu einem
Ganztags-VEVENT. Reine Textbausteine, keine Flask-/DB-Abhängigkeit — leicht
testbar und unabhängig von der Auth-/Routen-Schicht (die liegt in app.py/auth.py).

Kein `icalendar`-Paket: das Format ist für kurze Ganztagstermine einfach genug,
um ohne neue Abhängigkeit auszukommen (siehe CLAUDE.md „Kalender-Abo"). Bewusst
ohne 75-Zeichen-Zeilenfolding — unsere Felder sind kurz, und viele reale
ICS-Generatoren verzichten ebenfalls darauf; Outlook/Google vertragen das in
der Praxis.
"""

from datetime import datetime, timedelta
from urllib.parse import quote, urlencode

_UID_SUFFIX = '@plananddispatch'
# Kennzeichen exportierter Aufgaben: Beim Einlesen persönlicher Kalender zählen sie nicht
# noch einmal als Termin (calendar_sources.py).
EXPORT_CATEGORY = 'Plan and Dispatch'


def _escape(text):
    """RFC 5545 §3.3.11: Backslash, Komma, Semikolon escapen, Zeilenumbrüche
    zu literalen \\n — Reihenfolge wichtig (Backslash zuerst, sonst doppelt)."""
    text = str(text or '')
    text = text.replace('\\', '\\\\').replace(',', '\\,').replace(';', '\\;')
    return text.replace('\r\n', '\\n').replace('\n', '\\n')


def _ymd(iso_date):
    """'2026-10-02' -> '20261002' (VALUE=DATE-Format)."""
    return iso_date.replace('-', '')


def _next_day_ymd(iso_date):
    """Ganztagstermine sind in RFC 5545 exklusiv am Ende — DTEND ist der Folgetag."""
    d = datetime.strptime(iso_date, '%Y-%m-%d') + timedelta(days=1)
    return d.strftime('%Y%m%d')


def _task_description(task, app_url):
    teile = []
    if task.get('customer'):
        teile.append(f"Kunde: {task['customer']}")
    if task.get('project'):
        teile.append(f"Projekt: {task['project']}")
    if task.get('priority'):
        teile.append(f"Priorität: {task['priority']}")
    if task.get('status'):
        teile.append(f"Status: {task['status']}")
    if task.get('next_step'):
        teile.append(f"Nächster Schritt: {task['next_step']}")
    if app_url:
        teile.append(f"{app_url.rstrip('/')}/?task={task['id']}")
    return '\\n'.join(_escape(t) for t in teile)


def _event(task, app_url):
    due = task.get('due_date') or ''
    summary = ' '.join(x for x in (task.get('ticket_id') or '', task.get('title') or '') if x)
    now_utc = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    return (
        'BEGIN:VEVENT\r\n'
        f"UID:{task['id']}{_UID_SUFFIX}\r\n"
        f"DTSTAMP:{now_utc}\r\n"
        f"DTSTART;VALUE=DATE:{_ymd(due)}\r\n"
        f"DTEND;VALUE=DATE:{_next_day_ymd(due)}\r\n"
        f"SUMMARY:{_escape(summary)}\r\n"
        f"DESCRIPTION:{_task_description(task, app_url)}\r\n"
        'STATUS:CONFIRMED\r\n'
        'TRANSP:TRANSPARENT\r\n'
        'END:VEVENT\r\n'
    )


def build_ics(tasks, employee_name, app_url=''):
    """`tasks`: Liste von Aufgaben-Dicts mit due_date gesetzt (Filter liegt in
    db.get_calendar_feed_tasks). `employee_name` nur für den Kalendernamen,
    `app_url` optional für den Rücklink in der Beschreibung."""
    events = ''.join(_event(t, app_url) for t in tasks if t.get('due_date'))
    calname = _escape(f'Plan & Dispatch AI – {employee_name}' if employee_name else 'Plan & Dispatch AI')
    return (
        'BEGIN:VCALENDAR\r\n'
        'VERSION:2.0\r\n'
        'PRODID:-//Plan and Dispatch AI//Calendar Feed//DE\r\n'
        'CALSCALE:GREGORIAN\r\n'
        'METHOD:PUBLISH\r\n'
        f'X-WR-CALNAME:{calname}\r\n'
        'X-PUBLISHED-TTL:PT4H\r\n'
        f'{events}'
        'END:VCALENDAR\r\n'
    )


# ── Einzelaufgabe → Termin(e) mit Uhrzeit (Kalender-Übergabe) ────────────────
# Gegenstück zum Abo-Feed oben: der Benutzer übergibt EINE Aufgabe per Klick an
# sein Kalenderprogramm. Beginn 08:00, Ende = Beginn + geplante Dauer. Zeiten sind
# „floating" (ohne Zeitzone/`Z`): 08:00 bleibt im Kalender des Benutzers 08:00.

_START_HOUR = 8
_MAX_DAY_HOURS = 8.0       # Deckel für den Fallback ohne Tagesplanung
_DEFAULT_HOURS = 1.0       # keine Aufwandsschätzung → Platzhalter
_EXPORT_UID_SUFFIX = '@plananddispatch-export'   # bewusst ≠ Abo-UID, sonst Kollision mit dem Abo


def _to_float(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _end_dt(day_iso, hours):
    """08:00 am Tag + Dauer. Auf 15 Minuten gerundet, mindestens 15 Minuten."""
    minutes = max(15, int(round(hours * 4)) * 15)
    start = datetime.strptime(day_iso, '%Y-%m-%d').replace(hour=_START_HOUR)
    return start, start + timedelta(minutes=minutes)


def task_events(task, allocations, today):
    """Termine einer Aufgabe: ein Termin je verplantem Tag ab `today` (Stunden der
    Tagesplanung), sonst einer am Fälligkeitstag (Dauer = Aufwand, max. 8 h; ohne
    Aufwand 1 h; ohne Frist heute). `today`: ISO-Datum. Return Liste von
    {date, start, end, summary, description_text, part}; start/end sind datetime."""
    rows = sorted(
        ((a['date'], _to_float(a.get('hours'))) for a in allocations or []
         if a.get('date') and a['date'] >= today and _to_float(a.get('hours')) > 0),
        key=lambda r: r[0])
    if not rows:
        hours = _to_float(task.get('estimated_hours'))
        hours = min(hours, _MAX_DAY_HOURS) if hours > 0 else _DEFAULT_HOURS
        due = task.get('due_date') or ''
        day = due if due and due >= today else today
        rows = [(day, hours)]
    base = ' '.join(x for x in (task.get('ticket_id') or '', task.get('title') or '') if x)
    events = []
    for i, (day, hours) in enumerate(rows, 1):
        start, end = _end_dt(day, hours)
        events.append({
            'date': day, 'start': start, 'end': end,
            'summary': f'{base} ({i}/{len(rows)})' if len(rows) > 1 else base,
            'part': i,
        })
    return events


def _dt(value):
    return value.strftime('%Y%m%dT%H%M%S')


def build_task_ics(task, events, app_url=''):
    """VCALENDAR mit einem VEVENT je Termin. Gleiche UID bei erneutem Export →
    Outlook/Apple aktualisieren den Termin statt ihn zu verdoppeln."""
    now_utc = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    desc = _task_description(task, app_url)
    body = ''.join(
        'BEGIN:VEVENT\r\n'
        f"UID:{task['id']}-{e['date']}{_EXPORT_UID_SUFFIX}\r\n"
        f'DTSTAMP:{now_utc}\r\n'
        f"DTSTART:{_dt(e['start'])}\r\n"
        f"DTEND:{_dt(e['end'])}\r\n"
        f"SUMMARY:{_escape(e['summary'])}\r\n"
        f'DESCRIPTION:{desc}\r\n'
        f'CATEGORIES:{EXPORT_CATEGORY}\r\n'
        'STATUS:CONFIRMED\r\n'
        'END:VEVENT\r\n'
        for e in events)
    return (
        'BEGIN:VCALENDAR\r\n'
        'VERSION:2.0\r\n'
        'PRODID:-//Plan and Dispatch AI//Task Export//DE\r\n'
        'CALSCALE:GREGORIAN\r\n'
        'METHOD:PUBLISH\r\n'
        f'{body}'
        'END:VCALENDAR\r\n'
    )


def _plain_description(task, app_url):
    return _task_description(task, app_url).replace('\\n', '\n').replace('\\,', ',').replace('\\;', ';').replace('\\\\', '\\')


def google_url(task, event, app_url=''):
    """Vorbefüllter Termin in Google Kalender (legt pro Klick genau einen an)."""
    q = urlencode({
        'action': 'TEMPLATE',
        'text': event['summary'],
        'dates': f"{_dt(event['start'])}/{_dt(event['end'])}",
        'details': _plain_description(task, app_url),
    })
    return f'https://calendar.google.com/calendar/render?{q}'


def outlook_url(task, event, app_url=''):
    """Vorbefüllter Termin in Outlook im Web / Microsoft 365."""
    q = urlencode({
        'path': '/calendar/action/compose',
        'rru': 'addevent',
        'subject': event['summary'],
        'startdt': event['start'].strftime('%Y-%m-%dT%H:%M:%S'),
        'enddt': event['end'].strftime('%Y-%m-%dT%H:%M:%S'),
        'body': _plain_description(task, app_url),
    }, quote_via=quote)
    return f'https://outlook.office.com/calendar/0/deeplink/compose?{q}'
