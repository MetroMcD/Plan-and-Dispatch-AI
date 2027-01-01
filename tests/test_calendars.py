# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v2.209–2.211: persönliche Kalender (Abruf, Sichtbarkeit, Admin-Vorgaben, Planung)."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import json
import re
import shutil
import subprocess
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import account
import calendar_feed
import calendar_sources as src
import calendars
import db
import routes
import twofa

LINK = 'https://calendar.google.com/calendar/ical/ich%40gmail.com/private-abc123/basic.ics'


def workday(offset=0):
    """offset-ter Werktag ab morgen."""
    d = date.today() + timedelta(days=1)
    while True:
        if d.isoweekday() < 6:
            if not offset:
                return d
            offset -= 1
        d += timedelta(days=1)


def event(day, start='09:00', end='10:00', **kw):
    return {'uid': h.uniq('uid'), 'series': '', 'start': f'{day}T{start}', 'end': f'{day}T{end}',
            'all_day': 0, 'status': 'busy', 'subject': 'Termin', 'private': 0, 'own': 0, **kw}


def settings(**kw):
    base = {'calendar_m365_app': '0', 'calendar_m365_user': '0', 'calendar_google': '1',
            'calendar_planning': '1', 'calendar_mode': 'buffer', 'mail_tenant_id': '', 'mail_client_id': '',
            'mail_client_secret': '', 'app_public_url': ''}
    db.set_settings({**base, **kw})


def connect(role, events, user_id='u'):
    cid = db.add_calendar_connection(user_id, role, 'google', 'ich', 'x')
    db.store_calendar_events(cid, role, events)
    db.rebuild_calendar_loss()
    return cid


def response(status=200, data=None):
    r = mock.MagicMock(status_code=status, text=json.dumps(data or {}))
    r.json.return_value = data or {}
    return r


class Base(unittest.TestCase):
    def setUp(self):
        h.get_app()
        settings()


