# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Datensicherung: Verschlüsselung, externe Kopie (WebDAV/S3/SFTP), Abruf-Schnittstelle."""
import base64
import datetime as dt
import hashlib
import io
import os
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from tests import _helpers as h
from tests._helpers import admin_client

import backup
import db
import offsite


# ── Hilfen: lokale Gegenstellen ─────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    """Mini-WebDAV/S3: speichert PUTs, merkt sich Header, MKCOL/DELETE ok."""
    store = {}
    seen = []
    require_auth = None

    def log_message(self, *a):
        pass

    def _auth_ok(self):
        want = self.server.require_auth
        return want is None or self.headers.get('Authorization', '') == want

    def do_MKCOL(self):
        if not self._auth_ok():
            return self._send(401)
        existed = self.path in self.server.store
        self.server.store.setdefault(self.path, b'')
        self._send(405 if existed else 201)

    def do_PUT(self):
        if not self._auth_ok():
            return self._send(401)
        n = int(self.headers.get('Content-Length', 0))
        self.server.store[self.path] = self.rfile.read(n)
        self.server.seen.append(dict(self.headers))
        self._send(201)

    def do_DELETE(self):
        self.server.store.pop(self.path, None)
        self._send(204)

    def _send(self, code):
        self.send_response(code)
        self.send_header('Content-Length', '0')
        self.end_headers()


def _server(auth=None):
    srv = HTTPServer(('127.0.0.1', 0), _Handler)
    srv.store, srv.seen, srv.require_auth = {}, [], auth
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _basic(user, pw):
    return 'Basic ' + base64.b64encode(f'{user}:{pw}'.encode()).decode()


def _backup_file(kb=8):
    p = backup.BACKUP_DIR / f'dispatcher-test-{h.uniq("b")}.db'
    backup.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    p.write_bytes(os.urandom(kb * 1024))
    return p


def _reset_cfg(**kv):
    h.get_app()   # legt die Wegwerf-Datenbank an
    base = {k: '' for k in offsite.ALL_KEYS}
    base['offsite_verify_tls'] = '1'
    base.update(kv)
    db.set_settings(base)


