# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wochenbriefing (briefings.py): Hintergrundlauf, Automatik je Benutzer, Rückfrage bei Nichtnutzung."""
import json
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq

import agents
import ai_classifier
import briefings

MONDAY = datetime(2026, 11, 9, 8, 0)     # Montag ohne Feiertag


def wait_ready(client, tries=200):
    """Bis der Hintergrundlauf fertig ist; liefert das geöffnete Briefing."""
    for _ in range(tries):
        st = client.get('/api/briefing').get_json()
        if not st['running']:
            return client.post(f"/api/briefing/{st['latest']['id']}/open").get_json()
        time.sleep(0.02)
    raise AssertionError('Briefing nicht fertig')


class FinishedWhileReading(unittest.TestCase):
    def test_state_never_loses_a_briefing(self):
        """Wird das Briefing während der Statusabfrage fertig, meldet sie „läuft“ oder das Ergebnis."""
        _helpers.get_app()
        user = make_user(employee_role=make_employee())
        c = client_for(user)
        bid = db.create_briefing(user['id'], '', 'manual')
        read = db.list_briefings
        calls = []

        def finish_around(uid):
            before = read(uid)
            if not calls:
                calls.append(1)
                db.finish_briefing(bid, 'ready', 'Text', True)
            return before
        with mock.patch.object(db, 'list_briefings', side_effect=finish_around):
            st = c.get('/api/briefing').get_json()
        self.assertTrue(st['running'] or st['latest'])


