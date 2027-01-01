# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kennzeichen „Neuanforderung" (tasks.change_request): Pflichtangaben, Rechte, Auswertung."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import sqlite3
import unittest
from io import BytesIO

from openpyxl import load_workbook

import db
import ingest
import mcp
from tests._helpers import client_for, make_employee, make_user, uniq
from tests.test_budget_release import Base


class CrBase(Base):
    def cr(self, project, hours=4, **f):
        return self.task(project, hours, change_request=True, **f)

    def post(self, client=None, **body):
        return (client or self.admin).post('/api/tasks', json={'title': uniq('T'), 'role': 'inbox', **body})

    def sub(self, parent, client=None, **f):
        r = self.post(client, parent_task_id=parent['id'], **f)
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def assertCode(self, r, status, code):
        self.assertEqual((r.status_code, r.get_json().get('code')), (status, code))


class RequiredFields(CrBase):
    def test_standalone_needs_project_and_budget(self):
        p = self.project()
        self.assertCode(self.post(change_request=True, estimated_hours=4), 400, 'change_request_project')
        self.assertCode(self.post(change_request=True, customer=self.cust, project=p['name']),
                        400, 'change_request_budget')
        t = self.cr(p, 4)
        self.assertEqual(t['change_request'], 1)
        self.assertCode(self.put(t['id'], estimated_hours=0), 400, 'change_request_budget')
        self.assertCode(self.put(t['id'], project=''), 400, 'change_request_project')
        self.assertEqual(self.put(t['id'], title='Anders').status_code, 200)
        self.assertEqual(self.put(t['id'], project=self.project()['name']).status_code, 200)
        self.assertEqual(self.put(t['id'], change_request='vielleicht').status_code, 400)

    def test_flag_existing_task(self):
        t = self.task(self.project())
        self.assertCode(self.put(t['id'], change_request=True), 400, 'change_request_budget')
        r = self.put(t['id'], change_request=True, estimated_hours=3)
        self.assertEqual((r.status_code, r.get_json()['change_request']), (200, 1))

    def test_subtask_uses_parent_budget(self):
        p = self.project(10)
        parent = self.task(p, 6)
        s = self.sub(parent, change_request=True)
        self.assertEqual((s['change_request'], s['project']), (1, p['name']))
        self.assertEqual(self.put(s['id'], estimated_hours=2).status_code, 200)
        self.assertEqual(self.put(s['id'], estimated_hours=0).status_code, 200)
        self.assertEqual(self.summary(p)['remaining'], 4)
        self.assertEqual(self.book(s['id'], 1).status_code, 201)     # Freigabe der Hauptaufgabe gilt
        self.assertCode(self.put(parent['id'], project=''), 400, 'change_request_project')
        self.assertCode(self.post(parent_task_id=self.task(hours=2)['id'], change_request=True),
                        400, 'change_request_project')

    def test_ingest_cannot_clear_project(self):
        t = self.cr(self.project())
        ingest._update_from_source(db.get_task(t['id']), {'project': ''}, 'Test')
        self.assertEqual(db.get_task(t['id'])['project'], t['project'])


class Rights(CrBase):
    def setUp(self):
        super().setUp()
        self.user = client_for(make_user(employee_role=make_employee()))

    def test_everyone_sets_only_authorised_remove(self):
        p = self.project()
        t = self.cr(p, client=self.user)
        self.assertCode(self.put(t['id'], self.user, change_request=False), 403, 'change_request_denied')
        self.assertCode(self.put(t['id'], self.user, change_request=None), 403, 'change_request_denied')
        self.assertEqual(self.put(t['id'], self.user, change_request=True, title='x').status_code, 200)
        self.assertEqual(self.put(t['id'], change_request=False).get_json()['change_request'], 0)
        planner = client_for(make_user(may_plan=1))
        t = self.cr(p)
        self.assertEqual(self.put(t['id'], planner, change_request=False).status_code, 200)

    def test_owner_of_old_project_counts(self):
        role = make_employee()
        owner = client_for(make_user(employee_role=role))
        own, other = self.project(owner_role=role), self.project()
        t = self.cr(other)
        self.assertCode(self.put(t['id'], owner, project=own['name'], change_request=False),
                        403, 'change_request_denied')
        mine = self.cr(own)
        self.assertEqual(self.put(mine['id'], owner, change_request=False).status_code, 200)
        s = self.sub(self.task(own, 2), change_request=True)
        self.assertEqual(self.put(s['id'], self.user, change_request=False).status_code, 403)
        self.assertEqual(self.put(s['id'], owner, change_request=False).status_code, 200)

    def test_history(self):
        t = self.cr(self.project(), client=self.user)
        self.put(t['id'], change_request=False)
        rows = [h for h in self.admin.get(f"/api/tasks/{t['id']}/history").get_json()
                if 'Nachtrag' in h['action']]
        self.assertEqual([h['action'] for h in rows], ['Nachtrag → nein', 'Nachtrag → ja'])
        self.assertTrue(all(h['username'] and h['created_at'] for h in rows))


