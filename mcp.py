# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""MCP-Server (Model Context Protocol) — App als MCP-Server.

Stellt die Board-/Aufgaben-Funktionen als MCP-Tools bereit, damit KI-Clients
(Claude Desktop/Code, künftiger iOS-Agent) das Board lesen und pflegen können.

Transport: Streamable HTTP, JSON-RPC 2.0, stateless — dependency-frei direkt in
Flask implementiert (kein `mcp`-Package). Auth über denselben `X-API-Key` wie die
Ingest-Schnittstelle (im Admin-Bereich → Schnittstellen verwaltet).

Bewusst top-level `/mcp` (nicht `/api/mcp`): sauberer Basis-URL für Clients und
unberührt von der `/api/*`-Session-Logik (routes._require_login /
auth.enforce_password_change lassen Nicht-`/api/`-Pfade in Ruhe).

Doku für die Client-Seite: MCP.md.
"""

import hashlib
import json
from datetime import date, timedelta

from flask import Blueprint, Response, g, jsonify, request

import ai_classifier
import config
import db
import routes

mcp_bp = Blueprint('mcp', __name__, url_prefix='/mcp')

# ── Protokoll ────────────────────────────────────────────────────────────────
_SERVER_NAME       = 'Plan and Dispatch AI'
_PROTOCOL_DEFAULT  = '2025-06-18'
_PROTOCOL_SUPPORTED = {'2025-06-18', '2025-03-26', '2024-11-05'}

# JSON-RPC-Fehlercodes
_PARSE_ERROR      = -32700
_INVALID_REQUEST  = -32600
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS   = -32602
_INTERNAL_ERROR   = -32603


class ToolError(Exception):
    """Validierungsfehler in einem Tool → JSON-RPC -32602 (keine stille Änderung)."""


# ── Helfer ─────────────────────────────────────────────────────────────────--

# Schreibende Tools brauchen einen Schreib-Schlüssel (mcp-write, oder Altbestand `ingest`).
# Lese-Schlüssel (mcp-read) sehen nur die Lese-Tools und bekommen für Schreibversuche -32003.
_WRITE_TOOLS = {'create_task', 'update_task', 'add_comment', 'book_time', 'archive_task'}
_FORBIDDEN   = -32003


def _estimate(value):
    """Aufwand aus einem Agenten-Aufruf: wie eine Eingabe im Web (0–1000 h, keine
    Rundung auf KI-Stufen, Issue #10); Unsinn wird abgewiesen statt still verworfen."""
    hours, err = db.clean_estimate(value)
    if err:
        raise ToolError(err)
    return hours


def _mcp_write_allowed():
    key = g.get('mcp_key') or {}
    return (key.get('scope') or 'ingest') in ('ingest', 'mcp-write')


def _source():
    """Herkunftsname für Logging/created_by: Name des API-Schlüssels, sonst 'MCP'."""
    key = g.get('mcp_key') or {}
    if key.get('name'):
        return f"MCP ({key['name']})"
    return 'MCP'


def _known_roles():
    """Gültige Board-Spalten = config.ROLES ∪ gepflegte Mitarbeiter (+ inbox)."""
    return set(config.ROLES) | set(db.get_employees()) | {'inbox'}


def _task_brief(t):
    """Kompakte Projektion einer Aufgabe für Listen."""
    return {k: t.get(k) for k in (
        'id', 'ticket_id', 'title', 'status', 'role', 'customer', 'project',
        'priority', 'due_date', 'next_step', 'estimated_hours', 'change_request',
    )}


# ── Tool-Implementierungen ─────────────────────────────────────────────────--

def _t_list_tasks(a):
    tasks = db.get_all_tasks(include_archived=bool(a.get('include_archived')))
    status   = (a.get('status') or '').strip()
    assignee = (a.get('assignee') or '').strip()
    customer = (a.get('customer') or '').strip().lower()
    project  = (a.get('project') or '').strip().lower()
    query    = (a.get('query') or '').strip().lower()
    limit    = max(1, min(int(a.get('limit') or 50), 200))

    out = []
    for t in tasks:
        if status and t.get('status') != status:
            continue
        if assignee and t.get('role') != assignee:
            continue
        if customer and customer not in (t.get('customer') or '').lower():
            continue
        if project and project not in (t.get('project') or '').lower():
            continue
        if query and query not in ' '.join([
            t.get('title') or '', t.get('ticket_id') or '', t.get('description') or '',
        ]).lower():
            continue
        out.append(_task_brief(t))
        if len(out) >= limit:
            break
    return {'tasks': out, 'count': len(out)}


def _t_get_task(a):
    tid       = (a.get('task_id') or '').strip()
    ticket_id = (a.get('ticket_id') or '').strip()
    if not tid and not ticket_id:
        raise ToolError('task_id oder ticket_id erforderlich')
    task = db.get_task(tid) if tid else db.get_task_by_ticket_id(ticket_id)
    if not task:
        raise ToolError('Aufgabe nicht gefunden')
    task = dict(task)
    task['comments'] = db.get_comments(task['id'])
    # Verkettung (nur lesend): Vorgänger/Nachfolger; blocked = es gibt offene Vorgänger
    deps = db.get_dependencies(task['id'])
    keep = ('id', 'title', 'status', 'due_date', 'role', 'ticket_id')
    task['predecessors'] = [{k: p[k] for k in keep} for p in deps['predecessors']]
    task['successors'] = [{k: p[k] for k in keep} for p in deps['successors']]
    task['blocked'] = any(p['open'] for p in deps['predecessors'])
    return task


def _t_list_columns(_a):
    emps = db.get_employees()
    cols = []
    for role in _known_roles():
        name = emps.get(role, {}).get('name') or config.ROLES.get(role, {}).get('label') or role
        cols.append({'role': role, 'name': name})
    cols.sort(key=lambda c: (c['role'] != 'inbox', c['name'].lower()))
    return {'columns': cols}


def _t_list_customers(_a):
    out = []
    for c in db.get_customers():
        item = {'id': c['id'], 'name': c['name'],
                'customer_number': c.get('customer_number', '')}
        for k in ('street', 'zip', 'city', 'country', 'phone', 'email', 'website'):
            item[k] = c.get(k, '')
        main = db.pick_primary_contact(db.get_contacts(c['id']))
        item['primary_contact'] = ({
            'name': ' '.join(x for x in (main.get('first_name'), main.get('last_name')) if x),
            'role_text': main.get('role_text', ''), 'email': main.get('email', ''),
            'phone': main.get('phone', ''), 'mobile': main.get('mobile', '')} if main else None)
        out.append(item)
    return {'customers': out}


def _t_list_projects(a):
    customer = (a.get('customer') or '').strip()
    if not customer:
        raise ToolError('customer erforderlich')
    return {'customer': customer,
            'projects': [p for p in db.get_project_names(customer) if p]}


def _t_list_task_types(_a):
    return {'task_types': [t['name'] for t in db.get_task_types()]}


def _t_get_config(_a):
    emps = db.get_employees()
    roles = [{'role': r, 'name': emps.get(r, {}).get('name')
              or config.ROLES.get(r, {}).get('label') or r}
             for r in _known_roles()]
    return {
        'statuses':       config.STATUSES,
        'priorities':     config.PRIORITIES,
        'roles':          roles,
        'activity_types': db.activity_type_names(),
        'version':        config.APP_VERSION,
    }


def _t_create_task(a):
    title = (a.get('title') or '').strip()
    if not title:
        raise ToolError('title erforderlich')
    priority = (a.get('priority') or '').strip()
    if priority and priority not in config.PRIORITIES:
        raise ToolError(f'priority ungültig — erlaubt: {", ".join(config.PRIORITIES)}')
    role = (a.get('assignee') or '').strip() or 'inbox'
    if role not in _known_roles():
        raise ToolError(f'assignee (Rollen-Key) unbekannt: {role}')
    source = _source()
    data = {
        'title':           title,
        'description':     (a.get('description') or '').strip(),
        'customer':        (a.get('customer') or '').strip(),
        'project':         (a.get('project') or '').strip(),
        'ticket_id':       (a.get('ticket_id') or '').strip(),
        'priority':        priority or 'Mittel',
        'due_date':        _iso_or_empty(a, 'due_date'),
        'next_step':       (a.get('next_step') or '').strip()[:50],
        'estimated_hours': _estimate(a.get('estimated_hours')),
        'status':          'Neu',
        'role':            role,
        'created_by':      source,
        'created_via':     'mcp',
        'change_request':  1 if a.get('change_request') else 0,
    }
    bad = db.change_request_error(data)
    if bad:
        raise ToolError(bad[1])
    task = db.create_task(data)
    routes._log_task_created(task, source, 'Aufgabe erstellt (MCP)')   # Issue #4
    return task


# Über update_task setzbare Felder (assignee wird auf role gemappt)
_UPDATE_FIELDS = {'status', 'priority', 'due_date', 'next_step',
                  'waiting_for_customer', 'followup_date', 'estimated_hours'}


def _t_update_task(a):
    tid = (a.get('task_id') or '').strip()
    if not tid:
        raise ToolError('task_id erforderlich')
    old = db.get_task(tid)
    if not old:
        raise ToolError('Aufgabe nicht gefunden')

    updates = {}
    if 'assignee' in a:
        role = (a.get('assignee') or '').strip()
        if role not in _known_roles():
            raise ToolError(f'assignee (Rollen-Key) unbekannt: {role}')
        updates['role'] = role
    if 'status' in a:
        if a['status'] not in config.STATUSES:
            raise ToolError(f'status ungültig — erlaubt: {", ".join(config.STATUSES)}')
        updates['status'] = a['status']
    if 'priority' in a:
        if a['priority'] not in config.PRIORITIES:
            raise ToolError(f'priority ungültig — erlaubt: {", ".join(config.PRIORITIES)}')
        updates['priority'] = a['priority']
    if 'estimated_hours' in a:
        updates['estimated_hours'] = _estimate(a['estimated_hours'])
    if 'waiting_for_customer' in a:
        updates['waiting_for_customer'] = 1 if a['waiting_for_customer'] else 0
    if 'next_step' in a:
        updates['next_step'] = (a.get('next_step') or '').strip()[:50]
    for f in ('due_date', 'followup_date'):
        if f in a:
            updates[f] = _iso_or_empty(a, f)

    if 'change_request' in a:
        if old.get('change_request') and not a['change_request']:
            raise ToolError('Das Kennzeichen „Nachtrag“ lässt sich nur in der App entfernen.')
        updates['change_request'] = 1 if a['change_request'] else 0

    if not updates:
        raise ToolError('Keine setzbaren Felder übergeben')
    if {'change_request', 'estimated_hours'} & set(updates):
        bad = db.change_request_error(
            {**old, **updates}, db.get_task(old['parent_task_id']) if old.get('parent_task_id') else None)
        if bad:
            raise ToolError(bad[1])
    due = updates.get('due_date')
    if due and due != (old.get('due_date') or ''):
        low = db.dependency_violation({**old, **updates}, due)
        if low:
            raise ToolError(f'due_date liegt vor dem Ende des Vorgängers „{low["title"]}“ — '
                            f'frühester Termin: {low["earliest"]}')
    owned = db.series_owned_fields(tid, updates)
    if owned:
        raise ToolError('Wiederkehrende Aufgabe: ' + ', '.join(sorted(owned)) +
                        ' ergibt sich aus den Terminen und ist hier nicht setzbar.')
    new = db.update_task(tid, updates, username=_source())
    routes._log_task_changes(old, new, _source())
    return new


def _t_add_comment(a):
    tid  = (a.get('task_id') or '').strip()
    text = (a.get('text') or '').strip()
    if not tid:
        raise ToolError('task_id erforderlich')
    if not text:
        raise ToolError('text erforderlich')
    if not db.get_task(tid):
        raise ToolError('Aufgabe nicht gefunden')
    comment = db.create_comment(tid, text, username=_source())
    return comment


# ── Zeiten, Auswertungen, Planung ────────────────────────────────────────────

def _iso_or_empty(a, key):
    v = db.iso_day(a.get(key))
    if v is None:
        raise ToolError(f'{key} ungültig — erwartet JJJJ-MM-TT')
    return v


def _t_list_time_entries(a):
    limit = max(1, min(int(a.get('limit') or 100), 500))
    rows = db.query_time_entries(
        task_id=(a.get('task_id') or '').strip(), customer=(a.get('customer') or '').strip(),
        project=(a.get('project') or '').strip(), role=(a.get('assignee') or '').strip(),
        d_from=_iso_or_empty(a, 'from'), d_to=_iso_or_empty(a, 'to'), limit=limit)
    out = [{k: r.get(k) for k in (
        'id', 'task_id', 'task_title', 'task_ticket', 'task_customer', 'task_project',
        'entry_date', 'start_time', 'end_time', 'hours', 'activity_type', 'employee_role',
        'text', 'over_budget_reason', 'review_status')} for r in rows]
    return {'entries': out, 'count': len(out),
            'total_hours': round(sum(float(r.get('hours') or 0) for r in rows), 2)}


def _t_book_time(a):
    tid = (a.get('task_id') or '').strip()
    if not tid:
        raise ToolError('task_id erforderlich')
    task = db.get_task(tid)
    if not task:
        raise ToolError('Aufgabe nicht gefunden')
    role = (a.get('employee') or '').strip()
    if not role:
        raise ToolError('employee (Rollen-Key des Mitarbeiters) erforderlich — siehe list_columns')
    body = {k: a[k] for k in ('entry_date', 'activity_type', 'start_time', 'end_time',
                              'hours', 'text', 'over_budget_reason') if k in a}
    body['employee_role'] = role
    body.setdefault('entry_date', date.today().isoformat())
    body.setdefault('activity_type', db.activity_type_names()[0])
    source = _source()
    try:
        entry = routes._book_time(task, body, source, '',
                                  actor={'username': source, 'employee_role': role})
    except routes.BookingError as e:
        raise ToolError(str(e))
    return entry


def _t_get_soll_ist(a):
    customer = (a.get('customer') or '').strip()
    if not customer:
        raise ToolError('customer erforderlich')
    return routes._build_soll_ist(customer, (a.get('project') or '').strip(),
                                  _iso_or_empty(a, 'from'), _iso_or_empty(a, 'to'), vis=None)


def _t_get_workload(_a):
    """Offene Last je Mitarbeiter: Σ geschätzte Stunden offener Aufgaben vs. Wochenstunden."""
    today = date.today().isoformat()
    emps = db.get_employees()
    load = {}
    for t in db.get_all_tasks():
        if t.get('status') in ('Erledigt', 'Zurückgestellt') or t.get('parent_task_id'):
            continue
        r = load.setdefault(t.get('role') or 'inbox', {'open_tasks': 0, 'open_hours': 0.0, 'overdue': 0})
        r['open_tasks'] += 1
        r['open_hours'] += float(t.get('estimated_hours') or 0)
        if t.get('due_date') and t['due_date'] < today:
            r['overdue'] += 1
    out = []
    for role, v in load.items():
        e = emps.get(role, {})
        wh = float(e.get('weekly_hours') or 0)
        out.append({'role': role, 'name': e.get('name') or role, 'weekly_hours': wh,
                    'open_tasks': v['open_tasks'], 'open_hours': round(v['open_hours'], 2),
                    'overdue': v['overdue'],
                    'weeks_of_work': round(v['open_hours'] / wh, 1) if wh > 0 else None})
    out.sort(key=lambda r: -r['open_hours'])
    return {'as_of': today, 'employees': out}


def _t_list_absences(a):
    frm = _iso_or_empty(a, 'from') or date.today().isoformat()
    to = _iso_or_empty(a, 'to') or (date.today() + timedelta(days=60)).isoformat()
    items = db.get_absences(role=(a.get('assignee') or '').strip(), from_=frm, to=to, limit=500)
    return {'from': frm, 'to': to, 'absences': [
        # ohne Art und Notiz: „krank“ ist eine Gesundheitsangabe und geht keinen KI-Client an
        {k: x.get(k) for k in ('id', 'role', 'start_date', 'end_date', 'start_half',
                               'end_half')} for x in items]}


def _t_get_project_plan(a):
    customer = (a.get('customer') or '').strip()
    project = (a.get('project') or '').strip()
    if not customer:
        raise ToolError('customer erforderlich')
    tasks = db.get_tasks_by_project(customer, project)
    ms = db.get_milestones_by_names(customer, project)
    return {'customer': customer, 'project': project,
            'milestones': [{k: m.get(k) for k in ('id', 'name', 'due_date', 'sort_order', 'description')} for m in ms],
            'tasks': [dict(_task_brief(t), milestone_id=t.get('milestone_id')) for t in tasks]}


def _t_get_task_activity(a):
    tid = (a.get('task_id') or '').strip()
    if not tid or not db.get_task(tid):
        raise ToolError('Aufgabe nicht gefunden')
    return {'activity': db.get_activity(tid, limit=max(1, min(int(a.get('limit') or 30), 200)))}


def _t_list_open_reviews(_a):
    rows = db.list_open_reviews()
    return {'count': len(rows), 'reviews': [{k: r.get(k) for k in (
        'id', 'task_id', 'task_title', 'task_ticket', 'task_customer', 'task_project', 'task_budget',
        'employee_role', 'entry_date', 'hours', 'activity_type', 'text', 'over_budget_reason',
        'review_ai_verdict', 'review_ai_comment')} for r in rows]}


def _t_archive_task(a):
    tid = (a.get('task_id') or '').strip()
    task = db.get_task(tid) if tid else None
    if not task:
        raise ToolError('Aufgabe nicht gefunden')
    if task.get('status') != 'Erledigt':
        raise ToolError('Nur erledigte Aufgaben können archiviert werden')
    db.update_task(tid, {'archived': 1})
    db.log_activity(tid, _source(), 'Aufgabe archiviert (MCP)')
    return {'ok': True, 'task_id': tid}


# ── Tool-Registry (Name → (Handler, Beschreibung, inputSchema)) ──────────────-

def _schema(properties, required=None):
    return {'type': 'object', 'properties': properties,
            'required': required or [], 'additionalProperties': False}


_TOOLS = {
    'list_tasks': (_t_list_tasks,
        'Aufgaben des Boards auflisten (mit Filtern). Liefert eine kompakte Projektion.',
        _schema({
            'status':   {'type': 'string', 'description': 'Statusfilter (siehe get_config.statuses)'},
            'assignee': {'type': 'string', 'description': 'Rollen-Key der Spalte (siehe list_columns)'},
            'customer': {'type': 'string', 'description': 'Kunde (Teilstring)'},
            'project':  {'type': 'string', 'description': 'Projekt (Teilstring)'},
            'query':    {'type': 'string', 'description': 'Freitext in Titel/Ticketnr./Beschreibung'},
            'include_archived': {'type': 'boolean', 'description': 'Archivierte einschließen (Default false)'},
            'limit':    {'type': 'integer', 'description': 'Max. Treffer (Default 50, max 200)'},
        })),
    'get_task': (_t_get_task,
        'Eine Aufgabe mit allen Feldern und Kommentaren holen (task_id ODER ticket_id).',
        _schema({
            'task_id':   {'type': 'string'},
            'ticket_id': {'type': 'string'},
        })),
    'list_columns': (_t_list_columns,
        'Board-Spalten (Rollen-Key + Anzeigename) auflisten.',
        _schema({})),
    'list_customers': (_t_list_customers,
        'Kundenstamm auflisten (inkl. Anschrift, Kontaktdaten, Hauptansprechpartner).',
        _schema({})),
    'list_projects': (_t_list_projects,
        'Projekte eines Kunden auflisten.',
        _schema({'customer': {'type': 'string'}}, ['customer'])),
    'list_task_types': (_t_list_task_types,
        'Gepflegte Aufgabentypen auflisten.',
        _schema({})),
    'get_config': (_t_get_config,
        'Gültige Enum-Werte (Status/Priorität/Rollen/Leistungsarten) und App-Version.',
        _schema({})),
    'create_task': (_t_create_task,
        'Neue Aufgabe anlegen (landet im Eingang, sofern kein assignee gesetzt ist).',
        _schema({
            'title':           {'type': 'string'},
            'description':     {'type': 'string'},
            'customer':        {'type': 'string'},
            'project':         {'type': 'string'},
            'ticket_id':       {'type': 'string'},
            'priority':        {'type': 'string', 'description': 'siehe get_config.priorities'},
            'due_date':        {'type': 'string', 'description': 'JJJJ-MM-TT'},
            'assignee':        {'type': 'string', 'description': 'Rollen-Key (siehe list_columns)'},
            'next_step':       {'type': 'string'},
            'estimated_hours': {'type': 'number', 'description': 'Stunden, 0 bis 1000'},
            'change_request':  {'type': 'boolean', 'description': 'Nachtrag (nicht im ursprünglichen Projekt-Scope); braucht project und estimated_hours'},
        }, ['title'])),
    'update_task': (_t_update_task,
        'Felder einer Aufgabe aktualisieren (Änderungen landen im Aktivitätsprotokoll).',
        _schema({
            'task_id':              {'type': 'string'},
            'status':               {'type': 'string', 'description': 'siehe get_config.statuses'},
            'assignee':             {'type': 'string', 'description': 'Rollen-Key; verschiebt die Spalte'},
            'priority':             {'type': 'string', 'description': 'siehe get_config.priorities'},
            'due_date':             {'type': 'string', 'description': 'JJJJ-MM-TT'},
            'next_step':            {'type': 'string'},
            'waiting_for_customer': {'type': 'boolean'},
            'followup_date':        {'type': 'string', 'description': 'Wiedervorlage JJJJ-MM-TT'},
            'estimated_hours':      {'type': 'number'},
            'change_request':       {'type': 'boolean', 'description': 'Nachtrag setzen (entfernen nur in der App)'},
        }, ['task_id'])),
    'add_comment': (_t_add_comment,
        'Kommentar an einer Aufgabe hinterlegen.',
        _schema({
            'task_id': {'type': 'string'},
            'text':    {'type': 'string'},
        }, ['task_id', 'text'])),
    'list_time_entries': (_t_list_time_entries,
        'Zeiteinträge abfragen (Filter nach Aufgabe, Kunde, Projekt, Mitarbeiter, Zeitraum). Liefert auch die Stundensumme.',
        _schema({
            'task_id':  {'type': 'string', 'description': 'inkl. Zeiten der Unteraufgaben'},
            'customer': {'type': 'string'}, 'project': {'type': 'string'},
            'assignee': {'type': 'string', 'description': 'Rollen-Key des Mitarbeiters'},
            'from':     {'type': 'string', 'description': 'JJJJ-MM-TT (Buchungstag ab)'},
            'to':       {'type': 'string', 'description': 'JJJJ-MM-TT (Buchungstag bis)'},
            'limit':    {'type': 'integer', 'description': 'Default 100, max 500'},
        })),
    'book_time': (_t_book_time,
        'Zeit auf eine Aufgabe buchen. Gibt es ein Zeitbudget und wird es überschritten, ist over_budget_reason Pflicht '
        '(sonst Fehler mit dem Budgetstand); die Überbuchung wird wie in der App vom Projektleiter geprüft.',
        _schema({
            'task_id':        {'type': 'string'},
            'employee':       {'type': 'string', 'description': 'Rollen-Key des Mitarbeiters (siehe list_columns)'},
            'entry_date':     {'type': 'string', 'description': 'JJJJ-MM-TT (Default heute)'},
            'hours':          {'type': 'number', 'description': 'Dauer in Stunden (auf Viertelstunden gerundet) — oder Von/Bis'},
            'start_time':     {'type': 'string', 'description': 'HH:MM'},
            'end_time':       {'type': 'string', 'description': 'HH:MM'},
            'activity_type':  {'type': 'string', 'description': 'siehe get_config.activity_types (Default: die erste)'},
            'text':           {'type': 'string', 'description': 'Leistungstext'},
            'over_budget_reason': {'type': 'string', 'description': 'Pflicht bei Budgetüberschreitung'},
        }, ['task_id', 'employee'])),
    'get_soll_ist': (_t_get_soll_ist,
        'Soll/Ist-Vergleich eines Projekts (Gesamt, je Phase, je Aufgabe), optional auf einen Zeitraum der Buchungstage begrenzt.',
        _schema({
            'customer': {'type': 'string'}, 'project': {'type': 'string'},
            'from': {'type': 'string', 'description': 'JJJJ-MM-TT'},
            'to':   {'type': 'string', 'description': 'JJJJ-MM-TT'},
        }, ['customer'])),
    'get_workload': (_t_get_workload,
        'Auslastung: offene Aufgaben/Stunden und überfällige Aufgaben je Mitarbeiter im Verhältnis zur Wochenarbeitszeit.',
        _schema({})),
    'list_absences': (_t_list_absences,
        'Abwesenheiten im Zeitraum (Default: heute bis +60 Tage).',
        _schema({
            'assignee': {'type': 'string'},
            'from': {'type': 'string', 'description': 'JJJJ-MM-TT'},
            'to':   {'type': 'string', 'description': 'JJJJ-MM-TT'},
        })),
    'get_project_plan': (_t_get_project_plan,
        'Projektplan: Phasen (Meilensteine) und die Aufgaben des Projekts.',
        _schema({'customer': {'type': 'string'}, 'project': {'type': 'string'}}, ['customer'])),
    'get_task_activity': (_t_get_task_activity,
        'Aktivitätsprotokoll einer Aufgabe (neueste zuerst).',
        _schema({'task_id': {'type': 'string'}, 'limit': {'type': 'integer'}}, ['task_id'])),
    'list_open_reviews': (_t_list_open_reviews,
        'Offene Überbuchungs-Freigaben (nur lesen; entschieden wird in der App durch den Projektleiter).',
        _schema({})),
    'archive_task': (_t_archive_task,
        'Eine erledigte Aufgabe archivieren.',
        _schema({'task_id': {'type': 'string'}}, ['task_id'])),
}


# ── JSON-RPC-Dispatcher ──────────────────────────────────────────────────────

def _ok(mid, result):
    return {'jsonrpc': '2.0', 'id': mid, 'result': result}


def _err(mid, code, message):
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': message}}


def _handle(msg):
    """Eine JSON-RPC-Nachricht verarbeiten. Rückgabe: Response-Dict oder None
    (Notification — keine Antwort)."""
    if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0' or 'method' not in msg:
        return _err(msg.get('id') if isinstance(msg, dict) else None,
                    _INVALID_REQUEST, 'Ungültige JSON-RPC-Anfrage')
    mid    = msg.get('id')
    method = msg['method']
    params = msg.get('params') or {}
    is_notification = 'id' not in msg
    if not isinstance(params, dict):
        return None if is_notification else _err(mid, _INVALID_PARAMS, 'params muss ein Objekt sein')

    if method == 'initialize':
        requested = str(params.get('protocolVersion') or '').strip()
        version = requested if requested in _PROTOCOL_SUPPORTED else _PROTOCOL_DEFAULT
        return _ok(mid, {
            'protocolVersion': version,
            'capabilities':    {'tools': {'listChanged': False}},
            'serverInfo':      {'name': _SERVER_NAME, 'version': config.APP_VERSION},
        })

    if method == 'ping':
        return _ok(mid, {})

    if method.startswith('notifications/'):
        return None  # Notifications (initialized, cancelled, …) nie beantworten

    if method == 'tools/list':
        return _ok(mid, {'tools': [
            {'name': name, 'description': desc, 'inputSchema': schema}
            for name, (_fn, desc, schema) in _TOOLS.items()
            if name not in _WRITE_TOOLS or _mcp_write_allowed()
        ]})

    if method == 'tools/call':
        name = params.get('name')
        args = params.get('arguments') or {}
        entry = _TOOLS.get(name)
        if not entry:
            return _err(mid, _INVALID_PARAMS, f'Unbekanntes Tool: {name}')
        if not isinstance(args, dict):
            return _err(mid, _INVALID_PARAMS, 'arguments muss ein Objekt sein')
        if name in _WRITE_TOOLS and not _mcp_write_allowed():
            return _err(mid, _FORBIDDEN, 'Dieser Schlüssel hat nur Leserechte (MCP lesen)')
        try:
            result = entry[0](args)
        except ToolError as e:
            return _err(mid, _INVALID_PARAMS, str(e))
        except Exception as e:  # noqa: BLE001 — nie den Server killen
            print(f'mcp tool {name}: {type(e).__name__}: {e}')
            return _err(mid, _INTERNAL_ERROR, f'{type(e).__name__}: {e}')
        return _ok(mid, {
            'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False, default=str)}],
            'isError': False,
        })

    if is_notification:
        return None
    return _err(mid, _METHOD_NOT_FOUND, f'Unbekannte Methode: {method}')


@mcp_bp.post('/')
@mcp_bp.post('')
def mcp_endpoint():
    # Auth wie api_key_required, aber mit allen MCP-Geltungsbereichen. Der Schlüssel landet
    # in g.mcp_key; _handle prüft je Tool, ob er schreiben darf.
    raw = request.headers.get('X-API-Key', '')
    key = db.find_api_key_by_hash(hashlib.sha256(raw.encode()).hexdigest(), db.MCP_KEY_SCOPES) if raw else None
    if not key:
        return jsonify({'error': 'Ungültiger API-Key'}), 401
    g.mcp_key = key
    body = request.get_json(silent=True)
    if body is None:
        return jsonify(_err(None, _PARSE_ERROR, 'Ungültiges oder fehlendes JSON')), 400

    if isinstance(body, list):
        if not body:
            return jsonify(_err(None, _INVALID_REQUEST, 'Leerer Batch')), 400
        responses = [r for r in (_handle(m) for m in body) if r is not None]
        if not responses:
            return Response('', status=202)
        return jsonify(responses)

    resp = _handle(body)
    if resp is None:
        return Response('', status=202)  # Notification
    return jsonify(resp)


@mcp_bp.get('/')
@mcp_bp.get('')
def mcp_get():
    # Kein Server-initiierter SSE-Stream — laut Streamable-HTTP-Spec zulässig.
    return jsonify(_err(None, _INVALID_REQUEST, 'Nur POST (JSON-RPC) wird unterstützt')), 405
