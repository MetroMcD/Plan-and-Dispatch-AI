# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monatsauswertung der Zeiten und Monatssperre (Issue #23)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import hashlib
import io
import unittest

import db
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self._saved = db.get_settings().get('time_locked_months') or '[]'
        db.set_settings({'time_unreleased_mode': 'allow'})
        self.cust = db.create_customer(uniq('Kunde'))
        r = self.admin.post('/api/project-master', json={'customer_id': self.cust['id'], 'name': uniq('P'),
                                                         'owner_role': self.role})
        self.proj = r.get_json()
        self.task = make_task(self.admin, role=self.role, customer=self.cust['name'],
                              project=self.proj['name'], estimated_hours=100)

    def tearDown(self):
        db.set_settings({'time_locked_months': self._saved, 'time_unreleased_mode': ''})
        with db.get_conn() as conn:
            conn.execute("DELETE FROM time_entries WHERE employee_role=?", (self.role,))
            conn.commit()

    def book(self, day, hours=1, activity='Abrechenbar', client=None):
        return (client or self.admin).post(f"/api/tasks/{self.task['id']}/time-entries", json={
            'entry_date': day, 'employee_role': self.role, 'hours': hours, 'activity_type': activity,
            'text': 'x'})

    def lock(self, *months):
        r = self.admin.put('/api/admin/time-settings', json={'time_locked_months': list(months)})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()


class MonthLock(Base):
    def test_acceptance_november_locked(self):
        e = self.book('2026-11-14').get_json()
        self.assertEqual(self.lock('2026-11')['time_locked_months'], ['2026-11'])
        r = self.book('2026-11-15')
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'month_locked'))
        self.assertIn('11/2026', r.get_json()['error'])
        self.assertEqual(self.book('2026-12-01').status_code, 201)
        url = f"/api/time-entries/{e['id']}"
        self.assertEqual(self.admin.put(url, json={'hours': 2}).status_code, 409)
        self.assertEqual(self.admin.delete(url).status_code, 409)
        d = self.book('2026-12-02').get_json()   # Verschieben in den gesperrten Monat
        r = self.admin.put(f"/api/time-entries/{d['id']}", json={'entry_date': '2026-11-30'})
        self.assertEqual(r.status_code, 409)
        self.lock()
        self.assertEqual(self.admin.delete(url).status_code, 200)

    def test_lock_and_card_save_do_not_touch_each_other(self):
        """Der Admin-Bereich sperrt sofort und schickt nur die Monate; das Speichern der
        Karte schickt keine Monate. Keins von beiden darf das andere zurücksetzen."""
        before = self.admin.get('/api/admin/time-settings').get_json()
        after = self.lock('2026-11')
        for key in ('activity_types', 'hours_per_day', 'time_budget_pct', 'time_unreleased_mode'):
            self.assertEqual(after[key], before[key], key)
        r = self.admin.put('/api/admin/time-settings', json={'hours_per_day': before['hours_per_day']})
        self.assertEqual(r.get_json()['time_locked_months'], ['2026-11'])

    def test_mcp_is_locked_too(self):
        self.lock('2026-11')
        raw = uniq('mcp-key')
        db.create_api_key('b', hashlib.sha256(raw.encode()).hexdigest(), raw[:6])
        r = _helpers.get_app().test_client().post('/mcp', headers={'X-API-Key': raw}, json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
                'name': 'book_time', 'arguments': {'task_id': self.task['id'], 'employee': self.role,
                                                   'hours': 1, 'entry_date': '2026-11-15'}}})
        self.assertIn('gesperrt', r.get_data(as_text=True))
        self.assertEqual(db.get_time_entries(self.task['id']), [])

    def test_periods_list_every_month_with_status(self):
        from datetime import date
        self.book('2026-09-10', 2)
        self.book('2026-09-11', 1.5)
        self.book('2026-12-01')
        before = {p['month']: p for p in db.time_periods(date(2026, 11, 20))}
        self.lock('2026-09', '2027-03')
        rows = db.time_periods(date(2026, 11, 20))
        by = {p['month']: p for p in rows}
        self.assertEqual([p['month'] for p in rows], sorted(by, reverse=True))
        self.assertGreaterEqual(by['2026-09']['hours'], 3.5)
        self.assertGreaterEqual(by['2026-09']['entries'], 2)
        self.assertEqual((before['2026-09']['locked'], by['2026-09']['locked']), (False, True))
        self.assertIn('2026-10', by)                                  # Lücke ohne Buchung
        self.assertIn('2026-12', by)                                  # Buchung nach dem laufenden Monat
        self.assertTrue(by['2027-03']['locked'])                      # im Voraus gesperrt
        r = self.admin.get('/api/admin/time-settings').get_json()     # Oberfläche liest dasselbe
        self.assertIn('2026-09', [p['month'] for p in r['time_periods'] if p['locked']])

    def test_periods_survive_a_typo_in_the_year(self):
        from datetime import date
        with db.get_conn() as conn:
            conn.execute("UPDATE time_entries SET entry_date='0206-09-10' WHERE id=?", (self.book('2026-09-10').get_json()['id'],))
            conn.commit()
        rows = db.time_periods(date(2026, 11, 20))
        self.assertLess(len(rows), 140)
        self.assertEqual(rows[-1]['month'], '0206-09')

    def test_validation_and_admin_only(self):
        self.assertEqual(self.admin.put('/api/admin/time-settings',
                                        json={'time_locked_months': ['2026-13']}).status_code, 400)
        worker = client_for(make_user(employee_role=self.role))
        self.assertEqual(worker.put('/api/admin/time-settings',
                                    json={'time_locked_months': ['2026-11']}).status_code, 403)

    def test_clarification_warranty_skips_locked(self):
        t = make_task(self.admin, budget_released=False, role=self.role, customer=self.cust['name'],
                      project=self.proj['name'], estimated_hours=0, adhoc=True)
        self.task = t
        self.book('2026-11-10', 3)
        self.book('2026-12-01', 1)
        self.lock('2026-11')
        r = self.admin.post(f"/api/tasks/{t['id']}/budget-clarification", json={'warranty': 2})
        self.assertEqual((r.status_code, r.get_json()['code']), (400, 'warranty_locked'))
        r = self.admin.post(f"/api/tasks/{t['id']}/budget-clarification", json={'warranty': 1})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        nov = [e for e in db.get_time_entries(t['id']) if e['entry_date'] == '2026-11-10']
        self.assertEqual(nov[0]['activity_type'], 'Abrechenbar')