class Google(unittest.TestCase):
    def test_only_google_addresses(self):
        self.assertEqual(src.google_account(LINK), 'ich@gmail.com')
        for bad in ('http://calendar.google.com/calendar/ical/a/private-x/basic.ics',
                    'https://calendar.google.com.evil.de/calendar/ical/a/private-x/basic.ics',
                    'https://x@calendar.google.com/calendar/ical/a/private-x/basic.ics',
                    'https://calendar.google.com:8443/calendar/ical/a/private-x/basic.ics',
                    'https://calendar.google.com/calendar/ical/../../x', 'https://127.0.0.1/', '', None):
            with self.assertRaises(src.SourceError, msg=bad):
                src.google_account(bad)

    def test_error_never_contains_secret_address(self):
        with mock.patch.object(src.requests, 'get', side_effect=src.requests.ConnectionError(LINK)):
            with self.assertRaises(src.SourceError) as e:
                src.google_events(LINK, date.today(), date.today())
        self.assertNotIn('private-', str(e.exception))

    def test_no_redirects_followed(self):
        r = response(302)
        r.__enter__.return_value = r
        with mock.patch.object(src.requests, 'get', return_value=r) as get:
            with self.assertRaises(src.SourceError):
                src.google_events(LINK, date.today(), date.today())
        self.assertIs(get.call_args.kwargs['allow_redirects'], False)

    def parse(self, *events):
        body = 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\n' + ''.join(
            'BEGIN:VEVENT\r\n' + e.replace('\n', '\r\n') + '\r\nEND:VEVENT\r\n' for e in events) + 'END:VCALENDAR\r\n'
        return sorted(src.parse_ics(body.encode(), date(2026, 3, 23), date(2026, 4, 12), 'ich@gmail.com'),
                      key=lambda e: e['start'])

    def test_series_with_exception_and_dst(self):
        ev = self.parse(
            'UID:s\nDTSTART;TZID=Europe/Berlin:20260323T090000\nDTEND;TZID=Europe/Berlin:20260323T100000\n'
            'RRULE:FREQ=WEEKLY;COUNT=3\nEXDATE;TZID=Europe/Berlin:20260406T090000\nSUMMARY:Jour fixe',
            'UID:s\nRECURRENCE-ID;TZID=Europe/Berlin:20260330T090000\nDTSTART;TZID=Europe/Berlin:20260330T110000\n'
            'DTEND;TZID=Europe/Berlin:20260330T120000\nSUMMARY:Verschoben')
        self.assertEqual([e['subject'] for e in ev], ['Jour fixe', 'Verschoben'])
        self.assertEqual({e['series'] for e in ev}, {'s'})
        self.assertEqual(len({e['uid'] for e in ev}), 2)

    def test_flags(self):
        ev = self.parse(
            'UID:a\nDTSTART;VALUE=DATE:20260324\nDTEND;VALUE=DATE:20260326\nSUMMARY:Messe\nCLASS:PRIVATE',
            'UID:b\nDTSTART:20260327T080000Z\nDTEND:20260327T090000Z\nTRANSP:TRANSPARENT',
            'UID:c\nDTSTART:20260328T080000Z\nDTEND:20260328T090000Z\nSTATUS:CANCELLED',
            'UID:d\nDTSTART:20260329T080000Z\nDTEND:20260329T090000Z\nATTENDEE;PARTSTAT=DECLINED:mailto:ich@gmail.com',
            'UID:e\nDTSTART:20260330T080000Z\nDTEND:20260330T080100Z\nRRULE:FREQ=MINUTELY',
            'UID:t1-2026-03-31@plananddispatch-export\nDTSTART:20260331T080000Z\nDTEND:20260331T090000Z')
        self.assertEqual(len(ev), 3)
        self.assertEqual((ev[0]['start'], ev[0]['end'], ev[0]['all_day'], ev[0]['private']),
                         ('2026-03-24T00:00', '2026-03-26T00:00', 1, 1))
        self.assertEqual(ev[1]['status'], 'free')
        self.assertEqual(ev[2]['own'], 1)

    def test_export_carries_marker(self):
        task = {'id': 't', 'title': 'x', 'due_date': date.today().isoformat()}
        ics = calendar_feed.build_task_ics(task, calendar_feed.task_events(task, [], date.today().isoformat()))
        self.assertIn('CATEGORIES:' + src.EXPORT_CATEGORY, ics)


class Graph(unittest.TestCase):
    def raw(self, **kw):
        return {'id': 'i', 'iCalUId': 'u', 'subject': 'S', 'isAllDay': False, 'showAs': 'busy',
                'sensitivity': 'normal', 'start': {'dateTime': '2026-03-24T08:00:00.0000000'},
                'end': {'dateTime': '2026-03-24T09:00:00.0000000'}, **kw}

    def test_events_paging_and_mapping(self):
        pages = [response(200, {'value': [self.raw(), self.raw(isCancelled=True)],
                                '@odata.nextLink': 'https://graph.microsoft.com/v1.0/x'}),
                 response(200, {'value': [self.raw(showAs='tentative', sensitivity='private'),
                                          self.raw(responseStatus={'response': 'declined'})]})]
        with mock.patch.object(src.requests, 'get', side_effect=pages) as get:
            ev = src.graph_events('tok', 'a b/../x@firma.de', date(2026, 3, 23), date(2026, 3, 30))
        self.assertEqual([(e['status'], e['private']) for e in ev], [('busy', 0), ('tentative', 1)])
        local = datetime.fromisoformat('2026-03-24T08:00:00+00:00').astimezone()
        self.assertEqual(ev[0]['start'], local.strftime('%Y-%m-%dT%H:%M'))
        self.assertIn('users/a%20b%2F..%2Fx@firma.de/', get.call_args_list[0].args[0])
        self.assertNotIn('body', get.call_args_list[0].args[0])

    def test_token_not_sent_to_foreign_host(self):
        with mock.patch.object(src.requests, 'get', return_value=response(
                200, {'value': [], '@odata.nextLink': 'https://evil.example/x'})):
            with self.assertRaises(src.SourceError):
                src.graph_events('tok', '', date.today(), date.today())


