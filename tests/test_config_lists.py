# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Einstellbare Listen: Leistungsarten mit „zählt gegen Budget“, Abwesenheitsarten,
Stunden je Personentag (Issue #18)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import json
import unittest

import config
import db
from tests._helpers import admin_client, make_employee, make_task, uniq


class Lists(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self._saved = {k: db.get_settings().get(k, '') for k in
                       ('activity_types', 'activity_type_warranty', 'absence_kinds_custom', 'hours_per_day')}
        db.set_settings({'time_unreleased_mode': 'allow', 'time_budget_pct': '0'})

    def tearDown(self):
        with db.get_conn() as conn:   # eigene Zeiteinträge weg — andere Tests zählen alle
            conn.execute("DELETE FROM time_entries WHERE employee_role=?", (self.role,))
            conn.commit()
        db.set_settings(self._saved)

    def put(self, **body):
        return self.admin.put('/api/admin/time-settings', json=body)

    def book(self, task, hours, activity, reason=None):
        body = {'entry_date': '2026-12-01', 'employee_role': self.role, 'hours': hours,
                'activity_type': activity, 'text': 'x'}
        if reason:
            body['over_budget_reason'] = reason
        return self.admin.post(f"/api/tasks/{task['id']}/time-entries", json=body)

    def test_defaults(self):
        got = self.admin.get('/api/admin/time-settings').get_json()
        self.assertEqual([t['name'] for t in got['activity_types']], config.ACTIVITY_TYPES)
        self.assertEqual(got['activity_type_warranty'], 'Gewährleistung')
        self.assertEqual(got['hours_per_day'], 8)

    def test_warranty_does_not_count_against_budget(self):
        t = make_task(self.admin, role=self.role, estimated_hours=2)
        self.assertEqual(self.book(t, 2, 'Abrechenbar').status_code, 201)
        # Gewährleistung über dem Budget: keine Begründung nötig
        self.assertEqual(self.book(t, 3, 'Gewährleistung').status_code, 201)
        # Abrechenbar darüber: Begründung nötig
        self.assertEqual(self.book(t, 1, 'Abrechenbar').status_code, 409)

    def test_add_type_with_flag(self):
        types = [{'name': 'Abrechenbar', 'budget': True}, {'name': 'Gewährleistung', 'budget': False},
                 {'name': 'Hotline', 'budget': True}, {'name': 'Kulanz', 'budget': False}]
        self.assertEqual(self.put(activity_types=types).status_code, 200)
        cfg = self.admin.get('/api/config').get_json()
        self.assertIn('Kulanz', cfg['activity_types'])
        t = make_task(self.admin, role=self.role, estimated_hours=1)
        self.assertEqual(self.book(t, 5, 'Kulanz').status_code, 201)

    def test_rename_moves_entries(self):
        t = make_task(self.admin, role=self.role, estimated_hours=10)
        self.book(t, 1, 'Hotline')
        types = self.admin.get('/api/admin/time-settings').get_json()['activity_types']
        for x in types:
            if x['name'] == 'Hotline':
                x.update(name='Support-Hotline', old='Hotline')
        r = self.put(activity_types=types)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(db.get_time_entries(t['id'])[0]['activity_type'], 'Support-Hotline')

    def test_used_type_cannot_disappear(self):
        t = make_task(self.admin, role=self.role, estimated_hours=10)
        self.book(t, 1, 'Hotline')
        r = self.put(activity_types=[{'name': 'Abrechenbar', 'budget': True}])
        self.assertEqual(r.status_code, 400)

    def test_custom_absence_kind(self):
        self.assertEqual(self.put(absence_kinds_custom=['Elternzeit']).status_code, 200)
        r = self.admin.post('/api/absences', json={'role': self.role, 'start_date': '2027-02-01',
                                                   'end_date': '2027-02-03', 'kind': 'Elternzeit'})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        bad = self.admin.post('/api/absences', json={'role': self.role, 'start_date': '2027-03-01',
                                                     'end_date': '2027-03-01', 'kind': 'Sabbatical'})
        self.assertEqual(bad.status_code, 400)

    def test_hours_per_day(self):
        self.assertEqual(self.put(hours_per_day=7.5).status_code, 200)
        self.assertEqual(db.hours_per_day(), 7.5)
        self.assertEqual(self.put(hours_per_day=30).status_code, 400)


class NumberFormat(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self._saved = {k: db.get_settings().get(k, '') for k in
                       ('ticket_autonumber_enabled', 'ticket_number_prefix')}

    def tearDown(self):
        db.set_settings(self._saved)

    def test_sage_format_unchanged(self):
        import routes
        self.assertEqual(routes._find_ticket_id('Re: #ID.000.123.456# Druckerproblem'), '#ID.000.123.456#')

    def test_own_prefix_recognized(self):
        import routes
        db.set_settings({'ticket_autonumber_enabled': '1', 'ticket_number_prefix': 'SV-'})
        self.assertEqual(routes._find_ticket_id('AW: sv-1042 Rückfrage'), 'SV-1042')
        db.set_settings({'ticket_number_prefix': ''})
        self.assertEqual(routes._find_ticket_id('Rechnung 1042'), '')


if __name__ == '__main__':
    unittest.main()
