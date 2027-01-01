# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aufgabenverkettung: N:N, Zyklen, Warnung, Kaskaden-Vorschau, Risiko, Glocke, Sichtbarkeit."""
import unittest
from datetime import date, timedelta

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user, uniq
import routes


def _wed(weeks_ahead):
    d = date.today() + timedelta(weeks=weeks_ahead)
    return (d + timedelta(days=(2 - d.weekday()) % 7)).isoformat()


class DepBase(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.admin = admin_client()
        self.role = make_employee()

    def task(self, **kw):
        kw.setdefault('role', self.role)
        return make_task(self.admin, **kw)

    def link(self, pred, succ, client=None):
        return (client or self.admin).post(f'/api/tasks/{succ["id"]}/dependencies',
                                           json={'predecessor_id': pred['id']})


class Crud(DepBase):
    def test_many_to_many(self):
        a, b, c, d = (self.task() for _ in range(4))
        for pred, succ in ((a, c), (b, c), (a, d)):
            self.assertEqual(self.link(pred, succ).status_code, 201)
        deps = self.admin.get(f'/api/tasks/{c["id"]}/dependencies').get_json()
        self.assertEqual({p['id'] for p in deps['predecessors']}, {a['id'], b['id']})
        deps = self.admin.get(f'/api/tasks/{a["id"]}/dependencies').get_json()
        self.assertEqual({p['id'] for p in deps['successors']}, {c['id'], d['id']})

    def test_successor_direction(self):
        a, b = self.task(), self.task()
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies', json={'successor_id': b['id']})
        self.assertEqual(r.status_code, 201)
        deps = self.admin.get(f'/api/tasks/{b["id"]}/dependencies').get_json()
        self.assertEqual([p['id'] for p in deps['predecessors']], [a['id']])

    def test_rejects_self_duplicate_cycle(self):
        a, b, c = self.task(), self.task(), self.task()
        r = self.link(a, a)
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'self'))
        self.assertEqual(self.link(a, b).status_code, 201)
        r = self.link(a, b)
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'duplicate'))
        self.assertEqual(self.link(b, c).status_code, 201)
        r = self.link(c, a)           # a → b → c → a
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'cycle'))
        r = self.link(b, a)
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'cycle'))

    def test_parent_child_rejected(self):
        parent = self.task()
        sub = make_task(self.admin, parent_task_id=parent['id'], role=self.role)
        r = self.link(parent, sub)
        self.assertEqual((r.status_code, r.get_json()['code']), (409, 'parent_child'))

    def test_body_needs_exactly_one_side(self):
        a, b = self.task(), self.task()
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies', json={})
        self.assertEqual(r.status_code, 400)
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies',
                            json={'predecessor_id': b['id'], 'successor_id': b['id']})
        self.assertEqual(r.status_code, 400)

    def test_remove_and_delete_cascade(self):
        a, b, c = self.task(), self.task(), self.task()
        self.link(a, b); self.link(b, c)
        r = self.admin.delete(f'/api/tasks/{b["id"]}/dependencies/{a["id"]}')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.admin.delete(f'/api/tasks/{b["id"]}/dependencies/{a["id"]}').status_code, 404)
        self.assertEqual(self.admin.delete(f'/api/tasks/{b["id"]}/dependencies/{c["id"]}?as=succ').status_code, 200)
        self.link(a, b)
        self.admin.delete(f'/api/tasks/{b["id"]}')
        self.assertEqual(db.get_dependencies(a['id'])['successors'], [])

    def test_board_counts(self):
        a, b = self.task(), self.task()
        self.link(a, b)
        tasks = {t['id']: t for t in self.admin.get('/api/tasks').get_json()}
        self.assertEqual(tasks[b['id']]['open_pred_count'], 1)
        self.assertEqual(tasks[a['id']]['succ_count'], 1)
        self.admin.put(f'/api/tasks/{a["id"]}', json={'status': 'Erledigt'})
        tasks = {t['id']: t for t in self.admin.get('/api/tasks').get_json()}
        self.assertEqual(tasks[b['id']]['open_pred_count'], 0)
        self.assertEqual(tasks[b['id']]['pred_count'], 1)


