# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Planungszeitraum (dispatch_default_days): Spaltenkopf, Verteilung und Briefing rechnen gleich."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import re
import unittest
from datetime import date, timedelta

import db
import routes
from tests._helpers import admin_client, make_employee, make_task


class PlanningPeriod(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee(weekly_hours=40)
        self._saved = db.get_settings().get('dispatch_default_days') or '14'
        self.addCleanup(lambda: db.set_settings({'dispatch_default_days': self._saved}))

    def days(self, n):
        r = self.admin.put('/api/admin/ai-settings', json={'dispatch_default_days': str(n)})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.admin.get('/api/config').get_json()['dispatch_default_days'], n)

    def snapshot(self):
        emps = {self.role: db.get_employees()[self.role]}
        open_tasks = [t for t in db.get_all_tasks() if t['status'] != 'Erledigt']
        return routes._planning_snapshot(emps, open_tasks, routes._base_horizon())[self.role]

    def briefing(self):
        text = routes._briefing_data(self.role)
        title = re.search(r'KAPAZITÄT NÄCHSTE (.+?) \(', text)[1]
        load, cap = re.search(r'KAPAZITÄT.*?\n- [^\n]*?: ([\d.]+) h von ([\d.]+) h', text, re.S).groups()
        return title, float(load), float(cap)

    def test_briefing_and_distribution_name_the_same_figures(self):
        soon, later = (date.today() + timedelta(days=n) for n in (3, 40))
        t = make_task(self.admin, role=self.role, estimated_hours=20, due_date=soon.isoformat())
        make_task(self.admin, role=self.role, estimated_hours=200, due_date=later.isoformat())
        db.create_time_entry(t['id'], {'employee_role': self.role, 'entry_date': date.today().isoformat(),
                                       'start_time': '', 'end_time': '', 'hours': 5, 'activity_type': 'x'})
        loads = []
        for days, title in ((7, '7 TAGE'), (14, '2 WOCHEN'), (84, '12 WOCHEN'), (10, '10 TAGE')):
            with self.subTest(days=days):
                self.days(days)
                snap, brief = self.snapshot(), self.briefing()
                self.assertEqual(brief[0], title)
                self.assertAlmostEqual(brief[1], snap['load'], places=1)
                self.assertAlmostEqual(brief[2], snap['cap'], delta=0.06)
                loads.append(snap['load'])
        self.assertLess(loads[0], loads[2])          # längerer Zeitraum sieht mehr Arbeit
        self.assertAlmostEqual(loads[2], 215, places=0)   # Restaufwand: 20 − 5 + 200

    def test_cards_save_independently(self):
        """Jede Karte der KI-Einstellungen schickt nur ihre Felder; die übrigen bleiben stehen."""
        before = self.admin.get('/api/admin/ai-settings').get_json()
        self.addCleanup(lambda: db.set_settings({'title_spellcheck': before['title_spellcheck']}))
        after = self.admin.put('/api/admin/ai-settings', json={'title_spellcheck': '0'}).get_json()
        self.assertEqual({k for k in after if after[k] != before[k]} - {'title_spellcheck'}, set())


if __name__ == '__main__':
    unittest.main()
