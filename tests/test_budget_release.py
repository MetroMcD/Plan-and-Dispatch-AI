# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Budgetfreigabe: Regelwerk (db.apply_budget_rules), Rechte, Buchungssperre, Historie, Migration."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import hashlib
import sqlite3
import unittest

import config
import db
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('Kunde ')
        self.cid = db.create_customer(self.cust)['id']
        db.set_settings({'time_unreleased_mode': ''})

    def project(self, budget=None, **extra):
        r = self.admin.post('/api/project-master', json={
            'customer_id': self.cid, 'name': uniq('Projekt '), 'budget_hours': budget, **extra})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def task(self, project=None, hours=0, client=None, **f):
        if project:
            f.update(customer=self.cust, project=project['name'])
        return make_task(client or self.admin, budget_released=False, estimated_hours=hours, **f)

    def put(self, tid, client=None, **body):
        return (client or self.admin).put(f'/api/tasks/{tid}', json=body)

    def summary(self, p):
        return self.admin.get(f"/api/project-master/{p['id']}/budget").get_json()

    def book(self, tid, hours=1, client=None):
        return (client or self.admin).post(f'/api/tasks/{tid}/time-entries', json={
            'entry_date': '2024-03-04', 'employee_role': self.role, 'hours': hours,
            'activity_type': config.ACTIVITY_TYPES[0]})


class Rules(Base):
    def assertBudget(self, tid, released, approved, covered):
        t = db.get_task(tid)
        self.assertEqual((bool(t['budget_released']), t['budget_approved_hours'], t['budget_project_hours']),
                         (released, approved, covered))

    def test_single_task_needs_release(self):
        t = self.task(hours=4)
        self.assertBudget(t['id'], False, 0, 0)
        r = self.put(t['id'], budget_release=True).get_json()
        self.assertEqual((r['budget_released'], r['budget_approved_hours'], r['budget_release_source']), (1, 4, 'user'))
        self.assertTrue(r['budget_released_by'] and r['budget_released_by_id'] and r['budget_released_at'])

    def test_create_with_release(self):
        self.assertEqual(self.task(hours=4, budget_release=True)['budget_released'], 1)

    def test_project_without_budget(self):
        self.assertBudget(self.task(self.project(), 4)['id'], False, 0, 0)

    def test_fits_then_too_big(self):
        p = self.project(10)
        self.assertBudget(self.task(p, 6)['id'], True, 6, 6)
        big = self.task(p, 8)
        self.assertBudget(big['id'], False, 0, 0)
        s = self.summary(p)
        self.assertEqual((s['distributed']['total'], s['distributed']['open']), (6, 0))
        self.assertEqual(s['over'], {'total': 8, 'open': 8})
        self.assertEqual(s['requests'], {'total': 0, 'open': 0})
        self.assertEqual(s['remaining'], 4)
        # auch freigegeben bleibt sie über dem Projektbudget und verbraucht nichts davon
        self.put(big['id'], budget_release=True)
        s = self.summary(p)
        self.assertEqual((s['over'], s['remaining']), ({'total': 8, 'open': 0}, 4))

    def test_zero_hours(self):
        p = self.project(5)
        t = self.task(p, 0)
        self.assertBudget(t['id'], True, 0, 0)
        self.put(t['id'], estimated_hours=3)
        self.assertBudget(t['id'], True, 3, 3)
        t2 = self.task(p, 0)
        self.put(t2['id'], estimated_hours=8)      # passt nicht: automatische Freigabe entfällt
        self.assertBudget(t2['id'], False, 0, 0)
        self.assertFalse(self.task(self.project(0), 0)['budget_released'])

    def test_increase_without_budget_is_open_extension(self):
        t = self.task(hours=4, budget_release=True)
        self.put(t['id'], estimated_hours=10)
        self.assertBudget(t['id'], True, 4, 0)
        self.put(t['id'], budget_release=True)
        self.assertBudget(t['id'], True, 10, 0)
        texts = [h['action'] for h in self.admin.get(f"/api/tasks/{t['id']}/history").get_json() if h['budget']]
        self.assertEqual(texts, ['Budgeterweiterung freigegeben: +6 h (gesamt 10 h)',
                                 'Budgeterweiterung angefordert: +6 h (freigegeben sind 4 h)',
                                 'Aufwand → 10 h', 'Budget freigegeben: 4 h'])

    def test_increase_within_project_budget(self):
        p = self.project(10)
        t = self.task(p, 4)
        self.put(t['id'], estimated_hours=9)
        self.assertBudget(t['id'], True, 9, 9)
        self.put(t['id'], estimated_hours=12)      # Rest 1 h, Bedarf 3 h → ganz offen
        self.assertBudget(t['id'], True, 9, 9)
        self.assertEqual(self.summary(p)['over'], {'total': 3, 'open': 3})

    def test_decrease_returns_budget(self):
        p = self.project(10)
        t = self.task(p, 8)
        self.put(t['id'], estimated_hours=3)
        self.assertBudget(t['id'], True, 3, 3)
        self.assertEqual(self.summary(p)['remaining'], 7)

    def test_project_change(self):
        a, b = self.project(10), self.project(2)
        auto = self.task(a, 4)
        self.put(auto['id'], project=b['name'])
        self.assertBudget(auto['id'], False, 0, 0)
        self.assertEqual(self.summary(a)['remaining'], 10)
        self.put(auto['id'], project=a['name'])
        self.assertBudget(auto['id'], True, 4, 4)
        manual = self.task(hours=4, budget_release=True, customer=self.cust)
        self.put(manual['id'], project=b['name'])
        self.assertBudget(manual['id'], True, 4, 0)

    def test_revoke_keeps_project_share(self):
        p = self.project(10)
        t = self.task(p, 4)
        self.put(t['id'], budget_release=False)
        self.assertBudget(t['id'], False, 0, 4)
        s = self.summary(p)
        self.assertEqual((s['distributed']['total'], s['distributed']['open'], s['remaining']), (4, 4, 6))

    def test_batch_import_runs_out_midway(self):
        p = self.project(10)
        rows = [{'title': uniq('Z'), 'customer': self.cust, 'project': p['name'], 'estimated_hours': h}
                for h in (6, 6, 4)]
        out = db.batch_create_tasks(rows)
        by = {t['title']: t['budget_released'] for t in out}
        self.assertEqual([by[r['title']] for r in rows], [1, 0, 1])

    def test_subtask_does_not_count(self):
        p = self.project(10)
        t = self.task(p, 4)
        s = self.task(p, 5, parent_task_id=t['id'])
        self.assertBudget(s['id'], False, 0, 0)
        self.assertEqual(self.summary(p)['remaining'], 6)
        self.assertEqual(self.put(s['id'], budget_release=True).status_code, 400)

    def test_raising_project_budget_is_logged_not_retroactive(self):
        p = self.project(1)
        t = self.task(p, 4)
        r = self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': '50,5'})
        self.assertEqual(r.get_json()['budget_hours'], 50.5)
        self.assertBudget(t['id'], False, 0, 0)
        self.assertTrue(self.summary(p)['last_change']['username'])