class Capacity(Base):
    def emp(self, **kw):
        return h.make_employee(**{'weekly_hours': 40, 'buffer_pct': 20, **kw})

    def loss(self, role, day):
        return db.get_employees()[role].get('calendar_loss', {}).get(day.isoformat(), 0)

    def test_buffer_rule_from_plan(self):
        """8-h-Tag, 20 % Puffer: 1 h → 6,4 h, 3 h → 5,0 h; zusätzlich zum Puffer: 3 h → 3,4 h."""
        role, a, b = self.emp(), workday(0), workday(1)
        connect(role, [event(a), event(b, '09:00', '12:00')])
        self.assertEqual(self.loss(role, a), 0)
        self.assertAlmostEqual(6.4 - self.loss(role, b), 5.0)
        db.set_calendar_access(role, {'mode': 'extra'})
        db.rebuild_calendar_loss()
        self.assertAlmostEqual(6.4 - self.loss(role, b), 3.4)

    def test_what_counts(self):
        role, d = self.emp(buffer_pct=0, work_start='08:00', work_end='17:00'), workday()
        same = event(d, '09:00', '10:00')
        connect(role, [same, dict(same), event(d, '09:30', '11:00'), event(d, '06:00', '08:30'),
                       event(d, '13:00', '14:00', status='tentative'), event(d, '14:00', '15:00', own=1)])
        self.assertAlmostEqual(self.loss(role, d), 2.5)   # 8:00–8:30 und 9:00–11:00

    def test_all_day_out_of_office_takes_one_day_and_weekend_nothing(self):
        role, d = self.emp(buffer_pct=0), workday()
        connect(role, [{**event(d, '00:00', all_day=1, status='oof'), 'end': f'{d + timedelta(days=7)}T00:00'}])
        loss = db.get_employees()[role]['calendar_loss']
        self.assertEqual(set(loss.values()), {8.0})
        self.assertEqual(len(loss), 5)

    def test_absence_not_lost_twice(self):
        role, d = self.emp(buffer_pct=0), workday()
        connect(role, [event(d, '09:00', '12:00')])
        emp, iso = db.get_employees()[role], d.isoformat()
        base = routes._net_cap_window({**emp, 'calendar_loss': {}}, iso, iso)
        self.assertAlmostEqual(base - routes._net_cap_window(emp, iso, iso), 3)
        absent = [{'start_date': iso, 'end_date': iso, 'start_half': '', 'end_half': ''}]
        self.assertAlmostEqual(base - routes._net_cap_window(emp, iso, iso, absent), 8)

    def test_day_planning_leaves_room(self):
        role, d = self.emp(buffer_pct=0), workday()
        # Ist heute ein Werktag, bekommt auch heute 6 h Termine, sonst passt die Aufgabe ganz auf heute
        # (der Test lief nur am Wochenende grün)
        today = [date.today()] if date.today().isoweekday() < 6 else []
        days = [event(x, '08:00', '14:00') for x in today + [workday(i) for i in range(5)]]
        connect(role, days)
        a = h.admin_client()
        task = h.make_task(a, role=role, estimated_hours=6)
        hours = {r['date']: r['hours'] for r in db.get_task_schedule(task['id'])}
        self.assertTrue(all(v <= 2.01 for v in hours.values()), hours)
        self.assertGreaterEqual(len(hours), 3)

    def test_sync_never_moves_tasks(self):
        role = self.emp(buffer_pct=0)
        task = h.make_task(h.admin_client(), role=role, estimated_hours=30)
        before = db.get_task_schedule(task['id'])
        connect(role, [event(workday(i), '08:00', '16:00') for i in range(5)])
        self.assertEqual(before, db.get_task_schedule(task['id']))

    def test_planning_switch(self):
        role, d = self.emp(buffer_pct=0), workday()
        connect(role, [event(d)])
        self.assertEqual(self.loss(role, d), 1)
        db.set_calendar_access(role, {'planning': False})
        db.rebuild_calendar_loss()
        self.assertEqual(self.loss(role, d), 0)

    def test_preview_shows_both_rules(self):
        role = self.emp()
        connect(role, [event(workday(), '09:00', '12:00')])
        row = next(i for i in h.admin_client().get('/api/admin/calendars/preview').get_json()['items']
                   if i['role'] == role)
        self.assertAlmostEqual(row['base'] - row['buffer'], 1.4, places=1)
        self.assertAlmostEqual(row['base'] - row['extra'], 3, places=1)

    @unittest.skipUnless(shutil.which('node'), 'node fehlt')
    def test_browser_twin(self):
        role, d = self.emp(), workday()
        connect(role, [event(workday(i), '08:00', f'{11 + i}:00') for i in range(4)])
        emp, frm, to = db.get_employees()[role], date.today().isoformat(), (d + timedelta(days=20)).isoformat()
        absences = [{'start_date': workday(1).isoformat(), 'end_date': workday(2).isoformat(),
                     'start_half': 'pm', 'end_half': ''}]
        core = (Path(__file__).parent.parent / 'static' / 'core.js').read_text()
        names = ('_netCapWeek', '_workDays', '_isoDay', '_absenceFactor', '_holidayDates', '_absentDaySum',
                 '_windowWeeks', '_calendarLossSum', '_netCapWindow')
        code = 'const holidays=[], _DEFAULT_WORK_DAYS=[1,2,3,4,5];' + ''.join(
            re.search(r'^function %s\(.*?^}' % n, core, re.S | re.M).group(0) + '\n' for n in names)
        code += f'console.log(_netCapWindow({json.dumps(emp)},"{frm}","{to}",{json.dumps(absences)}))'
        out = subprocess.run(['node', '-e', code], capture_output=True, text=True, check=True).stdout
        self.assertAlmostEqual(float(out), routes._net_cap_window(emp, frm, to, absences), places=6)


