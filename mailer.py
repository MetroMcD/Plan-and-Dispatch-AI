# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versand der Konto-Mails: Microsoft 365 (Graph, OAuth2 Client Credentials), Gmail oder ein
beliebiger Mailserver (beide SMTP). Den Weg wählt der Admin (`cfg['provider']`).

Nur für Konto-Mails (Einladung, Test). Aufgaben- und Kunden-Mails laufen weiter über
`mailto:` im Mail-Programm des Benutzers. flask- und db-frei.
"""
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import quote

import requests

LOGIN_URL = 'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token'
SEND_URL = 'https://graph.microsoft.com/v1.0/users/{sender}/sendMail'
TIMEOUT = 20
EMAIL_RE = re.compile(r'^[^@\s,;<>"]+@[^@\s,;<>"]+\.[^@\s,;<>"]+$')
TENANT_RE = re.compile(r'^[A-Za-z0-9.-]+$')   # landet im URL-Pfad


HOST_RE = re.compile(r'^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$')
PROVIDERS = ('none', 'm365', 'gmail', 'smtp')
SECURITIES = ('starttls', 'ssl', 'none')
GMAIL_HOST, GMAIL_PORT = 'smtp.gmail.com', 587


class MailError(Exception):
    pass


def valid_address(value):
    return bool(EMAIL_RE.match(str(value or '')))


def _detail(response):
    try:
        data = response.json()
        err = data.get('error')
        if isinstance(err, dict):
            return f"{err.get('code', '')}: {err.get('message', '')}"[:300]
        return str(data.get('error_description') or err).split('\r\n')[0][:300]
    except ValueError:
        return f'HTTP {response.status_code}'


def ready(cfg):
    """Sind die Pflichtangaben des gewählten Wegs da?"""
    provider = cfg.get('provider', 'm365')
    if provider == 'm365':
        return all(cfg.get(k) for k in ('tenant', 'client_id', 'client_secret', 'sender'))
    if provider in ('gmail', 'smtp'):   # ohne Benutzer = Relay ohne Anmeldung
        return bool(cfg.get('host') and cfg.get('port') and cfg.get('sender')
                    and (cfg.get('password') or not cfg.get('user')))
    return False


def send(cfg, to, subject, text):
    """cfg: provider (Vorgabe m365) und dessen Angaben, siehe ready(). Wirft MailError mit Klartext."""
    if not ready(cfg):
        raise MailError('Das Mailkonto ist nicht vollständig eingerichtet.')
    (_send_graph if cfg.get('provider', 'm365') == 'm365' else _send_smtp)(cfg, to, subject, text)


def _send_smtp(cfg, to, subject, text):
    security = cfg.get('security') or 'starttls'
    if security == 'none' and cfg.get('user'):
        raise MailError('Ohne Verschlüsselung wird kein Passwort übertragen. '
                        'STARTTLS oder SSL/TLS wählen oder den Benutzernamen leer lassen.')
    msg = EmailMessage()
    msg['From'], msg['To'], msg['Subject'] = cfg['sender'], to, subject
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=cfg['sender'].rsplit('@', 1)[-1])
    msg['Auto-Submitted'] = 'auto-generated'
    msg.set_content(text)
    where = f"{cfg['host']}:{cfg['port']}"
    tls = ssl.create_default_context()   # prüft Zertifikat und Servername
    try:
        server = (smtplib.SMTP_SSL(cfg['host'], cfg['port'], timeout=TIMEOUT, context=tls)
                  if security == 'ssl' else smtplib.SMTP(cfg['host'], cfg['port'], timeout=TIMEOUT))
        with server:
            if security == 'starttls':
                server.starttls(context=tls)
            if cfg.get('user'):
                _one_auth_method(server)
                server.login(cfg['user'], cfg['password'])
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        hint = ' Gmail braucht ein App-Passwort, nicht das Kontopasswort.' if cfg['provider'] == 'gmail' else ''
        raise MailError(f'Anmeldung am Mailserver abgelehnt — {_smtp_text(e.smtp_code, e.smtp_error)}.{hint}') from e
    except smtplib.SMTPRecipientsRefused as e:
        code, text = next(iter(e.recipients.values()), (0, b''))
        raise MailError(f'Empfänger abgelehnt — {_smtp_text(code, text)}') from e
    except smtplib.SMTPResponseException as e:
        raise MailError(f'Senden abgelehnt — {_smtp_text(e.smtp_code, e.smtp_error)}') from e
    except smtplib.SMTPNotSupportedError as e:
        raise MailError(f'Der Mailserver {where} unterstützt die gewählte Verschlüsselung oder Anmeldung nicht.') from e
    except ssl.SSLCertVerificationError as e:
        raise MailError(f'Das Zertifikat von {where} ist nicht gültig ({e.verify_message}).') from e
    except ssl.SSLError as e:
        raise MailError(f'Verschlüsselung mit {where} fehlgeschlagen. Passen Port und Verschlüsselung zusammen?') from e
    except smtplib.SMTPServerDisconnected as e:
        raise MailError(f'Der Mailserver {where} hat die Verbindung unerwartet beendet.') from e
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(f'Mailserver {where} nicht erreichbar ({type(e).__name__}).') from e
    except UnicodeError as e:
        raise MailError('Benutzername oder Passwort enthält Zeichen, die der Mailversand nicht übertragen kann.') from e


def _one_auth_method(server):
    """Nur ein Anmeldeverfahren anbieten. smtplib.login() probiert nach einer Ablehnung das nächste
    Verfahren; Gmail hat die Verbindung nach „535 Username and Password not accepted“ aber schon
    geschlossen — aus dem falschen Passwort wurde so SMTPServerDisconnected („nicht erreichbar“)."""
    server.ehlo_or_helo_if_needed()
    offered = str(server.esmtp_features.get('auth', '')).upper().split()
    first = next((m for m in ('PLAIN', 'LOGIN') if m in offered), None)
    if first:
        server.esmtp_features['auth'] = first


def _smtp_text(code, raw):
    text = raw.decode('utf-8', 'replace') if isinstance(raw, bytes) else str(raw or '')
    return f"{code} {' '.join(text.split())}"[:300].rstrip(' .')


def _send_graph(cfg, to, subject, text):
    if not TENANT_RE.match(cfg['tenant']):
        raise MailError('Ungültige Mandanten-ID.')
    try:
        r = requests.post(LOGIN_URL.format(tenant=cfg['tenant']), data={
            'grant_type': 'client_credentials', 'client_id': cfg['client_id'],
            'client_secret': cfg['client_secret'],
            'scope': 'https://graph.microsoft.com/.default'},
            timeout=TIMEOUT, allow_redirects=False)
        if r.status_code != 200:
            raise MailError(f'Anmeldung bei Microsoft fehlgeschlagen — {_detail(r)}')
        token = r.json().get('access_token')
        r = requests.post(SEND_URL.format(sender=quote(cfg['sender'], safe='@')), json={
            'message': {'subject': subject, 'body': {'contentType': 'Text', 'content': text},
                        'toRecipients': [{'emailAddress': {'address': to}}]},
            'saveToSentItems': False},
            headers={'Authorization': f'Bearer {token}'},
            timeout=TIMEOUT, allow_redirects=False)
        if r.status_code != 202:
            raise MailError(f'Senden abgelehnt — {_detail(r)}')
    except requests.RequestException as e:
        raise MailError(f'Microsoft nicht erreichbar ({type(e).__name__}).') from e
