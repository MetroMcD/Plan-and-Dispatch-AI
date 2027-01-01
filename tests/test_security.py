# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regressionstests der Audit-Wellen 1+2 (Sicherheit, Datenintegrität)."""
import re
import unittest

from tests import _helpers as h
from tests._helpers import (admin_client, client_for, make_employee, make_task, make_user,
                            uniq)

import db

ROOT = h.ROOT


class VisibilityOnSingleRoutes(unittest.TestCase):
    """Ein Konto ohne Recht auf eine fremde Spalte darf dort keine Aufgabe per ID lesen/ändern."""

    @classmethod
    def setUpClass(cls):
        h.get_app()
        cls.team_a = db.create_team(uniq('TeamA'))['id']
        cls.team_b = db.create_team(uniq('TeamB'))['id']
        cls.role_a = make_employee(team_id=cls.team_a)
        cls.role_b = make_employee(team_id=cls.team_b)
        admin = admin_client()
        cls.hidden = make_task(admin, role=cls.role_b)
        cls.visible = make_task(admin, role=cls.role_a)
        cls.user = make_user(employee_role=cls.role_a, visible_teams=cls.team_a)
        cls.c = client_for(cls.user)

    def test_list_filters_hidden_role(self):
        ids = {t['id'] for t in self.c.get('/api/tasks').get_json().values()
               for t in (t if isinstance(t, list) else [t])} \
            if isinstance(self.c.get('/api/tasks').get_json(), dict) else \
            {t['id'] for t in self.c.get('/api/tasks').get_json()}
        self.assertNotIn(self.hidden['id'], ids)
        self.assertIn(self.visible['id'], ids)

    def test_single_routes_return_404_for_hidden_task(self):
        tid = self.hidden['id']
        for method, path in [('get', 'subtasks'), ('get', 'activity'), ('get', 'budget-history'),
                             ('get', 'comments'), ('get', 'time-entries')]:
            r = getattr(self.c, method)(f'/api/tasks/{tid}/{path}')
            self.assertEqual(r.status_code, 404, path)
        self.assertEqual(self.c.put(f'/api/tasks/{tid}', json={'title': 'x'}).status_code, 404)
        self.assertEqual(self.c.post(f'/api/tasks/{tid}/comments', json={'text': 'x'}).status_code, 404)

    def test_visible_task_still_works(self):
        tid = self.visible['id']
        self.assertEqual(self.c.get(f'/api/tasks/{tid}/comments').status_code, 200)
        self.assertEqual(self.c.put(f'/api/tasks/{tid}', json={'title': 'ok'}).status_code, 200)

    def test_cannot_move_task_into_hidden_role_or_create_there(self):
        r = self.c.put(f"/api/tasks/{self.visible['id']}", json={'role': self.role_b})
        self.assertEqual(r.status_code, 403)
        r = self.c.post('/api/tasks', json={'title': 'x', 'role': self.role_b})
        self.assertEqual(r.status_code, 403)

    def test_missing_user_row_sees_nothing(self):
        import routes
        from flask import session
        with h.get_app().test_request_context('/'):
            session['user_id'] = 'gibt-es-nicht'
            self.assertEqual(routes._visible_roles(), set())


