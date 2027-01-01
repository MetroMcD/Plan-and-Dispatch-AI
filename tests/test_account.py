# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v2.208: Einladungslink, Zwei-Faktor-Anmeldung, App-Passwörter, Mailkonto."""
from tests import _helpers as h  # noqa: F401  — muss zuerst importiert werden
import base64
import time
import unittest
from unittest import mock

import account
import auth
import db
import mailer
import twofa


def next_code(secret, offset=0):
    return twofa.code_at(secret, int(time.time() // twofa.STEP) + offset)


class Totp(unittest.TestCase):
    def test_rfc6238_vector_and_window(self):
        secret = base64.b32encode(b'12345678901234567890').decode()
        self.assertEqual(twofa.code_at(secret, 59 // 30), '287082')
        self.assertEqual(twofa.matching_step(secret, '287 082', now=59), 1)
        self.assertIsNone(twofa.matching_step(secret, '287082', now=200))
        self.assertIsNone(twofa.matching_step(secret, '²87082', now=59))


class TwoFactor(unittest.TestCase):
    def setUp(self):
        auth._fail_state.clear()
        self.user = h.make_user()
        self.c = h.client_for(self.user)
        r = self.c.post('/api/me/2fa/setup', json={'password': h.PASSWORD})
        self.assertEqual(r.status_code, 200)
        self.secret = r.get_json()['secret']
        r = self.c.post('/api/me/2fa/enable', json={'code': next_code(self.secret, -1)})
        self.assertEqual(r.status_code, 200)
        self.recovery = r.get_json()['recovery_codes']

    def login(self, client=None, password=h.PASSWORD, **extra):
        client = client or h.get_app().test_client()
        return client.post('/api/login', json={'username': self.user['username'],
                                               'password': password, **extra})

    def test_login_needs_code_which_works_only_once(self):
        r = self.login()
        self.assertEqual((r.status_code, r.get_json()['code']), (401, 'otp_required'))
        code = next_code(self.secret)
        self.assertEqual(self.login(code=code).status_code, 200)
        self.assertEqual(self.login(code=code).get_json()['code'], 'otp_invalid')

    def test_secret_not_stored_or_returned_in_clear(self):
        row = db.get_user(self.user['id'])
        self.assertNotIn(self.secret, row['totp_secret'])
        a = h.admin_client()
        listing = a.get('/api/admin/users').get_data(as_text=True)
        changed = a.put(f"/api/admin/users/{self.user['id']}", json={'may_plan': True})
        for text in (listing, changed.get_data(as_text=True)):
            self.assertNotIn('totp_secret', text)

    def test_wrong_codes_lock_even_with_right_password(self):
        for _ in range(5):
            self.assertEqual(self.login(code='000000x').status_code, 401)
        self.assertEqual(self.login(code=next_code(self.secret)).status_code, 429)

    def test_recovery_code_single_use(self):
        self.assertEqual(self.login(code=self.recovery[0].upper()).status_code, 200)
        self.assertEqual(self.login(code=self.recovery[0]).status_code, 401)

    def test_trusted_device_until_session_version_changes(self):
        c = h.get_app().test_client()
        self.assertEqual(self.login(c, code=next_code(self.secret), remember=True).status_code, 200)
        c.post('/api/logout')
        self.assertEqual(self.login(c).status_code, 200)
        c.post('/api/logout')
        db.bump_session_version(self.user['id'])
        self.assertEqual(self.login(c).get_json()['code'], 'otp_required')

    def test_app_password_web_and_outlook(self):
        r = self.c.post('/api/me/2fa/app-passwords',
                        json={'name': 'iPhone', 'password': h.PASSWORD})
        self.assertEqual(r.status_code, 201)
        app_pw = r.get_json()['password']
        self.assertEqual(self.login(password=app_pw).status_code, 200)
        db.set_settings({'outlook_enabled': '1'})
        outlook = lambda pw: h.get_app().test_client().post(
            '/api/outlook/login', json={'username': self.user['username'], 'password': pw})
        self.assertEqual(outlook(h.PASSWORD).status_code, 403)
        self.assertEqual(outlook(app_pw).status_code, 201)
        token_id = self.c.get('/api/me/2fa').get_json()['app_passwords'][0]['id']
        self.assertEqual(self.c.delete(f'/api/me/2fa/app-passwords/{token_id}').status_code, 200)
        self.assertEqual(self.login(password=app_pw).status_code, 401)

    def test_changes_need_password_and_admin_can_reset(self):
        self.assertEqual(self.c.post('/api/me/2fa/disable', json={'password': 'x'}).status_code, 400)
        a = h.admin_client()
        self.assertEqual(a.delete(f"/api/admin/users/{self.user['id']}/2fa").status_code, 200)
        self.assertEqual(self.c.get('/api/me').status_code, 401)   # Sitzung beendet
        self.assertEqual(self.login().status_code, 200)

    def test_remembered_device_can_be_signed_out_alone(self):
        ua = 'Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537 Chrome/140.0 Safari/537'
        laptop = h.get_app().test_client()
        laptop.environ_base['HTTP_USER_AGENT'] = ua
        r = self.login(laptop, code=next_code(self.secret), remember=True)
        self.assertEqual(r.status_code, 200)
        phone = h.get_app().test_client()
        self.assertEqual(self.login(phone, code=self.recovery[0], remember=True).status_code, 200)
        devices = laptop.get('/api/me/2fa').get_json()['devices']
        self.assertEqual([(d['name'], d['current']) for d in devices][0], ('Chrome · Windows', True))
        self.assertEqual(len(devices), 2)
        other = h.client_for(h.make_user())
        url = f"/api/me/2fa/devices/{devices[0]['id']}"
        self.assertEqual(other.delete(url).status_code, 404)
        self.assertEqual(phone.delete(url).status_code, 200)
        self.assertEqual(laptop.get('/api/me').status_code, 401)
        self.assertEqual(self.login(laptop).get_json()['code'], 'otp_required')
        self.assertEqual(phone.get('/api/me').status_code, 200)
        self.assertEqual(self.c.get('/api/me').status_code, 200)

    def test_own_session_survives_disable_on_remembered_device(self):
        c = h.get_app().test_client()
        self.login(c, code=next_code(self.secret), remember=True)
        self.assertEqual(c.post('/api/me/2fa/disable', json={'password': h.PASSWORD}).status_code, 200)
        self.assertEqual(c.get('/api/me').status_code, 200)

    def test_new_recovery_codes_replace_old(self):
        url = '/api/me/2fa/recovery-codes'
        self.assertEqual(self.c.post(url, json={'password': 'x'}).status_code, 400)
        codes = self.c.post(url, json={'password': h.PASSWORD}).get_json()['recovery_codes']
        self.assertEqual(len(codes), 10)
        self.assertEqual(self.login(code=self.recovery[1]).status_code, 401)
        self.assertEqual(self.login(code=codes[0]).status_code, 200)

    def test_read_only_user_may_manage_own_2fa(self):
        user = h.make_user(read_only=1)
        r = h.client_for(user).post('/api/me/2fa/setup', json={'password': h.PASSWORD})
        self.assertEqual(r.status_code, 200)


class Invite(unittest.TestCase):
    def setUp(self):
        h.get_app()
        self.admin = h.admin_client()
        r = self.admin.put('/api/admin/mail-settings', json={
            'tenant_id': 'contoso.onmicrosoft.com', 'client_id': 'abc', 'client_secret': 'geheim',
            'sender': 'app@contoso.com', 'public_url': 'https://dispatch.contoso.com/'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()['ready'])
        self.assertNotIn('geheim', r.get_data(as_text=True))
        self.assertNotIn('geheim', db.get_settings()['mail_client_secret'])
        self.sent = []
        patch = mock.patch.object(mailer, 'send', lambda cfg, to, s, t: self.sent.append((to, t)))
        patch.start()
        self.addCleanup(patch.stop)

    def invite(self):
        name = h.uniq('neu')
        r = self.admin.post('/api/admin/users', json={'username': name, 'email': f'{name}@contoso.com', 'invite': True})
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        link = next(line for line in self.sent[-1][1].splitlines() if '/invite#' in line)
        self.assertTrue(link.startswith('https://dispatch.contoso.com/invite#'))
        return name, link.split('#')[1], r.get_json()['id']

    def test_link_sets_password_exactly_once(self):
        name, token, _ = self.invite()
        c = h.get_app().test_client()
        self.assertEqual(c.get('/invite').status_code, 200)
        self.assertEqual(c.post('/api/invite/check', json={'token': token}).get_json()['username'], name)
        accept = lambda pw: c.post('/api/invite/accept', json={'token': token, 'password': pw})
        self.assertEqual(accept('kurz').status_code, 400)
        self.assertEqual(accept('Neues-Passwort-7').status_code, 200)
        self.assertEqual(accept('Anderes-Passwort-8').status_code, 404)
        r = c.post('/api/login', json={'username': name, 'password': 'Neues-Passwort-7'})
        self.assertEqual(r.status_code, 200)

    def test_resend_expiry_and_email_change_kill_old_links(self):
        _, first, uid = self.invite()
        check = lambda t: h.get_app().test_client().post('/api/invite/check', json={'token': t}).status_code
        self.assertEqual(self.admin.post(f'/api/admin/users/{uid}/invite').status_code, 200)
        self.assertEqual(check(first), 404)
        second = self.sent[-1][1].split('#')[1].split()[0]
        self.assertEqual(check(second), 200)
        self.admin.put(f'/api/admin/users/{uid}', json={'email': 'x@contoso.com'})
        self.assertEqual(check(second), 404)
        _, third, _ = self.invite()
        with db.get_conn() as conn:
            conn.execute("UPDATE auth_tokens SET expires_at='2000-01-01' WHERE kind='invite'")
            conn.commit()
        self.assertEqual(check(third), 404)

    def test_send_failure_keeps_user_and_reports(self):
        def boom(*a):
            raise mailer.MailError('Senden abgelehnt')
        with mock.patch.object(mailer, 'send', boom):
            name = h.uniq('neu')
            r = self.admin.post('/api/admin/users', json={
                'username': name, 'email': 'a@contoso.com', 'invite': True})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()['invite_error'], 'Senden abgelehnt')

    def test_link_works_despite_stale_session_or_forced_password_change(self):
        for stale in (True, False):
            user = h.make_user(email='a@contoso.com')
            c = h.client_for(user)
            self.assertEqual(self.admin.post(f"/api/admin/users/{user['id']}/invite").status_code, 200)
            token = self.sent[-1][1].split('#')[1].split()[0]
            if stale:
                db.bump_session_version(user['id'])
            else:
                db.update_user(user['id'], {'must_change_password': 1})
            self.assertEqual(c.get('/invite').status_code, 200)
            self.assertEqual(c.post('/api/invite/check', json={'token': token}).status_code, 200)
            r = c.post('/api/invite/accept', json={'token': token, 'password': 'Neues-Passwort-7'})
            self.assertEqual(r.status_code, 200)

    def test_mail_in_language_of_inviting_admin(self):
        self.admin = h.client_for(h.make_user(is_admin=True, language='de'))
        self.invite()
        self.assertIn('Passwort festlegen', self.sent[-1][1])

    def test_expired_tokens_are_removed(self):
        user = h.make_user()
        db.add_auth_token(user['id'], 'trusted', 'alt', expires_at='2000-01-01')
        db.add_auth_token(user['id'], 'trusted', 'neu', expires_at='2999-01-01')
        self.assertEqual(len(db.get_auth_tokens(user['id'], 'trusted')), 1)

    def forgot(self, login):
        with mock.patch.object(account, '_in_background', lambda fn, *a: fn(*a)):
            return h.get_app().test_client().post('/api/password/forgot', json={'login': login})

    def test_forgot_password(self):
        account._reset_times.clear()
        user = h.make_user(email=h.uniq('wer') + '@contoso.com')
        mail = db.get_user(user['id'])['email']
        known, unknown = self.forgot(mail.upper()), self.forgot('gibtsnicht')
        self.assertEqual((known.status_code, known.data), (unknown.status_code, unknown.data))
        self.assertEqual([to for to, _ in self.sent], [mail])
        token = self.sent[0][1].split('#')[1].split()[0]
        c = h.get_app().test_client()
        for _ in range(5):
            c.post('/api/login', json={'username': user['username'], 'password': 'falsch'})
        r = c.post('/api/invite/accept', json={'token': token, 'password': 'Neues-Passwort-7'})
        self.assertEqual(r.status_code, 200)
        r = c.post('/api/login', json={'username': user['username'], 'password': 'Neues-Passwort-7'})
        self.assertEqual(r.status_code, 200)   # Sperre aufgehoben
        r = c.post('/api/invite/accept', json={'token': token, 'password': 'Neues-Passwort-8'})
        self.assertEqual(r.status_code, 404)

    def test_forgot_limits_and_shared_address(self):
        account._reset_times.clear()
        user = h.make_user(email='eins@contoso.com')
        for _ in range(5):
            self.assertEqual(self.forgot(user['username']).status_code, 200)
        self.assertEqual(len(self.sent), 3)
        h.make_user(email='doppelt@contoso.com')
        h.make_user(email='doppelt@contoso.com')
        self.forgot('doppelt@contoso.com')
        self.assertEqual(len(self.sent), 3)
        for _ in range(4):
            self.forgot('x')
        self.assertEqual(self.forgot('x').status_code, 429)
        account._reset_times.clear()

    def test_forgot_hidden_without_mail_account(self):
        c = h.get_app().test_client()
        self.assertTrue(c.get('/api/password/forgot').get_json()['available'])
        db.set_settings({'mail_sender': ''})
        self.assertFalse(c.get('/api/password/forgot').get_json()['available'])

    def test_mail_settings_admin_only(self):
        c = h.client_for(h.make_user())
        self.assertEqual(c.get('/api/admin/mail-settings').status_code, 403)


class Graph(unittest.TestCase):
    CFG = {'tenant': 't', 'client_id': 'c', 'client_secret': 's', 'sender': 'a@b.de'}

    def test_send_and_error_text(self):
        token = mock.Mock(status_code=200, json=lambda: {'access_token': 'T'})
        ok = mock.Mock(status_code=202)
        with mock.patch.object(mailer.requests, 'post', side_effect=[token, ok]) as post:
            mailer.send(self.CFG, 'x@y.de', 'S', 'B')
        self.assertIn('/users/a@b.de/sendMail', post.call_args_list[1][0][0])
        self.assertEqual(post.call_args_list[1][1]['headers']['Authorization'], 'Bearer T')
        denied = mock.Mock(status_code=403, json=lambda: {'error': {'code': 'ErrorAccessDenied',
                                                                    'message': 'nein'}})
        with mock.patch.object(mailer.requests, 'post', side_effect=[token, denied]):
            with self.assertRaisesRegex(mailer.MailError, 'ErrorAccessDenied'):
                mailer.send(self.CFG, 'x@y.de', 'S', 'B')


class Smtp(unittest.TestCase):
    CFG = {'provider': 'smtp', 'host': 'smtp.b.de', 'port': 587, 'security': 'starttls',
           'user': 'u', 'password': 'p', 'sender': 'a@b.de'}

    def send(self, server=None, cls='SMTP', **cfg):
        server = server or mock.MagicMock()
        server.__enter__.return_value = server
        with mock.patch.object(mailer.smtplib, cls, return_value=server) as ctor:
            mailer.send({**self.CFG, **cfg}, 'x@y.de', 'Grüße', 'Text')
        return ctor, server

    def test_starttls_before_login(self):
        ctor, server = self.send()
        self.assertEqual(ctor.call_args[0], ('smtp.b.de', 587))
        self.assertEqual([c[0] for c in server.method_calls if c[0] in ('starttls', 'login', 'send_message')],
                         ['starttls', 'login', 'send_message'])
        self.assertTrue(server.starttls.call_args[1]['context'].check_hostname)
        msg = server.send_message.call_args[0][0]
        self.assertEqual((msg['From'], msg['To'], msg['Subject']), ('a@b.de', 'x@y.de', 'Grüße'))

    def test_ssl_and_relay(self):
        _, server = self.send(cls='SMTP_SSL', security='ssl', port=465)
        server.starttls.assert_not_called()
        _, server = self.send(security='none', user='', password='', port=25)
        server.login.assert_not_called()

    def test_no_password_without_encryption(self):
        with self.assertRaisesRegex(mailer.MailError, 'Verschlüsselung'):
            self.send(security='none')

    def test_errors_in_plain_words(self):
        for exc, text in ((mailer.smtplib.SMTPAuthenticationError(535, b'5.7.8 bad'), 'App-Passwort'),
                          (UnicodeEncodeError('ascii', 'ü', 0, 1, 'x'), 'Zeichen')):
            server = mock.MagicMock()
            server.login.side_effect = exc
            with self.assertRaisesRegex(mailer.MailError, text):
                self.send(server, provider='gmail')
        with mock.patch.object(mailer.smtplib, 'SMTP', side_effect=TimeoutError()):
            with self.assertRaisesRegex(mailer.MailError, 'nicht erreichbar'):
                mailer.send(self.CFG, 'x@y.de', 'S', 'B')
        server = mock.MagicMock()
        server.send_message.side_effect = mailer.smtplib.SMTPServerDisconnected('closed')
        with self.assertRaisesRegex(mailer.MailError, 'Verbindung unerwartet beendet'):
            self.send(server)

    def test_one_auth_method(self):
        # Gmail schließt nach einer abgelehnten Anmeldung; ein zweiter Versuch hätte die 535 verdeckt
        server = mock.MagicMock()
        server.esmtp_features = {'auth': ' LOGIN PLAIN XOAUTH2 PLAIN-CLIENTTOKEN OAUTHBEARER XOAUTH'}
        self.send(server, provider='gmail')
        self.assertEqual(server.esmtp_features['auth'], 'PLAIN')
        server.esmtp_features = {'auth': 'LOGIN CRAM-MD5'}
        self.send(server)
        self.assertEqual(server.esmtp_features['auth'], 'LOGIN')


class MailProvider(unittest.TestCase):
    URL = '/api/admin/mail-settings'

    def setUp(self):
        h.get_app()
        self.admin = h.admin_client()
        with db.get_conn() as conn:
            conn.execute("DELETE FROM settings WHERE key LIKE 'mail\\_%' ESCAPE '\\'")
            conn.commit()
        self.addCleanup(db.set_settings, {'mail_provider': '', 'mail_client_id': ''})
        self.put(public_url='https://dispatch.contoso.com')

    def put(self, status=200, **body):
        r = self.admin.put(self.URL, json=body)
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r.get_json()

    def cfg(self):
        with h.get_app().app_context():
            return account.mail_config(), account.m365_config()

    def test_nothing_chosen_then_gmail(self):
        self.assertEqual(self.put()['provider'], 'none')
        self.assertFalse(self.put()['ready'])
        s = self.put(provider='gmail', gmail_user='a@gmail.com', gmail_password='abcd efgh ijkl mnop')
        self.assertTrue(s['ready'] and s['has_gmail_password'])
        self.assertNotIn('abcdefghijklmnop', str(s) + db.get_settings()['mail_gmail_password'])
        cfg = self.cfg()[0]
        self.assertEqual((cfg['host'], cfg['password'], cfg['sender']),
                         ('smtp.gmail.com', 'abcdefghijklmnop', 'a@gmail.com'))

    def test_switching_keeps_microsoft_for_calendar(self):
        self.put(tenant_id='t.de', client_id='cid', client_secret='s', sender='a@b.de')
        self.assertEqual(self.put()['provider'], 'm365')          # Bestand ohne Auswahl
        self.put(provider='smtp', smtp_host='mail.b.de', smtp_sender='a@b.de')
        mail, ms = self.cfg()
        self.assertEqual((mail['provider'], mail['port'], ms['client_secret']), ('smtp', 587, 's'))

    def test_password_is_dropped_when_server_changes(self):
        base = dict(provider='smtp', smtp_host='mail.b.de', smtp_user='u', smtp_sender='a@b.de')
        self.assertTrue(self.put(**base, smtp_password=' ge heim ')['ready'])
        self.assertEqual(self.cfg()[0]['password'], ' ge heim ')
        self.assertTrue(self.put(**base)['has_smtp_password'])     # leer = behalten
        self.assertFalse(self.put(**{**base, 'smtp_host': 'mail.fremd.de'})['has_smtp_password'])

    def test_validation(self):
        for bad in ({'provider': 'x'}, {'smtp_host': 'https://a.de/x'}, {'smtp_port': '0'}, {'smtp_port': 'abc'},
                    {'smtp_security': 'x'}, {'gmail_user': 'kein'}, {'smtp_sender': 'a b@c.de'},
                    {'provider': 'smtp', 'smtp_security': 'none', 'smtp_user': 'u'}):
            self.put(400, **bad)

    def test_guide_links_hit_a_heading(self):
        import re
        from pathlib import Path
        import helpkb
        js = Path('static/i18n.js').read_text(encoding='utf-8')
        anchors = re.findall(r"'adm\.guide\.\w+_anchor': '([^']+)'", js)
        self.assertEqual(len(anchors), 8)
        have = {helpkb.slug(x) for f in ('admin-handbuch.md', 'admin-handbuch.en.md')
                for x in re.findall(r'^### (.+)$', (helpkb.help_dir() / f).read_text(encoding='utf-8'), re.M)}
        self.assertEqual([a for a in anchors if a not in have], [])

    def test_secrets_stay_out_of_export_and_db_view(self):
        self.assertTrue({'mail_gmail_password', 'mail_smtp_password'} <= db._DB_SECRET_SETTINGS)


if __name__ == '__main__':
    unittest.main()
