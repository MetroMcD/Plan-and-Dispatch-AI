# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Go-Live am Projekt (v2.166): Fristen ableiten, Risiko, Fortschritt Ist/Soll."""
import io
import unittest
from datetime import date, timedelta

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq
import routes


def _wed(weeks_ahead):
    """Ein Mittwoch in `weeks_ahead` Wochen — Wochenend-Sonderfälle bewusst vermieden."""
    d = date.today() + timedelta(weeks=weeks_ahead)
    return (d + timedelta(days=(2 - d.weekday()) % 7)).isoformat()


def _minus_weeks(iso, n):
    return (date.fromisoformat(iso) - timedelta(weeks=n)).isoformat()


class GoLiveBase(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.role = make_employee()
        self.cust, self.proj = uniq('Kunde'), uniq('Projekt')
        self.cid = self.admin.post('/api/customers', json={'name': self.cust}).get_json()['id']
        r = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': self.proj})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.pid = r.get_json()['id']
        # Eigene, übersichtliche Meilensteine statt der 12er-Vorlage
        for m in db.get_milestones(self.pid):
            db.delete_milestone(m['id'])
        self.ms = db.create_milestone(self.pid, 'Test', '', 0, golive_offset_weeks=1)
        self.ms_free = db.create_milestone(self.pid, 'Ohne Abstand', '', 1)

    def task(self, **kw):
        body = {'customer': self.cust, 'project': self.proj, 'role': self.role,
                'milestone_id': self.ms['id']}
        body.update(kw)
        return make_task(self.admin, **body)

    def preview(self, client=None, **body):
        r = (client or self.admin).post(f'/api/project-master/{self.pid}/golive/preview', json=body)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()

    def apply(self, plan, client=None, **body):
        body.setdefault('milestone_ids', [m['id'] for m in plan['milestones'] if m['suggest']])
        body.setdefault('task_ids', [t['id'] for t in plan['tasks']])
        r = (client or self.admin).post(f'/api/project-master/{self.pid}/golive/apply', json=body)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.get_json()


class Schema(GoLiveBase):
    def test_columns_exist(self):
        with db.get_conn() as conn:
            pcols = {r[1] for r in conn.execute('PRAGMA table_info(projects)')}
            mcols = {r[1] for r in conn.execute('PRAGMA table_info(milestones)')}
        self.assertTrue({'go_live', 'go_live_wish'} <= pcols)
        self.assertIn('golive_offset_weeks', mcols)

    def test_template_brings_offsets(self):
        r = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': uniq('P'),
                                                         'template': 'it'})
        offs = [m['golive_offset_weeks'] for m in db.get_milestones(r.get_json()['id'])]
        self.assertEqual(offs, [16, 14, 12, 11, 9, 7, 6, 4, 3, 1, 0, -2])

    def test_invalid_date_rejected(self):
        r = self.admin.post(f'/api/project-master/{self.pid}/golive/preview', json={'go_live': '31.12.2030'})
        self.assertEqual(r.status_code, 400)

    def test_put_stores_dates_without_derivation(self):
        r = self.admin.put(f'/api/project-master/{self.pid}', json={'name': self.proj, 'go_live_wish': _wed(10)})
        self.assertEqual(r.get_json()['go_live_wish'], _wed(10))
        self.assertEqual(db.get_milestones(self.pid)[0]['due_date'], '')


class OffsetMath(unittest.TestCase):
    def test_weekend_snaps_to_friday(self):
        self.assertEqual(db.milestone_due_from_golive('2030-06-09', 0), '2030-06-07')   # So → Fr
        self.assertEqual(db.milestone_due_from_golive('2030-06-08', 0), '2030-06-07')   # Sa → Fr

    def test_offsets(self):
        self.assertEqual(db.milestone_due_from_golive('2030-06-12', 2), '2030-05-29')
        self.assertEqual(db.milestone_due_from_golive('2030-06-12', -2), '2030-06-26')
        self.assertEqual(db.milestone_due_from_golive('', 2), '')
        self.assertEqual(db.milestone_due_from_golive('2030-06-12', None), '')