class SessionRevocation(unittest.TestCase):
    def test_deleted_user_loses_session(self):
        admin = admin_client()
        u = make_user()
        c = client_for(u)
        self.assertEqual(c.get('/api/me').status_code, 200)
        self.assertEqual(admin.delete(f"/api/admin/users/{u['id']}").status_code, 200)
        self.assertEqual(c.get('/api/me').status_code, 401)

    def test_demoted_admin_loses_admin_immediately(self):
        admin = admin_client()
        u = make_user(is_admin=True)
        c = client_for(u)
        self.assertEqual(c.get('/api/admin/users').status_code, 200)
        r = admin.put(f"/api/admin/users/{u['id']}", json={'is_admin': False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get('/api/admin/users').status_code, 401)

    def test_password_reset_kills_other_sessions(self):
        admin = admin_client()
        u = make_user()
        c = client_for(u)
        admin.put(f"/api/admin/users/{u['id']}", json={'password': 'Neues-Passwort-9'})
        self.assertEqual(c.get('/api/me').status_code, 401)

    def test_own_password_change_keeps_own_session_only(self):
        u = make_user()
        mine, other = client_for(u), client_for(u)
        r = mine.post('/api/change-password', json={'old_password': u['password'],
                                                    'new_password': 'Ganz-Neues-Passwort-7'})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(mine.get('/api/me').status_code, 200)
        self.assertEqual(other.get('/api/me').status_code, 401)


class ForeignEntriesHeader(unittest.TestCase):
    def test_x_client_header_cannot_widen_view(self):
        role = make_employee()
        other = make_employee()
        admin = admin_client()
        foreign = make_task(admin, role=other)
        u = make_user(employee_role=role, vis_scope='self')
        c = client_for(u, environ={'HTTP_X_CLIENT': 'app'})
        ids = self._ids(c.get('/api/tasks').get_json())
        self.assertNotIn(foreign['id'], ids)

    @staticmethod
    def _ids(payload):
        if isinstance(payload, dict):
            payload = [t for v in payload.values() for t in (v if isinstance(v, list) else [v])]
        return {t['id'] for t in payload if isinstance(t, dict) and 'id' in t}


class Validation(unittest.TestCase):
    def setUp(self):
        self.c = admin_client()
        self.t = make_task(self.c)

    def test_invalid_values_are_rejected_with_400(self):
        for body in ({'status': 'Quatsch'}, {'priority': 'Mega'}, {'role': 'gibt-es-nicht'},
                     {'due_date': '31.12.2026'}, {'estimated_hours': 'abc'},
                     {'estimated_hours': 5000}, {'title': ''}):
            r = self.c.put(f"/api/tasks/{self.t['id']}", json=body)
            self.assertEqual(r.status_code, 400, body)

    def test_create_requires_title_and_valid_enums(self):
        self.assertEqual(self.c.post('/api/tasks', json={'title': ''}).status_code, 400)
        self.assertEqual(self.c.post('/api/tasks', json={'title': 'x', 'status': 'Quatsch'}).status_code, 400)

    def test_valid_values_pass(self):
        r = self.c.put(f"/api/tasks/{self.t['id']}",
                       json={'due_date': '2027-01-31', 'estimated_hours': 4, 'priority': 'Hoch'})
        self.assertEqual(r.status_code, 200)


class TimeEntries(unittest.TestCase):
    def setUp(self):
        self.c = admin_client()
        self.role = make_employee()
        self.t = make_task(self.c, role=self.role)

    def _post(self, **kw):
        body = {'entry_date': '2026-10-01', 'employee_role': self.role,
                'activity_type': 'Abrechenbar'}
        body.update(kw)
        return self.c.post(f"/api/tasks/{self.t['id']}/time-entries", json=body)

    def test_nan_and_infinity_give_400_not_500(self):
        for v in ('NaN', 'nan', 'Infinity', '-inf'):
            self.assertEqual(self._post(hours=v).status_code, 400, v)

    def test_24_00_is_valid_end_of_day(self):
        r = self._post(start_time='00:00', end_time='24:00')
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))

    def test_25_00_is_invalid(self):
        self.assertEqual(self._post(start_time='00:00', end_time='25:00').status_code, 400)

    def test_rounding_to_quarter_hours(self):
        r = self._post(hours='1,1')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['entry']['hours'] if 'entry' in r.get_json() else r.get_json()['hours'], 1.0)

    def test_owner_by_user_id_survives_rename(self):
        admin = admin_client()
        role = make_employee()
        owner = make_user(employee_role=role)
        oc = client_for(owner)
        task = make_task(admin, role=role)
        r = oc.post(f"/api/tasks/{task['id']}/time-entries",
                    json={'entry_date': '2026-10-01', 'employee_role': role,
                          'activity_type': 'Abrechenbar', 'hours': 1})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        entry = r.get_json()
        eid = entry.get('id') or entry['entry']['id']
        admin.put(f"/api/admin/users/{owner['id']}", json={'username': uniq('umbenannt')})
        oc2 = client_for({**owner, 'username': db.get_user(owner['id'])['username']})
        self.assertEqual(oc2.put(f'/api/time-entries/{eid}', json={'hours': 2}).status_code, 200)
        stranger = client_for(make_user())
        self.assertEqual(stranger.put(f'/api/time-entries/{eid}', json={'hours': 3}).status_code, 403)


