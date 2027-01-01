# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
from config import ROLES, ROLE_EMAILS, PM_NAME

_PRIO = {'Niedrig': 'Niedrig', 'Mittel': 'Mittel', 'Hoch': 'HOCH', 'Kritisch': '*** KRITISCH ***'}


def email_subject(task):
    ticket = task.get('ticket_id', '').strip()
    customer = task.get('customer', '').strip()
    title = task.get('title', '').strip()

    parts = []
    if ticket:
        parts.append(ticket)
    if customer:
        parts.append(customer)
    parts.append(title)

    return ' | '.join(parts)


def email_body(task, recipient_name='', comments=None, pm_name=''):
    role_label  = recipient_name or ROLES.get(task.get('role', 'pm'), {}).get('label', task.get('role', ''))
    ticket      = task.get('ticket_id', '').strip()
    customer    = task.get('customer', '').strip()
    project     = task.get('project', '').strip()
    title       = task.get('title', '').strip()
    priority    = task.get('priority', 'Mittel')
    due         = task.get('due_date', '').strip()
    next_step   = (task.get('next_step') or '').strip()
    desc        = (task.get('structured_description') or task.get('description') or '').strip()

    sep = '-' * 48

    # ── Einstieg: nächster Schritt ──────────────────────────────────────────
    lines = [f'Hallo {role_label},', '']

    if next_step:
        lines += [
            f'bei der Aufgabe „{title}" ist folgender Schritt als nächstes offen:',
            '',
            f'→ {next_step}',
            '',
            'Bitte setze ihn entsprechend um.',
        ]
    else:
        lines += [f'bitte übernimm folgende Aufgabe: „{title}"']

    task_type    = (task.get('task_type') or '').strip()
    participants = (task.get('participants') or '').strip()

    # ── Aufgabendetails ─────────────────────────────────────────────────────
    lines += ['', sep]
    if ticket:       lines.append(f'Ticket:      {ticket}')
    if customer:     lines.append(f'Kunde:       {customer}')
    if project:      lines.append(f'Projekt:     {project}')
    if task_type:    lines.append(f'Typ:         {task_type}')
    lines.append(f'Priorität:   {_PRIO.get(priority, priority)}')
    if due:          lines.append(f'Fällig bis:  {due}')
    if participants: lines.append(f'Beteiligte:  {participants}')
    lines.append(sep)

    if desc:
        lines += ['', desc]

    # ── Historie aus Notizen ────────────────────────────────────────────────
    history = [c for c in (comments or []) if (c.get('text') or '').strip()]
    if history:
        lines += ['', sep, 'BISHERIGE SCHRITTE / NOTIZEN']
        for c in history:
            ts   = (c.get('created_at') or '')[:16].replace('T', ' ')
            text = (c.get('text') or '').strip()
            lines.append(f'{ts}  {text}')

    # ── Abschluss ───────────────────────────────────────────────────────────
    lines += [
        '',
        sep,
        'Bei Fragen bitte melden.',
        '',
        'Viele Grüße',
        pm_name or PM_NAME,
    ]

    return '\n'.join(lines)


def email_to(role):
    return ROLE_EMAILS.get(role, '')


def overdue_email_subject(count):
    return f'[Dispatcher] {count} überfällige Aufgabe{"n" if count != 1 else ""}'


def overdue_email_body(tasks, recipient_name, pm_name=''):
    sep = '-' * 48
    lines = [
        f'Hallo {recipient_name},',
        '',
        'die folgenden Aufgaben sind überfällig und warten auf eine Statusmeldung:',
        '',
        sep,
    ]
    for t in tasks:
        ticket   = t.get('ticket_id', '').strip()
        customer = t.get('customer',  '').strip()
        title    = t.get('title',     '').strip()
        due      = t.get('due_date',  '').strip()
        parts    = [p for p in [ticket, customer, title] if p]
        lines.append(' | '.join(parts))
        if due:
            lines.append(f'  Fällig seit: {due}')
        lines.append('')
    lines += [sep, 'Bitte um kurze Statusmeldung.', '', 'Viele Grüße', pm_name or PM_NAME]
    return '\n'.join(lines)


# ── Abwesenheit: Sammelmail zur Aktionsliste ──────────────────────────────────
# Festbreiten-Tabelle für Mailtexte (aus dem früheren Admin-Massenverschieber
# hierher umgezogen, wo die übrigen Mailtexte liegen). Feste Breiten, weil der
# Entwurf als Klartext per mailto: geöffnet wird — eine HTML-Tabelle gibt es dort nicht.
MAIL_COLS = (('Aufgabe', 42), ('Kunde', 20), ('Nächster Schritt', 30), ('Neu', 14))


def mail_cell(text, width):
    s = str(text or '—').replace('\n', ' ').strip()
    if len(s) > width:
        s = s[:width - 1] + '…'
    return s.ljust(width)


def _fmt_de(iso):
    iso = (iso or '')[:10]
    if len(iso) == 10 and iso[4] == '-':
        return f'{iso[8:10]}.{iso[5:7]}.{iso[0:4]}'
    return iso or '—'


def _contact_line(customer, c):
    name = ' '.join(x for x in (c.get('first_name'), c.get('last_name')) if x) or '—'
    kontakt = [x for x in (c.get('email'), c.get('phone') or c.get('mobile')) if x]
    return f'{customer}: {name}' + (' — ' + ', '.join(kontakt) if kontakt else '')


