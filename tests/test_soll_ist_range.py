# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Soll/Ist: Zeitraumfilter (von/bis) auf Ist, Zeitblatt und first_date."""
import unittest

from tests import _helpers
from tests._helpers import admin_client, make_employee, make_task, uniq


class SollIstRange(unittest.TestCase):
    def test_range(self):
        _helpers.get_app()
        a = admin_client()
        role = make_employee()
        cust = uniq('Kunde')
        a.post('/api/customers', json={'name': cust})
        t = make_task(a, role=role, customer=cust, project='P', estimated_hours=10)
        for d, h in (('2026-08-01', 1), ('2026-08-10', 2), ('2026-08-20', 4)):
            r = a.post(f"/api/tasks/{t['id']}/time-entries", json={
                'entry_date': d, 'employee_role': role, 'activity_type': 'Abrechenbar',
                'hours': h, 'text': 'x'})
            self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        q = f'/api/soll-ist?customer={cust}&project=P'
        j = a.get(q).get_json()
        self.assertEqual(j['first_date'], '2026-08-01')
        self.assertEqual(j['totals']['ist'], 7)
        j = a.get(q + '&from=2026-08-05&to=2026-08-15').get_json()
        self.assertEqual(j['totals']['ist'], 2)
        self.assertEqual(a.get(q + '&from=2026-08-10').get_json()['totals']['ist'], 6)
        self.assertEqual(a.get(q + '&from=quatsch').get_json()['totals']['ist'], 7)
        # Einzelne Buchungen je Aufgabe: derselbe Zeitraum, dieselbe Summe
        e = a.get(f"/api/tasks/{t['id']}/time-entries?from=2026-08-05&to=2026-08-15").get_json()
        self.assertEqual([x['entry_date'] for x in e['entries']], ['2026-08-10'])
        self.assertEqual(e['sums']['total'], 2)
        self.assertEqual(len(a.get(f"/api/tasks/{t['id']}/time-entries").get_json()['entries']), 3)
        x = a.get(f'/api/export/soll-ist?customer={cust}&project=P&from=2026-08-05&to=2026-08-15')
        self.assertEqual(x.status_code, 200)


if __name__ == '__main__':
    unittest.main()
