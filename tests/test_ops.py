# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Welle 5 (Betrieb): Größengrenzen, Schutzheader, Proxy-Vertrauen, TRUSTED_HOSTS,
Wartungsmodus + Restore, Lost-Update-Schutz."""
import io
import threading
import unittest
from unittest import mock

from tests import _helpers as h
from tests._helpers import admin_client, client_for, make_task, make_user

import auth
import backup
import config
import db


class RequestLimits(unittest.TestCase):
    def test_general_limit_returns_json_413(self):
        c = admin_client()
        big = 'x' * (config.MAX_REQUEST_BYTES + 1024)
        r = c.post('/api/tasks', json={'title': big})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.get_json()['code'], 'too_large')

    def test_normal_request_unaffected(self):
        c = admin_client()
        self.assertEqual(c.post('/api/tasks', json={'title': 'klein'}).status_code, 201)

    def test_import_parse_accepts_more_than_general_limit(self):
        c = admin_client()
        blob = b'0' * (config.MAX_REQUEST_BYTES + 2 * 1024 * 1024)
        r = c.post('/api/import/parse', data={'file': (io.BytesIO(blob), 'x.xlsx')},
                   content_type='multipart/form-data')
        self.assertNotEqual(r.status_code, 413)   # kein xlsx → 400, aber nicht „zu groß"

    def test_restore_upload_accepts_more_than_general_limit(self):
        c = admin_client()
        blob = b'0' * (config.MAX_REQUEST_BYTES + 2 * 1024 * 1024)
        r = c.post('/api/admin/restore/upload', data={'file': (io.BytesIO(blob), 'x.db')},
                   content_type='multipart/form-data')
        self.assertEqual(r.status_code, 400)       # ungültige Sicherung, nicht 413

    def test_restore_upload_has_own_ceiling(self):
        c = admin_client()
        r = c.post('/api/admin/restore/upload', data=b'x', content_type='multipart/form-data',
                   environ_overrides={'CONTENT_LENGTH':
                                      str(config.MAX_RESTORE_BYTES + 5 * 1024 * 1024)})
        self.assertEqual(r.status_code, 413)


class OverdueReminderSetting(unittest.TestCase):
    """Tägliche Überfälligkeits-Pill im Board: Schalter in Admin → System, Standard aus."""

    def setUp(self):
        h.get_app()
        db.set_settings({'overdue_remind_enabled': config.AI_DEFAULTS['overdue_remind_enabled']})

    def test_default_off(self):
        self.assertEqual(config.AI_DEFAULTS['overdue_remind_enabled'], '0')
        self.assertIs(admin_client().get('/api/config').get_json()['overdue_reminder'], False)

    def test_admin_toggles(self):
        c = admin_client()
        r = c.put('/api/admin/reminder-settings', json={'overdue_remind_enabled': True})
        self.assertEqual(r.get_json(), {'overdue_remind_enabled': True})
        self.assertIs(c.get('/api/admin/reminder-settings').get_json()['overdue_remind_enabled'], True)
        self.assertIs(c.get('/api/config').get_json()['overdue_reminder'], True)
        c.put('/api/admin/reminder-settings', json={'overdue_remind_enabled': False})
        self.assertIs(c.get('/api/config').get_json()['overdue_reminder'], False)

    def test_non_admin_forbidden(self):
        c = client_for(make_user())
        r = c.put('/api/admin/reminder-settings', json={'overdue_remind_enabled': True})
        self.assertIn(r.status_code, (401, 403))


class SecurityHeaders(unittest.TestCase):
    def test_headers_on_app_pages(self):
        r = h.get_app().test_client().get('/healthz')
        self.assertEqual(r.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(r.headers['Referrer-Policy'], 'same-origin')
        self.assertIn('camera=()', r.headers['Permissions-Policy'])
        self.assertEqual(r.headers['X-Frame-Options'], 'DENY')
        # Issue #3: durchgesetzt, Skripte nur aus eigenen Dateien
        csp = r.headers['Content-Security-Policy']
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)
        self.assertNotIn('unsafe-eval', csp)
        self.assertIn('report-uri /csp-report', csp)
        self.assertNotIn('Content-Security-Policy-Report-Only', r.headers)

    def test_outlook_addin_keeps_frame_ancestors_and_no_report_only(self):
        r = h.get_app().test_client().get('/outlook-addin/nicht-vorhanden.js')
        self.assertIn('frame-ancestors', r.headers['Content-Security-Policy'])
        self.assertIn('outlook.office.com', r.headers['Content-Security-Policy'])
        self.assertNotIn('X-Frame-Options', r.headers)
        self.assertNotIn('Content-Security-Policy-Report-Only', r.headers)

    def test_csp_report_endpoint_accepts_and_is_open(self):
        r = h.get_app().test_client().post('/csp-report', data='{"csp-report":{}}',
                                           content_type='application/csp-report')
        self.assertEqual(r.status_code, 204)


class TrustedHosts(unittest.TestCase):
    def test_off_by_default(self):
        r = h.get_app().test_client().get('/healthz', headers={'Host': 'irgendwas.example'})
        self.assertEqual(r.status_code, 200)

    def test_enforced_when_configured(self):
        from app import create_app
        with mock.patch.object(config, 'TRUSTED_HOSTS', ['board.example.com']):
            app = create_app()
        c = app.test_client()
        self.assertEqual(c.get('/healthz', headers={'Host': 'evil.example'}).status_code, 400)
        self.assertEqual(c.get('/healthz', headers={'Host': 'board.example.com'}).status_code, 200)
        self.assertEqual(c.get('/healthz', headers={'Host': 'localhost:5050'}).status_code, 200)


class ClientIp(unittest.TestCase):
    def _ip(self, remote, xff=None):
        headers = {'X-Forwarded-For': xff} if xff else {}
        with h.get_app().test_request_context('/', environ_base={'REMOTE_ADDR': remote},
                                              headers=headers):
            return auth.client_ip()

    def test_default_trusts_private_proxy_and_takes_last_public_hop(self):
        self.assertEqual(self._ip('172.18.0.2', '8.8.8.8, 1.2.3.4'), '1.2.3.4')   # Spoof davor
        self.assertEqual(self._ip('172.18.0.2', '1.2.3.4, 10.0.0.5'), '1.2.3.4')

    def test_default_ignores_xff_from_public_peer(self):
        self.assertEqual(self._ip('93.184.216.34', '1.2.3.4'), '93.184.216.34')

    def test_lan_only_chain_uses_first_entry(self):
        self.assertEqual(self._ip('172.18.0.2', '192.168.1.50'), '192.168.1.50')

    def test_trusted_proxies_list_restricts_trust(self):
        nets = auth._parse_proxy_list(['172.18.0.0/16'])
        with mock.patch.object(auth, '_TRUSTED_NETS', nets):
            # private, aber NICHT gelistete Adresse darf XFF nicht setzen
            self.assertEqual(self._ip('10.0.0.9', '9.9.9.9'), '10.0.0.9')
            # gelisteter Proxy: eigene Proxy-Hops werden übersprungen
            self.assertEqual(self._ip('172.18.0.2', '9.9.9.9, 172.18.0.3'), '9.9.9.9')
            self.assertEqual(self._ip('172.18.0.2', '8.8.8.8, 9.9.9.9'), '9.9.9.9')

    def test_invalid_entries_are_ignored(self):
        self.assertEqual(len(auth._parse_proxy_list(['10.0.0.0/8', 'kaputt'])), 1)


class MaintenanceMode(unittest.TestCase):
    def test_requests_get_503_during_window_and_db_locked_for_other_threads(self):
        c = admin_client()
        result = {}

        def other():
            result['status'] = c.get('/api/me').status_code
            try:
                db.get_conn()
                result['db'] = 'ok'
            except backup.MaintenanceError:
                result['db'] = 'locked'

        with backup.maintenance.window():
            db.get_conn().close()                    # der Restore-Thread selbst darf
            t = threading.Thread(target=other)
            t.start()
            t.join(10)
        self.assertEqual(result['status'], 503)
        self.assertEqual(result['db'], 'locked')
        self.assertEqual(c.get('/api/me').status_code, 200)     # danach wieder normal

    def test_window_rejects_second_window(self):
        with backup.maintenance.window():
            with self.assertRaises(backup.MaintenanceBusy):
                backup.maintenance.window().__enter__()

    def test_503_has_json_body_and_retry_after(self):
        c = admin_client()
        res = {}

        def other():
            r = c.get('/api/tasks')
            res['r'] = (r.status_code, r.get_json(), r.headers.get('Retry-After'))

        with backup.maintenance.window():
            t = threading.Thread(target=other)
            t.start()
            t.join(10)
        code, body, retry = res['r']
        self.assertEqual((code, body['code'], retry), (503, 'maintenance', '10'))


class RestoreFlow(unittest.TestCase):
    def _snapshot(self):
        return backup.make_backup('manuell').name

    def test_restore_invalidates_all_sessions(self):
        a = admin_client()
        other = client_for(make_user())
        self.assertEqual(other.get('/api/me').status_code, 200)
        name = self._snapshot()
        r = a.post('/api/admin/restore', json={'name': name})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertTrue(r.get_json()['abmelden'])
        self.assertEqual(other.get('/api/me').status_code, 401)
        self.assertEqual(a.get('/api/me').status_code, 401)

    def test_failed_migration_rolls_back_to_pre_restore_state(self):
        a = admin_client()
        db.set_settings({'restore_marker': 'snapshot'})
        name = self._snapshot()
        db.set_settings({'restore_marker': 'current'})
        real_init = db.init_db
        calls = {'n': 0}

        def flaky():
            calls['n'] += 1
            if calls['n'] == 1:
                raise RuntimeError('Migration kaputt')
            return real_init()

        with mock.patch.object(db, 'init_db', flaky):
            r = a.post('/api/admin/restore', json={'name': name})
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.get_json()['code'], 'restore_migration_failed')
        # Zustand VOR dem Restore ist wieder da — nicht der Snapshot, kein halber Stand
        self.assertEqual(db.get_settings().get('restore_marker'), 'current')
        # und das System läuft weiter (kein hängender Wartungsmodus)
        self.assertEqual(h.get_app().test_client().get('/healthz').status_code, 200)
        self.assertFalse(backup.maintenance.active)

    def test_restore_blocked_while_requests_in_flight(self):
        a = admin_client()
        name = self._snapshot()
        with backup.maintenance._cond:
            backup.maintenance._inflight += 5     # simulierte laufende Anfragen
        try:
            with mock.patch.object(backup._Maintenance, 'window',
                                   lambda self, drain_timeout=20: backup._Maintenance._Window(self, 0.2)):
                r = a.post('/api/admin/restore', json={'name': name})
        finally:
            with backup.maintenance._cond:
                backup.maintenance._inflight -= 5
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()['code'], 'maintenance_busy')
        self.assertFalse(backup.maintenance.active)


class LostUpdate(unittest.TestCase):
    def test_stale_write_is_rejected_and_nothing_overwritten(self):
        c = admin_client()
        t = make_task(c, title='Original')
        base = t['updated_at']
        # A ändert den Titel
        r = c.put(f"/api/tasks/{t['id']}", json={'title': 'Von A', 'base_updated_at': base})
        self.assertEqual(r.status_code, 200)
        # B (alter Stand) ändert die Beschreibung und schickt den alten Titel mit
        r = c.put(f"/api/tasks/{t['id']}", json={'title': 'Original', 'description': 'Von B',
                                                  'base_updated_at': base})
        self.assertEqual(r.status_code, 409)
        body = r.get_json()
        self.assertEqual(body['code'], 'stale')
        self.assertTrue(body['current_updated_at'])
        now = db.get_task(t['id'])
        self.assertEqual((now['title'], now['description']), ('Von A', ''))

    def test_retry_with_current_version_succeeds(self):
        c = admin_client()
        t = make_task(c)
        c.put(f"/api/tasks/{t['id']}", json={'title': 'neu'})
        cur = db.get_task(t['id'])['updated_at']
        r = c.put(f"/api/tasks/{t['id']}", json={'title': 'noch neuer', 'base_updated_at': cur})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('base_updated_at', r.get_json().get('ignored_fields', []))

    def test_clients_without_base_write_as_before(self):
        c = admin_client()
        t = make_task(c)
        c.put(f"/api/tasks/{t['id']}", json={'title': 'eins'})
        self.assertEqual(c.put(f"/api/tasks/{t['id']}", json={'title': 'zwei'}).status_code, 200)

    def test_non_string_base_is_rejected(self):
        c = admin_client()
        t = make_task(c)
        r = c.put(f"/api/tasks/{t['id']}", json={'title': 'x', 'base_updated_at': {'a': 1}})
        self.assertEqual(r.status_code, 400)


if __name__ == '__main__':
    unittest.main()