class Rights(Base):
    def test_protected_fields_ignored(self):
        u = client_for(make_user(employee_role=self.role))
        t = self.task(hours=4)
        self.put(t['id'], u, budget_released=1, budget_approved_hours=99, budget_project_hours=4)
        self.assertFalse(db.get_task(t['id'])['budget_released'])

    def test_who_may_release(self):
        p = self.project(None, owner_role=self.role)
        for kw, ok in (({}, False), ({'may_plan': 1}, True), ({'employee_role': self.role}, True),
                       ({'employee_role': self.role, 'read_only': 1}, False)):
            with self.subTest(kw=kw):
                t = self.task(p, 4)
                c = client_for(make_user(**kw))
                prev = c.get('/api/budget-release/preview', query_string={
                    'customer': self.cust, 'project': p['name']}).get_json()
                self.assertEqual(prev['may_release'], ok)
                r = self.put(t['id'], c, budget_release=True, title='neu')
                self.assertEqual(r.status_code, 200 if ok else 403)
                self.assertEqual(db.get_task(t['id'])['title'] == 'neu', ok)   # 403 schreibt gar nichts

    def test_invalid_value(self):
        self.assertEqual(self.put(self.task()['id'], budget_release='ja').status_code, 400)

    def test_project_budget_only_planner(self):
        p = self.project(10)
        c = client_for(make_user(employee_role=self.role, may_edit_master_data=1))
        base = {'name': p['name'], 'sort_order': 0}
        url = f"/api/project-master/{p['id']}"
        unchanged = c.put(url, json={**base, 'budget_hours': 10})
        self.assertEqual(unchanged.status_code, 200)
        self.assertEqual(c.put(url, json={**base, 'budget_hours': 99}).status_code, 403)
        self.assertEqual(c.put(url, json=base).get_json()['budget_hours'], 10)

    def test_project_budget_validation(self):
        p = self.project(10)
        for bad in (-1, 'abc', 'nan', 100001):
            r = self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': bad})
            self.assertEqual(r.status_code, 400, bad)
        r = self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': ''})
        self.assertIsNone(r.get_json()['budget_hours'])