class Visibility(Base):
    def setUp(self):
        super().setUp()
        self.role, self.day = h.make_employee(buffer_pct=0), workday()
        self.ev = event(self.day, subject='Gehaltsrunde')
        self.priv = event(self.day, '11:00', '12:00', subject='Arzt', private=1)
        self.own = h.make_user(employee_role=self.role)
        connect(self.role, [self.ev, self.priv], self.own['id'])

    def subjects(self, client):
        return [i['subject'] for i in client.get(f'/api/calendar-events?role={self.role}').get_json()['items']]

    def test_who_sees_subjects(self):
        self.assertEqual(self.subjects(h.client_for(self.own)), ['Gehaltsrunde', 'Arzt'])
        for c in (h.client_for(h.make_user(may_plan=1)), h.admin_client()):
            self.assertEqual(self.subjects(c), ['Gehaltsrunde', ''])
        colleague = h.client_for(h.make_user(employee_role=h.make_employee()))
        r = colleague.get(f'/api/calendar-events?role={self.role}')
        for secret in ('Gehaltsrunde', 'Arzt', self.ev['uid'], '"private":true'):
            self.assertNotIn(secret, r.get_data(as_text=True))
        self.assertEqual(colleague.post('/api/calendar-links', json={
            'role': self.role, 'uid': self.ev['uid'], 'task_id': ''}).status_code, 404)

    def test_hidden_column_stays_hidden(self):
        c = h.client_for(h.make_user(employee_role=h.make_employee(), vis_scope='self'))
        self.assertEqual(c.get(f'/api/calendar-events?role={self.role}').status_code, 404)

    def test_link_counts_only_through_task(self):
        c, iso = h.client_for(self.own), self.day.isoformat()
        task = h.make_task(h.admin_client(), role=self.role, estimated_hours=1)
        self.assertEqual(db.get_employees()[self.role]['calendar_loss'][iso], 2)
        body = {'role': self.role, 'uid': self.ev['uid'], 'task_id': task['id']}
        self.assertEqual(c.post('/api/calendar-links', json=body).get_json()['calendar_loss'][iso], 1)
        self.assertEqual(c.post('/api/calendar-links', json={**body, 'task_id': ''})
                         .get_json()['calendar_loss'][iso], 2)
        other = h.make_task(h.admin_client(), role=h.make_employee())
        self.assertEqual(c.post('/api/calendar-links', json={**body, 'task_id': other['id']}).status_code, 400)
        self.assertEqual(c.post('/api/calendar-links', json={**body, 'task_id': 'gibtsnicht'}).status_code, 404)

    def test_link_whole_series(self):
        role = h.make_employee(buffer_pct=0)
        user = h.make_user(employee_role=role)
        days = [workday(i) for i in range(3)]
        evs = [event(d, series='S') for d in days]
        connect(role, evs, user['id'])
        task = h.make_task(h.admin_client(), role=role)
        c = h.client_for(user)
        r = c.post('/api/calendar-links', json={'role': role, 'uid': evs[0]['uid'], 'series': True, 'task_id': task['id']})
        self.assertEqual(r.get_json()['calendar_loss'], {})
        r = c.post('/api/calendar-links', json={'role': role, 'uid': evs[1]['uid'], 'task_id': ''})
        self.assertEqual(len(r.get_json()['calendar_loss']), 3)


