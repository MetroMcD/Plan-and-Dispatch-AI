# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Budgetklärung mit Ad-hoc-Aufgabe, Umbuchung, Nachtrag, Gewährleistung (ADR 0002, Issue #22)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest

import db
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self._saved = {k: db.get_settings().get(k) for k in ('time_unreleased_mode', 'time_budget_pct')}
        db.set_settings({'time_unreleased_mode': 'block', 'time_budget_pct': '500'})
        self.cust = db.create_customer(uniq('Kunde'))

    def tearDown(self):
        with db.get_conn() as conn:
            conn.execute("DELETE FROM time_entries WHERE employee_role=?", (self.role,))
            conn.commit()
        db.set_settings({k: v if v is not None else '' for k, v in self._saved.items()})

    def project(self, budget=None):
        r = self.admin.post('/api/project-master', json={'customer_id': self.cust['id'], 'name': uniq('P'),
                                                         'budget_hours': budget})
        return r.get_json()

    def task(self, p, hours, **kw):
        return make_task(self.admin, budget_released=False, role=self.role, customer=self.cust['name'],
                         project=p['name'] if p else '', estimated_hours=hours, **kw)

    def book(self, tid, hours):
        return self.admin.post(f'/api/tasks/{tid}/time-entries', json={
            'entry_date': '2026-12-01', 'employee_role': self.role, 'hours': hours,
            'activity_type': 'Abrechenbar', 'text': 'x', 'over_budget_reason': 'Test'})

    def items(self, p):
        r = self.admin.get(f"/api/budget-clarifications?customer={self.cust['name']}&project={p['name']}")
        return {i['id']: i for i in r.get_json()['items']}

    def clarify(self, tid, client=None, **body):
        return (client or self.admin).post(f'/api/tasks/{tid}/budget-clarification', json=body)


class Clarification(Base):
    def test_acceptance_adhoc_transfer_and_warranty(self):
        p = self.project()                       # kein Projektbudget → keine automatische Freigabe
        t = self.task(p, 4, adhoc=True)
        self.assertEqual(self.book(t['id'], 6).status_code, 201)   # ad hoc: sofort buchbar
        a = self.task(p, 10, budget_release=True)
        self.admin.put(f"/api/tasks/{a['id']}", json={'remaining_hours': 6})   # ungenutzt: 10 − 6 = 4
        it = self.items(p)[t['id']]
        self.assertEqual((it['budget'], it['forecast'], it['open']), (0, 6, 6))
        self.assertEqual(it['sources']['tasks'][0], {'id': a['id'], 'title': a['title'], 'unused': 4})
        bv = self.admin.get('/api/birdview').get_json()
        self.assertEqual(next(x for x in bv['projects'] if x['id'] == p['id'])['clarification'], 6)
        self.assertGreaterEqual(bv['kpis']['clarification_hours'], 6)
        si = self.admin.get(f"/api/soll-ist?customer={self.cust['name']}&project={p['name']}").get_json()
        self.assertEqual(si['clarification_hours'], 6)
        r = self.clarify(t['id'], transfers=[{'source': a['id'], 'hours': 2}], warranty=4)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()['clarification']['open'], 0)
        self.assertNotIn(t['id'], self.items(p))
        types = sorted((e['activity_type'], e['hours']) for e in db.get_time_entries(t['id']))
        self.assertEqual(types, [('Abrechenbar', 2), ('Gewährleistung', 4)])
        self.assertEqual(db.clarification(db.get_task(a['id']))['budget'], 8)
        hist = ' | '.join(h['action'] for h in db.get_task_history(a['id']))
        self.assertIn('umgebucht an', hist)

    def test_transfer_beyond_unused_rejected(self):
        p = self.project()
        a = self.task(p, 10, budget_release=True)
        self.admin.put(f"/api/tasks/{a['id']}", json={'remaining_hours': 8})   # ungenutzt 2
        t = self.task(p, 0, adhoc=True)
        self.book(t['id'], 5)
        r = self.clarify(t['id'], transfers=[{'source': a['id'], 'hours': 3}])
        self.assertEqual((r.status_code, r.get_json()['code']), (400, 'source_budget'))
        r = self.clarify(t['id'], warranty=6)
        self.assertEqual((r.status_code, r.get_json()['code']), (400, 'too_much'))

    def test_project_budget_and_addendum(self):
        p = self.project(4)
        t = self.task(p, 4)                      # passt ins Projektbudget → automatisch frei
        self.assertTrue(db.get_task(t['id'])['budget_released'])
        self.admin.put(f"/api/tasks/{t['id']}", json={'remaining_hours': 9})   # Prognose 9, Budget 4
        self.assertEqual(self.items(p)[t['id']]['open'], 5)
        r = self.clarify(t['id'], transfers=[{'source': 'project', 'hours': 1}])
        self.assertEqual((r.status_code, r.get_json()['code']), (400, 'project_budget'))   # Rest 0
        r = self.clarify(t['id'], addendum=5)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(db.get_project(p['id'])['budget_hours'], 9)
        s = self.admin.get(f"/api/project-master/{p['id']}/budget").get_json()
        self.assertEqual((s['distributed']['total'], s['remaining']), (9, 0))
        self.assertEqual(self.admin.get(f"/api/soll-ist?customer={self.cust['name']}&project={p['name']}")
                         .get_json()['clarification_hours'], 0)

    def test_rights_and_gate(self):
        p = self.project()
        t = self.task(p, 4)                      # normal, ohne Freigabe: gesperrt
        self.assertEqual(self.book(t['id'], 1).status_code, 409)
        free = self.task(None, 2)                # ohne Projekt: buchbar
        self.assertEqual(self.book(free['id'], 1).status_code, 201)
        adhoc = self.task(p, 0, adhoc=True)
        self.book(adhoc['id'], 1)
        worker = client_for(make_user(employee_role=self.role))
        self.assertEqual(self.clarify(adhoc['id'], client=worker, warranty=1).status_code, 403)

    def test_ticket_sources_are_adhoc(self):
        t = db.create_task({'title': uniq('Ticket'), 'created_via': 'hubspot', 'role': 'inbox'})
        self.assertEqual(db.get_task(t['id'])['adhoc'], 1)
        t = db.create_task({'title': uniq('Manuell'), 'created_via': 'manuell', 'role': 'inbox'})
        self.assertEqual(db.get_task(t['id'])['adhoc'], 0)


if __name__ == '__main__':
    unittest.main()
