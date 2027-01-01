# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Profilfotos (Upload, Freigabe, Auslieferung, Admin-Entfernen) und
„eigene Fähigkeiten ergänzen" (nur anhängen)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR, muss zuerst kommen)

import base64
import unittest

import db

JPEG = b'\xff\xd8\xff\xe0' + b'\x00' * 64
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


def _url(raw, mime='image/jpeg'):
    return f'data:{mime};base64,' + base64.b64encode(raw).decode()


class AvatarTest(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        self.emp = _helpers.make_employee(name='Anna Berger', skills='SQL Server, DMS')
        self.anna = _helpers.make_user(employee_role=self.emp)
        self.bob = _helpers.make_user()
        self.boss = _helpers.make_user(is_admin=True)

    def _client(self, user):
        return _helpers.client_for(user)

    def test_upload_validation(self):
        c = self._client(self.anna)
        self.assertEqual(c.put('/api/me/avatar', json={'image': 'data:image/gif;base64,AAAA'}).status_code, 400)
        self.assertEqual(c.put('/api/me/avatar', json={'image': _url(b'not an image')}).status_code, 400)
        self.assertEqual(c.put('/api/me/avatar', json={'image': _url(JPEG + b'\x00' * 200000)}).status_code, 400)
        self.assertEqual(c.put('/api/me/avatar', json={'public': True}).status_code, 400)
        r = c.put('/api/me/avatar', json={'image': _url(PNG, 'image/png')})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()['avatar_url'])
        self.assertFalse(r.get_json()['avatar_public'])
        self.assertEqual(c.get('/api/me').get_json()['avatar_url'], r.get_json()['avatar_url'])

    def test_private_until_shared(self):
        a, b = self._client(self.anna), self._client(self.bob)
        url = a.put('/api/me/avatar', json={'image': _url(JPEG)}).get_json()['avatar_url']
        own = a.get(url)
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.mimetype, 'image/jpeg')
        self.assertEqual(own.data, JPEG)
        self.assertEqual(own.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b.get(url).status_code, 404)
        self.assertEqual(self._client(self.boss).get(url).status_code, 200)
        self.assertNotIn('avatar_url', b.get('/api/employees').get_json()[self.emp])

        self.assertTrue(a.put('/api/me/avatar', json={'public': True}).get_json()['avatar_public'])
        self.assertEqual(b.get(url).status_code, 200)
        self.assertEqual(b.get('/api/employees').get_json()[self.emp]['avatar_url'], url)

        # neues Bild behält die Freigabe, bekommt aber eine neue Version
        url2 = a.put('/api/me/avatar', json={'image': _url(PNG, 'image/png')}).get_json()
        self.assertTrue(url2['avatar_public'])
        self.assertNotEqual(url2['avatar_url'], url)

        # Entfernen setzt die Freigabe zurück
        self.assertEqual(a.delete('/api/me/avatar').get_json(), {'avatar_url': '', 'avatar_public': False})
        self.assertEqual(b.get(url).status_code, 404)
        a.put('/api/me/avatar', json={'image': _url(JPEG)})
        self.assertFalse(a.get('/api/me').get_json()['avatar_public'])

    def test_read_only_may_upload(self):
        db.update_user(self.bob['id'], {'read_only': 1})
        r = self._client(self.bob).put('/api/me/avatar', json={'image': _url(JPEG)})
        self.assertEqual(r.status_code, 200)

    def test_admin_remove_and_user_delete(self):
        a = self._client(self.anna)
        a.put('/api/me/avatar', json={'image': _url(JPEG)})
        self.assertEqual(self._client(self.bob).delete(f'/api/admin/users/{self.anna["id"]}/avatar').status_code, 403)
        boss = self._client(self.boss)
        users = {u['id']: u for u in boss.get('/api/admin/users').get_json()}
        self.assertTrue(users[self.anna['id']]['has_avatar'])
        self.assertFalse(users[self.bob['id']]['has_avatar'])
        self.assertEqual(boss.delete(f'/api/admin/users/{self.anna["id"]}/avatar').status_code, 200)
        self.assertIsNone(db.avatar_meta(self.anna['id']))
        a.put('/api/me/avatar', json={'image': _url(JPEG)})
        db.delete_user(self.anna['id'])
        self.assertIsNone(db.avatar_meta(self.anna['id']))

    # ── Eigene Fähigkeiten ────────────────────────────────────────────────
    def test_skills_append_only(self):
        a = self._client(self.anna)
        r = a.post('/api/me/skills', json={'skills': 'Power BI,  sql server ,\nCrystal Reports, Power BI'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['added'], ['Power BI', 'Crystal Reports'])
        self.assertEqual(db.get_employees()[self.emp]['skills'],
                         'SQL Server, DMS, Power BI, Crystal Reports')
        self.assertEqual(db.get_employees()[self.emp]['name'], 'Anna Berger')
        # nichts Neues → unverändert
        self.assertEqual(a.post('/api/me/skills', json={'skills': 'dms'}).get_json()['added'], [])
        self.assertEqual(db.get_employees()[self.emp]['skills'],
                         'SQL Server, DMS, Power BI, Crystal Reports')

    def test_skills_empty_profile(self):
        db.update_employee(self.emp, {'skills': ''})
        self._client(self.anna).post('/api/me/skills', json={'skills': 'ELO'})
        self.assertEqual(db.get_employees()[self.emp]['skills'], 'ELO')

    def test_skills_limits_and_rights(self):
        a = self._client(self.anna)
        self.assertEqual(a.post('/api/me/skills', json={'skills': 'x' * 61}).status_code, 400)
        many = ', '.join(f'skill{i}' for i in range(11))
        self.assertEqual(a.post('/api/me/skills', json={'skills': many}).status_code, 400)
        self.assertEqual(db.get_employees()[self.emp]['skills'], 'SQL Server, DMS')
        # ohne Mitarbeiter-Verknüpfung
        self.assertEqual(self._client(self.bob).post('/api/me/skills', json={'skills': 'A'}).status_code, 400)
        # „Nur lesen" ändert keine Stammdaten
        db.update_user(self.anna['id'], {'read_only': 1})
        self.assertEqual(self._client(self.anna).post('/api/me/skills', json={'skills': 'A'}).status_code, 403)


if __name__ == '__main__':
    unittest.main()
