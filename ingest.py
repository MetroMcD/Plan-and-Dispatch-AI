# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import re
import sqlite3
import threading
from datetime import datetime

from flask import Blueprint, jsonify, request

import ai_classifier
import db
from auth import api_key_required
from config import PRIORITIES

ingest_bp = Blueprint('ingest', __name__, url_prefix='/api/ingest')

_MAX_BATCH = 100
_STATUS_PAGE = 500   # max. Einträge je Statusabruf
_TIME_PAGE   = 5000  # max. Einträge je Zeiterfassungs-Abruf
_TICKET_RE = re.compile(r'^#ID(?:\.\d{3}){3,}#$')
_MAX_TICKET_DIGITS = 30   # längere Ziffernfolgen sind kein Ticket, sondern ein Fehler
_import_lock = threading.Lock()   # Prüfen+Anlegen je Ticket unteilbar (Push/HubSpot parallel)

# ── Externer Vertrag (Push + Statusrückgabe) ─────────────────────────────────
# tools/check_api_doc.py prüft: (a) jedes Feld hier ist in API_INGEST.md
# dokumentiert, (b) jede tasks-Spalte ist entweder über INGEST_FIELDS
# angenommen oder in INGEST_EXCLUDED bewusst ausgeschlossen. Neue Felder der
# Aufgabenmaske können damit nicht mehr stillschweigend an der Schnittstelle
# (und der Doku) vorbeigehen. Bei Änderungen: API_INGEST.md mitpflegen!

# Vom Push-Endpoint (POST /tickets) angenommene Payload-Felder
INGEST_FIELDS = ('ticket_id', 'title', 'description', 'contact',
                 'customer', 'customer_number', 'project', 'priority',
                 'due_date', 'erp_username', 'source_status',
                 'task_type', 'estimated_hours', 'next_step')

# Felder der Statusrückgabe (GET /status) je Ticket
STATUS_FIELDS = ('ticket_id', 'board_status', 'assigned_to', 'next_step',
                 'done', 'updated_at', 'priority', 'due_date',
                 'task_type', 'estimated_hours')

# Stammdaten-Push (POST /customers, POST /contacts). Gleiche Prüfung wie oben:
# jedes Feld muss wörtlich in API_INGEST.md stehen (tools/check_api_doc.py).
ADDRESS_FIELDS = ('external_id', 'label', 'street', 'address2', 'zip', 'city', 'state',
                  'country', 'is_primary')
CUSTOMER_FIELDS = ('customer_number', 'external_id', 'external_source', 'name', 'street',
                   'address2', 'zip', 'city', 'state', 'country', 'phone', 'email',
                   'website', 'addresses')
CONTACT_FIELDS = ('external_id', 'customer_number', 'customer_external_id', 'salutation',
                  'title', 'first_name', 'last_name', 'role_text', 'email', 'phone',
                  'mobile', 'is_primary', 'active', 'address_external_id')

# tasks-Spalten, die bewusst NICHT über die Push-API angenommen werden:
# server-verwaltet (id/Zeitstempel/Herkunft), board-geführt (Spalte, Status,
# Planung) oder KI-intern. `role`/`status`/`source_closed` werden indirekt
# über erp_username bzw. source_status gesteuert.
INGEST_EXCLUDED = ('id', 'created_at', 'updated_at', 'created_by', 'created_via',
                   'archived', 'sort_order', 'parent_task_id', 'role', 'status',
                   'source_closed', 'milestone_id', 'tags',
                   'structured_description', 'ai_reasoning', 'ai_confidence',
                   'participants', 'due_extensions', 'waiting_for_customer',
                   'followup_date', 'manual_planning', 'contact_id',
                   'change_request',   # Neuanforderung (außerhalb des Scopes) stuft das Projektteam ein
                   # Budgetfreigabe entscheidet der Server bzw. ein Berechtigter in der App
                   'budget_released', 'budget_approved_hours', 'budget_project_hours',
                   'budget_release_source', 'budget_released_by',
                   'budget_released_by_id', 'budget_released_at',
                   'paused_status',   # schreibt nur der Projektstatus „Pausiert“
                   'recurring',        # Serien (Termine, Budget) legt nur die App an (series.py)
                   'remaining_hours',  # Restaufwand pflegt der Bearbeiter in der App (Issue #21)
                   # Budgetklärung (Issue #22): Ingest-Aufgaben sind automatisch ad hoc
                   # (db.mark_adhoc nach created_via), Umbuchungen nur in der App
                   'adhoc', 'budget_moved_hours', 'budget_moved_project_hours',
                   # Verknüpfung über IDs (ADR 0001): der Server leitet sie aus customer/project ab
                   'customer_id', 'project_id')


