# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Archiv-Regeln: nur Erledigtes wird archiviert; erledigte Projektaufgaben wandern
8 Wochen nach Projektabschluss ins Archiv (Systemlauf, keine Sichtbarkeitsfilter)."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import unittest
from datetime import datetime, timedelta

import db
from tests._helpers import admin_client, make_employee, make_task, uniq


def _age_project_done_at(project_id, when):
    """Setzt den Abschlusszeitpunkt eines Projekts künstlich (Test der 8-Wochen-Frist)."""
    with db.get_conn() as conn:
        conn.execute("UPDATE projects SET done_at=? WHERE id=?", (when.isoformat(), project_id))
        conn.commit()


class ArchiveOnlyDone(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.role = make_employee()

    def test_put_archived_on_open_task_rejected(self):
        t = make_task(self.admin, role=self.role, status='In Bearbeitung')
        r = self.admin.put(f"/api/tasks/{t['id']}", json={'archived': 1})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(db.get_task(t['id']).get('archived'))

    def test_put_archived_together_with_done_status_allowed(self):
        t = make_task(self.admin, role=self.role, status='In Bearbeitung')
        r = self.admin.put(f"/api/tasks/{t['id']}", json={'archived': 1, 'status': 'Erledigt'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(db.get_task(t['id']).get('archived'))

    def test_manual_archive_skips_open_tasks(self):
        t = make_task(self.admin, role=self.role, status='Neu')
        self.admin.post('/api/tasks/archive', json={'weeks': 0})
        self.assertFalse(db.get_task(t['id']).get('archived'))


class ArchiveAfterProjectDone(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()
        cls.customer = uniq('Kunde')
        db.create_customer(cls.customer)
        cls.project = uniq('Projekt')
        cls.proj = db.ensure_project(cls.customer, cls.project)
        cls.role = make_employee()

    def _task(self, status, **extra):
        return make_task(self.admin, role=self.role, customer=self.customer,
                         project=self.project, status=status, **extra)

    def test_completing_project_sets_done_at_and_reopening_clears_it(self):
        db.update_project(self.proj['id'], self.proj['name'], done=True, username='t')
        self.assertTrue(db.get_project(self.proj['id'])['done_at'])
        db.update_project(self.proj['id'], self.proj['name'], done=False, username='t')
        self.assertEqual(db.get_project(self.proj['id'])['done_at'], '')

    def test_done_tasks_archived_after_eight_weeks_open_ones_stay(self):
        db.update_project(self.proj['id'], self.proj['name'], done=True, username='t')
        done_t = self._task('Erledigt')
        open_t = self._task('Neu')   # nach Projektabschluss angelegt, noch offen
        _age_project_done_at(self.proj['id'], datetime.now() - timedelta(weeks=9))
        db.archive_done_project_tasks((datetime.now() - timedelta(weeks=8)).isoformat())
        self.assertTrue(db.get_task(done_t['id']).get('archived'))
        self.assertFalse(db.get_task(open_t['id']).get('archived'))

    def test_project_done_less_than_eight_weeks_ago_untouched(self):
        proj = db.ensure_project(self.customer, uniq('Frisch'))
        db.update_project(proj['id'], proj['name'], done=True, username='t')
        t = make_task(self.admin, role=self.role, customer=self.customer,
                      project=proj['name'], status='Erledigt')
        _age_project_done_at(proj['id'], datetime.now() - timedelta(weeks=7))
        from routes import project_archive_once
        project_archive_once()
        self.assertFalse(db.get_task(t['id']).get('archived'))

    def test_open_project_tasks_never_archived(self):
        proj = db.ensure_project(self.customer, uniq('Offen'))
        t = make_task(self.admin, role=self.role, customer=self.customer,
                      project=proj['name'], status='Erledigt')
        from routes import project_archive_once
        project_archive_once(now=datetime.now() + timedelta(weeks=52))
        self.assertFalse(db.get_task(t['id']).get('archived'))


if __name__ == '__main__':
    unittest.main()
