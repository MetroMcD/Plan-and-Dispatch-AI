#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regressionstests Welle 3 (Schnittstellen): Status-Cursor, Zeiterfassungs-Paginierung,
Ticketnummern >9 Stellen, Ingest-Race, HubSpot-Wasserzeichen/Teilfehler.

Aufruf:  python3 tests/test_ingest_welle3.py      (kein pytest nötig)
Läuft ausschließlich gegen ein Wegwerf-DATA_DIR.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['DATA_DIR'] = tempfile.mkdtemp(prefix='welle3_')
os.environ['SECRET_KEY'] = 'test'

# Apples LibreSSL-Python hat kein hashlib.scrypt → Admin-Bootstrap mit pbkdf2
import werkzeug.security as _ws  # noqa: E402
_orig_gen = _ws.generate_password_hash
_ws.generate_password_hash = lambda pw, method='pbkdf2:sha256', **kw: _orig_gen(pw, method='pbkdf2:sha256')

import db        # noqa: E402
import hubspot   # noqa: E402
import ingest    # noqa: E402
from app import create_app  # noqa: E402

db.init_db()
APP = create_app()
APP.config['TESTING'] = True
KEY = 'welle3-test-key'
db.create_api_key('test', hashlib.sha256(KEY.encode()).hexdigest(), KEY[:6])
db.set_settings({'ingest_enabled': '1', 'ingest_status_enabled': '1',
                 'ingest_updates_enabled': '1', 'ingest_auto_classify': '0',
                 'milestone_auto_assign': '0'})
H = {'X-API-Key': KEY}


def client():
    return APP.test_client()


def make_tasks(n, stamp, prefix=''):
    ids = []
    for i in range(n):
        t = db.create_task({'title': f't{i}', 'ticket_id': f'{prefix}{i + 1}', 'status': 'Neu',
                            'role': 'inbox', 'created_by': 'test', 'created_via': 'erp'})
        ids.append(t['id'])
    with db.get_conn() as conn:
        conn.executemany('UPDATE tasks SET updated_at=? WHERE id=?', [(stamp, i) for i in ids])
        conn.commit()
    return ids


class TicketNumbers(unittest.TestCase):
    def test_short_numbers_unchanged(self):
        n = ingest.normalize_ticket_id
        self.assertEqual(n('2079244'), '#ID.002.079.244#')
        self.assertEqual(n('#ID.002.079.244#'), '#ID.002.079.244#')
        self.assertEqual(n('SV-1001'), 'SV-1001')
        self.assertEqual(n('abc'), 'abc')
        self.assertEqual(n(''), '')

    def test_long_numbers_distinct_and_idempotent(self):
        n = ingest.normalize_ticket_id
        a, b = n('1000000001'), n('2000000001')
        self.assertNotEqual(a, b)
        self.assertEqual(a, '#ID.001.000.000.001#')
        for raw in ('1000000001', '123456789012', '19876543210987', '0000000001'):
            once = n(raw)
            self.assertEqual(n(once), once, raw)
        self.assertEqual(n('0000000001'), n('1'))
        self.assertEqual(n('0000000001'), '#ID.000.000.001#')

    def test_too_long_reported_as_error(self):
        res = ingest.import_tickets([{'ticket_id': '1' * 31, 'title': 'x'}])
        self.assertEqual(res['created'], 0)
        self.assertEqual(len(res['errors']), 1)
        self.assertIn('ungültig', res['errors'][0]['error'])

    def test_js_twin_matches(self):
        """core.js normalizeTicketId liefert dasselbe wie die Python-Fassung."""
        import shutil
        import subprocess
        if not shutil.which('node'):
            self.skipTest('node fehlt')
        src = (ROOT / 'static' / 'core.js').read_text(encoding='utf-8')
        a = src.index('function normalizeTicketId')
        b = src.index('\n}\n', a) + 3
        cases = ['2079244', '#ID.002.079.244#', '1000000001', '123456789012',
                 '0000000001', 'SV-1001', '#ID.001.000.000.001#', 'x']
        js = src[a:b] + f'\nfor (const c of {json.dumps(cases)}) console.log(normalizeTicketId(c));'
        out = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout.split('\n')
        for c, got in zip(cases, out):
            self.assertEqual(got, ingest.normalize_ticket_id(c), c)

    def test_long_ids_do_not_collide_on_import(self):
        res = ingest.import_tickets([{'ticket_id': '3000000001', 'title': 'a'},
                                     {'ticket_id': '4000000001', 'title': 'b'}])
        self.assertEqual(res['created'], 2)
        self.assertEqual(res['duplicates'], [])

    def test_legacy_truncated_ticket_found_only_for_same_source(self):
        with db.get_conn() as conn:
            conn.execute("DELETE FROM tasks")
            conn.commit()
        db.create_task({'title': 'alt', 'ticket_id': '#ID.123.456.789#', 'status': 'Neu',
                        'role': 'inbox', 'created_via': 'hubspot', 'created_by': 'HubSpot'})
        self.assertIsNotNone(ingest.find_task_for_ticket('99123456789', 'hubspot'))
        self.assertIsNone(ingest.find_task_for_ticket('99123456789', 'erp'))
        self.assertIsNone(ingest.find_task_for_ticket('99123456789', ''))
        # Dedupe-Weg: kein zweites Ticket für die bekannte HubSpot-ID
        res = ingest.import_tickets([{'ticket_id': '99123456789', 'title': 'x'}],
                                    source='HubSpot', created_via='hubspot')
        self.assertEqual(res['created'], 0)
        self.assertEqual(len(res['duplicates']), 1)