def _ticket_digits(raw):
    """Ziffern der Ticketnummer ohne führende Nullen ('' bei reinen Nullen/ohne Ziffern)."""
    return re.sub(r'\D', '', str(raw or '')).lstrip('0')


def normalize_ticket_id(raw):
    """Python-Port von normalizeTicketId aus static/core.js (identisch halten).
    Bis 9 Stellen: `#ID.000.000.000#`. Längere Nummern (z. B. HubSpot-IDs) werden
    **verlustfrei** in weitere Dreiergruppen gesetzt (`#ID.001.000.000.001#`) — früher
    wurden sie auf die letzten 9 Stellen gekürzt, verschiedene Tickets fielen zusammen.
    Idempotent; führende Nullen zählen nicht (`0000000001` == `1`)."""
    s = str(raw or '').strip()
    if not s:
        return ''
    if s[0].isalpha():   # alphanumerisches Präfix (interner Nummernkreis) → unverändert
        return s
    if not re.sub(r'\D', '', s):
        return s
    d = _ticket_digits(s)
    d = d.zfill(9) if len(d) <= 9 else d.zfill(-(-len(d) // 3) * 3)
    return '#ID.' + '.'.join(d[i:i + 3] for i in range(0, len(d), 3)) + '#'


def _legacy_ticket_id(raw):
    """Nummer so, wie sie vor v2.156 gespeichert wurde (letzte 9 Stellen) — nur, um
    Bestandsaufgaben mit gekürzter Nummer wiederzufinden. '' wenn nicht betroffen."""
    s = str(raw or '').strip()
    if not s or s[0].isalpha() or len(_ticket_digits(s)) <= 9:
        return ''
    d = re.sub(r'\D', '', s).zfill(9)[-9:]
    return f'#ID.{d[0:3]}.{d[3:6]}.{d[6:9]}#'


def find_task_for_ticket(raw, created_via=''):
    """Bekannte Aufgabe zu einer Quell-Ticketnummer. Erst exakt; sonst (nur bei Nummern
    über 9 Stellen) die alte, gekürzte Form — aber nur, wenn diese Aufgabe aus
    demselben Importweg stammt (`created_via`), damit keine fremde Aufgabe mit
    zufällig gleichem Nummernende erwischt wird."""
    task = db.get_task_by_ticket_id(normalize_ticket_id(raw))
    if task or not created_via:
        return task
    legacy = _legacy_ticket_id(raw)
    if legacy:
        cand = db.get_task_by_ticket_id(legacy)
        if cand and cand.get('created_via') == created_via:
            return cand
    return None


def _classify_async(task_ids):
    """AI-Klassifizierung nach der Response — das ERP wartet nie auf das LLM.
    Weist bei aktiver Meilenstein-Automatik im selben Lauf den Meilenstein zu."""
    emps          = db.get_employees()
    assign_ms     = db.get_settings().get('milestone_auto_assign') == '1'
    type_names    = [t['name'] for t in db.get_task_types()]
    for tid in task_ids:
        try:
            task = db.get_task(tid)
            if not task:
                continue
            milestones = []
            if assign_ms and task.get('customer') and task.get('project'):
                milestones = db.get_milestones_by_names(task['customer'], task['project'])
            result = ai_classifier.classify(
                task['title'],
                task.get('description', ''),
                task.get('customer', ''),
                employees=emps,
                milestones=milestones or None,
                task_types=type_names,
            )
            if result.get('prompt_injection'):
                # KI-Wächter: Ticket bleibt unverändert im Eingang, nur der Hinweis
                db.update_task(tid, {'ai_reasoning': result.get('reasoning', '')})
                db.log_activity(tid, 'KI-Wächter',
                                'Mögliche Prompt-Injection erkannt — AI-Verarbeitung blockiert')
                continue
            updates = {
                'priority':               result.get('priority', task.get('priority', 'Mittel')),
                'tags':                   result.get('tags', ''),
                'structured_description': result.get('structured_description', ''),
                'ai_reasoning':           result.get('reasoning', ''),
                'ai_confidence':          float(result.get('confidence', 0.0)),
            }
            # Typ + nächster Schritt nur übernehmen, wenn noch nichts gesetzt ist
            if result.get('task_type') and not task.get('task_type'):
                updates['task_type'] = result['task_type']
            if result.get('next_step') and not task.get('next_step'):
                updates['next_step'] = result['next_step']
            # Aufwandsschätzung nur übernehmen, wenn noch keine gesetzt ist
            if result.get('estimated_hours') and not task.get('estimated_hours'):
                updates['estimated_hours'] = result['estimated_hours']
            if milestones and result.get('milestone_id'):
                valid = {m['id']: m['name'] for m in milestones}
                if result['milestone_id'] in valid:
                    updates['milestone_id'] = result['milestone_id']
                    db.log_activity(tid, 'KI', f"Meilenstein → {valid[result['milestone_id']]}")
            db.update_task(tid, updates, username='KI')
        except Exception as e:
            print(f'ingest classify {tid}: {type(e).__name__}: {e}')


def _assign_milestones_async(task_ids):
    """Nur Meilenstein-Zuordnung (wenn Auto-Klassifizierung aus, Meilenstein-Automatik an)."""
    for tid in task_ids:
        try:
            task = db.get_task(tid)
            if not task or task.get('milestone_id') or not task.get('customer') or not task.get('project'):
                continue
            milestones = db.get_milestones_by_names(task['customer'], task['project'])
            if not milestones:
                continue
            mid, _err = ai_classifier.suggest_milestone(
                task['title'], task.get('description', ''),
                task.get('structured_description', ''), milestones,
            )
            if ai_classifier.is_guard_error(_err):
                db.log_activity(tid, 'KI-Wächter',
                                'Mögliche Prompt-Injection erkannt — AI-Verarbeitung blockiert')
            if mid:
                db.update_task(tid, {'milestone_id': mid})
                name = next((m['name'] for m in milestones if m['id'] == mid), '')
                db.log_activity(tid, 'KI', f'Meilenstein → {name}')
        except Exception as e:
            print(f'ingest milestone {tid}: {type(e).__name__}: {e}')


# Längen-Limits gegen DB-Aufblähung durch fehlerhafte/bösartige Absender
_MAX_TITLE = 300
_MAX_TEXT  = 20000
_MAX_FIELD = 200


def _build_description(t):
    description = str(t.get('description') or '').strip()[:_MAX_TEXT]
    contact     = str(t.get('contact') or '').strip()[:_MAX_FIELD]
    if contact:
        description = f'{description}\n\nAnsprechpartner: {contact}'.strip()
    return description


def _resolve_customer(t):
    """Kunde aus dem Payload bestimmen: customer_number-Mapping auf den Kundenstamm
    hat Vorrang vor dem Namens-Abgleich (match_or_create) über `customer`.
    Ist die Nummer unbekannt, wird der Kunde neu angelegt (bzw. die Nummer am
    Namens-Treffer ergänzt) — beim nächsten Ticket ist er dann eindeutig
    über den Schlüssel identifizierbar."""
    num      = str(t.get('customer_number') or '').strip()
    customer = str(t.get('customer') or '').strip()
    if num:
        cust = db.get_customer_by_number(num)
        if cust:
            return cust['name']
        if customer:
            canonical = db.match_or_create_customers([customer]).get(customer, customer)
            db.attach_customer_number(canonical, num)
            return canonical
        # Nummer ohne Namen: eindeutig identifizierbaren Platzhalter anlegen
        return db.create_customer(f'Kunde {num}', customer_number=num)['name']
    if customer:
        customer = db.match_or_create_customers([customer]).get(customer, customer)
    return customer


def _routes():
    """routes importiert ingest — daher erst zur Laufzeit (gemeinsame Pflicht-Nebenwirkungen,
    Issue #4: routes._log_task_created / _log_task_changes)."""
    import routes
    return routes


def _apply_source_status(task, t, source):
    """source_status open/closed aus dem Quellsystem anwenden (Verhalten per Admin-Setting)."""
    if 'source_status' not in t:
        return
    st = str(t.get('source_status') or '').strip().lower()
    if st == 'closed' and not task.get('source_closed'):
        updates = {'source_closed': 1}
        if db.get_settings().get('ingest_close_behavior') == 'done' and task.get('status') != 'Erledigt':
            updates['status'] = 'Erledigt'
        db.log_activity(task['id'], source, 'Im Quellsystem geschlossen')
        old = db.get_task(task['id'])
        new = db.update_task(task['id'], updates, username=source)
        if old and new:
            _routes()._log_task_changes(old, new, source)   # „Status → Erledigt“ wie im Board
    elif st == 'open' and task.get('source_closed'):
        db.update_task(task['id'], {'source_closed': 0})
        db.log_activity(task['id'], source, 'Im Quellsystem wieder geöffnet')


def _update_from_source(task, t, source):
    """Quellsystem-geführte Felder eines bekannten Tickets aktualisieren (mode=upsert).
    Board-geführte Felder (Spalte, Status, nächster Schritt, …) bleiben unangetastet.
    Aktualisiert werden nur Felder, die im Payload enthalten sind."""
    updates, changed = {}, []

    if 'title' in t and str(t['title']).strip() and str(t['title']).strip() != task['title']:
        updates['title'] = str(t['title']).strip()[:_MAX_TITLE]
        changed.append('Titel')
    if ('description' in t or 'contact' in t):
        desc = _build_description(t)
        if desc != (task.get('description') or ''):
            updates['description'] = desc
            changed.append('Beschreibung')
    if 'customer' in t or 'customer_number' in t:
        customer = _resolve_customer(t)
        if customer and customer != (task.get('customer') or ''):
            updates['customer'] = customer
            changed.append('Kunde')
    # Eine Neuanforderung braucht ihr Projekt — das Quellsystem darf es wechseln, nicht leeren
    if 'project' in t and str(t.get('project') or '').strip() != (task.get('project') or '') \
            and (str(t.get('project') or '').strip() or not task.get('change_request')):
        updates['project'] = str(t.get('project') or '').strip()[:_MAX_FIELD]
        changed.append('Projekt')
    if 'priority' in t and str(t.get('priority') or '').strip() in PRIORITIES \
            and t['priority'] != task.get('priority'):
        updates['priority'] = str(t['priority']).strip()
        changed.append('Priorität')
    due = db.iso_day(t.get('due_date'))
    if due is None:   # unlesbar: Frist unverändert lassen (Warnung meldet import_tickets)
        due = task.get('due_date') or ''
    # Verkettung: nie vor dem Vorgänger. Schon hier angehoben, sonst schriebe jeder Abgleich neu.
    low = db.dependency_violation(task, due) if due and due != (task.get('due_date') or '') else None
    if low:
        due = low['earliest']
    if 'due_date' in t and due != (task.get('due_date') or ''):
        updates['due_date'] = due
        changed.append('Fällig bis')

    if updates:
        new = db.update_task(task['id'], updates, username=source)
        # Felder ohne eigenen Protokolleintrag (Titel, Beschreibung, Kunde, Projekt) als
        # Sammelzeile; Priorität/Frist protokolliert _log_task_changes wie jeder Weg (Issue #4).
        rest = [c for c in changed if c not in ('Priorität', 'Fällig bis')]
        if rest:
            db.log_activity(task['id'], source, f'Update aus Quellsystem: {", ".join(rest)}')
        if new:
            _routes()._log_task_changes(task, new, source)
    _apply_source_status(db.get_task(task['id']), t, source)
    return bool(changed)


def import_tickets(tickets, source='ERP-Schnittstelle', allow_updates=False, created_via='erp'):
    """Gemeinsamer Import-Kern für die Push-API und Pull-Konnektoren (HubSpot).
    Nimmt eine Liste Ticket-Dicts, liefert das Ergebnis-Dict (created/duplicates/…).
    Mit allow_updates=True werden bekannte Tickets aktualisiert statt übersprungen."""
    created, duplicates, updated, errors, assignments, warnings = [], [], [], [], [], []
    seen_in_batch = set()
    # Gepflegte Aufgabentypen einmal je Batch laden (case-insensitiver Abgleich)
    type_by_lower = {tt['name'].lower(): tt['name'] for tt in db.get_task_types()}

    for i, t in enumerate(tickets):
        if not isinstance(t, dict):
            errors.append({'index': i, 'error': 'Ticket muss ein JSON-Objekt sein'})
            continue
        title     = str(t.get('title') or '').strip()[:_MAX_TITLE]
        raw_id    = t.get('ticket_id')
        if not str(raw_id or '').strip()[:1].isalpha() \
                and len(_ticket_digits(raw_id)) > _MAX_TICKET_DIGITS:
            errors.append({'index': i, 'error': f'ticket_id ungültig (mehr als {_MAX_TICKET_DIGITS} Ziffern)'})
            continue
        ticket_id = normalize_ticket_id(raw_id)
        if not ticket_id:
            errors.append({'index': i, 'error': 'ticket_id fehlt'})
            continue
        if not title:
            errors.append({'index': i, 'error': 'title fehlt'})
            continue
        if ticket_id in seen_in_batch:
            duplicates.append(ticket_id)
            continue
        if db.iso_day(t.get('due_date')) is None:
            warnings.append({'index': i, 'ticket_id': ticket_id, 'field': 'due_date',
                             'warning': 'due_date ist kein Datum (YYYY-MM-DD) und wurde nicht übernommen'})
        # Prüfen + Anlegen unteilbar: zwei gleichzeitige Pushs/Polls derselben Nummer
        # (Wiederholung, HubSpot-Lauf neben ERP-Push) legen sonst beide an.
        with _import_lock:
            existing = find_task_for_ticket(raw_id, created_via)
            if existing:
                if allow_updates:
                    _update_from_source(existing, t, source)
                    updated.append(ticket_id)
                else:
                    duplicates.append(ticket_id)
                seen_in_batch.add(ticket_id)
                continue
            seen_in_batch.add(ticket_id)

            priority = str(t.get('priority') or '').strip()
            if priority not in PRIORITIES:
                priority = 'Mittel'

            description = _build_description(t)

            customer = _resolve_customer(t)

            # Ist im ERP/CRM schon ein Bearbeiter geplant? → direkt dessen Spalte statt Eingang
            role         = 'inbox'
            erp_username = str(t.get('erp_username') or '').strip()
            if erp_username:
                emp = db.get_employee_by_erp_username(erp_username)
                if emp:
                    role = emp['role']
                assignments.append({
                    'ticket_id':    ticket_id,
                    'erp_username': erp_username,
                    'matched':      bool(emp),
                    'role':         role,
                })

            # Optionale Planungsfelder (nur bei Neuanlage; die KI-Klassifizierung
            # überschreibt bereits gefüllte Werte nicht)
            task_type = type_by_lower.get(str(t.get('task_type') or '').strip().lower(), '')
            # Unlesbar, negativ oder über 1000 h ⇒ keine Schätzung (Ticket kommt trotzdem an)
            est_hours = db.clean_estimate(t.get('estimated_hours'))[0]
            next_step = str(t.get('next_step') or '').strip()[:50]

            fields = {
                'title':       title,
                'description': description,
                'customer':    customer,
                'project':     str(t.get('project') or '').strip()[:_MAX_FIELD],
                'ticket_id':   ticket_id,
                'priority':    priority,
                'due_date':    db.iso_day(t.get('due_date')) or '',
                'status':      'Neu',
                'role':        role,
                'task_type':   task_type,
                'estimated_hours': est_hours,
                'next_step':   next_step,
                'created_by':  source,
                'created_via': created_via,
            }
            try:
                task = db.create_task(fields)
            except sqlite3.IntegrityError:
                # Ein zweiter Prozess hat dieselbe Nummer zwischen Prüfen und Anlegen
                # angelegt (Issue #7): die Datenbank lässt nur eine Aufgabe zu. Dann
                # gilt das Ticket als bekannt — mit derselben Antwort wie oben.
                existing = find_task_for_ticket(raw_id, created_via)
                if existing and allow_updates:
                    _update_from_source(existing, t, source)
                    updated.append(ticket_id)
                else:
                    duplicates.append(ticket_id)
                assignments[:] = [a for a in assignments if a['ticket_id'] != ticket_id]
                continue
        created.append(task)
        _routes()._log_task_created(task, source, 'Aufgabe erstellt')   # Issue #4
        _apply_source_status(task, t, source)

    if created:
        s   = db.get_settings()
        ids = [t['id'] for t in created]
        if s.get('ingest_auto_classify') == '1':
            # Klassifizierung übernimmt die Meilenstein-Zuordnung gleich mit
            threading.Thread(target=_classify_async, args=(ids,), daemon=True).start()
        elif s.get('milestone_auto_assign') == '1':
            threading.Thread(target=_assign_milestones_async, args=(ids,), daemon=True).start()

    return {
        'created':     len(created),
        'ids':         [t['id'] for t in created],
        'duplicates':  duplicates,
        'updated':     updated,
        'errors':      errors,
        'warnings':    warnings,
        'assignments': assignments,
    }


@ingest_bp.post('/tickets')
@api_key_required
def ingest_tickets():
    settings = db.get_settings()
    if settings.get('ingest_enabled', '1') != '1':
        return jsonify({'error': 'Push-Schnittstelle ist deaktiviert (Admin-Bereich → Schnittstellen)'}), 403

    body = request.get_json(silent=True)
    if body is None:
        return jsonify({'error': 'Ungültiges oder fehlendes JSON'}), 400

    mode = ''
    if isinstance(body, dict):
        mode = str(body.get('mode') or '').strip().lower()
    mode = mode or request.args.get('mode', '').strip().lower()
    if mode and mode != 'upsert':
        return jsonify({'error': f'Unbekannter mode: {mode}'}), 400
    if mode == 'upsert' and settings.get('ingest_updates_enabled') != '1':
        return jsonify({'error': 'Updates (upsert) sind deaktiviert (Admin-Bereich → Schnittstellen)'}), 403

    tickets = body.get('tickets') if isinstance(body, dict) and 'tickets' in body else [body]
    if not isinstance(tickets, list):
        return jsonify({'error': '"tickets" muss eine Liste sein'}), 400
    if len(tickets) > _MAX_BATCH:
        return jsonify({'error': f'Maximal {_MAX_BATCH} Tickets pro Request'}), 400

    result = import_tickets(tickets, allow_updates=(mode == 'upsert'))
    return jsonify(result), 201 if result['created'] else 200


# ── Stammdaten: Kunden & Ansprechpartner ─────────────────────────────────────
# Feld-Hoheit: Einträge MIT external_id (Adressen, Ansprechpartner) führt das
# Quellsystem — sie werden bei jedem Push überschrieben. Manuell im Board
# angelegte Einträge (ohne external_id), Notizen, Farbe und Mail-Domains eines
# Kunden fasst die Schnittstelle nie an. Gelöscht wird über die Schnittstelle nie.

_MAX_ADDRESSES = 50
_CUSTOMER_TEXT = ('street', 'address2', 'zip', 'city', 'state', 'country',
                   'phone', 'email', 'website')
_ADDRESS_TEXT = ('label', 'street', 'address2', 'zip', 'city', 'state', 'country',
                  'is_primary')
_CONTACT_TEXT = ('salutation', 'title', 'first_name', 'last_name', 'role_text',
                 'email', 'phone', 'mobile', 'is_primary', 'active')


def _batch_items(body, key):
    items = body.get(key) if isinstance(body, dict) and key in body else [body]
    if not isinstance(items, list):
        return None, (jsonify({'error': f'"{key}" muss eine Liste sein'}), 400)
    if len(items) > _MAX_BATCH:
        return None, (jsonify({'error': f'Maximal {_MAX_BATCH} Einträge pro Request'}), 400)
    return items, None


def _changed(current, values):
    """Nur Felder, die sich wirklich unterscheiden — so bleibt updated_at ehrlich und
    ein wiederholter Push zählt nicht als Änderung."""
    out = {}
    for k, v in values.items():
        old = current.get(k)
        if k in ('is_primary', 'active'):
            if int(old or 0) != int(v or 0):
                out[k] = v
        elif (old or '') != v:
            out[k] = v
    return out


def _sync_addresses(cid, addresses, stats):
    """Eingebettete Adressen abgleichen; liefert Fehlertexte (gültige Einträge sind dann
    trotzdem geschrieben)."""
    errs = []
    if not isinstance(addresses, list):
        return ['addresses muss eine Liste sein']
    if len(addresses) > _MAX_ADDRESSES:
        return [f'Maximal {_MAX_ADDRESSES} Adressen je Kunde']
    for i, a in enumerate(addresses):
        if not isinstance(a, dict):
            errs.append(f'addresses[{i}] muss ein JSON-Objekt sein')
            continue
        ext = str(a.get('external_id') or '').strip()[:_MAX_FIELD]
        if not ext:
            errs.append(f'addresses[{i}]: external_id fehlt')
            continue
        values = db._clean_book_values(a, _ADDRESS_TEXT)
        cur = db.get_address_by_external_id(cid, ext)
        if cur:
            diff = _changed(cur, values)
            if diff:
                db.update_customer_address(cur['id'], diff)
                stats['updated'] += 1
        else:
            db.create_customer_address(cid, {**values, 'external_id': ext})
            stats['created'] += 1
    return errs


def import_customers(items):
    created = updated = 0
    ids, errors = [], []
    addr = {'created': 0, 'updated': 0}
    for idx, c in enumerate(items):
        if not isinstance(c, dict):
            errors.append({'index': idx, 'error': 'Kunde muss ein JSON-Objekt sein'})
            continue
        num = str(c.get('customer_number') or '').strip()[:_MAX_FIELD]
        ext = str(c.get('external_id') or '').strip()[:_MAX_FIELD]
        src = str(c.get('external_source') or '').strip()[:_MAX_FIELD]
        if not num and not ext:
            errors.append({'index': idx, 'error': 'customer_number oder external_id fehlt'})
            continue
        name = str(c.get('name') or '').strip()[:_MAX_FIELD] if 'name' in c else None
        values = db._clean_book_values(c, _CUSTOMER_TEXT)
        by_name = {x['name'].lower(): x for x in db.get_customers()}
        cur = db.get_customer_by_number(num) if num else None
        if not cur and ext:
            cur = db.get_customer_by_external_id(ext)
        try:
            if cur:
                if name and name != cur['name']:
                    other = by_name.get(name.lower())
                    if other and other['id'] != cur['id']:
                        raise ValueError('name gehört bereits einem anderen Kunden')
                    values['name'] = name
                diff = _changed(cur, values)
                if diff:
                    db.update_customer(cur['id'], diff)
                    updated += 1
                cid = cur['id']
            else:
                if not name:
                    raise ValueError('name fehlt (nötig, solange der Kunde noch unbekannt ist)')
                same = by_name.get(name.lower())
                if same:
                    if num:
                        if (same.get('customer_number') or '').strip():
                            raise ValueError('name gehört bereits einem Kunden mit anderer Kundennummer')
                        db.attach_customer_number(same['name'], num)
                    else:
                        if (same.get('external_id') or '').strip():
                            raise ValueError('name gehört bereits einem Kunden mit anderer externer Referenz')
                        db.attach_customer_external_id(same['name'], ext, src)
                    db.update_customer(same['id'], values)
                    cid, updated = same['id'], updated + 1
                else:
                    extra = {'customer_number': num} if num else {'external_id': ext, 'external_source': src}
                    cid = db.create_customer(name, **extra, **values)['id']
                    created += 1
        except ValueError as e:
            errors.append({'index': idx, 'error': str(e)})
            continue
        ids.append(cid)
        if 'addresses' in c:
            for msg in _sync_addresses(cid, c['addresses'], addr):
                errors.append({'index': idx, 'error': msg})
    return {'created': created, 'updated': updated, 'ids': ids,
            'addresses': addr, 'errors': errors}


def import_contacts(items):
    created = updated = 0
    ids, errors = [], []
    for idx, c in enumerate(items):
        if not isinstance(c, dict):
            errors.append({'index': idx, 'error': 'Ansprechpartner muss ein JSON-Objekt sein'})
            continue
        ext = str(c.get('external_id') or '').strip()[:_MAX_FIELD]
        if not ext:
            errors.append({'index': idx, 'error': 'external_id fehlt'})
            continue
        num = str(c.get('customer_number') or '').strip()
        cust_ext = str(c.get('customer_external_id') or '').strip()
        cur = db.get_contact_by_external_id(ext)
        cust = None
        if num:
            cust = db.get_customer_by_number(num)
            if not cust:
                errors.append({'index': idx, 'error': f'Kundennummer unbekannt: {num} (zuerst /customers senden)'})
                continue
        elif cust_ext:
            cust = db.get_customer_by_external_id(cust_ext)
            if not cust:
                errors.append({'index': idx, 'error': f'customer_external_id unbekannt: {cust_ext} (zuerst /customers senden)'})
                continue
        elif not cur:
            errors.append({'index': idx, 'error': 'customer_number oder customer_external_id fehlt (nötig bei Neuanlage)'})
            continue
        cid = cust['id'] if cust else cur['customer_id']
        values = db._clean_book_values(c, _CONTACT_TEXT)
        if 'address_external_id' in c:
            aext = str(c.get('address_external_id') or '').strip()
            if aext:
                addr = db.get_address_by_external_id(cid, aext)
                if not addr:
                    errors.append({'index': idx, 'error': f'address_external_id unbekannt: {aext}'})
                    continue
                values['address_id'] = addr['id']
            else:
                values['address_id'] = ''
        if not cur and not (values.get('first_name') or values.get('last_name')):
            errors.append({'index': idx, 'error': 'first_name oder last_name fehlt'})
            continue
        try:
            if cur:
                moved = bool(cust) and cust['id'] != cur['customer_id']
                if moved:
                    db.move_contact(cur['id'], cust['id'])
                diff = _changed(db.get_contact(cur['id']), values)
                if diff:
                    db.update_contact(cur['id'], diff)
                if moved or diff:
                    updated += 1
                ids.append(cur['id'])
            else:
                ids.append(db.create_contact(cid, {**values, 'external_id': ext})['id'])
                created += 1
        except sqlite3.IntegrityError:
            errors.append({'index': idx, 'error': 'external_id bereits vergeben'})
    return {'created': created, 'updated': updated, 'ids': ids, 'errors': errors}


def _master_data_endpoint(key, handler):
    if db.get_settings().get('ingest_enabled', '1') != '1':
        return jsonify({'error': 'Push-Schnittstelle ist deaktiviert (Admin-Bereich → Schnittstellen)'}), 403
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({'error': 'Ungültiges oder fehlendes JSON'}), 400
    items, err = _batch_items(body, key)
    if err:
        return err
    result = handler(items)
    return jsonify(result), 201 if result['created'] else 200


@ingest_bp.post('/customers')
@api_key_required
def ingest_customers():
    return _master_data_endpoint('customers', import_customers)


@ingest_bp.post('/contacts')
@api_key_required
def ingest_contacts():
    return _master_data_endpoint('contacts', import_contacts)


def _int_arg(name, default, lo, hi):
    """Ganzzahliger Query-Parameter, auf [lo, hi] geklemmt; Unlesbares → default."""
    try:
        v = int(request.args.get(name, '').strip() or default)
    except ValueError:
        return default
    return max(lo, min(hi, v))


@ingest_bp.get('/status')
@api_key_required
def ingest_status():
    """Statusrückgabe an das Quellsystem: alle seit `since`/`cursor` geänderten Tickets.
    Stabiler Cursor `<updated_at>|<id>` (Reihenfolge `(updated_at, id)`): `has_more`
    zeigt eine weitere Seite an, `next_cursor` setzt sie fort — auch bei mehr als
    `limit` Tickets mit identischem Zeitstempel. `since` allein bleibt der Altvertrag
    (`updated_at > since`)."""
    if db.get_settings().get('ingest_status_enabled') != '1':
        return jsonify({'error': 'Statusrückgabe ist deaktiviert (Admin-Bereich → Schnittstellen)'}), 403

    limit  = _int_arg('limit', _STATUS_PAGE, 1, _STATUS_PAGE)
    cursor = request.args.get('cursor', '').strip()
    since, after_id = request.args.get('since', '').strip() or '1970-01-01T00:00:00', None
    if cursor:
        since, sep, after_id = cursor.partition('|')
        if not sep or not since or not after_id:
            return jsonify({'error': 'Ungültiger cursor (erwartet: <updated_at>|<id>)'}), 400

    # server_time VOR der Abfrage: eine Änderung, die während der Abfrage eintrifft,
    # liegt damit sicher hinter dem Stand und geht beim nächsten Abruf nicht verloren.
    server_time = datetime.now().isoformat()
    emps  = db.get_employees()
    rows  = db.get_tasks_updated_since(since, limit + 1, after_id=after_id)
    has_more = len(rows) > limit
    rows = rows[:limit]
    changes = []
    for t in rows:
        emp = emps.get(t['role'], {})
        changes.append({
            'ticket_id':    t['ticket_id'],
            'board_status': t['status'],
            'assigned_to':  None if t['role'] == 'inbox' else {
                'name':         emp.get('name', ''),
                'erp_username': emp.get('erp_username', ''),
            },
            'next_step':    t.get('next_step', ''),
            'done':         t['status'] == 'Erledigt',
            'updated_at':   t['updated_at'],
            'priority':     t.get('priority', ''),
            'due_date':     t.get('due_date', ''),
            'task_type':    t.get('task_type', ''),
            'estimated_hours': t.get('estimated_hours', 0) or 0,
        })
    if rows:
        next_cursor = f"{rows[-1]['updated_at']}|{rows[-1]['id']}"
    else:
        next_cursor = cursor or None   # nichts Neues: Cursor bleibt, wo er ist
    return jsonify({'changes': changes, 'has_more': has_more, 'next_cursor': next_cursor,
                    'server_time': server_time})


@ingest_bp.get('/time-entries')
@api_key_required
def ingest_time_entries():
    """Zeiterfassung an Drittsysteme (z. B. Abrechnung im ERP) ausliefern.
    Filter: since/until (entry_date, JJJJ-MM-TT), employee (Rollen-Key).
    Liefert je Eintrag den Ticket-Kontext (ticket_id, Titel, Kunde, Projekt) mit.
    Paginiert (Keyset): `limit` (max 5000), `cursor`; `has_more`/`truncated` kennzeichnen
    eine weitere Seite, `total` ist die Gesamtzahl zum Filter."""
    emps = db.get_employees()
    since    = request.args.get('since', '').strip()
    until    = request.args.get('until', '').strip()
    employee = request.args.get('employee', '').strip()
    limit    = _int_arg('limit', _TIME_PAGE, 1, _TIME_PAGE)
    cursor   = request.args.get('cursor', '').strip()
    key = None
    if cursor:
        parts = cursor.split('|')
        if len(parts) != 3 or not parts[0] or not parts[2]:
            return jsonify({'error': 'Ungültiger cursor (erwartet: <entry_date>|<created_at>|<id>)'}), 400
        key = tuple(parts)

    server_time = datetime.now().isoformat()
    entries  = db.get_all_time_entries(since=since, until=until, employee_role=employee,
                                       limit=limit + 1, cursor=key)
    has_more = len(entries) > limit
    entries  = entries[:limit]
    for e in entries:
        emp = emps.get(e.get('employee_role'), {})
        e['employee_name'] = emp.get('name', '')
        e['erp_username']  = emp.get('erp_username', '')
    next_cursor = None
    if has_more and entries:
        last = entries[-1]
        next_cursor = f"{last.get('entry_date') or ''}|{last.get('created_at') or ''}|{last['id']}"
    return jsonify({'entries': entries, 'count': len(entries),
                    'total': db.count_time_entries(since, until, employee),
                    'has_more': has_more, 'truncated': has_more,
                    'next_cursor': next_cursor, 'server_time': server_time})
