# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v2.221: Datumsprüfung, Excel-Import, Abwesenheitsdetails, Abmelden, Abo-Adresse, Nur-lesen
im Outlook-Weg, verborgene Unteraufgaben-Zeiten."""
import hashlib
import secrets
import unittest
from datetime import date, timedelta
from pathlib import Path

from tests import _helpers  # noqa: F401  (setzt DATA_DIR vor allen App-Importen)
from tests._helpers import admin_client, client_for, get_app, make_employee, make_task, make_user, uniq

import auth
import db

HTML = '2026-01-01<b>x</b>'


def _key(scope):
    raw = secrets.token_urlsafe(16)
    db.create_api_key('t', hashlib.sha256(raw.encode()).hexdigest(), raw[:8], scope)
    return {'X-API-Key': raw}


def _customer_names():
    return {c['name'] for c in db.get_customers()}


class Dates(unittest.TestCase):
    def setUp(self):
        self.c = admin_client()

    def test_iso_day(self):
        for good, want in (('2026-01-31', '2026-01-31'), ('2026-01-31T08:00:00Z', '2026-01-31'),
                           ('2026-01-31 08:00:00.123', '2026-01-31'), ('', ''), (None, '')):
            self.assertEqual(db.iso_day(good), want, good)
        for bad in (HTML, '2026-99-99', '31.12.2026', '20260131', 'x', 5, {'a': 1}, '2026-01-31\n<b>'):
            self.assertIsNone(db.iso_day(bad), bad)

    def test_task_rejects_markup_and_trims_time(self):
        self.assertEqual(self.c.post('/api/tasks', json={'title': 'a', 'due_date': HTML}).status_code, 400)
        t = make_task(self.c, title='a', due_date='2026-05-04T10:00:00')
        self.assertEqual(t['due_date'], '2026-05-04')
        for f in ('due_date', 'followup_date'):
            self.assertEqual(self.c.put(f"/api/tasks/{t['id']}", json={f: HTML}).status_code, 400)

    def test_milestone_rejects_markup(self):
        r = self.c.post('/api/milestones', json={'project_id': 'x', 'name': 'm', 'due_date': HTML})
        self.assertEqual(r.status_code, 400)

    def test_mcp_rejects_markup(self):
        h, c = _key('mcp-write'), get_app().test_client()

        def rejected(name, args):
            j = c.post('/mcp', headers=h, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                   'params': {'name': name, 'arguments': args}}).get_json()
            return 'JJJJ-MM-TT' in str(j.get('error') or (j.get('result') or {}).get('isError') and j)
        self.assertTrue(rejected('create_task', {'title': 'a', 'due_date': HTML}))
        t = make_task(self.c, title='a')
        for f in ('due_date', 'followup_date'):
            self.assertTrue(rejected('update_task', {'task_id': t['id'], f: HTML}))

    def test_ingest_drops_bad_date_with_warning(self):
        n = str(secrets.randbelow(10 ** 8) + 10 ** 8)
        r = get_app().test_client().post('/api/ingest/tickets', headers=_key('ingest'),
                                         json={'ticket_id': n, 'title': 'x', 'due_date': '31.12.2026'})
        j = r.get_json()
        self.assertEqual((r.status_code, j['created']), (201, 1))
        self.assertEqual(j['warnings'][0]['field'], 'due_date')
        self.assertEqual(db.get_task(j['ids'][0])['due_date'], '')

    def test_fmtdate_only_emits_digits(self):
        src = (Path(__file__).resolve().parent.parent / 'static/core.js').read_text(encoding='utf-8')
        body = src[src.index('function fmtDate('):][:400]
        self.assertIn(r'/^(\d{4})-(\d{2})-(\d{2})/', body)


class Import(unittest.TestCase):
    def setUp(self):
        self.role = make_employee()
        self.c = client_for(make_user(employee_role=self.role))

    def _post(self, tasks, c=None):
        return (c or self.c).post('/api/import', json={'tasks': tasks})

    def test_bad_rows_are_skipped_good_ones_imported(self):
        title = uniq('gut')
        r = self._post([{'title': title, 'due_date': '2026-05-04', 'estimated_hours': 2},
                        {'title': ''}, {'title': 'a', 'status': 'QUATSCH'}, {'title': 'a', 'priority': 'x'},
                        {'title': 'a', 'due_date': HTML}, {'title': 'a', 'estimated_hours': '1e9'},
                        'x', {'title': {'a': 1}}])
        j = r.get_json()
        self.assertEqual((r.status_code, j['imported'], len(j['skipped'])), (200, 1, 7))
        self.assertEqual([s['row'] for s in j['skipped']], [2, 3, 4, 5, 6, 7, 8])
        t = next(t for t in db.get_all_tasks() if t['title'] == title)
        self.assertEqual((t['due_date'], t['status'], t['priority']), ('2026-05-04', 'Neu', 'Mittel'))

    def test_shape_and_row_limit(self):
        self.assertEqual(self._post('x').status_code, 400)
        self.assertEqual(self._post([{}] * 2001).status_code, 400)

    def test_customer_needs_master_data_right(self):
        a, b = uniq('KundeA'), uniq('KundeB')
        self.assertEqual(self._post([{'title': 'a', 'customer': a}]).get_json()['imported'], 1)
        self.assertNotIn(a, _customer_names())
        self._post([{'title': 'a', 'customer': b}], admin_client())
        self.assertIn(b, _customer_names())

    def test_rate_limit(self):
        codes = [self._post([]).status_code for _ in range(7)]
        self.assertEqual(codes, [200] * 5 + [429] * 2)


class AbsenceDetails(unittest.TestCase):
    def test_only_self_and_planner_see_kind_and_note(self):
        admin = admin_client()
        a, b = make_employee(), make_employee()
        day = (date.today() + timedelta(days=3)).isoformat()
        admin.post('/api/absences', json={'role': b, 'start_date': day, 'end_date': day,
                                          'kind': 'krank', 'note': 'Geheim-Notiz'})

        def seen(c):
            r = c.get('/api/absences?role=' + b)
            return [(x['kind'], x['note'], x['start_date']) for x in r.get_json()['items']]
        self.assertEqual(seen(client_for(make_user(employee_role=a))), [('abwesend', '', day)])
        self.assertEqual(seen(client_for(make_user())), [('abwesend', '', day)])   # ohne Mitarbeiter
        full = [('krank', 'Geheim-Notiz', day)]
        self.assertEqual(seen(client_for(make_user(employee_role=b))), full)
        self.assertEqual(seen(client_for(make_user(employee_role=a, may_plan=1))), full)
        self.assertEqual(seen(admin), full)
        r = get_app().test_client().post('/mcp', headers=_key('mcp-read'), json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': 'list_absences', 'arguments': {'assignee': b}}}).get_data(as_text=True)
        self.assertIn(day, r)
        self.assertNotIn('krank', r)
        self.assertNotIn('Geheim-Notiz', r)


class Sessions(unittest.TestCase):
    def test_logout_ends_copied_cookie_but_not_other_devices(self):
        u = make_user()
        a, b = client_for(u), client_for(u)
        copy = get_app().test_client()
        copy.set_cookie('session', a.get_cookie('session').value)
        self.assertEqual(copy.get('/api/me').status_code, 200)
        a.post('/api/logout')
        self.assertEqual(copy.get('/api/me').status_code, 401)
        self.assertEqual(b.get('/api/me').status_code, 200)

    def test_session_from_before_update_gets_an_id(self):
        c = client_for(make_user())
        with c.session_transaction() as s:
            s.pop('sid')
        self.assertEqual(c.get('/api/me').status_code, 200)
        with c.session_transaction() as s:
            self.assertTrue(s['sid'])

    def test_new_password_ends_calendar_feed(self):
        admin, anon = admin_client(), get_app().test_client()
        u = make_user(employee_role=make_employee())
        c = client_for(u)

        def feed(client):
            return f"/calendar/{client.post('/api/me/calendar-feed').get_json()['token']}.ics"
        path = feed(c)
        self.assertEqual(anon.get(path).status_code, 200)
        r = c.post('/api/change-password', json={'old_password': u['password'], 'new_password': 'Neu-Pass-9921x'})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(anon.get(path).status_code, 404)
        path = feed(c)
        admin.put(f"/api/admin/users/{u['id']}", json={'password': 'Noch-Eins-9921x'})
        self.assertEqual(anon.get(path).status_code, 404)


class OutlookReadOnly(unittest.TestCase):
    def _attach(self, **flags):
        db.set_settings({'outlook_enabled': '1'})
        role = make_employee()
        u = make_user(employee_role=role, **flags)
        raw = secrets.token_urlsafe(16)
        db.create_client_token(u['id'], 'd', auth.hash_token(raw), raw[:8], 'outlook')
        admin = admin_client()
        t = make_task(admin, role=role, title='x')
        admin.put(f"/api/tasks/{t['id']}", json={'status': 'Erledigt'})
        r = get_app().test_client().post('/api/outlook/email', headers={'Authorization': 'Bearer ' + raw}, json={
            'message_id': uniq('m'), 'subject': 's', 'body_text': 'b', 'from_addr': 'a@b.de', 'attach_to': t['id']})
        self.assertEqual(r.status_code, 201, r.get_json())
        return r.get_json()['reopened'], db.get_task(t['id'])['status'], len(db.get_comments(t['id']))

    def test_read_only_attaches_without_reopening(self):
        self.assertEqual(self._attach(read_only=1), (False, 'Erledigt', 1))
        self.assertEqual(self._attach(), (True, 'In Bearbeitung', 1))


class HiddenSubtaskTime(unittest.TestCase):
    def test_hidden_subtask_entries_only_as_sum(self):
        admin = admin_client()
        a, b = make_employee(), make_employee()
        u = make_user(employee_role=a, vis_scope='self')
        c = client_for(u)
        kind = db.activity_type_names()[0]
        main = make_task(admin, role=a, title='Haupt')
        hidden = make_task(admin, role=b, title='GeheimSub', parent_task_id=main['id'])
        for tid, role, text in ((main['id'], a, 'eigene'), (hidden['id'], b, 'GeheimText'),
                                (hidden['id'], a, 'selbst gebucht')):
            r = admin.post(f'/api/tasks/{tid}/time-entries', json={
                'employee_role': role, 'entry_date': '2026-06-01', 'hours': 1, 'activity_type': kind, 'text': text})
            self.assertEqual(r.status_code, 201, r.get_json())
        j = c.get(f"/api/tasks/{main['id']}/time-entries").get_json()
        self.assertEqual({e['text'] for e in j['entries']}, {'eigene', 'selbst gebucht'})
        self.assertEqual((j['sums']['total'], j['hidden_hours']), (3, 1))
        j = admin.get(f"/api/tasks/{main['id']}/time-entries").get_json()
        self.assertEqual((len(j['entries']), j['hidden_hours']), (3, 0))


if __name__ == '__main__':
    unittest.main()
