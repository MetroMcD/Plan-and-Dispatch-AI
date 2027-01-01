/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Benutzereinstellungen → „Zwei Faktoren": Einrichtung, Wiederherstellungscodes,
   App-Passwörter. Ein Bereich (#us-2fa), je nach Stand neu gezeichnet. */

function _tfaBox() { return $('us-2fa'); }

function _tfaError(msg) {
  const el = $('tfa-error');
  if (!el) return;
  el.textContent = msg;
  el.style.display = msg ? '' : 'none';
}

function _tfaPasswordField() {
  return `<div class="form-group"><label for="tfa-pw">${esc(t('pw.current'))}</label>
    <input id="tfa-pw" type="password" autocomplete="current-password"></div>`;
}

const _tfaErrorLine = '<div id="tfa-error" role="alert" style="display:none;font-size:12px;color:#a4262c;"></div>';

async function renderTwoFactor() {
  const s = await api('GET', '/api/me/2fa');
  if (!apiOk(s)) { _tfaBox().innerHTML = `<p>${esc(apiErr(s))}</p>`; return; }
  if (!s.enabled) {
    _tfaBox().innerHTML = `<p>${esc(t('tfa.intro'))}</p>${_tfaPasswordField()}${_tfaErrorLine}
      <button type="button" class="btn btn-save" data-on-click="tfaSetup()">${esc(t('tfa.setup'))}</button>`;
    return;
  }
  const rows = (s.app_passwords || []).map(p => `<li>${esc(p.name)}
      <button type="button" class="btn btn-cancel" data-on-click="tfaRevoke(${Number(p.id)})">${esc(t('tfa.revoke'))}</button></li>`).join('');
  const devices = (s.devices || []).map(d => `<li><span>${esc(d.name)}${d.current ? ` (${esc(t('tfa.dev_current'))})` : ''} –
      ${esc(t('tfa.dev_used', { d: _tfaDate(d.last_used_at || d.created_at) }))}</span>
      <button type="button" class="btn btn-cancel" data-on-click="tfaForgetDevice(${Number(d.id)})">${esc(t('tfa.dev_remove'))}</button></li>`).join('');
  _tfaBox().innerHTML = `<p><strong>${esc(t('tfa.active'))}</strong> ${esc(t('tfa.recovery_left', { n: s.recovery_left }))}</p>
    <h4>${esc(t('tfa.dev_title'))}</h4>
    ${devices ? `<ul>${devices}</ul>` : `<p>${esc(t('tfa.dev_none'))}</p>`}
    <h4>${esc(t('tfa.app_title'))}</h4>
    <p>${esc(t('tfa.app_hint'))}</p>
    <ul>${rows}</ul>
    <div class="form-group"><label for="tfa-app-name">${esc(t('tfa.app_name'))}</label>
      <input id="tfa-app-name" maxlength="60" autocomplete="off"></div>
    ${_tfaPasswordField()}${_tfaErrorLine}
    <button type="button" class="btn btn-save" data-on-click="tfaAppPassword()">${esc(t('tfa.app_create'))}</button>
    <button type="button" class="btn btn-cancel" data-on-click="tfaRenewCodes()">${esc(t('tfa.renew'))}</button>
    <button type="button" class="btn btn-cancel" data-on-click="tfaDisable()">${esc(t('tfa.disable'))}</button>`;
}

async function tfaSetup() {
  const r = await api('POST', '/api/me/2fa/setup', { password: $('tfa-pw').value });
  if (!apiOk(r)) return _tfaError(apiErr(r));
  _tfaBox().innerHTML = `<p>${esc(t('tfa.scan'))}</p>
    ${r.qr ? `<p><img src="${esc(r.qr)}" alt="QR-Code" width="200" height="200"></p>` : ''}
    <p>${esc(t('tfa.manual'))} <code style="user-select:all;word-break:break-all;">${esc(r.secret)}</code></p>
    <div class="form-group"><label for="tfa-code">${esc(t('tfa.code'))}</label>
      <input id="tfa-code" inputmode="numeric" autocomplete="one-time-code"></div>
    ${_tfaErrorLine}
    <button type="button" class="btn btn-save" data-on-click="tfaEnable()">${esc(t('tfa.enable'))}</button>`;
  $('tfa-code').focus();
}

async function tfaEnable() {
  const r = await api('POST', '/api/me/2fa/enable', { code: $('tfa-code').value });
  if (!apiOk(r)) return _tfaError(apiErr(r));
  _tfaShowOnce(t('tfa.codes'), r.recovery_codes.join('\n'));
}

function _tfaDate(iso) {
  return new Date(iso).toLocaleDateString(LANG === 'de' ? 'de-DE' : 'en-GB');
}

async function tfaRenewCodes() {
  const r = await api('POST', '/api/me/2fa/recovery-codes', { password: $('tfa-pw').value });
  if (!apiOk(r)) return _tfaError(apiErr(r));
  _tfaShowOnce(t('tfa.codes_new'), r.recovery_codes.join('\n'));
}

async function tfaForgetDevice(id) {
  if (!confirm(t('tfa.dev_confirm'))) return;
  const r = await api('DELETE', `/api/me/2fa/devices/${id}`);
  if (!apiOk(r)) return _tfaError(apiErr(r));
  renderTwoFactor();   // war es dieses Gerät, führt der 401 zur Anmeldung
}

async function tfaAppPassword() {
  const r = await api('POST', '/api/me/2fa/app-passwords',
                      { name: $('tfa-app-name').value, password: $('tfa-pw').value });
  if (!apiOk(r)) return _tfaError(apiErr(r));
  _tfaShowOnce(t('tfa.app_once'), r.password);
}

/* Geheimnisse, die der Server nur dieses eine Mal nennt */
function _tfaShowOnce(text, secret) {
  _tfaBox().innerHTML = `<p>${esc(text)}</p>
    <pre style="user-select:all;">${esc(secret)}</pre>
    <button type="button" class="btn btn-save" data-on-click="renderTwoFactor()">${esc(t('tfa.done'))}</button>`;
}

async function tfaRevoke(id) {
  if (!confirm(t('tfa.revoke_confirm'))) return;
  const r = await api('DELETE', `/api/me/2fa/app-passwords/${id}`);
  if (!apiOk(r)) return _tfaError(apiErr(r));
  renderTwoFactor();
}

async function tfaDisable() {
  const r = await api('POST', '/api/me/2fa/disable', { password: $('tfa-pw').value });
  if (!apiOk(r)) return _tfaError(apiErr(r));
  renderTwoFactor();
}
