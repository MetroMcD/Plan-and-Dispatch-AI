/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Anmeldeseite — aus login.html ausgelagert (Issue #3: CSP ohne Inline-Skripte). */
    document.getElementById('login-form').addEventListener('submit', async e => {
      e.preventDefault();
      const btn = document.getElementById('login-btn');
      const err = document.getElementById('login-error');
      btn.disabled = true;
      err.classList.remove('show');
      try {
        const r = await fetch('/api/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            username: document.getElementById('username').value,
            password: document.getElementById('password').value,
            code: document.getElementById('otp').value,
            remember: document.getElementById('remember').checked,
          }),
        });
        const data = await r.json().catch(() => ({}));
        if (r.ok) {
          // Direktlink (z.B. aus dem Outlook-Add-in) nach der Anmeldung fortsetzen —
          // nur relative Pfade auf die Board-Startseite, nie eine fremde Adresse.
          const next = new URLSearchParams(location.search).get('next') || '';
          window.location = /^\/\?[\w=&%.-]*$/.test(next) ? next : '/';
          return;
        }
        if (data.code === 'otp_required') {
          // Passwort stimmt — jetzt nur noch den zweiten Faktor abfragen
          const fields = document.getElementById('otp-fields');
          if (!fields.hidden) {   // Feld war schon da, aber leer abgeschickt
            err.textContent = data.error;
            err.classList.add('show');
          }
          fields.hidden = false;
          document.getElementById('otp').focus();
          btn.disabled = false;
          return;
        }
        err.textContent = data.error || t('login.failed');
        err.classList.add('show');
      } catch {
        err.textContent = t('login.unreachable');
        err.classList.add('show');
      }
      btn.disabled = false;
    });

    // „Passwort vergessen?" — nur sichtbar, wenn ein Mailkonto eingerichtet ist
    fetch('/api/password/forgot').then(r => r.json())
      .then(d => { document.getElementById('forgot-btn').hidden = !d.available; }).catch(() => {});

    document.getElementById('forgot-btn').addEventListener('click', async () => {
      const btn = document.getElementById('forgot-btn');
      const err = document.getElementById('login-error');
      const info = document.getElementById('forgot-info');
      const login = document.getElementById('username').value.trim();
      const fail = text => { err.textContent = text; err.classList.add('show'); };
      err.classList.remove('show');
      info.textContent = '';
      if (!login) { fail(t('login.forgot_need')); document.getElementById('username').focus(); return; }
      btn.disabled = true;
      try {
        const r = await fetch('/api/password/forgot', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ login }) });
        const data = await r.json().catch(() => ({}));
        if (r.ok) info.textContent = t('login.forgot_sent'); else fail(data.error || t('login.failed'));
      } catch { fail(t('login.unreachable')); }
      btn.disabled = false;
    });
