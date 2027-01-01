# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Berechtigungen v2 (v2.170): Sichtbarkeitsstufen und Zuweisungsrechte.

Team als Standard, Benutzer optional abweichend; Planer/Admins unbeschränkt; Umhängen
zwischen Dritten nur für Planer; Einmal-Migration aus no_reassign/Fremdeinträgen."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import unittest

import db
import routes
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq

ALL = {r: 1 for r in db.ASSIGN_RIGHTS}
NONE = {r: 0 for r in db.ASSIGN_RIGHTS}


def _ids(client):
    return {t['id'] for t in client.get('/api/tasks').get_json()}


class Scopes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.ta = db.create_team(uniq('A'))['id']
        cls.tb = db.create_team(uniq('B'))['id']
        cls.tc = db.create_team(uniq('C'))['id']
        cls.me = make_employee(team_id=cls.ta)
        cls.mate = make_employee(team_id=cls.ta)
        cls.eb = make_employee(team_id=cls.tb)
        cls.ec = make_employee(team_id=cls.tc)
        cls.en = make_employee()   # ohne Team
        cls.t = {r: make_task(cls.admin, role=r)['id']
                 for r in (cls.me, cls.mate, cls.eb, cls.ec, cls.en, 'inbox')}

    def _seen(self, **user):
        c = client_for(make_user(employee_role=self.me, **user))
        ids = _ids(c)
        return {r for r, tid in self.t.items() if tid in ids}

    def _team(self, scope, teams=()):
        r = self.admin.put(f'/api/admin/teams/{self.ta}',
                           json={'vis_scope': scope, 'visible_teams': list(teams)})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def tearDown(self):
        self._team('all')

    def test_team_levels(self):
        self._team('self')
        self.assertEqual(self._seen(), {'inbox', self.me})
        self._team('team')
        self.assertEqual(self._seen(), {'inbox', self.me, self.mate, self.en})
        self._team('teams', [self.tb])
        self.assertEqual(self._seen(), {'inbox', self.me, self.mate, self.en, self.eb})
        self._team('all')
        self.assertEqual(self._seen(), set(self.t))

    def test_user_override_replaces_team(self):
        self._team('self')
        self.assertEqual(self._seen(vis_scope='all'), set(self.t))
        self._team('all')
        self.assertEqual(self._seen(vis_scope='team'), {'inbox', self.me, self.mate, self.en})
        self.assertEqual(self._seen(vis_scope='teams', scope_teams=self.tc),
                         {'inbox', self.me, self.mate, self.en, self.ec})

    def test_location_filter_still_intersects(self):
        self.assertEqual(self._seen(visible_teams=self.ta), {'inbox', self.me, self.mate})

    def test_single_route_404_outside_scope(self):
        self._team('self')
        c = client_for(make_user(employee_role=self.me))
        self.assertEqual(c.get(f'/api/tasks/{self.t[self.mate]}/comments').status_code, 404)

    def test_me_reports_scope_and_compat_flags(self):
        self._team('self')
        me = client_for(make_user(employee_role=self.me)).get('/api/me').get_json()
        self.assertEqual(me['vis_scope'], 'self')
        self.assertFalse(me['web_see_foreign'])

    def test_unknown_scope_rejected(self):
        r = self.admin.put(f'/api/admin/teams/{self.ta}', json={'vis_scope': 'galaxy'})
        self.assertEqual(r.status_code, 400)
        u = make_user()
        r = self.admin.put(f"/api/admin/users/{u['id']}", json={'vis_scope': 'galaxy'})
        self.assertEqual(r.status_code, 400)


class AssignRule(unittest.TestCase):
    """Die reine Regel (routes.assign_allowed) — Zwilling von board.js _assignAllowed."""

    emps = {'me': {'team_id': 'A'}, 'mate': {'team_id': 'A'},
            'far': {'team_id': 'B'}, 'loner': {'team_id': ''}}

    def ok(self, rights, old, new):
        return routes.assign_allowed(rights, 'me', old, new, self.emps)

    def test_always_allowed(self):
        for old, new in (('me', 'inbox'), (None, 'inbox'), (None, 'me'), ('mate', 'mate')):
            self.assertTrue(self.ok(NONE, old, new), (old, new))

    def test_each_right(self):
        cases = {'take_inbox': ('inbox', 'me'), 'take_team': ('mate', 'me'),
                 'give_team': ('me', 'mate'), 'take_other': ('far', 'me'),
                 'give_other': ('me', 'far')}
        for right, (old, new) in cases.items():
            self.assertFalse(self.ok(NONE, old, new), right)
            self.assertTrue(self.ok({**NONE, right: 1}, old, new), right)

    def test_creation_for_colleague_needs_give(self):
        self.assertFalse(self.ok(NONE, None, 'mate'))
        self.assertTrue(self.ok({**NONE, 'give_team': 1}, None, 'mate'))
        self.assertTrue(self.ok({**NONE, 'give_other': 1}, None, 'far'))

    def test_teamless_counts_as_other(self):
        self.assertFalse(self.ok({**NONE, 'take_team': 1}, 'loner', 'me'))
        self.assertTrue(self.ok({**NONE, 'take_other': 1}, 'loner', 'me'))

    def test_between_third_parties_never(self):
        for old, new in (('inbox', 'mate'), ('mate', 'inbox'), ('mate', 'far'), ('far', 'loner')):
            self.assertFalse(self.ok(ALL, old, new), (old, new))