def _contact_lines(items, contacts):
    """Eine Zeile je (Kunde, Ansprechpartner). Projektbezogene Ansprechpartner tragen den
    Projektnamen; der Kunden-Hauptansprechpartner gilt für alle übrigen Projekte. Ein an
    der Aufgabe gewählter Ansprechpartner (`contact_id`) geht beiden vor."""
    groups = {}
    for t in items:
        kunde = (t.get('customer') or '').strip()
        proj = (t.get('project') or '').strip()
        cmap = contacts or {}
        hit = (cmap.get((kunde.lower(), proj.lower(), (t.get('contact_id') or '').strip()))
               if t.get('contact_id') else None) or cmap.get((kunde.lower(), proj.lower()))
        if not hit:
            continue
        g = groups.setdefault((kunde.lower(), hit['contact'].get('id')),
                              {'kunde': kunde, 'contact': hit['contact'], 'projekte': []})
        if hit['source'] == 'project' and proj and proj not in g['projekte']:
            g['projekte'].append(proj)
    return [_contact_line(g['kunde'] + (f" / {', '.join(g['projekte'])}" if g['projekte'] else ''),
                          g['contact']) for g in groups.values()]


def absence_resolve_mail(emp, absence, shifted, handed, contacts=None):
    """Ein Entwurf über alle Entscheidungen der Aktionsliste, an den abwesenden
    Mitarbeiter. Die Kunden schreibt der Absender selbst an: damit er die Adresse
    nicht suchen muss, steht je betroffenem Kunden der Ansprechpartner im Text — der des
    Projekts, sonst der Hauptansprechpartner des Kunden (kein Cc — der Entwurf enthält
    interne Planung). Ohne Ansprechpartner keine Zeile.

    contacts: Ergebnis von db.resolve_contacts

    shifted: [{title, ticket_id, customer, next_step, new_due}]
    handed:  [{title, ticket_id, customer, next_step, new_owner}]"""
    name  = (emp or {}).get('name') or absence.get('role', '')
    first = name.split()[0] if name.split() else name
    head  = ' | '.join(mail_cell(label, w) for label, w in MAIL_COLS)
    sep   = '-+-'.join('-' * w for _, w in MAIL_COLS)

    def zeile(t, neu):
        title = (t.get('title') or '') + (f" {t['ticket_id']}" if t.get('ticket_id') else '')
        cells = (title, t.get('customer'), t.get('next_step'), neu)
        return ' | '.join(mail_cell(c, w) for c, (_, w) in zip(cells, MAIL_COLS))

    zeitraum = _fmt_de(absence.get('start_date'))
    if absence.get('end_date') and absence['end_date'] != absence.get('start_date'):
        zeitraum += ' – ' + _fmt_de(absence['end_date'])
    lines = [f'Hallo {first},', '',
             f'wegen Deiner Abwesenheit ({zeitraum}) wurden folgende Aufgaben neu geplant.', '']
    if shifted:
        lines += ['Verschoben:', head, sep] + [zeile(t, _fmt_de(t.get('new_due'))) for t in shifted] + ['']
    if handed:
        lines += ['Übergeben:', head, sep] + [zeile(t, t.get('new_owner')) for t in handed] + ['']
    lines += ['Bitte die betroffenen Kunden informieren, soweit nötig.']
    kontakte = _contact_lines(shifted + handed, contacts)
    if kontakte:
        lines += ['', 'Ansprechpartner:'] + kontakte
    lines += ['', 'Mit freundlichen Grüßen']
    n = len(shifted) + len(handed)
    return {
        'to':      (emp or {}).get('email', ''),
        'subject': f'Abwesenheit {zeitraum}: {n} Aufgabe{"n" if n != 1 else ""} neu geplant',
        'body':    '\n'.join(lines),
    }


def golive_moved_mail(customer, project, old_iso, new_iso, contact):
    """Mail-Entwurf an den Kunden-Ansprechpartner: geplanter Go-Live verschoben.
    Bewusst nur ein Gerüst — Begründung und Details schreibt der Absender selbst.
    contact: Ansprechpartner-Dict aus db.resolve_contacts (braucht `email`)."""
    c = contact or {}
    sal = (c.get('salutation') or '').strip().lower()
    last = (c.get('last_name') or '').strip()
    if sal in ('mr', 'herr') and last:
        anrede = f'Sehr geehrter Herr {last},'
    elif sal in ('ms', 'frau') and last:
        anrede = f'Sehr geehrte Frau {last},'
    else:
        name = ' '.join(x for x in (c.get('first_name'), last) if x)
        anrede = f'Guten Tag {name},' if name else 'Guten Tag,'
    alt = _fmt_de(old_iso) if old_iso else '—'
    neu = _fmt_de(new_iso)
    lines = [anrede, '',
             f'der geplante Produktivstart (Go-Live) für das Projekt „{project}" verschiebt sich '
             f'vom {alt} auf den {neu}.', '',
             'Grund: ', '',
             'Die nächsten Schritte und die angepassten Termine stimmen wir gern mit Ihnen ab.', '',
             'Mit freundlichen Grüßen']
    return {
        'to':      c.get('email', ''),
        'subject': f'{customer} · {project}: neuer Go-Live-Termin {neu}',
        'body':    '\n'.join(lines),
    }
