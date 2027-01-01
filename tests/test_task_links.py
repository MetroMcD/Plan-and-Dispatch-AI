# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Auftraggeber (intern/extern) und Verknüpfung Aufgabe → Projekt/Auftraggeber über IDs
(Issue #15, ADR 0001)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest

import db
import ingest
from tests._helpers import admin_client, make_employee, make_task, uniq


class TaskLinks(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('Kunde ')
        self.cid = db.create_customer(self.cust)['id']
        self.p = self.admin.post('/api/project-master', json={'customer_id': self.cid,
                                                              'name': uniq('P ')}).get_json()

    def task(self, **kw):
        return make_task(self.admin, customer=self.cust, project=self.p['name'], role=self.role, **kw)

    def test_new_task_gets_ids(self):
        t = db.get_task(self.task()['id'])
        self.assertEqual((t['customer_id'], t['project_id']), (self.cid, self.p['id']))

    def test_subtask_gets_ids(self):
        main = self.task()
        sub = self.admin.post('/api/tasks', json={'title': 'Unter', 'role': 'inbox',
                                                  'parent_task_id': main['id']}).get_json()
        self.assertEqual(db.get_task(sub['id'])['project_id'], self.p['id'])

    def test_task_without_project(self):
        t = make_task(self.admin, customer=self.cust, project='', role=self.role)
        t = db.get_task(t['id'])
        self.assertEqual((t['customer_id'], t['project_id']), (self.cid, ''))

    def test_moving_task_relinks(self):
        other = self.admin.post('/api/project-master', json={'customer_id': self.cid,
                                                             'name': uniq('Q ')}).get_json()
        t = self.task()
        r = self.admin.put(f"/api/tasks/{t['id']}", json={'project': other['name']})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(db.get_task(t['id'])['project_id'], other['id'])

    def test_rename_project_and_customer_keep_links(self):
        t = self.task()
        self.admin.put(f"/api/project-master/{self.p['id']}", json={'name': 'Neu benannt'})
        db.update_customer(self.cid, {'name': self.cust + ' GmbH'})
        got = db.get_task(t['id'])
        self.assertEqual((got['customer_id'], got['project_id']), (self.cid, self.p['id']))
        self.assertEqual((got['customer'], got['project']), (self.cust + ' GmbH', 'Neu benannt'))

    def test_rename_by_id_not_by_name(self):
        """Zwei Kunden mit demselben Projektnamen: Umbenennen trifft nur den eigenen."""
        other_cust = uniq('Kunde ')
        ocid = db.create_customer(other_cust)['id']
        self.admin.post('/api/project-master', json={'customer_id': ocid, 'name': self.p['name']})
        mine = self.task()
        theirs = make_task(self.admin, customer=other_cust, project=self.p['name'], role=self.role)
        self.admin.put(f"/api/project-master/{self.p['id']}", json={'name': 'Nur meins'})
        self.assertEqual(db.get_task(mine['id'])['project'], 'Nur meins')
        self.assertEqual(db.get_task(theirs['id'])['project'], self.p['name'])

    def test_project_created_later_links_existing_tasks(self):
        name = uniq('Später ')
        t = make_task(self.admin, customer=self.cust, project='', role=self.role)
        with db.get_conn() as conn:   # Altbestand: Name ohne Stammsatz
            conn.execute("UPDATE tasks SET project=? WHERE id=?", (name, t['id']))
            conn.commit()
        p = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': name}).get_json()
        self.assertEqual(db.get_task(t['id'])['project_id'], p['id'])

    def test_ambiguous_names_are_reported_not_guessed(self):
        dup = uniq('Doppel ')
        a = db.create_customer(dup)['id']
        with db.get_conn() as conn:
            conn.execute("INSERT INTO customers (id, name) VALUES (?, ?)", (uniq('id'), dup))
            conn.commit()
        t = make_task(self.admin, customer=dup, project='', role=self.role)
        self.assertEqual(db.get_task(t['id'])['customer_id'], '')
        rep = self.admin.get('/api/admin/task-links').get_json()
        self.assertIn(dup, rep['ambiguous_customers'])
        self.assertTrue(a)

    def test_ingest_links(self):
        tid = uniq('4712')
        ingest.import_tickets([{'ticket_id': tid, 'title': 'Ingest', 'customer': self.cust,
                                'project': self.p['name']}])
        t = next(x for x in db.get_all_tasks() if x['title'] == 'Ingest' and x['customer'] == self.cust)
        self.assertEqual(t['project_id'], self.p['id'])

    def test_internal_client(self):
        r = self.admin.post('/api/customers', json={'name': uniq('IT-Abteilung '), 'kind': 'internal'})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        c = r.get_json()
        self.assertEqual(db.get_customer(c['id'])['kind'], 'internal')
        p = self.admin.post('/api/project-master', json={'customer_id': c['id'], 'name': 'Intern',
                                                         'budget_hours': 40}).get_json()
        self.assertEqual(db.get_project(p['id'])['budget_hours'], 40)

    def test_bad_kind_rejected(self):
        r = self.admin.post('/api/customers', json={'name': uniq('X '), 'kind': 'lieferant'})
        self.assertEqual(r.status_code, 400)

    def test_default_kind_external(self):
        self.assertEqual(db.get_customer(self.cid)['kind'], 'external')


if __name__ == '__main__':
    unittest.main()
