# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gemeinsames Gerüst der Tests: Flask-Testclient gegen eine Wegwerf-Datenbank.

WICHTIG: DATA_DIR wird auf ein Temp-Verzeichnis gesetzt, BEVOR config/db/app importiert
werden — nie gegen die echte Datenbank testen. Dieses Modul deshalb als Erstes importieren.
"""
import hashlib
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP = tempfile.TemporaryDirectory(prefix='dispatcher-test-')
os.environ['DATA_DIR'] = _TMP.name
os.environ.setdefault('ADMIN_USER', 'testadmin')
os.environ.setdefault('ADMIN_PASSWORD', 'Test-Passwort-1')
os.environ.setdefault('SECRET_KEY', 'test-secret-key')
for _k in ('TRUSTED_HOSTS', 'TRUSTED_PROXIES', 'MAX_REQUEST_MB'):
    os.environ.pop(_k, None)

# Apples Python (LibreSSL) hat kein hashlib.scrypt → werkzeug-Standardhash scheitert lokal.
# Im Docker-Image (OpenSSL) läuft scrypt unverändert; hier reicht pbkdf2 —
# mit wenigen Runden, sonst kostet jede Test-Anmeldung lokal rund eine Zehntelsekunde.
if not hasattr(hashlib, 'scrypt'):
    import werkzeug.security as _ws
    _orig = _ws.generate_password_hash
    _ws.generate_password_hash = lambda pw, method='pbkdf2:sha256:1000', salt_length=16: \
        _orig(pw, method=method, salt_length=salt_length)

import auth      # noqa: E402,F401
import config    # noqa: E402,F401
import db        # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

_app = None
_counter = [0]
PASSWORD = 'Test-Passwort-1'


def get_app():
    global _app
    if _app is None:
        from app import create_app
        _app = create_app()
        _app.config['TESTING'] = True
        db.set_settings({'ai_provider': 'disabled'})   # nie echte KI-Server anfragen
    return _app


def uniq(prefix='x'):
    _counter[0] += 1
    return f'{prefix}{_counter[0]}'


def make_user(is_admin=False, employee_role='', **fields):
    """Legt ein Konto an (direkt über db) und liefert das Benutzer-Dict inkl. Passwort."""
    get_app()
    name = uniq('user')
    u = db.create_user(name, generate_password_hash(PASSWORD), is_admin)
    updates = dict(fields)
    if employee_role:
        updates['employee_role'] = employee_role
    updates.setdefault('must_change_password', 0)
    db.update_user(u['id'], updates)
    u['password'] = PASSWORD
    return u


def make_employee(role=None, **fields):
    role = role or uniq('emp')
    data = {'name': role.upper(), 'email': '', 'skills': '', 'weekly_hours': 40,
            'buffer_pct': 0}
    data.update(fields)
    db.update_employee(role, data)
    return role


def client_for(user, environ=None):
    """Eingeloggter Testclient. Meldet über die echte Login-Route an."""
    c = get_app().test_client()
    r = c.post('/api/login', json={'username': user['username'], 'password': user['password']})
    assert r.status_code == 200, r.get_data(as_text=True)
    if environ:
        c.environ_base.update(environ)
    return c


def admin_client():
    return client_for(make_user(is_admin=True))


def make_task(client, budget_released=True, **fields):
    """Budget standardmäßig freigegeben (sonst ist keine Zeit buchbar); `budget_released=False`
    lässt die Aufgabe so, wie die Route sie anlegt."""
    body = {'title': uniq('Aufgabe'), 'role': 'inbox'}
    body.update(fields)
    r = client.post('/api/tasks', json=body)
    assert r.status_code in (200, 201), r.get_data(as_text=True)
    task = r.get_json()
    if budget_released and not task.get('parent_task_id'):
        task = {**task, **db.set_budget_release(task['id'], True, 'test')}
    return task
