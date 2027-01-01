# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #3: keine Inline-Skripte und Inline-Handler — Voraussetzung der durchgesetzten CSP."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_INLINE_SCRIPT = re.compile(r'<script(?![^>]*\bsrc=)[^>]*>', re.I)


class NoInlineCode(unittest.TestCase):
    def _served_html(self):
        c = h.admin_client()
        pages = {'/': c, '/admin': c, '/help/': c, '/guide/?lang=de': c, '/guide/en/': c,
                 '/login': h.get_app().test_client()}
        for path, cl in pages.items():
            r = cl.get(path)
            self.assertEqual(r.status_code, 200, path)
            yield path, r.get_data(as_text=True)

    def test_served_pages_have_no_inline_script(self):
        for path, html in self._served_html():
            self.assertIsNone(_INLINE_SCRIPT.search(html), f'Inline-Skript in {path}')
            self.assertIsNone(re.search(r'(?<![\w-])on[a-z]+\s*=\s*["\']', html), f'on*= in {path}')

    def test_help_config_injected_as_file(self):
        html = dict(self._served_html())['/help/']
        self.assertIn('<script src="/pnd-cfg.js"></script>', html)
        r = h.get_app().test_client().get('/pnd-cfg.js')
        self.assertEqual(r.status_code, 200)
        self.assertIn('window.PND_CFG', r.get_data(as_text=True))
        self.assertIn('javascript', r.mimetype)

    @unittest.skipUnless(shutil.which('node'), 'node fehlt')
    def test_handler_check(self):
        r = subprocess.run(['node', str(ROOT / 'tools/check_handlers.mjs')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