class Warning(DepBase):
    def test_blocked_warning_and_override(self):
        a, b = self.task(), self.task()
        self.link(a, b)
        r = self.admin.put(f'/api/tasks/{b["id"]}', json={'status': 'In Bearbeitung'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()['code'], 'blocked')
        self.assertEqual(r.get_json()['predecessors'][0]['id'], a['id'])
        r = self.admin.put(f'/api/tasks/{b["id"]}', json={'status': 'In Bearbeitung', 'ignore_deps': True})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('ignore_deps', r.get_json().get('ignored_fields', []))

    def test_no_warning_when_predecessor_done(self):
        a, b = self.task(), self.task()
        self.link(a, b)
        self.admin.put(f'/api/tasks/{a["id"]}', json={'status': 'Erledigt'})
        r = self.admin.put(f'/api/tasks/{b["id"]}', json={'status': 'In Bearbeitung'})
        self.assertEqual(r.status_code, 200)

    def test_other_status_changes_not_blocked(self):
        a, b = self.task(), self.task()
        self.link(a, b)
        self.assertEqual(self.admin.put(f'/api/tasks/{b["id"]}', json={'status': 'Zurückgestellt'}).status_code, 200)


class Cascade(DepBase):
    def test_preview_and_apply_chain(self):
        a = self.task(due_date=_wed(2))
        b = self.task(due_date=_wed(3))
        c = self.task(due_date=_wed(4))
        self.link(a, b); self.link(b, c)
        # a um 3 Wochen nach hinten → b (vorher +1 Wo) und c müssen mit
        new = _wed(5)
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/preview', json={'due_date': new})
        moves = {m['id']: m for m in r.get_json()['moves']}
        self.assertEqual(set(moves), {b['id'], c['id']})
        self.assertGreaterEqual(moves[b['id']]['new_due'], new)
        self.assertGreaterEqual(moves[c['id']]['new_due'], moves[b['id']]['new_due'])
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/apply', json={'due_date': new})
        self.assertEqual(r.get_json()['tasks_updated'], 2)
        self.assertEqual(db.get_task(b['id'])['due_date'], moves[b['id']]['new_due'])

    def test_no_move_when_successor_already_later(self):
        a = self.task(due_date=_wed(2))
        b = self.task(due_date=_wed(8))
        self.link(a, b)
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/preview', json={'due_date': _wed(4)})
        self.assertEqual(r.get_json()['moves'], [])

    def test_two_predecessors_take_latest(self):
        a = self.task(due_date=_wed(2))
        b = self.task(due_date=_wed(6))
        c = self.task(due_date=_wed(3))
        self.link(a, c); self.link(b, c)
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/preview', json={'due_date': _wed(4)})
        moves = r.get_json()['moves']
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]['new_due'], _wed(6))       # b bremst weiter (selber Tag erlaubt)

    def test_done_and_deferred_untouched(self):
        a = self.task(due_date=_wed(2))
        b = self.task(due_date=_wed(2), status='Erledigt')
        c = self.task(due_date=_wed(2), status='Zurückgestellt')
        self.link(a, b); self.link(a, c)
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/preview', json={'due_date': _wed(5)})
        self.assertEqual(r.get_json()['moves'], [])

    def test_apply_conflict_when_changed_meanwhile(self):
        a = self.task(due_date=_wed(2))
        b = self.task(due_date=_wed(3))
        self.link(a, b)
        plan = db.dependency_plan(a['id'], _wed(6))
        self.assertEqual(len(plan['moves']), 1)
        db.update_task(b['id'], {'due_date': _wed(9)})
        self.assertEqual(db.claim_task_due(b['id'], plan['moves'][0]['old_due'], plan['moves'][0]['new_due']), 0)

    def test_bad_due_date(self):
        a = self.task()
        r = self.admin.post(f'/api/tasks/{a["id"]}/dependencies/preview', json={'due_date': 'x'})
        self.assertEqual(r.status_code, 400)


class Notice(DepBase):
    def test_bell_when_successor_free(self):
        emp = make_employee()
        user = make_user(employee_role=emp)
        a, b, c = self.task(), self.task(role=emp), self.task(role=emp)
        self.link(a, b); self.link(a, c)
        other = self.task()
        self.link(other, c)                       # c hat zwei Vorgänger
        self.admin.put(f'/api/tasks/{a["id"]}', json={'status': 'Erledigt'})
        notes = db.get_notices(user['id'])
        ids = {n['task_id'] for n in notes if n['kind'] == 'dep_free'}
        self.assertEqual(ids, {b['id']})          # c wartet noch auf `other`