class AssignRoutes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.team = db.create_team(uniq('Zuweisen'))['id']
        cls.me = make_employee(team_id=cls.team)
        cls.mate = make_employee(team_id=cls.team)
        cls.far = make_employee()

    def _client(self, **user):
        return client_for(make_user(employee_role=self.me, **user))

    def _set_team(self, **rights):
        db.update_team(self.team, rights={**ALL, **rights})

    def tearDown(self):
        db.update_team(self.team, rights=ALL)

    def test_member_pulls_from_inbox(self):
        self._set_team(take_team=0, give_team=0, take_other=0, give_other=0)
        c = self._client()
        t = make_task(self.admin)
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'role': self.me}).status_code, 200)

    def test_inbox_pull_can_be_disabled(self):
        self._set_team(take_inbox=0)
        c = self._client()
        t = make_task(self.admin)
        r = c.put(f"/api/tasks/{t['id']}", json={'role': self.me})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json()['code'], 'reassign_locked')

    def test_give_and_take_within_team(self):
        self._set_team(give_team=0)
        c = self._client()
        mine = make_task(self.admin, role=self.me)
        self.assertEqual(c.put(f"/api/tasks/{mine['id']}", json={'role': self.mate}).status_code, 403)
        theirs = make_task(self.admin, role=self.mate)
        self.assertEqual(c.put(f"/api/tasks/{theirs['id']}", json={'role': self.me}).status_code, 200)
        self.assertEqual(c.post('/api/tasks', json={'title': 'x', 'role': self.mate}).status_code, 403)

    def test_cross_team_rights(self):
        self._set_team(take_other=0)
        c = self._client()
        far = make_task(self.admin, role=self.far)
        self.assertEqual(c.put(f"/api/tasks/{far['id']}", json={'role': self.me}).status_code, 403)
        mine = make_task(self.admin, role=self.me)
        self.assertEqual(c.put(f"/api/tasks/{mine['id']}", json={'role': self.far}).status_code, 200)

    def test_third_party_only_planner(self):
        t = make_task(self.admin, role=self.mate)
        self.assertEqual(self._client().put(f"/api/tasks/{t['id']}",
                                            json={'role': self.far}).status_code, 403)
        planner = self._client(may_plan=1)
        self.assertEqual(planner.put(f"/api/tasks/{t['id']}", json={'role': self.far}).status_code, 200)

    def test_user_override_beats_team(self):
        self._set_team(give_team=0)
        c = self._client(assign_override=1, **ALL)
        mine = make_task(self.admin, role=self.me)
        self.assertEqual(c.put(f"/api/tasks/{mine['id']}", json={'role': self.mate}).status_code, 200)

    def test_unlinked_user_unrestricted(self):
        c = client_for(make_user())
        t = make_task(self.admin, role=self.mate)
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'role': self.far}).status_code, 200)
        self.assertIsNone(c.get('/api/me').get_json()['assign'])

    def test_me_reports_rights(self):
        self._set_team(give_other=0)
        me = self._client().get('/api/me').get_json()
        self.assertFalse(me['assign']['give_other'])
        self.assertTrue(me['reassign_locked'])   # iOS-Kompatibilität: ein Recht fehlt

    def test_import_coerces_to_inbox(self):
        self._set_team(give_team=0)
        c = self._client()
        title = uniq('Imp')
        r = c.post('/api/import', json={'tasks': [{'title': title, 'role': self.mate}]})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(next(t for t in db.get_all_tasks() if t['title'] == title)['role'], 'inbox')

    def test_admin_team_api_roundtrip(self):
        r = self.admin.put(f'/api/admin/teams/{self.team}', json={'give_other': False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['give_other'], 0)
        self.assertEqual(r.get_json()['take_inbox'], 1)

    def test_legacy_no_reassign_api(self):
        r = self.admin.put(f'/api/admin/teams/{self.team}', json={'no_reassign': True})
        row = r.get_json()
        self.assertEqual(row['take_inbox'], 1)
        self.assertEqual(sum(row[k] for k in db.ASSIGN_RIGHTS), 1)


class Migration(unittest.TestCase):

    def test_one_time_migration(self):
        h.get_app()
        team = db.create_team(uniq('Alt'))['id']
        other = db.create_team(uniq('Sicht'))['id']
        emp_t = make_employee(team_id=team)
        emp_l = make_employee()
        with db.get_conn() as conn:
            conn.execute("UPDATE teams SET no_reassign=1, visible_teams=?, vis_scope='' WHERE id=?",
                         (f'{team},{other}', team))
            conn.execute("UPDATE employees SET no_reassign=1 WHERE role=?", (emp_l,))
            conn.commit()
        u_lock = make_user(employee_role=emp_l)
        u_foreign = make_user(employee_role=emp_t, web_see_foreign=0)
        with db.get_conn() as conn:
            conn.execute("DELETE FROM settings WHERE key='perm_v2_migrated'")
            db._migrate_perm_v2(conn)
        t = next(x for x in db.get_teams() if x['id'] == team)
        self.assertEqual(t['vis_scope'], 'teams')
        self.assertEqual([t[r] for r in db.ASSIGN_RIGHTS], [1, 0, 0, 0, 0])
        lu = db.get_user(u_lock['id'])
        self.assertEqual(lu['assign_override'], 1)
        self.assertEqual([lu[r] for r in db.ASSIGN_RIGHTS], [1, 0, 0, 0, 0])
        self.assertEqual(db.get_user(u_foreign['id'])['vis_scope'], 'self')
        # zweiter Lauf ändert nichts mehr
        db.update_team(team, rights=ALL)
        with db.get_conn() as conn:
            db._migrate_perm_v2(conn)
        self.assertEqual(next(x for x in db.get_teams() if x['id'] == team)['give_team'], 1)


if __name__ == '__main__':
    unittest.main()