class TimeGate(Base):
    """Die Sperre gilt für Projektaufgaben; Aufgaben ohne Projekt und Ad-hoc-Aufgaben sind
    immer buchbar (Issue #22, test_budget_clarification)."""
    def task(self, project=None, hours=0, client=None, **f):
        if project is None and not f.get('parent_task_id'):
            project = self.project()   # ohne Projektbudget → keine automatische Freigabe
        return super().task(project, hours, client, **f)

    def mode(self, m):
        r = self.admin.put('/api/admin/time-settings', json={'time_unreleased_mode': m})
        self.assertEqual((r.status_code, r.get_json().get('time_unreleased_mode')), (200, m))

    def test_settings(self):
        self.admin.put('/api/admin/time-settings', json={'time_budget_pct': 15})
        got = self.admin.get('/api/admin/time-settings').get_json()
        self.assertEqual({k: got[k] for k in ('time_budget_pct', 'time_unreleased_mode')},
                         {'time_budget_pct': 15, 'time_unreleased_mode': 'block'})
        self.mode('warn')
        self.assertEqual(self.admin.get('/api/admin/time-settings').get_json()['time_budget_pct'], 15)
        self.assertEqual(self.admin.put('/api/admin/time-settings',
                                        json={'time_unreleased_mode': 'x'}).status_code, 400)
        self.admin.put('/api/admin/time-settings', json={'time_budget_pct': 0})

    def test_three_modes_including_subtask(self):
        t = self.task(hours=8)
        s = self.task(hours=2, parent_task_id=t['id'])
        for tid in (t['id'], s['id']):
            self.mode('block')
            r = self.book(tid)
            self.assertEqual((r.status_code, r.get_json()['code']), (409, 'budget_not_released'))
            self.assertTrue(r.get_json()['error'])
            self.assertEqual(self.admin.get(f'/api/tasks/{tid}/time-entries').get_json()['release_gate'], 'block')
            self.mode('warn')
            r = self.book(tid)
            self.assertEqual(r.status_code, 201)
            self.assertTrue(r.get_json()['budget_warning'])
            self.mode('allow')
            self.assertNotIn('budget_warning', self.book(tid, 0.25).get_json())
        self.mode('block')
        self.put(t['id'], budget_release=True)
        self.assertEqual(self.book(s['id'], 0.25).status_code, 201)

    def test_edit_in_block_mode(self):
        self.mode('warn')
        t = self.task(hours=8)
        e = self.book(t['id'], 2).get_json()
        self.mode('block')
        url = f"/api/time-entries/{e['id']}"
        self.assertEqual(self.admin.put(url, json={'hours': 3}).status_code, 409)
        self.assertEqual(self.admin.put(url, json={'hours': 1, 'text': 'kürzer'}).status_code, 200)
        self.assertEqual(self.admin.delete(url).status_code, 200)

    def test_open_extension_checks_approved_hours(self):
        t = self.task(hours=4, budget_release=True)
        self.put(t['id'], estimated_hours=10)
        self.assertEqual(self.book(t['id'], 4).status_code, 201)
        r = self.book(t['id'], 1)
        self.assertEqual(r.status_code, 409)
        self.assertEqual((r.get_json()['budget_exceeded'], r.get_json()['budget']), (True, 4))
        self.put(t['id'], budget_release=True)
        self.assertEqual(self.book(t['id'], 1).status_code, 201)

    def test_mcp_is_blocked_too(self):
        raw = uniq('mcp-key')
        db.create_api_key('b', hashlib.sha256(raw.encode()).hexdigest(), raw[:6])
        t = self.task(hours=8)
        r = _helpers.get_app().test_client().post('/mcp', headers={'X-API-Key': raw}, json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
                'name': 'book_time', 'arguments': {'task_id': t['id'], 'employee': self.role, 'hours': 1}}})
        self.assertIn('nicht freigegeben', r.get_data(as_text=True))
        self.assertEqual(db.get_time_entries(t['id']), [])


class HistoryAndMigration(Base):
    def test_history(self):
        t = self.task(self.project(10), 4)
        h = self.admin.get(f"/api/tasks/{t['id']}/history").get_json()
        self.assertEqual(h[-1]['action'], 'Aufgabe erstellt')
        self.assertFalse(h[-1]['budget'])
        self.assertIn('automatisch freigegeben', h[0]['action'])
        self.assertTrue(h[0]['budget'] and h[0]['username'] and h[0]['created_at'])
        self.assertEqual(self.admin.get('/api/tasks/gibtsnicht/history').status_code, 404)

    def test_migration_releases_existing_tasks_once(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        with db.get_conn() as src:
            for r in src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL "
                                 "AND name NOT LIKE 'sqlite_%'"):
                conn.execute(r['sql'])
        for c in [r[1] for r in conn.execute('PRAGMA table_info(tasks)') if r[1].startswith('budget_')]:
            conn.execute(f'ALTER TABLE tasks DROP COLUMN {c}')
        conn.execute('ALTER TABLE projects DROP COLUMN budget_hours')
        ins = ("INSERT INTO tasks (id,title,role,customer,project,estimated_hours,parent_task_id,created_at,updated_at) "
               "VALUES (?,?,'inbox',?,?,?,?,'2026-01-01','2026-01-01')")
        conn.execute(ins, ('a', 'A', 'K', 'P', 5, ''))
        conn.execute(ins, ('b', 'B', '', '', 3, ''))
        conn.execute(ins, ('c', 'C', 'K', 'P', 2, 'a'))
        db._migrate(conn)
        q = ("SELECT id, budget_released r, budget_approved_hours a, budget_project_hours p, "
             "budget_release_source s FROM tasks ORDER BY id")
        want = [('a', 1, 5, 5, 'legacy'), ('b', 1, 3, 0, 'legacy'), ('c', 0, 0, 0, '')]
        self.assertEqual([tuple(r) for r in conn.execute(q)], want)
        conn.execute("UPDATE tasks SET budget_released=0 WHERE id='b'")
        db._migrate(conn)
        self.assertEqual(conn.execute("SELECT budget_released FROM tasks WHERE id='b'").fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
