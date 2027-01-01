#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests Kalender-Übergabe einer Aufgabe: Beginn 08:00, Ende = Beginn + geplante Dauer,
ein Termin je Planungstag, Fallbacks, ICS-Aufbau, Direktlinks, Sichtbarkeit.

Aufruf:  python3 tests/test_calendar_export.py      (kein pytest nötig)
Läuft ausschließlich gegen ein Wegwerf-DATA_DIR.
"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import _helpers  # noqa: F401,E402  (setzt DATA_DIR vor dem Import von db/app)

import calendar_feed  # noqa: E402

TODAY = date.today()
D1, D2, D3 = ((TODAY + timedelta(days=n)).isoformat() for n in (1, 2, 3))
PAST = (TODAY - timedelta(days=2)).isoformat()


def hm(dt):
    return dt.strftime('%H:%M')


class TaskEvents(unittest.TestCase):
    def test_one_event_per_planned_day(self):
        task = {'id': 'a', 'ticket_id': '#ID.1#', 'title': 'Schulung', 'estimated_hours': 16}
        alloc = [{'date': D1, 'hours': 6}, {'date': D2, 'hours': 6}, {'date': D3, 'hours': 4}]
        ev = calendar_feed.task_events(task, alloc, TODAY.isoformat())
        self.assertEqual([(hm(e['start']), hm(e['end'])) for e in ev],
                         [('08:00', '14:00'), ('08:00', '14:00'), ('08:00', '12:00')])
        self.assertEqual([e['summary'] for e in ev],
                         ['#ID.1# Schulung (1/3)', '#ID.1# Schulung (2/3)', '#ID.1# Schulung (3/3)'])

    def test_past_days_dropped_then_fallback(self):
        task = {'id': 'a', 'title': 'T', 'estimated_hours': 2, 'due_date': D2}
        ev = calendar_feed.task_events(task, [{'date': PAST, 'hours': 4}], TODAY.isoformat())
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0]['date'], hm(ev[0]['start']), hm(ev[0]['end'])), (D2, '08:00', '10:00'))

    def test_fallback_caps_at_eight_hours(self):
        ev = calendar_feed.task_events({'id': 'a', 'title': 'T', 'estimated_hours': 16, 'due_date': D1},
                                       [], TODAY.isoformat())
        self.assertEqual((hm(ev[0]['start']), hm(ev[0]['end'])), ('08:00', '16:00'))

    def test_no_estimate_is_one_hour_and_no_due_means_today(self):
        ev = calendar_feed.task_events({'id': 'a', 'title': 'T', 'estimated_hours': 0}, [], TODAY.isoformat())
        self.assertEqual((ev[0]['date'], hm(ev[0]['start']), hm(ev[0]['end'])),
                         (TODAY.isoformat(), '08:00', '09:00'))

    def test_overdue_due_date_moves_to_today(self):
        ev = calendar_feed.task_events({'id': 'a', 'title': 'T', 'estimated_hours': 1, 'due_date': PAST},
                                       [], TODAY.isoformat())
        self.assertEqual(ev[0]['date'], TODAY.isoformat())

    def test_quarter_hour_rounding(self):
        ev = calendar_feed.task_events({'id': 'a', 'title': 'T', 'estimated_hours': 0.5, 'due_date': D1},
                                       [], TODAY.isoformat())
        self.assertEqual(hm(ev[0]['end']), '08:30')


class IcsAndLinks(unittest.TestCase):
    task = {'id': 'tid1', 'ticket_id': '#ID.1#', 'title': 'Müller, Abnahme; Test', 'customer': 'ACME',
            'estimated_hours': 2, 'due_date': D1}

    def test_ics_is_floating_and_uses_export_uid(self):
        ev = calendar_feed.task_events(self.task, [], TODAY.isoformat())
        ics = calendar_feed.build_task_ics(self.task, ev, 'https://x.example')
        self.assertIn(f"DTSTART:{D1.replace('-', '')}T080000\r\n", ics)
        self.assertIn(f"DTEND:{D1.replace('-', '')}T100000\r\n", ics)
        self.assertIn(f"UID:tid1-{D1}@plananddispatch-export", ics)
        self.assertNotIn('Z\r\nDTEND', ics)
        self.assertIn('Müller\\, Abnahme\; Test', ics)

    def test_direct_links_are_encoded(self):
        ev = calendar_feed.task_events(self.task, [], TODAY.isoformat())[0]
        g = calendar_feed.google_url(self.task, ev)
        o = calendar_feed.outlook_url(self.task, ev)
        self.assertIn(f"dates={D1.replace('-', '')}T080000%2F{D1.replace('-', '')}T100000", g)
        self.assertIn('%23ID.1%23', g)
        self.assertIn('startdt=' + D1 + 'T08%3A00%3A00', o)
        self.assertNotIn(' ', g + o)


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = _helpers.admin_client()
        cls.role = _helpers.make_employee()
        cls.other = _helpers.make_employee()
        cls.task = _helpers.make_task(cls.admin, role=cls.role, estimated_hours=3, due_date=D3)

    def test_event_route_and_ics_download(self):
        tid = self.task['id']
        r = self.admin.get(f'/api/tasks/{tid}/calendar-event')
        self.assertEqual(r.status_code, 200, r.data)
        data = r.get_json()
        self.assertTrue(data['events'])
        self.assertEqual(data['events'][0]['start'], '08:00')
        self.assertTrue(data['events'][0]['google_url'].startswith('https://calendar.google.com/'))
        r = self.admin.get(data['ics_url'])
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers['Content-Type'].startswith('text/calendar'))
        self.assertIn('attachment', r.headers['Content-Disposition'])
        self.assertIn(b'BEGIN:VEVENT', r.data)

    def test_unknown_task_is_404(self):
        self.assertEqual(self.admin.get('/api/tasks/nope/calendar-event').status_code, 404)
        self.assertEqual(self.admin.get('/api/tasks/nope/calendar.ics').status_code, 404)

    def test_hidden_task_is_404(self):
        # Konto ohne Recht auf fremde Spalten darf die Aufgabe einer anderen Person nicht exportieren
        user = _helpers.make_user(employee_role=self.other, vis_scope='self')
        c = _helpers.client_for(user)
        tid = self.task['id']
        self.assertEqual(c.get(f'/api/tasks/{tid}/calendar-event').status_code, 404)
        self.assertEqual(c.get(f'/api/tasks/{tid}/calendar.ics').status_code, 404)

    def test_requires_login(self):
        c = _helpers.get_app().test_client()
        self.assertEqual(c.get(f"/api/tasks/{self.task['id']}/calendar.ics").status_code, 401)


if __name__ == '__main__':
    unittest.main()
