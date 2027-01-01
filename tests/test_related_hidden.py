# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verbundene Aufgaben (Haupt-/Unteraufgabe, Geschwister) und Sichtbarkeit:
GET /subtasks liefert nur sichtbare Unteraufgaben; verdeckte nennt
GET /related-hidden nur als Anzahl je Team/Standort — ohne ID oder Titel."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import unittest

import db
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq


class RelatedHidden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.team = db.create_team(uniq('Team'))
        cls.loc = db.create_location(uniq('Ort'))
        cls.me = make_employee()
        cls.other = make_employee(team_id=cls.team['id'], location_id=cls.loc['id'])
        cls.user = make_user(employee_role=cls.me, vis_scope='self')
        cls.c = client_for(cls.user)

    def _family(self, parent_role):
        parent = make_task(self.admin, role=parent_role, title=uniq('Haupt'))
        own = make_task(self.admin, role=self.me, title=uniq('SubEigen'), parent_task_id=parent['id'])
        hidden = make_task(self.admin, role=self.other, title=uniq('SubFremd'), parent_task_id=parent['id'])
        return parent, own, hidden

    def test_subtasks_filtered(self):
        parent, own, hidden = self._family(self.me)
        subs = self.c.get(f'/api/tasks/{parent["id"]}/subtasks').get_json()
        self.assertEqual([s['id'] for s in subs], [own['id']])
        # Admin sieht weiterhin beide
        subs = self.admin.get(f'/api/tasks/{parent["id"]}/subtasks').get_json()
        self.assertEqual({s['id'] for s in subs}, {own['id'], hidden['id']})

    def test_hint_names_team_and_location_only(self):
        parent, _own, hidden = self._family(self.me)
        r = self.c.get(f'/api/tasks/{parent["id"]}/related-hidden')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {'hidden': [
            {'team': self.team['name'], 'location': self.loc['name'], 'count': 1}]})
        raw = r.get_data(as_text=True)
        self.assertNotIn(hidden['id'], raw)
        self.assertNotIn(hidden['title'], raw)
        # Der Sprung selbst bleibt zu: die verdeckte Aufgabe ist per ID nicht erreichbar
        self.assertEqual(self.c.get(f'/api/tasks/{hidden["id"]}/subtasks').status_code, 404)

    def test_hidden_parent_and_sibling_from_subtask(self):
        _parent, own, _hidden = self._family(self.other)
        got = self.c.get(f'/api/tasks/{own["id"]}/related-hidden').get_json()
        self.assertEqual(got['hidden'], [
            {'team': self.team['name'], 'location': self.loc['name'], 'count': 2}])

    def test_admin_and_unrelated(self):
        parent, _own, _hidden = self._family(self.me)
        self.assertEqual(self.admin.get(f'/api/tasks/{parent["id"]}/related-hidden').get_json(),
                         {'hidden': []})
        solo = make_task(self.admin, role=self.me, title=uniq('Solo'))
        self.assertEqual(self.c.get(f'/api/tasks/{solo["id"]}/related-hidden').get_json(),
                         {'hidden': []})

    def test_hidden_task_itself_is_404(self):
        _parent, _own, hidden = self._family(self.me)
        self.assertEqual(self.c.get(f'/api/tasks/{hidden["id"]}/related-hidden').status_code, 404)


if __name__ == '__main__':
    unittest.main()
