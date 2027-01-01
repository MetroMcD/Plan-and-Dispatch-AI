#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regressionstests Welle 4 (Tagesplanung): zentrale Einplanung für ALLE Schreibpfade,
Lock gegen parallele Zuweisungen, sichtbare Teilverplanung (Horizont), Zuweisungs-
Meldungen für MCP/Intake/Import.

Aufruf:  python3 tests/test_schedule_welle4.py      (kein pytest nötig)
Läuft ausschließlich gegen ein Wegwerf-DATA_DIR.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['DATA_DIR'] = tempfile.mkdtemp(prefix='welle4_')
os.environ['SECRET_KEY'] = 'test'

import werkzeug.security as _ws  # noqa: E402
_orig_gen = _ws.generate_password_hash
_ws.generate_password_hash = lambda pw, method='pbkdf2:sha256', **kw: _orig_gen(pw, method='pbkdf2:sha256')

import db   # noqa: E402
from app import create_app  # noqa: E402

db.init_db()
APP = create_app()
APP.config['TESTING'] = True
KEY = 'welle4-test-key'
db.create_api_key('test', hashlib.sha256(KEY.encode()).hexdigest(), KEY[:6])
db.set_settings({'ingest_enabled': '1', 'milestone_auto_assign': '0'})

for role in ('ma1', 'ma2', 'ma3', 'ma4', 'ma5', 'ma6', 'ma7', 'ma8'):
    db.update_employee(role, {'name': role.upper(), 'weekly_hours': 40, 'buffer_pct': 0})
db.update_employee('nocap', {'name': 'NoCap', 'weekly_hours': 0})


def sched_hours(tid):
    return sum(r['hours'] for r in db.get_task_schedule(tid))


def mk(role, hours, **kw):
    return db.create_task({'title': 'x', 'status': 'Neu', 'role': role, 'estimated_hours': hours,
                           'created_by': 'test', **kw})


