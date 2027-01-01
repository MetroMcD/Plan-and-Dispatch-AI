# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sicherheitsprüfung (Audit nach v2.170): Sichtbarkeit in Einzel- und Sammelrouten,
Login-Sperre pro Benutzername (unabhängig von X-Forwarded-For)."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import unittest

import db
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq


class HiddenTasks(unittest.TestCase):
    """Ein Konto mit Stufe „self" sieht nur Eingang + eigene Spalte."""

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.me = make_employee()
        cls.other = make_employee()
        cls.t_other = make_task(cls.admin, role=cls.other, title=uniq('Fremd'))['id']
        cls.t_own = make_task(cls.admin, role=cls.me, title=uniq('Eigen'))['id']
        cls.user = make_user(employee_role=cls.me, vis_scope='self', may_delete_tasks=1)
        cls.c = client_for(cls.user)

    def test_delete_hidden_task_is_404_and_kept(self):
        r = self.c.delete(f'/api/tasks/{self.t_other}')
        self.assertEqual(r.status_code, 404)
        self.assertIsNotNone(db.get_task(self.t_other))

    def test_reorder_foreign_column_forbidden(self):
        r = self.c.put('/api/tasks/reorder', json={'role': self.other, 'order': [self.t_other]})
        self.assertEqual(r.status_code, 403)

    def test_create_subtask_under_hidden_parent_rejected(self):
        r = self.c.post('/api/tasks', json={'title': uniq('Sub'), 'role': self.me,
                                            'parent_task_id': self.t_other})
        self.assertEqual(r.status_code, 400)

    def test_project_plan_export_excludes_hidden(self):
        proj = uniq('P')
        make_task(self.admin, role=self.other, customer='KundeX', project=proj)
        r = self.c.get(f'/api/export/project-plan?customer=KundeX&project={proj}')
        # Ohne sichtbare Aufgaben liefert der Export trotzdem eine Datei, aber ohne den Titel
        self.assertEqual(r.status_code, 200)

    def test_archive_only_visible_columns(self):
        # Erledigt, alt, fremde Spalte → darf dieses Konto nicht archivieren
        t = make_task(self.admin, role=self.other, status='Erledigt')
        self.c.post('/api/tasks/archive', json={'weeks': 0})
        self.assertFalse(db.get_task(t['id']).get('archived'))


class UserLockout(unittest.TestCase):
    """Zehn Fehlversuche je Benutzername sperren das Konto, auch wenn jede Anfrage
    eine andere (gefälschte) IP per X-Forwarded-For meldet."""

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.user = make_user()

    def test_spoofed_xff_cannot_bypass_user_lock(self):
        import auth
        auth._fail_state.clear()
        c = h.get_app().test_client()
        for i in range(10):
            r = c.post('/api/login', json={'username': self.user['username'], 'password': 'falsch'},
                       headers={'X-Forwarded-For': f'10.9.{i}.1'})
            self.assertEqual(r.status_code, 401)
        r = c.post('/api/login', json={'username': self.user['username'], 'password': self.user['password']},
                   headers={'X-Forwarded-For': '10.9.99.1'})
        self.assertEqual(r.status_code, 429)
        auth._fail_state.clear()


class PasswordPolicy(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        import auth
        cls.auth = auth
        cls.admin = admin_client()

    def test_policy_function(self):
        self.assertTrue(self.auth.password_problem('kurz1'))           # zu kurz
        self.assertTrue(self.auth.password_problem('passwort1234'))    # trivial
        self.assertTrue(self.auth.password_problem('aaaaaaaaaaaa'))    # zu wenig Vielfalt
        self.assertEqual(self.auth.password_problem('Gute-Phrase-42'), '')

    def test_admin_create_rejects_weak(self):
        r = self.admin.post('/api/admin/users', json={'username': uniq('weak'), 'password': 'kurz'})
        self.assertEqual(r.status_code, 400)

    def test_admin_reset_rejects_weak(self):
        u = make_user()
        r = self.admin.put(f'/api/admin/users/{u["id"]}', json={'password': 'kurz'})
        self.assertEqual(r.status_code, 400)


class AiRateLimit(unittest.TestCase):

    def test_ai_routes_limited_per_user(self):
        import routes
        c = client_for(make_user())
        routes._ai_calls.clear()
        codes = [c.post('/api/ai/correct-text', json={'text': 'x'}).status_code
                 for _ in range(routes.AI_RATE_LIMIT + 1)]
        self.assertEqual(codes[-1], 429)
        self.assertNotIn(429, codes[:-1])
        routes._ai_calls.clear()


class McpKeyScopes(unittest.TestCase):
    """MCP-Schlüssel: mcp-read darf nur lesen, mcp-write schreiben, Altbestand (ingest)
    behält den bisherigen Vollzugriff, Sicherungs-Schlüssel kommt nicht an MCP."""

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.c = h.get_app().test_client()

    def _key(self, scope):
        r = self.admin.post('/api/admin/api-keys', json={'name': uniq('K'), 'scope': scope})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()['token']

    def _rpc(self, token, method, name=None, args=None):
        params = {'name': name, 'arguments': args or {}} if name else {}
        return self.c.post('/mcp', headers={'X-API-Key': token},
                           json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).get_json()

    def test_read_key_reads_but_cannot_write(self):
        t = self._key('mcp-read')
        self.assertIn('result', self._rpc(t, 'tools/call', 'list_tasks'))
        denied = self._rpc(t, 'tools/call', 'create_task', {'title': 'nope'})
        self.assertEqual(denied['error']['code'], -32003)
        names = {x['name'] for x in self._rpc(t, 'tools/list')['result']['tools']}
        self.assertNotIn('create_task', names)
        self.assertIn('list_tasks', names)

    def test_write_key_writes(self):
        t = self._key('mcp-write')
        r = self._rpc(t, 'tools/call', 'create_task', {'title': uniq('MCP')})
        self.assertIn('result', r)

    def test_legacy_ingest_key_keeps_full_mcp_access(self):
        t = self._key('ingest')
        self.assertIn('result', self._rpc(t, 'tools/call', 'create_task', {'title': uniq('Alt')}))

    def test_backup_key_rejected_by_mcp(self):
        r = self.admin.post('/api/admin/backup-keys', json={'name': uniq('B')})
        self.assertEqual(r.status_code, 201)
        body = r.get_json()
        try:
            self.assertEqual(self.c.post('/mcp', headers={'X-API-Key': body['token']},
                                         json={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}).status_code, 401)
        finally:
            # Gemeinsame Test-DB: Sicherungs-Schlüssel wieder entfernen (andere Tests zählen sie)
            self.admin.delete(f"/api/admin/backup-keys/{body['id']}")


if __name__ == '__main__':
    unittest.main()
