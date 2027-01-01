# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Zwei-Faktor-Anmeldung (TOTP, RFC 6238) und Verschlüsselung der zugehörigen Geheimnisse.

flask-frei bis auf die Aufrufer. Notausgang auf dem Server (z. B. letzter Admin ohne
Telefon): `python3 twofa.py <benutzername>` schaltet 2FA für dieses Konto ab. Im Container mit
`exec -u app`, sonst gehören neue Datenbankdateien root und die App kann nicht schreiben.
"""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import sys
import time
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken

STEP = 30
DIGITS = 6
RECOVERY_COUNT = 10
_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'   # ohne verwechselbare Zeichen


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret, step):
    mac = hmac.new(base64.b32decode(secret), struct.pack('>Q', step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def matching_step(secret, code, now=None):
    """Zeitschritt, zu dem der Code passt (±1 Schritt Uhrabweichung), sonst None."""
    code = ''.join(str(code or '').split())
    if len(code) != DIGITS or not (code.isascii() and code.isdigit()):
        return None
    current = int((time.time() if now is None else now) // STEP)
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def otpauth_uri(secret, username, issuer='Plan and Dispatch'):
    query = urlencode({'secret': secret, 'issuer': issuer}, quote_via=quote)
    return f'otpauth://totp/{quote(issuer)}:{quote(username)}?{query}'


def qr_data_url(uri):
    """QR-Code als SVG-data-URL; '' ohne das Paket `segno` (dann Schlüssel abtippen)."""
    try:
        import segno
    except ImportError:
        return ''
    buf = io.BytesIO()
    segno.make(uri, error='m').save(buf, kind='svg', scale=4, border=3,
                                    dark='#000000', light='#ffffff')
    return 'data:image/svg+xml;base64,' + base64.b64encode(buf.getvalue()).decode()


def random_code(groups, size=4):
    return '-'.join(''.join(secrets.choice(_ALPHABET) for _ in range(size))
                    for _ in range(groups))


def normalize_code(code):
    """Wiederherstellungscodes und App-Passwörter: Leerzeichen/Striche/Groß egal."""
    return ''.join(c for c in str(code or '').lower() if c.isalnum())


def code_hash(code):
    return hashlib.sha256(normalize_code(code).encode()).hexdigest()


def _fernet(app_secret):
    if isinstance(app_secret, str):
        app_secret = app_secret.encode()
    key = hashlib.sha256(b'pnd-secrets-v1\0' + app_secret).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(app_secret, text):
    return _fernet(app_secret).encrypt(text.encode()).decode() if text else ''


def decrypt(app_secret, value):
    """'' wenn nicht entschlüsselbar (z. B. Rücksicherung mit anderem SECRET_KEY)."""
    try:
        return _fernet(app_secret).decrypt(value.encode()).decode() if value else ''
    except InvalidToken:
        return ''


if __name__ == '__main__':
    import db
    if len(sys.argv) != 2:
        sys.exit('Aufruf: python3 twofa.py <benutzername>')
    user = db.get_user_by_username(sys.argv[1])
    if not user:
        sys.exit('Benutzer nicht gefunden')
    db.reset_totp(user['id'])
    db.bump_session_version(user['id'])
    print(f"2FA für {user['username']} abgeschaltet.")