class StatusCursor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with db.get_conn() as conn:
            conn.execute('DELETE FROM tasks')
            conn.commit()
        cls.ids = make_tasks(501, '2026-10-01T10:00:00')

    def test_501_identical_timestamps_complete_and_overlap_free(self):
        c = client()
        seen, cursor, pages = [], '', 0
        while True:
            url = '/api/ingest/status' + (f'?cursor={cursor}' if cursor else '?since=2026-01-01T00:00:00')
            r = c.get(url, headers=H).get_json()
            seen += [x['ticket_id'] for x in r['changes']]
            pages += 1
            if r['next_cursor']:
                cursor = r['next_cursor']
            if not r['has_more']:
                break
            self.assertLess(pages, 5)
        self.assertEqual(pages, 2)
        self.assertEqual(len(seen), 501)
        self.assertEqual(len(set(seen)), 501)

    def test_empty_page_keeps_cursor(self):
        c = client()
        r1 = c.get('/api/ingest/status?limit=500&since=2026-01-01T00:00:00', headers=H).get_json()
        r2 = c.get('/api/ingest/status?cursor=' + r1['next_cursor'], headers=H).get_json()
        r3 = c.get('/api/ingest/status?cursor=' + r2['next_cursor'], headers=H).get_json()
        self.assertEqual(r3['changes'], [])
        self.assertFalse(r3['has_more'])
        self.assertEqual(r3['next_cursor'], r2['next_cursor'])

    def test_change_during_paging_is_not_lost(self):
        c = client()
        r1 = c.get('/api/ingest/status?since=2026-01-01T00:00:00', headers=H).get_json()
        late = db.create_task({'title': 'late', 'ticket_id': 'LATE-1', 'status': 'Neu',
                               'role': 'inbox', 'created_by': 't', 'created_via': 'erp'})
        r2 = c.get('/api/ingest/status?cursor=' + r1['next_cursor'], headers=H).get_json()
        self.assertIn('LATE-1', [x['ticket_id'] for x in r2['changes']])
        db.delete_task(late['id'])

    def test_bad_cursor_400(self):
        self.assertEqual(client().get('/api/ingest/status?cursor=nonsense', headers=H).status_code, 400)

    def test_legacy_since_still_works(self):
        r = client().get('/api/ingest/status?since=2026-10-01T10:00:00', headers=H).get_json()
        self.assertEqual(r['changes'], [])   # strikt größer
        self.assertIn('has_more', r)


class TimeEntryPaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = db.create_task({'title': 'zeit', 'ticket_id': 'Z-1', 'status': 'Neu', 'role': 'inbox',
                            'created_by': 't', 'created_via': 'erp'})
        rows = []
        for i in range(5001):
            rows.append((f'id{i:05d}', t['id'], 'u', 'u1', 'ma01', f'2026-09-{(i % 28) + 1:02d}',
                         '00:00', '', 0.25, 'Abrechenbar', '', '', '2026-09-30T10:00:00'))
        with db.get_conn() as conn:
            conn.executemany(
                "INSERT INTO time_entries (id, task_id, username, user_id, employee_role, entry_date, "
                "start_time, end_time, hours, activity_type, text, over_budget_reason, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            conn.commit()

    def test_5001_complete_via_cursor(self):
        c = client()
        ids, cursor = [], ''
        r = None
        for _ in range(4):
            url = '/api/ingest/time-entries?since=2026-09-01' + (f'&cursor={cursor}' if cursor else '')
            r = c.get(url, headers=H).get_json()
            ids += [e['id'] for e in r['entries']]
            self.assertEqual(r['total'], 5001)
            if not r['has_more']:
                break
            self.assertTrue(r['truncated'])
            cursor = r['next_cursor']
        self.assertFalse(r['has_more'])
        self.assertEqual(len(ids), 5001)
        self.assertEqual(len(set(ids)), 5001)

    def test_first_page_flags_truncation(self):
        r = client().get('/api/ingest/time-entries', headers=H).get_json()
        self.assertEqual(r['count'], 5000)
        self.assertTrue(r['has_more'] and r['truncated'])
        self.assertTrue(r['next_cursor'])

    def test_small_limit_and_bad_cursor(self):
        c = client()
        r = c.get('/api/ingest/time-entries?limit=10', headers=H).get_json()
        self.assertEqual(r['count'], 10)
        self.assertEqual(c.get('/api/ingest/time-entries?cursor=a|b', headers=H).status_code, 400)


class IngestRace(unittest.TestCase):
    def test_parallel_same_ticket_creates_one(self):
        results = []

        def go():
            results.append(ingest.import_tickets([{'ticket_id': '5550001', 'title': 'race'}]))
        threads = [threading.Thread(target=go) for _ in range(12)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sum(r['created'] for r in results), 1)
        self.assertEqual(sum(len(r['duplicates']) for r in results), 11)
        with db.get_conn() as conn:
            n = conn.execute("SELECT COUNT(*) FROM tasks WHERE ticket_id=?", ('#ID.005.550.001#',)).fetchone()[0]
        self.assertEqual(n, 1)


def _hs_ticket(i, created):
    return {'id': str(1000 + i), 'properties': {'subject': f's{i}', 'createdate': created,
                                                'hs_lastmodifieddate': created}}


class HubspotWatermark(unittest.TestCase):
    def setUp(self):
        db.set_settings({'hubspot_token': 'tok', 'hubspot_enabled': '1', 'hubspot_last_sync': '',
                         'hubspot_updates_enabled': '0', 'hubspot_customers_enabled': '0',
                         'hubspot_last_result': ''})
        self.p = [mock.patch.object(hubspot, '_get_owners', return_value={}),
                  mock.patch.object(hubspot, '_company_name', return_value='')]
        [p.start() for p in self.p]

    def tearDown(self):
        [p.stop() for p in self.p]

    def test_capped_run_keeps_rest_for_next_run(self):
        base = datetime.now(timezone.utc) - timedelta(hours=2)
        stamps = [(base + timedelta(minutes=i)).isoformat() for i in range(8)]
        tickets = [_hs_ticket(i, stamps[i]) for i in range(8)]

        def fake_search(token, since_ms, prop='createdate'):
            out = [t for t in tickets
                   if int(datetime.fromisoformat(t['properties'][prop]).timestamp() * 1000) > since_ms]
            return out[:5]
        with mock.patch.object(hubspot, '_MAX_UPDATE_BATCH', 5), \
                mock.patch.object(hubspot, '_search_tickets', side_effect=fake_search):
            r1 = hubspot.sync()
            self.assertTrue(r1['tickets_truncated'])
            mark = db.get_settings()['hubspot_last_sync']
            self.assertLess(datetime.fromisoformat(mark), datetime.fromisoformat(stamps[4]))
            self.assertGreaterEqual(datetime.fromisoformat(mark), datetime.fromisoformat(stamps[3]))
            r2 = hubspot.sync()
            r3 = hubspot.sync()
        self.assertEqual(r1['created'] + r2['created'] + r3['created'], 8)   # nichts verloren
        self.assertFalse(r3.get('tickets_truncated'))
        warns = [w['code'] for w in r1['warnings']]
        self.assertIn('tickets_truncated', warns)
        saved = json.loads(db.get_settings()['hubspot_last_result'])
        self.assertTrue(saved['ok'])
        self.assertEqual(saved['warnings'], [])    # letzter Lauf vollständig

    def test_search_error_persisted_and_watermark_kept(self):
        db.set_settings({'hubspot_last_sync': '2026-01-01T00:00:00+00:00'})
        with mock.patch.object(hubspot, '_search_tickets', side_effect=RuntimeError('boom')):
            r = hubspot.sync()
        self.assertFalse(r['ok'])
        self.assertEqual(db.get_settings()['hubspot_last_sync'], '2026-01-01T00:00:00+00:00')
        self.assertFalse(json.loads(db.get_settings()['hubspot_last_result'])['ok'])

    def test_company_lookup_failure_reported(self):
        for p in self.p:
            p.stop()
        self.p = [mock.patch.object(hubspot, '_get_owners', return_value={}),
                  mock.patch.object(hubspot, '_http', side_effect=RuntimeError('x'))]
        [p.start() for p in self.p]
        t = _hs_ticket(77, datetime.now(timezone.utc).isoformat())
        with mock.patch.object(hubspot, '_search_tickets', return_value=[t]):
            r = hubspot.sync()
        self.assertEqual(r['company_lookup_failed'], ['1077'])
        self.assertIn('company_lookup_failed', [w['code'] for w in r['warnings']])

    def test_contacts_error_holds_customer_watermark(self):
        db.set_settings({'hubspot_customers_last_sync': '2026-01-01T00:00:00+00:00'})
        comp = [{'id': '1', 'properties': {'name': 'Acme', 'hs_lastmodifieddate': '2026-02-01T00:00:00Z'}}]
        started = datetime.now(timezone.utc)
        with mock.patch.object(hubspot, '_search_companies', return_value=comp), \
                mock.patch.object(hubspot, '_company_contact_ids', side_effect=RuntimeError('429')):
            res = hubspot._customer_sync_pass(
                {'token': 't', 'last_sync': '2026-01-01T00:00:00+00:00'}, started)
        self.assertFalse(res['complete'])
        self.assertIn('contacts_error', res)
        self.assertEqual(db.get_settings()['hubspot_customers_last_sync'], '2026-01-01T00:00:00+00:00')
        # ohne Fehler rückt es vor
        with mock.patch.object(hubspot, '_search_companies', return_value=comp), \
                mock.patch.object(hubspot, '_company_contact_ids', return_value={}), \
                mock.patch.object(hubspot, '_batch_contacts', return_value={}):
            res = hubspot._customer_sync_pass(
                {'token': 't', 'last_sync': '2026-01-01T00:00:00+00:00'}, started)
        self.assertTrue(res['complete'])
        self.assertEqual(db.get_settings()['hubspot_customers_last_sync'], started.isoformat())

    def test_capped_customer_watermark_overlaps_last_object(self):
        comps = [{'id': str(i), 'properties': {'name': f'C{i}',
                  'hs_lastmodifieddate': f'2026-03-0{i + 1}T00:00:00Z'}} for i in range(3)]
        with mock.patch.object(hubspot, '_MAX_CUSTOMER_BATCH', 3), \
                mock.patch.object(hubspot, '_search_companies', return_value=comps), \
                mock.patch.object(hubspot, '_company_contact_ids', return_value={}), \
                mock.patch.object(hubspot, '_batch_contacts', return_value={}):
            res = hubspot._customer_sync_pass({'token': 't', 'last_sync': ''}, datetime.now(timezone.utc))
        self.assertTrue(res['truncated'])
        mark = datetime.fromisoformat(db.get_settings()['hubspot_customers_last_sync'])
        self.assertEqual(mark, datetime(2026, 3, 3, tzinfo=timezone.utc) - timedelta(milliseconds=1))

    def test_poller_mode_skips_tickets_when_only_customers_enabled(self):
        db.set_settings({'hubspot_enabled': '0'})
        with mock.patch.object(hubspot, '_search_tickets', side_effect=AssertionError('no tickets')):
            r = hubspot.sync(only_enabled=True)
        self.assertTrue(r['ok'])
        self.assertEqual(r['fetched'], 0)


class HttpRetry(unittest.TestCase):
    def _resp(self, code, headers=None):
        m = mock.Mock()
        m.status_code = code
        m.headers = headers or {}
        m.raise_for_status.side_effect = None if code < 400 else RuntimeError(f'HTTP {code}')
        return m

    def test_retries_429_then_succeeds(self):
        seq = [self._resp(429, {'Retry-After': '0'}), self._resp(200)]
        with mock.patch('hubspot.requests.request', side_effect=seq) as rq, \
                mock.patch('hubspot.time.sleep') as sl:
            r = hubspot._http('GET', 'http://x', 'tok')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(rq.call_count, 2)
        sl.assert_called_once()

    def test_gives_up_after_limit(self):
        with mock.patch('hubspot.requests.request', return_value=self._resp(503)) as rq, \
                mock.patch('hubspot.time.sleep'):
            with self.assertRaises(RuntimeError):
                hubspot._http('GET', 'http://x', 'tok')
        self.assertEqual(rq.call_count, hubspot._HTTP_TRIES)

    def test_no_retry_on_401(self):
        with mock.patch('hubspot.requests.request', return_value=self._resp(401)) as rq:
            with self.assertRaises(RuntimeError):
                hubspot._http('GET', 'http://x', 'tok')
        self.assertEqual(rq.call_count, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