class Evaluation(CrBase):
    def test_release_and_project_table(self):
        p = self.project(100)
        self.task(p, 70)
        self.assertEqual(self.cr(p, 10)['budget_released'], 1)       # passt → automatisch frei
        big = self.cr(p, 24)
        self.assertEqual(big['budget_released'], 0)
        self.task(p, 26)                                             # ungekennzeichnet, passt nicht
        s = self.summary(p)
        self.assertEqual(s['distributed'], {'total': 80, 'open': 0, 'requests': {'total': 10, 'open': 0}})
        self.assertEqual((s['requests'], s['over'], s['remaining']),
                         ({'total': 24, 'open': 24}, {'total': 26, 'open': 26}, 20))
        self.put(big['id'], budget_release=True)
        self.assertEqual(self.summary(p)['requests'], {'total': 24, 'open': 0})

    def test_table_without_project_budget(self):
        p = self.project()
        self.task(p, 3)
        self.cr(p, 4)
        s = self.summary(p)
        self.assertEqual((s['budget'], s['over']['total'], s['requests']['total'], s['remaining']), (None, 3, 4, None))

    def test_soll_ist_counts_once_and_exports(self):
        p = self.project(100)
        flagged = self.cr(p, 8)
        self.sub(flagged, change_request=True, estimated_hours=3)    # steckt schon in den 8 h
        plain = self.task(p, 10)
        s = self.sub(plain, change_request=True, estimated_hours=2)
        self.book(s['id'], 1)
        q = {'customer': self.cust, 'project': p['name']}
        d = self.admin.get('/api/soll-ist', query_string=q).get_json()
        cr = d['change_requests']
        self.assertEqual((cr['soll'], cr['ist'], cr['count'], d['totals']['soll']), (10, 1, 2, 18))

        row = next(t for t in d['unassigned']['tasks'] if t['id'] == plain['id'])['subtasks'][0]
        self.assertEqual((row['diff'], row['pct']), (-1, 50.0))

        def cells(url, **args):
            r = self.admin.get(url, query_string=args)
            self.assertEqual(r.status_code, 200)
            return [[c.value for c in row] for row in load_workbook(BytesIO(r.data)).worksheets[0].iter_rows()]
        rows = cells('/api/export/soll-ist', **q)
        self.assertIn(['davon Nachträge (2)', 10, 1], [r[:3] for r in rows])
        self.assertTrue(any(r[1] == f"↳ {s['title']}" and r[7] == 'ja' for r in rows))
        rows = cells('/api/export/project-plan', **q)
        head = next(r for r in rows if 'Nummer' in r)
        col = head.index('Nachtrag')
        self.assertEqual({r[1]: r[col] or '' for r in rows if r[1] in (flagged['title'], plain['title'])},
                         {flagged['title']: 'ja', plain['title']: ''})
        titles = {r[1] for r in cells('/api/export/board', change_request='1', customer=self.cust)}
        self.assertIn(flagged['title'], titles)
        self.assertNotIn(plain['title'], titles)


class McpAndMigration(CrBase):
    def test_mcp(self):
        p = self.project()
        args = {'title': uniq('M'), 'customer': self.cust, 'project': p['name'], 'change_request': True}
        with _helpers.get_app().test_request_context('/mcp'):
            with self.assertRaises(mcp.ToolError):
                mcp._t_create_task(dict(args))
            mcp._t_create_task({**args, 'estimated_hours': 4})
            t = next(x for x in db.get_all_tasks() if x['title'] == args['title'])
            self.assertEqual(t['change_request'], 1)
            for bad in ({'estimated_hours': 0}, {'change_request': False}):
                with self.assertRaises(mcp.ToolError):
                    mcp._t_update_task({'task_id': t['id'], **bad})
            plain = self.task(p, 2)
            mcp._t_update_task({'task_id': plain['id'], 'change_request': True})
        self.assertEqual(db.get_task(plain['id'])['change_request'], 1)

    def test_migration_leaves_existing_tasks_unflagged(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        with db.get_conn() as src:
            for r in src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL "
                                 "AND name NOT LIKE 'sqlite_%'"):
                conn.execute(r['sql'])
        conn.execute('ALTER TABLE tasks DROP COLUMN change_request')
        conn.execute("INSERT INTO tasks (id,title,role,created_at,updated_at) VALUES ('a','A','inbox','2026-01-01','2026-01-01')")
        db._migrate(conn)
        self.assertEqual(conn.execute('SELECT change_request FROM tasks').fetchone()[0], 0)
        conn.close()


if __name__ == '__main__':
    unittest.main()