class Derivation(GoLiveBase):
    def test_first_set_derives_empty_and_keeps_manual(self):
        empty = self.task()
        manual = self.task(due_date=_wed(3))
        no_ms = self.task(milestone_id='')
        gl = _wed(12)
        plan = self.preview(go_live=gl)
        self.assertEqual([m['id'] for m in plan['milestones']], [self.ms['id']])
        self.assertEqual({t['id'] for t in plan['tasks']}, {empty['id']})
        res = self.apply(plan, go_live=gl)
        self.assertEqual((res['milestones_updated'], res['tasks_updated'], res['conflicts']), (1, 1, []))
        ms_due = _minus_weeks(gl, 1)
        self.assertEqual(db.get_milestones(self.pid)[0]['due_date'], ms_due)
        self.assertEqual(db.get_task(empty['id'])['due_date'], ms_due)
        self.assertEqual(db.get_task(manual['id'])['due_date'], _wed(3))
        self.assertEqual(db.get_task(no_ms['id'])['due_date'] or '', '')
        self.assertEqual(db.get_project(self.pid)['go_live'], gl)

    def test_shift_without_relative_moves_only_derived(self):
        derived = self.task()
        gl = _wed(12)
        self.apply(self.preview(go_live=gl), go_live=gl)
        manual = self.task(due_date=_wed(5))
        gl2 = _wed(14)
        plan = self.preview(go_live=gl2, shift_manual=False)
        self.assertTrue(plan['milestones'][0]['derived'])
        self.assertEqual({t['id'] for t in plan['tasks']}, {derived['id']})
        self.apply(plan, go_live=gl2, shift_manual=False)
        self.assertEqual(db.get_task(derived['id'])['due_date'], _minus_weeks(gl2, 1))
        self.assertEqual(db.get_task(manual['id'])['due_date'], _wed(5))

    def test_relative_shift_moves_manual_by_same_delta(self):
        gl = _wed(12)
        self.apply(self.preview(go_live=gl), go_live=gl)
        manual = self.task(due_date=_wed(5))
        no_ms = self.task(milestone_id='', due_date=_wed(6))
        gl2 = _wed(14)
        plan = self.preview(go_live=gl2)
        self.assertEqual(plan['delta_days'], 14)
        kinds = {t['id']: t['kind'] for t in plan['tasks']}
        self.assertEqual(kinds[manual['id']], 'shifted')
        self.assertEqual(kinds[no_ms['id']], 'shifted')
        self.apply(plan, go_live=gl2)
        self.assertEqual(db.get_task(manual['id'])['due_date'], _wed(7))   # +2 Wochen, Mittwoch
        self.assertEqual(db.get_task(no_ms['id'])['due_date'], _wed(8))

    def test_shift_skips_weekend_and_global_holiday(self):
        gl = '2030-06-12'                      # Mittwoch
        db.set_project_golive(self.pid, None, gl)
        t = self.task(milestone_id='', due_date='2030-06-07')   # Freitag
        hid = uniq('h')
        with db.get_conn() as conn:            # globaler Feiertag am Ziel-Freitag
            conn.execute("INSERT INTO holidays (id, date, name, location_id, created_at) "
                         "VALUES (?,?,?,'',?)", (hid, '2030-06-14', 'Test-Feiertag', '2030-01-01'))
            conn.commit()
        try:
            plan = db.golive_plan(self.pid, '2030-06-19', today='2030-01-01')   # +7 Tage
        finally:
            with db.get_conn() as conn:
                conn.execute("DELETE FROM holidays WHERE id=?", (hid,))
                conn.commit()
        row = next(r for r in plan['tasks'] if r['id'] == t['id'])
        self.assertEqual(row['new'], '2030-06-13')                          # Feiertag → Donnerstag
        self.assertEqual(db.milestone_due_from_golive('2030-06-16', 0, {'2030-06-14'}), '2030-06-13')

    def test_past_dates_not_suggested(self):
        db.update_milestone(self.ms['id'], {'golive_offset_weeks': 10})
        plan = self.preview(go_live=_wed(2))   # Meilenstein läge 8 Wochen in der Vergangenheit
        row = plan['milestones'][0]
        self.assertTrue(row['past'])
        self.assertFalse(row['suggest'])

    def test_manual_milestone_not_suggested(self):
        db.update_milestone(self.ms['id'], {'due_date': _wed(4)})
        plan = self.preview(go_live=_wed(12))
        self.assertFalse(plan['milestones'][0]['suggest'])
        self.apply(plan, go_live=_wed(12))
        self.assertEqual(db.get_milestones(self.pid)[0]['due_date'], _wed(4))

    def test_wish_is_reference_without_planned(self):
        t = self.task()
        wish = _wed(9)
        self.apply(self.preview(go_live_wish=wish), go_live_wish=wish)
        self.assertEqual(db.get_task(t['id'])['due_date'], _minus_weeks(wish, 1))

    def test_done_and_deferred_untouched(self):
        done = self.task(status='Erledigt')
        parked = self.task(status='Zurückgestellt')
        plan = self.preview(go_live=_wed(12))
        self.assertNotIn(done['id'], {t['id'] for t in plan['tasks']})
        self.assertNotIn(parked['id'], {t['id'] for t in plan['tasks']})

    def test_conflict_when_changed_after_preview(self):
        t = self.task()
        plan = self.preview(go_live=_wed(12))
        db.update_task(t['id'], {'due_date': _wed(2)})
        res = self.apply(plan, go_live=_wed(12))
        self.assertEqual([c['id'] for c in res['conflicts']], [t['id']])
        self.assertEqual(db.get_task(t['id'])['due_date'], _wed(2))

    def test_activity_logged(self):
        t = self.task()
        self.apply(self.preview(go_live=_wed(12)), go_live=_wed(12))
        acts = [a['action'] for a in db.get_activity(t['id'])]
        self.assertTrue(any('aus Go-Live abgeleitet' in a for a in acts), acts)

    def test_invisible_tasks_are_not_touched(self):
        other = make_employee()
        foreign = self.task(role=other)
        user = make_user(employee_role=self.role, may_edit_master_data=1, vis_scope='self')
        c = client_for(user)
        plan = self.preview(client=c, go_live=_wed(12))
        self.assertEqual(plan['hidden_tasks'], 1)
        res = self.apply(plan, client=c, go_live=_wed(12), task_ids=[foreign['id']])
        self.assertEqual(len(res['conflicts']), 1)
        self.assertEqual(db.get_task(foreign['id'])['due_date'] or '', '')


