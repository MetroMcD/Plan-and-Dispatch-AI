# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #6: Admin → Datensicherung warnt, solange keine Kopie außer Haus besteht."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import unittest

import db
import offsite
from tests._helpers import admin_client


def _cfg(**kv):
    base = {k: '' for k in offsite.ALL_KEYS}
    base['offsite_verify_tls'] = '1'
    base.update(kv)
    db.set_settings(base)


class OffsiteHint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()

    def setUp(self):
        for k in db.get_api_keys('backup'):
            db.delete_api_key(k['id'], 'backup')
        _cfg()

    tearDown = setUp

    def _ok(self):
        r = self.admin.get('/api/admin/offsite')
        self.assertEqual(r.status_code, 200)
        return r.get_json()['offsite_ok']

    def test_nothing_set_up_warns(self):
        self.assertFalse(self._ok())

    def test_configured_but_disabled_still_warns(self):
        _cfg(offsite_enabled='0', offsite_type='webdav', offsite_url='https://nas.example/dav')
        self.assertFalse(self._ok())

    def test_active_external_storage_clears_hint(self):
        _cfg(offsite_enabled='1', offsite_type='webdav', offsite_url='https://nas.example/dav')
        self.assertTrue(self._ok())

    def test_fetch_key_clears_hint(self):
        r = self.admin.post('/api/admin/backup-keys', json={'name': 'Backup-NAS'})
        self.assertEqual(r.status_code, 201)
        self.assertTrue(self._ok())


if __name__ == '__main__':
    unittest.main()
