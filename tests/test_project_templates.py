# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Projektvorlagen und Ampel ohne Zieltermin (Issue #17)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest
from datetime import date, timedelta

import db
from tests._helpers import admin_client, make_employee, make_task, uniq


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('Kunde ')
        self.cid = db.create_customer(self.cust)['id']

    def project(self, **extra):
        r = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': uniq('P '), **extra})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()


class Templates(Base):
    def setUp(self):
        super().setUp()
        self._default = db.get_settings().get('project_template_default', '')

    def tearDown(self):
        db.set_settings({'project_template_default': self._default})

    def test_empty_template_has_no_milestones(self):
        p = self.project(template='empty')
        self.assertEqual(db.get_milestones(p['id']), [])

    def test_general_template_has_few_neutral_milestones(self):
        p = self.project(template='general')
        names = [m['name'] for m in db.get_milestones(p['id'])]
        self.assertTrue(1 <= len(names) <= 5, names)
        self.assertFalse(any('Sage' in n for n in names))

    def test_it_template(self):
        p = self.project(template='it')
        self.assertGreater(len(db.get_milestones(p['id'])), 5)

    def test_unknown_template(self):
        r = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': uniq('P '),
                                                         'template': 'sage'})
        self.assertEqual(r.status_code, 400)

    def test_default_applies_to_auto_created_projects(self):
        r = self.admin.put('/api/admin/milestone-template', json={'default': 'empty'})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        name = uniq('Auto ')
        make_task(self.admin, customer=self.cust, project=name, role=self.role)
        p = db.get_project_by_names(self.cust, name)
        self.assertEqual(db.get_milestones(p['id']), [])

    def test_admin_edits_general_template(self):
        r = self.admin.put('/api/admin/milestone-template?template=general',
                           json={'template': [{'name': 'Nur einer'}]})
        self.assertEqual(r.status_code, 200)
        p = self.project(template='general')
        self.assertEqual([m['name'] for m in db.get_milestones(p['id'])], ['Nur einer'])
        got = self.admin.get('/api/admin/milestone-template?template=general').get_json()
        self.assertEqual(got['template'][0]['name'], 'Nur einer')


class TrafficLightWithoutTarget(Base):
    def health(self, p):
        return self.admin.get('/api/project-progress').get_json()[p['id']]['status']

    def test_overdue_milestone_turns_red(self):
        p = self.project(template='empty')
        past = (date.today() - timedelta(days=10)).isoformat()
        ms = self.admin.post('/api/milestones', json={'project_id': p['id'], 'name': 'Phase',
                                                      'due_date': past})
        self.assertIn(ms.status_code, (200, 201), ms.get_data(as_text=True))
        mid = ms.get_json().get('id') or db.get_milestones(p['id'])[0]['id']
        make_task(self.admin, customer=self.cust, project=p['name'], role=self.role,
                  milestone_id=mid, due_date=past, estimated_hours=2)
        self.assertEqual(self.health(p), 'red')

    def test_quiet_project_green(self):
        p = self.project(template='empty')
        future = (date.today() + timedelta(days=30)).isoformat()
        make_task(self.admin, customer=self.cust, project=p['name'], role=self.role,
                  due_date=future, estimated_hours=2)
        self.assertEqual(self.health(p), 'green')

    def test_over_project_budget_turns_red(self):
        p = self.project(template='empty', budget_hours=5)
        t = make_task(self.admin, budget_released=False, customer=self.cust, project=p['name'],
                      role=self.role, estimated_hours=10)
        db.set_budget_release(t['id'], True, 'test')
        # 10 h passen nicht in 5 h → bleiben außerhalb; erst ein erhöhtes Budget deckt sie,
        # ein danach gesenktes Budget ist überverteilt
        self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': 20})
        self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': 5})
        self.assertEqual(self.health(p), 'red')


if __name__ == '__main__':
    unittest.main()
