# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""HubSpot-Pull-Konnektor.

Holt neue Tickets zyklisch über die HubSpot-CRM-API (Private-App-Token — keine
Marketplace-App nötig) und legt sie über den gemeinsamen Ingest-Kern als Aufgaben an.
Konfiguration liegt in der settings-Tabelle (Admin-Bereich → HubSpot):

  hubspot_enabled        '0' | '1'
  hubspot_token          Private-App-Access-Token (pat-…)
  hubspot_poll_interval  Sekunden zwischen zwei Abfragen (Default 300)
  hubspot_last_sync      ISO-Timestamp der letzten erfolgreichen Synchronisation
  hubspot_updates_enabled        '0' | '1' — Änderungen bekannter Tickets nachziehen
  hubspot_last_modified_sync     Wasserzeichen des Update-Laufs (hs_lastmodifieddate)
  hubspot_customers_enabled      '0' | '1' — Firmen→customers, Kontakte→contacts abgleichen
  hubspot_customers_last_sync    Wasserzeichen des Firmen-/Kontakt-Sync-Laufs (hs_lastmodifieddate)

Update-Sync (Feld-Hoheit wie bei der Push-API mit mode=upsert): HubSpot führt Titel,
Beschreibung, Priorität, Firma → Kunde und den Geschlossen-Status; Spalte (Owner),
Status, nächster Schritt, Frist usw. bleiben im Board. Es werden ausschließlich Tickets
aktualisiert, die lokal schon existieren — nie neu angelegt.

Firmen-/Kontakt-Sync (seit v2.153, eigener Schalter, unabhängig vom Ticket-Sync):
holt HubSpot-Companies + ihre assoziierten Contacts und reicht sie unverändert an
ingest.import_customers/import_contacts weiter — dieselbe Feld-Hoheit-Maschinerie
wie die ERP-Push-API, nur mit external_id='hubspot:<id>' statt customer_number als
Schlüssel. Erstlauf holt bewusst den VOLLEN Bestand (nicht nur 24h wie der
Ticket-Sync — ein Kundenstamm-Erstabgleich soll vollständig sein, und ein Wiederholen
ist durch die Diff-Logik ohnehin idempotent); Ausschalten löscht das Wasserzeichen
NICHT (anders als beim Ticket-Update-Sync — reines Stammdaten-Lesen ist nie
destruktiv, Fortsetzen ab dem alten Stand spart einen kompletten Neu-Scan).
Benötigt den zusätzlichen Scope crm.objects.contacts.read.

