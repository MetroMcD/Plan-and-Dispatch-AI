# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Installationsdatei des Outlook-Add-ins: XML-Manifest je Installation."""
import unittest
from unittest import mock
from xml.etree import ElementTree

from tests import _helpers as h
from tests._helpers import admin_client, client_for, make_user

import db
import outlook

NS = {'o': 'http://schemas.microsoft.com/office/appforoffice/1.1'}
URL = '/api/admin/outlook-addin-package'


class OutlookManifest(unittest.TestCase):
    def setUp(self):
        h.get_app()
        alt = db.get_settings()
        self.addCleanup(db.set_settings, {k: alt.get(k, '') for k in ('outlook_public_url', 'outlook_manifest_rev')})
        db.set_settings({'outlook_public_url': '', 'outlook_manifest_rev': '0'})

    def test_download_needs_address_and_admin(self):
        self.assertEqual(admin_client().get(URL).status_code, 400)
        self.assertEqual(client_for(make_user()).get(URL).status_code, 403)

    def test_download_is_xml_for_this_installation(self):
        c = admin_client()
        c.put('/api/admin/outlook-settings', json={'outlook_public_url': 'https://board.example.org:8443'})
        r = c.get(URL)
        self.assertEqual((r.status_code, r.mimetype), (200, 'application/xml'))
        self.assertIn('.xml', r.headers['Content-Disposition'])
        self.assertNotIn(b'dispatcher.example.com', r.data)
        root = ElementTree.fromstring(r.data)
        version = c.get('/api/admin/outlook-settings').get_json()['manifest_version']
        self.assertEqual(root.find('o:Version', NS).text, version)
        self.assertEqual(root.find('o:AppDomains/o:AppDomain', NS).text, 'https://board.example.org:8443')

    def test_address_change_raises_version(self):
        c = admin_client()
        versions = []
        for host in ('a', 'b'):
            c.put('/api/admin/outlook-settings', json={'outlook_public_url': f'https://{host}.example.org'})
            versions.append(ElementTree.fromstring(c.get(URL).data).find('o:Version', NS).text)
        self.assertLess(*[tuple(map(int, v.split('.'))) for v in versions])

    def test_public_route_never_serves_template(self):
        c = h.get_app().test_client()
        self.assertEqual(c.get('/outlook-addin/manifest.xml').status_code, 404)
        self.assertEqual(c.get('/outlook-addin/manifest.json').status_code, 404)
        db.set_settings({'outlook_public_url': 'https://board.example.org'})
        r = c.get('/outlook-addin/manifest.xml')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b'dispatcher.example.com', r.data)

    def test_all_referenced_files_exist(self):
        base = 'https://board.example.org/outlook-addin/'
        text = outlook.addin_manifest('https://board.example.org').decode()
        files = {p.split('"')[0] for p in text.split(base)[1:]}
        self.assertIn('taskpane.html', files)
        for f in files:
            self.assertTrue((outlook.ADDIN_DIR / f).is_file(), f)

    def test_address_is_escaped(self):
        ElementTree.fromstring(outlook.addin_manifest('https://a&b"<x'))

    def test_unknown_placeholder_aborts(self):
        with mock.patch.object(outlook.Path, 'read_text',
                               return_value='<a><Version>0.0.0</Version>dispatcher.example.com</a>'), \
             mock.patch.object(outlook, 'addin_basisversion', return_value='1.0.0'), \
             self.assertRaises(ValueError):
            outlook.addin_manifest('https://board.example.org', 0)


if __name__ == '__main__':
    unittest.main()