class Risk(DepBase):
    def test_predecessor_pushes_successor(self):
        today = '2030-01-10'
        task = {'role': 'r', 'estimated_hours': 4}
        base = routes._task_risk(task, '2030-01-25', '', '', '2030-03-01', '', today, False)
        self.assertEqual(base[:2], ('ok', ''))
        pushed = routes._task_risk(task, '2030-01-25', '', '', '2030-03-01', '', today, False,
                                   dep_end='2030-01-28')
        self.assertEqual(pushed[:2], ('ms', 'pred_late'))
        late = routes._task_risk(task, '2030-01-25', '', '', '2030-01-27', '', today, False,
                                 dep_end='2030-01-28')
        self.assertEqual(late[:2], ('late', 'after_golive'))

    def test_health_chain_propagates(self):
        tasks = [
            {'id': 'a', 'status': 'Neu', 'role': 'r', 'estimated_hours': 4, 'due_date': '2030-02-05', 'milestone_id': ''},
            {'id': 'b', 'status': 'Neu', 'role': 'r', 'estimated_hours': 4, 'due_date': '2030-02-20', 'milestone_id': ''},
            {'id': 'c', 'status': 'Neu', 'role': 'r', 'estimated_hours': 4, 'due_date': '2030-02-21', 'milestone_id': ''},
        ]
        project = {'go_live': '2030-02-28'}
        # a verplant bis 28.02. (halber Tag): b passt noch an denselben Tag, c erst am 01.03.
        h = routes._project_health(tasks, [], project, '2030-01-10', {'a': '2030-02-28'}, {}, set(), {},
                                   deps=[('a', 'b'), ('b', 'c')])
        self.assertEqual(h['tasks']['b']['reason'], 'pred_late')
        self.assertEqual(h['tasks']['b']['dep_end'], '2030-02-28')
        self.assertEqual(h['tasks']['c']['dep_end'], '2030-03-01')
        self.assertEqual(h['tasks']['c']['risk'], 'late')
        h = routes._project_health(tasks, [], project, '2030-01-10', {}, {}, set(), {})
        self.assertNotEqual(h['tasks']['b']['reason'], 'pred_late')

    def test_cycle_guard(self):
        tasks = [{'id': x, 'status': 'Neu', 'role': 'r', 'estimated_hours': 1, 'due_date': '2030-02-05',
                  'milestone_id': ''} for x in 'ab']
        routes._project_health(tasks, [], {}, '2030-01-10', {}, {}, set(), {},
                               deps=[('a', 'b'), ('b', 'a')])     # darf nicht endlos laufen


class Visibility(DepBase):
    def test_hidden_counterpart(self):
        team_role, other_role = make_employee(), make_employee()
        vis = self.task(role=team_role)
        hidden = self.task(role=other_role)
        self.link(hidden, vis)
        user = make_user(employee_role=team_role, vis_scope='self')
        c = client_for(user)
        deps = c.get(f'/api/tasks/{vis["id"]}/dependencies').get_json()
        self.assertEqual(deps['predecessors'], [])
        self.assertEqual(deps['hidden_predecessors'], 1)
        self.assertEqual(c.get(f'/api/tasks/{hidden["id"]}/dependencies').status_code, 404)
        r = c.post(f'/api/tasks/{vis["id"]}/dependencies', json={'predecessor_id': hidden['id']})
        self.assertEqual(r.status_code, 404)
        r = c.put(f'/api/tasks/{vis["id"]}', json={'status': 'In Bearbeitung'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()['predecessors'], [])
        self.assertEqual(r.get_json()['hidden'], 1)

    def test_read_only_cannot_write(self):
        a, b = self.task(), self.task()
        user = make_user(employee_role=self.role, read_only=1)
        r = client_for(user).post(f'/api/tasks/{b["id"]}/dependencies', json={'predecessor_id': a['id']})
        self.assertEqual(r.status_code, 403)


class McpView(DepBase):
    def test_get_task_shows_links(self):
        import mcp
        a, b = self.task(), self.task()
        self.link(a, b)
        out = mcp._t_get_task({'task_id': b['id']})
        self.assertTrue(out['blocked'])
        self.assertEqual([p['id'] for p in out['predecessors']], [a['id']])


if __name__ == '__main__':
    unittest.main()
