#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #2: das ERP-Beispielskript macht den sicheren Weg vor.

PowerShell läuft in der CI nicht; geprüft wird deshalb der Text: keine SQL-Abfrage setzt
Werte ein (nur @Parameter), es gibt kein Invoke-Sqlcmd mit Text-Interpolation mehr, der
Board-Status läuft über eine feste Zuordnung, und API_INGEST.md/.en.md zeigen dasselbe Muster.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'erp-sync' / 'ErpDispatchSync.ps1'
DOCS = [ROOT / 'API_INGEST.md', ROOT / 'API_INGEST.en.md']


def _powershell_blocks(md):
    return re.findall(r'```powershell\n(.*?)```', md, re.S)


def _here_strings(ps):
    """Inhalte aller @" … "@-Here-Strings (PowerShell: Abschluss am Zeilenanfang)."""
    return re.findall(r'@"\n(.*?)\n"@', ps, re.S)


def _sql_strings(ps):
    return [h for h in _here_strings(ps) if re.search(r'\b(SELECT|UPDATE|INSERT|DELETE)\b', h)]


class ErpExample(unittest.TestCase):
    def _check(self, ps, where):
        self.assertNotIn('Invoke-Sqlcmd', ps, where)
        sqls = _sql_strings(ps)
        self.assertEqual(len(sqls), 2, f'{where}: Lesen (A) und Zurückschreiben (B) erwartet')
        for q in sqls:
            # In einem expandierenden Here-String würde jedes $… eingesetzt — verboten.
            self.assertNotIn('$', q, f'{where}: Wert im SQL-Text:\n{q}')
            self.assertRegex(q, r'@[a-z]+', where)
        self.assertIn('Parameters.AddWithValue', ps, where)
        self.assertIn('$StatusMap["$($c.board_status)"]', ps, where)
        self.assertRegex(ps, r'if \(-not \$status\) \{', where)

    def test_script(self):
        self._check(SCRIPT.read_text(encoding='utf-8'), str(SCRIPT))

    def test_docs_show_same_pattern(self):
        script = SCRIPT.read_text(encoding='utf-8')
        script_sql = [re.sub(r'--[^\n]*', '', q) for q in _sql_strings(script)]
        for doc in DOCS:
            block = next(b for b in _powershell_blocks(doc.read_text(encoding='utf-8'))
                         if 'Invoke-ErpSql' in b or 'Invoke-Sqlcmd' in b)
            self._check(block, str(doc))
            # Gleiche Abfragen wie im Skript (Kommentare sind übersetzt, daher ausgenommen)
            self.assertEqual([re.sub(r'--[^\n]*', '', q) for q in _sql_strings(block)], script_sql, str(doc))


if __name__ == '__main__':
    unittest.main()