class DeleteProtection(unittest.TestCase):
    def test_task_with_booked_time_cannot_be_deleted(self):
        admin = admin_client()
        role = make_employee()
        t = make_task(admin, role=role)
        admin.post(f"/api/tasks/{t['id']}/time-entries",
                   json={'entry_date': '2026-10-01', 'employee_role': role,
                         'activity_type': 'Abrechenbar', 'hours': 2})
        r = admin.delete(f"/api/tasks/{t['id']}")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()['code'], 'has_time_entries')
        self.assertIsNotNone(db.get_task(t['id']))

    def test_task_without_time_can_be_deleted_by_admin_only(self):
        admin = admin_client()
        t = make_task(admin)
        self.assertEqual(client_for(make_user()).delete(f"/api/tasks/{t['id']}").status_code, 403)
        self.assertEqual(admin.delete(f"/api/tasks/{t['id']}").status_code, 200)


class Comments(unittest.TestCase):
    def test_only_author_or_admin_may_delete(self):
        admin = admin_client()
        t = make_task(admin)
        author = client_for(make_user())
        r = author.post(f"/api/tasks/{t['id']}/comments", json={'text': 'hallo'})
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        data = r.get_json()
        cid = data.get('id') or data['comment']['id']
        self.assertEqual(client_for(make_user()).delete(f'/api/comments/{cid}').status_code, 403)
        self.assertEqual(author.delete(f'/api/comments/{cid}').status_code, 200)


class EscJsTwins(unittest.TestCase):
    """escJs in core.js und admin.js müssen identisch sein und & ZUERST maskieren."""

    def _body(self, name):
        src = (ROOT / 'static' / name).read_text(encoding='utf-8')
        m = re.search(r'const escJs = s => (.+);', src)
        self.assertIsNotNone(m, name)
        return m.group(1)

    def test_amp_is_escaped_first_and_twins_match(self):
        core, admin = self._body('core.js'), self._body('admin.js')
        self.assertEqual(core, admin)
        self.assertTrue(core.index("'&amp;'") < core.index("\\\\\\\\"))


_PNG_1PX = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk'
            'YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')


class LogoValidation(unittest.TestCase):
    """Logos gehen beim Excel-Export in Pillow, das das Format am Inhalt erkennt —
    zugelassen ist deshalb nur echtes PNG (Pillow-Advisories zu TIFF/FPX/JPEG …)."""

    def test_png_bytes(self):
        import base64
        from export_xlsx import png_bytes
        self.assertIsNotNone(png_bytes(_PNG_1PX))
        tiff = 'data:image/png;base64,' + base64.b64encode(b'II*\x00' + b'\x00' * 64).decode()
        jpeg = 'data:image/png;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0' + b'\x00' * 64).decode()
        for bad in (tiff, jpeg, 'data:image/png;base64,***', 'data:image/tiff;base64,' + _PNG_1PX.split(',')[1],
                    '', None):
            self.assertIsNone(png_bytes(bad), bad)

    def test_logo_routes_reject_non_png(self):
        import base64
        h.get_app()
        c = admin_client()
        tiff = 'data:image/png;base64,' + base64.b64encode(b'II*\x00' + b'\x00' * 64).decode()
        team = db.create_team(uniq('LogoTeam'))['id']
        loc = db.create_location(uniq('LogoOrt'))['id']
        for path, key in ((f'/api/admin/teams/{team}', 'logo'),
                          (f'/api/admin/locations/{loc}', 'logo'),
                          ('/api/admin/appearance', 'company_logo')):
            self.assertEqual(c.put(path, json={key: tiff}).status_code, 400, path)
            self.assertEqual(c.put(path, json={key: _PNG_1PX}).status_code, 200, path)
            self.assertEqual(c.put(path, json={key: ''}).status_code, 200, path)


