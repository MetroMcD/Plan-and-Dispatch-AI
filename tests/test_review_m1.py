# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fehler aus dem Produkt-Review Dezember 2026 (Meilenstein „M1 Fehler“, Issues #8–#14)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import unittest

import config
import db
from tests._helpers import admin_client, make_employee, make_task, uniq


class Base(unittest.TestCase):
    def setUp(self):
        self.admin = admin_client()
        self.role = make_employee()
        self.cust = uniq('Kunde ')
        self.cid = db.create_customer(self.cust)['id']
        db.set_settings({'time_unreleased_mode': ''})

    def project(self, budget=None, **extra):
        r = self.admin.post('/api/project-master', json={
            'customer_id': self.cid, 'name': uniq('Projekt '), 'budget_hours': budget, **extra})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.get_json()

    def summary(self, p):
        return self.admin.get(f"/api/project-master/{p['id']}/budget").get_json()


class ProjectRename(Base):
    """#8: Umbenennen eines Projekts darf seine Aufgaben nicht abhängen."""

    def test_rename_moves_tasks(self):
        p = self.project(budget=100)
        main = make_task(self.admin, budget_released=False, customer=self.cust,
                         project=p['name'], estimated_hours=10)
        sub = self.admin.post('/api/tasks', json={'title': 'Unter', 'role': 'inbox',
                                                  'parent_task_id': main['id']}).get_json()
        other = make_task(self.admin, customer=self.cust, project='Anderes Projekt')
        before = self.summary(p)

        r = self.admin.put(f"/api/project-master/{p['id']}", json={'name': 'Neuer Name'})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

        self.assertEqual(db.get_task(main['id'])['project'], 'Neuer Name')
        self.assertEqual(db.get_task(sub['id'])['project'], 'Neuer Name')
        self.assertEqual(db.get_task(other['id'])['project'], 'Anderes Projekt')
        self.assertEqual(self.summary(p), before)

    def test_rename_keeps_other_customers_project(self):
        p = self.project()
        fremd = uniq('Kunde ')
        db.create_customer(fremd)
        t = make_task(self.admin, customer=fremd, project=p['name'])
        self.admin.put(f"/api/project-master/{p['id']}", json={'name': 'Umbenannt'})
        self.assertEqual(db.get_task(t['id'])['project'], p['name'])

    def test_rename_to_existing_name_is_refused(self):
        a, b = self.project(), self.project()
        r = self.admin.put(f"/api/project-master/{a['id']}", json={'name': b['name']})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get('code'), 'duplicate_name')
        self.assertEqual(db.get_project(a['id'])['name'], a['name'])



class BudgetCheckWithSubtasks(Base):
    """#9: Die Budgetprüfung rechnet wie die Budgetzeile — Hauptaufgabe inkl. Unteraufgaben."""

    def book(self, tid, hours, reason=''):
        body = {'entry_date': '2024-03-04', 'employee_role': self.role, 'hours': hours,
                'activity_type': config.ACTIVITY_TYPES[0]}
        if reason:
            body['over_budget_reason'] = reason
        return self.admin.post(f'/api/tasks/{tid}/time-entries', json=body)

    def setUp(self):
        super().setUp()
        self.main = make_task(self.admin, estimated_hours=10)
        r = self.admin.post('/api/tasks', json={'title': 'Unter', 'role': 'inbox',
                                                'parent_task_id': self.main['id'],
                                                'estimated_hours': 8})
        self.sub = r.get_json()

    def test_booking_on_main_counts_subtask_time(self):
        self.assertEqual(self.book(self.sub['id'], 8).status_code, 201)
        r = self.book(self.main['id'], 3)
        self.assertEqual(r.status_code, 409, r.get_data(as_text=True))
        self.assertTrue(r.get_json()['budget_exceeded'])
        self.assertEqual(r.get_json()['total'], 11)
        self.assertEqual(self.book(self.main['id'], 3, reason='Mehraufwand').status_code, 201)

    def test_booking_on_subtask_checks_parent(self):
        self.assertEqual(self.book(self.main['id'], 6).status_code, 201)
        # Unteraufgabe selbst bleibt mit 5 h unter ihren 8 h, die Hauptaufgabe käme auf 11 h
        r = self.book(self.sub['id'], 5)
        self.assertEqual(r.status_code, 409, r.get_data(as_text=True))
        self.assertEqual(r.get_json()['budget'], 10)

    def test_within_budget_needs_no_reason(self):
        self.assertEqual(self.book(self.sub['id'], 4).status_code, 201)
        self.assertEqual(self.book(self.main['id'], 6).status_code, 201)

    def test_editing_entry_excludes_itself(self):
        r = self.book(self.main['id'], 9)
        eid = r.get_json()['id']
        r = self.admin.put(f'/api/time-entries/{eid}', json={'hours': 10})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))



