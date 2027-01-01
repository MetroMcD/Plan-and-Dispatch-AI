# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""MCP: Zeiten buchen/abfragen, Soll/Ist mit Zeitraum, Auslastung, Abwesenheiten, Reviews."""
import hashlib
import json
import unittest
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, db, make_employee, make_task, uniq

KEY = 'mcp-tools-key'


class McpTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _helpers.get_app()
        db.create_api_key('t', hashlib.sha256(KEY.encode()).hexdigest(), KEY[:6])

    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('K')
        self.task = make_task(self.admin, role=self.role, customer=self.cust, project='P',
                              estimated_hours=2)

    def call(self, name, args, raw=False):
        r = self.app.test_client().post('/mcp', headers={'X-API-Key': KEY}, json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': args}})
        b = r.get_json()
        if raw:
            return b
        self.assertIn('result', b, b)
        return json.loads(b['result']['content'][0]['text'])

    def test_tools_listed(self):
        r = self.app.test_client().post('/mcp', headers={'X-API-Key': KEY},
                                        json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
        names = {t['name'] for t in r.get_json()['result']['tools']}
        self.assertTrue({'book_time', 'list_time_entries', 'get_soll_ist', 'get_workload',
                         'list_absences', 'get_project_plan', 'list_open_reviews',
                         'archive_task', 'get_task_activity'} <= names)

    def test_book_and_query_with_range(self):
        for d, h in (('2026-08-01', 0.5), ('2026-08-10', 1)):
            e = self.call('book_time', {'task_id': self.task['id'], 'employee': self.role,
                                        'entry_date': d, 'hours': h, 'text': 'x'})
            self.assertEqual(e['hours'], h)
        r = self.call('list_time_entries', {'task_id': self.task['id'], 'from': '2026-08-05'})
        self.assertEqual(r['count'], 1)
        self.assertEqual(r['total_hours'], 1)
        si = self.call('get_soll_ist', {'customer': self.cust, 'project': 'P', 'to': '2026-08-05'})
        self.assertEqual(si['totals']['ist'], 0.5)
        self.assertEqual(si['totals']['soll'], 2)

    def test_overbooking_needs_reason_and_starts_review(self):
        args = {'task_id': self.task['id'], 'employee': self.role,
                'entry_date': '2026-08-01', 'hours': 3, 'text': 'x'}
        err = self.call('book_time', args, raw=True)
        self.assertIn('error', err)
        self.assertIn('Begründung', err['error']['message'])
        with mock.patch('ai_classifier.review_overbooking', return_value=('review', 'x', '')):
            e = self.call('book_time', dict(args, over_budget_reason='Kunde wollte mehr'))
        self.assertEqual(e['review_status'], 'open')
        ids = [r['id'] for r in self.call('list_open_reviews', {})['reviews']]
        self.assertIn(e['id'], ids)

    def test_invalid_input_rejected(self):
        self.assertIn('error', self.call('book_time', {'task_id': self.task['id'], 'employee': 'gibtsnicht',
                                                       'hours': 1}, raw=True))
        self.assertIn('error', self.call('list_time_entries', {'from': 'quatsch'}, raw=True))

    def test_workload_absences_plan_activity_archive(self):
        w = self.call('get_workload', {})
        self.assertTrue(any(r['role'] == self.role for r in w['employees']))
        self.assertIn('absences', self.call('list_absences', {}))
        p = self.call('get_project_plan', {'customer': self.cust, 'project': 'P'})
        self.assertEqual(len(p['tasks']), 1)
        self.assertIn('activity', self.call('get_task_activity', {'task_id': self.task['id']}))
        self.assertIn('error', self.call('archive_task', {'task_id': self.task['id']}, raw=True))
        self.call('update_task', {'task_id': self.task['id'], 'status': 'Erledigt'})
        self.assertTrue(self.call('archive_task', {'task_id': self.task['id']})['ok'])
        self.assertEqual(db.get_task(self.task['id'])['archived'], 1)

    def test_read_key_cannot_write(self):
        raw = uniq('mcp-read-key')
        db.create_api_key('r', hashlib.sha256(raw.encode()).hexdigest(), raw[:6], scope='mcp-read')

        def rpc(method, params=None):
            return self.app.test_client().post('/mcp', headers={'X-API-Key': raw}, json={
                'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}).get_json()
        names = {t['name'] for t in rpc('tools/list')['result']['tools']}
        self.assertIn('list_time_entries', names)
        self.assertFalse({'book_time', 'archive_task'} & names)
        b = rpc('tools/call', {'name': 'book_time', 'arguments': {
            'task_id': self.task['id'], 'employee': self.role, 'hours': 1}})
        self.assertEqual(b['error']['code'], -32003)
        self.assertEqual(db.get_time_entries(self.task['id']), [])


if __name__ == '__main__':
    unittest.main()
