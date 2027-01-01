#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Startet alle Tests (unittest). Aufruf: python3 tests/run_all.py [-v]

Läuft gegen eine Wegwerf-Datenbank (siehe tests/_helpers.py) — nie gegen echte Daten."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import tests._helpers  # noqa: E402,F401  (setzt DATA_DIR VOR allen anderen Imports)

if __name__ == '__main__':
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern='test_*.py',
                                                top_level_dir=str(HERE.parent))
    verbosity = 2 if '-v' in sys.argv else 1
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