def mcp_call(name, args):
    r = APP.test_client().post('/mcp', headers={'X-API-Key': KEY}, json={
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': name, 'arguments': args}})
    body = r.get_json()
    return json.loads(body['result']['content'][0]['text']) if 'result' in body else body


class CentralHook(unittest.TestCase):
    def test_create_task_schedules(self):
        t = mk('ma1', 4)
        self.assertAlmostEqual(sched_hours(t['id']), 4)

    def test_inbox_not_scheduled(self):
        t = mk('inbox', 4)
        self.assertEqual(sched_hours(t['id']), 0)

    def test_mcp_create_and_update(self):
        t = mcp_call('create_task', {'title': 'viaMCP', 'assignee': 'ma2', 'estimated_hours': 4})
        self.assertAlmostEqual(sched_hours(t['id']), 4)
        mcp_call('update_task', {'task_id': t['id'], 'estimated_hours': 8})
        self.assertAlmostEqual(sched_hours(t['id']), 8)

    def test_batch_create(self):
        rows = [{'title': f'b{i}', 'role': 'ma3', 'estimated_hours': 2, 'status': 'Neu',
                 'created_by': 't'} for i in range(3)]
        rows.append({'title': 'inb', 'role': 'inbox', 'estimated_hours': 2, 'created_by': 't'})
        created = db.batch_create_tasks(rows)
        got = {c['title']: round(sched_hours(c['id'])) for c in created}
        self.assertEqual(got, {'b0': 2, 'b1': 2, 'b2': 2, 'inb': 0})

    def test_update_role_and_hours(self):
        t = mk('inbox', 0)
        db.update_task(t['id'], {'role': 'ma4', 'estimated_hours': 3})
        self.assertAlmostEqual(sched_hours(t['id']), 3)
        db.update_task(t['id'], {'estimated_hours': 1})          # kürzen
        self.assertAlmostEqual(sched_hours(t['id']), 1)
        db.update_task(t['id'], {'role': 'ma5'})                  # Rollenwechsel
        rows = db.get_task_schedule(t['id'])
        self.assertTrue(rows and all(r['role'] == 'ma5' for r in rows))

    def test_claim_inbox(self):
        t = mk('inbox', 5)
        self.assertEqual(db.claim_inbox_task(t['id'], 'ma6', False), 1)
        self.assertAlmostEqual(sched_hours(t['id']), 5)

    def test_claim_handover(self):
        t = mk('ma7', 6)
        self.assertEqual(db.claim_task_handover(t['id'], 'ma7', '', 'ma8'), 1)
        rows = db.get_task_schedule(t['id'])
        self.assertAlmostEqual(sum(r['hours'] for r in rows), 6)
        self.assertTrue(all(r['role'] == 'ma8' for r in rows))

    def test_idempotent(self):
        t = mk('ma1', 4)
        before = db.get_task_schedule(t['id'])
        db.schedule_task_days(db.get_task(t['id']))
        db.schedule_task_days(db.get_task(t['id']))
        self.assertEqual([r['id'] for r in before],
                         [r['id'] for r in db.get_task_schedule(t['id'])])


class Concurrency(unittest.TestCase):
    def test_parallel_assignments_never_share_a_day(self):
        db.update_employee('par', {'name': 'Par', 'weekly_hours': 40, 'buffer_pct': 0})
        errors, ids = [], []

        def worker():
            try:
                ids.append(mk('par', 8)['id'])
            except Exception as e:   # pragma: no cover
                errors.append(e)

        ts = [threading.Thread(target=worker) for _ in range(12)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertFalse(errors)
        per_day = defaultdict(float)
        for r in db.get_schedule(role='par'):
            per_day[r['date']] += r['hours']
        self.assertEqual(len(ids), 12)
        self.assertTrue(per_day and max(per_day.values()) <= 8 + 1e-6, dict(per_day))
        self.assertEqual(len(per_day), 12)   # 12 × 8 h → 12 verschiedene Tage


class UnscheduledVisible(unittest.TestCase):
    def test_horizon_exhausted_reported(self):
        db.update_employee('big', {'name': 'Big', 'weekly_hours': 40, 'buffer_pct': 0})
        t = mk('big', 10000)
        gaps = db.get_schedule_gaps(role='big')
        self.assertIn(t['id'], gaps)
        g = gaps[t['id']]
        self.assertGreater(g['unscheduled'], 0)
        self.assertAlmostEqual(g['scheduled'] + g['unscheduled'], 10000, places=1)
        self.assertEqual(g['reason'], 'horizon')

    def test_fully_scheduled_no_gap(self):
        t = mk('ma1', 4)
        self.assertNotIn(t['id'], db.get_schedule_gaps(role='ma1'))

    def test_no_capacity_no_gap(self):
        t = mk('nocap', 4)
        self.assertEqual(sched_hours(t['id']), 0)
        self.assertNotIn(t['id'], db.get_schedule_gaps(role='nocap'))

    def test_api_exposes_gaps(self):
        # 1 Wochenstunde → 0,2 h/Tag: 1.000 h passen nie in den 500-Tage-Horizont
        db.update_employee('big2', {'name': 'Big2', 'weekly_hours': 1, 'buffer_pct': 0})
        t = mk('big2', 1000)
        # Admin-Sitzung (Bootstrap-Admin gibt es in der Wegwerf-DB nicht automatisch)
        db.create_user('adm', _ws.generate_password_hash('pw'), is_admin=True)
        user = db.get_user_by_username('adm')
        c = APP.test_client()
        with c.session_transaction() as s:
            s['user_id'] = user['id']
            s['username'] = 'adm'
            s['is_admin'] = 1
            s['sv'] = user.get('session_version', 0)
        r = c.get('/api/task-schedule?role=big2')
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(any(g['task_id'] == t['id'] for g in body['gaps']))
        r = c.put(f"/api/tasks/{t['id']}", json={'priority': 'Hoch'})
        self.assertIn('schedule_gap', r.get_json())


class AssignmentNotifications(unittest.TestCase):
    def test_mcp_create_notifies_assignee(self):
        db.update_employee('ntf', {'name': 'Ntf', 'weekly_hours': 40, 'buffer_pct': 0})
        u = db.create_user('ntfuser', 'x')
        db.update_user(u['id'], {'employee_role': 'ntf'})
        t = mcp_call('create_task', {'title': 'notify me', 'assignee': 'ntf'})
        items = db.get_task_assignments(u['id'])
        self.assertTrue(any(i['task_id'] == t['id'] for i in items))


if __name__ == '__main__':
    unittest.main(verbosity=1)
