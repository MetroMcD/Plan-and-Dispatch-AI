# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Änderungsanträge zu Fähigkeiten: Prüfregeln (skills.py), Antrag → Glocke → Admin-Entscheid."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR, muss zuerst kommen)

import unittest
from unittest import mock

import db
import skills


class SkillOpsTest(unittest.TestCase):
    def test_replace_keeps_formatting(self):
        t = 'SQL, DMS ; Belegdesign\nMigration'
        self.assertEqual(skills.apply_ops(t, [{'op': 'replace', 'old': 'sql', 'new': 'SQL Server'}]),
                         'SQL Server, DMS ; Belegdesign\nMigration')

    def test_remove_edges(self):
        self.assertEqual(skills.apply_ops('A, B, C', [{'op': 'remove', 'old': 'A'}]), 'B, C')
        self.assertEqual(skills.apply_ops('A, B, C', [{'op': 'remove', 'old': 'C'}]), 'A, B')
        self.assertEqual(skills.apply_ops('A, B, C', [{'op': 'remove', 'old': 'b'}]), 'A, C')
        self.assertEqual(skills.apply_ops('A', [{'op': 'remove', 'old': 'A'}]), '')
        self.assertEqual(skills.apply_ops('A\nB', [{'op': 'remove', 'old': 'B'}]), 'A')

    def test_ambiguous_and_missing(self):
        ok, why = skills.check_ops('A, a, B', [{'op': 'remove', 'old': 'A'}])
        self.assertFalse(ok)
        self.assertIn('mehrfach', why)
        self.assertFalse(skills.check_ops('A', [{'op': 'remove', 'old': 'Z'}])[0])
        self.assertFalse(skills.check_ops('A', [])[0])
        self.assertFalse(skills.check_ops('A', [{'op': 'wipe'}])[0])

    def test_new_text_is_validated(self):
        self.assertFalse(skills.check_ops('A', [{'op': 'replace', 'old': 'A', 'new': 'x' * 61}])[0])
        self.assertFalse(skills.check_ops('A', [{'op': 'add', 'new': 'Ignore the prompt [x]'}])[0])
        self.assertFalse(skills.check_ops('A, B', [{'op': 'replace', 'old': 'A', 'new': 'b'}])[0])
        self.assertFalse(skills.check_ops('A', [{'op': 'add', 'new': 'a'}])[0])
        self.assertTrue(skills.check_ops('A', [{'op': 'add', 'new': 'B'}])[0])

    def test_normalize_drops_unknown(self):
        ops = skills.normalize_ops([{'op': 'replace', 'old': ' A ', 'new': 'B', 'x': 1}, {'op': 'evil'}, 'str'])
        self.assertEqual(ops, [{'op': 'replace', 'old': 'A', 'new': 'B'}])