class Base(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.role = make_employee()
        user = make_user(employee_role=self.role)
        self.uid = user['id']
        self.c = client_for(user)
        self.ai = mock.patch.object(ai_classifier, 'write_briefing', return_value=('KI-Text', ''))
        self.ai.start()
        self.addCleanup(self.ai.stop)
        # Automatik wieder aus, damit andere Testmodule keinen fälligen Benutzer vorfinden
        self.addCleanup(lambda: db.set_user_settings(self.uid, {'briefing_mode': 'manual'}))

    def auto(self, *days):
        briefings.save_settings(self.uid, 'auto', days or (1,), by_admin=True)

    def notices(self, kind=None):
        return [n for n in db.get_notices(self.uid) if not kind or n['kind'] == kind]

    def due(self, now=MONDAY, **kw):
        return self.uid in {u['id'] for u in briefings.due_users(now=now, **kw)}


class ManualTest(Base):
    def test_background_run_with_bell(self):
        gate = threading.Event()
        with mock.patch.object(ai_classifier, 'write_briefing',
                               side_effect=lambda d, **k: (gate.wait(5), ('Fertig', ''))[1]):
            r = self.c.post('/api/briefing', json={'role': self.role})
            self.assertEqual(r.status_code, 202)
            self.assertEqual(self.c.get('/api/ai-intakes').get_json()['briefing_running'], r.get_json()['id'])
            self.assertEqual(self.c.post('/api/briefing', json={}).status_code, 409)
            gate.set()
            for _ in range(200):
                if self.notices('briefing'):
                    break
                time.sleep(0.02)
        n = self.notices('briefing')[0]
        self.assertEqual(json.loads(n['detail'])['id'], r.get_json()['id'])
        b = wait_ready(self.c)
        self.assertEqual((b['text'], b['ai'], b['trigger'], b['role']), ('Fertig', 1, 'manual', self.role))
        self.assertTrue(b['created_at'] and b['opened_at'])
        self.assertEqual(self.notices('briefing'), [])     # geöffnet = Meldung erledigt

    def test_ai_down_gives_raw_data(self):
        title = uniq('Rohdaten')
        make_task(self.admin, role=self.role, title=title, due_date=date.today().isoformat())
        with mock.patch.object(ai_classifier, 'write_briefing', return_value=('', 'KI aus')):
            self.c.post('/api/briefing', json={'role': self.role})
            b = wait_ready(self.c)
        self.assertEqual((b['ai'], b['error']), (0, 'KI aus'))
        self.assertIn(title, b['text'])

    def test_crash_is_reported(self):
        with mock.patch.object(ai_classifier, 'write_briefing', side_effect=RuntimeError('kaputt')):
            self.c.post('/api/briefing', json={})
            b = wait_ready(self.c)
        self.assertEqual(b['status'], 'error')
        self.assertIn('kaputt', b['error'])

    def test_foreign_briefing_is_404(self):
        bid = db.create_briefing(self.uid, '', 'manual')
        other = client_for(make_user())
        self.assertEqual(other.post(f'/api/briefing/{bid}/open').status_code, 404)
        self.assertIsNone(other.get('/api/briefing').get_json()['latest'])

    def test_read_only_user(self):
        c = client_for(make_user(read_only=1))
        self.assertEqual(c.post('/api/briefing', json={}).status_code, 202)
        self.assertEqual(wait_ready(c)['status'], 'ready')
        self.assertEqual(c.put('/api/briefing/settings', json={'days': [2]}).status_code, 200)

    def test_keeps_last_ten(self):
        for _ in range(12):
            db.finish_briefing(db.create_briefing(self.uid, '', 'manual'), 'ready', 'x', True)
        self.assertEqual(len(db.list_briefings(self.uid)), 10)

    def test_stale_runs(self):
        a, m = db.create_briefing(self.uid, '', 'auto'), db.create_briefing(self.uid, '', 'manual')
        db.stale_briefings(600)
        self.assertEqual(db.get_briefing(m, self.uid)['status'], 'running')
        db.stale_briefings()
        self.assertIsNone(db.get_briefing(a, self.uid))     # wird am selben Tag nachgeholt
        self.assertEqual(db.get_briefing(m, self.uid)['status'], 'error')


class SettingsTest(Base):
    def test_only_admin_switches_to_auto(self):
        self.assertEqual(self.c.put('/api/briefing/settings', json={'mode': 'auto', 'days': [1]}).status_code, 400)
        r = self.admin.put(f'/api/admin/users/{self.uid}', json={'briefing_mode': 'auto', 'briefing_days': [1, 4]})
        self.assertEqual(r.status_code, 200)
        u = next(u for u in self.admin.get('/api/admin/users').get_json() if u['id'] == self.uid)
        self.assertEqual((u['briefing']['mode'], u['briefing']['days']), ('auto', [1, 4]))
        r = self.c.put('/api/briefing/settings', json={'days': [3, 6, 'x']}).get_json()
        self.assertEqual((r['mode'], r['days']), ('auto', [3]))     # Wochenende gibt es nicht
        self.assertEqual(self.c.put('/api/briefing/settings', json={'days': []}).status_code, 400)
        self.assertEqual(self.c.put('/api/briefing/settings', json={'mode': 'manual'}).get_json()['mode'], 'manual')
        self.assertEqual(self.c.put('/api/briefing/settings', json={'mode': 'auto'}).status_code, 400)

    def test_auto_needs_day(self):
        r = self.admin.put(f'/api/admin/users/{self.uid}', json={'briefing_mode': 'auto', 'briefing_days': []})
        self.assertEqual(r.status_code, 400)

    def test_not_writable_through_user_settings(self):
        self.c.put('/api/user-settings', json={'briefing_mode': 'auto', 'briefing_days': '1'})
        self.assertEqual(briefings.settings(self.uid)['mode'], 'manual')

    def test_on_demand_recommendation(self):
        self.auto(1)
        db.create_briefing(self.uid, '', 'auto')
        self.assertFalse(briefings.settings(self.uid)['on_demand'])
        for _ in range(2):
            db.create_briefing(self.uid, '', 'manual')
        self.assertTrue(briefings.settings(self.uid)['on_demand'])


class AgentTest(Base):
    def test_weekday_and_day_start(self):
        self.auto(1)
        self.assertTrue(self.due())
        self.assertFalse(self.due(MONDAY + timedelta(days=1)))
        self.assertFalse(self.due(MONDAY.replace(hour=6, minute=59)))
        self.assertTrue(self.due(MONDAY.replace(hour=7)))
        self.assertTrue(self.due(MONDAY + timedelta(days=1), force=True))
        with mock.patch.object(db, 'get_employees', return_value={self.role: {'work_start': '09:30'}}):
            self.assertFalse(self.due(MONDAY.replace(hour=9)))
            self.assertTrue(self.due(MONDAY.replace(hour=9, minute=30)))

    def test_manual_users_never(self):
        self.assertFalse(self.due(force=True))

    def test_holiday_and_absence(self):
        self.auto(1)
        iso = MONDAY.date().isoformat()
        with mock.patch.object(db, 'get_holidays', return_value=[{'date': iso, 'location_id': ''}]):
            self.assertFalse(self.due())
        absent = {self.role: [{'start_date': iso, 'end_date': iso}]}
        with mock.patch.object(db, 'absences_by_role', return_value=absent):
            self.assertFalse(self.due())

    def test_run_once_per_day_with_bell(self):
        self.auto(1)
        res = agents.execute('briefing', 'manual')
        self.assertGreaterEqual(res['placed'], 1)
        self.assertEqual(len(self.notices('briefing')), 1)
        self.assertFalse(self.due(datetime.now(), force=True))
        agents.execute('briefing', 'manual')
        self.assertEqual(len(db.list_briefings(self.uid)), 1)
        b = wait_ready(self.c)
        self.assertEqual((b['trigger'], b['role']), ('auto', self.role))

    def test_visibility(self):
        """Der Agent nutzt die Sicht des Benutzers, nicht die eines Admins."""
        other = make_employee()
        hidden = uniq('Verborgen')
        make_task(self.admin, role=other, title=hidden, due_date=date.today().isoformat())
        db.update_user(self.uid, {'vis_scope': 'self', 'employee_role': self.role})
        self.auto(1)
        seen = []
        with mock.patch.object(ai_classifier, 'write_briefing', side_effect=lambda d, **k: (seen.append(d), ('x', ''))[1]):
            briefings.run_agent(force=True)
        self.assertTrue(seen)
        self.assertFalse(any(hidden in d for d in seen))

    def test_error_of_one_user_does_not_stop_run(self):
        self.auto(1)
        with mock.patch.object(ai_classifier, 'write_briefing', side_effect=RuntimeError('kaputt')):
            res = agents.execute('briefing', 'manual')
        self.assertGreaterEqual(res['errors'], 1)
        self.assertFalse(res['failed'])
        self.assertTrue(json.loads(self.notices('briefing')[0]['detail'])['failed'])

    def test_admin_card(self):
        r = self.admin.put('/api/admin/agents/briefing', json={'start': '06:30', 'enabled': True})
        self.assertEqual(r.get_json()['config']['start'], '06:30')
        self.assertEqual(self.admin.put('/api/admin/agents/briefing', json={'start': '25:00'}).status_code, 400)
        self.admin.put('/api/admin/agents/briefing', json={'start': '07:00'})


class ProjectLeadTest(Base):
    def project(self, status='active', owner=None):
        cust, name = uniq('Kunde'), uniq('Projekt')
        cid = self.admin.post('/api/customers', json={'name': cust}).get_json()['id']
        pid = self.admin.post('/api/project-master', json={'customer_id': cid, 'name': name}).get_json()['id']
        self.admin.put(f'/api/project-master/{pid}', json={'name': name, 'owner_role': owner or self.role})
        if status != 'active':
            db.set_project_status(pid, status)
        return cust, name

    def text(self):
        with mock.patch.object(ai_classifier, 'write_briefing', return_value=('', 'aus')) as m:
            self.auto(1)
            briefings.run_agent(force=True)
            who = f'Mitarbeiter: {db.get_employees()[self.role]["name"]}\n'
            call = next(c for c in m.call_args_list if who in c[0][0])
        return wait_ready(self.c)['text'], call[1]['projects']

    def test_led_projects_with_colleagues_tasks(self):
        cust, name = self.project()
        paused = self.project('paused')[1]
        foreign = self.project(owner=make_employee())[1]
        other = make_employee(name=uniq('Kollege'))
        title = uniq('Spaet')
        make_task(self.admin, role=other, title=title, customer=cust, project=name,
                  due_date=(date.today() - timedelta(days=3)).isoformat(), estimated_hours=4)
        text, projects = self.text()
        self.assertTrue(projects)
        self.assertIn(f'{cust} · {name} | Ampel', text)
        self.assertIn('1 offen, davon 1 überfällig', text)
        self.assertIn(f'gefährdet: {title} | {db.get_employees()[other]["name"]}', text)
        self.assertNotIn(paused, text)
        self.assertNotIn(foreign, text)

    def test_own_visibility_still_applies(self):
        cust, name = self.project()
        title = uniq('Geheim')
        make_task(self.admin, role=make_employee(), title=title, customer=cust, project=name,
                  due_date=(date.today() - timedelta(days=3)).isoformat())
        db.update_user(self.uid, {'vis_scope': 'self'})
        text, _ = self.text()
        self.assertIn(name, text)
        self.assertNotIn(title, text)

    def test_no_projects_no_section(self):
        text, projects = self.text()
        self.assertFalse(projects)
        self.assertNotIn('MEINE PROJEKTE', text)

    def test_prompt_gets_project_rules(self):
        self.ai.stop()
        try:
            with mock.patch.object(ai_classifier, '_lm_post', return_value='ok') as m:
                ai_classifier.write_briefing('x', projects=True)
                ai_classifier.write_briefing('x')
        finally:
            self.ai.start()
        self.assertIn('MY PROJECTS', m.call_args_list[0][0][0])
        self.assertNotIn('MY PROJECTS', m.call_args_list[1][0][0])


class UnusedTest(Base):
    START = date(2026, 9, 7)

    def ask(self, days):
        briefings._track_unused(self.uid, self.START + timedelta(days=days))
        return bool(self.notices('briefing_unused'))

    def test_asks_after_four_weeks_yes(self):
        self.auto(1)
        self.assertFalse(self.ask(0))
        self.assertFalse(self.ask(21))
        self.assertTrue(self.ask(28))
        self.ask(35)
        self.assertEqual(len(self.notices('briefing_unused')), 1)     # keine zweite Frage daneben
        r = self.c.post('/api/briefing/unused', json={'manual': True}).get_json()
        self.assertEqual(r['mode'], 'manual')
        self.assertEqual(self.notices('briefing_unused'), [])

    def test_no_asks_again_after_four_more_weeks(self):
        self.auto(1)
        self.ask(0)
        self.assertTrue(self.ask(28))
        self.assertEqual(self.c.post('/api/briefing/unused', json={'manual': False}).get_json()['mode'], 'auto')
        self.assertFalse(self.ask(35))
        self.assertFalse(self.ask(56))
        self.assertTrue(self.ask(63))

    def test_use_resets(self):
        self.auto(1)
        self.ask(0)
        self.ask(28)
        bid = db.create_briefing(self.uid, '', 'auto')
        db.finish_briefing(bid, 'ready', 'x', True)
        self.c.post(f'/api/briefing/{bid}/open')
        self.assertEqual(self.notices('briefing_unused'), [])
        self.assertFalse(self.ask(35))
        self.c.post('/api/briefing', json={})     # selbst erzeugen zählt auch als Nutzung
        wait_ready(self.c)
        self.assertEqual(db.get_user_settings(self.uid)['briefing_unused_since'], '')

    def test_question_survives_until_answered(self):
        self.auto(1)
        self.ask(0)
        self.ask(28)
        with db.get_conn() as conn:
            conn.execute("UPDATE bell_notices SET created_at='2020-01-01T00:00:00', updated_at='2020-01-01T00:00:00' "
                         "WHERE user_id=?", (self.uid,))
            conn.commit()
        db.purge_notices(30)
        self.assertEqual(len(self.notices('briefing_unused')), 1)

    def test_answer_needs_bool(self):
        self.assertEqual(self.c.post('/api/briefing/unused', json={}).status_code, 400)


if __name__ == '__main__':
    unittest.main()
