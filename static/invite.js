/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Einladungslink: Token steht im Fragment (#…) und geht nur per POST an den Server. */
(function () {
  const token = location.hash.slice(1);
  history.replaceState(null, '', '/invite');   // nicht im Verlauf stehen lassen
  const el = id => document.getElementById(id);
  const fail = text => { el('invite-error').textContent = text; el('invite-error').classList.add('show'); };
  async function post(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                  body: JSON.stringify(body) });
    const data = await r.json().catch(() => ({}));
    return { ok: r.ok, data };
  }

  post('/api/invite/check', { token }).then(({ ok, data }) => {
    if (!ok) { fail(data.error || t('login.failed')); el('invite-intro').hidden = true; return; }
    el('username').value = data.username;
    el('invite-fields').hidden = false;
    el('pw-a').focus();
  }).catch(() => fail(t('login.unreachable')));

  el('invite-form').addEventListener('submit', async e => {
    e.preventDefault();
    el('invite-error').classList.remove('show');
    if (el('pw-a').value !== el('pw-b').value) return fail(t('pw.mismatch'));
    el('invite-btn').disabled = true;
    try {
      const { ok, data } = await post('/api/invite/accept', { token, password: el('pw-a').value });
      if (ok) { window.location = '/login'; return; }
      fail(data.error || t('login.failed'));
    } catch { fail(t('login.unreachable')); }
    el('invite-btn').disabled = false;
  });
})();