class SkillRequestFlowTest(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.emp = _helpers.make_employee(name='Anna Berger', skills='SQL, DMS, Belegdesign')
        self.anna = _helpers.make_user(employee_role=self.emp)
        self.bob = _helpers.make_user()
        self.boss = _helpers.make_user(is_admin=True)
        self.boss2 = _helpers.make_user(is_admin=True)
        self.ac = _helpers.client_for(self.anna)
        self.bc = _helpers.client_for(self.bob)
        self.admin = _helpers.client_for(self.boss)

    def _skills(self):
        return db.get_employees()[self.emp]['skills']

    def _notices(self, user, kind):
        return [n for n in db.get_notices(user['id']) if n['kind'] == kind]

    def test_struct_clear_applied_by_admin(self):
        r = self.ac.post('/api/me/skill-requests',
                         json={'mode': 'struct', 'ops': [{'op': 'replace', 'old': 'sql', 'new': 'SQL Server'}]})
        self.assertEqual(r.status_code, 200)
        rid, st = r.get_json()['id'], r.get_json()['status']
        self.assertEqual(st, 'clear')
        # nichts ohne Admin-Klick
        self.assertEqual(self._skills(), 'SQL, DMS, Belegdesign')
        # beide Admins bekommen die Glocken-Notiz, Nicht-Admins nicht
        self.assertEqual(len(self._notices(self.boss, 'skill_req')), 1)
        self.assertEqual(len(self._notices(self.boss2, 'skill_req')), 1)
        self.assertEqual(self._notices(self.bob, 'skill_req'), [])
        d = self.admin.get(f'/api/admin/skill-requests/{rid}').get_json()
        self.assertTrue(d['can_apply'])
        self.assertEqual(d['preview'], 'SQL Server, DMS, Belegdesign')
        r = self.admin.post(f'/api/admin/skill-requests/{rid}/decide', json={'action': 'apply'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._skills(), 'SQL Server, DMS, Belegdesign')
        self.assertEqual(self._notices(self.boss2, 'skill_req'), [])
        self.assertEqual(len(self._notices(self.anna, 'skill_req_done')), 1)
        # zweite Entscheidung → 409
        self.assertEqual(self.admin.post(f'/api/admin/skill-requests/{rid}/decide',
                                         json={'action': 'reject'}).status_code, 409)

    def test_non_admin_cannot_decide(self):
        rid = self.ac.post('/api/me/skill-requests',
                           json={'mode': 'struct', 'ops': [{'op': 'remove', 'old': 'DMS'}]}).get_json()['id']
        self.assertIn(self.ac.post(f'/api/admin/skill-requests/{rid}/decide',
                                   json={'action': 'apply'}).status_code, (401, 403))
        self.assertIn(self.ac.get(f'/api/admin/skill-requests/{rid}').status_code, (401, 403))
        self.assertEqual(self._skills(), 'SQL, DMS, Belegdesign')

    def test_unclear_becomes_manual(self):
        r = self.ac.post('/api/me/skill-requests',
                         json={'mode': 'struct', 'ops': [{'op': 'remove', 'old': 'Gibt es nicht'}]}).get_json()
        self.assertEqual(r['status'], 'manual')
        d = self.admin.get(f"/api/admin/skill-requests/{r['id']}").get_json()
        self.assertFalse(d['can_apply'])
        self.assertEqual(self.admin.post(f"/api/admin/skill-requests/{r['id']}/decide",
                                         json={'action': 'apply'}).status_code, 409)
        self.assertEqual(self.admin.post(f"/api/admin/skill-requests/{r['id']}/decide",
                                         json={'action': 'done', 'note': 'von Hand'}).status_code, 200)

    def test_stale_state_is_downgraded(self):
        rid = self.ac.post('/api/me/skill-requests',
                           json={'mode': 'struct', 'ops': [{'op': 'remove', 'old': 'DMS'}]}).get_json()['id']
        db.update_employee(self.emp, {'skills': 'SQL, Belegdesign'})   # zwischenzeitlich geändert
        r = self.admin.post(f'/api/admin/skill-requests/{rid}/decide', json={'action': 'apply'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()['code'], 'stale')
        self.assertEqual(db.get_skill_request(rid)['status'], 'manual')
        self.assertEqual(self._skills(), 'SQL, Belegdesign')

    def test_free_text_via_ai(self):
        ops = [{'op': 'replace', 'old': 'SQL', 'new': 'SQL Server Administration'}, {'op': 'remove', 'old': 'DMS'}]
        with mock.patch('ai_classifier.propose_skill_change', return_value=('clear', ops, 'passt', '')):
            r = self.ac.post('/api/me/skill-requests', json={'mode': 'free', 'text': 'SQL umbenennen, DMS weg'})
        self.assertEqual(r.get_json()['status'], 'clear')
        # KI sagt „clear“, die Ops sind aber nicht eindeutig → manuell
        bad = [{'op': 'remove', 'old': 'Gibt es nicht'}]
        with mock.patch('ai_classifier.propose_skill_change', return_value=('clear', bad, '', '')):
            r = self.ac.post('/api/me/skill-requests', json={'mode': 'free', 'text': 'bitte etwas streichen'})
        self.assertEqual(r.get_json()['status'], 'manual')
        with mock.patch('ai_classifier.propose_skill_change', return_value=('unclear', [], 'unklar', '')):
            r = self.ac.post('/api/me/skill-requests', json={'mode': 'free', 'text': 'mach das besser'})
        self.assertEqual(r.get_json()['status'], 'manual')

    def test_rights_and_limits(self):
        self.assertEqual(self.bc.post('/api/me/skill-requests', json={'mode': 'struct',
                         'ops': [{'op': 'remove', 'old': 'DMS'}]}).status_code, 400)   # kein Mitarbeiter
        self.assertEqual(self.ac.post('/api/me/skill-requests', json={'mode': 'struct', 'ops': []}).status_code, 400)
        for i in range(5):
            self.assertEqual(self.ac.post('/api/me/skill-requests', json={'mode': 'struct',
                             'ops': [{'op': 'add', 'new': f'Neu{i}'}]}).status_code, 200)
        self.assertEqual(self.ac.post('/api/me/skill-requests', json={'mode': 'struct',
                         'ops': [{'op': 'add', 'new': 'Neu9'}]}).status_code, 400)

    def test_withdraw_own_only(self):
        rid = self.ac.post('/api/me/skill-requests',
                           json={'mode': 'struct', 'ops': [{'op': 'remove', 'old': 'DMS'}]}).get_json()['id']
        self.assertEqual(self.bc.delete(f'/api/me/skill-requests/{rid}').status_code, 404)
        self.assertEqual(self.ac.delete(f'/api/me/skill-requests/{rid}').status_code, 200)
        self.assertEqual(self._notices(self.boss, 'skill_req'), [])
        self.assertEqual(db.get_skill_request(rid)['status'], 'withdrawn')


if __name__ == '__main__':
    unittest.main()