class Baseline(GoLiveBase):
    def test_first_planned_golive_freezes_baseline(self):
        gl = _wed(12)
        res = self.apply(self.preview(go_live=gl), go_live=gl)
        self.assertTrue(res['baseline_set'])
        p = db.get_project(self.pid)
        self.assertEqual(p['baseline_go_live'], gl)
        self.assertEqual(db.get_milestones(self.pid)[0]['baseline_due'], _minus_weeks(gl, 1))
        # Verschieben ändert den Basisplan nicht, liefert aber die Abweichung
        gl2 = _wed(14)
        res2 = self.apply(self.preview(go_live=gl2), go_live=gl2)
        self.assertFalse(res2['baseline_set'])
        h = self.admin.get(f'/api/project-health?customer={self.cust}&project={self.proj}').get_json()
        self.assertEqual(h['baseline']['go_live'], gl)
        self.assertEqual(h['baseline']['slip_days'], 10)
        self.assertEqual(h['milestones'][self.ms['id']]['slip_days'], 10)

    def test_wish_only_does_not_freeze(self):
        res = self.apply(self.preview(go_live_wish=_wed(9)), go_live_wish=_wed(9))
        self.assertFalse(res['baseline_set'])

    def test_export_shows_baseline_columns(self):
        self.task(estimated_hours=4)
        self.apply(self.preview(go_live=_wed(12)), go_live=_wed(12))
        self.apply(self.preview(go_live=_wed(14)), go_live=_wed(14))
        r = self.admin.get(f'/api/export/project-plan?customer={self.cust}&project={self.proj}')
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(r.data))['Projektplan']
        values = [c.value for row in ws.iter_rows() for c in row if c.value]
        self.assertIn('Basisplan', values)
        self.assertIn('+10', values)
        self.assertIn('Basisplan:', ws['A4'].value)

    def test_rebaseline(self):
        gl = _wed(12)
        self.apply(self.preview(go_live=gl), go_live=gl)
        self.apply(self.preview(go_live=_wed(14)), go_live=_wed(14))
        r = self.admin.post(f'/api/project-master/{self.pid}/baseline')
        self.assertEqual(r.get_json()['baseline_go_live'], _wed(14))


