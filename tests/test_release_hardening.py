# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Härtung für das öffentliche Image: kein bekanntes Startpasswort, /healthz ohne
Versionsangabe nach außen."""
from tests import _helpers as h  # noqa: F401  (setzt DATA_DIR vor den Imports)

import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from werkzeug.security import check_password_hash

from tests._helpers import client_for, make_user

import db


def _users_conn():
    conn = sqlite3.connect(':memory:')
    conn.execute("CREATE TABLE users (id TEXT, username TEXT, password_hash TEXT, is_admin INTEGER, "
                 "created_at TEXT, must_change_password INTEGER DEFAULT 0)")
    conn.execute('CREATE TABLE user_settings (user_id TEXT, key TEXT, value TEXT)')
    return conn


class InitialAdminPassword(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()) / 'initial-admin-password.txt'
        self.patch_file = mock.patch.object(db, 'INITIAL_ADMIN_PASSWORD_FILE', self.tmp)
        self.patch_file.start()
        self.addCleanup(self.patch_file.stop)

    def _bootstrap(self, password):
        conn = _users_conn()
        with mock.patch.object(db, 'ADMIN_PASSWORD', password), mock.patch('builtins.print'):
            db._bootstrap_admin(conn)
        return conn.execute("SELECT password_hash, must_change_password FROM users").fetchone()

    def test_without_password_generates_random_one(self):
        for weak in ('', 'admin'):
            if self.tmp.exists():
                self.tmp.unlink()
            pw_hash, must_change = self._bootstrap(weak)
            self.assertEqual(must_change, 1)
            self.assertFalse(check_password_hash(pw_hash, 'admin'))
            generated = self.tmp.read_text(encoding='utf-8').strip()
            self.assertGreaterEqual(len(generated), 12)
            self.assertTrue(check_password_hash(pw_hash, generated))
            self.assertEqual(stat.S_IMODE(os.stat(self.tmp).st_mode), 0o600)

    def test_own_password_is_used_without_file(self):
        pw_hash, must_change = self._bootstrap('Eigenes-Passwort-7')
        self.assertEqual(must_change, 0)
        self.assertTrue(check_password_hash(pw_hash, 'Eigenes-Passwort-7'))
        self.assertFalse(self.tmp.exists())

    def test_password_change_removes_file(self):
        self.tmp.write_text('altes-startpasswort\n', encoding='utf-8')
        user = make_user(is_admin=True)
        c = client_for(user)
        r = c.post('/api/change-password', json={'old_password': user['password'],
                                                 'new_password': 'Neues-Passwort-42'})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertFalse(self.tmp.exists())


class HealthzVersion(unittest.TestCase):
    def _get(self, client=None, **environ):
        c = client or h.get_app().test_client()
        r = c.get('/healthz', environ_base=environ or None)
        self.assertEqual(r.status_code, 200)
        return r.get_json()

    def test_local_request_sees_version(self):
        self.assertIn('version', self._get(REMOTE_ADDR='127.0.0.1'))

    def test_external_request_hides_version(self):
        body = self._get(REMOTE_ADDR='203.0.113.7')
        self.assertEqual(body, {'status': 'ok'})

    def test_spoofed_forwarded_for_from_lan_hides_version(self):
        body = self._get(REMOTE_ADDR='192.168.1.10', HTTP_X_FORWARDED_FOR='127.0.0.1')
        self.assertNotIn('version', body)

    def test_logged_in_user_sees_version(self):
        c = client_for(make_user())
        self.assertIn('version', self._get(c, REMOTE_ADDR='203.0.113.7'))


if __name__ == '__main__':
    unittest.main()