class Encryption(unittest.TestCase):
    def test_roundtrip_multichunk(self):
        src = Path(tempfile.mkstemp()[1]); src.write_bytes(os.urandom(2 * offsite._CHUNK + 123))
        enc, dec = Path(str(src) + '.enc'), Path(str(src) + '.dec')
        offsite.encrypt_file(src, enc, 'geheim-geheim')
        self.assertTrue(offsite.is_encrypted_file(enc))
        self.assertNotIn(src.read_bytes()[:64], enc.read_bytes())
        offsite.decrypt_file(enc, dec, 'geheim-geheim')
        self.assertEqual(dec.read_bytes(), src.read_bytes())

    def test_empty_and_exact_chunk(self):
        for size in (0, offsite._CHUNK):
            src = Path(tempfile.mkstemp()[1]); src.write_bytes(b'a' * size)
            enc, dec = Path(str(src) + '.e'), Path(str(src) + '.d')
            offsite.encrypt_file(src, enc, 'passphrase-1')
            offsite.decrypt_file(enc, dec, 'passphrase-1')
            self.assertEqual(dec.read_bytes(), src.read_bytes())

    def test_wrong_passphrase(self):
        src = Path(tempfile.mkstemp()[1]); src.write_bytes(b'daten')
        enc = Path(str(src) + '.enc')
        offsite.encrypt_file(src, enc, 'richtig-richtig')
        with self.assertRaises(offsite.OffsiteError):
            offsite.decrypt_file(enc, Path(str(src) + '.x'), 'falsch-falsch')

    def test_truncation_detected(self):
        src = Path(tempfile.mkstemp()[1]); src.write_bytes(os.urandom(2 * offsite._CHUNK + 5))
        enc = Path(str(src) + '.enc')
        offsite.encrypt_file(src, enc, 'richtig-richtig')
        data = enc.read_bytes()
        cut = Path(str(src) + '.cut')
        cut.write_bytes(data[:len(offsite.MAGIC) + 20 + 4 + len(data) // 3])   # mitten im Block
        with self.assertRaises(offsite.OffsiteError):
            offsite.decrypt_file(cut, Path(str(src) + '.y'), 'richtig-richtig')
        # Abschneiden an einer Blockgrenze (letzten Block entfernen)
        first_len = int.from_bytes(data[27:31], 'big')
        cut.write_bytes(data[:31 + first_len])
        with self.assertRaises(offsite.OffsiteError):
            offsite.decrypt_file(cut, Path(str(src) + '.y'), 'richtig-richtig')


class S3Signature(unittest.TestCase):
    def test_aws_documented_vector(self):
        """Beispiel „GET Object" aus der AWS-Dokumentation zu Signature V4."""
        hdr = offsite.s3_sign(
            'GET', 'https://examplebucket.s3.amazonaws.com/test.txt', {'Range': 'bytes=0-9'},
            hashlib.sha256(b'').hexdigest(), 'AKIAIOSFODNN7EXAMPLE',
            'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY', 'us-east-1',
            now=dt.datetime(2013, 5, 24, 0, 0, 0))
        self.assertIn('Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41',
                      hdr['Authorization'])
        self.assertIn('SignedHeaders=host;range;x-amz-content-sha256;x-amz-date', hdr['Authorization'])


class Providers(unittest.TestCase):
    def test_webdav_upload_folders_and_auth(self):
        srv = _server(_basic('u', 'pw'))
        url = f'http://127.0.0.1:{srv.server_port}/dav/'
        _reset_cfg(offsite_enabled='1', offsite_type='webdav', offsite_url=url,
                   offsite_user='u', offsite_secret='pw', offsite_path='backup/pnd')
        f = _backup_file()
        r = offsite.push(f)
        self.assertTrue(r['ok'], r)
        self.assertEqual(srv.store[f'/dav/backup/pnd/{f.name}'], f.read_bytes())
        self.assertIn('/dav/backup', srv.store)
        self.assertTrue(offsite.load_config()['offsite_last_result'])

    def test_webdav_wrong_password_reports_clearly(self):
        srv = _server(_basic('u', 'pw'))
        _reset_cfg(offsite_enabled='1', offsite_type='webdav',
                   offsite_url=f'http://127.0.0.1:{srv.server_port}/', offsite_user='u', offsite_secret='falsch')
        r = offsite.push(_backup_file())
        self.assertFalse(r['ok'])
        self.assertIn('abgelehnt', r['message'])

    def test_webdav_encrypted_upload_roundtrip(self):
        srv = _server()
        _reset_cfg(offsite_enabled='1', offsite_type='webdav', offsite_url=f'http://127.0.0.1:{srv.server_port}',
                   offsite_encrypt='1', offsite_passphrase='ein-langes-passwort')
        f = _backup_file()
        self.assertTrue(offsite.push(f)['ok'])
        (key, blob), = [(k, v) for k, v in srv.store.items() if k.endswith('.enc')]
        self.assertTrue(key.endswith(f.name + '.enc'))
        self.assertTrue(blob.startswith(offsite.MAGIC))
        self.assertNotIn(f.read_bytes()[:32], blob)
        tmp = Path(tempfile.mkstemp()[1]); tmp.write_bytes(blob)
        out = Path(str(tmp) + '.out')
        offsite.decrypt_file(tmp, out, 'ein-langes-passwort')
        self.assertEqual(out.read_bytes(), f.read_bytes())
        self.assertEqual([p for p in backup.BACKUP_DIR.glob('.offsite-*')], [])   # Temp aufgeräumt

    def test_s3_put_is_signed_path_style(self):
        srv = _server()
        _reset_cfg(offsite_enabled='1', offsite_type='s3', offsite_url=f'http://127.0.0.1:{srv.server_port}',
                   offsite_bucket='mein-bucket', offsite_region='eu-central-1', offsite_user='AKIA123',
                   offsite_secret='geheim', offsite_path='pnd')
        f = _backup_file()
        r = offsite.push(f)
        self.assertTrue(r['ok'], r)
        self.assertEqual(srv.store[f'/mein-bucket/pnd/{f.name}'], f.read_bytes())
        hdr = {k.lower(): v for k, v in srv.seen[-1].items()}
        self.assertTrue(hdr['authorization'].startswith('AWS4-HMAC-SHA256 Credential=AKIA123/'))
        self.assertIn('/eu-central-1/s3/aws4_request', hdr['authorization'])
        self.assertEqual(hdr['x-amz-content-sha256'], hashlib.sha256(f.read_bytes()).hexdigest())

    def test_not_configured_is_skipped(self):
        _reset_cfg()
        r = offsite.push(_backup_file())
        self.assertFalse(r['ok'])
        self.assertTrue(r.get('skipped'))

    def test_connection_test_webdav(self):
        srv = _server()
        _reset_cfg(offsite_enabled='1', offsite_type='webdav', offsite_url=f'http://127.0.0.1:{srv.server_port}/x')
        r = offsite.test()
        self.assertTrue(r['ok'], r)
        self.assertFalse([k for k in srv.store if k.endswith('.pnd-verbindungstest.txt')])   # wieder gelöscht

    def test_unreachable_server_message(self):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
        _reset_cfg(offsite_enabled='1', offsite_type='webdav', offsite_url=f'http://127.0.0.1:{port}')
        r = offsite.test()
        self.assertFalse(r['ok'])
        self.assertIn('nicht erreichbar', r['message'])


# ── SFTP gegen einen lokalen paramiko-Server ────────────────────────────────

def _start_sftp(root):
    import paramiko

    class Auth(paramiko.ServerInterface):
        def check_auth_password(self, user, pw):
            return paramiko.AUTH_SUCCESSFUL if (user, pw) == ('sftpuser', 'sftppw') else paramiko.AUTH_FAILED
        def get_allowed_auths(self, user):
            return 'password'
        def check_channel_request(self, kind, chanid):
            return paramiko.OPEN_SUCCEEDED

    class Files(paramiko.SFTPServerInterface):
        def _p(self, path):
            return os.path.join(root, path.lstrip('/'))
        def list_folder(self, path):
            return [paramiko.SFTPAttributes.from_stat(os.stat(os.path.join(self._p(path), n)), n)
                    for n in os.listdir(self._p(path))]
        def stat(self, path):
            try:
                return paramiko.SFTPAttributes.from_stat(os.stat(self._p(path)))
            except OSError as e:
                return paramiko.SFTPServer.convert_errno(e.errno)
        lstat = stat
        def mkdir(self, path, attr):
            os.mkdir(self._p(path)); return paramiko.SFTP_OK
        def remove(self, path):
            os.remove(self._p(path)); return paramiko.SFTP_OK
        def canonicalize(self, path):
            return '/' + path.lstrip('/')
        def open(self, path, flags, attr):
            fd = os.open(self._p(path), flags | getattr(os, 'O_BINARY', 0), 0o644)
            mode = 'wb' if flags & os.O_WRONLY else ('r+b' if flags & os.O_RDWR else 'rb')
            f = paramiko.SFTPHandle(flags)
            f.filename = self._p(path)
            f.readfile = f.writefile = os.fdopen(fd, mode)
            return f

    host_key = paramiko.RSAKey.generate(2048)
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(5)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            t = paramiko.Transport(conn)
            t.add_server_key(host_key)
            t.set_subsystem_handler('sftp', paramiko.SFTPServer, Files)
            # Mit Event kehrt start_server sofort zurück: trennt der Client früh (abgelehnter
            # Host-Schlüssel), würfe es sonst hier — und die Annahmeschleife wäre tot.
            t.start_server(event=threading.Event(), server=Auth())
    threading.Thread(target=loop, daemon=True).start()
    return srv, offsite._fingerprint(host_key)


class Sftp(unittest.TestCase):
    def setUp(self):
        try:
            import paramiko  # noqa: F401
        except ImportError:
            self.skipTest('paramiko nicht installiert')
        self.root = tempfile.mkdtemp()
        self.srv, self.fp = _start_sftp(self.root)
        self.port = self.srv.getsockname()[1]
        _reset_cfg(offsite_enabled='1', offsite_type='sftp', offsite_url='127.0.0.1', offsite_port=str(self.port),
                   offsite_user='sftpuser', offsite_secret='sftppw', offsite_path='sicherung/pnd')

    def tearDown(self):
        self.srv.close()

    def test_requires_confirmed_hostkey_then_uploads(self):
        f = _backup_file()
        r = offsite.push(f)
        self.assertFalse(r['ok'])
        self.assertIn('Host-Schlüssel', r['message'])
        t = offsite.test()
        self.assertTrue(t['ok'], t)
        self.assertEqual(offsite.load_config()['offsite_hostkey'], self.fp)
        r = offsite.push(f)
        self.assertTrue(r['ok'], r)
        self.assertEqual(Path(self.root, 'sicherung', 'pnd', f.name).read_bytes(), f.read_bytes())

    def test_changed_hostkey_is_rejected(self):
        db.set_settings({'offsite_hostkey': 'SHA256:falscher-schluessel'})
        r = offsite.push(_backup_file())
        self.assertFalse(r['ok'])
        self.assertIn('geändert', r['message'])

    def test_wrong_password(self):
        db.set_settings({'offsite_secret': 'falsch'})
        t = offsite.test()
        self.assertFalse(t['ok'])
        self.assertIn('abgelehnt', t['message'])


# ── Admin-Oberfläche + Abruf-Schnittstelle ──────────────────────────────────

class AdminApi(unittest.TestCase):
    def setUp(self):
        _reset_cfg()
        self.c = admin_client()

    def test_config_never_returns_secrets(self):
        r = self.c.put('/api/admin/offsite', json={
            'enabled': True, 'type': 'webdav', 'url': 'cloud.example.org/dav', 'user': 'u',
            'secret': 'TOPSECRET-PW', 'encrypt': True, 'passphrase': 'lange-passphrase'})
        self.assertEqual(r.status_code, 200, r.get_json())
        body = self.c.get('/api/admin/offsite').get_data(as_text=True)
        self.assertNotIn('TOPSECRET-PW', body)
        self.assertNotIn('lange-passphrase', body)
        j = self.c.get('/api/admin/offsite').get_json()
        self.assertTrue(j['has_secret'] and j['has_passphrase'])
        self.assertEqual(j['url'], 'https://cloud.example.org/dav')   # Schema ergänzt

    def test_secret_unchanged_when_empty_and_viewer_redacts(self):
        self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://x.example', 'secret': 'EINS-geheim'})
        self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://x.example', 'secret': ''})
        self.assertEqual(offsite.load_config()['offsite_secret'], 'EINS-geheim')
        rows = self.c.get('/api/admin/db/rows?table=settings&limit=500').get_data(as_text=True)
        self.assertNotIn('EINS-geheim', rows)

    def test_validation(self):
        self.assertEqual(self.c.put('/api/admin/offsite', json={'type': 'ftp'}).status_code, 400)
        self.assertEqual(self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': ''}).status_code, 400)
        r = self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://a', 'encrypt': True})
        self.assertEqual(r.status_code, 400)          # Verschlüsselung ohne Passphrase
        r = self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://a', 'passphrase': 'kurz'})
        self.assertEqual(r.status_code, 400)

    def test_config_export_excludes_offsite(self):
        self.c.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://x.example', 'secret': 'GEHEIM123'})
        exp = self.c.get('/api/admin/config-export').get_data(as_text=True)
        self.assertNotIn('GEHEIM123', exp)
        self.assertNotIn('offsite_', exp)

    def test_test_and_push_endpoints(self):
        srv = _server()
        self.c.put('/api/admin/offsite', json={'enabled': True, 'type': 'webdav',
                                              'url': f'http://127.0.0.1:{srv.server_port}', 'path': 'x'})
        self.assertTrue(self.c.post('/api/admin/offsite/test', json={}).get_json()['ok'])
        self.c.post('/api/admin/backups')
        r = self.c.post('/api/admin/offsite/push', json={}).get_json()
        self.assertTrue(r['ok'], r)
        self.assertTrue([k for k in srv.store if k.startswith('/x/dispatcher-manuell-')])
        self.assertTrue(self.c.get('/api/admin/offsite').get_json()['last']['ok'])

    def test_manual_backup_triggers_upload(self):
        srv = _server()
        self.c.put('/api/admin/offsite', json={'enabled': True, 'type': 'webdav',
                                              'url': f'http://127.0.0.1:{srv.server_port}'})
        self.c.post('/api/admin/backups')
        for _ in range(50):
            if [k for k in srv.store if 'dispatcher-manuell-' in k]:
                break
            threading.Event().wait(0.1)
        self.assertTrue([k for k in srv.store if 'dispatcher-manuell-' in k])


class PullApi(unittest.TestCase):
    def setUp(self):
        _reset_cfg()
        self.admin = admin_client()
        self.admin.post('/api/admin/backups')
        self.c = h.get_app().test_client()
        k = self.admin.post('/api/admin/backup-keys', json={'name': 'NAS'})
        self.assertEqual(k.status_code, 201)
        self.key = k.get_json()['token']
        ik = self.admin.post('/api/admin/api-keys', json={'name': 'ERP'})
        self.ingest_key = ik.get_json()['token']

    def test_requires_backup_key(self):
        self.assertEqual(self.c.get('/backup-api/status').status_code, 401)
        self.assertEqual(self.c.get('/backup-api/status', headers={'X-API-Key': 'unsinn'}).status_code, 401)
        self.assertEqual(self.c.get('/backup-api/latest').status_code, 401)

    def test_scopes_are_separate(self):
        # ERP-/MCP-Schlüssel darf keine Datenbank ziehen …
        self.assertEqual(self.c.get('/backup-api/latest', headers={'X-API-Key': self.ingest_key}).status_code, 401)
        self.assertEqual(self.c.get('/backup-api/status', headers={'X-API-Key': self.ingest_key}).status_code, 401)
        # … und ein Backup-Schlüssel kommt weder an Ingest noch an MCP.
        r = self.c.get('/api/ingest/status', headers={'X-API-Key': self.key})
        self.assertEqual(r.status_code, 401)
        r = self.c.post('/mcp', headers={'X-API-Key': self.key},
                        json={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'})
        self.assertEqual(r.status_code, 401)
        # Listen trennen die Arten ebenfalls
        self.assertEqual({k['name'] for k in self.admin.get('/api/admin/backup-keys').get_json()}, {'NAS'})
        self.assertNotIn('NAS', [k['name'] for k in self.admin.get('/api/admin/api-keys').get_json()])

    def test_status_and_download_plain(self):
        s = self.c.get('/backup-api/status', headers={'X-API-Key': self.key})
        self.assertEqual(s.status_code, 200)
        j = s.get_json()
        self.assertFalse(j['encrypted'])
        r = self.c.get('/backup-api/latest', headers={'X-API-Key': self.key})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['X-Backup-Encrypted'], '0')
        self.assertEqual(hashlib.sha256(r.data).hexdigest(), j['sha256'])
        self.assertTrue(r.data.startswith(b'SQLite format 3'))

    def test_download_is_encrypted_when_enabled(self):
        self.admin.put('/api/admin/offsite', json={'type': 'webdav', 'url': 'https://x.example',
                                                  'encrypt': True, 'passphrase': 'abruf-passphrase'})
        r = self.c.get('/backup-api/latest', headers={'X-API-Key': self.key})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['X-Backup-Encrypted'], '1')
        self.assertTrue(r.data.startswith(offsite.MAGIC))
        self.assertIn('.enc', r.headers['Content-Disposition'])
        tmp = Path(tempfile.mkstemp()[1]); tmp.write_bytes(r.data)
        out = Path(str(tmp) + '.db')
        offsite.decrypt_file(tmp, out, 'abruf-passphrase')
        self.assertTrue(out.read_bytes().startswith(b'SQLite format 3'))
        self.assertEqual([p for p in backup.BACKUP_DIR.glob('.offsite-*')], [])

    def test_revoked_key_stops_working(self):
        kid = self.admin.get('/api/admin/backup-keys').get_json()[0]['id']
        self.admin.delete(f'/api/admin/backup-keys/{kid}')
        self.assertEqual(self.c.get('/backup-api/status', headers={'X-API-Key': self.key}).status_code, 401)

    def test_existing_ingest_keys_keep_working(self):
        """Altbestand ohne scope-Eintrag gilt als 'ingest'."""
        with db.get_conn() as conn:
            conn.execute("UPDATE api_keys SET scope=NULL WHERE key_hash=?",
                         (hashlib.sha256(self.ingest_key.encode()).hexdigest(),))
            conn.commit()
        r = self.c.get('/api/ingest/status', headers={'X-API-Key': self.ingest_key})
        self.assertNotEqual(r.status_code, 401)


class RestoreEncrypted(unittest.TestCase):
    def test_upload_of_encrypted_backup_with_passphrase(self):
        c = admin_client()
        c.post('/api/admin/backups')
        newest = backup.list_backups()[0]['name']
        enc = Path(tempfile.mkstemp(suffix='.enc')[1])
        offsite.encrypt_file(backup.BACKUP_DIR / newest, enc, 'restore-passphrase')
        for pw, code in (('', 400), ('falsche-passphrase', 400)):
            r = c.post('/api/admin/restore/upload',
                       data={'file': (io.BytesIO(enc.read_bytes()), 'x.db.enc'), 'passphrase': pw},
                       content_type='multipart/form-data')
            self.assertEqual(r.status_code, code)
        r = c.post('/api/admin/restore/upload',
                   data={'file': (io.BytesIO(enc.read_bytes()), 'x.db.enc'), 'passphrase': 'restore-passphrase'},
                   content_type='multipart/form-data')
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()['ok'])


if __name__ == '__main__':
    unittest.main()