class ApplyExtras(GoLiveBase):
    def test_reschedule_roles(self):
        from unittest import mock
        self.task(estimated_hours=4)
        with mock.patch.object(db, 'reschedule_role', wraps=db.reschedule_role) as rr:
            res = self.apply(self.preview(go_live=_wed(12)), go_live=_wed(12))
        self.assertEqual(res['rescheduled_roles'], [self.role])
        rr.assert_called_once_with(self.role)
        with mock.patch.object(db, 'reschedule_role') as rr2:
            self.apply(self.preview(go_live=_wed(13)), go_live=_wed(13), reschedule=False)
        rr2.assert_not_called()

    def test_notify_owner_and_roles_not_actor(self):
        owner_role, worker_role = make_employee(), make_employee()
        owner, worker = make_user(employee_role=owner_role), make_user(employee_role=worker_role)
        self.admin.put(f'/api/project-master/{self.pid}', json={'name': self.proj, 'owner_role': owner_role})
        self.task(role=worker_role)
        self.apply(self.preview(go_live=_wed(12)), go_live=_wed(12))
        for u in (owner, worker):
            kinds = [n['kind'] for n in db.get_notices(u['id'])]
            self.assertIn('golive', kinds)
        # zweite Verschiebung fasst zusammen statt zu stapeln
        self.apply(self.preview(go_live=_wed(13)), go_live=_wed(13))
        self.assertEqual([n['kind'] for n in db.get_notices(owner['id'])].count('golive'), 1)

    def test_mail_draft_to_contact(self):
        self.admin.post(f'/api/customers/{self.cid}/contacts', json={
            'first_name': 'Eva', 'last_name': 'Muster', 'email': 'eva@example.com',
            'salutation': 'ms', 'is_primary': 1})
        res = self.apply(self.preview(go_live=_wed(12)), go_live=_wed(12), mail_customer=True)
        self.assertEqual(res['mail']['to'], 'eva@example.com')
        self.assertIn('Sehr geehrte Frau Muster', res['mail']['body'])


class InheritDue(GoLiveBase):
    def setUp(self):
        super().setUp()
        db.update_milestone(self.ms['id'], {'due_date': _wed(6)})

    def test_create_and_update_inherit(self):
        t = self.task()
        self.assertEqual(db.get_task(t['id'])['due_date'], _wed(6))
        t2 = self.task(milestone_id='')
        db.update_task(t2['id'], {'milestone_id': self.ms['id']})   # z. B. KI-Zuordnung
        self.assertEqual(db.get_task(t2['id'])['due_date'], _wed(6))
        t3 = self.task(due_date=_wed(2))
        self.assertEqual(db.get_task(t3['id'])['due_date'], _wed(2))   # gesetzte Frist bleibt

    def test_setting_off(self):
        db.set_settings({'milestone_due_inherit': '0'})
        try:
            t = self.task()
            self.assertEqual(db.get_task(t['id'])['due_date'] or '', '')
        finally:
            db.set_settings({'milestone_due_inherit': '1'})

    def test_milestone_redated_passes_to_empty_only(self):
        db.set_settings({'milestone_due_inherit': '0'})
        empty = self.task()
        db.set_settings({'milestone_due_inherit': '1'})
        manual = self.task(due_date=_wed(3))
        db.update_milestone(self.ms['id'], {'due_date': _wed(7)})
        self.assertEqual(db.get_task(empty['id'])['due_date'], _wed(7))
        self.assertEqual(db.get_task(manual['id'])['due_date'], _wed(3))

    def test_admin_setting_route(self):
        r = self.admin.put('/api/admin/project-settings', json={'milestone_due_inherit': False})
        self.assertFalse(r.get_json()['milestone_due_inherit'])
        self.assertTrue(self.admin.put('/api/admin/project-settings',
                                       json={'milestone_due_inherit': True}).get_json()['milestone_due_inherit'])


