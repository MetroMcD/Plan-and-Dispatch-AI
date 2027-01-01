#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konsistenz-Check: Ingest-Schnittstelle ↔ API_INGEST.md ↔ tasks-Schema.

Stellt sicher, dass neue Felder der Aufgabenmaske nicht stillschweigend an der
Integration (und damit an der API-Doku im Admin-Bereich) vorbeigehen:

  1. Jedes Feld aus ingest.INGEST_FIELDS und ingest.STATUS_FIELDS muss wörtlich
     in API_INGEST.md vorkommen (Feldtabellen/Beispiele).
  1b. Dasselbe für CUSTOMER_FIELDS/ADDRESS_FIELDS/CONTACT_FIELDS (Stammdaten-Push).
  2. Jede Spalte der tasks-Tabelle muss entweder über INGEST_FIELDS angenommen
     oder in INGEST_EXCLUDED bewusst ausgeschlossen sein.

Aufruf (aus dem Projektverzeichnis):  python3 tools/check_api_doc.py
Exit-Code 0 = konsistent, 1 = Verstoß (Meldung nennt das Feld).
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# DB-Zugriff nur fürs Schema — in ein Wegwerf-Verzeichnis, nie in echte Daten
os.environ.setdefault('DATA_DIR', tempfile.mkdtemp(prefix='check_api_doc_'))

import db      # noqa: E402
import ingest  # noqa: E402


def main():
    errors = []
    docs = {}
    for fname in ('API_INGEST.md', 'API_INGEST.en.md'):          # deutsche UND englische Fassung
        p = ROOT / fname
        if not p.exists():
            print(f'FEHLER: {fname} nicht gefunden.')
            return 1
        docs[fname] = p.read_text(encoding='utf-8')

    # 1) Vertragsfelder müssen in beiden Fassungen dokumentiert sein
    for name, fields in (('INGEST_FIELDS', ingest.INGEST_FIELDS),
                         ('STATUS_FIELDS', ingest.STATUS_FIELDS),
                         ('CUSTOMER_FIELDS', ingest.CUSTOMER_FIELDS),
                         ('ADDRESS_FIELDS', ingest.ADDRESS_FIELDS),
                         ('CONTACT_FIELDS', ingest.CONTACT_FIELDS)):
        for f in fields:
            for fname, doc in docs.items():
                if f not in doc:
                    errors.append(f'{name}: Feld "{f}" fehlt in {fname}')

    # 2) Jede tasks-Spalte muss angenommen ODER bewusst ausgeschlossen sein
    try:
        db.init_db()
    except AttributeError:
        # Apples LibreSSL-Python hat kein hashlib.scrypt → Admin-Bootstrap
        # scheitert. Schema/Migration laufen davor — für den Check reicht das.
        pass
    accepted = set(ingest.INGEST_FIELDS) | set(ingest.INGEST_EXCLUDED)
    for col in db.task_columns():
        if col not in accepted:
            errors.append(
                f'tasks-Spalte "{col}" ist weder in ingest.INGEST_FIELDS (annehmen '
                f'+ in API_INGEST.md dokumentieren) noch in ingest.INGEST_EXCLUDED '
                f'(bewusst ausschließen) eingetragen')

    # Stammdaten-Felder müssen echte Spalten sein (Tippfehler-Schutz)
    for table, fields, skip in (
            ('customers', ingest.CUSTOMER_FIELDS, {'addresses'}),
            ('customer_addresses', ingest.ADDRESS_FIELDS, set()),
            ('contacts', ingest.CONTACT_FIELDS, {'customer_number', 'customer_external_id', 'address_external_id'})):
        with db.get_conn() as conn:
            tcols = {r[1] for r in conn.execute(f'PRAGMA table_info({table})').fetchall()}
        for f in fields:
            if f not in skip and f not in tcols:
                errors.append(f'{table}: Vertragsfeld "{f}" ist keine Spalte')

    # Gegenprobe: Ausschlüsse, die keine Spalte (mehr) sind → Tippfehler/Altlast
    cols = set(db.task_columns())
    for f in ingest.INGEST_EXCLUDED:
        if f not in cols:
            errors.append(f'INGEST_EXCLUDED enthält "{f}" — keine tasks-Spalte (Tippfehler?)')

    if errors:
        print('API-Doku-Check FEHLGESCHLAGEN:')
        for e in errors:
            print(f'  ✗ {e}')
        return 1
    print(f'API-Doku-Check OK — {len(ingest.INGEST_FIELDS)} Push-Felder, '
          f'{len(ingest.STATUS_FIELDS)} Status-Felder, '
          f'{len(ingest.CUSTOMER_FIELDS)}+{len(ingest.ADDRESS_FIELDS)}+{len(ingest.CONTACT_FIELDS)} Stammdaten-Felder, '
          f'{len(cols)} tasks-Spalten abgedeckt.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