class CompanyNameValidation(unittest.TestCase):
    def test_company_name_put(self):
        h.get_app()
        c = admin_client()
        r = c.put('/api/admin/appearance', json={'company_name': '  Muster   GmbH '})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['company_name'], 'Muster GmbH')
        self.assertEqual(c.put('/api/admin/appearance', json={'company_name': 'x' * 121}).status_code, 400)
        r = c.put('/api/admin/appearance', json={'company_name': ''})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['company_name'], '')


class ImportZipBomb(unittest.TestCase):
    """openpyxl entpackt sharedStrings.xml beim Öffnen komplett — der Import begrenzt
    deshalb die entpackte Gesamtgröße."""

    def _post(self, blob):
        import io
        return admin_client().post('/api/import/parse', data={'file': (io.BytesIO(blob), 'x.xlsx')},
                                   content_type='multipart/form-data')

    def test_oversized_archive_rejected(self):
        import io
        import zipfile
        from unittest import mock
        import config
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('xl/sharedStrings.xml', b'\x00' * (2 * 1024 * 1024))
        h.get_app()
        with mock.patch.object(config, 'MAX_UNZIPPED_BYTES', 1024 * 1024):
            r = self._post(buf.getvalue())
        self.assertEqual(r.status_code, 400)
        self.assertIn('entpackt', r.get_json()['error'])

    def test_normal_xlsx_still_parses(self):
        import io
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.append(['Titel', 'Kunde'])
        wb.active.append(['Aufgabe A', 'Kunde A'])
        buf = io.BytesIO()
        wb.save(buf)
        h.get_app()
        r = self._post(buf.getvalue())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['rows'][1][:2], ['Aufgabe A', 'Kunde A'])


class BrotliDecoderGuard(unittest.TestCase):
    """CVE-2026-111497 (Brotli-Decoder 1.0.3–1.2.0, Out-of-Bounds-Write). urllib3 — und damit
    requests in ai_classifier/hubspot/offsite — entpackt `br`-Antworten automatisch, sobald
    `Brotli` oder `brotlicffi` importierbar ist. Heute ist keins von beiden installiert; dieser
    Test schlägt fehl, wenn eines in verwundbarer Fassung (direkt oder transitiv) hinzukommt."""

    _MIN_SAFE = {'brotli': (1, 2, 1), 'brotlicffi': (1, 2, 1, 0)}
    _DIST = {'brotli': 'Brotli', 'brotlicffi': 'brotlicffi'}

    @staticmethod
    def _ver(s):
        return tuple(int(x) for x in re.findall(r'\d+', s))

    def test_no_vulnerable_brotli_package(self):
        import importlib.metadata
        import importlib.util
        for mod, minimum in self._MIN_SAFE.items():
            if importlib.util.find_spec(mod) is None:
                continue
            ver = importlib.metadata.version(self._DIST[mod])
            self.assertGreaterEqual(self._ver(ver), minimum,
                                    f'{mod} {ver} ist von CVE-2026-111497 betroffen')

    def test_urllib3_br_decoder_only_with_safe_package(self):
        import importlib.util
        import urllib3.response
        if any(importlib.util.find_spec(m) for m in self._MIN_SAFE):
            return  # Version prüft der Test oben
        self.assertNotIn('br', urllib3.response.HTTPResponse.CONTENT_DECODERS)


if __name__ == '__main__':
    unittest.main()
