# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Glockenhinweise „Neuer Kommentar" und „Review-Ergebnis"."""
import unittest

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq


class BellCommentReview(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.role = make_employee()
        self.worker = make_user(employee_role=self.role)
        self.other = make_user(employee_role=make_employee())
        self.task = make_task(self.admin, role=self.role, customer=uniq('K'), project='P')

    def _n(self, user, kind):
        return [n for n in db.get_notices(user['id']) if n['kind'] == kind]

    def test_comment_notifies_assignee_not_author_and_aggregates(self):
        url = f"/api/tasks/{self.task['id']}/comments"
        self.assertEqual(self.admin.post(url, json={'text': 'Hallo'}).status_code, 201)
        self.admin.post(url, json={'text': 'Nochmal'})
        n = self._n(self.worker, 'comment')
        self.assertEqual(len(n), 1)
        self.assertEqual(n[0]['count'], 2)
        self.assertEqual(n[0]['task_id'], self.task['id'])
        self.assertEqual(self._n(self.other, 'comment'), [])
        # eigener Kommentar erzeugt keinen Hinweis an sich selbst
        client_for(self.worker).post(url, json={'text': 'Antwort'})
        self.assertEqual(self._n(self.worker, 'comment')[0]['count'], 2)

    def test_review_result_notifies_booker(self):
        from unittest import mock
        owner_role = make_employee()
        owner = make_user(employee_role=owner_role)
        cust = self.task['customer']
        self.admin.post('/api/customers', json={'name': cust})
        cobj = [c for c in self.admin.get('/api/customers').get_json() if c['name'] == cust]
        self.admin.post('/api/project-master', json={
            'customer_id': cobj[0]['id'], 'name': 'P', 'owner_role': owner_role})
        t = make_task(self.admin, role=self.role, customer=cust, project='P', estimated_hours=1)
        with mock.patch('ai_classifier.review_overbooking', return_value=('review', 'x', '')):
            r = client_for(self.worker).post(f"/api/tasks/{t['id']}/time-entries", json={
                'entry_date': '2026-08-01', 'employee_role': self.role, 'activity_type': 'Abrechenbar',
                'hours': 3, 'over_budget_reason': 'Fehler', 'text': 'x',
                'start_time': '09:00', 'end_time': '12:00'})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        eid = r.get_json()['id']
        d = client_for(owner).post(f'/api/time-entries/{eid}/review', json={'action': 'ok'})
        self.assertEqual(d.status_code, 200, d.get_data(as_text=True))
        n = self._n(self.worker, 'review_result')
        self.assertEqual(len(n), 1)
        self.assertIn('"ok"', n[0]['detail'])


if __name__ == '__main__':
    unittest.main()
