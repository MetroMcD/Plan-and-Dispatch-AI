# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agent „Eingangs-Verteilung" (agents.py): Admin-API, Entscheidungen, Sperren, Vorschlagsmodus.

Die KI wird ersetzt (`ai_classifier.classify` gepatcht); der Kandidatenkreis ist auf die
Aufgaben des jeweiligen Tests begrenzt, damit andere Testmodule unberührt bleiben."""
import unittest
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, client_for, db, make_employee, make_task, make_user

import agents
import routes


def _fake_classify(captured=None):
    """Antwort nach Titelpräfix: ok- sicher · low- unsicher · man- needs_manual ·
    fb- KI-Rückfall (error gesetzt) · sonst wie ok-. Rolle steht im Titel nach dem Präfix."""
    def classify(title, description, customer='', employees=None, milestones=None,
                 task_types=None, want_estimate=None, planning=None, extra_instructions=None):
        if captured is not None:
            captured.append(extra_instructions)
        kind, _, role = title.partition(':')
        r = {'role': role, 'role_alt': '', 'confidence': 0.9, 'reasoning': 'r',
             'priority': 'Mittel', 'tags': '', 'structured_description': '', 'next_step': '',
             'needs_manual': False}
        if kind == 'low':
            r['confidence'] = 0.4
        elif kind == 'man':
            r['needs_manual'] = True
        elif kind == 'fb':
            r['error'] = 'KI down'
        return r
    return classify


class AgentBase(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.c = admin_client()
        self.emp = make_employee()
        self._old = db.get_settings()
        agents._task_fails.clear()
        db.set_settings({'ai_provider': 'openai', 'dispatch_assign_employee': '1',
                         'agent_dispatch_sources': '', 'agent_dispatch_pause_after': '3',
                         'agent_dispatch_fail_streak': '0', 'agent_dispatch_paused': '',
                         'agent_dispatch_enabled': '1', 'agent_dispatch_min_confidence': '0.7',
                         'agent_dispatch_mode': 'direct', 'agent_dispatch_prompt': ''})
        self.ids = set()
        orig = routes._dispatch_candidates
        self.patches = [
            mock.patch.object(agents, 'MIN_AGE_S', 0),
            mock.patch.object(routes, '_dispatch_candidates',
                              lambda tasks, *a, **k: [t for t in orig(tasks, *a, **k)
                                                      if t['id'] in self.ids]),
            mock.patch.object(routes, 'auto_correct_title_async', lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        db.set_settings({k: self._old.get(k, '') for k in
                         ('ai_provider', 'agent_dispatch_enabled', 'agent_dispatch_prompt',
                          'agent_dispatch_mode', 'agent_dispatch_min_confidence',
                          'agent_dispatch_sources', 'agent_dispatch_pause_after',
                          'agent_dispatch_fail_streak', 'agent_dispatch_paused',
                          'agent_dispatch_window')})
        agents._task_fails.clear()
        routes._analyze_release('KI-Agent')

    def task(self, kind, **fields):
        t = make_task(self.c, title=f'{kind}:{self.emp}', **fields)
        self.ids.add(t['id'])
        return t['id']

    def run_agent(self, captured=None):
        with mock.patch('ai_classifier.classify', _fake_classify(captured)):
            return agents.run_dispatch()


class AdminApi(AgentBase):
    def test_requires_admin(self):
        user = make_user(is_admin=False)
        c = client_for(user)
        self.assertEqual(c.get('/api/admin/agents').status_code, 403)
        self.assertEqual(c.put('/api/admin/agents/dispatch', json={'enabled': True}).status_code, 403)
        self.assertEqual(c.post('/api/admin/agents/dispatch/run').status_code, 403)

    def test_list_and_save(self):
        j = self.c.get('/api/admin/agents').get_json()
        self.assertEqual([a['id'] for a in j['agents']], ['dispatch', 'briefing'])
        self.assertNotIn('owner', j['agents'][0]['config'])
        r = self.c.put('/api/admin/agents/dispatch', json={
            'enabled': False, 'interval_min': 5, 'min_confidence': 0.8, 'prompt': ' Kunde X manuell '})
        self.assertEqual(r.status_code, 200, r.get_json())
        cfg = r.get_json()['config']
        self.assertEqual((cfg['enabled'], cfg['interval_min'], cfg['min_confidence'], cfg['prompt']),
                         (False, 5, 0.8, 'Kunde X manuell'))

    def test_validation(self):
        for body in ({'interval_min': 0}, {'interval_min': 'x'}, {'interval_min': 5000},
                     {'min_confidence': 2}, {'min_confidence': 'a'}, {'mode': 'wild'},
                     {'prompt': 'x' * 4001}):
            r = self.c.put('/api/admin/agents/dispatch', json=body)
            self.assertEqual(r.status_code, 400, body)
        self.assertEqual(self.c.put('/api/admin/agents/nope', json={}).status_code, 404)

    def test_run_now_conflict_while_running(self):
        lock = agents._run_locks.setdefault('dispatch', __import__('threading').Lock())
        lock.acquire()
        try:
            self.assertEqual(self.c.post('/api/admin/agents/dispatch/run').status_code, 409)
        finally:
            lock.release()


class DispatchRun(AgentBase):
    def test_decisions(self):
        ok  = self.task('ok')
        low = self.task('low')
        man = self.task('man')
        big = self.task('ok', estimated_hours=900)       # passt nie in die Kapazität
        fb  = self.task('fb')
        res = self.run_agent()
        g = db.get_task
        self.assertEqual((g(ok)['role'], g(ok)['manual_planning']), (self.emp, 0))
        for tid in (low, man, big):
            self.assertEqual((g(tid)['role'], g(tid)['manual_planning']), ('inbox', 1), tid)
        # KI-Rückfall: unangetastet — weder zugewiesen noch geparkt
        self.assertEqual((g(fb)['role'], g(fb)['manual_planning']), ('inbox', 0))
        self.assertEqual((res['placed'], res['parked'], res['skipped']), (1, 3, 1))
        self.assertTrue(any(a['username'] == 'KI-Agent' for a in db.get_activity(ok)))

    def test_second_run_only_retries_untouched(self):
        self.task('ok')
        self.task('low')
        fb = self.task('fb')
        self.run_agent()
        res = self.run_agent()
        self.assertEqual(res['checked'], 1)    # nur der Rückfall-Kandidat, Rest ist platziert/geparkt
        self.assertEqual(db.get_task(fb)['role'], 'inbox')

    def test_prompt_reaches_classifier(self):
        db.set_settings({'agent_dispatch_prompt': 'Kunde X immer manuell'})
        self.task('ok')
        seen = []
        self.run_agent(seen)
        self.assertEqual(seen, ['Kunde X immer manuell'])

    def test_prompt_block_in_system_prompt(self):
        import ai_classifier
        self.assertNotIn('AUTOMATIK-BETRIEB', ai_classifier._build_prompt())
        p = ai_classifier._build_prompt(extra_instructions='Nur Mo-Fr')
        self.assertIn('AUTOMATIK-BETRIEB', p)
        self.assertIn('Nur Mo-Fr', p)

    def test_busy_lock_skips(self):
        self.task('ok')
        routes._analyze_claim('jemand-anders')
        try:
            res = self.run_agent()
            self.assertIn('Analyse läuft bereits', res['error'])
            self.assertEqual(res['placed'], 0)
        finally:
            routes._analyze_release('jemand-anders')

    def test_provider_disabled(self):
        db.set_settings({'ai_provider': 'disabled'})
        self.task('ok')
        self.assertIn('deaktiviert', self.run_agent()['error'])

    def test_execute_logs_run_and_blocks_parallel(self):
        self.task('ok')
        with mock.patch('ai_classifier.classify', _fake_classify()):
            res = agents.execute('dispatch', 'manual')
        self.assertEqual(res['placed'], 1)
        last = db.list_agent_runs('dispatch', 1)[0]
        self.assertEqual((last['trigger'], last['placed']), ('manual', 1))
        self.assertTrue(last['finished_at'])
        lock = agents._run_locks['dispatch']
        lock.acquire()
        try:
            self.assertIsNone(agents.execute('dispatch'))
        finally:
            lock.release()

    def test_execute_survives_exception(self):
        with mock.patch.object(agents, 'run_dispatch', side_effect=RuntimeError('boom')), \
             mock.patch.dict(agents.AGENTS['dispatch'], {'run': agents.run_dispatch}):
            res = agents.execute('dispatch')
        self.assertIn('boom', res['error'])
        self.assertIn('boom', db.list_agent_runs('dispatch', 1)[0]['error'])


class ProposeMode(AgentBase):
    def test_proposal_instead_of_write(self):
        owner = make_user(is_admin=True)
        db.set_settings({'agent_dispatch_mode': 'propose', 'agent_dispatch_owner': owner['id']})
        ok = self.task('ok')
        res = self.run_agent()
        self.assertEqual(db.get_task(ok)['role'], 'inbox')       # nichts geschrieben
        self.assertEqual(res['placed'], 1)
        run_id = db.open_dispatch_run(owner['id'])
        self.assertTrue(run_id)
        run = db.get_dispatch_run(run_id)
        self.assertEqual(run['status'], 'ready')
        self.assertEqual(run['rows'][0]['proposed_role'], self.emp)
        # Solange der Vorschlag offen ist, kommt kein zweiter
        self.run_agent()
        with db.get_conn() as conn:
            n = conn.execute("SELECT COUNT(*) FROM dispatch_runs WHERE user_id=?",
                             (owner['id'],)).fetchone()[0]
        self.assertEqual(n, 1)

    def test_owner_set_on_save(self):
        r = self.c.put('/api/admin/agents/dispatch', json={'mode': 'propose'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(db.get_settings().get('agent_dispatch_owner'))


class SourceFilter(AgentBase):
    def _via(self, tid, via):
        with db.get_conn() as conn:
            conn.execute("UPDATE tasks SET created_via=? WHERE id=?", (via, tid))
            conn.commit()

    def test_only_selected_sources(self):
        erp, web, old = self.task('ok'), self.task('ok'), self.task('ok')
        self._via(erp, 'erp'); self._via(web, 'manuell'); self._via(old, '')
        db.set_settings({'agent_dispatch_sources': 'erp'})
        res = self.run_agent()
        self.assertEqual(res['checked'], 1)
        self.assertEqual(db.get_task(erp)['role'], self.emp)
        for tid in (web, old):                      # unangetastet, nicht geparkt
            self.assertEqual((db.get_task(tid)['role'], db.get_task(tid)['manual_planning']), ('inbox', 0))

    def test_empty_means_all_including_legacy(self):
        a, b = self.task('ok'), self.task('ok')
        self._via(b, '')
        self.assertEqual(self.run_agent()['placed'], 2)

    def test_save_validation_and_full_selection_clears_filter(self):
        r = self.c.put('/api/admin/agents/dispatch', json={'sources': ['erp', 'bogus']})
        self.assertEqual(r.status_code, 400)
        r = self.c.put('/api/admin/agents/dispatch', json={'sources': ['erp', '']})
        self.assertEqual(r.get_json()['config']['sources'], ['erp', ''])
        r = self.c.put('/api/admin/agents/dispatch', json={'sources': list(agents.config.CREATED_VIA)})
        self.assertEqual(r.get_json()['config']['sources'], [])


class Window(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.cfg = agents.dispatch_config()
        self.cfg.update(window=True, window_start='07:00', window_end='18:00')
        self.emps = {'a': {'role': 'a', 'work_days': '', 'work_start': '09:00', 'work_end': '12:00'},
                     'b': {'role': 'b', 'work_days': '', 'work_start': '', 'work_end': ''}}
        self.monday = __import__('datetime').datetime(2026, 10, 12, 10, 0)   # Montag

    def state(self, now, emps=None, holidays=(), absences=None):
        with mock.patch.object(db, 'get_employees', lambda: emps or self.emps), \
             mock.patch.object(db, 'get_holidays', lambda *a, **k: list(holidays)), \
             mock.patch.object(db, 'absences_by_role', lambda **k: absences or {}):
            return agents.window_state(self.cfg, now)

    def at(self, h, m=0):
        return self.monday.replace(hour=h, minute=m)

    def test_union_of_personal_and_default_times(self):
        self.assertTrue(self.state(self.at(8))['open'])           # b: Standard 07–18
        self.assertEqual(self.state(self.at(8))['start'], '07:00')
        self.assertFalse(self.state(self.at(6, 59))['open'])
        self.assertTrue(self.state(self.at(17, 59))['open'])
        self.assertFalse(self.state(self.at(18))['open'])

    def test_personal_times_only(self):
        emps = {'a': self.emps['a']}
        self.assertTrue(self.state(self.at(9), emps)['open'])
        self.assertFalse(self.state(self.at(12), emps)['open'])

    def test_weekend_holiday_absence(self):
        sat = self.monday.replace(day=17)
        self.assertEqual(self.state(sat)['reason'], 'no_one')
        hol = [{'date': '2026-10-12', 'location_id': ''}]
        self.assertEqual(self.state(self.at(10), holidays=hol)['reason'], 'no_one')
        full = {'a': [{'start_date': '2026-10-12', 'end_date': '2026-10-12', 'start_half': '', 'end_half': ''}]}
        st = self.state(self.at(10), absences=full)             # a fehlt, b arbeitet
        self.assertTrue(st['open'])
        both = {**full, 'b': full['a']}
        self.assertEqual(self.state(self.at(10), absences=both)['reason'], 'no_one')
        half = {'a': [{'start_date': '2026-10-12', 'end_date': '2026-10-12', 'start_half': 'pm', 'end_half': ''}]}
        self.assertTrue(self.state(self.at(10), {'a': self.emps['a']}, absences=half)['open'])

    def test_switch_off(self):
        self.cfg['window'] = False
        self.assertTrue(self.state(self.monday.replace(day=17))['open'])

    def test_employee_times_api(self):
        c = admin_client()
        role = make_employee()
        url = f'/api/admin/employees/{role}'
        self.assertEqual(c.put(url, json={'work_start': '08:00', 'work_end': '16:30'}).status_code, 200)
        self.assertEqual(db.get_employees()[role]['work_end'], '16:30')
        self.assertEqual(c.put(url, json={'work_start': '', 'work_end': ''}).status_code, 200)
        for body in ({'work_start': '8:00', 'work_end': '16:00'}, {'work_start': '09:00'},
                     {'work_start': '10:00', 'work_end': '10:00'}, {'work_start': '25:00', 'work_end': '26:00'}):
            self.assertEqual(c.put(url, json=body).status_code, 400, body)


class Notices(AgentBase):
    def setUp(self):
        super().setUp()
        self.worker = make_user(employee_role=self.emp)
        self.other  = make_user()
        self.admin  = make_user(is_admin=True)

    def kinds(self, user):
        return {n['kind']: n for n in db.get_notices(user['id'])}

    def exec(self):
        with mock.patch('ai_classifier.classify', _fake_classify()):
            return agents.execute('dispatch')

    def test_assigned_collected_and_no_single_message(self):
        self.task('ok'); self.task('ok')
        self.exec()
        n = self.kinds(self.worker)['assigned']
        self.assertEqual(n['count'], 2)
        self.assertEqual(db.get_task_assignments(self.worker['id']), [])   # keine Einzelmeldung
        self.assertNotIn('assigned', self.kinds(self.other))
        self.task('ok')
        self.exec()                                                         # ungelesen ⇒ fortgeschrieben
        self.assertEqual(self.kinds(self.worker)['assigned']['count'], 3)

    def test_manual_only_for_planners(self):
        self.task('low')
        res = self.exec()
        self.assertEqual(res['parked'], 1)
        self.assertGreaterEqual(self.kinds(self.admin)['manual']['count'], 1)
        for u in (self.worker, self.other):
            self.assertNotIn('manual', self.kinds(u))

    def test_open_bell_marks_read_and_dismiss(self):
        self.task('ok')
        self.exec()
        c = client_for(self.worker)
        j = c.get('/api/ai-intakes').get_json()
        self.assertEqual([n['seen'] for n in j['notices']], [0])
        self.assertEqual(c.post('/api/bell-notices/mark-seen').status_code, 200)
        self.assertEqual([n['seen'] for n in c.get('/api/ai-intakes').get_json()['notices']], [1])
        nid = j['notices'][0]['id']
        self.assertEqual(client_for(self.other).delete(f'/api/bell-notices/{nid}').status_code, 404)
        self.assertEqual(c.delete(f'/api/bell-notices/{nid}').status_code, 200)

    def test_can_plan_central(self):
        import auth
        self.assertTrue(auth.can_plan({'is_admin': 1}))
        self.assertFalse(auth.can_plan(self.other))
        self.assertIn(self.admin['id'], agents.planner_ids())
        self.assertNotIn(self.other['id'], agents.planner_ids())
        self.assertTrue(client_for(self.admin).get('/api/me').get_json()['can_plan'])
        self.assertFalse(client_for(self.other).get('/api/me').get_json()['can_plan'])


class PauseAndErrors(AgentBase):
    def setUp(self):
        super().setUp()
        self.admin = make_user(is_admin=True)

    def test_pause_after_failed_runs_and_resume(self):
        db.set_settings({'ai_provider': 'disabled', 'agent_dispatch_pause_after': '2'})
        agents.execute('dispatch')
        cfg = agents.dispatch_config()
        self.assertEqual((cfg['fail_streak'], cfg['enabled']), (1, True))
        self.assertEqual([n['kind'] for n in db.get_notices(self.admin['id'])][:1], ['error'])
        agents.execute('dispatch')
        cfg = agents.dispatch_config()
        self.assertFalse(cfg['enabled'])
        self.assertIn('deaktiviert', cfg['paused'])
        self.assertIn('pausiert', db.get_notices(self.admin['id'])[0]['detail'])
        st = self.c.get('/api/admin/agents').get_json()['agents'][0]['config']
        self.assertIn('deaktiviert', st['paused'])
        r = self.c.post('/api/admin/agents/dispatch/resume')
        self.assertEqual(r.status_code, 200)
        cfg = agents.dispatch_config()
        self.assertEqual((cfg['enabled'], cfg['paused'], cfg['fail_streak']), (True, '', 0))

    def test_enabling_clears_pause_and_success_resets_streak(self):
        db.set_settings({'agent_dispatch_fail_streak': '2', 'agent_dispatch_paused': 'x',
                         'agent_dispatch_enabled': '0'})
        self.c.put('/api/admin/agents/dispatch', json={'enabled': True})
        cfg = agents.dispatch_config()
        self.assertEqual((cfg['paused'], cfg['fail_streak']), ('', 0))
        db.set_settings({'agent_dispatch_fail_streak': '2'})
        self.task('ok')
        self.run_and_after()
        self.assertEqual(agents.dispatch_config()['fail_streak'], 0)

    def run_and_after(self):
        with mock.patch('ai_classifier.classify', _fake_classify()):
            return agents.execute('dispatch')

    def test_pause_off_when_zero(self):
        db.set_settings({'ai_provider': 'disabled', 'agent_dispatch_pause_after': '0'})
        for _ in range(4):
            agents.execute('dispatch')
        self.assertTrue(agents.dispatch_config()['enabled'])

    def test_busy_is_not_a_failure(self):
        self.task('ok')
        routes._analyze_claim('jemand-anders')
        try:
            self.run_and_after()
        finally:
            routes._analyze_release('jemand-anders')
        self.assertEqual(agents.dispatch_config()['fail_streak'], 0)

    def test_all_unreachable_is_a_run_failure(self):
        self.task('fb'); self.task('fb')
        res = self.run_and_after()
        self.assertTrue(res['failed'])
        self.assertEqual(agents.dispatch_config()['fail_streak'], 1)

    def test_record_error_skipped_run_goes_on_third_failure_parks(self):
        def classify(title, *a, **k):
            if title.startswith('boom'):
                raise ValueError('kaputt')
            return _fake_classify()(title, *a, **k)
        good = self.task('ok')
        bad = make_task(self.c, title='boom:x')['id']
        self.ids.add(bad)
        for i in range(2):
            with mock.patch('ai_classifier.classify', classify):
                res = agents.execute('dispatch')
            self.assertEqual(res['errors'], 1)
            self.assertFalse(res.get('failed'))
            self.assertEqual((db.get_task(bad)['role'], db.get_task(bad)['manual_planning']), ('inbox', 0))
        self.assertEqual(db.get_task(good)['role'], self.emp)     # der gute Datensatz lief durch
        with mock.patch('ai_classifier.classify', classify):
            agents.execute('dispatch')
        self.assertEqual(db.get_task(bad)['manual_planning'], 1)  # nach 3 Fehlern geparkt
        self.assertEqual(agents.dispatch_config()['fail_streak'], 0)
        last = db.list_agent_runs('dispatch', 1)[0]
        self.assertEqual((last['errors'], last['parked']), (1, 1))
        self.assertTrue(any(n['kind'] == 'error' for n in db.get_notices(self.admin['id'])))

    def test_pause_validation(self):
        for v in (-1, 21, 'x'):
            self.assertEqual(self.c.put('/api/admin/agents/dispatch', json={'pause_after': v}).status_code, 400)
        r = self.c.put('/api/admin/agents/dispatch', json={'pause_after': 5, 'window': False,
                                                           'window_start': '06:30', 'window_end': '19:00'})
        cfg = r.get_json()['config']
        self.assertEqual((cfg['pause_after'], cfg['window'], cfg['window_start']), (5, False, '06:30'))
        for body in ({'window_start': '19:00', 'window_end': '06:00'}, {'window_start': '7'}):
            self.assertEqual(self.c.put('/api/admin/agents/dispatch', json=body).status_code, 400)


if __name__ == '__main__':
    unittest.main()
