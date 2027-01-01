# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v2.207: Herkunftsprüfung schreibender Anfragen (CSRF) und HSTS."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import hashlib
import unittest

import db

URL = '/api/user-settings'
BODY = {'settings': {}}


class SameOrigin(unittest.TestCase):
    def setUp(self):
        self.c = h.admin_client()

    def _put(self, **headers):
        return self.c.put(URL, json=BODY, headers=headers)

    def assertCrossOrigin(self, r):
        self.assertEqual(r.status_code, 403)
        self.assertEqual((r.get_json() or {}).get('code'), 'cross_origin')

    def test_foreign_origin_rejected(self):
        self.assertCrossOrigin(self._put(Origin='https://evil.example.com'))
        self.assertCrossOrigin(self._put(Origin='null'))

    def test_sec_fetch_site_cross_or_same_site_rejected(self):
        self.assertCrossOrigin(self._put(**{'Sec-Fetch-Site': 'cross-site'}))
        # Nachbar-Subdomain: SameSite=Lax schickt das Cookie mit — genau der Fall
        self.assertCrossOrigin(self._put(**{'Sec-Fetch-Site': 'same-site',
                                            'Origin': 'https://other.localhost'}))

    def test_same_origin_and_headerless_pass(self):
        self.assertEqual(self._put(Origin='http://localhost', **{'Sec-Fetch-Site': 'same-origin'}).status_code, 200)
        self.assertEqual(self._put().status_code, 200)   # native App / curl

    def test_get_not_affected(self):
        r = self.c.get(URL, headers={'Origin': 'https://evil.example.com', 'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(r.status_code, 200)

    def test_login_post_checked(self):
        r = h.get_app().test_client().post('/api/login', json={'username': 'x', 'password': 'y'},
                                           headers={'Origin': 'https://evil.example.com'})
        self.assertCrossOrigin(r)

    def test_token_paths_exempt(self):
        key = 'origin-test-key'
        kid = db.create_api_key('origin', hashlib.sha256(key.encode()).hexdigest(), key[:6])
        try:
            c = h.get_app().test_client()
            for path in ('/api/ingest/tickets', '/mcp'):
                r = c.post(path, json={}, headers={'X-API-Key': key, 'Origin': 'https://evil.example.com',
                                                   'Sec-Fetch-Site': 'cross-site'})
                self.assertNotEqual((r.get_json(silent=True) or {}).get('code'), 'cross_origin', path)
        finally:
            db.delete_api_key(kid['id'])


class Hsts(unittest.TestCase):
    def test_hsts_only_with_secure_switch(self):
        app = h.get_app()
        c = app.test_client()
        self.assertNotIn('Strict-Transport-Security', c.get('/login').headers)
        old = app.config.get('SESSION_COOKIE_SECURE')
        app.config['SESSION_COOKIE_SECURE'] = True
        try:
            v = c.get('/login').headers.get('Strict-Transport-Security', '')
        finally:
            app.config['SESSION_COOKIE_SECURE'] = old
        self.assertEqual(v, 'max-age=31536000')


if __name__ == '__main__':
    unittest.main()