class WatchAndRisks(GoLiveBase):
    def test_watch_notifies_once_on_red(self):
        owner_role = make_employee()
        owner = make_user(employee_role=owner_role)
        self.admin.put(f'/api/project-master/{self.pid}',
                       json={'name': self.proj, 'owner_role': owner_role, 'go_live': _wed(10)})
        self.task(estimated_hours=8, due_date=_wed(20))           # nach dem Go-Live → rot
        routes.golive_watch_once()
        routes.golive_watch_once()                                 # zweiter Lauf: kein neuer Hinweis
        notes = [n for n in db.get_notices(owner['id']) if n['kind'] == 'golive_risk']
        self.assertEqual(len(notes), 1)
        self.assertEqual(db.get_project(self.pid)['golive_alert'], 'red')

    def test_golive_risks_only_late_and_visible(self):
        self.admin.put(f'/api/project-master/{self.pid}', json={'name': self.proj, 'go_live': _wed(10)})
        late = self.task(estimated_hours=8, due_date=_wed(20))
        ok = self.task(estimated_hours=8, due_date=_wed(5))
        risks = self.admin.get('/api/golive-risks').get_json()
        self.assertIn(late['id'], risks)
        self.assertNotIn(ok['id'], risks)
        other = make_user(employee_role=make_employee(), vis_scope='self')
        self.assertNotIn(late['id'], client_for(other).get('/api/golive-risks').get_json())


class Risk(unittest.TestCase):
    T = {'role': 'r', 'estimated_hours': 4}

    def risk(self, due, pe='', ms='', hard='', wish='', gap=False, task=None):
        return routes._task_risk(task or self.T, due, pe, ms, hard, wish, '2030-01-10', gap)[:2]

    def test_rules(self):
        self.assertEqual(self.risk('2030-03-01', hard='2030-02-01'), ('late', 'after_golive'))
        self.assertEqual(self.risk('2030-01-20', pe='2030-02-05', hard='2030-02-01'), ('late', 'after_golive'))
        self.assertEqual(self.risk('2030-01-05', hard='2030-02-01'), ('ms', 'overdue'))
        self.assertEqual(self.risk('2030-01-25', ms='2030-01-20', hard='2030-02-01'), ('ms', 'after_milestone'))
        self.assertEqual(self.risk('2030-01-25', hard='2030-02-01', wish='2030-01-22'), ('wish', 'after_wish'))
        self.assertEqual(self.risk('2030-01-25', task={'role': 'inbox', 'estimated_hours': 4}), ('unplanned', 'unassigned'))
        self.assertEqual(self.risk(''), ('unplanned', 'no_date'))
        self.assertEqual(self.risk('2030-01-25', task={'role': 'r', 'estimated_hours': 0}), ('unplanned', 'no_estimate'))
        self.assertEqual(self.risk('2030-01-25', gap=True), ('unplanned', 'unscheduled'))
        self.assertEqual(self.risk('2030-01-25', hard='2030-02-01'), ('ok', ''))

    def test_workdays(self):
        self.assertEqual(routes._workdays_between('2030-01-07', '2030-01-14'), 5)   # Mo → Mo
        self.assertEqual(routes._workdays_between('2030-01-14', '2030-01-07'), -5)


