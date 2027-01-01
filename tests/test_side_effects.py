# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #4: Pflicht-Nebenwirkungen je Anlage- und Änderungsweg (Tabelle: docs/dev/nebenwirkungen.md).

Dieselbe Anlage bzw. Änderung über Web, Ingest, MCP, Outlook und „Auftrag einlesen“ erzeugt
dieselben Protokoll-, Benachrichtigungs- und Planungseinträge.
"""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import hashlib
import json
import unittest

import db
from tests._helpers import admin_client, client_for, make_employee, make_user, uniq
from tests.test_orders import Base as OrdersBase

KEY = 'side-effects-key'


def _history(task_id):
    with db.get_conn() as c:
        return [r[0] for r in c.execute(
            'SELECT action FROM activity WHERE task_id=? ORDER BY created_at', (task_id,))]


def _notified(user, task_id):
    with db.get_conn() as c:
        return c.execute('SELECT COUNT(*) FROM task_assignments WHERE user_id=? AND task_id=?',
                         (user['id'], task_id)).fetchone()[0]


def _planned(task_id):
    return sum(h for _d, h in _schedule(task_id))


def _schedule(task_id):
    with db.get_conn() as c:
        return [(r[0], r[1]) for r in c.execute(
            'SELECT date, hours FROM task_day_allocations WHERE task_id=?', (task_id,))]


class Paths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = h.get_app()
        db.create_api_key('se', hashlib.sha256(KEY.encode()).hexdigest(), KEY[:6])
        db.set_settings({'ingest_enabled': '1', 'ingest_updates_enabled': '1', 'outlook_enabled': '1',
                         'outlook_public_url': 'https://board.example'})

    def setUp(self):
        self.admin = admin_client()
        self.erp = uniq('erp')
        self.role = make_employee(erp_username=self.erp)
        self.role2 = make_employee()
        self.name = db.get_employees()[self.role]['name']
        self.name2 = db.get_employees()[self.role2]['name']
        # Beobachter: erhalten die Zuweisungs-Meldung (der Akteur selbst nie)
        self.watcher = make_user(employee_role=self.role)
        self.watcher2 = make_user(employee_role=self.role2)

    # ── Anlage ────────────────────────────────────────────────────────────────
    def _assert_created(self, tid, note, hours=0):
        hist = _history(tid)
        self.assertIn(note, hist)
        self.assertIn(f'Zugewiesen an → {self.name}', hist)
        self.assertLess(hist.index(note), hist.index(f'Zugewiesen an → {self.name}'))
        self.assertEqual(_notified(self.watcher, tid), 1, 'Zuweisungs-Meldung fehlt')
        if hours:
            self.assertAlmostEqual(_planned(tid), hours, msg='Tagesplanung fehlt')

    def test_create_web(self):
        r = self.admin.post('/api/tasks', json={'title': uniq('W'), 'role': self.role,
                                                'estimated_hours': 3})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self._assert_created(r.get_json()['id'], 'Aufgabe erstellt', 3)

    def test_create_ingest(self):
        r = self.app.test_client().post('/api/ingest/tickets', headers={'X-API-Key': KEY}, json={
            'ticket_id': str(700000000 + hash(self.role) % 99999999), 'title': uniq('I'),
            'erp_username': self.erp, 'estimated_hours': 3})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self._assert_created(r.get_json()['ids'][0], 'Aufgabe erstellt', 3)

    def _mcp(self, name, args):
        r = self.app.test_client().post('/mcp', headers={'X-API-Key': KEY}, json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': args}})
        b = r.get_json()
        self.assertIn('result', b, b)
        return json.loads(b['result']['content'][0]['text'])

    def test_create_mcp(self):
        t = self._mcp('create_task', {'title': uniq('M'), 'assignee': self.role, 'estimated_hours': 3})
        self._assert_created(t['id'], 'Aufgabe erstellt (MCP)', 3)

    def test_create_outlook(self):
        actor = make_user(employee_role=self.role)
        c = self.app.test_client()
        tok = c.post('/api/outlook/login', json={'username': actor['username'],
                                                 'password': actor['password']}).get_json()['token']
        r = c.post('/api/outlook/email', headers={'Authorization': f'Bearer {tok}'}, json={
            'message_id': f'<{uniq("m")}@example.com>', 'subject': uniq('Mail'),
            'from_addr': 'kunde@example.org', 'from_name': 'Kunde', 'body_text': 'Hallo',
            'assign': 'me'})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        tid = r.get_json()['task_id']
        self._assert_created(tid, 'Aufgabe erstellt (Outlook: Kunde <kunde@example.org>)')
        self.assertEqual(_notified(actor, tid), 0, 'keine Meldung an den Akteur selbst')

    # ── Änderung ──────────────────────────────────────────────────────────────
    def _task(self):
        r = self.admin.post('/api/tasks', json={'title': uniq('T'), 'role': self.role,
                                                'estimated_hours': 2})
        return r.get_json()['id']

    def _assert_changed(self, tid, reassigned=True):
        hist = _history(tid)
        self.assertIn('Priorität → Hoch', hist)
        if reassigned:
            self.assertIn(f'Zugewiesen an → {self.name2}', hist)
            self.assertEqual(_notified(self.watcher2, tid), 1)
            self.assertTrue(_schedule(tid), 'Tagesplanung der neuen Spalte fehlt')

    def test_change_web(self):
        tid = self._task()
        r = self.admin.put(f'/api/tasks/{tid}', json={'priority': 'Hoch', 'role': self.role2})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self._assert_changed(tid)

    def test_change_mcp(self):
        tid = self._task()
        self._mcp('update_task', {'task_id': tid, 'priority': 'Hoch', 'assignee': self.role2})
        self._assert_changed(tid)

    def test_change_ingest_upsert(self):
        """Das Quellsystem führt Priorität/Frist, nicht die Spalte: gleiche Einträge für die Priorität."""
        num = str(800000000 + hash(self.role) % 99999999)
        c = self.app.test_client()
        r = c.post('/api/ingest/tickets', headers={'X-API-Key': KEY},
                   json={'ticket_id': num, 'title': uniq('U'), 'priority': 'Mittel'})
        tid = r.get_json()['ids'][0]
        r = c.post('/api/ingest/tickets', headers={'X-API-Key': KEY},
                   json={'mode': 'upsert', 'tickets': [{'ticket_id': num, 'title': 'neu', 'priority': 'Hoch'}]})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self._assert_changed(tid, reassigned=False)
        hist = _history(tid)
        self.assertIn('Update aus Quellsystem: Titel', hist)
        self.assertFalse(any('Priorität' in a and 'Update aus' in a for a in hist), hist)

    def test_ingest_close_logs_status_like_board(self):
        db.set_settings({'ingest_close_behavior': 'done'})
        self.addCleanup(db.set_settings, {'ingest_close_behavior': 'mark'})
        num = str(900000000 + hash(self.role) % 99999999)
        c = self.app.test_client()
        tid = c.post('/api/ingest/tickets', headers={'X-API-Key': KEY},
                     json={'ticket_id': num, 'title': uniq('C')}).get_json()['ids'][0]
        c.post('/api/ingest/tickets', headers={'X-API-Key': KEY},
               json={'mode': 'upsert', 'tickets': [{'ticket_id': num, 'title': 'x', 'source_status': 'closed'}]})
        hist = _history(tid)
        self.assertIn('Im Quellsystem geschlossen', hist)
        self.assertIn('Status → Erledigt', hist)

    def test_outlook_reopen_logs_status_like_board(self):
        actor = make_user(employee_role=self.role)
        c = self.app.test_client()
        head = {'Authorization': 'Bearer ' + c.post('/api/outlook/login', json={
            'username': actor['username'], 'password': actor['password']}).get_json()['token']}
        tid = self._task()
        self.admin.put(f'/api/tasks/{tid}', json={'status': 'Erledigt'})
        r = c.post('/api/outlook/email', headers=head, json={
            'message_id': f'<{uniq("m")}@example.com>', 'subject': 'Nachtrag', 'attach_to': tid,
            'from_addr': 'kunde@example.org', 'body_text': 'Noch etwas'})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        hist = _history(tid)
        self.assertIn('Status → In Bearbeitung', hist)
        self.assertEqual(db.get_task(tid)['status'], 'In Bearbeitung')


class OrderPath(OrdersBase):
    """„Auftrag einlesen“ legt im Eingang an: Anlage-Eintrag, „Nachtrag → ja“ wie im Board."""

    def test_confirm_logs_like_other_paths(self):
        imp = self.start()
        r = self.confirm(imp)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        with db.get_conn() as c:
            rows = c.execute("SELECT id, change_request FROM tasks WHERE customer=? AND created_via='angebot'",
                             (self.customer,)).fetchall()
        self.assertTrue(rows)
        for tid, cr in rows:
            hist = _history(tid)
            self.assertTrue(any(a.startswith('aus Auftrag eingelesen') for a in hist), hist)
            self.assertEqual('Nachtrag → ja' in hist, bool(cr), hist)


if __name__ == '__main__':
    unittest.main()
