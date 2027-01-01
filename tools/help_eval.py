#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Suchqualität des Hilfe-Bots messen — je Sprache gleich (DE und EN).

Liest den Prüfsatz tests/help_eval.json (Frage DE + EN, erwartete Abschnitte als Kontext-Keys
oder 'doc:<name>') und zählt je Sprache, wie oft ein erwarteter Abschnitt auf Platz 1 bzw. unter
den ersten 3 Treffern landet. Ausreißer werden mit den tatsächlichen Treffern gelistet.

Aufruf:  python3 tools/help_eval.py [--lang de|en] [-v]
Exit-Code 0 immer (Auskunftswerkzeug); die Schwellen erzwingt tests/test_help_eval.py.
Nutzer: Skill `hilfe` (nach jeder Hilfe-Änderung), docs/dev/help.md.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DATA_DIR', tempfile.mkdtemp())   # nie gegen die echte Dev-DB

import helpkb  # noqa: E402

SET = ROOT / 'tests' / 'help_eval.json'
LANGS = ('de', 'en')


def load_set():
    return json.loads(SET.read_text(encoding='utf-8'))['questions']


def hit_ok(hit, expect):
    for e in expect:
        if e.startswith('doc:'):
            if hit['doc'] == e[4:]:
                return True
        elif hit['key'] == e or hit['key'].startswith(e + '.'):
            return True
    return False


def evaluate(lang, questions=None):
    """Return {'n', 'top1', 'top3', 'misses': [(frage, rang, [top3 Überschriften])]}."""
    questions = questions if questions is not None else load_set()
    res = {'n': 0, 'top1': 0, 'top3': 0, 'misses': []}
    for q in questions:
        text = q.get(lang)
        if not text:
            continue
        hits = helpkb.search(text, q.get('context', ''), lang, is_admin=bool(q.get('admin')))
        rank = next((i + 1 for i, h in enumerate(hits) if hit_ok(h, q['expect'])), None)
        res['n'] += 1
        res['top1'] += rank == 1
        res['top3'] += bool(rank and rank <= 3)
        if rank != 1:
            res['misses'].append((text, rank, [f"{h['heading'][:40]} [{h['key'] or h['doc']}]" for h in hits[:3]]))
    return res


def main():
    langs = [sys.argv[sys.argv.index('--lang') + 1]] if '--lang' in sys.argv else LANGS
    verbose = '-v' in sys.argv
    for lang in langs:
        r = evaluate(lang)
        print(f"{lang.upper()}: Platz 1 {r['top1']}/{r['n']} ({100 * r['top1'] // max(1, r['n'])} %) · "
              f"Top 3 {r['top3']}/{r['n']} ({100 * r['top3'] // max(1, r['n'])} %)")
        for text, rank, top in r['misses']:
            if verbose or not rank or rank > 3:
                print(f"   {'✗' if not rank or rank > 3 else '~'} Rang {rank}: {text}  →  {' | '.join(top)}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