class Progress(unittest.TestCase):
    def test_hours_basis(self):
        today = '2030-01-10'
        tasks = [
            {'id': 'a', 'status': 'Erledigt', 'estimated_hours': 8, 'due_date': '2030-01-05'},
            {'id': 'b', 'status': 'Offen', 'estimated_hours': 8, 'due_date': '2030-01-20',
             'created_at': '2030-01-01', 'booked_hours': 10},          # überbucht: Prognose = Ist = 10
            {'id': 'c', 'status': 'Offen', 'estimated_hours': 4, 'due_date': ''},
            {'id': 'd', 'status': 'Zurückgestellt', 'estimated_hours': 40},   # zählt nicht
            {'id': 'e', 'status': 'Offen', 'estimated_hours': 0},
        ]
        alloc = {'b': (4.0, 8.0)}   # laut Tagesplan die Hälfte bis heute
        p = routes._project_progress(tasks, alloc, {'b': 10.0}, today)
        self.assertEqual(p['basis'], 'hours')
        self.assertEqual(p['total_h'], 20)
        # Issue #21: Ist ÷ Prognose. a erledigt ohne Zeit (8/8), b 10/10, c 0/4 → 18/22
        self.assertEqual(p['ist_pct'], int(18 / 22 * 100 + 0.5))
        self.assertEqual(p['soll_pct'], int((8 + 10 * 0.5) / 22 * 100 + 0.5))
        self.assertEqual(p['forecast_h'], 14)   # a 0 + b 10 + c 4 (e 0)
        self.assertEqual(p['unestimated'], 1)
        self.assertEqual(p['delta_pp'], p['ist_pct'] - p['soll_pct'])

    def test_corrected_remaining(self):
        tasks = [{'id': 'b', 'status': 'In Bearbeitung', 'estimated_hours': 8, 'remaining_hours': 6,
                  'booked_hours': 10}]
        p = routes._project_progress(tasks, {}, {'b': 10.0}, '2030-01-10')
        self.assertEqual((p['forecast_h'], p['ist_pct']), (16, 63))   # 62,5 → 63 wie JS Math.round

    def test_task_figures(self):
        import db
        f = db.task_figures({'estimated_hours': 8, 'status': 'Neu'}, 3)
        self.assertEqual((f['remaining'], f['forecast'], f['progress'], f['remaining_source']), (5, 8, 38, 'derived'))
        f = db.task_figures({'estimated_hours': 8, 'status': 'Neu', 'remaining_hours': 9}, 3)
        self.assertEqual((f['remaining'], f['forecast'], f['remaining_source']), (9, 12, 'manual'))
        f = db.task_figures({'estimated_hours': 8, 'status': 'Erledigt', 'remaining_hours': 9}, 3)
        self.assertEqual((f['remaining'], f['forecast'], f['progress']), (0, 3, 100))

    def test_count_basis_without_estimates(self):
        tasks = [{'id': 'a', 'status': 'Erledigt', 'due_date': '2030-01-01'},
                 {'id': 'b', 'status': 'Offen', 'due_date': '2030-02-01', 'created_at': '2030-01-01'}]
        p = routes._project_progress(tasks, {}, {}, '2030-01-10')
        self.assertEqual((p['basis'], p['ist_pct']), ('count', 50))


class Endpoints(GoLiveBase):
    def test_health_and_progress_agree(self):
        self.task(estimated_hours=8, status='Erledigt', due_date=_wed(1))
        self.task(estimated_hours=8, due_date=_wed(20))
        self.admin.put(f'/api/project-master/{self.pid}', json={'name': self.proj, 'go_live': _wed(10)})
        h = self.admin.get(f'/api/project-health?customer={self.cust}&project={self.proj}').get_json()
        self.assertEqual(h['project_id'], self.pid)
        self.assertEqual(h['summary']['status'], 'red')        # Aufgabe nach dem Go-Live
        self.assertEqual(h['summary']['counts']['late'], 1)
        allp = self.admin.get('/api/project-progress').get_json()
        self.assertEqual(allp[self.pid]['progress']['ist_pct'], h['progress']['ist_pct'])
        self.assertEqual(allp[self.pid]['status'], 'red')
        si = self.admin.get(f'/api/soll-ist?customer={self.cust}&project={self.proj}').get_json()
        self.assertEqual(si['progress']['ist_pct'], h['progress']['ist_pct'])

    def test_project_progress_fixed_query_count(self):
        """Mehr Projekte dürfen nicht mehr Abfragen kosten (kein N+1)."""
        self.admin.get('/api/project-progress')   # Caches aufwärmen (einmalige Abfragen)
        counts = []
        for _ in range(2):
            pid = self.admin.post('/api/project-master', json={'customer_id': self.cid, 'name': uniq('P')}).get_json()['id']
            make_task(self.admin, customer=self.cust, project=db.get_project(pid)['name'], role=self.role,
                      estimated_hours=2)
            n = [0]
            orig = db.get_conn

            def counting():
                conn = orig()
                conn.set_trace_callback(lambda s: n.__setitem__(0, n[0] + (s.lstrip().upper().startswith('SELECT'))))
                return conn
            db.get_conn = counting
            try:
                self.admin.get('/api/project-progress')
            finally:
                db.get_conn = orig
            counts.append(n[0])
        self.assertEqual(counts[0], counts[1])

    def test_export_with_golive(self):
        self.task(estimated_hours=4, due_date=_wed(20))
        self.admin.put(f'/api/project-master/{self.pid}', json={'name': self.proj, 'go_live': _wed(10)})
        r = self.admin.get(f'/api/export/project-plan?customer={self.cust}&project={self.proj}')
        self.assertEqual(r.status_code, 200)
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(r.data))
        self.assertIn('Zieltermin geplant', wb['Projektplan']['A4'].value)
        self.assertIn('Zeitstrahl', wb.sheetnames)


if __name__ == '__main__':
    unittest.main()
