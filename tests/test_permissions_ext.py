# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leichtgewichtige Zusatzrechte (v2.163): Planer, Nur lesen, Aufgaben löschen,
Umverteilungssperre (Team/Mitarbeiter) und Team-Sichtbarkeit."""
import unittest
from datetime import date

from tests import _helpers as h
from tests._helpers import (admin_client, client_for, make_employee, make_task, make_user,
                            uniq)

import db


def _ids(client):
    return {t['id'] for t in client.get('/api/tasks').get_json()}


class PlannerAndDelete(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()

    def test_delete_requires_flag(self):
        task = make_task(self.admin)
        plain = client_for(make_user())
        self.assertEqual(plain.delete(f"/api/tasks/{task['id']}").status_code, 403)
        deleter = client_for(make_user(may_delete_tasks=1))
        self.assertEqual(deleter.delete(f"/api/tasks/{task['id']}").status_code, 200)

    def test_dispatch_routes_require_planner(self):
        plain = client_for(make_user())
        planner = client_for(make_user(may_plan=1))
        for method, path in [('post', '/api/tasks/auto-dispatch'),
                             ('get', '/api/tasks/auto-dispatch/candidates'),
                             ('post', '/api/tasks/bulk-dispatch'),
                             ('post', '/api/tasks/auto-dispatch/runs')]:
            r = getattr(plain, method)(path, **({'json': {}} if method == 'post' else {}))
            self.assertEqual(r.status_code, 403, path)
            self.assertEqual(r.get_json().get('code'), 'not_planner', path)
            r = getattr(planner, method)(path, **({'json': {}} if method == 'post' else {}))
            self.assertNotEqual(r.status_code, 403, path)

    def test_me_reports_flags(self):
        me = client_for(make_user(may_plan=1, may_delete_tasks=1)).get('/api/me').get_json()
        self.assertTrue(me['can_plan'])
        self.assertTrue(me['can_delete_tasks'])
        self.assertFalse(me['read_only'])
        me = self.admin.get('/api/me').get_json()
        self.assertTrue(me['can_plan'] and me['can_delete_tasks'])

    def test_planner_may_rebuild_foreign_schedule(self):
        other = make_employee()
        plain = client_for(make_user(employee_role=make_employee()))
        self.assertEqual(plain.post('/api/my-schedule/rebuild', json={'role': other}).status_code, 403)
        planner = client_for(make_user(employee_role=make_employee(), may_plan=1))
        self.assertEqual(planner.post('/api/my-schedule/rebuild', json={'role': other}).status_code, 200)


class ReadOnly(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.role = make_employee()
        cls.task = make_task(cls.admin, role=cls.role)
        cls.c = client_for(make_user(employee_role=cls.role, read_only=1))

    def test_board_writes_blocked(self):
        r = self.c.post('/api/tasks', json={'title': 'x', 'role': 'inbox'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json().get('code'), 'read_only')
        r = self.c.put(f"/api/tasks/{self.task['id']}", json={'priority': 'Hoch'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.c.post('/api/tasks/archive', json={}).status_code, 403)

    def test_reads_allowed(self):
        self.assertEqual(self.c.get('/api/tasks').status_code, 200)

    def test_own_comment_and_time_allowed(self):
        r = self.c.post(f"/api/tasks/{self.task['id']}/comments", json={'text': 'Hallo'})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        r = self.c.post(f"/api/tasks/{self.task['id']}/time-entries", json={
            'entry_date': date.today().isoformat(), 'employee_role': self.role,
            'activity_type': h.config.ACTIVITY_TYPES[0], 'hours': 1, 'text': 'Arbeit'})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def test_preferences_allowed(self):
        self.assertEqual(self.c.put('/api/user-settings', json={'compactView': '1'}).status_code, 200)

    def test_board_group_settings_roundtrip(self):
        val = '{"team":["t1"],"location":[]}'
        r = self.c.put('/api/user-settings', json={
            'boardGroupBy': 'location', 'boardGroupCollapsed': val, 'unbekannt': 'x'})
        self.assertEqual(r.status_code, 200)
        got = self.c.get('/api/user-settings').get_json()
        self.assertEqual(got.get('boardGroupBy'), 'location')
        self.assertEqual(got.get('boardGroupCollapsed'), val)
        self.assertNotIn('unbekannt', got)
        # Gruppierung ausgeschaltet
        self.assertEqual(self.c.put('/api/user-settings', json={'boardGroupBy': 'off'}).status_code, 200)
        self.assertEqual(self.c.get('/api/user-settings').get_json().get('boardGroupBy'), 'off')
        # getrennte Spaltenreihenfolge für die Gruppierung
        self.assertEqual(self.c.put('/api/user-settings', json={'colOrderGrouped': '["b","a"]'}).status_code, 200)
        self.assertEqual(self.c.get('/api/user-settings').get_json().get('colOrderGrouped'), '["b","a"]')

    def test_admin_never_read_only(self):
        c = client_for(make_user(is_admin=True, read_only=1))
        self.assertEqual(c.post('/api/tasks', json={'title': 'x', 'role': 'inbox'}).status_code, 201)


class ReassignLock(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.team = db.create_team(uniq('Sperrteam'))['id']
        # Berechtigungen v2: die frühere Sperre = nur „aus dem Eingang nehmen"
        db.update_team(cls.team, rights={r: r == 'take_inbox' for r in db.ASSIGN_RIGHTS})
        cls.own_team_member = make_employee(team_id=cls.team)
        cls.locked_emp = make_employee()
        cls.other = make_employee()

    LOCKED_USER = dict(assign_override=1, **{r: int(r == 'take_inbox') for r in db.ASSIGN_RIGHTS})

    def _check_locked(self, own, **user_fields):
        c = client_for(make_user(employee_role=own, **user_fields))
        self.assertTrue(c.get('/api/me').get_json()['reassign_locked'])
        r = c.post('/api/tasks', json={'title': 'x', 'role': self.other})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json().get('code'), 'reassign_locked')
        t = make_task(self.admin)
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'role': self.other}).status_code, 403)
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'role': own}).status_code, 200)
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'role': 'inbox'}).status_code, 200)
        # fremd zugewiesene Aufgabe: andere Felder ändern bleibt erlaubt (Rolle unverändert)
        t2 = make_task(self.admin, role=self.other)
        self.assertEqual(c.put(f"/api/tasks/{t2['id']}",
                               json={'role': self.other, 'priority': 'Hoch'}).status_code, 200)

    def test_employee_lock(self):
        self._check_locked(self.locked_emp, **self.LOCKED_USER)

    def test_team_lock(self):
        self._check_locked(self.own_team_member)

    def test_unlocked_and_planner(self):
        c = client_for(make_user(employee_role=self.other))
        self.assertEqual(c.post('/api/tasks', json={'title': 'x', 'role': self.locked_emp}).status_code, 201)
        p = client_for(make_user(employee_role=self.locked_emp, may_plan=1))
        self.assertEqual(p.post('/api/tasks', json={'title': 'x', 'role': self.other}).status_code, 201)

    def test_import_falls_back_to_inbox(self):
        c = client_for(make_user(employee_role=self.locked_emp, **self.LOCKED_USER))
        title = uniq('Import')
        r = c.post('/api/import', json={'tasks': [{'title': title, 'role': self.other}]})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        task = next(t for t in db.get_all_tasks() if t['title'] == title)
        self.assertEqual(task['role'], 'inbox')


class TeamVisibility(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.ta = db.create_team(uniq('A'))['id']
        cls.tb = db.create_team(uniq('B'))['id']
        cls.tc = db.create_team(uniq('C'))['id']
        cls.ea = make_employee(team_id=cls.ta)
        cls.eb = make_employee(team_id=cls.tb)
        cls.ec = make_employee(team_id=cls.tc)
        cls.en = make_employee()           # ohne Team
        cls.tasks = {r: make_task(cls.admin, role=r)['id'] for r in (cls.ea, cls.eb, cls.ec, cls.en)}
        r = cls.admin.put(f'/api/admin/teams/{cls.ta}',
                          json={'visible_restricted': True, 'visible_teams': [cls.tb]})
        assert r.status_code == 200, r.get_data(as_text=True)

    def test_restricted_team_sees_selected(self):
        c = client_for(make_user(employee_role=self.ea))
        ids = _ids(c)
        for role in (self.ea, self.eb, self.en):
            self.assertIn(self.tasks[role], ids)
        self.assertNotIn(self.tasks[self.ec], ids)
        self.assertEqual(c.get(f'/api/tasks/{self.tasks[self.ec]}/comments').status_code, 404)

    def test_default_sees_all(self):
        ids = _ids(client_for(make_user(employee_role=self.eb)))
        self.assertTrue(set(self.tasks.values()) <= ids)

    def test_without_team_sees_all(self):
        ids = _ids(client_for(make_user(employee_role=self.en)))
        self.assertTrue(set(self.tasks.values()) <= ids)

    def test_intersection_with_user_setting(self):
        ids = _ids(client_for(make_user(employee_role=self.ea, visible_teams=self.ta)))
        self.assertIn(self.tasks[self.ea], ids)
        self.assertNotIn(self.tasks[self.eb], ids)
        self.assertNotIn(self.tasks[self.ec], ids)

    def test_own_team_only(self):
        t = db.create_team(uniq('Solo'))['id']
        e = make_employee(team_id=t)
        r = self.admin.put(f'/api/admin/teams/{t}', json={'visible_restricted': True, 'visible_teams': []})
        self.assertEqual(r.get_json()['visible_teams'], t)
        ids = _ids(client_for(make_user(employee_role=e)))
        self.assertNotIn(self.tasks[self.ea], ids)

    def _briefing_text(self, c, body):
        from tests.test_briefing import wait_ready
        self.assertEqual(c.post('/api/briefing', json=body).status_code, 202)
        return wait_ready(c)['text']

    def test_briefing_only_visible_roles(self):
        """Das KI-Briefing darf nur Aufgaben und Mitarbeiter der sichtbaren Teams nutzen —
        auch wenn ein nicht sichtbarer Mitarbeiter gezielt angefragt wird."""
        from datetime import date
        today = date.today().isoformat()
        vis_title, hid_title = uniq('SichtbarBrief'), uniq('VerborgenBrief')
        make_task(self.admin, role=self.ea, title=vis_title, due_date=today)
        make_task(self.admin, role=self.eb, title=hid_title, due_date=today)
        c = client_for(make_user(employee_role=self.ea, visible_teams=self.ta))
        full = self._briefing_text(c, {})
        self.assertIn(vis_title, full)
        self.assertNotIn(hid_title, full)
        scoped = self._briefing_text(c, {'role': self.eb})
        self.assertNotIn(hid_title, scoped)
        vr = c.get('/api/config').get_json()['visible_roles']
        self.assertIn(self.ea, vr)
        self.assertNotIn(self.eb, vr)

    def test_delete_team_cleans_lists(self):
        t1 = db.create_team(uniq('X'))['id']
        t2 = db.create_team(uniq('Y'))['id']
        self.admin.put(f'/api/admin/teams/{t1}', json={'visible_restricted': True, 'visible_teams': [t2]})
        self.admin.delete(f'/api/admin/teams/{t2}')
        team = next(x for x in db.get_teams() if x['id'] == t1)
        self.assertEqual(team['visible_teams'], t1)


if __name__ == '__main__':
    unittest.main()