Vollständigkeit (nie unbemerkt unvollständig): jede Suche ist je Lauf gedeckelt
(Tickets 1000, Firmen 500). Ist der Deckel erreicht, rückt das Wasserzeichen NUR bis
knapp vor das letzte verarbeitete Objekt vor (1 ms Überlappung, der Import ist durch
Dedupe/Diff idempotent) — der Rest wird im nächsten Lauf geholt. Teilfehler (Kontakt-
Abruf, Firmen-Lookup, Update-Suche) halten das jeweilige Wasserzeichen an bzw. werden
gezählt. Das Ergebnis jedes Laufs liegt in `hubspot_last_result` (JSON; Admin →
Schnittstellen zeigt Warnungen). HTTP 429/5xx werden begrenzt wiederholt (`_http`).
"""

import json
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

import db

BASE = 'https://api.hubapi.com'

# HubSpot hs_ticket_priority → Dispatcher-Priorität
_PRIO_MAP = {'LOW': 'Niedrig', 'MEDIUM': 'Mittel', 'HIGH': 'Hoch', 'URGENT': 'Kritisch'}

_TICKET_PROPS = ['subject', 'content', 'hs_ticket_priority', 'hubspot_owner_id', 'createdate',
                 'hs_lastmodifieddate', 'hs_is_closed', 'closed_date']
_MAX_UPDATE_BATCH = 1000

# Firmen-/Kontakt-Sync: Standard-HubSpot-Properties, keine Custom-Properties nötig.
# Companies haben keine Standard-E-Mail-Eigenschaft — email bleibt für HubSpot-
# Kunden deshalb bewusst unbefüllt/manuell.
_COMPANY_PROPS = ['name', 'address', 'address2', 'city', 'state', 'zip', 'country',
                  'phone', 'website', 'hs_lastmodifieddate']
_CONTACT_PROPS = ['firstname', 'lastname', 'email', 'phone', 'mobilephone', 'jobtitle',
                  'hs_lastmodifieddate']
_MAX_CUSTOMER_BATCH = 500
_ASSOC_CHUNK = 100   # HubSpot batch/read-Limit für Associations + Contacts

_sync_lock = threading.Lock()

_HTTP_TRIES = 3
_RETRY_STATUS = (429, 502, 503, 504)


def _http(method, url, token, **kw):
    """requests-Aufruf mit begrenzter Wiederholung bei Drosselung (429) und
    vorübergehenden Serverfehlern; wirft nach dem letzten Versuch wie raise_for_status."""
    kw.setdefault('timeout', 30)
    for attempt in range(_HTTP_TRIES):
        r = requests.request(method, url, headers=_headers(token), **kw)
        if r.status_code in _RETRY_STATUS and attempt < _HTTP_TRIES - 1:
            try:
                wait = float(r.headers.get('Retry-After', ''))
            except ValueError:
                wait = 2.0 * (attempt + 1)
            time.sleep(min(max(wait, 1.0), 30.0))
            continue
        r.raise_for_status()
        return r


def _next_mark(items, prop, since, started, capped):
    """Neues Wasserzeichen (ISO, UTC). Normal `started`. Bei erreichtem Deckel nur bis
    knapp vor das letzte verarbeitete Objekt (1 ms Überlappung, damit Objekte mit
    identischem Zeitstempel hinter dem Deckel nicht verloren gehen) — und mindestens
    1 ms hinter dem bisherigen Stand, damit der Lauf immer vorankommt."""
    if not capped or not items:
        return started.isoformat()
    last = _ms_to_iso((items[-1].get('properties') or {}).get(prop))
    if not last:
        return since.isoformat() if since else started.isoformat()
    mark = datetime.fromisoformat(last) - timedelta(milliseconds=1)
    if since and mark <= since:
        mark = since + timedelta(milliseconds=1)
    return mark.isoformat()


def _dt(iso):
    """ISO-Wasserzeichen → timezone-aware datetime (ältere Werte ohne Zone gelten als UTC)."""
    if not iso:
        return None
    d = datetime.fromisoformat(iso)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _cfg():
    s = db.get_settings()
    return {
        'enabled':   s.get('hubspot_enabled', '0') == '1',
        'token':     db.secret_value(s.get('hubspot_token')),
        'interval':  max(60, int(s.get('hubspot_poll_interval', '300') or 300)),
        'last_sync': s.get('hubspot_last_sync', ''),
        'updates':   s.get('hubspot_updates_enabled', '0') == '1',
        'last_mod':  s.get('hubspot_last_modified_sync', ''),
    }


def _cfg_customers():
    s = db.get_settings()
    return {
        'enabled':   s.get('hubspot_customers_enabled', '0') == '1',
        'last_sync': s.get('hubspot_customers_last_sync', ''),
    }


def _headers(token):
    return {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}


def _error_text(e):
    if isinstance(e, requests.exceptions.HTTPError) and e.response is not None:
        if e.response.status_code == 401:
            return 'HubSpot: Token ungültig oder abgelaufen (401).'
        if e.response.status_code == 403:
            return ('HubSpot: Token hat nicht die nötigen Scopes (403) — crm.objects.tickets.read, '
                   'crm.objects.companies.read, crm.objects.owners.read, crm.objects.contacts.read.')
        return f'HubSpot HTTP-Fehler: {e.response.status_code} {e.response.text[:200]}'
    if isinstance(e, requests.exceptions.ConnectionError):
        return 'HubSpot nicht erreichbar — Internetverbindung des Servers prüfen.'
    return f'HubSpot-Fehler ({type(e).__name__}): {e}'


def test_connection():
    """Für den Admin-Bereich: prüft Token + Scopes. Returns {ok, portal, error}."""
    token = _cfg()['token']
    if not token:
        return {'ok': False, 'error': 'Kein Token hinterlegt.'}
    try:
        r = requests.get(f'{BASE}/account-info/v3/details', headers=_headers(token), timeout=15)
        r.raise_for_status()
        info = r.json()
        r2 = requests.get(f'{BASE}/crm/v3/owners/', params={'limit': 1}, headers=_headers(token), timeout=15)
        r2.raise_for_status()
        return {'ok': True, 'portal': str(info.get('portalId', '')), 'error': ''}
    except Exception as e:
        return {'ok': False, 'error': _error_text(e)}


def _get_owners(token):
    """ownerId → Owner-Dict (id, email, firstName, lastName), paginiert."""
    owners, after = {}, None
    while True:
        params = {'limit': 100}
        if after:
            params['after'] = after
        r = _http('GET', f'{BASE}/crm/v3/owners/', token, params=params)
        data = r.json()
        for o in data.get('results', []):
            owners[str(o.get('id'))] = o
        after = (data.get('paging') or {}).get('next', {}).get('after')
        if not after:
            return owners


def _search_tickets(token, since_ms, prop='createdate'):
    """Alle Tickets mit `prop` > since_ms, älteste zuerst (paginiert, max 1000/Sync).
    prop = 'createdate' (Neuanlage) oder 'hs_lastmodifieddate' (Update-Lauf)."""
    results, after = [], None
    while len(results) < _MAX_UPDATE_BATCH:
        body = {
            'filterGroups': [{'filters': [
                {'propertyName': prop, 'operator': 'GT', 'value': str(since_ms)},
            ]}],
            'sorts': [{'propertyName': prop, 'direction': 'ASCENDING'}],
            'properties': _TICKET_PROPS,
            'limit': 100,
        }
        if after:
            body['after'] = after
        r = _http('POST', f'{BASE}/crm/v3/objects/tickets/search', token, json=body)
        data = r.json()
        results.extend(data.get('results', []))
        after = (data.get('paging') or {}).get('next', {}).get('after')
        if not after:
            break
    return results


def _chunks(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def _search_companies(token, since_ms):
    """Firmen mit hs_lastmodifieddate > since_ms, älteste zuerst (paginiert, wie
    _search_tickets — kein Deckel-Abschneiden innerhalb der letzten Seite, nur die
    Schleife stoppt ab _MAX_CUSTOMER_BATCH)."""
    results, after = [], None
    while len(results) < _MAX_CUSTOMER_BATCH:
        body = {
            'filterGroups': [{'filters': [
                {'propertyName': 'hs_lastmodifieddate', 'operator': 'GT', 'value': str(since_ms)},
            ]}],
            'sorts': [{'propertyName': 'hs_lastmodifieddate', 'direction': 'ASCENDING'}],
            'properties': _COMPANY_PROPS,
            'limit': 100,
        }
        if after:
            body['after'] = after
        r = _http('POST', f'{BASE}/crm/v3/objects/companies/search', token, json=body)
        data = r.json()
        results.extend(data.get('results', []))
        after = (data.get('paging') or {}).get('next', {}).get('after')
        if not after:
            break
    return results


def _company_contact_ids(token, company_ids):
    """Firmen-ID → Liste zugehöriger Kontakt-IDs, gebündelt über die Associations-v4-
    Batch-API statt eines Aufrufs je Firma (gleicher Einmal-statt-N+1-Gedanke wie
    _get_owners)."""
    out = {}
    for chunk in _chunks(list(company_ids), _ASSOC_CHUNK):
        body = {'inputs': [{'id': cid} for cid in chunk]}
        r = _http('POST', f'{BASE}/crm/v4/associations/companies/contacts/batch/read',
                  token, json=body)
        for res in r.json().get('results', []):
            from_id = str((res.get('from') or {}).get('id', ''))
            ids = [str(x.get('toObjectId')) for x in res.get('to', []) if x.get('toObjectId')]
            if from_id and ids:
                out[from_id] = ids
    return out


def _batch_contacts(token, contact_ids):
    """Kontakt-ID → Properties-Dict, gebündelt über die Contacts-Batch-API."""
    out = {}
    for chunk in _chunks(list(dict.fromkeys(contact_ids)), _ASSOC_CHUNK):
        if not chunk:
            continue
        body = {'inputs': [{'id': cid} for cid in chunk], 'properties': _CONTACT_PROPS}
        r = _http('POST', f'{BASE}/crm/v3/objects/contacts/batch/read', token, json=body)
        for res in r.json().get('results', []):
            out[str(res.get('id'))] = res.get('properties', {}) or {}
    return out


def _to_customer(c):
    """HubSpot-Firma → ingest.import_customers-Payload (CUSTOMER_FIELDS-Form).
    external_id statt customer_number als Schlüssel — eine HubSpot-Firma hat keine
    ERP-Kundennummer. email wird bewusst nicht gesetzt (kein Standard-Companyfeld)."""
    props = c.get('properties', {}) or {}
    hs_id = str(c.get('id', ''))
    return {
        'external_id':     f'hubspot:{hs_id}',
        'external_source': 'hubspot',
        'name':            (props.get('name') or '').strip() or f'HubSpot-Firma {hs_id}',
        'street':          (props.get('address') or '').strip(),
        'address2':        (props.get('address2') or '').strip(),
        'zip':             (props.get('zip') or '').strip(),
        'city':            (props.get('city') or '').strip(),
        'state':           (props.get('state') or '').strip(),
        'country':         (props.get('country') or '').strip(),
        'phone':           (props.get('phone') or '').strip(),
        'website':         (props.get('website') or '').strip(),
    }


def _to_contact(contact_id, props, company_hs_id):
    """HubSpot-Kontakt → ingest.import_contacts-Payload (CONTACT_FIELDS-Form).
    customer_external_id statt customer_number — löst den Kunden über dieselbe
    hubspot:<id>-Referenz auf, die _to_customer für die Firma vergeben hat."""
    return {
        'external_id':          f'hubspot:{contact_id}',
        'customer_external_id': f'hubspot:{company_hs_id}',
        'first_name': (props.get('firstname') or '').strip(),
        'last_name':  (props.get('lastname') or '').strip(),
        'role_text':  (props.get('jobtitle') or '').strip(),
        'email':      (props.get('email') or '').strip(),
        'phone':      (props.get('phone') or '').strip(),
        'mobile':     (props.get('mobilephone') or '').strip(),
    }


def _customer_sync_pass(cfg, started):
    """Firmen + Ansprechpartner aus HubSpot abgleichen — über die bestehende
    Feld-Hoheit-Upsert-Maschinerie (ingest.import_customers/import_contacts), nie
    löschen. Eigener Schalter (hubspot_customers_enabled), eigenes Wasserzeichen
    (hubspot_customers_last_sync), unabhängig vom Ticket-Sync (siehe Modul-
    Docstring für die zwei bewussten Abweichungen vom Ticket-Sync-Muster)."""
    from ingest import import_customers, import_contacts

    since = _dt(cfg['last_sync'])
    since_ms = int(since.timestamp() * 1000) if since else 0
    try:
        companies = _search_companies(cfg['token'], since_ms)
    except Exception as e:
        return {'error': _error_text(e)}

    capped = len(companies) >= _MAX_CUSTOMER_BATCH
    result = {'companies_fetched': len(companies), 'contacts_fetched': 0,
              'truncated': capped, 'complete': True}
    if companies:
        result['customers'] = import_customers([_to_customer(c) for c in companies])
        try:
            assoc = _company_contact_ids(cfg['token'], [str(c['id']) for c in companies])
            contacts = _batch_contacts(cfg['token'], [cid for ids in assoc.values() for cid in ids])
        except Exception as e:
            # Ansprechpartner fehlen in diesem Lauf → Wasserzeichen NICHT vorrücken, sonst
            # blieben sie bis zur nächsten Änderung der Firma dauerhaft aus.
            result['contacts_error'] = _error_text(e)
            result['complete'] = False
            assoc, contacts = {}, {}
        payload = [_to_contact(cid, contacts[cid], hs_cid) for hs_cid, ids in assoc.items()
                   for cid in ids if cid in contacts]
        result['contacts_fetched'] = len(payload)
        if payload:
            result['contacts'] = import_contacts(payload)

    if result['complete']:
        db.set_settings({'hubspot_customers_last_sync':
                         _next_mark(companies, 'hs_lastmodifieddate', since, started, capped)})
    return result


def _company_name(token, ticket_id, failures=None):
    """Name der ersten mit dem Ticket verknüpften Firma ('' wenn keine). Ein fehlgeschlagener
    Lookup wird in `failures` vermerkt (Ticket-ID), damit er im Laufergebnis sichtbar
    wird — das Ticket entsteht dann ohne Kunden."""
    try:
        r = _http('GET', f'{BASE}/crm/v3/objects/tickets/{ticket_id}/associations/companies',
                  token, timeout=15)
        assoc = r.json().get('results', [])
        if not assoc:
            return ''
        cid = assoc[0].get('id') or assoc[0].get('toObjectId')
        r = _http('GET', f'{BASE}/crm/v3/objects/companies/{cid}', token,
                  params={'properties': 'name'}, timeout=15)
        return (r.json().get('properties', {}).get('name') or '').strip()
    except Exception as e:
        print(f'hubspot: Firmen-Lookup für Ticket {ticket_id} fehlgeschlagen: {e}')
        if failures is not None:
            failures.append(ticket_id)
        return ''


def _to_ticket(token, t, owners=None, with_owner=True, failures=None):
    """HubSpot-Ticket → Ingest-Dict. Gemeinsam für Neuanlage und Update-Lauf, damit
    beide dieselbe Beschreibung bilden (sonst sähe jeder Update-Lauf Scheinänderungen)."""
    props = t.get('properties', {}) or {}
    hs_id = str(t.get('id', ''))
    description = (props.get('content') or '').strip()
    description = f'{description}\n\nQuelle: HubSpot-Ticket {hs_id}'.strip()
    out = {
        'ticket_id':   hs_id,
        'title':       (props.get('subject') or '').strip() or f'HubSpot-Ticket {hs_id}',
        'description': description,
        'customer':    _company_name(token, hs_id, failures),
        'priority':    _PRIO_MAP.get((props.get('hs_ticket_priority') or '').upper(), ''),
    }
    if with_owner:
        owner = (owners or {}).get(str(props.get('hubspot_owner_id') or ''), {})
        out['erp_username'] = (owner.get('email') or '').strip()
    return out


def _source_status(props):
    """'closed' | 'open' | None (HubSpot liefert keine Angabe → nichts ändern)."""
    closed = str(props.get('hs_is_closed') or '').strip().lower()
    if closed in ('true', '1'):
        return 'closed'
    if closed in ('false', '0'):
        return 'open'
    if (props.get('closed_date') or '').strip():
        return 'closed'
    return None


def _ms_to_iso(value):
    """hs_lastmodifieddate (ISO-String oder Millisekunden) → UTC-ISO; None bei Unlesbarem."""
    try:
        s = str(value).strip()
        if s.isdigit():
            return datetime.fromtimestamp(int(s) / 1000, tz=timezone.utc).isoformat()
        return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


def _update_pass(cfg, started, skip_ids):
    """Änderungen bereits bekannter Tickets nachziehen. skip_ids = in diesem Lauf frisch
    angelegte HubSpot-IDs (identischer Stand, keine Nachprüfung nötig).
    Returns {'checked', 'updated': [ticket_id…]} oder {'error'}."""
    from ingest import find_task_for_ticket, _update_from_source

    if not cfg['last_mod']:
        # Erstes Einschalten: kein Rückwirkend-Überschreiben des gesamten Bestands.
        db.set_settings({'hubspot_last_modified_sync': started.isoformat()})
        return {'checked': 0, 'updated': []}

    since = _dt(cfg['last_mod'])
    since_ms = int(since.timestamp() * 1000)
    try:
        hs_tickets = _search_tickets(cfg['token'], since_ms, prop='hs_lastmodifieddate')
    except Exception as e:
        return {'error': _error_text(e)}

    updated, checked, lookup_failed = [], 0, []
    for t in hs_tickets:
        hs_id = str(t.get('id', ''))
        if hs_id in skip_ids:
            continue
        task = find_task_for_ticket(hs_id, 'hubspot')
        if not task:
            continue    # nie neu anlegen: nur Tickets, die wir bereits führen
        checked += 1
        props = t.get('properties', {}) or {}
        payload = _to_ticket(cfg['token'], t, with_owner=False, failures=lookup_failed)
        status = _source_status(props)
        if status:
            payload['source_status'] = status
        was_closed = bool(task.get('source_closed'))
        changed = _update_from_source(task, payload, 'HubSpot')
        fresh = db.get_task(task['id']) or {}
        if changed or was_closed != bool(fresh.get('source_closed')):
            updated.append(task['ticket_id'])

    # Wasserzeichen: bei vollem Batch nur bis zum letzten verarbeiteten Ticket vorrücken,
    # sonst gingen die Tickets dahinter verloren.
    capped = len(hs_tickets) >= _MAX_UPDATE_BATCH
    db.set_settings({'hubspot_last_modified_sync':
                     _next_mark(hs_tickets, 'hs_lastmodifieddate', since, started, capped)})
    return {'checked': checked, 'updated': updated, 'truncated': capped,
            'company_lookup_failed': lookup_failed}


def _warnings(summary):
    """Laufergebnis → Liste {code, n?, detail?} für die Anzeige (Admin → Schnittstellen).
    Jeder Code steht für einen Zustand, in dem ein Lauf NICHT als vollständig gelten darf."""
    w = []
    if summary.get('tickets_truncated'):
        w.append({'code': 'tickets_truncated'})
    if summary.get('updates_truncated'):
        w.append({'code': 'updates_truncated'})
    if (summary.get('customers_result') or {}).get('truncated'):
        w.append({'code': 'customers_truncated'})
    if summary.get('update_error'):
        w.append({'code': 'update_error', 'detail': summary['update_error']})
    if summary.get('customers_error'):
        w.append({'code': 'customers_error', 'detail': summary['customers_error']})
    cres = summary.get('customers_result') or {}
    if cres.get('contacts_error'):
        w.append({'code': 'contacts_error', 'detail': cres['contacts_error']})
    if summary.get('company_lookup_failed'):
        w.append({'code': 'company_lookup_failed', 'n': len(summary['company_lookup_failed'])})
    if summary.get('errors'):
        w.append({'code': 'import_errors', 'n': len(summary['errors'])})
    return w


def _persist_result(summary):
    """Ergebnis des letzten Laufs für den Betreiber festhalten (settings.hubspot_last_result)."""
    try:
        res = {
            'at': datetime.now(timezone.utc).isoformat(),
            'ok': bool(summary.get('ok')),
            'error': summary.get('error', ''),
            'fetched': summary.get('fetched', 0),
            'created': summary.get('created', 0),
            'updated': len(summary.get('updated') or []),
            'companies': (summary.get('customers_result') or {}).get('companies_fetched', 0),
            'warnings': _warnings(summary) if summary.get('ok') else [],
        }
        db.set_settings({'hubspot_last_result': json.dumps(res, ensure_ascii=False)})
    except Exception as e:   # Protokoll darf den Lauf nie kippen
        print(f'hubspot: Laufergebnis nicht gespeichert: {type(e).__name__}: {e}')


def sync(only_enabled=False):
    """Eine Synchronisation. Returns Ergebnis-Dict für Admin-UI/Log.
    only_enabled=True (Hintergrund-Poller): der Ticket-Teil läuft nur bei hubspot_enabled —
    sonst zöge der Poller bei reinem Firmen-Sync auch Tickets. Der manuelle Knopf im
    Admin-Bereich läuft immer vollständig."""
    from ingest import import_tickets   # hier importieren — vermeidet Import-Zyklus

    if not _sync_lock.acquire(blocking=False):
        return {'ok': False, 'error': 'Synchronisation läuft bereits.'}
    try:
        cfg = _cfg()
        if not cfg['token']:
            return {'ok': False, 'error': 'Kein Token hinterlegt.'}

        started = datetime.now(timezone.utc)
        tickets_on = cfg['enabled'] or not only_enabled
        summary = {'ok': True, 'fetched': 0, 'created': 0, 'ids': [], 'duplicates': [],
                   'errors': [], 'assignments': [], 'updated': []}
        hs_tickets = []

        if tickets_on:
            since = _dt(cfg['last_sync']) or (started - timedelta(hours=24))   # Erstlauf: 24h
            since_ms = int(since.timestamp() * 1000)
            try:
                hs_tickets = _search_tickets(cfg['token'], since_ms)
                owners     = _get_owners(cfg['token']) if hs_tickets else {}
            except Exception as e:
                summary = {'ok': False, 'error': _error_text(e)}
                _persist_result(summary)
                return summary

            lookup_failed = []
            tickets = [_to_ticket(cfg['token'], t, owners, failures=lookup_failed) for t in hs_tickets]
            if tickets:
                summary.update(import_tickets(tickets, source='HubSpot', created_via='hubspot'))
            capped = len(hs_tickets) >= _MAX_UPDATE_BATCH
            # Bei erreichtem Deckel nur bis zum letzten verarbeiteten Ticket vorrücken —
            # alles dahinter wird im nächsten Lauf geholt (vorher: auf `started`, der Rest war weg).
            db.set_settings({'hubspot_last_sync':
                             _next_mark(hs_tickets, 'createdate', since, started, capped)})
            summary['fetched'] = len(hs_tickets)
            summary['tickets_truncated'] = capped
            summary['company_lookup_failed'] = lookup_failed
            if cfg['updates']:
                up = _update_pass(cfg, started, {str(t.get('id', '')) for t in hs_tickets})
                if 'error' in up:
                    summary['update_error'] = up['error']
                    print(f"hubspot: Update-Lauf fehlgeschlagen: {up['error']}")
                else:
                    summary['update_checked'] = up['checked']
                    summary['updated'] = up['updated']
                    summary['updates_truncated'] = up.get('truncated', False)
                    summary['company_lookup_failed'] = lookup_failed + up.get('company_lookup_failed', [])
                    if up['updated']:
                        print(f"hubspot: {len(up['updated'])} Tickets aktualisiert")

        cust_cfg = _cfg_customers()
        if cust_cfg['enabled']:
            cust_cfg['token'] = cfg['token']
            cres = _customer_sync_pass(cust_cfg, started)
            if 'error' in cres:
                summary['customers_error'] = cres['error']
                print(f"hubspot: Firmen-/Kontakt-Sync fehlgeschlagen: {cres['error']}")
            else:
                summary['customers_result'] = cres
                if cres.get('companies_fetched'):
                    print(f"hubspot: {cres['companies_fetched']} Firmen, "
                          f"{cres['contacts_fetched']} Kontakte abgeglichen")
        if hs_tickets:
            print(f"hubspot: {len(hs_tickets)} Tickets geholt, {summary['created']} angelegt, "
                  f"{len(summary['duplicates'])} Duplikate")
        summary['warnings'] = _warnings(summary)
        _persist_result(summary)
        return summary
    finally:
        _sync_lock.release()


# ── Hintergrund-Poller ───────────────────────────────────────────────────────

_poller_started = False


def start_poller():
    """Startet den Polling-Thread einmalig (gunicorn läuft mit 1 Worker)."""
    global _poller_started
    if _poller_started:
        return
    _poller_started = True

    def _loop():
        last_attempt = 0.0
        while True:
            time.sleep(30)
            try:
                cfg = _cfg()
                cust_on = db.get_settings().get('hubspot_customers_enabled') == '1'
                if not cfg['token'] or not (cfg['enabled'] or cust_on):
                    continue
                if time.monotonic() - last_attempt < cfg['interval']:
                    continue
                last_attempt = time.monotonic()
                result = sync(only_enabled=True)
                if not result.get('ok'):
                    print(f"hubspot poll: {result.get('error')}")
            except Exception as e:
                print(f'hubspot poll: {type(e).__name__}: {e}')

    threading.Thread(target=_loop, daemon=True, name='hubspot-poller').start()