class Report(Base):
    def test_groups_and_rights(self):
        self.book('2026-10-31', 5)
        self.book('2026-11-03', 2)
        self.book('2026-11-04', 1, 'Gewährleistung')
        r = self.admin.get('/api/time-report?since=2026-11-01&until=2026-11-30').get_json()
        proj = next(x for x in r['project'] if x['project'] == self.proj['name'])
        self.assertEqual((proj['hours'], proj['counting']), (3, 2))
        emp = next(x for x in r['employee'] if x['role'] == self.role)
        self.assertEqual(emp['hours'], 3)
        act = {x['activity_type']: x for x in r['activity']}
        self.assertFalse(act['Gewährleistung']['counts'])
        # Projektleiter sieht nur seine Projekte, normaler Mitarbeiter nichts
        lead = client_for(make_user(employee_role=self.role))
        lr = lead.get('/api/time-report?since=2026-11-01&until=2026-11-30').get_json()
        self.assertTrue(lr['scoped'])
        self.assertEqual({x['project'] for x in lr['project']}, {self.proj['name']})
        self.assertTrue(lead.get('/api/me').get_json()['can_time_report'])
        other = client_for(make_user(employee_role=make_employee()))
        self.assertEqual(other.get('/api/time-report').status_code, 403)
        self.assertFalse(other.get('/api/me').get_json()['can_time_report'])
        self.assertEqual(self.admin.get('/api/time-report?since=11.2026').status_code, 400)

    def test_excel_export(self):
        from openpyxl import load_workbook
        self.book('2026-11-03', 2)
        r = self.admin.get('/api/export/time-report?since=2026-11-01&until=2026-11-30')
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.data))
        self.assertEqual(wb.sheetnames, ['Projekte', 'Auftraggeber', 'Mitarbeiter', 'Leistungsarten', 'Einträge'])


if __name__ == '__main__':
    unittest.main()
