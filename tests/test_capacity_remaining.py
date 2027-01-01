#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #26: Kapazität aus Restaufwand nach Tagesplanung.

Die Tagesplanung verplant den Restaufwand ab heute; gebuchte Zeit senkt ihn, vergangene
nicht abgearbeitete Tage werden neu eingeplant, und die Lastrechnung (routes._task_load,
Zwilling core.js _taskLoad) rechnet mit dem Restaufwand.
"""
from tests import _helpers  # noqa: F401  (DATA_DIR vor allem anderen)

import unittest
import uuid
from datetime import date, datetime, timedelta

import db
import routes
from tests._helpers import admin_client, make_employee, uniq

_helpers.get_app()   # legt die DB an


def _future(tid):
    heute = date.today().isoformat()
    return round(sum(r['hours'] for r in db.get_task_schedule(tid) if r['date'] >= heute), 2)


_BOOKED = []   # angelegte Zeiteinträge — tearDown räumt sie weg (gemeinsame Test-DB)


def _book(tid, role, hours):
    e = db.create_time_entry(tid, {
        'employee_role': role, 'entry_date': date.today().isoformat(), 'start_time': '',
        'end_time': '', 'hours': hours, 'activity_type': 'Beratung'})
    _BOOKED.append(e['id'])
    return e


def _task(role, hours, **kw):
    return db.create_task({'title': uniq('Aufgabe'), 'status': 'Neu', 'role': role,
                           'estimated_hours': hours, 'created_by': 'test', **kw})


def _open(role):
    return [t for t in db.get_all_tasks() if t['role'] == role]


class RemainingSchedule(unittest.TestCase):
    def setUp(self):
        self.role = make_employee()

    def tearDown(self):
        with db.get_conn() as conn:
            conn.executemany("DELETE FROM time_entries WHERE id=?", [(i,) for i in _BOOKED])
            conn.commit()
        _BOOKED.clear()

    def test_acceptance_80h_with_20h_booked(self):
        """80-h-Aufgabe, über zwei Wochen geplant, 20 h gebucht → 60 h auf den restlichen Tagen."""
        t = _task(self.role, 80)
        self.assertEqual(_future(t['id']), 80)
        days_before = len(db.get_task_schedule(t['id']))
        self.assertGreaterEqual(days_before, 10)   # 8 h/Tag → mindestens zwei Arbeitswochen
        _book(t['id'], self.role, 20)
        self.assertEqual(_future(t['id']), 60)
        far = (date.today() + timedelta(days=120)).isoformat()
        self.assertAlmostEqual(routes._role_load(self.role, _open(self.role), far), 60)
        # die Kürzung nimmt die spätesten Tage weg, der Anfang bleibt stehen
        self.assertLess(len(db.get_task_schedule(t['id'])), days_before)

    def test_deleting_booking_plans_again(self):
        t = _task(self.role, 16)
        e = _book(t['id'], self.role, 6)
        self.assertEqual(_future(t['id']), 10)
        db.delete_time_entry(e['id'])
        self.assertEqual(_future(t['id']), 16)

    def test_manual_remaining_is_planned(self):
        t = _task(self.role, 40)
        db.update_task(t['id'], {'remaining_hours': 12}, username='test')
        self.assertEqual(_future(t['id']), 12)

    def test_subtask_booking_lowers_parent_plan(self):
        parent = _task(self.role, 24)
        sub = db.create_task({'title': uniq('Unter'), 'status': 'Neu', 'role': self.role,
                              'estimated_hours': 0, 'created_by': 'test',
                              'parent_task_id': parent['id']})
        _book(sub['id'], self.role, 4)
        self.assertEqual(_future(parent['id']), 20)

    def test_unworked_past_days_are_replanned(self):
        t = _task(self.role, 16)
        past = (date.today() - timedelta(days=3)).isoformat()
        with db.get_conn() as conn:   # Stand von gestern: 8 h lagen in der Vergangenheit
            conn.execute("DELETE FROM task_day_allocations WHERE task_id=?", (t['id'],))
            conn.execute("INSERT INTO task_day_allocations (id, task_id, role, date, hours, created_at) "
                         "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), t['id'], self.role, past, 8,
                                                  datetime.now().isoformat()))
            conn.execute("INSERT INTO task_day_allocations (id, task_id, role, date, hours, created_at) "
                         "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), t['id'], self.role,
                                                  date.today().isoformat(), 8, datetime.now().isoformat()))
            conn.commit()
        self.assertEqual(_future(t['id']), 8)
        self.assertGreater(db.roll_schedule(force=True), 0)
        self.assertEqual(_future(t['id']), 16)
        self.assertIn(past, [r['date'] for r in db.get_task_schedule(t['id'])])   # Verlauf bleibt
        self.assertEqual(db.roll_schedule(), 0)   # einmal am Tag

    def test_plan_ahead_on_task_list(self):
        t = _task(self.role, 10)
        row = next(x for x in db.get_all_tasks() if x['id'] == t['id'])
        self.assertAlmostEqual(sum(h for _d, h in row['plan_ahead']), 10)
        self.assertTrue(all(d >= date.today().isoformat() for d, _h in row['plan_ahead']))
        tasks = admin_client().get('/api/tasks').get_json()
        self.assertIn('plan_ahead', next(x for x in tasks if x['id'] == t['id']))


class LoadRule(unittest.TestCase):
    def test_due_in_window_counts_full_remaining(self):
        h = (date.today() + timedelta(days=3)).isoformat()
        t = {'estimated_hours': 30, 'booked_hours': 10, 'due_date': h,
             'plan_ahead': [[h, 4]]}
        self.assertEqual(routes._task_load(t, h), 20)

    def test_later_due_counts_planned_share(self):
        d1 = (date.today() + timedelta(days=1)).isoformat()
        d9 = (date.today() + timedelta(days=9)).isoformat()
        t = {'estimated_hours': 16, 'booked_hours': 0, 'due_date': (date.today() + timedelta(days=30)).isoformat(),
             'plan_ahead': [[d1, 8], [d9, 8]]}
        self.assertEqual(routes._task_load(t, (date.today() + timedelta(days=5)).isoformat()), 8)

    def test_unplanned(self):
        h = date.today().isoformat()
        self.assertEqual(routes._task_load({'estimated_hours': 5, 'due_date': ''}, h), 5)
        self.assertEqual(routes._task_load({'estimated_hours': 5, 'due_date': '2999-01-01'}, h), 0)
        self.assertEqual(routes._task_load({'estimated_hours': 5, 'status': 'Erledigt'}, h), 0)


if __name__ == '__main__':
    unittest.main()
