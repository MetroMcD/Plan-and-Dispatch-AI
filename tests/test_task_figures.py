# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Restaufwand, Prognose, Fortschritt über die Routen (Issue #21)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest

import db
from tests._helpers import admin_client, make_employee, make_task, uniq


class Figures(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        db.set_settings({'time_unreleased_mode': 'allow', 'time_budget_pct': '500'})
        self.cust = db.create_customer(uniq('Kunde'))
        self.proj = db.create_project(self.cust['id'], uniq('Projekt'))

    def tearDown(self):
        with db.get_conn() as conn:
            conn.execute("DELETE FROM time_entries WHERE employee_role=?", (self.role,))
            conn.commit()

    def task(self, **kw):
        return make_task(self.admin, role=self.role, customer=self.cust['name'],
                         project=self.proj['name'], **kw)

    def book(self, task, hours):
        r = self.admin.post(f"/api/tasks/{task['id']}/time-entries",
                            json={'entry_date': '2026-12-01', 'employee_role': self.role, 'hours': hours,
                                  'activity_type': 'Abrechenbar', 'text': 'x', 'over_budget_reason': 'Test'})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def put(self, task, **body):
        return self.admin.put(f"/api/tasks/{task['id']}", json=body)

    def soll_ist(self):
        return self.admin.get(f"/api/soll-ist?customer={self.cust['name']}&project={self.proj['name']}").get_json()

    def test_validation_and_reset(self):
        t = self.task(estimated_hours=8)
        self.assertEqual(self.put(t, remaining_hours=-1).status_code, 400)
        self.assertEqual(self.put(t, remaining_hours='abc').status_code, 400)
        self.assertEqual(self.put(t, remaining_hours=5).status_code, 200)
        self.assertEqual(db.get_task(t['id'])['remaining_hours'], 5)
        self.assertEqual(self.put(t, remaining_hours='').status_code, 200)
        self.assertIsNone(db.get_task(t['id'])['remaining_hours'])

    def test_overbooked_open_task(self):
        t = self.task(estimated_hours=8)
        self.book(t, 10)
        row = self.soll_ist()['unassigned']['tasks'][0]
        self.assertEqual((row['remaining'], row['forecast'], row['progress']), (0, 10, 100))
        self.put(t, remaining_hours=6)
        si = self.soll_ist()
        row = si['unassigned']['tasks'][0]
        self.assertEqual((row['remaining'], row['forecast'], row['progress'], row['remaining_source']),
                         (6, 16, 63, 'manual'))
        self.assertEqual(si['totals']['forecast'], 16)
        self.assertEqual(si['progress']['ist_pct'], 63)   # Projektfortschritt = dieselbe Rechnung

    def test_done_is_zero(self):
        t = self.task(estimated_hours=8, remaining_hours=4)
        self.put(t, remaining_hours=4)
        self.book(t, 3)
        self.put(t, status='Erledigt')
        row = self.soll_ist()['unassigned']['tasks'][0]
        self.assertEqual((row['remaining'], row['forecast'], row['progress']), (0, 3, 100))

    def test_portfolio_forecast_against_budget(self):
        db.set_project_budget(self.proj['id'], 5)
        t = self.task(estimated_hours=4)
        self.book(t, 2)
        self.put(t, remaining_hours=6)
        r = self.admin.get('/api/birdview')
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        row = next(p for p in r.get_json()['projects'] if p['id'] == self.proj['id'])
        self.assertEqual((row['forecast'], row['budget']), (8, 5))


if __name__ == '__main__':
    unittest.main()