class AdminRules(Base):
    def test_only_admins(self):
        c = h.client_for(h.make_user(may_plan=1))
        for method, path in (('get', ''), ('put', ''), ('post', '/sync'), ('get', '/preview'), ('delete', '/1')):
            self.assertEqual(getattr(c, method)('/api/admin/calendars' + path, json={}).status_code, 403)

    def test_switching_off_deletes_credentials_and_events(self):
        role = h.make_employee()
        user = h.make_user(employee_role=role)
        cid = connect(role, [event(workday())], user['id'])
        with mock.patch.object(calendars, '_sync_soon'):
            h.admin_client().put('/api/admin/calendars', json={'types': {'google': False}})
        self.assertNotIn(cid, [c['id'] for c in db.calendar_connections()])
        self.assertEqual(db.calendar_events(role), [])
        self.assertNotIn('calendar_loss', db.get_employees()[role])

    def test_central_access_for_chosen_employees(self):
        settings(calendar_google='0')
        a, b = h.make_employee(email='a@firma.de'), h.make_employee(email='b@firma.de')
        with mock.patch.object(calendars, '_sync_soon'):
            r = h.admin_client().put('/api/admin/calendars', json={'types': {'m365_app': True},
                                                                   'access': {a: {'central': True}}})
        self.assertEqual(r.status_code, 200)
        conns = {c['role']: c for c in db.calendar_connections()}
        self.assertIn(a, conns)
        self.assertNotIn(b, conns)
        self.assertNotIn('secret', r.get_data(as_text=True))
        db.update_employee(a, {'email': 'neu@firma.de'})
        calendars.enforce()
        self.assertEqual([c['account'] for c in db.calendar_connections() if c['role'] == a], ['neu@firma.de'])

    def test_failed_source_keeps_last_state(self):
        role = h.make_employee()
        user = h.make_user(employee_role=role)
        key = h.get_app().config['SECRET_KEY']
        cid = db.add_calendar_connection(user['id'], role, 'google', 'ich', twofa.encrypt(key, LINK))
        with mock.patch.object(src, 'google_events', return_value=[event(workday())]):
            calendars.sync_all(key, account_cfg())
        with mock.patch.object(src, 'google_events', side_effect=src.SourceError('weg')):
            calendars.sync_all(key, account_cfg())
        r = h.admin_client().get(f'/api/calendar-events?role={role}').get_json()
        self.assertEqual((len(r['items']), r['stale']), (1, True))
        self.assertTrue(r['as_of'])
        db.delete_calendar_connection(cid)
        db.store_calendar_events(cid, role, [event(workday())])   # Abruf endet nach dem Trennen
        self.assertEqual(db.calendar_events(role), [])


