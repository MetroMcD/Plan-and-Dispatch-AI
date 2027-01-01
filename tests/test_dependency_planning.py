# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verkettung verbindlich planen: ein Nachfolger liegt nie vor seinem Vorgänger — in Fristen und
Tagesplanung, über alle Schreibwege. Termine liegen in einer festen Woche in der Zukunft."""
import json
import unittest
import uuid
from datetime import date, timedelta

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq
import ingest

_MO = date.today() + timedelta(days=28 - date.today().weekday())
MO, DI, MI, DO, FR = ((_MO + timedelta(days=i)).isoformat() for i in range(5))
MO2, DI2 = ((_MO + timedelta(days=i)).isoformat() for i in (7, 8))


def put_days(task_id, role, *days):
    """Tagesplanung einer Aufgabe festlegen, wie sie vor dem Test bestand."""
    with db.get_conn() as conn:
        conn.execute('DELETE FROM task_day_allocations WHERE task_id=?', (task_id,))
        for d, h in days:
            conn.execute('INSERT INTO task_day_allocations (id, task_id, role, date, hours, created_at) '
                         'VALUES (?,?,?,?,?,?)', (str(uuid.uuid4()), task_id, role, d, h, 'x'))
        conn.commit()


def days(task_id):
    return [(r['date'], round(r['hours'], 2)) for r in db.get_task_schedule(task_id)]


def due(task_id):
    return db.get_task(task_id)['due_date']


def log(task_id):
    return ' | '.join(a['action'] for a in db.get_activity(task_id))


class Base(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.anna, self.ben = make_employee(), make_employee()

    def task(self, **kw):
        kw.setdefault('role', self.anna)
        return make_task(self.admin, **kw)

    def link(self, *chain):
        for p, s in zip(chain, chain[1:]):
            r = self.admin.post(f'/api/tasks/{s["id"]}/dependencies', json={'predecessor_id': p['id']})
            self.assertEqual(r.status_code, 201)
        return r.get_json()

    def put(self, task, client=None, **body):
        return (client or self.admin).put(f'/api/tasks/{task["id"]}', json=body)

    def pred_on(self, hours, day=MO, **kw):
        """Vorgänger, der an `day` fällig und (bis zu 8 h je Tag) verplant ist."""
        t = self.task(estimated_hours=hours, due_date=day, **kw)
        put_days(t['id'], t['role'], (day, hours))
        return t


class SameDay(Base):
    def check(self, pred_h, succ_h, role, expected_days, earliest):
        p = self.pred_on(pred_h)
        s = self.task(role=role)
        self.link(p, s)
        self.assertEqual(self.put(s, estimated_hours=succ_h).status_code, 200)
        self.assertEqual(days(s['id']), expected_days)
        self.assertEqual(db.dependency_min_due(s['id'])['earliest'], earliest)

    def test_examples_for_two_people(self):
        self.check(4, 4, self.ben, [(MO, 4)], MO)
        self.ben = make_employee()
        self.check(6, 4, self.ben, [(MO, 2), (DI, 2)], DI)
        self.ben = make_employee()
        self.check(8, 4, self.ben, [(DI, 4)], DI)

    def test_examples_for_one_person(self):
        for pred_h, exp, low in ((4, [(MO, 4)], MO), (6, [(MO, 2), (DI, 2)], DI), (8, [(DI, 4)], DI)):
            self.anna = make_employee()
            self.check(pred_h, 4, self.anna, exp, low)

    def test_share_of_day_with_different_capacity(self):
        ben = make_employee(weekly_hours=20)        # 4 h je Tag
        self.check(4, 4, ben, [(MO, 2), (DI, 2)], DI)

    def test_weekend_holiday_absence(self):
        with_holiday = db.create_holiday(MO2, uniq('Feiertag'))
        try:
            db.create_absence(self.ben, DI2, DI2)
            p = self.pred_on(8, FR)
            s = self.task(role=self.ben)
            self.link(p, s)
            self.put(s, estimated_hours=2)
            mi2 = (_MO + timedelta(days=9)).isoformat()
            self.assertEqual(days(s['id']), [(mi2, 2)])
            self.assertEqual(db.dependency_min_due(s['id'])['earliest'], mi2)
        finally:
            db.delete_holiday(with_holiday['id'])

    def test_chain_of_three_shares_one_day(self):
        a = self.pred_on(3)
        b, c = self.task(role=self.ben), self.task(role=make_employee())
        self.link(a, b, c)
        self.put(b, estimated_hours=3)
        self.put(c, estimated_hours=4)
        self.assertEqual(days(b['id']), [(MO, 3)])
        self.assertEqual(days(c['id']), [(MO, 2), (DI, 2)])
        self.assertEqual(db.dependency_min_due(c['id'])['earliest'], DI)

    def test_latest_of_two_predecessors_counts(self):
        a, b = self.pred_on(4, MO), self.pred_on(8, MI, title='Bremse')
        s = self.task(role=self.ben)
        self.link(a, s)
        self.link(b, s)
        self.put(s, estimated_hours=4)
        self.assertEqual(days(s['id']), [(DO, 4)])
        low = db.dependency_min_due(s['id'])
        self.assertEqual((low['earliest'], low['title']), (DO, 'Bremse'))

    def test_done_predecessor_does_not_brake(self):
        p, s = self.pred_on(8, FR), self.task(role=self.ben)
        self.link(p, s)
        self.put(p, status='Erledigt')
        self.assertIsNone(db.dependency_min_due(s['id']))
        self.assertEqual(self.put(s, due_date=MO).status_code, 200)


class Existing(Base):
    def test_linking_changes_nothing_until_replanned(self):
        p = self.pred_on(8, MI)
        s = self.task(role=self.ben, estimated_hours=4, due_date=MO)
        put_days(s['id'], self.ben, (MO, 4))
        self.assertTrue(self.link(p, s)['violates'])
        self.assertEqual((due(s['id']), days(s['id'])), (MO, [(MO, 4)]))
        self.put(s, title='Nur der Titel', due_date=MO)       # Dialog schickt alle Felder mit
        self.assertEqual((due(s['id']), days(s['id'])), (MO, [(MO, 4)]))
        deps = self.admin.get(f'/api/tasks/{p["id"]}/dependencies').get_json()
        self.assertEqual(deps['conflicts'], {'dates': 1, 'days': 1})
        url = f'/api/tasks/{p["id"]}/dependencies'
        moves = self.admin.post(f'{url}/preview', json={}).get_json()['moves']
        self.assertEqual([(m['id'], m['new_due']) for m in moves], [(s['id'], DO)])
        r = self.admin.post(f'{url}/apply', json={'task_ids': [s['id']]}).get_json()
        self.assertEqual(r['tasks_updated'], 1)
        self.assertEqual((due(s['id']), days(s['id'])), (DO, [(DO, 4)]))
        deps = self.admin.get(url).get_json()
        self.assertEqual(deps['conflicts'], {'dates': 0, 'days': 0})

    def test_only_days_wrong(self):
        p = self.pred_on(8, MI)
        s = self.task(role=self.ben, estimated_hours=4, due_date=FR)
        put_days(s['id'], self.ben, (MO, 4))
        self.assertTrue(self.link(p, s)['violates'])
        url = f'/api/tasks/{p["id"]}/dependencies'
        self.assertEqual(self.admin.post(f'{url}/preview', json={}).get_json()['moves'], [])
        self.assertEqual(self.admin.post(f'{url}/apply', json={}).get_json()['days_replanned'], 1)
        self.assertEqual((due(s['id']), days(s['id'])), (FR, [(DO, 4)]))

    def test_correct_order_is_no_conflict(self):
        p, s = self.pred_on(4), self.task(role=self.ben, due_date=DI)
        self.assertFalse(self.link(p, s)['violates'])


class TooEarly(Base):
    def test_web_rejects_and_names_earliest(self):
        p, s = self.pred_on(8, MI, title='Aufbau'), self.task(role=self.ben, estimated_hours=4)
        self.link(p, s)
        r = self.put(s, due_date=MI)
        self.assertEqual(r.status_code, 409)
        body = r.get_json()
        self.assertEqual((body['code'], body['earliest'], body['predecessor']), ('dep_order', DO, 'Aufbau'))
        self.assertEqual(due(s['id']), '')
        self.assertEqual(self.put(s, due_date=DO).status_code, 200)
        self.assertEqual(self.put(s, due_date=MO2).status_code, 200)
        self.assertEqual(self.put(s, due_date='').status_code, 200)

    def test_hidden_predecessor_stays_nameless(self):
        p, s = self.pred_on(8, MI, title='Streng geheim'), self.task(role=self.ben)
        self.link(p, s)
        c = client_for(make_user(employee_role=self.ben, vis_scope='self'))
        r = self.put(s, client=c, due_date=MO)
        self.assertEqual(r.status_code, 409)
        self.assertNotIn('geheim', r.get_data(as_text=True))

    def test_more_effort_lifts_own_due(self):
        p, s = self.pred_on(8, MO), self.task(role=self.ben, estimated_hours=4, due_date=DI)
        self.link(p, s)
        r = self.put(s, estimated_hours=12, due_date=DI)      # Frist unverändert mitgeschickt
        self.assertEqual((r.status_code, r.get_json()['due_date']), (200, MI))
        self.assertTrue(r.get_json()['due_lifted'])
        self.assertEqual(log(s['id']).count('Fällig bis'), 1)

    def test_mcp(self):
        import mcp
        p, s = self.pred_on(8, MI), self.task(role=self.ben)
        self.link(p, s)
        with _helpers.get_app().test_request_context():
            with self.assertRaises(mcp.ToolError) as e:
                mcp._t_update_task({'task_id': s['id'], 'due_date': MO})
        self.assertIn(MI, str(e.exception))

    def test_absence_list(self):
        p, s = self.pred_on(8, MI), self.task(role=self.ben, due_date=FR)
        self.link(p, s)
        a = db.create_absence(self.ben, FR, FR)
        body = {'decisions': [{'task_id': s['id'], 'action': 'shift', 'due_date': MO,
                               'expected_role': self.ben, 'expected_due': FR}]}
        r = self.admin.post(f'/api/absences/{a["id"]}/resolve', json=body).get_json()
        self.assertEqual(len(r['errors']), 1, r)
        self.assertEqual(due(s['id']), FR)

    def test_ingest_lifts_once(self):
        p, s = self.pred_on(8, MI), None
        num = f'7{uuid.uuid4().int % 10**9:09d}'
        ticket = {'ticket_id': num, 'title': 'ERP', 'due_date': FR}
        ingest.import_tickets([ticket], allow_updates=True)
        s = ingest.find_task_for_ticket(num, 'erp')
        self.link(p, s)
        ingest.import_tickets([{**ticket, 'due_date': MO}], allow_updates=True)
        self.assertEqual(due(s['id']), MI)
        before = db.get_task(s['id'])['updated_at']
        ingest.import_tickets([{**ticket, 'due_date': MO}], allow_updates=True)
        self.assertEqual(db.get_task(s['id'])['updated_at'], before)

    def test_milestone_due_is_lifted(self):
        cust = db.create_customer(uniq('Kunde'))
        proj = db.create_project(cust['id'], uniq('Projekt'))
        ms = db.create_milestone(proj['id'], 'M', MO)
        p = self.pred_on(8, MI)
        s = self.task(role=self.ben, customer=cust['name'], project=proj['name'])
        self.link(p, s)
        self.assertEqual(self.put(s, milestone_id=ms['id']).status_code, 200)
        self.assertEqual(due(s['id']), MI)


class Follow(Base):
    def test_chain_follows_in_dates_days_log_and_bell(self):
        user = make_user(employee_role=self.ben)
        a = self.pred_on(8, MO, title='Start')
        b = self.task(role=self.ben, estimated_hours=8, due_date=DI)
        c = self.task(role=self.anna, estimated_hours=8, due_date=MI)
        self.link(a, b, c)
        put_days(b['id'], self.ben, (DI, 8))
        put_days(c['id'], self.anna, (MI, 8))
        put_days(a['id'], self.anna, (MO, 8))
        r = self.put(a, due_date=DO, estimated_hours=8.5).get_json()      # rückt 3 Tage, 0,5 h mehr
        self.assertEqual([m['id'] for m in r['moved_successors']], [b['id'], c['id']])
        self.assertEqual(r['moved_hidden'], 0)
        self.assertGreaterEqual(due(b['id']), DO)
        self.assertGreaterEqual(due(c['id']), due(b['id']))
        self.assertGreater(days(b['id'])[0][0], MO)
        self.assertGreaterEqual(days(c['id'])[0][0], days(b['id'])[-1][0])
        self.assertIn('mit Vorgänger verschoben: Start', log(b['id']))
        note = [n for n in db.get_notices(user['id']) if n['kind'] == 'dep_moved']
        self.assertEqual([n['task_id'] for n in note], [b['id']])
        self.assertEqual(json.loads(note[0]['detail'])['due'], due(b['id']))

    def test_earlier_predecessor_leaves_successor(self):
        a = self.pred_on(4, MI)
        s = self.task(role=self.ben, due_date=FR)
        self.link(a, s)
        self.assertNotIn('moved_successors', self.put(a, due_date=MO).get_json())
        self.assertEqual(due(s['id']), FR)

    def test_hidden_successors_are_only_counted(self):
        a = self.pred_on(8, MO)
        s = self.task(role=self.ben, due_date=DI, title='Streng geheim')
        self.link(a, s)
        c = client_for(make_user(employee_role=self.anna, vis_scope='self'))
        r = self.put(a, client=c, due_date=DO)
        self.assertEqual((r.get_json()['moved_successors'], r.get_json()['moved_hidden']), ([], 1))
        self.assertNotIn('geheim', r.get_data(as_text=True))
        self.assertGreaterEqual(due(s['id']), DO)

    def test_past_days_stay(self):
        a = self.pred_on(8, MI)
        s = self.task(role=self.ben, estimated_hours=8, due_date=FR)
        past = (date.today() - timedelta(days=7)).isoformat()
        put_days(s['id'], self.ben, (past, 3), (MO, 5))
        self.link(a, s)
        db.replan_chain(a['id'])
        # Der vergangene Tag bleibt als Verlauf; weil dort nichts gebucht wurde, ist der
        # ganze Restaufwand (8 h) ab dem Ende des Vorgängers neu eingeplant (Issue #26).
        self.assertEqual(days(s['id']), [(past, 3), (DO, 8)])

    def test_go_live_shift_keeps_order(self):
        cust = db.create_customer(uniq('Kunde'))
        proj = db.create_project(cust['id'], uniq('Projekt'))
        kw = dict(customer=cust['name'], project=proj['name'], estimated_hours=8)
        a = self.task(due_date=MO, **kw)
        b = self.task(role=self.ben, due_date=DI, **kw)
        self.link(a, b)
        end = (_MO + timedelta(days=60)).isoformat()
        later = (_MO + timedelta(days=74)).isoformat()
        url = f'/api/project-master/{proj["id"]}/golive'
        self.admin.post(f'{url}/apply', json={'go_live': end, 'task_ids': [], 'milestone_ids': []})
        # nur der Vorgänger wird mitverschoben — der Nachfolger muss trotzdem dahinter liegen
        r = self.admin.post(f'{url}/apply', json={'go_live': later, 'task_ids': [a['id']], 'milestone_ids': []})
        self.assertEqual((r.status_code, r.get_json().get('tasks_updated')), (200, 1), r.get_data(as_text=True))
        self.assertGreater(due(a['id']), DI)
        self.assertGreater(due(b['id']), due(a['id']))


class Waiting(Base):
    def test_successor_waits_until_predecessor_is_planned(self):
        p = make_task(self.admin)                              # Eingang, ohne Frist
        s = self.task(role=self.ben)
        self.link(p, s)
        self.assertEqual(self.put(s, due_date=FR, estimated_hours=4).status_code, 200)
        self.assertEqual(days(s['id']), [])
        self.assertEqual(db.get_schedule_gaps(task_ids=[s['id']])[s['id']]['reason'], 'predecessor')
        self.put(p, due_date=MI)
        self.assertEqual(days(s['id']), [(MI, 4)])

    def test_freed_by_done_unlink_and_delete(self):
        def done(p, s): self.put(p, status='Erledigt')
        def unlink(p, s): self.admin.delete(f'/api/tasks/{s["id"]}/dependencies/{p["id"]}')
        def delete(p, s): self.admin.delete(f'/api/tasks/{p["id"]}')
        for free in (done, unlink, delete):
            with self.subTest(free.__name__):
                p, s = make_task(self.admin), self.task(role=self.ben)
                self.link(p, s)
                self.put(s, estimated_hours=4)
                self.assertEqual(days(s['id']), [])
                free(p, s)
                self.assertEqual(sum(h for _d, h in days(s['id'])), 4)


class Column(Base):
    def test_order_urgency_and_no_overbooking(self):
        other = self.task(estimated_hours=8, priority='Hoch')
        p = self.task(estimated_hours=8, priority='Niedrig')
        s = self.task(estimated_hours=8, priority='Kritisch')
        self.link(p, s)
        db.reschedule_role(self.anna)
        self.assertLess(days(p['id'])[-1][0], days(s['id'])[0][0])
        self.assertLess(days(p['id'])[0][0], days(other['id'])[0][0])     # erbt „Kritisch"
        per_day = {}
        for t in (other, p, s):
            for d, h in days(t['id']):
                per_day[d] = per_day.get(d, 0) + h
        self.assertTrue(all(h <= 8.001 for h in per_day.values()), per_day)

    def test_successor_of_other_person_follows(self):
        p = self.task(estimated_hours=8, priority='Niedrig')
        s = self.task(role=self.ben, estimated_hours=4)
        self.link(p, s)
        db.replan_chain(p['id'])
        self.task(estimated_hours=24, priority='Kritisch')
        db.reschedule_role(self.anna)
        self.assertGreater(days(s['id'])[0][0], days(p['id'])[-1][0])


if __name__ == '__main__':
    unittest.main()
