#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Suchqualität des Hilfe-Bots in DE und EN (Prüfsatz tests/help_eval.json, tools/help_eval.py).

Schwellen je Sprache: Top 3 ≥ 90 %, Platz 1 ≥ 75 %; EN darf bei Top 3 höchstens 2 Fragen hinter DE
liegen. Fällt der Test, hat eine Handbuch- oder Such-Änderung Fragen „verloren" — mit
`python3 tools/help_eval.py -v` die Ausreißer ansehen (Skill hilfe).
"""
import json
import unittest

from tests import _helpers  # noqa: F401  (DATA_DIR vor allen Importen)
from tools import help_eval

TOP3_MIN = 0.90
TOP1_MIN = 0.75
LANG_GAP = 2


class HelpEval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = {lang: help_eval.evaluate(lang) for lang in help_eval.LANGS}

    def _detail(self, lang):
        return '\n'.join(f'  Rang {r}: {t} → {top}' for t, r, top in self.res[lang]['misses'])

    def test_set_is_bilingual_and_valid(self):
        qs = help_eval.load_set()
        self.assertGreaterEqual(len(qs), 40)
        for q in qs:
            self.assertTrue(q.get('de') and q.get('en') and q.get('expect'), json.dumps(q, ensure_ascii=False))

    def test_quality_per_language(self):
        for lang, r in self.res.items():
            with self.subTest(lang=lang):
                self.assertGreaterEqual(r['top3'] / r['n'], TOP3_MIN, f'{lang} Top 3 zu niedrig:\n' + self._detail(lang))
                self.assertGreaterEqual(r['top1'] / r['n'], TOP1_MIN, f'{lang} Platz 1 zu niedrig:\n' + self._detail(lang))

    def test_english_keeps_up_with_german(self):
        self.assertLessEqual(abs(self.res['de']['top3'] - self.res['en']['top3']), LANG_GAP,
                             'DE/EN driften auseinander:\nDE\n' + self._detail('de') + '\nEN\n' + self._detail('en'))


class ExampleQuestions(unittest.TestCase):
    """Die Beispielfragen im Hilfe-Panel (i18n helpbot.ex.<key>.<n>) führen in ihrer Sprache zu
    ihrem Kontext — sonst zeigt das Panel Fragen, die woanders landen."""
    def test_examples_hit_their_context(self):
        import re
        from pathlib import Path
        import helpkb
        src = (Path(help_eval.ROOT) / 'static' / 'i18n.js').read_text(encoding='utf-8')
        en_start = src.index("'helpbot.title':       'Help assistant'")
        de_start = src.index("'helpbot.title':       'Hilfe-Assistent'")
        bad, n = [], 0
        for lang, blk in (('en', src[en_start:de_start]), ('de', src[de_start:])):
            for m in re.finditer(r"'helpbot\.ex\.([a-z_]+)\.(\d)':\s*'([^']+)'", blk):
                key = m.group(1).replace('_', '.', 1) if m.group(1).count('_') else m.group(1)
                # Keys mit Unterstrich im letzten Teil (team_rights) zurückführen: gegen echte Keys prüfen
                cands = [k for k in helpkb.keys(lang) if k.replace('.', '_') == m.group(1)]
                key = cands[0] if cands else key
                hits = helpkb.search(m.group(3), key, lang)[:3]
                n += 1
                if not any(helpkb._context_match(h['key'], key) for h in hits):
                    bad.append(f'{lang} {key}: {m.group(3)} → {[h["key"] for h in hits]}')
        self.assertGreater(n, 150)
        self.assertFalse(bad, '\n'.join(bad))


if __name__ == '__main__':
    unittest.main()