class ProjectBudgetConsumption(Base):
    """#11: Freigegebene Stunden verbrauchen das Projektbudget, wenn es sie deckt."""

    def task(self, p, hours):
        return make_task(self.admin, budget_released=False, customer=self.cust,
                         project=p['name'], estimated_hours=hours)

    def set_budget(self, p, hours):
        r = self.admin.put(f"/api/project-master/{p['id']}", json={'name': p['name'], 'budget_hours': hours})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def test_manual_release_inside_budget_is_covered(self):
        p = self.project()                     # noch ohne Budget: keine automatische Freigabe
        t = self.task(p, 20)
        self.set_budget(p, 100)
        db.set_budget_release(t['id'], True, 'test')
        s = self.summary(p)
        self.assertEqual(s['remaining'], 80)
        self.assertEqual(s['over']['total'], 0)

    def test_budget_set_later_covers_released_tasks(self):
        p = self.project()
        a, b = self.task(p, 10), self.task(p, 20)
        db.set_budget_release(a['id'], True, 'test')
        db.set_budget_release(b['id'], True, 'test')
        self.set_budget(p, 50)
        s = self.summary(p)
        self.assertEqual(s['remaining'], 20)
        self.assertEqual(s['distributed']['total'], 30)

    def test_budget_too_small_covers_in_order_and_rest_stays_outside(self):
        p = self.project()
        a, b = self.task(p, 10), self.task(p, 20)
        db.set_budget_release(a['id'], True, 'test')
        db.set_budget_release(b['id'], True, 'test')
        self.set_budget(p, 15)
        s = self.summary(p)
        self.assertEqual(s['remaining'], 5)
        self.assertEqual(s['over']['total'], 20)

    def test_manual_release_beyond_budget_stays_outside(self):
        p = self.project(budget=10)
        t = self.task(p, 30)
        db.set_budget_release(t['id'], True, 'test')
        s = self.summary(p)
        self.assertEqual(s['remaining'], 10)
        self.assertEqual(s['over']['total'], 30)

    def test_unreleased_tasks_are_not_released_by_budget(self):
        p = self.project()
        t = self.task(p, 10)
        self.set_budget(p, 50)
        self.assertFalse(db.get_task(t['id'])['budget_released'])


class DefaultAssignee(Base):
    """#13: Ohne Zuordnung landet eine Aufgabe im Eingang, nicht beim nicht existierenden „pm“."""

    def test_web_without_role(self):
        r = self.admin.post('/api/tasks', json={'title': uniq('Ohne Rolle ')})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        self.assertEqual(db.get_task(r.get_json()['id'])['role'], 'inbox')

    def test_db_without_role(self):
        t = db.create_task({'title': uniq('Direkt ')})
        self.assertEqual(db.get_task(t['id'])['role'], 'inbox')


class SlipDaysHolidays(unittest.TestCase):
    """#14: Die Abweichung in Arbeitstagen nutzt dieselben Feiertage wie snap_workday."""

    def test_holidays_are_not_workdays(self):
        import routes
        # Mo 21.12.2026 → Mo 28.12.2026: 5 Werktage, davon 25. und (Sa) 26.12. — nur der 25. ist Mo–Fr
        self.assertEqual(routes._workdays_between('2026-12-21', '2026-12-28', set()), 5)
        self.assertEqual(routes._workdays_between('2026-12-21', '2026-12-28', {'2026-12-25'}), 4)
        self.assertEqual(routes._workdays_between('2026-12-28', '2026-12-21', {'2026-12-25'}), -4)

    def test_reads_global_holidays_by_default(self):
        import routes
        _helpers.get_app()
        db.create_holiday('2031-06-04', 'Testfeiertag', '')     # Mittwoch, gilt für alle
        self.assertEqual(routes._workdays_between('2031-06-02', '2031-06-06'), 3)


class EstimatesFromInterfaces(unittest.TestCase):
    """#10: Ingest und MCP übernehmen Aufwände wie das Web (keine KI-Stufen)."""
    KEY = 'review-m1-key'

    @classmethod
    def setUpClass(cls):
        import hashlib
        cls.app = _helpers.get_app()
        db.create_api_key('m1', hashlib.sha256(cls.KEY.encode()).hexdigest(), cls.KEY[:6])
        db.set_settings({'mcp_write_enabled': '1'})

    def ingest(self, hours):
        import ingest
        tid = uniq('4711')
        ingest.import_tickets([{'ticket_id': tid, 'title': 'Import', 'estimated_hours': hours}])
        return next(t for t in db.get_all_tasks() if t['title'] == 'Import' and tid[-3:] in t['ticket_id'])

    def mcp(self, name, args):
        import json
        r = self.app.test_client().post('/mcp', headers={'X-API-Key': self.KEY}, json={
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': args}})
        return r.get_json()

    def test_ingest_keeps_human_values(self):
        self.assertEqual(self.ingest(150)['estimated_hours'], 150)
        self.assertEqual(self.ingest('12,5')['estimated_hours'], 12.5)

    def test_ingest_ignores_nonsense(self):
        self.assertEqual(self.ingest(-3)['estimated_hours'], 0)
        self.assertEqual(self.ingest(5000)['estimated_hours'], 0)

    def test_mcp_create_and_update(self):
        import json
        b = self.mcp('create_task', {'title': uniq('MCP '), 'estimated_hours': 150})
        self.assertIn('result', b, b)
        task = json.loads(b['result']['content'][0]['text'])
        tid = task.get('id') or task.get('task', {}).get('id')
        self.assertEqual(db.get_task(tid)['estimated_hours'], 150)
        b = self.mcp('update_task', {'task_id': tid, 'estimated_hours': 12})
        self.assertIn('result', b, b)
        self.assertEqual(db.get_task(tid)['estimated_hours'], 12)
        b = self.mcp('update_task', {'task_id': tid, 'estimated_hours': 'viel'})
        self.assertIn('error', b)
        self.assertEqual(db.get_task(tid)['estimated_hours'], 12)


if __name__ == '__main__':
    unittest.main()
