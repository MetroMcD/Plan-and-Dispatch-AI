# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Birdview-Übersicht: eigenes Zusatzrecht `may_birdview`, unternehmensweite Sicht,
Rollenfilter und Drill-down. Eigene DATA_DIR über tests/_helpers."""
import unittest

from tests import _helpers
from tests._helpers import admin_client, client_for, make_employee, make_task, make_user, uniq

import db


class BirdviewBase(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.role_a = make_employee()
        self.role_b = make_employee()
        self.cust, self.proj = uniq('Kunde'), uniq('Projekt')
        cid = self.admin.post('/api/customers', json={'name': self.cust}).get_json()['id']
        r = self.admin.post('/api/project-master', json={'customer_id': cid, 'name': self.proj})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.pid = r.get_json()['id']
        self.task_a = make_task(self.admin, customer=self.cust, project=self.proj, role=self.role_a)
        self.task_b = make_task(self.admin, customer=self.cust, project=self.proj, role=self.role_b)

    def birdview(self, client, qs=''):
        r = client.get('/api/birdview' + qs)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()

    def project_row(self, data):
        rows = [p for p in data['projects'] if p['id'] == self.pid]
        self.assertEqual(len(rows), 1)
        return rows[0]


class BirdviewPermission(BirdviewBase):

    def test_requires_flag(self):
        plain = client_for(make_user())
        for path in ('/api/birdview', f'/api/birdview/project/{self.pid}'):
            r = plain.get(path)
            self.assertEqual(r.status_code, 403, path)
            self.assertEqual(r.get_json().get('code'), 'not_birdview', path)
        viewer = client_for(make_user(may_birdview=1))
        self.assertEqual(viewer.get('/api/birdview').status_code, 200)
        self.assertEqual(viewer.get(f'/api/birdview/project/{self.pid}').status_code, 200)

    def test_admin_implicit(self):
        self.assertEqual(self.admin.get('/api/birdview').status_code, 200)

    def test_anonymous_gets_401(self):
        anon = _helpers.get_app().test_client()
        self.assertEqual(anon.get('/api/birdview').status_code, 401)

    def test_me_reports_flag(self):
        self.assertTrue(client_for(make_user(may_birdview=1)).get('/api/me').get_json()['can_birdview'])
        self.assertFalse(client_for(make_user()).get('/api/me').get_json()['can_birdview'])
        self.assertTrue(self.admin.get('/api/me').get_json()['can_birdview'])

    def test_admin_can_grant_flag(self):
        u = make_user()
        r = self.admin.put(f"/api/admin/users/{u['id']}", json={'may_birdview': True})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(client_for(u).get('/api/birdview').status_code, 200)
        self.assertTrue(next(x for x in db.get_users() if x['id'] == u['id'])['may_birdview'])


class BirdviewScope(BirdviewBase):

    def test_company_wide_ignores_user_visibility(self):
        # Benutzer ohne Fremdsicht sieht selbst keine fremden Aufgaben — Birdview zählt trotzdem.
        viewer = client_for(make_user(may_birdview=1, employee_role=self.role_a,
                                      vis_scope='self'))
        data = self.birdview(viewer)
        self.assertFalse(data['filtered'])
        self.assertEqual(self.project_row(data)['open_tasks'], 2)

    def test_role_filter_narrows(self):
        viewer = client_for(make_user(may_birdview=1))
        data = self.birdview(viewer, f'?role={self.role_a}')
        self.assertTrue(data['filtered'])
        self.assertEqual(self.project_row(data)['open_tasks'], 1)

    def test_team_filter_uses_employee_team(self):
        team = db.create_team(uniq('Team'))
        emp = db.get_employees()[self.role_a]
        db.update_employee(self.role_a, {**emp, 'team_id': team['id']})
        viewer = client_for(make_user(may_birdview=1))
        data = self.birdview(viewer, f"?team_id={team['id']}")
        self.assertEqual(self.project_row(data)['open_tasks'], 1)

    def test_unknown_filter_yields_empty(self):
        viewer = client_for(make_user(may_birdview=1))
        data = self.birdview(viewer, '?role=does-not-exist')
        self.assertEqual(data['kpis']['open_projects'], 0)
        self.assertEqual(data['projects'], [])


class BirdviewDrill(BirdviewBase):

    def test_drill_lists_project_tasks_with_risk_key(self):
        viewer = client_for(make_user(may_birdview=1))
        r = viewer.get(f'/api/birdview/project/{self.pid}')
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body['project']['name'], self.proj)
        ids = {t['id'] for t in body['tasks']}
        self.assertEqual(ids, {self.task_a['id'], self.task_b['id']})
        self.assertIn('risk', body['tasks'][0])

    def test_drill_unknown_project_404(self):
        viewer = client_for(make_user(may_birdview=1))
        self.assertEqual(viewer.get('/api/birdview/project/gibt-es-nicht').status_code, 404)

    def test_single_task_route_stays_scoped(self):
        # Birdview öffnet keine Einzelaufgabe per Route: die Sichtbarkeit bleibt bei _task_or_404.
        viewer = client_for(make_user(may_birdview=1, employee_role=self.role_a,
                                      vis_scope='self'))
        r = viewer.put(f"/api/tasks/{self.task_b['id']}", json={'title': 'x'})
        self.assertEqual(r.status_code, 404)



class BirdviewDetail(BirdviewBase):

    def test_payload_has_stand_and_ticket_fields(self):
        data = self.birdview(client_for(make_user(may_birdview=1)))
        self.assertTrue(data['generated_at'])
        for c in data['critical']:
            self.assertIn('title', c)
            self.assertIn('role', c)

    def test_export_requires_flag_and_returns_xlsx(self):
        self.assertEqual(client_for(make_user()).get('/api/export/birdview').status_code, 403)
        r = client_for(make_user(may_birdview=1)).get('/api/export/birdview')
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r.headers.get('Content-Type', ''))
        self.assertTrue(r.data[:2] == b'PK')

    def test_export_filter_and_no_formulas_from_titles(self):
        import io
        import openpyxl
        from export_xlsx import birdview_xlsx
        data = {'kpis': {'open_projects': 1, 'open_tasks': 1, 'critical': 1, 'red_projects': 0,
                         'yellow_projects': 0, 'unassigned': 0},
                'generated_at': '2026-11-14T10:00', 'filtered': False,
                'projects': [{'customer': 'K', 'name': 'P', 'status': 'red', 'progress': {'ist_pct': 40},
                              'ref': '2026-12-01', 'days_to_golive': 10, 'open_tasks': 1, 'critical': 1}],
                'critical': [{'title': '=HYPERLINK("http://x")', 'customer': 'K', 'project': 'P',
                              'priority': 'Hoch', 'role': 'inbox', 'reason': 'overdue',
                              'forecast': '', 'ref': '2026-12-01'}]}
        wb = openpyxl.load_workbook(io.BytesIO(birdview_xlsx(data, filter_desc='Team: Support')))
        self.assertEqual(wb.sheetnames, ['Übersicht', 'Projekte', 'Kritische Themen'])
        cell = wb['Kritische Themen']['A2']
        self.assertNotEqual(cell.data_type, 'f')
        self.assertIn('Team: Support', wb['Übersicht']['A2'].value)


if __name__ == '__main__':
    unittest.main()
