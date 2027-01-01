# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rechtstexte: ausgeliefert, vollständig, und fremde Bestandteile lückenlos aufgeführt."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import hashlib
import re
import unittest
from pathlib import Path

import auth
from tests._helpers import admin_client, client_for, make_user

ROOT = Path(__file__).resolve().parent.parent


class Legal(unittest.TestCase):
    def test_documents_are_served_and_in_image(self):
        c = admin_client()
        docker, ignore = (ROOT / 'Dockerfile').read_text(), (ROOT / '.dockerignore').read_text()
        for doc, name in [*auth.LEGAL_DOCS.items(), *auth.LEGAL_DOCS_DE.items()]:
            with self.subTest(doc=doc):
                r = c.get(f'/api/legal/{doc}').get_json()
                self.assertTrue(r['markdown'].startswith('# ') if name.endswith('.md') else r['text'])
                self.assertIn(name, docker)
                if name.endswith('.md'):   # .dockerignore schließt nur Markdown aus
                    self.assertIn('!' + name, ignore)

    def test_german_and_english_match(self):
        """Gleiche Abschnitte, Listen und Absätze; die Sprache wählt der Aufruf."""
        c = admin_client()
        en, de = (c.get(f'/api/legal/terms?lang={x}').get_json() for x in ('en', 'de'))
        self.assertEqual((en['other_lang'], de['other_lang']), ('de', 'en'))
        self.assertNotEqual(en['markdown'], de['markdown'])
        shape = [[re.match(r'(#+ [\d.]*|- |)', ln)[0] for ln in t['markdown'].splitlines() if ln.strip()]
                 for t in (en, de)]
        self.assertEqual(*[[x for x in s if x] for s in shape])

    def test_license_text_is_official(self):
        """AGPL-Text unverändert (Prüfsumme von gnu.org/licenses/agpl-3.0.txt)."""
        self.assertEqual(hashlib.sha256((ROOT / 'LICENSE').read_bytes()).hexdigest(),
                         '0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0')

    def test_source_link_for_every_user(self):
        me = client_for(make_user()).get('/api/me').get_json()
        self.assertTrue(me['source_url'].startswith('https://'))

    def test_own_sources_have_header(self):
        files = [*ROOT.glob('*.py'), *ROOT.glob('tests/*.py'), *ROOT.glob('tools/*.*'),
                 *ROOT.glob('static/*.js'), *ROOT.glob('static/*.css'), *ROOT.glob('pages/*.html')]
        missing = [str(f.relative_to(ROOT)) for f in files if f.suffix in ('.py', '.sh', '.mjs', '.js', '.css', '.html')
                   and 'SPDX-License-Identifier: AGPL-3.0-or-later' not in f.read_text(encoding='utf-8')[:400]]
        self.assertEqual(missing, [])

    def test_every_requirement_is_listed(self):
        listed = {m.lower().replace('_', '-') for m in
                  re.findall(r'^\| (\S+) \|', (ROOT / 'THIRD-PARTY-NOTICES.md').read_text(), re.M)}
        needed = {m.lower().replace('_', '-') for m in
                  re.findall(r'^([A-Za-z0-9_.-]+)==', (ROOT / 'requirements.txt').read_text(), re.M)}
        self.assertEqual(needed - listed, set(), 'in THIRD-PARTY-NOTICES.md nachtragen (Lizenz prüfen)')


if __name__ == '__main__':
    unittest.main()