def account_cfg():
    with h.get_app().app_context():
        return account.m365_config()


class SelfConnect(Base):
    def setUp(self):
        super().setUp()
        self.role = h.make_employee()
        self.user = h.make_user(employee_role=self.role)
        self.c = h.client_for(self.user)

    def mine(self):
        return [c for c in db.calendar_connections(with_secret=True) if c['role'] == self.role]

    def test_google(self):
        with mock.patch.object(src, 'google_events', return_value=[event(workday())]):
            self.assertEqual(self.c.post('/api/me/calendar/google', json={'url': LINK}).status_code, 200)
        conn, = self.mine()
        self.assertNotIn('private-abc123', conn['secret'])
        with mock.patch.object(src, 'google_events', side_effect=src.SourceError('falsch')):
            self.assertEqual(self.c.post('/api/me/calendar/google', json={'url': LINK}).status_code, 400)
        self.assertEqual([c['id'] for c in self.mine()], [conn['id']])   # alte Verbindung bleibt
        text = self.c.get('/api/me/calendar').get_data(as_text=True)
        self.assertNotIn('private-', text)
        stranger = h.client_for(h.make_user(employee_role=h.make_employee()))
        self.assertEqual(stranger.delete(f"/api/me/calendar/{conn['id']}").status_code, 404)
        self.assertEqual(self.c.delete(f"/api/me/calendar/{conn['id']}").status_code, 200)
        self.assertEqual(self.mine(), [])

    def test_not_allowed_by_admin(self):
        db.set_calendar_access(self.role, {'google_ok': False})
        self.assertEqual(self.c.post('/api/me/calendar/google', json={'url': LINK}).status_code, 409)
        self.assertEqual(self.c.post('/api/me/calendar/microsoft').status_code, 409)

    def test_microsoft(self):
        key = h.get_app().config['SECRET_KEY']
        settings(calendar_m365_user='1', mail_tenant_id='firma.onmicrosoft.com', mail_client_id='cid',
                 mail_client_secret=twofa.encrypt(key, 's'), app_public_url='https://app.firma.de')
        q = parse_qs(urlsplit(self.c.post('/api/me/calendar/microsoft').get_json()['url']).query)
        self.assertEqual(q['redirect_uri'], ['https://app.firma.de/calendar/microsoft/callback'])
        wrong = self.c.get('/calendar/microsoft/callback?code=x&state=falsch')
        self.assertIn('calendar=error', wrong.headers['Location'])
        q = parse_qs(urlsplit(self.c.post('/api/me/calendar/microsoft').get_json()['url']).query)
        with mock.patch.object(src, 'redeem_code', return_value=('refresh1', 'ich@firma.de')), \
                mock.patch.object(src, 'user_token', return_value=('t', 'refresh2')), \
                mock.patch.object(src, 'graph_events', return_value=[event(workday())]):
            r = self.c.get('/calendar/microsoft/callback?code=x&state=' + q['state'][0])
        self.assertIn('calendar=ok', r.headers['Location'])
        conn, = self.mine()
        self.assertEqual(twofa.decrypt(key, conn['secret']), 'refresh2')
        again = self.c.get('/calendar/microsoft/callback?code=x&state=' + q['state'][0])
        self.assertIn('calendar=error', again.headers['Location'])

    def test_deleted_user_loses_calendar(self):
        connect(self.role, [event(workday())], self.user['id'])
        db.delete_user(self.user['id'])
        self.assertEqual(self.mine(), [])
        self.assertEqual(db.calendar_events(self.role), [])


if __name__ == '__main__':
    unittest.main()
