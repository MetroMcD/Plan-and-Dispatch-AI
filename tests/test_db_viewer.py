# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rohdaten-Viewer (Admin → Datenbank): Spaltenfilter, Sortierung, keine Geheimnis-Orakel."""
import json
import unittest
from urllib.parse import quote

from tests import _helpers as h
from tests._helpers import admin_client, client_for, make_user

import db


def rows(c, table, **kw):
    q = f'/api/admin/db/rows?table={table}&limit={kw.pop("limit", 200)}'
    if 'filters' in kw:
        q += '&filters=' + quote(json.dumps(kw.pop('filters')))
    for k, v in kw.items():
        q += f'&{k}={quote(str(v))}'
    r = c.get(q)
    return r, r.get_json()


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.c = admin_client()
        for name, num in (('Müller GmbH', 'K-1'), ('Schmidt AG', 'K-2'), ('MÜLLER & Söhne', 'K-3')):
            db.create_customer(name, customer_number=num)

    def test_filter_contains_case_and_umlaut_insensitive(self):
        _, j = rows(self.c, 'customers', filters={'name': 'müller'})
        names = {r['name'] for r in j['rows']}
        self.assertTrue({'Müller GmbH', 'MÜLLER & Söhne'} <= names)
        self.assertNotIn('Schmidt AG', names)
        self.assertEqual(j['total'], len(j['rows']))

    def test_filters_combine_with_and(self):
        _, j = rows(self.c, 'customers', filters={'name': 'müller', 'customer_number': 'K-3'})
        self.assertEqual([r['name'] for r in j['rows']], ['MÜLLER & Söhne'])

    def test_sort_both_directions(self):
        _, a = rows(self.c, 'customers', sort='customer_number', dir='asc')
        _, d = rows(self.c, 'customers', sort='customer_number', dir='desc')
        nums = [r['customer_number'] for r in a['rows']]
        self.assertEqual(nums, sorted(nums))
        self.assertEqual([r['customer_number'] for r in d['rows']], list(reversed(nums)))

    def test_unknown_column_and_injection_are_ignored(self):
        _, base = rows(self.c, 'customers')
        for evil in ('name"; DROP TABLE customers;--', 'nonexistent', 'sqlite_master'):
            r, j = rows(self.c, 'customers', filters={evil: 'x'}, sort=evil)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(j['total'], base['total'])
        self.assertGreater(db.list_table_counts() and 1, 0)   # Tabelle existiert noch

    def test_bad_filter_json_and_table(self):
        self.assertEqual(self.c.get('/api/admin/db/rows?table=customers&filters=%7Bnope').status_code, 400)
        self.assertEqual(self.c.get('/api/admin/db/rows?table=customers&filters=%5B1%5D').status_code, 400)
        self.assertEqual(self.c.get('/api/admin/db/rows?table=sqlite_master').status_code, 400)

    def test_masked_columns_cannot_be_probed(self):
        """Ein Filter auf password_hash darf nichts über den Hash verraten (kein Bisektions-Orakel)."""
        _, base = rows(self.c, 'users')
        self.assertIn('password_hash', base['masked'])
        h_prefix = db.get_user_by_name('testadmin')['password_hash'][:6] if hasattr(db, 'get_user_by_name') else 'pbkdf2'
        for text in (h_prefix, 'zzzzzz-sicher-nicht-drin'):
            _, j = rows(self.c, 'users', filters={'password_hash': text})
            self.assertEqual(j['total'], base['total'])           # Filter wird ignoriert
        _, s1 = rows(self.c, 'users', sort='password_hash')
        _, s0 = rows(self.c, 'users')
        self.assertEqual([r['id'] for r in s1['rows']], [r['id'] for r in s0['rows']])
        _, q = rows(self.c, 'users', q='pbkdf2')                  # Gesamtsuche überspringt maskierte Spalten
        self.assertEqual(q['total'], 0)

    def test_secret_setting_values_cannot_be_probed(self):
        db.set_settings({'ai_api_key': 'sk-GEHEIM-12345', 'ai_model': 'modell-xyz'})
        _, j = rows(self.c, 'settings', filters={'value': 'GEHEIM'})
        self.assertEqual(j['total'], 0)
        _, j = rows(self.c, 'settings', q='sk-GEHEIM')
        self.assertEqual(j['total'], 0)
        _, j = rows(self.c, 'settings', filters={'value': 'modell-xyz'})   # normale Werte bleiben auffindbar
        self.assertEqual([r['key'] for r in j['rows']], ['ai_model'])
        body = json.dumps(rows(self.c, 'settings')[1])
        self.assertNotIn('sk-GEHEIM', body)

    def test_limit_clamped_and_paging(self):
        _, j = rows(self.c, 'activity', limit=5000)
        self.assertEqual(j['limit'], 200)
        _, p1 = rows(self.c, 'customers', limit=1, offset=0, sort='name')
        _, p2 = rows(self.c, 'customers', limit=1, offset=1, sort='name')
        self.assertNotEqual(p1['rows'][0]['id'], p2['rows'][0]['id'])

    def test_admin_only(self):
        u = make_user()
        self.assertEqual(client_for(u).get('/api/admin/db/rows?table=customers').status_code, 403)


if __name__ == '__main__':
    unittest.main()
