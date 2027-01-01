# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Glockenhinweis „Budget überschritten" an den Projekt-Owner (routes._notify_budget_over)."""
import unittest

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq


class BudgetNotice(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.owner_role = make_employee()
        self.worker_role = make_employee()
        self.owner = make_user(employee_role=self.owner_role)
        self.worker = make_user(employee_role=self.worker_role)
        self.cust = uniq('Kunde')
        self.proj = uniq('Projekt')
        cid = self.admin.post('/api/customers', json={'name': self.cust}).get_json()['id']
        r = self.admin.post('/api/project-master', json={
            'customer_id': cid, 'name': self.proj, 'owner_role': self.owner_role})
        assert r.status_code == 201, r.get_data(as_text=True)
        self.task = make_task(self.admin, role=self.worker_role, customer=self.cust,
                              project=self.proj, estimated_hours=2)

    def _book(self, client, hours, reason='', role=None, task=None):
        return client.post(f"/api/tasks/{(task or self.task)['id']}/time-entries", json={
            'entry_date': '2026-08-01', 'employee_role': role or self.worker_role,
            'activity_type': 'Abrechenbar', 'hours': hours, 'over_budget_reason': reason,
            'text': 'Arbeit'})

    def _notices(self, user):
        return [n for n in db.get_notices(user['id']) if n['kind'] == 'budget']

    def test_owner_notified_once_and_debounced(self):
        wc = client_for(self.worker)
        self.assertEqual(self._book(wc, 1).status_code, 201)
        self.assertEqual(self._notices(self.owner), [])           # im Budget
        self.assertEqual(self._book(wc, 3, 'Mehr Aufwand').status_code, 201)
        n = self._notices(self.owner)
        self.assertEqual(len(n), 1)
        self.assertEqual(n[0]['task_id'], self.task['id'])
        self.assertIn('Mehr Aufwand', n[0]['detail'])
        self.assertEqual(self._book(wc, 1, 'Noch mehr').status_code, 201)
        n = self._notices(self.owner)
        self.assertEqual(len(n), 1)                               # fortgeschrieben
        self.assertIn('Noch mehr', n[0]['detail'])
        db.mark_notices_seen(self.owner['id'])
        self._book(wc, 1, 'Nochmal')
        self.assertEqual(len(self._notices(self.owner)), 2)       # nach „gelesen" neu

    def test_no_owner_and_self_not_notified(self):
        other = make_task(self.admin, role=self.worker_role, customer=self.cust,
                          project=uniq('ohne'), estimated_hours=1)
        self._book(client_for(self.worker), 3, 'x', task=other)
        self.assertEqual(self._notices(self.owner), [])
        self.assertEqual(self._notices(self.worker), [])
        # Owner bucht selbst über Budget → keine Meldung an sich selbst
        self._book(client_for(self.owner), 3, 'x', role=self.owner_role)
        self.assertEqual(self._notices(self.owner), [])

    def test_subtask_uses_parent_project_owner(self):
        r = self.admin.post('/api/tasks', json={'title': uniq('Sub'), 'role': self.worker_role,
                                                'parent_task_id': self.task['id'],
                                                'estimated_hours': 1})
        sub = r.get_json()
        self._book(client_for(self.worker), 3, 'sub', task=sub)
        self.assertEqual(len(self._notices(self.owner)), 1)

    def test_detail_endpoint_owner_only(self):
        self._book(client_for(self.worker), 3, 'Grund X')
        nid = self._notices(self.owner)[0]['id']
        d = client_for(self.owner).get(f'/api/bell-notices/{nid}/budget')
        self.assertEqual(d.status_code, 200)
        j = d.get_json()
        self.assertEqual(j['budget'], 2)
        self.assertEqual(j['total'], 3)
        self.assertEqual(j['entries'][0]['reason'], 'Grund X')
        self.assertEqual(client_for(self.worker).get(f'/api/bell-notices/{nid}/budget').status_code, 404)
        # Aufgabe gelöscht → Snapshot
        db.delete_task(self.task['id'])
        j = client_for(self.owner).get(f'/api/bell-notices/{nid}/budget').get_json()
        self.assertFalse(j['task_exists'])
        self.assertEqual(j['snapshot']['reason'], 'Grund X')

    def test_failure_in_notice_does_not_break_booking(self):
        from unittest import mock
        with mock.patch.object(db, 'add_notice', side_effect=RuntimeError('x')):
            self.assertEqual(self._book(client_for(self.worker), 3, 'r').status_code, 201)

    def test_intakes_carry_budget_notice(self):
        self._book(client_for(self.worker), 3, 'r')
        j = client_for(self.owner).get('/api/ai-intakes').get_json()
        self.assertTrue(any(n['kind'] == 'budget' for n in j['notices']))


if __name__ == '__main__':
    unittest.main()
