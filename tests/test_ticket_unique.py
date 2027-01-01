# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Issue #7: Ticketnummern aus Fremdsystemen sind in der Datenbank eindeutig.

Der Prozess-Lock in ingest.py schützt nur innerhalb eines Prozesses. Diese Tests
schalten ihn ab und simulieren den Wettlauf zweier Prozesse: beide prüfen, bevor einer
anlegt. Die Datenbank lässt nur eine Aufgabe zu, beide Aufrufe bekommen eine
eindeutige Antwort (created bzw. duplicates/updated).
"""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import contextlib
import sqlite3
import threading
import unittest
from unittest import mock

import db
import ingest
from tests._helpers import admin_client, uniq


def _num():
    import random
    return str(random.randint(10 ** 8, 10 ** 9 - 1))


def _count(ticket_id):
    with db.get_conn() as c:
        return c.execute('SELECT COUNT(*) FROM tasks WHERE ticket_id=? AND archived=0',
                         (ticket_id,)).fetchone()[0]


class TicketUnique(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.admin = admin_client()

    def test_index_exists(self):
        self.assertTrue(db.ticket_unique_enforced())

    def test_race_without_lock_creates_one_task(self):
        """Beide Importe sehen „noch nicht da“ (Wettlauf), der zweite scheitert an der DB."""
        raw = _num()
        tid = ingest.normalize_ticket_id(raw)
        real_find = ingest.find_task_for_ticket
        calls = {'n': 0}

        def blind_first(raw_id, created_via=''):
            # Die Prüfung vor dem Anlegen sieht nichts (der andere Prozess war schneller);
            # erst die Nachprüfung nach dem Konflikt sieht die Aufgabe.
            calls['n'] += 1
            return None if calls['n'] <= 2 else real_find(raw_id, created_via)

        with mock.patch.object(ingest, '_import_lock', contextlib.nullcontext()), \
                mock.patch.object(ingest, 'find_task_for_ticket', side_effect=blind_first):
            r1 = ingest.import_tickets([{'ticket_id': raw, 'title': uniq('A')}])
            r2 = ingest.import_tickets([{'ticket_id': raw, 'title': uniq('B')}])
        self.assertEqual(r1['created'], 1)
        self.assertEqual(r2['created'], 0)
        self.assertEqual(r2['duplicates'], [tid])
        self.assertEqual(_count(tid), 1)

    def test_race_upsert_updates_instead(self):
        raw = _num()
        tid = ingest.normalize_ticket_id(raw)
        ingest.import_tickets([{'ticket_id': raw, 'title': uniq('A')}])
        with mock.patch.object(ingest, '_import_lock', contextlib.nullcontext()), \
                mock.patch.object(ingest, 'find_task_for_ticket',
                                  side_effect=[None, ingest.find_task_for_ticket(raw, 'erp')]):
            r = ingest.import_tickets([{'ticket_id': raw, 'title': 'Neu betitelt'}],
                                      allow_updates=True)
        self.assertEqual((r['created'], r['updated']), (0, [tid]))
        self.assertEqual(_count(tid), 1)

    def test_parallel_threads_one_task(self):
        """Echte Parallelität ohne Lock: acht Threads, dieselbe Nummer → genau eine Aufgabe."""
        raw = _num()
        tid = ingest.normalize_ticket_id(raw)
        barrier = threading.Barrier(8)
        results, errors = [], []
        real_find = ingest.find_task_for_ticket

        def synced_find(raw_id, created_via=''):
            found = real_find(raw_id, created_via)
            if found is None:
                try:
                    barrier.wait(timeout=5)   # alle prüfen, bevor einer anlegt
                except threading.BrokenBarrierError:
                    pass
            return found

        def run():
            try:
                results.append(ingest.import_tickets([{'ticket_id': raw, 'title': uniq('P')}]))
            except Exception as e:  # noqa: BLE001 — jeder Fehler ist ein Testfehler
                errors.append(repr(e))

        with mock.patch.object(ingest, '_import_lock', contextlib.nullcontext()), \
                mock.patch.object(ingest, 'find_task_for_ticket', side_effect=synced_find):
            threads = [threading.Thread(target=run) for _ in range(8)]
            for th in threads:
                th.start()
            for th in threads:
                th.join(20)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 8)
        self.assertEqual(sum(r['created'] for r in results), 1)
        self.assertEqual(sum(len(r['duplicates']) for r in results), 7)
        self.assertEqual(_count(tid), 1)

    def test_db_rejects_second_external_task(self):
        tid = ingest.normalize_ticket_id(_num())
        db.create_task({'title': uniq('X'), 'ticket_id': tid, 'created_via': 'erp'})
        with self.assertRaises(sqlite3.IntegrityError):
            db.create_task({'title': uniq('Y'), 'ticket_id': tid, 'created_via': 'hubspot'})

    def test_manual_tasks_may_share_number(self):
        """Nur Aufgaben aus Fremdsystemen sind eindeutig — eine Handaufgabe zur selben
        Nummer (z. B. Nacharbeit zum Ticket) bleibt erlaubt."""
        tid = ingest.normalize_ticket_id(_num())
        db.create_task({'title': uniq('X'), 'ticket_id': tid, 'created_via': 'erp'})
        db.create_task({'title': uniq('Y'), 'ticket_id': tid, 'created_via': 'manuell'})
        self.assertEqual(_count(tid), 2)

    def test_archived_does_not_count(self):
        tid = ingest.normalize_ticket_id(_num())
        t = db.create_task({'title': uniq('X'), 'ticket_id': tid, 'created_via': 'erp'})
        db.update_task(t['id'], {'status': 'Erledigt', 'archived': 1})
        db.create_task({'title': uniq('Y'), 'ticket_id': tid, 'created_via': 'erp'})
        self.assertEqual(_count(tid), 1)

    def test_put_ticket_taken_is_409(self):
        a = ingest.normalize_ticket_id(_num())
        b = ingest.normalize_ticket_id(_num())
        db.create_task({'title': uniq('X'), 'ticket_id': a, 'created_via': 'erp'})
        tb = db.create_task({'title': uniq('Y'), 'ticket_id': b, 'created_via': 'erp'})
        r = self.admin.put(f"/api/tasks/{tb['id']}", json={'ticket_id': a})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json().get('code'), 'ticket_taken')
        self.assertEqual(db.get_task(tb['id'])['ticket_id'], b)

    def test_admin_reports_duplicates(self):
        r = self.admin.get('/api/admin/ingest-settings')
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body['ticket_duplicates'], [])
        self.assertTrue(body['ticket_unique'])


class LegacyDuplicates(unittest.TestCase):
    """Bestand mit Dubletten: nichts zusammenführen, Index bleibt aus, Hinweis erscheint."""

    def test_existing_duplicates_block_index_and_are_reported(self):
        conn = sqlite3.connect(':memory:')
        conn.execute("CREATE TABLE tasks (id TEXT, ticket_id TEXT DEFAULT '', "
                     "parent_task_id TEXT DEFAULT '', archived INTEGER DEFAULT 0, "
                     "created_via TEXT DEFAULT '')")
        conn.executemany('INSERT INTO tasks VALUES (?,?,?,?,?)', [
            ('1', '#ID.000.000.001#', '', 0, 'erp'),
            ('2', '#ID.000.000.001#', '', 0, 'erp'),
            ('3', '#ID.000.000.002#', '', 0, 'erp'),
        ])
        self.assertFalse(db._ensure_ticket_unique(conn))
        self.assertFalse(db.ticket_unique_enforced(conn))
        self.assertEqual(db.ticket_duplicates(conn), [{'ticket_id': '#ID.000.000.001#', 'count': 2}])
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0], 3)
        # Bereinigt (archiviert) → beim nächsten Start greift die Regel
        conn.execute("UPDATE tasks SET archived=1 WHERE id='2'")
        self.assertTrue(db._ensure_ticket_unique(conn))
        self.assertTrue(db.ticket_unique_enforced(conn))


if __name__ == '__main__':
    unittest.main()
