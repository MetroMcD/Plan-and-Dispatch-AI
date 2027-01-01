# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v2.222: Datentypen, KI-Bremse, Passwortwechsel, verschlüsselte Schlüssel, Zeitgrenzen,
Projektbudget nach Sicht, Benutzer löschen, Konfigurationsimport."""
import hashlib
import secrets
import unittest

from tests import _helpers  # noqa: F401  (setzt DATA_DIR vor allen App-Importen)
from tests._helpers import PASSWORD, admin_client, client_for, get_app, make_employee, make_task, make_user, uniq

import ai_classifier
import db
import hubspot


class Types(unittest.TestCase):
    def setUp(self):
        self.c = admin_client()

    def test_wrong_types_are_400_not_500(self):
        for body in ({'title': {'a': 1}}, {'title': ['x']}, {'title': 't', 'description': {'a': 1}},
                     {'title': 't', 'customer': ['x']}, {'title': 'x' * 1001}, [1], 'text'):
            self.assertEqual(self.c.post('/api/tasks', json=body).status_code, 400, str(body)[:40])
        r = self.c.post('/api/tasks', json={'title': 't', 'ticket_id': 4711})   # Zahl wird Text
        self.assertEqual((r.status_code, r.get_json()['ticket_id']), (201, '4711'))

    def test_comments_need_text(self):
        t = make_task(self.c, title='a')
        url = f"/api/tasks/{t['id']}/comments"
        for text in ('', '   ', 5, None, {'a': 1}, 'x' * 50001):
            self.assertEqual(self.c.post(url, json={'text': text}).status_code, 400)
        self.assertEqual(self.c.post(url, json={'text': 'ok'}).status_code, 201)

    def test_mcp_params_must_be_object(self):
        raw = secrets.token_urlsafe(16)
        db.create_api_key('t', hashlib.sha256(raw.encode()).hexdigest(), raw[:8], 'mcp-read')
        for params in ([1], 'x'):
            r = get_app().test_client().post('/mcp', headers={'X-API-Key': raw}, json={
                'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': params})
            self.assertEqual((r.status_code, r.get_json()['error']['code']), (200, -32602))


class Limits(unittest.TestCase):
    def test_ai_routes_are_limited(self):
        c = admin_client()
        t = make_task(c, title='a')
        url = f"/api/tasks/{t['id']}/next-step-activity"
        codes = [c.post(url, json={'next_step': ''}).status_code for _ in range(31)]
        self.assertEqual((set(codes[:30]), codes[30]), ({200}, 429))
        self.assertEqual(c.post('/api/tasks/bulk-dispatch', json={'task_ids': ['x'] * 201}).status_code, 400)

    def test_change_password_locks_after_wrong_attempts(self):
        c = client_for(make_user())
        body = {'old_password': 'falsch', 'new_password': 'Neu-Pass-9921x'}
        codes = [c.post('/api/change-password', json=body).status_code for _ in range(30)]
        self.assertEqual(codes[0], 400)
        self.assertEqual(codes[-1], 429)
        r = c.post('/api/change-password', json={**body, 'old_password': PASSWORD})
        self.assertEqual(r.status_code, 429)


class StoredSecrets(unittest.TestCase):
    def tearDown(self):
        db.set_settings({'ai_api_key': '', 'hubspot_token': '', 'ai_timeout': '120'})

    def _raw(self, key):
        with db.get_conn() as conn:
            return conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()['value']

    def test_keys_are_encrypted_and_still_usable(self):
        c = admin_client()
        c.put('/api/admin/ai-settings', json={'ai_api_key': 'sk-GEHEIM'})
        db.set_settings({'hubspot_token': 'pat-GEHEIM'})
        for key in ('ai_api_key', 'hubspot_token'):
            self.assertTrue(self._raw(key).startswith('enc1:'))
            self.assertNotIn('GEHEIM', self._raw(key))
        self.assertEqual(ai_classifier._ai_config()['api_key'], 'sk-GEHEIM')
        self.assertEqual(hubspot._cfg()['token'], 'pat-GEHEIM')
        self.assertTrue(c.get('/api/admin/ai-settings').get_json()['ai_api_key'])

    def test_old_plaintext_works_and_is_converted(self):
        with db.get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('ai_api_key','sk-ALT')")
            conn.commit()
        self.assertEqual(ai_classifier._ai_config()['api_key'], 'sk-ALT')
        db.encrypt_stored_secrets()
        self.assertTrue(self._raw('ai_api_key').startswith('enc1:'))
        self.assertEqual(ai_classifier._ai_config()['api_key'], 'sk-ALT')

    def test_foreign_secret_key_reads_as_empty(self):
        db.set_settings({'ai_api_key': 'sk-GEHEIM'})
        own = db._app_secret
        try:
            db.set_app_secret('anderer-schluessel')
            self.assertEqual(ai_classifier._ai_config()['api_key'], '')
        finally:
            db.set_app_secret(own)

    def test_config_import_skips_invalid_numbers(self):
        def imp(**settings):
            return admin_client().post('/api/admin/config-import', json={'daten': {
                'typ': 'plan-and-dispatch-konfiguration', 'version': 1, 'benutzer': [],
                'einstellungen': settings}}).get_json()
        r = imp(ai_timeout='abc', ai_model='modell-1')
        self.assertEqual((r['ungueltige_einstellungen'], r['einstellungen']), (['ai_timeout'], 1))
        self.assertEqual(ai_classifier._ai_config()['timeout'], 120)
        imp(ai_timeout='90')
        self.assertEqual(ai_classifier._ai_config()['timeout'], 90)
        db.set_settings({'ai_timeout': 'abc'})
        self.assertEqual(ai_classifier._ai_config()['timeout'], 120)


class Time(unittest.TestCase):
    def _entry(self, c, tid, role, hours, day='2026-06-02'):
        return c.post(f'/api/tasks/{tid}/time-entries', json={
            'employee_role': role, 'entry_date': day, 'hours': hours,
            'activity_type': db.activity_type_names()[0], 'text': 'x'})

    def test_day_holds_24_hours(self):
        c, a = admin_client(), make_employee()
        t = make_task(c, role=a, title='a')
        first = self._entry(c, t['id'], a, 20)
        self.assertEqual(first.status_code, 201, first.get_json())
        r = self._entry(c, t['id'], a, 5)
        self.assertEqual(r.status_code, 400)
        self.assertIn('24 Stunden', r.get_json()['error'])
        self.assertEqual(self._entry(c, t['id'], a, 4).status_code, 201)
        self.assertEqual(self._entry(c, t['id'], a, 5, '2026-06-03').status_code, 201)
        url = '/api/time-entries/' + first.get_json()['id']
        self.assertEqual(c.put(url, json={'hours': 21}).status_code, 400)
        self.assertEqual(c.put(url, json={'hours': 19}).status_code, 200)

    def test_not_for_hidden_colleagues(self):
        admin, a, b = admin_client(), make_employee(), make_employee()
        c = client_for(make_user(employee_role=a, vis_scope='self'))
        t = make_task(admin, role=a, title='a')
        self.assertEqual(self._entry(c, t['id'], b, 1).status_code, 403)
        own = self._entry(c, t['id'], a, 1)
        self.assertEqual(own.status_code, 201)
        r = c.put('/api/time-entries/' + own.get_json()['id'], json={'employee_role': b})
        self.assertEqual(r.status_code, 403)


class ProjectBudget(unittest.TestCase):
    def test_budget_follows_visibility(self):
        admin, a, b = admin_client(), make_employee(), make_employee()
        cust, proj = uniq('Kunde'), uniq('Projekt')
        cid = admin.post('/api/customers', json={'name': cust}).get_json()['id']
        p = admin.post('/api/project-master', json={'customer_id': cid, 'name': proj, 'budget_hours': 100}).get_json()
        make_task(admin, role=b, title='x', customer=cust, project=proj)

        def seen(c):
            row = next(x for x in c.get('/api/project-master').get_json() if x['id'] == p['id'])
            prev = c.get(f'/api/budget-release/preview?customer={cust}&project={proj}').get_json()
            return row['budget_hours'], c.get(f"/api/project-master/{p['id']}/budget").status_code, prev['budget']
        c = client_for(make_user(employee_role=a, vis_scope='self'))
        self.assertEqual(seen(c), (None, 403, None))
        self.assertEqual(seen(admin), (100, 200, 100))
        self.assertEqual(seen(client_for(make_user(employee_role=b, vis_scope='self'))), (100, 200, 100))
        make_task(admin, role=a, title='y', customer=cust, project=proj)
        self.assertEqual(seen(c), (100, 200, 100))


class DeleteUser(unittest.TestCase):
    def test_personal_data_goes_with_the_account(self):
        u = make_user()
        client_for(u)   # Anmeldeverlauf
        db.set_user_settings(u['id'], {'briefing_mode': 'manual'})
        db.add_notice(u['id'], 'error', 1, 'd')
        db.create_ai_intake(u['id'], u['username'], 'Mailtext')
        db.add_help_question(u['id'], 'de', '', 'Frage', 'search', 0, False)
        self.assertEqual(admin_client().delete('/api/admin/users/' + u['id']).status_code, 200)
        with db.get_conn() as conn:
            for table in ('user_settings', 'bell_notices', 'ai_intakes', 'login_history', 'help_questions'):
                n = conn.execute(f'SELECT COUNT(*) FROM {table} WHERE user_id=?', (u['id'],)).fetchone()[0]
                self.assertEqual(n, 0, table)


if __name__ == '__main__':
    unittest.main()
