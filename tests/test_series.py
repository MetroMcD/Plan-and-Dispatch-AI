# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wiederkehrende Aufgaben (series.py): Termine, feste Tage in der Planung, mitlaufendes Budget,
Kontingent und Verknüpfung mit einer Kalenderserie."""
import json
import unittest
from datetime import date, timedelta
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq
import series

TODAY = date.today()
MON = TODAY + timedelta(days=7 - TODAY.weekday())      # nächster Montag, immer nach heute


def wk(n, day=0):
    return (MON + timedelta(days=7 * n + day)).isoformat()


def days(task_id):
    return {r['date']: round(r['hours'], 2) for r in db.get_task_schedule(task_id) if r['date'] >= TODAY.isoformat()}


def occ(task_id, state='planned'):
    return [r['date'] for r in series.occurrences(task_id) if r['state'] == state]


def log(task_id):
    return ' | '.join(a['action'] for a in db.get_activity(task_id))


def rule(**kw):
    return {'freq': 'weekly', 'weekday': 1, 'hours': 1, 'start_date': MON.isoformat(),
            'end_mode': 'count', 'count': 4, **kw}


class Base(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.anna = make_employee()

    def create(self, r=None, status=201, **kw):
        body = {'title': uniq('Jour fixe'), 'role': self.anna, 'series': r or rule(), **kw}
        res = self.admin.post('/api/tasks', json=body)
        self.assertEqual(res.status_code, status, res.get_json())
        return res.get_json()

    def put(self, t, expect=200, **body):
        res = self.admin.put(f'/api/tasks/{t["id"]}', json=body)
        self.assertEqual(res.status_code, expect, res.get_json())
        return res.get_json()

    def task(self, tid):
        return db.get_task(tid)

    def listed(self, tid):
        return next(t for t in db.get_all_tasks() if t['id'] == tid)

    def book(self, t, day, hours=1):
        db.create_time_entry(t['id'], {'entry_date': day, 'employee_role': self.anna, 'start_time': '',
                                       'end_time': '', 'hours': hours, 'activity_type': 'Beratung'}, 'x', '')

    def project(self, budget=None, go_live='', owner=''):
        cid = db.create_customer(uniq('Kunde'))['id']
        p = self.admin.post('/api/project-master', json={
            'customer_id': cid, 'name': uniq('Projekt'), 'go_live': go_live, 'owner_role': owner}).get_json()
        if budget is not None:
            db.set_project_budget(p['id'], budget, 'x', '')
        return {'id': p['id'], 'customer': db.get_customer(cid)['name'], 'project': p['name']}


class Rules(Base):
    def test_dates_of_each_rhythm(self):
        r = {'weekday': 3, 'start_date': '2026-01-01', 'freq': 'weekly'}
        self.assertEqual(list(series.rule_dates(r, '2026-01-21')), ['2026-01-07', '2026-01-14', '2026-01-21'])
        r['freq'] = 'biweekly'
        self.assertEqual(list(series.rule_dates(r, '2026-02-04')), ['2026-01-07', '2026-01-21', '2026-02-04'])
        r['freq'] = 'monthly'                                 # erster Mittwoch im Monat
        self.assertEqual(list(series.rule_dates(r, '2026-04-30')),
                         ['2026-01-07', '2026-02-04', '2026-03-04', '2026-04-01'])
        r['start_date'] = '2026-01-28'                        # vierter Mittwoch
        self.assertEqual(list(series.rule_dates(r, '2026-04-30')),
                         ['2026-01-28', '2026-02-25', '2026-03-25', '2026-04-22'])
        r.update(start_date='2026-04-29')                     # fünfter = letzter
        self.assertEqual(list(series.rule_dates(r, '2026-07-31')),
                         ['2026-04-29', '2026-05-27', '2026-06-24', '2026-07-29'])

    def test_invalid_rules_are_rejected_before_saving(self):
        n = len(db.get_all_tasks())
        for bad in ({'weekday': 9}, {'hours': 0}, {'hours': 'NaN'}, {'freq': 'x'}, {'count': 0},
                    {'end_mode': 'date', 'end_date': ''}, {'end_mode': 'date', 'end_date': TODAY.isoformat()},
                    {'start_date': 'x'}, {'budget_mode': 'quota'}, {'count': 400, 'hours': 24}):
            self.create(rule(**bad), status=400)
        self.create('x', status=400)
        self.create(rule(end_mode='project'), status=400)      # kein Projekt, kein Enddatum
        self.create(role='inbox', status=400)
        parent = make_task(self.admin, role=self.anna)
        self.create(parent_task_id=parent['id'], status=400)
        self.assertEqual(len(db.get_all_tasks()), n + 1)

    def test_chained_tasks_and_series_exclude_each_other(self):
        a, b = make_task(self.admin, role=self.anna), make_task(self.admin, role=self.anna)
        url = f'/api/tasks/{b["id"]}/dependencies'
        self.assertEqual(self.admin.post(url, json={'predecessor_id': a['id']}).status_code, 201)
        self.put(a, expect=400, series=rule())
        self.assertFalse(self.task(a['id'])['recurring'])
        s = self.create()
        self.assertGreaterEqual(self.admin.post(url, json={'predecessor_id': s['id']}).status_code, 400)

    def test_preview(self):
        res = self.admin.post('/api/series/preview', json={'role': self.anna, 'series': rule(count=3, hours=2)})
        out = res.get_json()
        self.assertEqual((out['count'], out['hours'], out['first'], out['last']), (3, 6, wk(0), wk(2)))


class Planning(Base):
    def test_series_is_one_task_with_fixed_days(self):
        t = self.create()
        cur = self.listed(t['id'])
        self.assertEqual(days(t['id']), {wk(i): 1 for i in range(4)})
        self.assertEqual((cur['due_date'], cur['estimated_hours'], cur['remaining_hours']), (wk(0), 4, 4))
        self.assertEqual((cur['series']['done'], cur['series']['total'], cur['series']['next']), (0, 4, wk(0)))
        self.assertEqual(db.get_schedule_gaps(task_ids=[t['id']]), {})

    def test_other_tasks_make_room_and_stay_complete(self):
        # der Tag ist voll, bevor die Serie kommt
        emp_day = 40 / 5
        other = make_task(self.admin, role=self.anna, estimated_hours=emp_day * 15)
        before = sum(days(other['id']).values())
        t = self.create()
        cap = db._daily_rate(db.get_employees()[self.anna])
        for d in (wk(0), wk(1)):
            self.assertLessEqual(days(other['id']).get(d, 0) + days(t['id'])[d], cap + 0.01)
        self.assertAlmostEqual(sum(days(other['id']).values()), before, places=1)

    def test_rebuild_keeps_series_in_place(self):
        t = self.create(priority='Niedrig')
        other = make_task(self.admin, role=self.anna, estimated_hours=60, priority='Kritisch')
        db.reschedule_role(self.anna)
        cap = db._daily_rate(db.get_employees()[self.anna])
        self.assertEqual(days(t['id']), {wk(i): 1 for i in range(4)})
        self.assertLessEqual(days(other['id'])[wk(0)], cap - 1 + 0.01)

    def test_load_counts_only_dates_in_window(self):
        import routes
        t = self.create(rule(count=20))
        horizon = (TODAY + timedelta(days=13)).isoformat()
        self.assertLessEqual(routes._task_load(self.listed(t['id']), horizon), 2)

    def test_holiday_and_absence(self):
        db.create_absence(self.anna, wk(1), wk(1))
        skip = self.create()
        self.assertEqual(occ(skip['id']), [wk(0), wk(2), wk(3)])
        self.assertEqual(skip['estimated_hours'], 3)
        move = self.create(rule(on_absence='move'))
        self.assertEqual(occ(move['id']), [wk(0), wk(1, 1), wk(2), wk(3)])
        # spätere Abwesenheit: Prognose sinkt, Budget bleibt
        a = db.create_absence(self.anna, wk(2), wk(2))
        self.assertEqual(occ(skip['id']), [wk(0), wk(3)])
        cur = self.task(skip['id'])
        self.assertEqual((cur['estimated_hours'], cur['remaining_hours']), (3, 2))
        db.delete_absence(a['id'])
        self.assertEqual(occ(skip['id']), [wk(0), wk(2), wk(3)])

    def test_single_occurrence(self):
        t = self.create()
        o = series.occurrences(t['id'])
        url = f'/api/tasks/{t["id"]}/series/'
        self.assertEqual(self.admin.patch(url + o[0]['id'], json={'date': wk(0, 2), 'hours': 2.5}).status_code, 200)
        self.assertEqual(self.admin.patch(url + o[1]['id'], json={'state': 'cancelled'}).status_code, 200)
        self.assertEqual(self.admin.patch(url + o[1]['id'], json={'hours': 0}).status_code, 400)
        self.assertEqual(self.admin.patch(url + 'x', json={'hours': 1}).status_code, 404)
        db.roll_schedule(force=True)                       # Änderungen bleiben
        self.assertEqual(days(t['id']), {wk(0, 2): 2.5, wk(2): 1, wk(3): 1})
        cur = self.task(t['id'])
        self.assertEqual((cur['due_date'], cur['remaining_hours'], cur['estimated_hours']), (wk(0, 2), 4.5, 4))
        self.assertIn('entfällt', log(t['id']))

    def test_passed_dates_do_not_roll_forward(self):
        t = self.create()
        self.book({'id': t['id']}, wk(0), 1.5)
        later = MON + timedelta(days=8)                    # zweiter Termin ist vorbei und nicht gebucht

        class Later(date):
            @classmethod
            def today(cls):
                return cls(later.year, later.month, later.day)
        with mock.patch.object(db, 'date', Later), mock.patch.object(series, 'date', Later):
            db.roll_schedule(force=True)
            cur, s = self.task(t['id']), series.summaries([t['id']])[t['id']]
            self.assertEqual((cur['due_date'], cur['remaining_hours']), (wk(2), 2))
            self.assertEqual((s['done'], s['total'], s['unbooked']), (2, 4, 1))
            self.assertEqual(cur['estimated_hours'], 4)
            self.assertEqual(db.task_figures(cur, 1.5)['forecast'], 3.5)

    def test_close_reopen_hand_over_and_remove(self):
        t, ben = self.create(), make_employee()
        self.put(t, status='Erledigt')
        self.assertEqual(days(t['id']), {})
        self.put(t, status='Neu')
        self.assertEqual(len(days(t['id'])), 4)
        db.create_absence(ben, wk(0), wk(0))
        self.put(t, role=ben)
        self.assertEqual(sorted(days(t['id'])), [wk(1), wk(2), wk(3)])
        self.assertEqual({r['role'] for r in db.get_task_schedule(t['id'])}, {ben})
        cur = self.put(t, series=None)
        self.assertEqual((cur['recurring'], cur['remaining_hours']), (0, None))
        self.assertEqual(series.occurrences(t['id']), [])
        db.delete_task(t['id'])

    def test_series_owns_its_fields(self):
        t = self.create()
        out = self.put(t, due_date=wk(3), estimated_hours=99, title='Neu')
        self.assertEqual(sorted(out['ignored_fields']), ['due_date', 'estimated_hours'])
        cur = self.task(t['id'])
        self.assertEqual((cur['title'], cur['due_date'], cur['estimated_hours']), ('Neu', wk(0), 4))

    def test_change_rule(self):
        t = self.create()
        self.put(t, series=rule(weekday=3, hours=2))
        self.assertEqual(days(t['id']), {wk(i, 2): 2 for i in range(4)})
        self.assertEqual(self.task(t['id'])['estimated_hours'], 8)

    def test_other_users_cannot_see_it(self):
        t = self.create()
        own = make_employee()
        team = make_user(employee_role=own, vis_scope='self')
        c = client_for(team)
        self.assertEqual(c.get(f'/api/tasks/{t["id"]}/series').status_code, 404)
        self.assertEqual(c.patch(f'/api/tasks/{t["id"]}/series/x', json={}).status_code, 404)


class Budget(Base):
    def setUp(self):
        super().setUp()
        self.owner = make_employee()
        self.owner_user = make_user(employee_role=self.owner)
        self.p = self.project(budget=10, go_live=wk(3), owner=self.owner)

    def series(self, **kw):
        return self.create(rule(end_mode='project', **kw), customer=self.p['customer'], project=self.p['project'])

    def notices(self):
        uid = self.owner_user['id'] if isinstance(self.owner_user, dict) else self.owner_user
        return [json.loads(n['detail']) for n in db.get_notices(uid) if n['kind'] == 'series']

    def test_budget_follows_go_live(self):
        t = self.series()
        self.assertEqual((t['estimated_hours'], t['budget_released']), (4, 1))
        db.set_project_golive(self.p['id'], go_live=wk(7), username='x')
        cur = self.task(t['id'])
        self.assertEqual((cur['estimated_hours'], cur['budget_approved_hours'], len(days(t['id']))), (8, 8, 8))
        n = self.notices()[-1]
        self.assertEqual((n['type'], n['old_hours'], n['new_hours'], n['open']), ('end', 4, 8, 0))
        self.assertIn('Serie läuft bis', log(t['id']))
        # mehr, als das Projekt hergibt: wartet als Erweiterung
        db.set_project_golive(self.p['id'], go_live=wk(13), username='x')
        cur = self.task(t['id'])
        self.assertEqual((cur['estimated_hours'], cur['budget_approved_hours']), (14, 8))
        self.assertEqual(self.notices()[-1]['open'], 6)
        # früher: Stunden werden frei
        db.set_project_golive(self.p['id'], go_live=wk(1), username='x')
        self.assertEqual(self.task(t['id'])['budget_approved_hours'], 2)
        rest = db.project_budget_summary(self.p['customer'], self.p['project'])['remaining']
        self.assertEqual(rest, 8)

    def test_go_live_plan_leaves_series_alone_and_no_date_keeps_end(self):
        t = self.series()
        plan = db.golive_plan(self.p['id'], wk(7))
        self.assertNotIn(t['id'], [r['id'] for r in plan['tasks']])
        db.set_project_golive(self.p['id'], go_live='', username='x')
        self.assertEqual(len(days(t['id'])), 4)

    def test_existing_bookings_belong_to_budget(self):
        t = make_task(self.admin, role=self.anna, estimated_hours=2)
        self.book(t, TODAY.isoformat(), 2)
        self.put(t, series=rule())
        self.assertEqual(self.task(t['id'])['estimated_hours'], 6)

    def test_quota(self):
        t = self.series(budget_mode='quota', quota_hours=2.5)
        s = self.listed(t['id'])['series']
        self.assertEqual((t['estimated_hours'], s['reach'], s['short']), (2.5, wk(1), True))
        db.set_project_golive(self.p['id'], go_live=wk(5), username='x')
        self.assertEqual(self.task(t['id'])['estimated_hours'], 2.5)
        db.roll_schedule(force=True)
        db.roll_schedule(force=True)
        self.assertEqual([n['type'] for n in self.notices()], ['quota'])
        self.put(t, estimated_hours=20)                     # Kontingent darf von Hand wachsen
        self.assertFalse(self.listed(t['id'])['series']['short'])


class Calendar(Base):
    def test_linked_series_sets_days_and_hours(self):
        t = self.create(rule(count=12))
        end = TODAY + timedelta(days=59)
        # Kalender: Dienstag statt Montag, 2 h; dritte Woche gestrichen; ein Zusatztermin
        events = [(wk(i, 1), 2) for i in range(12) if i != 2 and wk(i, 1) <= end.isoformat()] + [(wk(0, 4), 1)]
        with db.get_conn() as conn:
            conn.execute("INSERT INTO calendar_connections (user_id, role, kind, account, secret, last_ok_at) "
                         "VALUES ('u',?,'google','a','', ?)", (self.anna, TODAY.isoformat() + 'T08:00:00'))
            cols = [r[1] for r in conn.execute('PRAGMA table_info(calendar_events)')]
            cid = conn.execute('SELECT max(id) FROM calendar_connections').fetchone()[0]
            for n, (d, h) in enumerate(events):
                row = {'connection_id': cid, 'role': self.anna, 'uid': f'e{n}', 'series': 'S', 'start': f'{d}T09:00',
                       'end': f'{d}T{9 + h:02d}:00', 'all_day': 0, 'subject': 'JF', 'status': 'busy', 'private': 0,
                       'own': 0}
                row = {k: v for k, v in row.items() if k in cols}
                conn.execute(f"INSERT INTO calendar_events ({','.join(row)}) VALUES ({','.join('?' * len(row))})",
                             list(row.values()))
            conn.commit()
        db.set_calendar_link(self.anna, 'e0', 'S', t['id'], True)
        db.rebuild_calendar_loss()
        d = days(t['id'])
        self.assertEqual((d[wk(0, 1)], d[wk(0, 4)], d[wk(1, 1)]), (2, 1, 2))
        self.assertNotIn(wk(0), d)
        self.assertNotIn(wk(2), d)
        self.assertNotIn(wk(2, 1), d)
        beyond = [x for x in d if x > end.isoformat()]
        self.assertTrue(beyond and all(date.fromisoformat(x).weekday() == 0 and d[x] == 1 for x in beyond))
        self.assertEqual(self.task(t['id'])['estimated_hours'], 12)      # Budget folgt der Regel
        db.set_calendar_link(self.anna, 'e0', 'S', '', True)
        db.rebuild_calendar_loss()
        self.assertEqual(days(t['id']), {wk(i): 1 for i in range(12)})


if __name__ == '__main__':
    unittest.main()
