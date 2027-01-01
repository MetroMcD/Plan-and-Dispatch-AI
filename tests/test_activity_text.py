# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aktivitätsprotokoll auf Englisch (static/activitytext.js) und Zahlen in der Sprache des Benutzers.

Der Server schreibt deutsch, übersetzt wird beim Anzeigen. Der Abdeckungstest liest jeden
Protokolltext aus dem Quelltext und meldet, wenn dafür keine Regel existiert."""
import ast
import itertools
import json
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ('db.py', 'routes.py', 'ingest.py', 'mcp.py', 'orders.py', 'outlook.py', 'series.py', 'agents.py')
# Funktion → Position des Protokolltexts
CALLS = {'log_activity': 2, '_log_task_created': 2, '_budget_event': 5}


def _variants(node):
    """Alle Texte, die ein Ausdruck ergeben kann; Platzhalter werden zu „7“. None = kein fester Text."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return [''.join(v.value if isinstance(v, ast.Constant) else '7' for v in node.values)]
    if isinstance(node, ast.IfExp):
        return (_variants(node.body) or ['7']) + (_variants(node.orelse) or ['7'])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _variants(node.left) or ['7'], _variants(node.right) or ['7']
        return [x + y for x, y in itertools.product(a, b)]
    return None


def _logged_texts():
    for name in FILES:
        for n in ast.walk(ast.parse((ROOT / name).read_text(encoding='utf-8'))):
            if isinstance(n, ast.Call):
                pos = CALLS.get(getattr(n.func, 'attr', getattr(n.func, 'id', '')))
                if pos is not None and len(n.args) > pos:
                    yield from ((f'{name}:{n.lineno}', t) for t in _variants(n.args[pos]) or [])
            # dispatch_note landet über eine Variable im Protokoll
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant)
                                                 and t.slice.value == 'dispatch_note' for t in n.targets):
                yield from ((f'{name}:{n.lineno}', t) for t in _variants(n.value) or [])


def _run(expr, lang='en'):
    def fn(name):
        src = (ROOT / 'static/core.js').read_text(encoding='utf-8')
        i = src.index(f'function {name}(')
        return src[i:src.index('\n}\n', i) + 3]
    code = ((ROOT / 'static/i18n.js').read_text(encoding='utf-8')
            + (ROOT / 'static/activitytext.js').read_text(encoding='utf-8')
            + ''.join(fn(n) for n in ('fmtNum', 'fmtEstimate', 'fmtHours'))
            + f'\nLANG = {json.dumps(lang)};\nconsole.log(JSON.stringify({expr}));')
    return json.loads(subprocess.run(['node', '-'], input=code, capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(shutil.which('node'), 'node fehlt')
class ActivityText(unittest.TestCase):
    CASES = {
        'Status → Erledigt': 'Status → Done',
        'Status → Zurückgestellt (Projekt pausiert)': 'Status → On hold (project paused)',
        'Priorität → Kritisch': 'Priority → Critical',
        'Warte auf Kunde → ja': 'Waiting for customer → yes',
        'Aufwand → 2,5 h': 'Effort → 2.5 h',
        'Fällig bis → 2026-11-13': 'Due by → 2026-11-13',
        'Fällig bis → 2026-11-13 (mit Vorgänger verschoben: Plan (alt))':
            'Due by → 2026-11-13 (moved with its predecessor: Plan (alt))',
        'Meilenstein → Test (Phase 2)': 'Milestone → Test (Phase 2)',
        'Aufgabe erstellt (Excel-Import: a.csv)': 'Task created (Excel import: a.csv)',
        'Zeit erfasst: 1,25 h Abrechenbar': 'Time recorded: 1.25 h Billable',
        'Budget überschritten (12,5 h von 10 h) — Begründung: 2,5 h Mehraufwand':
            'Budget exceeded (12.5 h of 10 h) — reason: 2,5 h Mehraufwand',
        'Vorschlag: Eva und Max bis 2026-12-31 ausgelastet → manuell planen':
            'Proposal: Eva and Max fully booked until 2026-12-31 → plan manually',
        'Manuell zu planen: Konfidenz 50% unter Schwelle 70%':
            'To be planned manually: confidence 50% below threshold 70%',
        'Wiederkehrend → wöchentlich montags, 1,5 h je Termin, 10 Termine, Budget läuft mit':
            'Recurring → weekly on Mondays, 1.5 h per date, 10 dates, running budget',
        'Kunde aus Absenderdomain a.de (Namensabgleich) → A': 'Customer from sender domain a.de (name matching) → A',
        'Status → In Bearbeitung (Projekt aktiv)': 'Status → In progress (project active)',
        'Eva im Planungszeitraum (14 Tage) ausgelastet → manuell planen':
            'Eva fully booked in the planning period (14 days) → plan manually',
        'Top-Treffer Eva ist bis 2026-12-31 ausgelastet → zweite Wahl Max':
            'Best match Eva is fully booked until 2026-12-31 → second choice Max',
        'Freier Text → bleibt': 'Freier Text → bleibt',
    }

    def test_translation(self):
        got = _run(f'{json.dumps(list(self.CASES))}.map(tAction)')
        self.assertEqual(dict(zip(self.CASES, got)), self.CASES)

    def test_german_unchanged(self):
        texts = list(self.CASES)
        self.assertEqual(_run(f'{json.dumps(texts)}.map(tAction)', 'de'), texts)

    def test_every_logged_text_has_a_rule(self):
        rows = [(w, t) for w, t in _logged_texts() if t.replace('7', '').strip(' →()-·:')]
        self.assertGreater(len(rows), 60)
        got = _run(f'{json.dumps([t for _, t in rows])}.map(tAction)')
        # In beiden Sprachen gleich bzw. fester Text steckt in einer Variablen — dafür stehen Beispiele in CASES
        same = {'Status → 7', 'Status → 7 (Projekt 7)', '7 → 7 (mit Vorgänger verschoben: 7)', 'Wiederkehrend → 7',
                '7 7 ausgelastet → manuell planen', '7 und 7 7 ausgelastet → manuell planen',
                'Top-Treffer 7 ist 7 ausgelastet → zweite Wahl 7'}
        missing = [f'{w}: {t}' for (w, t), g in zip(rows, got) if g == t and t not in same]
        self.assertEqual(missing, [], 'Regel in static/activitytext.js fehlt')

    def test_numbers(self):
        expr = '[fmtHours(6.44), fmtHours(18), fmtEstimate(1234.5), fmtNum(-2.5, 2, 2), fmtHours("x")]'
        self.assertEqual(_run(expr), ['6.4', '18', '1234.50 h', '-2.50', '0'])
        self.assertEqual(_run(expr, 'de'), ['6,4', '18', '1234,50 h', '-2,50', '0'])

    def test_no_fixed_decimal_comma(self):
        for p in (ROOT / 'static').glob('*.js'):
            code = '\n'.join(z for z in p.read_text(encoding='utf-8').split('\n') if 'nie .replace' not in z)
            self.assertNotIn(".replace('.', ',')", code, f'{p.name}: fmtNum/fmtHours nutzen')


if __name__ == '__main__':
    unittest.main()
