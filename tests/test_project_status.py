# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Projektstatus Geplant/Aktiv/Pausiert/Abgeschlossen, Abschluss mit Rückfrage (Issue #16)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest

import db
from tests._helpers import admin_client, make_employee, make_task, uniq


class ProjectStatus(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('Kunde ')
        self.cid = db.create_customer(self.cust)['id']
        r = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': uniq('P ')})
        self.p = r.get_json()

    def task(self, **kw):
        return make_task(self.admin, customer=self.cust, project=self.p['name'], role=self.role,
                         estimated_hours=4, **kw)

    def set_status(self, status, **extra):
        return self.admin.post(f"/api/project-master/{self.p['id']}/status",
                               json={'status': status, **extra})

    def status_of(self, t):
        return db.get_task(t['id'])['status']

    def test_new_project_is_active_and_legacy_done_mirrors_status(self):
        self.assertEqual(db.get_project(self.p['id'])['status'], 'active')
        self.assertEqual(self.set_status('closed').status_code, 200)
        self.assertEqual(db.get_project(self.p['id'])['done'], 1)
        self.set_status('active')
        self.assertEqual(db.get_project(self.p['id'])['done'], 0)

    def test_invalid_status(self):
        self.assertEqual(self.set_status('weg').status_code, 400)

    def test_close_with_open_tasks_needs_decision(self):
        t = self.task()
        r = self.set_status('closed')
        self.assertEqual(r.status_code, 409)
        body = r.get_json()
        self.assertEqual(body['code'], 'open_tasks')
        self.assertEqual([x['id'] for x in body['open_tasks']], [t['id']])
        self.assertEqual(db.get_project(self.p['id'])['status'], 'active')
        self.assertEqual(self.status_of(t), 'Neu')

    def test_close_setting_tasks_done(self):
        t = self.task()
        self.assertEqual(self.set_status('closed', open_tasks='done').status_code, 200)
        self.assertEqual(self.status_of(t), 'Erledigt')

    def test_close_deferring_tasks(self):
        t = self.task()
        self.assertEqual(self.set_status('closed', open_tasks='defer').status_code, 200)
        self.assertEqual(self.status_of(t), 'Zurückgestellt')
        self.assertEqual(db.get_project(self.p['id'])['status'], 'closed')

    def test_legacy_done_flag_also_asks(self):
        self.task()
        r = self.admin.put(f"/api/project-master/{self.p['id']}", json={'name': self.p['name'], 'done': 1})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(db.get_project(self.p['id'])['done'], 0)

    def test_pause_and_resume_restore_task_status(self):
        a = self.task()
        b = self.task()
        db.update_task(b['id'], {'status': 'In Bearbeitung'})
        c = self.task()
        db.update_task(c['id'], {'status': 'Erledigt'})
        self.assertEqual(self.set_status('paused').status_code, 200)
        self.assertEqual([self.status_of(x) for x in (a, b, c)], ['Zurückgestellt', 'Zurückgestellt', 'Erledigt'])
        self.assertEqual(self.set_status('active').status_code, 200)
        self.assertEqual([self.status_of(x) for x in (a, b, c)], ['Neu', 'In Bearbeitung', 'Erledigt'])

    def test_resume_keeps_manual_changes_during_pause(self):
        a = self.task()
        self.set_status('paused')
        db.update_task(a['id'], {'status': 'Erledigt'})
        self.set_status('active')
        self.assertEqual(self.status_of(a), 'Erledigt')

    def test_paused_project_has_no_traffic_light(self):
        self.admin.put(f"/api/project-master/{self.p['id']}", json={'name': self.p['name'], 'go_live': '2020-01-05'})
        self.task(due_date='2020-01-02')
        self.assertIn(self.admin.get('/api/project-progress').get_json()[self.p['id']]['status'],
                      ('red', 'yellow'))
        self.set_status('paused')
        self.assertEqual(self.admin.get('/api/project-progress').get_json()[self.p['id']]['status'], 'paused')

    def test_reopen_closed_project_does_not_touch_tasks(self):
        t = self.task()
        self.set_status('closed', open_tasks='defer')
        self.set_status('active')
        self.assertEqual(self.status_of(t), 'Zurückgestellt')


if __name__ == '__main__':
    unittest.main()
