# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anleitung „So funktioniert's“: Auslieferung, Umleitung, Begrüßungszeile, Links, Export."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import db
import helpkb

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / 'docs' / 'site' / 'guide'


class Guide(unittest.TestCase):
    def test_languages_and_old_address(self):
        c = h.admin_client()
        self.assertIn('lang="de"', c.get('/guide/?lang=de').get_data(as_text=True))
        self.assertIn('lang="en"', c.get('/guide/en/').get_data(as_text=True))
        self.assertTrue(c.get('/guide/?lang=en').location.endswith('/guide/en/'))
        self.assertTrue(c.get('/onboarding/?lang=de').location.endswith('/guide/?lang=de'))
        self.assertTrue(c.get('/onboarding/?lang=en').location.endswith('/guide/en/'))
        self.assertEqual(c.get('/guide/guide.css').status_code, 200)
        self.assertNotEqual(h.get_app().test_client().get('/guide/?lang=de').status_code, 200)   # nur angemeldet

    def test_greeting_only_for_new_accounts_until_closed(self):
        c = h.admin_client()
        r = c.post('/api/admin/users', json={'username': h.uniq('neu'), 'password': h.PASSWORD})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(db.get_user_settings(r.get_json()['id'])['greetGuide'], '1')
        self.assertNotEqual(c.get('/api/user-settings').get_json().get('greetGuide'), '1')   # Bestand
        c.put('/api/user-settings', json={'greetGuide': '0'})
        self.assertEqual(c.get('/api/user-settings').get_json()['greetGuide'], '0')

    def test_handbook_links_hit_a_heading(self):
        for lang, page in (('de', GUIDE / 'index.html'), ('en', GUIDE / 'en' / 'index.html')):
            known = {f"{c['doc']}/{c['anchor']}" for c in helpkb.load()[lang]} | {'index'}
            html = page.read_text(encoding='utf-8')
            for ref in re.findall(r'help/\?lang=\w+#([^"]+)"', html):
                self.assertIn(ref, known, f'{lang}: {ref}')
            ids = set(re.findall(r' id="([^"]+)"', html))
            for ref in re.findall(r'href="#([^"]+)"', html):
                self.assertIn(ref, ids, f'{lang}: #{ref}')

    def test_handbook_points_to_existing_parts(self):
        ids = set(re.findall(r' id="([^"]+)"', (GUIDE / 'index.html').read_text(encoding='utf-8')))
        for p in (ROOT / 'docs' / 'site' / 'help').glob('*.md'):
            for ref in re.findall(r'guide\.html#([\w-]+)', p.read_text(encoding='utf-8')):
                self.assertIn(ref, ids, p.name)

    def test_assistant_knows_the_guide(self):
        s = helpkb._source(next(c for c in helpkb.load()['en'] if c['key'] == 'guide.zeit'))
        self.assertEqual(s['url'], '/guide/en/#zeit')
        menu = helpkb.section('de', 'user-handbuch', 'konto-menü')['md']
        self.assertIn('(help:guide/rundblick)', menu)
        self.assertNotIn('guide.html', menu)

    def test_export_for_the_website(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'anleitung'
            subprocess.run([sys.executable, str(ROOT / 'tools' / 'export_guide.py'), '--out', str(out)], check=True,
                           capture_output=True)
            for lang, page in (('de', out / 'index.html'), ('en', out / 'en' / 'index.html')):
                html = page.read_text(encoding='utf-8')
                self.assertIn('rel="canonical"', html)
                self.assertNotIn('../help', html)
                self.assertIn('website.css', html)
                for gone in ('ende', 'nach', 'einladen', 'mail'):     # nur für Anwender in der App
                    self.assertNotIn(f'id="{gone}"', html)
                ids = set(re.findall(r'\bid="([^"]+)"', html))
                for target in re.findall(r'href="#([^"]+)"', html):
                    self.assertIn(target, ids)
                for ref in re.findall(r'(?:src|href)="((?!https?:|#|/)[^"?#]+)', html):   # jede Datei liegt bei
                    self.assertTrue((page.parent / ref).exists(), f'{lang}: {ref}')
            self.assertNotIn('../guide', (out / 'handbuch' / 'viewer.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
