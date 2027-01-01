# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kopie der Sicherungen an einen externen Speicher (WebDAV, S3, SFTP) + Verschlüsselung.

Genutzt von:
  • backup.py (Nacht-Job, eigener Container) — überträgt jede neue Sicherung,
  • admin.py („Datensicherung" im Admin-Bereich) — Test, manuelle Übertragung,
  • admin.py + Abruf-Schnittstelle (`/backup-api/*`) — verschlüsselte Auslieferung.

Bewusst **flask-frei und ohne `db`-Import** (wie backup.py): der Nacht-Container liest die
Einstellungen direkt aus der SQLite-Datei. Netzwerk über `requests`; SFTP über `paramiko`,
Verschlüsselung über `cryptography` — beide erst beim Gebrauch importiert, damit das Modul
auch ohne sie ladbar bleibt.

Verschlüsselung (Dateiformat `PNDENC1`): Schlüssel per scrypt aus der Passphrase, die Datei
wird in 1-MiB-Blöcken mit AES-256-GCM gesichert (Nonce = 4 Byte Präfix + 8 Byte Zähler,
das letzte Block trägt ein Endekennzeichen im AAD → Abschneiden fällt auf). Entschlüsseln
auf dem Server: `python offsite.py decrypt <eingabe> <ausgabe>` (Passphrase aus der
Umgebungsvariable BACKUP_PASSPHRASE oder per Abfrage).
"""

import datetime as _dt
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import struct
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote, urlsplit

from config import DATA_DIR, DB_PATH

BACKUP_DIR = DATA_DIR / 'backups'

MAGIC = b'PNDENC1'
_CHUNK = 1024 * 1024
_SCRYPT_N = 2 ** 15
TYPES = ('webdav', 's3', 'sftp')
TIMEOUT = 60

# Einstellungs-Schlüssel (Tabelle `settings`). SECRET_KEYS werden nie an den Client
# ausgeliefert und sind vom Konfigurations-Export ausgenommen (admin._CFG_SETTINGS_EXCLUDED).
SECRET_KEYS = ('offsite_secret', 'offsite_privkey', 'offsite_passphrase')
PLAIN_KEYS = ('offsite_enabled', 'offsite_type', 'offsite_url', 'offsite_port', 'offsite_user',
              'offsite_bucket', 'offsite_region', 'offsite_path', 'offsite_verify_tls',
              'offsite_encrypt')
STATE_KEYS = ('offsite_hostkey', 'offsite_last_result')
ALL_KEYS = PLAIN_KEYS + SECRET_KEYS + STATE_KEYS


class OffsiteError(Exception):
    """Fehler mit lesbarer Meldung (landet im Admin-Bereich)."""


# ── Einstellungen (direkt aus SQLite — kein db-Import) ───────────────────────

def _connect():
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def load_config():
    cfg = {k: '' for k in ALL_KEYS}
    try:
        conn = _connect()
        try:
            for r in conn.execute("SELECT key, value FROM settings WHERE key LIKE 'offsite%'"):
                if r['key'] in cfg:
                    cfg[r['key']] = r['value'] or ''
        finally:
            conn.close()
    except sqlite3.Error:
        pass
    if cfg['offsite_verify_tls'] == '':
        cfg['offsite_verify_tls'] = '1'
    return cfg


def save_state(key, value):
    conn = _connect()
    try:
        conn.execute('INSERT INTO settings (key, value) VALUES (?,?) '
                     'ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, str(value)))
        conn.commit()
    finally:
        conn.close()


def _record(ok, name, message):
    try:
        save_state('offsite_last_result', json.dumps({
            'time': _dt.datetime.now().isoformat(timespec='seconds'),
            'ok': bool(ok), 'name': name, 'message': message}, ensure_ascii=False))
    except sqlite3.Error:
        pass


def is_configured(cfg):
    t = cfg.get('offsite_type')
    if t not in TYPES:
        return False
    if t == 'webdav':
        return bool(cfg.get('offsite_url'))
    if t == 's3':
        return bool(cfg.get('offsite_bucket') and cfg.get('offsite_user') and cfg.get('offsite_secret'))
    return bool(cfg.get('offsite_url') and cfg.get('offsite_user'))   # sftp


def encryption_on(cfg):
    return cfg.get('offsite_encrypt') == '1' and bool(cfg.get('offsite_passphrase'))


# ── Verschlüsselung ─────────────────────────────────────────────────────────

def _kdf(passphrase, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=8, p=1).derive(passphrase.encode('utf-8'))


def is_encrypted_file(path):
    try:
        with open(path, 'rb') as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def encrypt_file(src, dst, passphrase):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not passphrase:
        raise OffsiteError('Keine Passphrase gesetzt.')
    salt, prefix = secrets.token_bytes(16), secrets.token_bytes(4)
    aes = AESGCM(_kdf(passphrase, salt))
    with open(src, 'rb') as fi, open(dst, 'wb') as fo:
        fo.write(MAGIC + salt + prefix)
        counter = 0
        block = fi.read(_CHUNK)
        while True:
            nxt = fi.read(_CHUNK)
            last = not nxt
            ct = aes.encrypt(prefix + struct.pack('>Q', counter), block, b'\x01' if last else b'\x00')
            fo.write(struct.pack('>I', len(ct)) + ct)
            if last:
                break
            block, counter = nxt, counter + 1


def decrypt_file(src, dst, passphrase):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    with open(src, 'rb') as fi:
        head = fi.read(len(MAGIC) + 20)
        if head[:len(MAGIC)] != MAGIC or len(head) < len(MAGIC) + 20:
            raise OffsiteError('Keine verschlüsselte Sicherung (Kennung fehlt).')
        salt, prefix = head[len(MAGIC):len(MAGIC) + 16], head[len(MAGIC) + 16:]
        aes = AESGCM(_kdf(passphrase, salt))
        counter, got_last = 0, False
        try:
            with open(dst, 'wb') as fo:
                while True:
                    raw = fi.read(4)
                    if not raw:
                        break
                    if len(raw) < 4:
                        raise OffsiteError('Die Datei ist unvollständig.')
                    (n,) = struct.unpack('>I', raw)
                    ct = fi.read(n)
                    if len(ct) < n:
                        raise OffsiteError('Die Datei ist unvollständig.')
                    peek = fi.read(1)
                    last = not peek
                    if peek:
                        fi.seek(-1, 1)
                    fo.write(aes.decrypt(prefix + struct.pack('>Q', counter), ct,
                                         b'\x01' if last else b'\x00'))
                    got_last = last
                    counter += 1
        except InvalidTag:
            raise OffsiteError('Falsche Passphrase oder beschädigte Datei.')
        if not got_last:
            raise OffsiteError('Die Datei ist unvollständig.')


def prepare_upload(path, cfg):
    """Gibt (Pfad, Zielname, aufzuräumen) zurück — verschlüsselt, wenn eingestellt."""
    path = Path(path)
    if not encryption_on(cfg):
        return path, path.name, None
    fd, tmp = tempfile.mkstemp(prefix='.offsite-', suffix='.enc', dir=str(BACKUP_DIR))
    os.close(fd)
    try:
        encrypt_file(path, tmp, cfg['offsite_passphrase'])
    except Exception:
        Path(tmp).unlink(missing_ok=True)
        raise
    return Path(tmp), path.name + '.enc', Path(tmp)


# ── Zielpfad ────────────────────────────────────────────────────────────────

def _segments(cfg):
    return [s for s in (cfg.get('offsite_path') or '').replace('\\', '/').split('/') if s and s not in ('.', '..')]


# ── WebDAV ──────────────────────────────────────────────────────────────────

def _dav_session(cfg):
    import requests
    s = requests.Session()
    if cfg.get('offsite_user'):
        s.auth = (cfg['offsite_user'], cfg.get('offsite_secret') or '')
    s.verify = cfg.get('offsite_verify_tls') != '0'
    return s


def _dav_ensure_folders(s, base, segs):
    url = base.rstrip('/')
    for seg in segs:
        url += '/' + quote(seg)
        r = s.request('MKCOL', url, timeout=TIMEOUT)
        # 201 angelegt · 405/301/302 existiert schon · 409 Elternordner fehlt (kann nicht passieren)
        if r.status_code in (401, 403):
            raise OffsiteError(f'Anmeldung am WebDAV-Server abgelehnt (HTTP {r.status_code}).')
        if r.status_code not in (200, 201, 204, 301, 302, 405):
            raise OffsiteError(f'Ordner „{seg}" konnte nicht angelegt werden (HTTP {r.status_code}).')
    return url


def _dav_put(cfg, fpath, name):
    s = _dav_session(cfg)
    folder = _dav_ensure_folders(s, cfg['offsite_url'], _segments(cfg))
    with open(fpath, 'rb') as f:
        r = s.put(folder + '/' + quote(name), data=f, timeout=(TIMEOUT, 3600))
    if r.status_code in (401, 403):
        raise OffsiteError(f'Anmeldung am WebDAV-Server abgelehnt (HTTP {r.status_code}).')
    if r.status_code not in (200, 201, 204):
        raise OffsiteError(f'WebDAV-Server lehnt die Datei ab (HTTP {r.status_code}).')
    return folder + '/' + name


def _dav_delete(cfg, name):
    s = _dav_session(cfg)
    url = cfg['offsite_url'].rstrip('/')
    for seg in _segments(cfg):
        url += '/' + quote(seg)
    s.delete(url + '/' + quote(name), timeout=TIMEOUT)


# ── S3 (Signatur V4, kompatibel mit AWS, MinIO, Backblaze, Wasabi, Hetzner …) ─

def _hmac(key, msg):
    return hmac.new(key, msg.encode('utf-8'), hashlib.sha256).digest()


def s3_sign(method, url, headers, payload_sha256, access_key, secret_key, region, now=None):
    """AWS Signature V4 — gibt die Header (inkl. Authorization) zurück. `now` für Tests."""
    now = now or _dt.datetime.utcnow()
    amz_date, day = now.strftime('%Y%m%dT%H%M%SZ'), now.strftime('%Y%m%d')
    u = urlsplit(url)
    hdrs = dict(headers)
    hdrs['host'] = u.netloc
    hdrs['x-amz-date'] = amz_date
    hdrs['x-amz-content-sha256'] = payload_sha256
    names = sorted(h.lower() for h in hdrs)
    canon_headers = ''.join(f'{n}:{str(next(v for k, v in hdrs.items() if k.lower() == n)).strip()}\n' for n in names)
    signed = ';'.join(names)
    canon_uri = quote(u.path or '/', safe='/-_.~')
    canon_query = '&'.join(sorted(
        f'{quote(k, safe="-_.~")}={quote(v, safe="-_.~")}'
        for k, _, v in (p.partition('=') for p in u.query.split('&') if p)))
    canon = '\n'.join([method, canon_uri, canon_query, canon_headers, signed, payload_sha256])
    scope = f'{day}/{region}/s3/aws4_request'
    to_sign = '\n'.join(['AWS4-HMAC-SHA256', amz_date, scope, hashlib.sha256(canon.encode()).hexdigest()])
    k = _hmac(_hmac(_hmac(_hmac(('AWS4' + secret_key).encode(), day), region), 's3'), 'aws4_request')
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    hdrs['Authorization'] = (f'AWS4-HMAC-SHA256 Credential={access_key}/{scope}, '
                             f'SignedHeaders={signed}, Signature={sig}')
    hdrs.pop('host')
    return hdrs


def _s3_url(cfg, key):
    region = cfg.get('offsite_region') or 'us-east-1'
    base = (cfg.get('offsite_url') or '').rstrip('/') or f'https://s3.{region}.amazonaws.com'
    return f"{base}/{quote(cfg['offsite_bucket'])}/{quote(key, safe='/')}"


def _s3_key(cfg, name):
    return '/'.join(_segments(cfg) + [name])


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(_CHUNK), b''):
            h.update(blk)
    return h.hexdigest()


def _s3_request(cfg, method, key, fpath=None):
    import requests
    region = cfg.get('offsite_region') or 'us-east-1'
    url = _s3_url(cfg, key)
    sha = _file_sha256(fpath) if fpath else hashlib.sha256(b'').hexdigest()
    headers = s3_sign(method, url, {}, sha, cfg['offsite_user'], cfg['offsite_secret'], region)
    verify = cfg.get('offsite_verify_tls') != '0'
    if fpath:
        with open(fpath, 'rb') as f:
            r = requests.put(url, data=f, headers=headers, verify=verify, timeout=(TIMEOUT, 3600))
    else:
        r = requests.request(method, url, headers=headers, verify=verify, timeout=TIMEOUT)
    return r


def _s3_put(cfg, fpath, name):
    key = _s3_key(cfg, name)
    r = _s3_request(cfg, 'PUT', key, fpath)
    if r.status_code in (401, 403):
        raise OffsiteError(f'Zugangsdaten oder Berechtigung abgelehnt (HTTP {r.status_code}) — '
                           f'Schlüssel, Bucket und Region prüfen.')
    if r.status_code == 404:
        raise OffsiteError('Bucket nicht gefunden (HTTP 404) — Name und Region prüfen.')
    if r.status_code not in (200, 201, 204):
        raise OffsiteError(f'S3-Speicher lehnt die Datei ab (HTTP {r.status_code}).')
    return f"{cfg['offsite_bucket']}/{key}"


def _s3_delete(cfg, name):
    _s3_request(cfg, 'DELETE', _s3_key(cfg, name))


# ── SFTP ────────────────────────────────────────────────────────────────────

def _pkey(pem, passphrase=None):
    import io
    import paramiko
    for cls in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
        try:
            return cls.from_private_key(io.StringIO(pem), password=passphrase or None)
        except Exception:
            continue
    raise OffsiteError('Der private Schlüssel ließ sich nicht lesen (Format oder Passwort).')


def _fingerprint(key):
    import base64
    return 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')


def _sftp_connect(cfg, learn=False):
    """Verbindet; prüft den Host-Schlüssel gegen den gemerkten Fingerabdruck.
    Ist noch keiner gemerkt: nur beim Verbindungstest (learn=True) wird er übernommen."""
    import paramiko
    host = cfg['offsite_url'].replace('sftp://', '').strip('/')
    port = int(cfg.get('offsite_port') or 22)
    t = paramiko.Transport((host, port))
    t.banner_timeout = TIMEOUT
    try:
        t.start_client(timeout=TIMEOUT)
        fp = _fingerprint(t.get_remote_server_key())
        known = cfg.get('offsite_hostkey') or ''
        if known and known != fp:
            raise OffsiteError(f'Der Host-Schlüssel des Servers hat sich geändert ({fp}). Möglicher '
                               f'Angriff oder Serverwechsel — im Admin-Bereich „Verbindung testen" '
                               f'und den neuen Schlüssel bewusst bestätigen.')
        if not known:
            if not learn:
                raise OffsiteError('Host-Schlüssel noch nicht bestätigt — bitte zuerst „Verbindung testen".')
        pem = cfg.get('offsite_privkey') or ''
        if pem:
            t.auth_publickey(cfg['offsite_user'], _pkey(pem, cfg.get('offsite_secret')))
        else:
            t.auth_password(cfg['offsite_user'], cfg.get('offsite_secret') or '')
        sftp = paramiko.SFTPClient.from_transport(t)
        return t, sftp, fp
    except paramiko.AuthenticationException:
        t.close()
        raise OffsiteError('Anmeldung am SFTP-Server abgelehnt (Benutzer, Passwort oder Schlüssel).')
    except Exception:
        t.close()
        raise


def _sftp_mkdirs(sftp, segs):
    cur = ''
    for seg in segs:
        cur = f'{cur}/{seg}' if cur else seg
        try:
            sftp.stat(cur)
        except IOError:
            sftp.mkdir(cur)
    return cur


def _sftp_put(cfg, fpath, name, learn=False):
    t, sftp, fp = _sftp_connect(cfg, learn)
    try:
        folder = _sftp_mkdirs(sftp, _segments(cfg))
        remote = f'{folder}/{name}' if folder else name
        sftp.put(str(fpath), remote)
        return remote, fp
    finally:
        t.close()


# ── Zentrale Funktionen ─────────────────────────────────────────────────────

def _put(cfg, fpath, name, learn=False):
    """Überträgt eine Datei; liefert (Zielbeschreibung, ggf. neuer Host-Schlüssel)."""
    typ = cfg['offsite_type']
    if typ == 'webdav':
        return _dav_put(cfg, fpath, name), ''
    if typ == 's3':
        return _s3_put(cfg, fpath, name), ''
    return _sftp_put(cfg, fpath, name, learn)


def _friendly(e):
    if isinstance(e, OffsiteError):
        return str(e)
    try:
        import requests
        if isinstance(e, requests.exceptions.SSLError):
            return 'TLS-Zertifikat des Servers wird nicht akzeptiert (selbstsigniert? Dann „Zertifikat prüfen" abschalten).'
        if isinstance(e, requests.exceptions.ConnectionError):
            return 'Server nicht erreichbar (Adresse, Port, Firewall prüfen).'
        if isinstance(e, requests.exceptions.Timeout):
            return 'Zeitüberschreitung bei der Verbindung.'
    except ImportError:
        pass
    if isinstance(e, ImportError):
        return f'Benötigte Bibliothek fehlt ({e.name}).'
    return f'{type(e).__name__}: {e}'


def push(path, cfg=None):
    """Überträgt eine Sicherung an den externen Speicher. Rückgabe {ok, message, name}.
    Wirft nie — das Ergebnis steht auch in `offsite_last_result`."""
    cfg = cfg or load_config()
    path = Path(path)
    if cfg.get('offsite_enabled') != '1' or not is_configured(cfg):
        return {'ok': False, 'skipped': True, 'message': 'Externe Kopie ist nicht eingerichtet.', 'name': path.name}
    cleanup = None
    try:
        if cfg.get('offsite_encrypt') == '1' and not cfg.get('offsite_passphrase'):
            raise OffsiteError('Verschlüsselung ist aktiviert, aber keine Passphrase gesetzt.')
        fpath, name, cleanup = prepare_upload(path, cfg)
        target, _ = _put(cfg, fpath, name)
        msg = f'Übertragen nach {target}' + (' (verschlüsselt)' if cleanup else '')
        _record(True, path.name, msg)
        print(f'offsite: {path.name} → {target}', flush=True)
        return {'ok': True, 'message': msg, 'name': path.name}
    except Exception as e:   # noqa: BLE001 — jede Störung soll sichtbar werden, nie den Job beenden
        msg = _friendly(e)
        _record(False, path.name, msg)
        print(f'offsite: Übertragung fehlgeschlagen ({msg})', flush=True)
        return {'ok': False, 'message': msg, 'name': path.name}
    finally:
        if cleanup:
            cleanup.unlink(missing_ok=True)


def push_async(path):
    threading.Thread(target=push, args=(path,), daemon=True).start()


def test(cfg=None):
    """Verbindungstest: legt eine kleine Testdatei an und löscht sie wieder.
    Rückgabe {ok, message, hostkey?}. Übernimmt bei SFTP den Host-Schlüssel, wenn noch keiner gemerkt ist."""
    cfg = cfg or load_config()
    if cfg.get('offsite_type') not in TYPES or not is_configured(cfg):
        return {'ok': False, 'message': 'Bitte zuerst alle Pflichtfelder ausfüllen und speichern.'}
    fd, tmp = tempfile.mkstemp(prefix='.offsite-test-', dir=str(BACKUP_DIR if BACKUP_DIR.exists() else DATA_DIR))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(b'Plan and Dispatch AI - Verbindungstest\n')
        name = '.pnd-verbindungstest.txt'
        target, fp = _put(cfg, tmp, name, learn=True)
        typ = cfg['offsite_type']
        if typ == 'webdav':
            _dav_delete(cfg, name)
        elif typ == 's3':
            _s3_delete(cfg, name)
        else:
            t, sftp, _ = _sftp_connect({**cfg, 'offsite_hostkey': fp}, learn=True)
            try:
                sftp.remove(target)
            finally:
                t.close()
        out = {'ok': True, 'message': f'Verbindung erfolgreich — Testdatei in {target} angelegt und wieder gelöscht.'}
        if fp:
            out['hostkey'] = fp
            if not cfg.get('offsite_hostkey'):
                save_state('offsite_hostkey', fp)
                out['message'] += f' Host-Schlüssel {fp} wurde gemerkt.'
        return out
    except Exception as e:   # noqa: BLE001
        return {'ok': False, 'message': _friendly(e)}
    finally:
        Path(tmp).unlink(missing_ok=True)


def push_if_enabled(path):
    """Für den Nacht-Job: überträgt, wenn eingerichtet; sonst nichts."""
    cfg = load_config()
    if cfg.get('offsite_enabled') == '1':
        return push(path, cfg)
    return None


if __name__ == '__main__':
    # python offsite.py decrypt <eingabe> <ausgabe>   (Passphrase: BACKUP_PASSPHRASE oder Abfrage)
    if len(sys.argv) == 4 and sys.argv[1] == 'decrypt':
        import getpass
        pw = os.environ.get('BACKUP_PASSPHRASE') or getpass.getpass('Passphrase: ')
        try:
            decrypt_file(sys.argv[2], sys.argv[3], pw)
        except OffsiteError as e:
            print(f'Fehler: {e}', file=sys.stderr)
            sys.exit(1)
        print(f'Entschlüsselt: {sys.argv[3]}')
    else:
        print('Aufruf: python offsite.py decrypt <verschlüsselte-datei> <ausgabe.db>', file=sys.stderr)
        sys.exit(2)
