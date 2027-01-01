/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Helpers ─────────────────────────────────────────────────────────────── */
const $ = id => document.getElementById(id);
// Escapt auch Anführungszeichen — Werte landen in HTML-Attributen (value="…")
const esc = s => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
                                .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
// Für JS-String-Argumente in data-on-*-Attributen (static/events.js; Backslash-Escaping statt HTML-Entities).
// & zuerst escapen — sonst decodiert der HTML-Attribut-Parser ein eingegebenes
// "&#39;" zu einem echten Anführungszeichen, bevor JS den String sieht (Zwilling
// core.js, s. dortiger Kommentar — Audit 2026-10).
const escJs = s => String(s ?? '').replace(/&/g,'&amp;').replace(/\\/g,'\\\\').replace(/'/g,"\\'").replace(/"/g,'&quot;').replace(/</g,'\\x3C');

async function api(method, path, body) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  if (r.status === 401) { window.location = '/login'; return {}; }
  if (r.status === 403) { window.location = '/'; return {}; }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

function showMsg(id, text, ok) {
  const el = $(id);
  el.textContent = text;
  el.className = 'msg ' + (ok ? 'ok' : 'error');
  if (ok) setTimeout(() => { el.className = 'msg'; }, 4000);
}

/* ── Tabs ────────────────────────────────────────────────────────────────── */
/* Alle Bereiche der Admin-Seite — einzige Stelle (switchTab + Deep-Link). Neuer Bereich:
   hier eintragen, dazu Knopf in der Navigation (`.adm-nav`) und `#tab-<name>`. */
const ADMIN_TABS = ['users', 'employees', 'org', 'absence', 'budget', 'projects', 'ai', 'aiskills', 'agents', 'hubspot', 'system', 'report', 'backup', 'db'];
/* Alte Adressen (vor Issue #27) → neuer Bereich. „system“ bleibt: dort steht das Erscheinungsbild. */
const ADMIN_TAB_ALIASES = { 'api-keys': 'hubspot', apidoc: 'hubspot', settings: 'budget', milestones: 'projects',
  budget_rules: 'budget', times: 'budget', tickets: 'projects', numbers: 'projects', integrations: 'hubspot', appearance: 'system' };
let _admTab = 'users';
let _admSpy = null;

function switchTab(tab) {
  _admTab = tab;
  document.body.classList.toggle('db-wide', tab === 'db');
  document.body.classList.toggle('emp-wide', tab === 'employees' || tab === 'users');
  document.querySelectorAll('.adm-nav .tab').forEach(b => {
    const on = b.dataset.tab === tab;
    b.classList.toggle('active', on);
    if (on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  ADMIN_TABS.forEach(t => $('tab-' + t).classList.toggle('hidden', t !== tab));
  try { history.replaceState(null, '', '#' + tab); } catch (e) { /* Hash ist nur Komfort */ }
  window.scrollTo(0, 0);
  _buildAdmSections(tab);
  if (tab === 'ai') { loadHelpGaps(); loadGuardLog(); }
}

/* Abschnitte des aktiven Bereichs = seine Karten mit Überschrift; erscheinen eingerückt
   unter dem Navigationseintrag (nur ab zwei Karten). Klick springt, Scroll-Spy markiert. */
function _buildAdmSections(tab) {
  if (_admSpy) { _admSpy.disconnect(); _admSpy = null; }
  document.querySelectorAll('.adm-sub').forEach(el => { el.innerHTML = ''; el.classList.remove('has-items'); });
  const host = document.querySelector('.adm-sub[data-sub="' + tab + '"]');
  const pane = $('tab-' + tab);
  if (!host || !pane) return;
  const cards = [...pane.querySelectorAll('.card')].filter(c => c.querySelector('h2') && c.querySelector('h2').textContent.trim());
  if (cards.length < 2) return;
  host.innerHTML = cards.map((c, i) => {
    c.id = c.id || 'sec-' + tab + '-' + i;
    const h = c.querySelector('h2');
    return `<a href="#${esc(c.id)}" data-sec="${esc(c.id)}" data-on-click="return _admGoto('${escJs(c.id)}')">${esc(h.textContent.trim())}</a>`;
  }).join('');
  host.classList.add('has-items');
  if (!('IntersectionObserver' in window)) return;
  const links = [...host.querySelectorAll('a')];
  const vis = new Set();
  const mark = () => {
    const first = cards.find(c => vis.has(c.id));
    links.forEach(a => {
      const on = !!first && a.dataset.sec === first.id;
      a.classList.toggle('is-current', on);
      if (on) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current');
    });
  };
  _admSpy = new IntersectionObserver(es => {
    es.forEach(e => { if (e.isIntersecting) vis.add(e.target.id); else vis.delete(e.target.id); });
    mark();
  }, { rootMargin: '-64px 0px -60% 0px' });
  cards.forEach(c => _admSpy.observe(c));
}

function _admGoto(id) {
  const c = $(id);
  if (!c) return false;
  c.scrollIntoView({ block: 'start' });   // weich/ruckfrei regelt html{scroll-behavior} + prefers-reduced-motion
  const h = c.querySelector('h2');
  if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
  return false;
}

/* ── AI-Wächter: Prompt-Injection-Prüfung (prompt_guard.py) ────────────────── */
async function loadGuardLog() {
  try {
    const s = await api('GET', '/api/admin/ai-settings');
    $('guard-mode').value = s.prompt_guard_mode || 'block';
    $('guard-llm').value  = s.prompt_guard_llm || 'gray';
    const d = await api('GET', '/api/admin/ai-guard-log');
    const rows = d.rows || [];
    $('guard-stats').textContent = t('adm.guard.stats', { total: d.total || 0 });
    $('guard-list').innerHTML = rows.length
      ? `<table><thead><tr><th>${esc(t('adm.hb.col_date'))}</th><th>${esc(t('adm.guard.col_action'))}</th>`
        + `<th>${esc(t('adm.guard.col_source'))}</th><th>${esc(t('adm.guard.col_hits'))}</th>`
        + `<th>${esc(t('adm.guard.col_excerpt'))}</th></tr></thead><tbody>`
        + rows.map(r => `<tr><td>${esc(r.created_at.slice(0, 16).replace('T', ' '))}</td>`
            + `<td>${esc(t('adm.guard.act_' + r.action))}</td>`
            + `<td>${esc(r.source || '—')}${r.username ? ' · ' + esc(r.username) : ''}</td>`
            + `<td>${esc(r.hits)} (${esc(Number(r.score || 0).toFixed(2))})</td>`
            + `<td>${esc(r.excerpt)}</td></tr>`).join('')
        + '</tbody></table>'
      : `<p class="hint">${esc(t('adm.guard.empty'))}</p>`;
  } catch (e) { showMsg('guard-msg', e.message, false); }
}

async function saveGuardSettings() {
  try {
    await api('PUT', '/api/admin/ai-settings', {
      prompt_guard_mode: $('guard-mode').value,
      prompt_guard_llm:  $('guard-llm').value,
    });
    showMsg('guard-msg', t('adm.guard.saved'), true);
  } catch (e) { showMsg('guard-msg', e.message, false); }
}

async function clearGuardLog() {
  if (!confirm(t('adm.guard.clear_confirm'))) return;
  try { await api('DELETE', '/api/admin/ai-guard-log'); loadGuardLog(); showMsg('guard-msg', t('adm.guard.cleared'), true); }
  catch (e) { showMsg('guard-msg', e.message, false); }
}

/* ── Hilfe-Assistent: Fragen ohne passende Antwort (Doku-Lücken) ──────────── */
async function loadHelpGaps() {
  try {
    const d = await api('GET', '/api/admin/help-questions');
    const st = d.stats || {};
    $('hb-stats').textContent = t('adm.hb.stats', { total: st.total || 0, open: st.unanswered || 0,
                                                    reported: st.reported || 0 });
    const hs = await api('GET', '/api/admin/help-settings');
    $('hb-mail').checked = !!hs.help_feedback_mail;
    $('hb-mail-hint').textContent = t('adm.hb.mail_hint', { email: hs.email || '' });
    const rows = d.rows || [];
    $('hb-list').innerHTML = rows.length
      ? `<table><thead><tr><th>${esc(t('adm.hb.col_date'))}</th><th>${esc(t('adm.hb.col_kind'))}</th>`
        + `<th>${esc(t('adm.hb.col_context'))}</th><th>${esc(t('adm.hb.col_question'))}</th></tr></thead><tbody>`
        + rows.map(r => `<tr><td>${esc(r.created_at.slice(0, 16).replace('T', ' '))}</td>`
            + `<td>${esc(r.reported ? t('adm.hb.col_kind_reported') : t('adm.hb.kind_gap'))}</td>`
            + `<td>${esc(r.lang)} · ${esc(r.context || '—')}</td><td>${esc(r.question)}</td></tr>`).join('')
        + '</tbody></table>'
      : `<p class="hint">${esc(t('adm.hb.empty'))}</p>`;
  } catch (e) { showMsg('hb-msg', e.message, false); }
}

async function saveHelpMail() {
  try {
    await api('PUT', '/api/admin/help-settings', { help_feedback_mail: $('hb-mail').checked });
    showMsg('hb-msg', t('adm.hb.mail_saved'), true);
  } catch (e) { showMsg('hb-msg', e.message, false); }
}

async function clearHelpGaps() {
  if (!confirm(t('adm.hb.clear_confirm'))) return;
  try { await api('DELETE', '/api/admin/help-questions'); loadHelpGaps(); showMsg('hb-msg', t('adm.hb.cleared'), true); }
  catch (e) { showMsg('hb-msg', e.message, false); }
}

/* ── Benutzer: Liste + Detail (wie Mitarbeiter, s. DESIGN.md) ─────────────
   Links alle Konten (Statuspunkt = angemeldet, Name, Admin · Mitarbeiter ·
   aktiv), rechts das Formular in vier Gruppen plus die Anmeldungen des
   gewählten Kontos. Sichtbarkeit und Zusatzrechte stehen direkt im Detail. */
let _userList     = [];       // letzter Stand von /api/admin/users
let _userSelected = '';       // ID des angezeigten Benutzers ('' = keiner)
let _userNew      = false;    // Detail zeigt eine Neuanlage
let _userDirty    = false;    // Formular seit dem Öffnen geändert
let _userOnline   = {};       // username → last_activity (online-users, 30-s-Takt)
let _userEmps     = [];       // [[role, employee]] für die Verknüpfung
let _userTeams    = [];
let _userLocs     = [];
let _meName       = '';       // eigenes Konto: kein Löschen-Knopf

function _fmtDate(iso) {
  const s = (iso || '').slice(0, 10);
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? `${m[3]}.${m[2]}.${m[1]}` : s;
}

function _userMeta(u) {
  const parts = [u.is_admin ? t('adm.users.kind_admin') : t('adm.js.badge_user')];
  const emp = _userEmps.find(([r]) => r === u.employee_role);
  if (emp) parts.push(emp[1].name || emp[0]);
  if (!u.is_admin && u.read_only) parts.push(t('adm.users.flag_ro'));
  if (!u.is_admin && u.may_birdview) parts.push(t('adm.users.flag_birdview'));
  const seen = _userOnline[u.username];
  if (seen) parts.push(_agoMin(seen));
  return parts.join(' · ');
}

function _userDot(u) {
  const on = !!_userOnline[u.username];
  return `<span class="emp-dot${on ? ' is-online' : ''}"${on ? ` title="${esc(t('adm.users.online'))}"` : ''}></span>`;
}

function _renderUserList() {
  $('user-count').textContent = t('adm.users.count', { n: _userList.length });
  if (!_userList.length) {
    $('user-list').innerHTML = `<p class="emp-list-empty">${esc(t('adm.users.empty'))}</p>`;
    return;
  }
  $('user-list').innerHTML = _userList.map(u => {
    const cur = u.id === _userSelected && !_userNew;
    return `<button type="button" class="emp-item" data-id="${esc(u.id)}" aria-current="${cur}"
              data-on-click="_userPick('${escJs(u.id)}')">
        ${_userDot(u)}
        <span class="emp-item-text">
          <span class="emp-item-name">${esc(u.username)}</span>
          <span class="emp-item-meta" title="${esc(_userMeta(u))}">${esc(_userMeta(u))}</span>
        </span>
        ${cur && _userDirty ? `<span class="emp-dirty" title="${esc(t('adm.emp.unsaved'))}" aria-label="${esc(t('adm.emp.unsaved'))}"></span>` : ''}
      </button>`;
  }).join('');
}

function _userChecks(items, selected, cls) {
  return items.length
    ? items.map(x => `<label class="vis-item"><input type="checkbox" class="${cls}" value="${esc(x.id)}"${selected.has(x.id) ? ' checked' : ''}> ${esc(x.name)}</label>`).join('')
    : `<span class="user-none">${esc(t('adm.js.none_created'))}</span>`;
}

/* ── Berechtigungen v2: Zuweisungsmatrix + Sichtbarkeitsstufen (Team- und Benutzerdialog) ── */
const _ASSIGN_RIGHTS = ['take_inbox', 'take_team', 'give_team', 'take_other', 'give_other'];
const _VIS_SCOPES = ['self', 'team', 'teams', 'all'];

/* src = Team- oder Benutzerzeile; fehlende Werte = an (Standard = bisheriges Verhalten). */
function _assignMatrix(prefix, src, disabled) {
  const on = r => (src && src[r] !== undefined && src[r] !== null) ? !!Number(src[r]) : true;
  const cb = (r, rowKey, colKey) => `<input type="checkbox" class="${prefix}-${r}"${on(r) ? ' checked' : ''}${disabled ? ' disabled' : ''}
      aria-label="${esc(t(rowKey) + ' – ' + t(colKey))}">`;
  // Der Eingang gehört zu keinem Team — eigenes Häkchen statt einer Zeile quer über beide Spalten
  return `<div class="assign-rights${disabled ? ' is-inherited' : ''}">
    <label class="assign-inbox"><input type="checkbox" class="${prefix}-take_inbox"${on('take_inbox') ? ' checked' : ''}${disabled ? ' disabled' : ''}>
      <span>${esc(t('adm.perm.row_inbox'))}</span></label>
    <table class="assign-matrix">
    <thead><tr><th></th><th scope="col">${esc(t('adm.perm.col_team'))}</th><th scope="col">${esc(t('adm.perm.col_other'))}</th></tr></thead>
    <tbody>
      <tr><th scope="row">${esc(t('adm.perm.row_take'))}</th><td>${cb('take_team', 'adm.perm.row_take', 'adm.perm.col_team')}</td><td>${cb('take_other', 'adm.perm.row_take', 'adm.perm.col_other')}</td></tr>
      <tr><th scope="row">${esc(t('adm.perm.row_give'))}</th><td>${cb('give_team', 'adm.perm.row_give', 'adm.perm.col_team')}</td><td>${cb('give_other', 'adm.perm.row_give', 'adm.perm.col_other')}</td></tr>
    </tbody></table></div>`;
}

function _assignRead(root, prefix) {
  const out = {};
  _ASSIGN_RIGHTS.forEach(r => { const el = root.querySelector(`.${prefix}-${r}`); if (el) out[r] = el.checked; });
  return out;
}

/* Effektive Team-Stufe ('' am Team = alle) als Text für „Wie Team (…)". */
function _scopeLabel(scope) {
  return t('adm.perm.scope_' + (_VIS_SCOPES.includes(scope) ? scope : 'all'));
}

function _userCheck(cls, on, labelKey) {
  return `<label class="vis-item"><input type="checkbox" class="${cls}"${on ? ' checked' : ''}> <span>${esc(t(labelKey))}</span></label>`;
}

/* Detailformular. u = null → Neuanlage. */
function _renderUserDetail(u) {
  const isNew   = !u;
  u = u || {};
  const isAdmin = !!u.is_admin;
  const teamIds = new Set((u.visible_teams || '').split(',').filter(Boolean));
  const locIds  = new Set((u.visible_locations || '').split(',').filter(Boolean));
  const scopeTeamIds = new Set((u.scope_teams || '').split(',').filter(Boolean));
  const self    = !isNew && u.username === _meName;
  const brief   = u.briefing || { mode: 'manual', days: [] };
  const briefDays = brief.days.length ? brief.days : [1];   // Vorschlag beim Einschalten: Montag
  const head = isNew
    ? `<span class="emp-dot"></span><div class="emp-head-text"><h3>${esc(t('adm.users.new_title'))}</h3>
         <div class="emp-head-meta">${esc(t('adm.users.new_meta'))}</div></div>
       <button type="button" class="btn btn-sm" data-on-click="cancelNewUser()">${esc(t('adm.cancel'))}</button>`
    : `${_userDot(u)}<div class="emp-head-text"><h3>${esc(u.username)}</h3>
         <div class="emp-head-meta">${esc([u.is_admin ? t('adm.users.kind_admin') : t('adm.js.badge_user'),
                                          t('adm.js.created', { d: _fmtDate(u.created_at) })].join(' · '))}</div></div>
       ${u.has_avatar ? `<button type="button" class="btn btn-sm" data-on-click="removeUserAvatar('${escJs(u.id)}', '${escJs(u.username)}')">${esc(t('adm.js.avatar_remove'))}</button>` : ''}
       ${self ? '' : `<button type="button" class="btn btn-danger btn-sm" data-on-click="deleteUser('${escJs(u.id)}', '${escJs(u.username)}')">${esc(t('adm.js.delete'))}</button>`}`;
  const lockNote = `<p class="group-hint is-note user-admin-note"${isAdmin ? '' : ' hidden'}>${esc(t('adm.users.admin_all_hint'))}</p>`;
  return `
    <div class="emp-section user-section" data-id="${esc(isNew ? '' : u.id)}">
      <div class="emp-head">${head}</div>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.users.grp_access'))}</legend>
        <div class="emp-grid emp-grid--access">
          <div><label for="usr-f-name">${esc(t('adm.users.username'))}</label>
            <input id="usr-f-name" class="usr-name" value="${esc(isNew ? '' : u.username)}" autocomplete="off" spellcheck="false"></div>
          <div><label for="usr-f-email">${esc(t('adm.js.email'))}</label>
            <input id="usr-f-email" class="usr-email" type="email" value="${esc(u.email || '')}" autocomplete="off"></div>
          <div><label for="usr-f-pass">${esc(t(isNew ? 'adm.users.pw_start' : 'adm.users.pw_new'))}</label>
            <input id="usr-f-pass" class="usr-pass" type="password" autocomplete="new-password"
                   placeholder="${esc(isNew ? '' : t('adm.users.pw_keep_ph'))}" aria-describedby="usr-pw-hint"></div>
        </div>
        <p class="group-hint" id="usr-pw-hint">${esc(t(isNew ? 'adm.users.pw_start_hint' : 'adm.users.pw_hint'))}</p>
        <div class="user-checks">
          <label class="vis-item"><input type="checkbox" class="usr-admin"${isAdmin ? ' checked' : ''} data-on-change="_userAdminToggle(this.checked)"> <span>${esc(t('adm.users.adminrights'))}</span></label>
          ${isNew ? `<label class="vis-item"><input type="checkbox" class="usr-invite" data-on-change="_userInviteToggle(this.checked)"> <span>${esc(t('adm.users.invite'))}</span></label>` : ''}
        </div>
        ${isNew ? '' : `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
          <button type="button" class="btn btn-sm" data-on-click="inviteUser('${escJs(u.id)}')">${esc(t('adm.users.invite_send'))}</button>
          ${u.totp_enabled ? `<button type="button" class="btn btn-sm" data-on-click="resetTwoFactor('${escJs(u.id)}', '${escJs(u.username)}')">${esc(t('adm.users.tfa_reset'))}</button>` : ''}
        </div>`}
      </fieldset>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.js.emp_link'))}</legend>
        <div class="emp-grid emp-grid--access">
          <div><label for="usr-f-emp">${esc(t('adm.users.emp_label'))}</label>
            <select id="usr-f-emp" class="usr-emp" data-on-change="_userPermRefresh()">
              <option value="">${esc(t('adm.js.emp_link_none'))}</option>
              ${_userEmps.map(([role, e]) => `<option value="${esc(role)}"${u.employee_role === role ? ' selected' : ''}>${esc(e.name || role)}</option>`).join('')}
            </select></div>
        </div>
        <p class="group-hint">${esc(t('adm.users.emp_hint'))}</p>
      </fieldset>
      <fieldset class="emp-group user-lockable"${isAdmin ? ' disabled' : ''}>
        <legend>${esc(t('adm.vis.title'))}</legend>
        ${lockNote}
        <p class="group-hint">${esc(t('adm.vis.hint'))}</p>
        <div class="user-vis-cols">
          <div><span class="user-sub">${esc(t('adm.vis.teams'))}</span><div class="user-checks">${_userChecks(_userTeams, teamIds, 'usr-team')}</div></div>
          <div><span class="user-sub">${esc(t('adm.vis.locations'))}</span><div class="user-checks">${_userChecks(_userLocs, locIds, 'usr-loc')}</div></div>
        </div>
      </fieldset>
      <fieldset class="emp-group user-lockable"${isAdmin ? ' disabled' : ''}>
        <legend>${esc(t('adm.custloc.title'))}</legend>
        ${lockNote}
        <p class="group-hint">${esc(t('adm.custloc.hint'))}</p>
        <select id="usr-f-custscope" class="usr-custscope" data-on-change="_userPermRefresh()" aria-label="${esc(t('adm.custloc.title'))}">
          ${['', 'own', 'selected'].map(v => `<option value="${v}"${(u.customer_scope || '') === v ? ' selected' : ''}>${esc(t('adm.custloc.' + (v || 'all')))}</option>`).join('')}
        </select>
        <div class="user-checks usr-custloc-list" data-on-change="_userPermRefresh()" hidden>${_userChecks(_userLocs, new Set((u.customer_locations || '').split(',').filter(Boolean)), 'usr-custloc')}</div>
        <p class="user-hint usr-custloc-note" hidden></p>
      </fieldset>
      <fieldset class="emp-group user-lockable"${isAdmin ? ' disabled' : ''}>
        <legend>${esc(t('adm.perm.user_scope_title'))}</legend>
        ${lockNote}
        <p class="group-hint">${esc(t('adm.perm.user_scope_hint'))}</p>
        <select id="usr-f-scope" class="usr-scope" data-on-change="_userPermRefresh()" aria-label="${esc(t('adm.perm.user_scope_title'))}">
          <option value="" data-inherit="1"></option>
          ${_VIS_SCOPES.map(v => `<option value="${v}"${u.vis_scope === v ? ' selected' : ''}>${esc(t('adm.perm.scope_' + v))}</option>`).join('')}
        </select>
        <div class="user-checks usr-scope-teams"${u.vis_scope === 'teams' ? '' : ' hidden'}>${_userChecks(_userTeams, scopeTeamIds, 'usr-steam')}</div>
        <span class="user-sub">${esc(t('adm.perm.user_assign_title'))}</span>
        <p class="group-hint">${esc(t('adm.perm.user_assign_hint'))}</p>
        <select id="usr-f-assign" class="usr-assign-mode" data-on-change="_userPermRefresh()" aria-label="${esc(t('adm.perm.user_assign_title'))}">
          <option value="0" data-inherit="1"${u.assign_override ? '' : ' selected'}></option>
          <option value="1"${u.assign_override ? ' selected' : ''}>${esc(t('adm.perm.assign_own'))}</option>
        </select>
        <div class="usr-assign-box"></div>
      </fieldset>
      <fieldset class="emp-group user-lockable"${isAdmin ? ' disabled' : ''}>
        <legend>${esc(t('adm.users.grp_rights'))}</legend>
        ${lockNote}
        <div class="user-checks">
          ${_userCheck('usr-master', (u.may_edit_master_data ?? 0) != 0, 'adm.vis.md_label')}
          ${_userCheck('usr-plan',   (u.may_plan ?? 0) != 0,             'adm.vis.plan_label')}
          ${_userCheck('usr-delete', (u.may_delete_tasks ?? 0) != 0,     'adm.vis.delete_label')}
          ${_userCheck('usr-ro',     (u.read_only ?? 0) != 0,            'adm.vis.ro_label')}
          ${_userCheck('usr-birdview', (u.may_birdview ?? 0) != 0,       'adm.vis.birdview_label')}
        </div>
        <p class="user-hint">${esc(t('adm.vis.birdview_hint'))}</p>
      </fieldset>
      <fieldset class="emp-group" data-help="admin.users.briefing">
        <legend>${esc(t('adm.briefing.title'))}</legend>
        <div class="emp-grid emp-grid--access">
          <div><label for="usr-f-briefing">${esc(t('adm.briefing.mode'))}</label>
            <select id="usr-f-briefing" class="usr-briefing" data-on-change="_userBriefingRefresh()">
              <option value="manual">${esc(t('adm.briefing.manual'))}</option>
              <option value="auto"${brief.mode === 'auto' ? ' selected' : ''}>${esc(t('adm.briefing.auto'))}</option>
            </select></div>
          <div class="usr-briefing-days"><span class="user-sub">${esc(t('adm.briefing.days'))}</span>
            <div class="emp-workdays" role="group" aria-label="${esc(t('adm.briefing.days'))}">${t('adm.js.wd_short').split(',').slice(0, 5).map((label, i) =>
              `<button type="button" class="wd-toggle" data-wd="${i + 1}" aria-pressed="${briefDays.includes(i + 1)}" data-on-click="_userBriefingDay(this)">${esc(label)}</button>`).join('')}</div></div>
        </div>
        <p class="group-hint">${esc(t('adm.briefing.recommend'))}</p>
        <p class="group-hint is-note usr-briefing-many" hidden></p>
        ${brief.on_demand ? `<p class="group-hint is-note">${esc(t('adm.briefing.on_demand'))}</p>` : ''}
      </fieldset>
      <div class="actions actions-end">
        ${isNew ? `<button type="button" class="btn" data-on-click="cancelNewUser()">${esc(t('adm.cancel'))}</button>` : ''}
        <button type="button" class="btn btn-primary" data-on-click="saveUser()">${esc(t(isNew ? 'adm.users.create' : 'adm.save'))}</button>
      </div>
    </div>`;
}

/* Admin-Häkchen live: Sichtbarkeit/Rechte sperren, solange es gesetzt ist. */
/* Benutzerdialog: „Wie Team (…)"-Texte nach der verknüpften Mitarbeiter-Spalte, Teamliste
   der Stufe „ausgewählte Teams" und die Zuweisungsmatrix (bei „Wie Team" gesperrt mit den
   Werten des Teams). Läuft beim Rendern und bei jeder Änderung von Stufe/Modus/Verknüpfung. */
function _userPermRefresh(user) {
  const sec = $('user-detail').querySelector('.user-section');
  if (!sec) return;
  const role = sec.querySelector('.usr-emp')?.value || '';
  const emp  = (_userEmps.find(([r]) => r === role) || [])[1] || null;
  const team = emp && emp.team_id ? _userTeams.find(x => x.id === emp.team_id) : null;
  const scopeSel = sec.querySelector('.usr-scope');
  const inherit  = team ? t('adm.perm.inherit_team', { team: team.name, v: _scopeLabel(team.vis_scope) })
                        : t('adm.perm.inherit_none', { v: _scopeLabel('all') });
  scopeSel.querySelector('[data-inherit]').textContent = inherit;
  sec.querySelector('.usr-scope-teams').hidden = scopeSel.value !== 'teams';
  const custScope = sec.querySelector('.usr-custscope').value;
  sec.querySelector('.usr-custloc-list').hidden = custScope !== 'selected';
  const custNote = sec.querySelector('.usr-custloc-note');
  custNote.textContent = custScope === 'own' && !(emp && emp.location_id) ? t('adm.custloc.no_own')
    : custScope === 'selected' && !sec.querySelector('.usr-custloc:checked') ? t('adm.custloc.no_sel') : '';
  custNote.hidden = !custNote.textContent;
  const modeSel = sec.querySelector('.usr-assign-mode');
  modeSel.querySelector('[data-inherit]').textContent = team
    ? t('adm.perm.assign_inherit_team', { team: team.name }) : t('adm.perm.assign_inherit_none');
  const own = modeSel.value === '1';
  const box = sec.querySelector('.usr-assign-box');
  // Eigene Werte: beim ersten Umschalten die geerbten als Ausgangspunkt übernehmen
  const prev = box.querySelector('table') ? _assignRead(box, 'usr-as') : null;
  const src  = own ? (prev && box.dataset.mode === '1' ? prev : (user && user.assign_override ? user : (team || {})))
                   : (team || {});
  box.dataset.mode = own ? '1' : '0';
  box.innerHTML = _assignMatrix('usr-as', src, !own)
    + (emp ? '' : `<p class="group-hint">${esc(t('adm.perm.no_emp_hint'))}</p>`);
}

/* Wochenbriefing: Tage nur bei „automatisch"; ab drei Tagen ein Hinweis, keine Sperre. */
function _userBriefingRead(sec) {
  return { briefing_mode: sec.querySelector('.usr-briefing').value,
           briefing_days: [...sec.querySelectorAll('.usr-briefing-days .wd-toggle[aria-pressed="true"]')].map(b => Number(b.dataset.wd)) };
}

function _userBriefingRefresh() {
  const sec = $('user-detail').querySelector('.user-section');
  if (!sec) return;
  const b = _userBriefingRead(sec), auto = b.briefing_mode === 'auto';
  sec.querySelector('.usr-briefing-days').hidden = !auto;
  const note = sec.querySelector('.usr-briefing-many');
  note.hidden = !(auto && b.briefing_days.length > 2);
  note.textContent = t('adm.briefing.many', { n: b.briefing_days.length });
}

function _userBriefingDay(btn) {
  togglePressed(btn);
  _userMarkDirty();
  _userBriefingRefresh();
}

function _userAdminToggle(on) {
  document.querySelectorAll('#user-detail .user-lockable').forEach(f => { f.disabled = on; });
  document.querySelectorAll('#user-detail .user-admin-note').forEach(p => { p.hidden = !on; });
}

/* Pfeiltasten wandern durch eine Liste+Detail-Liste (Fokus), Enter/Leertaste
   wählt — die Einträge sind Buttons. Gilt für Mitarbeiter und Benutzer. */
function _listKey(ev) {
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(ev.key)) return;
  const items = [...ev.currentTarget.querySelectorAll('.emp-item')];
  if (!items.length) return;
  const i = items.indexOf(document.activeElement);
  const n = ev.key === 'Home' ? 0 : ev.key === 'End' ? items.length - 1
          : Math.max(0, Math.min(items.length - 1, i + (ev.key === 'ArrowDown' ? 1 : -1)));
  items[n].focus();
  ev.preventDefault();
}

function _userConfirmLeave() {
  if (!_userDirty) return true;
  const u = _userList.find(x => x.id === _userSelected);
  return confirm(t('adm.emp.discard_confirm', { name: _userNew || !u ? t('adm.users.new_title') : u.username }));
}

function _userMarkDirty() {
  if (_userDirty) return;
  _userDirty = true;
  _renderUserList();
}

document.addEventListener('input',  ev => { if (ev.target.closest('#user-detail')) _userMarkDirty(); });
document.addEventListener('change', ev => { if (ev.target.closest('#user-detail')) _userMarkDirty(); });

function _userPick(id) {
  if (id === _userSelected && !_userNew) return;
  if (!_userConfirmLeave()) return;
  showUser(id);
}

function showUser(id) {
  _userSelected = id;
  _userNew = false;
  _userDirty = false;
  _renderUserList();
  const u = _userList.find(x => x.id === id);
  if (!u) {
    $('user-detail').innerHTML = `<p class="emp-empty">${esc(t(_userList.length ? 'adm.users.none_selected' : 'adm.users.empty'))}</p>`;
    $('user-logins').innerHTML = '';
    return;
  }
  $('user-detail').innerHTML = _renderUserDetail(u);
  _userPermRefresh(u);
  _userBriefingRefresh();
  loadUserLogins(u.id);
}

let _userBefore = '';         // vor der Neuanlage gewählt — Abbrechen kehrt dorthin zurück

function addUser() {
  if (!_userConfirmLeave()) return;
  if (!_userNew) _userBefore = _userSelected;
  _userSelected = '';
  _userNew = true;
  _userDirty = false;
  _renderUserList();
  $('user-detail').innerHTML = _renderUserDetail(null);
  _userPermRefresh(null);
  _userBriefingRefresh();
  $('user-logins').innerHTML = '';
  $('usr-f-name').focus();
}

/* Neuanlage verwerfen (Rückfrage nur, wenn schon etwas eingetragen ist) */
function cancelNewUser() {
  if (!_userConfirmLeave()) return;
  showUser(_userList.some(u => u.id === _userBefore) ? _userBefore : (_userList[0]?.id || ''));
}

async function loadUsers() {
  const [list, emps, teams, locations] = await Promise.all([
    api('GET', '/api/admin/users'),
    api('GET', '/api/employees'),
    api('GET', '/api/teams'),
    api('GET', '/api/locations'),
  ]);
  _userList  = (list || []).slice().sort((a, b) => a.username.localeCompare(b.username, 'de'));
  _userTeams = teams || [];
  _userLocs  = locations || [];
  _userEmps  = Object.entries(emps || {})
    .filter(([role]) => role !== 'inbox')
    .sort((a, b) => (a[1].name || a[0]).localeCompare(b[1].name || b[0], 'de'));
  if (_userNew) { _renderUserList(); return; }   // laufende Neuanlage nicht wegwerfen
  const keep = _userList.some(u => u.id === _userSelected);
  if (keep && _userDirty) { _renderUserList(); return; }
  showUser(keep ? _userSelected : (_userList[0]?.id || ''));
}

async function saveUser() {
  const sec = $('user-detail').querySelector('.user-section');
  if (!sec) return;
  const q    = sel => sec.querySelector(sel);
  const pick = cls => [...sec.querySelectorAll('.' + cls + ':checked')].map(c => c.value);
  const username = q('.usr-name').value.trim();
  const password = q('.usr-pass').value;
  const isAdmin  = q('.usr-admin').checked;
  const email    = q('.usr-email').value.trim();
  const invite   = _userNew && q('.usr-invite').checked;
  if (!username) { showMsg('users-msg', t('adm.users.name_required'), false); q('.usr-name').focus(); return; }
  if (_userNew && !password && !invite) { showMsg('users-msg', t('adm.users.pw_required'), false); q('.usr-pass').focus(); return; }
  const rights = {
    employee_role:        q('.usr-emp').value,
    visible_teams:        pick('usr-team'),
    visible_locations:    pick('usr-loc'),
    vis_scope:            q('.usr-scope').value,
    customer_scope:       q('.usr-custscope').value,
    customer_locations:   pick('usr-custloc'),
    scope_teams:          pick('usr-steam'),
    assign_override:      q('.usr-assign-mode').value === '1',
    ...(q('.usr-assign-mode').value === '1' ? _assignRead(sec, 'usr-as') : {}),
    may_edit_master_data: q('.usr-master').checked,
    may_plan:             q('.usr-plan').checked,
    may_delete_tasks:     q('.usr-delete').checked,
    read_only:            q('.usr-ro').checked,
    may_birdview:         q('.usr-birdview').checked,
  };
  // Nur bei Änderung mitschicken: der Benutzer wählt seine Tage auch selbst, ein alter Stand
  // dieser Seite soll sie nicht überschreiben.
  const brief = _userBriefingRead(sec);
  const was   = _userList.find(x => x.id === sec.dataset.id)?.briefing || { mode: 'manual', days: [] };
  if (brief.briefing_mode === 'auto' && !brief.briefing_days.length) { showMsg('users-msg', t('adm.briefing.one_day'), false); return; }
  if (brief.briefing_mode !== was.mode) Object.assign(rights, brief.briefing_mode === 'auto' ? brief : { briefing_mode: 'manual' });
  else if (was.mode === 'auto' && String(brief.briefing_days) !== String(was.days)) rights.briefing_days = brief.briefing_days;
  try {
    let id = sec.dataset.id;
    if (_userNew) {
      const created = await api('POST', '/api/admin/users',
                                { username, password, email, invite, is_admin: isAdmin });
      id = created.id;
      _userNew = false;          // ab hier existiert das Konto — Rechte folgen als Änderung
      _userSelected = id;
      await api('PUT', `/api/admin/users/${id}`, rights);
      if (created.invite_error) showMsg('users-msg', t('adm.users.invite_failed', { e: created.invite_error }), false);
      else showMsg('users-msg', t(invite ? 'adm.users.invited' : 'adm.js.user_created'), true);
    } else {
      // username/is_admin nur bei Änderung senden — is_admin im Body würde
      // serverseitig jedes Mal alle Sitzungen des Kontos abmelden.
      const cur  = _userList.find(x => x.id === id) || {};
      const body = { ...rights };
      if (email !== (cur.email || '')) body.email = email;
      if (username !== cur.username) body.username = username;
      if (isAdmin !== !!cur.is_admin) body.is_admin = isAdmin;
      if (password) body.password = password;
      await api('PUT', `/api/admin/users/${id}`, body);
      showMsg('users-msg', password ? t('adm.users.saved_pw') : t('adm.users.saved'), true);
    }
    _userSelected = id;
    _userDirty = false;
    await loadUsers();
  } catch (e) {
    showMsg('users-msg', e.message, false);
    if (!_userNew) loadUsers();   // z. B. Neuanlage ok, Rechte fehlgeschlagen → Liste aktualisieren
  }
}

function _userInviteToggle(on) {
  const pw = $('usr-f-pass');
  pw.disabled = on;
  if (on) pw.value = '';
}

async function inviteUser(id) {
  try {
    await api('POST', `/api/admin/users/${id}/invite`);
    showMsg('users-msg', t('adm.users.invited'), true);
  } catch (e) { showMsg('users-msg', e.message, false); }
}

async function resetTwoFactor(id, username) {
  if (!confirm(t('adm.users.tfa_reset_confirm', { u: username }))) return;
  try {
    await api('DELETE', `/api/admin/users/${id}/2fa`);
    showMsg('users-msg', t('adm.users.tfa_reset_done'), true);
    loadUsers();
  } catch (e) { showMsg('users-msg', e.message, false); }
}

/* Handbuch-Abschnitt in neuem Tab: daneben lassen sich die Felder ausfüllen. Der Anker steht je Sprache
   in i18n (adm.guide.<k>_anchor) und muss zur Überschrift passen (tests/test_account.py). */
function openGuide(k) {
  window.open(`/help/?lang=${LANG === 'de' ? 'de' : 'en'}#admin-handbuch/${t(`adm.guide.${k}_anchor`)}`, '_blank', 'noopener');
}

/* ── Mailkonto: erst der Versandweg, dann dessen Felder ──────────────────── */
const MAIL_FIELDS = { provider: 'mail-provider', public_url: 'mail-url',
  tenant_id: 'mail-tenant', client_id: 'mail-client', sender: 'mail-sender',
  gmail_user: 'mail-gmail-user',
  smtp_host: 'mail-smtp-host', smtp_port: 'mail-smtp-port', smtp_security: 'mail-smtp-security',
  smtp_user: 'mail-smtp-user', smtp_sender: 'mail-smtp-sender' };
const MAIL_SECRETS = { client_secret: ['mail-secret', 'has_secret'],
  gmail_password: ['mail-gmail-password', 'has_gmail_password'],
  smtp_password: ['mail-smtp-password', 'has_smtp_password'] };
const MAIL_PORTS = { starttls: '587', ssl: '465', none: '25' };
let _mailSaved = {};

function _fillMailSettings(s) {
  _mailSaved = s;
  Object.entries(MAIL_FIELDS).forEach(([key, id]) => { $(id).value = s[key] || ''; });
  Object.values(MAIL_SECRETS).forEach(([id, has]) => {
    $(id).value = '';
    $(id).placeholder = s[has] ? t('adm.mail.secret_saved') : '';
  });
  $('mail-url').placeholder = s.effective_url || location.origin;
  mailProviderChanged();
}

function mailProviderChanged() {
  const p = $('mail-provider').value, saved = _mailSaved.provider;
  document.querySelectorAll('[data-mail-provider]').forEach(el => {
    el.style.display = el.dataset.mailProvider === p ? '' : 'none';
  });
  $('mail-test-field').style.display = $('mail-test-btn').style.display = p === 'none' ? 'none' : '';
  $('mail-state').textContent = p !== saved
    ? t('adm.mail.state_unsaved', { active: t('adm.mail.p_' + saved) })
    : p === 'none' ? t('adm.mail.state_none')
      : t(_mailSaved.ready ? 'adm.mail.state_ready' : 'adm.mail.state_incomplete');
}

/* Üblichen Port mitziehen, einen eigenen stehen lassen */
function mailSecurityChanged() {
  const port = $('mail-smtp-port');
  if (!port.value || Object.values(MAIL_PORTS).includes(port.value)) port.value = MAIL_PORTS[$('mail-smtp-security').value];
}

async function loadMailSettings() {
  _fillMailSettings(await api('GET', '/api/admin/mail-settings'));
}

/* Nur die Felder des gewählten Wegs senden: Angaben der anderen bleiben gespeichert. */
async function saveMailSettings() {
  const body = {}, used = id => { const box = $(id).closest('[data-mail-provider]'); return !box || box.style.display !== 'none'; };
  Object.entries(MAIL_FIELDS).forEach(([key, id]) => { if (used(id)) body[key] = $(id).value.trim(); });
  Object.entries(MAIL_SECRETS).forEach(([key, [id]]) => { if (used(id)) body[key] = $(id).value; });
  try {
    _fillMailSettings(await api('PUT', '/api/admin/mail-settings', body));
    showMsg('mail-msg', t('adm.js.saved_now'), true);
    return true;
  } catch (e) { showMsg('mail-msg', e.message, false); return false; }
}

async function sendTestMail() {
  if (!await saveMailSettings()) return;   // sonst testet man die alten Werte
  try {
    await api('POST', '/api/admin/mail-test', { to: $('mail-test-to').value.trim() });
    showMsg('mail-msg', t('adm.mail.test_ok'), true);
  } catch (e) { showMsg('mail-msg', e.message, false); }
}

/* ── Persönliche Kalender ────────────────────────────────────────────────── */
const CAL_TYPES = ['m365_app', 'm365_user', 'google'];
const CAL_ACCESS = ['central', 'self_ok', 'google_ok', 'planning'];

function _fillCalendars(s) {
  CAL_TYPES.forEach(k => { $('cal-t-' + k).checked = s.types[k]; });
  $('cal-planning').checked = s.planning;
  $('cal-mode').value = s.mode;
  $('cal-m365-state').textContent = !s.m365_ready ? t('adm.cal.m365_missing')
    : !s.self_ready ? t('adm.cal.https_missing') : t('adm.cal.redirect', { url: s.redirect_uri });
  const kopf = ['employee', 'central', 'self', 'google', 'plan', 'mode_col', 'conn'].map(k => `<th>${esc(t('adm.cal.' + k))}</th>`).join('');
  const zeilen = s.employees.map(e => {
    const haken = CAL_ACCESS.map(k => `<td><input type="checkbox" data-cal-key="${k}" style="width:auto;" ${e[k] ? 'checked' : ''}
        ${k === 'central' && !e.email ? 'disabled' : ''} title="${k === 'central' && !e.email ? esc(t('adm.cal.no_mail')) : ''}"
        aria-label="${esc(e.name)}"></td>`).join('');
    const modi = [['', 'mode_default'], ['buffer', 'mode_buffer'], ['extra', 'mode_extra']]
      .map(([v, k]) => `<option value="${v}"${v === e.mode ? ' selected' : ''}>${esc(t('adm.cal.' + k))}</option>`).join('');
    const conns = e.connections.map(c => {
      const stand = c.last_ok_at ? new Date(c.last_ok_at).toLocaleString(_locale(), { dateStyle: 'short', timeStyle: 'short' }) : t('adm.cal.never');
      return `<div><strong>${esc(t('adm.cal.kind_' + c.kind))}</strong> ${esc(c.account)} · ${esc(stand)}
        ${c.last_error ? `<br><span style="color:#a4262c;">${esc(c.last_error)}</span>` : ''}
        ${c.kind === 'm365_app' ? '' : `<button type="button" class="btn btn-ghost" data-on-click="disconnectEmpCalendar(${Number(c.id)})">${esc(t('adm.cal.disconnect'))}</button>`}</div>`;
    }).join('') || '–';
    return `<tr data-cal-role="${esc(e.role)}"><td>${esc(e.name)}</td>${haken}
      <td><select data-cal-key="mode" aria-label="${esc(e.name)}">${modi}</select></td><td>${conns}</td></tr>`;
  }).join('');
  $('cal-emps').innerHTML = `<thead><tr>${kopf}</tr></thead><tbody>${zeilen}</tbody>`;
}

async function loadCalendars() {
  _fillCalendars(await api('GET', '/api/admin/calendars'));
}

async function saveCalendars() {
  const types = {}, access = {};
  CAL_TYPES.forEach(k => { types[k] = $('cal-t-' + k).checked; });
  document.querySelectorAll('#cal-emps [data-cal-role]').forEach(tr => {
    const a = access[tr.dataset.calRole] = {};
    tr.querySelectorAll('[data-cal-key]').forEach(el => { a[el.dataset.calKey] = el.type === 'checkbox' ? el.checked : el.value; });
  });
  try {
    _fillCalendars(await api('PUT', '/api/admin/calendars',
      { types, access, planning: $('cal-planning').checked, mode: $('cal-mode').value }));
    showMsg('cal-msg', t('adm.js.saved_now'), true);
  } catch (e) { showMsg('cal-msg', e.message, false); }
}

async function syncCalendars() {
  showMsg('cal-msg', t('adm.cal.syncing'), true);
  try {
    _fillCalendars(await api('POST', '/api/admin/calendars/sync'));
    showMsg('cal-msg', t('adm.cal.synced'), true);
  } catch (e) { showMsg('cal-msg', e.message, false); }
}

async function disconnectEmpCalendar(id) {
  if (!confirm(t('adm.cal.disconnect_confirm'))) return;
  try { _fillCalendars(await api('DELETE', `/api/admin/calendars/${id}`)); }
  catch (e) { showMsg('cal-msg', e.message, false); }
}

async function previewCalendars() {
  try {
    const { items } = await api('GET', '/api/admin/calendars/preview');
    if (!items.length) { $('cal-preview').innerHTML = ''; showMsg('cal-msg', t('adm.cal.preview_none'), false); return; }
    const h = v => esc(Number(v).toLocaleString(_locale(), { maximumFractionDigits: 1 })) + ' h';
    $('cal-preview').innerHTML = `<caption style="text-align:left;">${esc(t('adm.cal.preview_cap'))}</caption>
      <thead><tr>${['employee', 'p_base', 'p_busy', 'mode_buffer', 'mode_extra'].map(k => `<th>${esc(t('adm.cal.' + k))}</th>`).join('')}</tr></thead>
      <tbody>${items.map(i => `<tr><td>${esc(i.name)}</td><td>${h(i.base)}</td><td>${h(i.busy)}</td><td>${h(i.buffer)}</td><td>${h(i.extra)}</td></tr>`).join('')}</tbody>`;
  } catch (e) { showMsg('cal-msg', e.message, false); }
}

async function removeUserAvatar(id, username) {
  if (!confirm(t('adm.js.avatar_remove_confirm', { u: username }))) return;
  try {
    await api('DELETE', `/api/admin/users/${id}/avatar`);
    showMsg('users-msg', t('adm.js.avatar_removed', { u: username }), true);
    loadUsers();
  } catch (e) { showMsg('users-msg', e.message, false); }
}

async function deleteUser(id, username) {
  if (!confirm(t('adm.js.user_delete_confirm', { u: username }))) return;
  try {
    await api('DELETE', `/api/admin/users/${id}`);
    _userSelected = '';
    _userDirty = false;
    showMsg('users-msg', t('adm.users.deleted', { u: username }), true);
    loadUsers();
  } catch (e) { showMsg('users-msg', e.message, false); }
}

/* ── Mitarbeiter ─────────────────────────────────────────────────────────── */
let _roleConfig = {};      // config.roles (Label + Farbe je Standard-Rolle)
let _employees  = {};      // role → Mitarbeiter (für Abwesenheits-Dropdown)
let _empSelected = '';     // aktuell im Detail angezeigte Rolle ('' = keine)
let _empNew     = false;   // Detail zeigt eine Neuanlage (Rollen-Key im Kopf)
let _empDirty   = false;   // Formular seit dem Öffnen geändert → Rückfrage beim Wechsel
let _teams      = [];      // [{id, name}]
let _locations  = [];      // [{id, name}]

function _orgSelect(cls, list, selectedId, emptyLabel) {
  return `<select class="${cls}" id="${cls}-sel">
    <option value="">${emptyLabel}</option>
    ${list.map(x => `<option value="${esc(x.id)}"${x.id === selectedId ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}
  </select>`;
}

/* Farbwähler mit „keine Farbe"-Zustand: data-set steuert, ob beim Speichern
   der Wert ('#rrggbb') oder '' (= Farbe entfernen / erben) gesendet wird. */
function _colorPicker(cls, value) {
  const set = /^#[0-9a-fA-F]{6}$/.test(value || '');
  return `<span class="color-pick${set ? '' : ' unset'}">
    <input type="color" class="${cls}" aria-label="${esc(t('adm.js.color'))}" value="${set ? esc(value) : '#9e9e9e'}" data-set="${set ? 1 : 0}"
           data-on-input="colorPicked(this)">
    <button type="button" class="color-clear" title="${esc(t('adm.js.color_remove'))}"
            data-on-click="colorReset(this)">✕</button>
  </span>`;
}

function _colorValue(input) {
  return input && input.dataset.set === '1' ? input.value : '';
}

function _empDisplayName(role) {
  return _employees[role]?.name || _roleConfig[role]?.label || role;
}

function _empMeta(role, e) {
  const team = _teams.find(x => x.id === e.team_id)?.name;
  const parts = [role];
  if (team) parts.push(team);
  if (e.weekly_hours) parts.push(t('adm.emp.hours_short', { h: Number(e.weekly_hours).toLocaleString(_locale()) }));
  return parts.join(' · ');
}

function _empColor(role, e) {
  return e.color || _roleConfig[role]?.color || _teams.find(x => x.id === e.team_id)?.color || '#9e9e9e';
}

/* Detailformular in vier Gruppen. role '' = Neuanlage (Rollen-Key im Kopf). */
function _renderEmpSection(role, e, isStd) {
  const color = _empColor(role, e);
  const name  = e.name || _roleConfig[role]?.label || '';
  const head = role
    ? `<div class="emp-head-text">
         <h3 class="${name ? '' : 'is-empty'}">${esc(name || role)}</h3>
         <div class="emp-head-meta">${esc(_empMeta(role, e))}</div>
       </div>
       ${!isStd ? `<button type="button" class="btn btn-danger btn-sm" data-on-click="removeEmpSection('${escJs(role)}')">${esc(t('adm.js.remove'))}</button>` : ''}`
    : `<div class="emp-head-text">
         <h3>${esc(t('adm.emp.new_title'))}</h3>
         <div class="emp-key-field"><label for="emp-role-key">${esc(t('adm.emp.key_label'))}</label>
           <input id="emp-role-key" class="emp-role-key" placeholder="${esc(t('adm.js.role_key_ph'))}" autocomplete="off"></div>
       </div>
       <button type="button" class="btn btn-sm" data-on-click="cancelNewEmployee()">${esc(t('adm.cancel'))}</button>`;
  return `
    <div class="emp-section" data-role="${esc(role)}">
      <div class="emp-head"><span class="emp-dot" style="--dot:${esc(color)}"></span>${head}</div>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.emp.grp_person'))}</legend>
        <div class="emp-grid emp-grid--person">
          <div><label for="emp-f-name">${esc(t('adm.js.name'))}</label><input id="emp-f-name" class="emp-name" value="${esc(e.name ?? '')}" placeholder="${esc(t('adm.js.emp_name_ph'))}" autocomplete="off"></div>
          <div><label for="emp-f-email">${esc(t('adm.js.email'))}</label><input id="emp-f-email" class="emp-email" type="email" value="${esc(e.email ?? '')}" placeholder="${esc(role || 'rolle')}@firma.de" autocomplete="off"></div>
          <div><label title="${esc(t('adm.js.color_title'))}">${esc(t('adm.js.color'))}</label>${_colorPicker('emp-color', e.color)}</div>
        </div>
      </fieldset>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.emp.grp_org'))}</legend>
        <div class="emp-grid emp-grid--org">
          <div><label for="emp-team-sel">${esc(t('adm.js.team'))}</label>${_orgSelect('emp-team', _teams, e.team_id ?? '', t('adm.js.no_team'))}</div>
          <div><label for="emp-location-sel">${esc(t('adm.js.location'))}</label>${_orgSelect('emp-location', _locations, e.location_id ?? '', t('adm.js.no_location'))}</div>
          <div><label for="emp-f-erp">${esc(t('adm.js.erp_user'))}</label><input id="emp-f-erp" class="emp-erp-user" value="${esc(e.erp_username ?? '')}" placeholder="${esc(t('adm.js.erp_user_ph'))}" autocomplete="off"></div>
        </div>
      </fieldset>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.emp.grp_capacity'))}</legend>
        <div class="emp-grid emp-grid--cap">
          <div><label for="emp-f-hours">${esc(t('adm.js.hours'))}</label><input id="emp-f-hours" class="emp-hours" type="number" min="0" max="60" step="0.5" value="${e.weekly_hours ? esc(e.weekly_hours) : ''}" placeholder="${esc(t('adm.js.hours_ph'))}" title="${esc(t('adm.js.hours_title'))}"></div>
          <div><label for="emp-f-buffer">${esc(t('adm.js.buffer'))}</label><input id="emp-f-buffer" class="emp-buffer" type="number" min="0" max="90" step="5" value="${e.buffer_pct ? esc(e.buffer_pct) : ''}" placeholder="${esc(t('adm.js.buffer_ph'))}" title="${esc(t('adm.js.buffer_title'))}"></div>
          <div><label for="emp-f-wstart">${esc(t('adm.js.work_start'))}</label><input id="emp-f-wstart" class="emp-wstart" type="time" value="${esc(e.work_start ?? '')}" title="${esc(t('adm.js.worktime_title'))}"></div>
          <div><label for="emp-f-wend">${esc(t('adm.js.work_end'))}</label><input id="emp-f-wend" class="emp-wend" type="time" value="${esc(e.work_end ?? '')}" title="${esc(t('adm.js.worktime_title'))}"></div>
        </div>
        <label>${esc(t('adm.js.workdays'))}</label>
        <div class="emp-workdays" role="group" aria-label="${esc(t('adm.js.workdays'))}" title="${esc(t('adm.js.workdays_title'))}">${_workDayToggles(e.work_days)}</div>
      </fieldset>
      <fieldset class="emp-group">
        <legend>${esc(t('adm.emp.grp_ai'))}</legend>
        <div class="emp-grid">
          <div><label for="emp-f-skills">${esc(t('adm.js.skills'))}</label>
            <textarea id="emp-f-skills" class="emp-skills" placeholder="${esc(t('adm.js.skills_ph'))}">${esc(e.skills ?? '')}</textarea></div>
          <div><label for="emp-f-tags">${esc(t('adm.js.skilltags'))}</label>
            <input id="emp-f-tags" class="emp-skill-tags" value="${esc(e.skill_tags ?? '')}" placeholder="${esc(t('adm.js.skilltags_ph'))}" autocomplete="off"></div>
        </div>
      </fieldset>
      <div class="actions actions-end">
        ${role ? '' : `<button type="button" class="btn" data-on-click="cancelNewEmployee()">${esc(t('adm.cancel'))}</button>`}
        <button type="button" class="btn btn-primary" data-on-click="saveEmployees()">${esc(t('adm.save'))}</button>
      </div>
    </div>`;
}

function _empRoles() {
  const stdRoles    = Object.keys(_roleConfig).filter(r => r !== 'inbox');
  const customRoles = Object.keys(_employees).filter(r => !_roleConfig[r] && r !== 'inbox');
  return { stdRoles, customRoles };
}

/* Liste links. Reihenfolge: Standardrollen, dann eigene — wie bisher im Dropdown. */
function _renderEmpList() {
  const { stdRoles, customRoles } = _empRoles();
  const roles = [...stdRoles, ...customRoles];
  $('emp-count').textContent = t('adm.emp.count', { n: roles.length });
  if (!roles.length) {
    $('emp-list').innerHTML = `<p class="emp-list-empty">${esc(t('adm.emp.empty'))}</p>`;
    return;
  }
  $('emp-list').innerHTML = roles.map(r => {
    const e    = _employees[r] ?? {};
    const name = e.name || _roleConfig[r]?.label || '';
    const cur  = r === _empSelected;
    return `<button type="button" class="emp-item" data-role="${esc(r)}" aria-current="${cur}"
              data-on-click="_empPick('${escJs(r)}')">
        <span class="emp-dot" style="--dot:${esc(_empColor(r, e))}"></span>
        <span class="emp-item-text">
          <span class="emp-item-name${name ? '' : ' is-empty'}">${esc(name || t('adm.emp.no_name'))}</span>
          <span class="emp-item-meta" title="${esc(_empMeta(r, e))}">${esc(_empMeta(r, e))}</span>
        </span>
        ${cur && _empDirty ? `<span class="emp-dirty" title="${esc(t('adm.emp.unsaved'))}" aria-label="${esc(t('adm.emp.unsaved'))}"></span>` : ''}
      </button>`;
  }).join('');
}

/* Ungespeicherte Änderungen nie still verwerfen. */
function _empConfirmLeave() {
  if (!_empDirty) return true;
  const name = _empSelected ? _empDisplayName(_empSelected) : t('adm.emp.new_title');
  return confirm(t('adm.emp.discard_confirm', { name }));
}

function _empMarkDirty() {
  if (_empDirty) return;
  _empDirty = true;
  _renderEmpList();
}

// Jede Eingabe im Detail markiert es als geändert — Felder per input/change,
// Arbeitstage und „Farbe entfernen" sind Knöpfe und kommen per click.
document.addEventListener('input',  ev => { if (ev.target.closest('#emp-sections')) _empMarkDirty(); });
document.addEventListener('change', ev => { if (ev.target.closest('#emp-sections')) _empMarkDirty(); });
document.addEventListener('click',  ev => { if (ev.target.closest('#emp-sections .wd-toggle, #emp-sections .color-clear')) _empMarkDirty(); });

function _empPick(role) {
  if (role === _empSelected && !_empNew) return;
  if (!_empConfirmLeave()) return;
  showEmployee(role);
}

function showEmployee(role) {
  _empSelected = role;
  _empNew = false;
  _empDirty = false;
  _renderEmpList();
  if (!role) {
    const { stdRoles, customRoles } = _empRoles();
    $('emp-sections').innerHTML =
      `<p class="emp-empty">${esc(t(stdRoles.length + customRoles.length ? 'adm.emp.none_selected' : 'adm.emp.empty'))}</p>`;
    return;
  }
  const isStd = !!_roleConfig[role];
  $('emp-sections').innerHTML = _renderEmpSection(role, _employees[role] ?? {}, isStd);
  applyI18n($('emp-sections'));
}

async function loadEmployees() {
  const [cfg, employees, teams, locations] = await Promise.all([
    api('GET', '/api/config'),
    api('GET', '/api/employees'),
    api('GET', '/api/teams'),
    api('GET', '/api/locations'),
  ]);
  _roleConfig = cfg.roles || {};
  _teams      = teams || [];
  _locations  = locations || [];
  _employees  = employees || {};
  if (Array.isArray(cfg.absence_kinds) && cfg.absence_kinds.length) _absKinds = cfg.absence_kinds;
  _initAbsenceUi();
  loadAbsences();
  // Zuvor gewählten Mitarbeiter wieder anzeigen, sonst den ersten der Liste
  const { stdRoles, customRoles } = _empRoles();
  const keep = _empSelected && (_roleConfig[_empSelected] || _employees[_empSelected]);
  showEmployee(keep ? _empSelected : (stdRoles[0] || customRoles[0] || ''));
  renderOrgRows();
}

let _empBefore = '';   // vor der Neuanlage gewählt — Abbrechen kehrt dorthin zurück

function addEmpSection() {
  if (!_empConfirmLeave()) return;
  if (!_empNew) _empBefore = _empSelected;
  _empSelected = '';
  _empNew = true;
  _empDirty = false;
  _renderEmpList();
  $('emp-sections').innerHTML = _renderEmpSection('', {}, false);
  applyI18n($('emp-sections'));
  $('emp-role-key').focus();
}

/* Neuanlage verwerfen (Rückfrage nur, wenn schon etwas eingetragen ist) */
function cancelNewEmployee() {
  if (!_empConfirmLeave()) return;
  const { stdRoles, customRoles } = _empRoles();
  showEmployee([...stdRoles, ...customRoles].includes(_empBefore) ? _empBefore : (stdRoles[0] || customRoles[0] || ''));
}

async function removeEmpSection(role) {
  if (!confirm(t('adm.emp.delete_confirm', { name: _empDisplayName(role) }))) return;
  try {
    await api('DELETE', `/api/admin/employees/${encodeURIComponent(role)}`);
    _empSelected = '';
    _empDirty = false;
    showMsg('emp-msg', t('adm.emp.removed'), true);
    loadEmployees();
  } catch (e) { showMsg('emp-msg', e.message, false); }
}

async function saveEmployees() {
  const section = $('emp-sections').querySelector('.emp-section');
  if (!section) return;
  const keyEl = section.querySelector('.emp-role-key');
  const role  = keyEl
    ? keyEl.value.trim().toLowerCase().replace(/\s+/g, '-')
    : section.dataset.role;
  // Neuanlage: leerer Key würde bisher still übergangen, ein vorhandener Key
  // still überschrieben — beides jetzt als Meldung am Formular.
  if (keyEl && !role) { showMsg('emp-msg', t('adm.emp.key_required'), false); keyEl.focus(); return; }
  if (keyEl && (_employees[role] || _roleConfig[role])) {
    showMsg('emp-msg', t('adm.emp.key_exists', { key: role }), false); keyEl.focus(); return;
  }
  try {
    await api('PUT', `/api/admin/employees/${encodeURIComponent(role)}`, {
      name:         section.querySelector('.emp-name').value.trim(),
      email:        section.querySelector('.emp-email').value.trim(),
      skills:       section.querySelector('.emp-skills').value.trim(),
      team_id:      section.querySelector('.emp-team').value,
      location_id:  section.querySelector('.emp-location').value,
      erp_username: section.querySelector('.emp-erp-user').value.trim(),
      weekly_hours: parseFloat(section.querySelector('.emp-hours').value) || 0,
      buffer_pct:   parseFloat(section.querySelector('.emp-buffer').value) || 0,
      work_days:    [...section.querySelectorAll('.emp-workdays button[aria-pressed="true"]')]
                      .map(b => b.dataset.wd).join(','),
      work_start:   section.querySelector('.emp-wstart').value,
      work_end:     section.querySelector('.emp-wend').value,
      skill_tags:   section.querySelector('.emp-skill-tags').value.trim(),
      color:        _colorValue(section.querySelector('.emp-color')),
    });
    _empSelected = role;   // nach dem Reload wieder anzeigen
    _empDirty = false;
    showMsg('emp-msg', t('adm.js.emp_saved'), true);
    loadEmployees();
  } catch (e) { showMsg('emp-msg', e.message, false); }
}

/* ── Teams & Standorte ───────────────────────────────────────────────────── */
let _orgDeleted = { team: new Set(), location: new Set() };

function _renderOrgRow(kind, id, name, logo, color) {
  // Logo nur für gespeicherte Zeilen (neue Zeilen erst nach dem Speichern)
  const logoTitle = kind === 'team' ? t('adm.js.team_logo') : t('adm.js.loc_logo');
  const logoHtml = id !== '__new__' ? `
      <span class="org-logo" title="${esc(logoTitle)}">${logo ? `<img src="${logo}" alt="">` : ''}</span>
      <button class="btn btn-ghost org-logo-btn" data-on-click="pickOrgLogo('${kind}','${esc(id)}')">${esc(t('adm.js.logo_btn'))}</button>
      <button class="btn btn-ghost org-logo-btn${logo ? '' : ' hidden'}" data-on-click="removeOrgLogo('${kind}','${esc(id)}')">${esc(t('adm.js.logo_remove'))}</button>` : '';
  const rightsHtml = (kind === 'team' && id !== '__new__')
    ? `<button class="btn btn-ghost org-logo-btn" data-on-click="openTeamRights('${escJs(id)}')" title="${esc(t('adm.js.team_rights_title'))}">${esc(t('adm.js.team_rights'))}</button>` : '';
  return `
    <div class="org-row" data-kind="${kind}" data-id="${esc(id)}">
      <input type="text" class="org-name" value="${esc(name)}" aria-label="${esc(kind === 'team' ? t('adm.js.teamname_ph') : t('adm.js.locname_ph'))}" placeholder="${esc(kind === 'team' ? t('adm.js.teamname_ph') : t('adm.js.locname_ph'))}" autocomplete="off">
      ${_colorPicker('org-color', color)}${logoHtml}${rightsHtml}
      <button class="org-del" data-on-click="removeOrgRow(this)" title="${esc(t('adm.js.remove'))}">✕</button>
    </div>`;
}

function renderOrgRows() {
  _orgDeleted = { team: new Set(), location: new Set() };
  $('team-rows').innerHTML     = _teams.map(x => _renderOrgRow('team', x.id, x.name, x.logo, x.color)).join('')
    || `<p class="hint">${esc(t('adm.js.no_teams'))}</p>`;
  $('location-rows').innerHTML = _locations.map(l => _renderOrgRow('location', l.id, l.name, l.logo, l.color)).join('')
    || `<p class="hint">${esc(t('adm.js.no_locations'))}</p>`;
}

/* ── Team-Rechte (Berechtigungen v2): Sichtbarkeitsstufe + Zuweisungsrechte ───────
   Eigener Dialog je Team, speichert sofort (unabhängig vom Namens-Speichern).
   Stufe '' am Team = alle; „ausgewählte Teams" = eigenes Team + Auswahl. */
let _teamRightsId = null;

function _teamRightsMode() {
  const some = document.querySelector('input[name="tr-scope"]:checked')?.value === 'teams';
  $('tr-teams').classList.toggle('is-disabled', !some);
  $('tr-teams').querySelectorAll('input').forEach(cb => { cb.disabled = !some; });
}

function openTeamRights(id) {
  const team = _teams.find(x => x.id === id);
  if (!team) return;
  _teamRightsId = id;
  const sel = new Set((team.visible_teams || '').split(',').filter(Boolean));
  const others = _teams.filter(x => x.id !== id);
  $('tr-title').textContent = t('adm.js.team_rights_dlg', { n: team.name });
  const scope = _VIS_SCOPES.includes(team.vis_scope) ? team.vis_scope : 'all';
  document.querySelectorAll('input[name="tr-scope"]').forEach(r => { r.checked = r.value === scope; });
  $('tr-teams').innerHTML = others.length
    ? others.map(x => `
        <label class="vis-item">
          <input type="checkbox" class="tr-team-cb" value="${esc(x.id)}" ${sel.has(x.id) ? 'checked' : ''}>
          ${esc(x.name)}
        </label>`).join('')
    : `<span style="color:var(--muted);font-size:12px;">${esc(t('adm.js.tr_no_other'))}</span>`;
  $('tr-assign').innerHTML = _assignMatrix('tr-as', team, false);
  _teamRightsMode();
  $('tr-backdrop').classList.remove('hidden');
}

function closeTeamRights() {
  $('tr-backdrop').classList.add('hidden');
  _teamRightsId = null;
}

async function saveTeamRights() {
  if (!_teamRightsId) return;
  const scope = document.querySelector('input[name="tr-scope"]:checked')?.value || 'all';
  try {
    const r = await api('PUT', `/api/admin/teams/${_teamRightsId}`, {
      vis_scope: scope,
      visible_teams: scope === 'teams' ? [...document.querySelectorAll('.tr-team-cb:checked')].map(c => c.value) : [],
      ..._assignRead($('tr-assign'), 'tr-as'),
    });
    const o = _teams.find(x => x.id === _teamRightsId);
    if (o) Object.assign(o, r);
    const u = _userTeams.find(x => x.id === _teamRightsId);   // Benutzerdialog („Wie Team")
    if (u) Object.assign(u, r);
    closeTeamRights();
    showMsg('org-msg', t('adm.js.team_rights_saved'), true);
  } catch (e) { showMsg('org-msg', e.message, false); }
}

/* ── Team- & Standort-Logos ───────────────────────────────────────────────
   Datei wird clientseitig auf 40 px Höhe verkleinert (Canvas → PNG-data-URL)
   und sofort per PUT gespeichert — unabhängig vom Namens-Speichern. */
let _logoOrg = { kind: null, id: null };

function pickOrgLogo(kind, id) {
  _logoOrg = { kind, id };
  $('org-logo-file').value = '';
  $('org-logo-file').click();
}

async function _orgLogoSelected(input) {
  const file = input.files?.[0];
  if (!file || !_logoOrg.id) return;
  const dataUrl = await new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const h = 40, w = Math.max(1, Math.round(img.width * (h / img.height)));
      const canvas = Object.assign(document.createElement('canvas'), { width: Math.min(w, 200), height: h });
      canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
      resolve(canvas.toDataURL('image/png'));
    };
    img.onerror = () => reject(new Error(t('adm.js.img_error')));
    img.src = URL.createObjectURL(file);
  }).catch(e => { showMsg('org-msg', e.message, false); return null; });
  if (!dataUrl) return;
  await _saveOrgLogo(_logoOrg.kind, _logoOrg.id, dataUrl);
}

function removeOrgLogo(kind, id) {
  return _saveOrgLogo(kind, id, '');
}

async function _saveOrgLogo(kind, id, logo) {
  const ep  = kind === 'team' ? 'teams' : 'locations';
  const arr = kind === 'team' ? _teams : _locations;
  try {
    const r = await api('PUT', `/api/admin/${ep}/${id}`, { logo });
    if (r.error) { showMsg('org-msg', r.error, false); return; }
    const o = arr.find(x => x.id === id);
    if (o) o.logo = logo;
    // Nur die betroffene Zeile aktualisieren — ungespeicherte Namensänderungen bleiben
    const row = document.querySelector(`.org-row[data-id="${id}"]`);
    if (row) {
      row.querySelector('.org-logo').innerHTML = logo ? `<img src="${logo}" alt="">` : '';
      row.querySelectorAll('.org-logo-btn')[1]?.classList.toggle('hidden', !logo);
    }
    showMsg('org-msg', logo ? t('adm.js.logo_saved') : t('adm.js.logo_removed'), true);
  } catch (e) { showMsg('org-msg', e.message, false); }
}

function addOrgRow(kind) {
  const container = $(kind === 'team' ? 'team-rows' : 'location-rows');
  const hint = container.querySelector('p.hint');
  if (hint) hint.remove();
  const div = document.createElement('div');
  div.innerHTML = _renderOrgRow(kind, '__new__', '');
  container.appendChild(div.firstElementChild);
  container.lastElementChild.querySelector('.org-name').focus();
}

function removeOrgRow(btn) {
  const row = btn.closest('.org-row');
  if (row.dataset.id !== '__new__') _orgDeleted[row.dataset.kind].add(row.dataset.id);
  row.remove();
}

async function saveOrg() {
  try {
    const base = { team: '/api/admin/teams', location: '/api/admin/locations' };
    for (const kind of ['team', 'location']) {
      for (const id of _orgDeleted[kind]) {
        await api('DELETE', `${base[kind]}/${id}`);
      }
    }
    const promises = [];
    for (const row of document.querySelectorAll('.org-row')) {
      const kind  = row.dataset.kind;
      const id    = row.dataset.id;
      const name  = row.querySelector('.org-name').value.trim();
      const color = _colorValue(row.querySelector('.org-color'));
      if (!name) continue;
      if (id === '__new__') promises.push(api('POST', base[kind], { name, color }));
      else                  promises.push(api('PUT', `${base[kind]}/${id}`, { name, color }));
    }
    await Promise.all(promises);
    showMsg('org-msg', t('adm.js.org_saved'), true);
    loadEmployees();   // lädt auch Teams/Standorte neu und aktualisiert die Dropdowns
  } catch (e) { showMsg('org-msg', e.message, false); }
}

/* ── Erscheinungsbild (Company-Farbe) ────────────────────────────────────── */
function _applyCompanyColor(hex) {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex || '')) return;
  const mix = (c, t, p) => Math.round(c + (t - c) * p);
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const weak = `rgb(${mix(r, 27, .85)}, ${mix(g, 26, .85)}, ${mix(b, 25, .85)})`;
  const header = document.querySelector('header');
  if (header) header.style.background = `linear-gradient(90deg, ${hex} 0%, ${weak} 100%)`;
}

/* ── Akzentfarbe (Buttons, app-weit) — eigener Wert, s. main.js für die
   Begründung (Header-Verlauf ≠ Button-Akzent). Zwilling zu main.js, identisch
   halten. */
function _accentFg(hex) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
  const lin = c => c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  const L = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  const contrastWhite = 1.05 / (L + 0.05);
  const contrastBlack = (L + 0.05) / 0.05;
  return contrastBlack > contrastWhite ? '#201f1e' : '#ffffff';
}
function _applyAccentColor(hex) {
  const root = document.documentElement.style;
  if (!/^#[0-9a-fA-F]{6}$/.test(hex || '')) { root.removeProperty('--btn-accent'); root.removeProperty('--btn-accent-fg'); return; }
  root.setProperty('--btn-accent', hex);
  root.setProperty('--btn-accent-fg', _accentFg(hex));
}

async function loadAppearance() {
  const a = await api('GET', '/api/admin/appearance').catch(() => ({}));
  if (a.company_color) {
    $('company-color').value = a.company_color;
    _applyCompanyColor(a.company_color);
  }
  $('accent-color').value = a.accent_color || '#0078d4';
  _applyAccentColor(a.accent_color);
  _renderCompanyLogo(a.company_logo || '');
  $('company-name').value = a.company_name || '';
}

async function saveCompanyName() {
  const r = await api('PUT', '/api/admin/appearance', { company_name: $('company-name').value });
  if (r.error) { showMsg('appearance-msg', r.error, false); return; }
  $('company-name').value = r.company_name || '';
  showMsg('appearance-msg', t('adm.js.companyname_saved'), true);
}

function _renderCompanyLogo(logo) {
  $('company-logo-preview').innerHTML = logo
    ? `<img src="${logo}" alt="Logo" style="max-height:36px;max-width:220px;">`
    : `<span style="color:var(--muted);font-size:12px;">${esc(t('adm.js.no_logo'))}</span>`;
  $('company-logo-remove').classList.toggle('hidden', !logo);
}

function pickCompanyLogo() {
  $('company-logo-file').value = '';
  $('company-logo-file').click();
}

async function _companyLogoSelected(input) {
  const file = input.files?.[0];
  if (!file) return;
  const dataUrl = await new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      // druckscharf: max. 240px hoch / 900px breit, nie hochskalieren
      const k = Math.min(1, 240 / img.height, 900 / img.width);
      const h = Math.max(1, Math.round(img.height * k)), w = Math.max(1, Math.round(img.width * k));
      const canvas = Object.assign(document.createElement('canvas'), { width: w, height: h });
      const g = canvas.getContext('2d');
      g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
      g.drawImage(img, 0, 0, w, h);
      resolve(canvas.toDataURL('image/png'));
    };
    img.onerror = () => reject(new Error(t('adm.js.img_error')));
    img.src = URL.createObjectURL(file);
  }).catch(e => { showMsg('appearance-msg', e.message, false); return null; });
  if (!dataUrl) return;
  const r = await api('PUT', '/api/admin/appearance', { company_logo: dataUrl });
  if (r.error) { showMsg('appearance-msg', r.error, false); return; }
  _renderCompanyLogo(r.company_logo || '');
  showMsg('appearance-msg', t('adm.js.companylogo_saved'), true);
}

async function removeCompanyLogo() {
  const r = await api('PUT', '/api/admin/appearance', { company_logo: '' });
  if (r.error) { showMsg('appearance-msg', r.error, false); return; }
  _renderCompanyLogo('');
  showMsg('appearance-msg', t('adm.js.logo_removed'), true);
}

async function saveCompanyColor() {
  try {
    const color = $('company-color').value;
    const r = await api('PUT', '/api/admin/appearance', { company_color: color });
    if (r.error) { showMsg('appearance-msg', r.error, false); return; }
    _applyCompanyColor(color);
    showMsg('appearance-msg', t('adm.js.color_saved'), true);
  } catch (e) { showMsg('appearance-msg', e.message, false); }
}

async function resetCompanyColor() {
  try {
    await api('PUT', '/api/admin/appearance', { company_color: '' });
    $('company-color').value = '#1b1a19';
    document.querySelector('header').style.background = '';
    showMsg('appearance-msg', t('adm.js.color_reset'), true);
  } catch (e) { showMsg('appearance-msg', e.message, false); }
}

async function saveAccentColor() {
  try {
    const color = $('accent-color').value;
    const r = await api('PUT', '/api/admin/appearance', { accent_color: color });
    if (r.error) { showMsg('appearance-msg', r.error, false); return; }
    _applyAccentColor(color);
    showMsg('appearance-msg', t('adm.js.accent_saved'), true);
  } catch (e) { showMsg('appearance-msg', e.message, false); }
}

async function resetAccentColor() {
  try {
    await api('PUT', '/api/admin/appearance', { accent_color: '' });
    $('accent-color').value = '#0078d4';
    _applyAccentColor('');
    showMsg('appearance-msg', t('adm.js.accent_reset'), true);
  } catch (e) { showMsg('appearance-msg', e.message, false); }
}

/* ── Zeiterfassung: Budgetprüfung ────────────────────────────────────────── */
let _actTypes = [], _actInUse = new Set(), _actWarranty = '';

async function loadTimeSettings() {
  const s = await api('GET', '/api/admin/time-settings').catch(() => ({}));
  if (s.time_budget_pct !== undefined) $('budget-pct').value = s.time_budget_pct;
  if (s.time_unreleased_mode) $('unreleased-mode').value = s.time_unreleased_mode;
  _applyListSettings(s);
}

/* Einstellbare Listen (Issue #18): Leistungsarten, eigene Abwesenheitsarten, Personentag */
function _applyListSettings(s) {
  if (Array.isArray(s.activity_types)) _actTypes = s.activity_types.map(x => ({ ...x, old: x.name }));
  _actInUse = new Set(s.activity_types_in_use || []);
  _actWarranty = s.activity_type_warranty || '';
  if ($('absence-kinds-custom')) $('absence-kinds-custom').value = (s.absence_kinds_custom || []).join(', ');
  if ($('hours-per-day') && s.hours_per_day) $('hours-per-day').value = s.hours_per_day;
  if (Array.isArray(s.time_periods)) _periods = s.time_periods;
  renderActTypes();
  renderLockMonths();
}

/* Monatssperre der Zeiterfassung (Issue #23): Sperren und Entsperren gelten sofort.
   Vorher erst mit dem „Speichern“ der Karte — der Monat stand da und war nicht gesperrt. */
let _periods = [];   // [{month, hours, entries, locked}], neuester zuerst (db.time_periods)
function renderLockMonths() {
  const box = $('lock-months-list');
  if (!box) return;
  const now = new Date(), prev = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const cur = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  // Auf- und Zugeklapptes bleibt beim Neuzeichnen; anfangs offen: laufendes Jahr und das des Vormonats
  const was = Object.fromEntries([...box.querySelectorAll('details')].map(d => [d.dataset.year, d.open]));
  const open = y => was[y] ?? [now.getFullYear(), prev.getFullYear()].includes(+y);
  const num = (v, digits) => esc(Number(v).toLocaleString(_locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  const row = p => {
    const label = _lockLabel(p.month), verb = t(p.locked ? 'adm.lock.remove' : 'adm.lock.lock');
    return `<tr><td>${esc(label)}${p.month === cur ? ` <span class="now">${esc(t('adm.lock.current'))}</span>` : ''}</td>
      <td class="num">${num(p.hours, 2)} h</td><td class="num cnt">${num(p.entries, 0)}</td>
      <td><span class="badge ${p.locked ? 'badge-kind' : 'badge-open'}">${esc(t(p.locked ? 'adm.lock.is_locked' : 'adm.lock.is_open'))}</span></td>
      <td class="act"><button type="button" class="btn btn-ghost" data-month="${esc(p.month)}" data-on-click="_lockMonthToggle('${escJs(p.month)}', ${!p.locked})"
        aria-label="${esc(label)}: ${esc(verb)}">${esc(verb)}</button></td></tr>`;
  };
  box.innerHTML = [...new Set(_periods.map(p => p.month.slice(0, 4)))].map(y => {
    const rows = _periods.filter(p => p.month.startsWith(y));
    return `<details class="apidoc-fold lock-year" data-year="${esc(y)}"${open(y) ? ' open' : ''}>
      <summary>${esc(y)} <span>${esc(t('adm.lock.year_sum', { n: rows.filter(p => p.locked).length, all: rows.length }))}</span></summary>
      <table class="lock-table"><thead><tr><th>${esc(t('adm.lock.month'))}</th><th class="num">${esc(t('adm.lock.hours'))}</th>
        <th class="num cnt">${esc(t('adm.lock.entries'))}</th><th>${esc(t('adm.lock.status'))}</th><th aria-label="${esc(t('adm.lock.action'))}"></th></tr></thead>
      <tbody>${rows.map(row).join('')}</tbody></table></details>`;
  }).join('');
}

const _lockLabel = m => m.slice(5, 7) + '/' + m.slice(0, 4);

/* 'JJJJ-MM' oder ''. Browser ohne Monatsauswahl (Safari, Firefox) zeigen ein Textfeld:
   dort gilt auch 11/2026, 11.2026 und 2026/11. */
function _parseMonth(text) {
  const s = String(text || '').trim();
  let m = s.match(/^(\d{4})[-./ ](\d{1,2})$/);
  if (!m && (m = s.match(/^(\d{1,2})[-./ ](\d{4})$/))) m = [s, m[2], m[1]];
  return m && +m[2] >= 1 && +m[2] <= 12 ? `${m[1]}-${m[2].padStart(2, '0')}` : '';
}

async function lockMonthAdd() {
  const month = _parseMonth($('lock-month-new').value);
  if (!month) { showMsg('lock-months-msg', t('adm.lock.choose'), false); $('lock-month-new').focus(); return; }
  if (await _saveLockMonth(month, true)) $('lock-month-new').value = '';
}

/* Schickt nur die Sperrliste (übrige Eingaben der Karte bleiben unberührt) und geht vom
   gespeicherten Stand aus, damit eine Sperre eines anderen Admins nicht verloren geht. */
async function _saveLockMonth(month, lock) {
  try {
    const cur = await api('GET', '/api/admin/time-settings');
    if (cur.error || !Array.isArray(cur.time_locked_months)) throw new Error(cur.error || t('adm.lock.failed'));
    const months = cur.time_locked_months.filter(m => m !== month);
    if (lock) months.push(month);
    const r = await api('PUT', '/api/admin/time-settings', { time_locked_months: months });
    if (r.error || !Array.isArray(r.time_locked_months)) throw new Error(r.error || t('adm.lock.failed'));
    _periods = r.time_periods || [];
    renderLockMonths();
    const box = $('lock-months-list').querySelector(`details[data-year="${month.slice(0, 4)}"]`);
    if (box) box.open = true;   // der geänderte Monat ist immer zu sehen
    showMsg('lock-months-msg', t(lock ? 'adm.lock.locked' : 'adm.lock.unlocked', { m: _lockLabel(month) }), true);
    return true;
  } catch (e) { showMsg('lock-months-msg', e.message, false); return false; }
}

function renderActTypes() {
  const box = $('act-types-list');
  if (!box) return;
  box.innerHTML = _actTypes.map((a, i) => `
    <div class="list-row">
      <input type="text" value="${esc(a.name)}" maxlength="60" style="flex:0 1 280px;"
             aria-label="${esc(t('adm.lists.activity_name'))}" data-on-input="_actTypeSet(${i}, 'name', this.value, true)" autocomplete="off">
      <label class="chk">
        <input type="checkbox"${a.budget ? ' checked' : ''} data-on-change="_actTypeSet(${i}, 'budget', this.checked)"> ${esc(t('adm.lists.counts_budget'))}
      </label>
      ${_actInUse.has(a.old) ? `<span class="hint">${esc(t('adm.lists.in_use'))}</span>`
        : `<button class="btn btn-ghost btn-mini" data-on-click="_actTypeRemove(${i})" title="${esc(t('adm.js.remove'))}" aria-label="${esc(t('adm.js.remove'))}">✕</button>`}
    </div>`).join('');
  renderActWarranty();
}

function renderActWarranty() {
  const sel = $('act-warranty');
  if (!sel) return;
  const cur = sel.value || _actWarranty;
  sel.innerHTML = `<option value="">${esc(t('adm.lists.warranty_none'))}</option>` +
    _actTypes.filter(a => a.name.trim()).map(a => `<option value="${esc(a.name.trim())}"${a.name.trim() === cur ? ' selected' : ''}>${esc(a.name.trim())}</option>`).join('');
}

function actTypeAdd() {
  _actTypes.push({ name: '', budget: true, old: '' });
  renderActTypes();
}

async function saveTimeSettings(msgId = 'time-settings-msg') {
  try {
    const body = { time_budget_pct: $('budget-pct').value,
                   time_unreleased_mode: $('unreleased-mode').value };
    if ($('act-types-list')) {
      body.activity_types = _actTypes.filter(a => a.name.trim())
        .map(a => ({ name: a.name.trim(), budget: !!a.budget, ...(a.old ? { old: a.old } : {}) }));
      body.activity_type_warranty = $('act-warranty').value;
      body.absence_kinds_custom = $('absence-kinds-custom').value.split(',').map(x => x.trim()).filter(Boolean);
      body.hours_per_day = $('hours-per-day').value;
    }
    const r = await api('PUT', '/api/admin/time-settings', body);
    if (r.error) { showMsg(msgId, r.error, false); return; }
    $('budget-pct').value = r.time_budget_pct;
    $('unreleased-mode').value = r.time_unreleased_mode;
    _applyListSettings(r);
    showMsg(msgId,
            msgId !== 'time-settings-msg' ? t('adm.js.saved') : r.time_budget_pct > 0
              ? t('adm.js.budget_saved_pct', { p: r.time_budget_pct })
              : t('adm.js.budget_saved_all'), true);
  } catch (e) { showMsg(msgId, e.message, false); }
}

/* ── Erinnerung an überfällige Aufgaben (Board-Pill) ──────────────────────── */
async function loadReminderSettings() {
  const s = await api('GET', '/api/admin/reminder-settings').catch(() => ({}));
  $('overdue-remind-enabled').checked = !!s.overdue_remind_enabled;
}

async function saveReminderSettings() {
  try {
    const r = await api('PUT', '/api/admin/reminder-settings',
                        { overdue_remind_enabled: $('overdue-remind-enabled').checked });
    if (r.error) { showMsg('reminder-settings-msg', r.error, false); return; }
    $('overdue-remind-enabled').checked = !!r.overdue_remind_enabled;
    showMsg('reminder-settings-msg',
            t(r.overdue_remind_enabled ? 'adm.js.overdue_saved_on' : 'adm.js.overdue_saved_off'), true);
  } catch (e) { showMsg('reminder-settings-msg', e.message, false); }
}

/* ── Projekte: Frist aus dem Meilenstein übernehmen ───────────────────────── */
async function loadProjectSettings() {
  const s = await api('GET', '/api/admin/project-settings').catch(() => ({}));
  $('milestone-due-inherit').checked = s.milestone_due_inherit !== false;
}

async function saveProjectSettings() {
  try {
    const r = await api('PUT', '/api/admin/project-settings',
                        { milestone_due_inherit: $('milestone-due-inherit').checked });
    if (r.error) { showMsg('project-settings-msg', r.error, false); return; }
    $('milestone-due-inherit').checked = !!r.milestone_due_inherit;
    showMsg('project-settings-msg',
            t(r.milestone_due_inherit ? 'adm.proj.saved_on' : 'adm.proj.saved_off'), true);
  } catch (e) { showMsg('project-settings-msg', e.message, false); }
}

/* ── Ticketnummern (interner Nummernkreis) ─────────────────────────────────── */
function _renderTicketPreview() {
  const prefix = $('tn-prefix').value.trim();
  const n      = parseInt($('tn-next').value, 10);
  let pad      = parseInt($('tn-padding').value, 10);
  if (!Number.isFinite(pad) || pad < 0) pad = 0;
  const num = Number.isFinite(n) ? String(n).padStart(pad, '0') : '—';
  $('tn-preview').textContent = $('tn-enabled').checked ? `${prefix}${num}` : t('adm.js.tn_disabled');
}

async function loadTicketSettings() {
  const s = await api('GET', '/api/admin/ticket-settings').catch(() => ({}));
  $('tn-enabled').checked = !!s.ticket_autonumber_enabled;
  if (s.ticket_number_prefix  !== undefined) $('tn-prefix').value  = s.ticket_number_prefix;
  if (s.ticket_number_next    !== undefined) $('tn-next').value    = s.ticket_number_next;
  if (s.ticket_number_padding !== undefined) $('tn-padding').value = s.ticket_number_padding;
  _renderTicketPreview();
}

async function saveTicketSettings() {
  try {
    const r = await api('PUT', '/api/admin/ticket-settings', {
      ticket_autonumber_enabled: $('tn-enabled').checked,
      ticket_number_prefix:      $('tn-prefix').value.trim(),
      ticket_number_next:        $('tn-next').value,
      ticket_number_padding:     $('tn-padding').value,
    });
    if (r.error) { showMsg('ticket-settings-msg', r.error, false); return; }
    $('tn-next').value = r.ticket_number_next;
    _renderTicketPreview();
    showMsg('ticket-settings-msg',
            r.ticket_autonumber_enabled
              ? t('adm.js.tn_saved_next', { n: $('tn-preview').textContent })
              : t('adm.js.tn_saved_off'), true);
  } catch (e) { showMsg('ticket-settings-msg', e.message, false); }
}

/* ── Abwesenheiten ───────────────────────────────────────────────────────── */

/* Arbeitstage als sieben Umschalter. Leer = Mo–Fr; genau das ist auch der
   Zustand, den eine Bestandsinstallation nach dem Upgrade hat — die Knöpfe zeigen
   dann Mo–Fr gedrückt, gespeichert wird aber weiterhin der leere Wert, solange
   niemand etwas ändert. */
function _workDayToggles(raw) {
  const gesetzt = String(raw || '').split(/[,;]/).map(n => parseInt(n, 10)).filter(n => n >= 1 && n <= 7);
  const aktiv = gesetzt.length ? gesetzt : [1, 2, 3, 4, 5];
  return t('adm.js.wd_short').split(',').map((label, i) => {
    const wd = i + 1;
    const an = aktiv.includes(wd);
    return `<button type="button" class="wd-toggle" data-wd="${wd}" aria-pressed="${an}"
      data-on-click="togglePressed(this)">${esc(label)}</button>`;
  }).join('');
}

/* ── Abwesenheiten ──────────────────────────────────────────────────────────
   Erfassen und Verwalten. Die Kapazitätswirkung rechnet der Server; hier steht
   als einzige Zahl die Summe der Arbeitstage, damit ein Admin sieht, was eine
   Abwesenheit kostet, bevor er sie speichert. */

let _absKinds = ['urlaub', 'krank', 'fortbildung', 'sonstiges'];
let _absList  = [];

/* Ortszeit-ISO. toISOString() rechnet nach UTC und liefert am frühen Morgen
   östlich von Greenwich den Vortag. */
function _heuteIso(d) {
  const x = d || new Date();
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`;
}

function _absWorkDaysOf(role) {
  const raw = String((_employees[role] || {}).work_days || '');
  const set = raw.split(/[,;]/).map(n => parseInt(n, 10)).filter(n => n >= 1 && n <= 7);
  return set.length ? set : [1, 2, 3, 4, 5];
}

/* Arbeitstage einer Abwesenheit — Zwilling von routes._absent_day_sum, aber nur
   für die Anzeige. Halbe Tage zählen 0,5. */
function _absDays(a) {
  const tage = _absWorkDaysOf(a.role);
  const von = new Date(a.start_date + 'T00:00:00');
  const bis = new Date(a.end_date + 'T00:00:00');
  if (isNaN(von) || isNaN(bis) || bis < von) return 0;
  let n = 0;
  for (const d = new Date(von); d <= bis; d.setDate(d.getDate() + 1)) {
    const wt = ((d.getDay() + 6) % 7) + 1;
    if (!tage.includes(wt)) continue;
    const iso = _heuteIso(d);
    const istErster = iso === a.start_date, istLetzter = iso === a.end_date;
    if (istErster && a.start_half === 'pm') n += 0.5;
    else if (istLetzter && a.end_half === 'am') n += 0.5;
    else n += 1;
  }
  return n;
}

function _initAbsenceUi() {
  const el = id => $(id);
  const rollen = _absRoleOptionsHtml();
  if (el('abs-filter-role')) {
    el('abs-filter-role').innerHTML = `<option value="">${esc(t('adm.abs.all_emps'))}</option>` + rollen;
    el('abs-filter-role').onchange = loadAbsences;
  }
  if (el('abs-only-future')) el('abs-only-future').onchange = loadAbsences;
}

function _absRoleOptionsHtml() {
  const rollen = [...new Set([...Object.keys(_roleConfig || {}), ...Object.keys(_employees || {})])]
    .filter(r => r !== 'inbox').sort();
  return rollen.map(r => {
    const name = (_employees[r] || {}).name || r;
    return `<option value="${esc(r)}">${esc(name)}</option>`;
  }).join('');
}

async function loadAbsences() {
  const rolle = ($('abs-filter-role') || {}).value || '';
  const nurKuenftig = ($('abs-only-future') || {}).checked;
  const q = new URLSearchParams();
  if (rolle) q.set('role', rolle);
  // Ein weites Fenster: die Liste ist die Verwaltungsfläche, nicht die Board-Sicht.
  q.set('from', nurKuenftig ? _heuteIso() : '2000-01-01');
  q.set('to', '2099-12-31');
  try {
    const r = await api('GET', '/api/absences?' + q.toString());
    _absList = (r && r.items) || [];
  } catch (e) {
    _absList = [];
    showMsg('abs-list-msg', e.message, false);
  }
  _renderAbsences();
}

function _renderAbsences() {
  const tbl = $('abs-table');
  if (!tbl) return;
  if (!_absList.length) {
    tbl.innerHTML = `<tr><td style="color:var(--muted);">${esc(t('adm.abs.none'))}</td></tr>`;
    return;
  }
  const kopf = `<tr><th>${esc(t('adm.ab.employee'))}</th><th>${esc(t('adm.ab.from'))}</th>`
    + `<th>${esc(t('adm.ab.to'))}</th><th>${esc(t('adm.abs.kind'))}</th>`
    + `<th style="text-align:right;">${esc(t('adm.abs.days'))}</th>`
    + `<th>${esc(t('adm.abs.note'))}</th><th></th></tr>`;
  const zeilen = _absList.map(a => {
    const name = (_employees[a.role] || {}).name || a.role;
    const halb = (a.start_half === 'pm' ? ' ' + esc(t('adm.abs.from_noon_short')) : '');
    const halb2 = (a.end_half === 'am' ? ' ' + esc(t('adm.abs.until_noon_short')) : '');
    return `<tr>
      <td>${esc(name)}</td>
      <td>${esc(_fmtDe(a.start_date))}${halb}</td>
      <td>${esc(_fmtDe(a.end_date))}${halb2}</td>
      <td>${esc(tAbsKind(a.kind))}</td>
      <td style="text-align:right;">${esc(_absDays(a).toLocaleString(_locale()))}</td>
      <td style="color:var(--muted);">${esc(a.note || '')}</td>
      <td style="text-align:right;white-space:nowrap;">
        <a class="btn btn-ghost" style="text-decoration:none;display:inline-block;" href="/?absence=${encodeURIComponent(a.id)}" title="${esc(t('abs.resolve_tt'))}">${esc(t('adm.abs.resolve'))}</a>
        <button class="btn btn-ghost" data-on-click="deleteAbsence('${esc(a.id)}')">${esc(t('adm.abs.delete'))}</button></td>
    </tr>`;
  }).join('');
  tbl.innerHTML = kopf + zeilen;
}

async function deleteAbsence(id) {
  if (!confirm(t('adm.abs.del_confirm'))) return;
  try {
    await api('DELETE', '/api/absences/' + id);
    showMsg('abs-list-msg', t('adm.abs.deleted'), true);
    loadAbsences();
  } catch (e) {
    showMsg('abs-list-msg', e.message, false);
  }
}

/* ── Feiertage ───────────────────────────────────────────────────────────── */
const _HOL_STATES = ['BW', 'BY', 'BE', 'BB', 'HB', 'HH', 'HE', 'MV', 'NI', 'NW', 'RP', 'SL', 'SN', 'ST', 'SH', 'TH'];
let _holLocs = [];

async function loadHolidays() {
  if (!$('hol-year').value) $('hol-year').value = new Date().getFullYear();
  if (!$('hol-state').options.length) {
    $('hol-state').innerHTML = _HOL_STATES.map(c => `<option value="${c}">${esc(t('adm.hol.st_' + c))}</option>`).join('');
  }
  try {
    _holLocs = (await api('GET', '/api/locations')) || [];
  } catch (e) { _holLocs = []; }
  const keep = $('hol-loc').value;
  $('hol-loc').innerHTML = `<option value="">${esc(t('adm.hol.all_locations'))}</option>`
    + _holLocs.map(l => `<option value="${esc(l.id)}">${esc(l.name)}</option>`).join('');
  $('hol-loc').value = keep;
  let items = [];
  try {
    items = ((await api('GET', '/api/admin/holidays?year=' + encodeURIComponent($('hol-year').value))) || {}).items || [];
  } catch (e) { showMsg('hol-msg', e.message, false); }
  const tbl = $('hol-table');
  if (!items.length) {
    tbl.innerHTML = `<tr><td style="color:var(--muted);">${esc(t('adm.hol.none'))}</td></tr>`;
    return;
  }
  const ort = id => id ? ((_holLocs.find(l => l.id === id) || {}).name || id) : t('adm.hol.all_locations');
  tbl.innerHTML = items.map(h => `<tr>
      <td style="white-space:nowrap;">${esc(fmtDate(h.date))}</td>
      <td>${esc(h.name)}</td>
      <td style="color:var(--muted);">${esc(ort(h.location_id))}</td>
      <td style="text-align:right;"><button class="btn btn-ghost btn-sm" data-on-click="deleteHoliday('${escJs(h.id)}')">${esc(t('adm.abs.delete'))}</button></td>
    </tr>`).join('');
}

async function generateHolidays() {
  try {
    const r = await api('POST', '/api/admin/holidays/generate', {
      year: parseInt($('hol-year').value, 10), state: $('hol-state').value,
      location_id: $('hol-loc').value, language: LANG,
    });
    showMsg('hol-msg', t('adm.hol.generated', { n: r.added, m: r.existing }), true);
    loadHolidays();
  } catch (e) { showMsg('hol-msg', e.message, false); }
}

async function addHoliday() {
  const date = $('hol-date').value, name = $('hol-name').value.trim();
  if (!date || !name) { showMsg('hol-msg', t('adm.hol.need_fields'), false); return; }
  try {
    await api('POST', '/api/admin/holidays', { date, name, location_id: $('hol-loc').value });
    $('hol-name').value = '';
    if (date.slice(0, 4) !== String($('hol-year').value)) $('hol-year').value = date.slice(0, 4);
    showMsg('hol-msg', t('adm.hol.added'), true);
    loadHolidays();
  } catch (e) { showMsg('hol-msg', e.message, false); }
}

async function deleteHoliday(id) {
  try {
    await api('DELETE', '/api/admin/holidays/' + encodeURIComponent(id));
    loadHolidays();
  } catch (e) { showMsg('hol-msg', e.message, false); }
}

/* ── AI-Einstellungen ────────────────────────────────────────────────────── */
// Funktion statt Konstante: die Texte müssen zur Laufzeit-Sprache aufgelöst werden
function _aiHints() {
  return {
    openai:    { url: t('adm.js.ai_openai_url'),    model: t('adm.js.ai_openai_model') },
    anthropic: { url: t('adm.js.ai_anthropic_url'), model: t('adm.js.ai_anthropic_model') },
    disabled:  { url: t('adm.js.ai_disabled_url'),  model: '' },
  };
}

const _LMSTUDIO_DEFAULT_URL = 'http://host.docker.internal:1234/v1';

function updateAiHints() {
  const provider = $('ai-provider').value;
  const hints = _aiHints();
  const h = hints[provider] || hints.openai;
  const off = provider === 'disabled';
  $('ai-url-hint').textContent   = off ? '' : h.url;
  $('ai-model-hint').textContent = h.model;
  $('ai-off-hint').textContent   = off ? h.url : '';
  $('ai-off-hint').classList.toggle('hidden', !off);
  $('ai-conn-fields').classList.toggle('hidden', off);   // ohne KI gibt es nichts zu verbinden
  // Beim Provider-Wechsel die jeweils fremde Default-URL nicht stehen lassen
  if (provider === 'anthropic' && $('ai-base-url').value === _LMSTUDIO_DEFAULT_URL) {
    $('ai-base-url').value = '';
  }
  if (provider === 'openai' && !$('ai-base-url').value) {
    $('ai-base-url').value = _LMSTUDIO_DEFAULT_URL;
  }
}

async function loadAiSettings() {
  const s = await api('GET', '/api/admin/ai-settings');
  _applyAiConnection(s);
  _applyAiOptions(s);
  _applyPlanning(s);
}

/* Jede Karte speichert nur ihre eigenen Felder und liest danach auch nur diese neu ein —
   Eingaben in den Nachbarkarten bleiben stehen. */
async function _saveAiPart(body, msgId, okText, apply) {
  try {
    const s = await api('PUT', '/api/admin/ai-settings', body);
    if (s.error) { showMsg(msgId, s.error, false); return; }
    apply(s);
    showMsg(msgId, okText, true);
  } catch (e) { showMsg(msgId, e.message, false); }
}

/* ── Karte „KI-Verbindung“: eingerichtet = eine Zeile, sonst das Formular ── */
let _aiConn = {}, _aiConnBase = '';
const _AI_CONN_FIELDS = ['ai-provider', 'ai-base-url', 'ai-api-key', 'ai-model', 'ai-timeout'];
const _aiConnState = () => _AI_CONN_FIELDS.map(id => $(id).value).join('\n');

function _aiConnReady(s) {
  if (s.ai_provider === 'disabled') return true;
  if (s.ai_provider === 'anthropic') return !!s.ai_api_key;
  return !!(s.ai_api_key || s.ai_model || (s.ai_base_url && s.ai_base_url !== _LMSTUDIO_DEFAULT_URL));
}

function _applyAiConnection(s) {
  _aiConn = s;
  const off = s.ai_provider === 'disabled';
  $('ai-provider').value      = s.ai_provider || 'openai';
  $('ai-base-url').value      = s.ai_base_url || '';
  $('ai-api-key').value       = '';
  $('ai-api-key').placeholder = s.ai_api_key ? t('adm.js.key_saved_ph') : t('adm.js.no_key_ph');
  $('ai-model').value         = s.ai_model || '';
  $('ai-timeout').value       = s.ai_timeout || '120';
  updateAiHints();
  _aiConnBase = _aiConnState();
  $('ai-conn-name').textContent = off ? t('adm.ai.sum_off')
    : (s.ai_provider === 'anthropic' ? 'Anthropic (Claude)' : t('adm.ai.sum_openai')) + ' · ' + (s.ai_model || t('adm.ai.sum_auto'));
  $('ai-conn-meta').textContent = off ? _aiHints().disabled.url
    : [s.ai_base_url || (s.ai_provider === 'anthropic' ? 'https://api.anthropic.com' : ''),
       t(s.ai_api_key ? 'adm.ai.sum_key' : 'adm.ai.sum_nokey')].filter(Boolean).join(' · ');
  $('btn-ai-test').classList.toggle('hidden', off);
  document.querySelectorAll('.ai-off').forEach(el => el.classList.toggle('hidden', !off));
  document.querySelectorAll('.ai-opts').forEach(el => { el.disabled = off; });
  _aiConnForm(!_aiConnReady(s));
}

function _aiConnForm(open) {
  $('ai-conn-form').classList.toggle('hidden', !open);
  $('ai-conn-sum').classList.toggle('hidden', open);
  $('btn-ai-save').classList.toggle('hidden', !open);
  $('btn-ai-cancel').classList.toggle('hidden', !open || !_aiConnReady(_aiConn));
  $('ai-conn-actions').classList.toggle('hidden', !open && _aiConn.ai_provider === 'disabled');
  _aiConnDirty();
}

function _aiConnDirty() {
  $('ai-dirty').classList.toggle('hidden', _aiConn.ai_provider === 'disabled'
    || $('ai-conn-form').classList.contains('hidden') || _aiConnState() === _aiConnBase);
}

function editAiConnection() { _aiConnForm(true); $('ai-provider').focus(); }
function cancelAiConnection() { _applyAiConnection(_aiConn); $('btn-ai-edit').focus(); }

function saveAiConnection() {
  return _saveAiPart({
    ai_provider: $('ai-provider').value,
    ai_base_url: $('ai-base-url').value,
    ai_api_key:  $('ai-api-key').value,
    ai_model:    $('ai-model').value,
    ai_timeout:  $('ai-timeout').value,
  }, 'ai-msg', t('adm.js.ai_saved'), s => { _applyAiConnection(s); if (_aiConnReady(s)) $('btn-ai-edit').focus(); });
}

/* ── Karten „Bei neuen Aufgaben“ und „Beim Verteilen“ ── */
const _AI_NEW = { 'ai-auto-classify': 'ingest_auto_classify', 'ai-auto-milestone': 'milestone_auto_assign',
                  'ai-estimate': 'estimate_auto', 'ai-title-spellcheck': 'title_spellcheck' };
const _AI_DISPATCH = { 'ai-dispatch-assign': 'dispatch_assign_employee', 'ai-fill-priority': 'dispatch_fill_priority',
                       'ai-fill-tags': 'dispatch_fill_tags', 'ai-fill-description': 'dispatch_fill_description',
                       'ai-fill-estimate': 'dispatch_fill_estimate', 'ai-fill-milestone': 'dispatch_fill_milestone',
                       'ai-fill-tasktype': 'dispatch_fill_task_type' };
const _AI_OFF_BY_DEFAULT = ['ingest_auto_classify', 'milestone_auto_assign'];

function _applyAiOptions(s, map = { ..._AI_NEW, ..._AI_DISPATCH }) {
  for (const [id, key] of Object.entries(map)) {
    $(id).checked = (s[key] ?? (_AI_OFF_BY_DEFAULT.includes(key) ? '0' : '1')) === '1';
  }
}
function _saveAiOptions(map, msgId) {
  const body = Object.fromEntries(Object.entries(map).map(([id, key]) => [key, $(id).checked ? '1' : '0']));
  return _saveAiPart(body, msgId, t('adm.js.ai_saved'), s => _applyAiOptions(s, map));
}
function saveAiNew() { return _saveAiOptions(_AI_NEW, 'ai-new-msg'); }
function saveAiDispatch() { return _saveAiOptions(_AI_DISPATCH, 'ai-disp-msg'); }

/* ── Budget & Zeiten → „Planungszeitraum“ (dispatch_default_days, gespeichert in Tagen) ──
   Nur ganze Wochen zur Auswahl: die Kapazität zählt angefangene Wochen voll, Fristen und
   Abwesenheiten dagegen tagesgenau. Ein krummer Altwert bleibt wählbar, bis man ihn ändert. */
const _PLAN_WEEKS = [1, 2, 3, 4, 6, 8, 12];
let _planDays = 14;
function _applyPlanning(s) {
  _planDays = Math.min(365, Math.max(1, parseInt(s.dispatch_default_days, 10) || 14));
  const opts = _PLAN_WEEKS.map(w => [w * 7, t(w === 1 ? 'adm.plan.week' : 'adm.plan.n_weeks', { n: w })]);
  if (!opts.some(([d]) => d === _planDays)) opts.unshift([_planDays, t('adm.plan.old', { n: _planDays })]);
  $('plan-weeks').innerHTML = opts.map(([d, l]) => `<option value="${d}">${esc(l)}</option>`).join('');
  $('plan-weeks').value = String(_planDays);
  $('ai-prio-days').value = s.prio_schedule_days || '2';
  _planHint();
}
function _planHint() {
  const d = parseInt($('plan-weeks').value, 10);
  $('plan-weeks-note').textContent = !_PLAN_WEEKS.includes(d / 7) ? t('adm.plan.old_hint') : d > 56 ? t('adm.plan.long_hint') : '';
}
function savePlanning() {
  return _saveAiPart({ dispatch_default_days: $('plan-weeks').value, prio_schedule_days: $('ai-prio-days').value },
                     'plan-msg', t('adm.plan.saved'), _applyPlanning);
}
function gotoPlanning() {
  switchTab('budget');
  _admGoto($('plan-weeks').closest('.card').id);
}

/* ── AI Skills (Prompts, je Bearbeiten/Speichern/Abbrechen) ──────────────────
   Prompt-Setting-Key → Textarea-Element-ID. Alle Felder starten gesperrt
   (readonly); Bearbeiten entsperrt genau ein Feld, Speichern schreibt nur
   diesen Key, Abbrechen setzt den zuletzt geladenen Wert zurück (Undo). */
const AI_PROMPTS = {
  classify_prompt:  'ai-classify-prompt',
  dispatch_guide:   'ai-dispatch-guide',
  estimate_guide:   'ai-estimate-guide',
  spellcheck_prompt:'ai-spellcheck-prompt',
  time_text_prompt: 'ai-time-text-prompt',
  step_activity_prompt: 'ai-step-activity-prompt',
  overbooking_review_prompt: 'ai-overbook-prompt',
  overbooking_signal_words:  'ai-overbook-words',
  suggest_prompt:   'ai-suggest-prompt',
  offer_prompt:     'ai-offer-prompt',
  agreement_prompt: 'ai-agreement-prompt',
  briefing_prompt:  'ai-briefing-prompt',
  milestone_prompt: 'ai-milestone-prompt',
  estimate_prompt:  'ai-estimate-prompt',
  tasktype_prompt:  'ai-tasktype-prompt',
  intake_prompt:    'ai-intake-prompt',
};
let _promptOrig = {};   // zuletzt geladener Wert je Key — Basis fürs Abbrechen

async function loadAiSkills() {
  const s = await api('GET', '/api/admin/ai-settings');
  for (const [key, id] of Object.entries(AI_PROMPTS)) {
    _promptOrig[key] = s[key] || '';
    $(id).value = _promptOrig[key];
    _promptLock(key, false);   // gesperrt starten
  }
  $('prompt-lang').value = s.prompt_language || 'de';
}

// editing=true → entsperrt (Bearbeiten sichtbar aus, Speichern/Abbrechen an)
function _promptLock(key, editing) {
  const ta = $(AI_PROMPTS[key]);
  ta.readOnly = !editing;
  $('pe-' + key).classList.toggle('hidden', editing);
  $('pa-' + key).classList.toggle('hidden', !editing);
}

function promptEdit(key) {
  _promptLock(key, true);
  const ta = $(AI_PROMPTS[key]);
  ta.focus();
}

function promptCancel(key) {
  $(AI_PROMPTS[key]).value = _promptOrig[key] || '';   // Undo auf letzten Stand
  _promptLock(key, false);
}

async function promptSave(key) {
  const value = $(AI_PROMPTS[key]).value;
  try {
    await api('PUT', '/api/admin/ai-settings', { [key]: value });
    _promptOrig[key] = value;
    _promptLock(key, false);
    showMsg('aiskills-msg', t('adm.js.prompt_saved'), true);
  } catch (e) { showMsg('aiskills-msg', e.message, false); }
}

// „Alle Prompts auf Standard zurücksetzen" — setzt alle sichtbaren Prompts (inkl.
// Meilenstein-Vorlage) auf die gewählte Sprache; Hintergrund-Prompts bleiben EN.
async function resetPrompts() {
  const lang = $('prompt-lang').value;
  if (!confirm(t('adm.js.prompt_reset_confirm'))) return;
  try {
    await api('POST', '/api/admin/prompt-presets/apply', { language: lang });
    await loadAiSkills();
    await loadMilestoneTemplate();
    showMsg('aiskills-msg', t('adm.js.prompts_reset'), true);
  } catch (e) { showMsg('aiskills-msg', e.message, false); }
}

async function testAiSettings() {
  const btn = $('btn-ai-test');
  btn.disabled = true;
  btn.textContent = t('adm.js.testing');
  try {
    const r = await api('POST', '/api/admin/ai-settings/test');
    if (r.ok) {
      showMsg('ai-msg', r.model ? t('adm.js.conn_ok_model', { m: r.model }) : t('adm.js.conn_ok'), true);
    } else {
      showMsg('ai-msg', `❌ ${r.error}`, false);
    }
  } catch (e) { showMsg('ai-msg', e.message, false); }
  btn.disabled = false;
  btn.textContent = t('adm.ai.test');
}

/* ── Meilenstein-Vorlage ─────────────────────────────────────────────────── */
let _msTemplate = [];   // [{name, description, ai_keywords}]

function _msTplWhich() { return $('ms-tpl-which')?.value || 'it'; }

async function loadMilestoneTemplate() {
  const r = await api('GET', `/api/admin/milestone-template?template=${_msTplWhich()}`);
  _msTemplate = Array.isArray(r.template) ? r.template : [];
  if ($('ms-tpl-default') && r.default) $('ms-tpl-default').value = r.default;
  renderMilestoneTemplate();
}

async function saveTemplateDefault(value) {
  try {
    await api('PUT', '/api/admin/milestone-template', { default: value });
    showMsg('ms-tpl-msg', t('adm.js.ms_default_saved'), true);
  } catch (e) { showMsg('ms-tpl-msg', e.message, false); }
}

function renderMilestoneTemplate() {
  const box = $('ms-tpl-list');
  if (!box) return;
  if (!_msTemplate.length) {
    box.innerHTML = `<p class="hint">${esc(t('adm.js.ms_none'))}</p>`;
    return;
  }
  box.innerHTML = _msTemplate.map((m, i) => `
    <div class="ms-tpl-row" style="border:1px solid var(--border);border-radius:8px;padding:10px;margin-bottom:8px;">
      <div style="display:flex;gap:6px;align-items:center;margin-bottom:6px;">
        <button class="btn btn-ghost btn-mini" ${i === 0 ? 'disabled' : ''} data-on-click="msTplMove(${i},-1)" title="${esc(t('adm.js.ms_up'))}">▲</button>
        <button class="btn btn-ghost btn-mini" ${i === _msTemplate.length - 1 ? 'disabled' : ''} data-on-click="msTplMove(${i},1)" title="${esc(t('adm.js.ms_down'))}">▼</button>
        <input type="text" value="${esc(m.name || '')}" aria-label="${esc(t('adm.js.ms_name_ph'))}" placeholder="${esc(t('adm.js.ms_name_ph'))}" style="flex:1;font-weight:600;"
               data-on-input="_msTplSet(${i}, 'name', this.value)" autocomplete="off">
        <label style="display:flex;align-items:center;gap:6px;margin:0;font-size:12px;white-space:nowrap;" title="${esc(t('adm.js.ms_offset_title'))}">
          ${esc(t('adm.js.ms_offset'))}
          <input type="number" min="-52" max="104" step="1" style="width:64px;"
                 value="${m.golive_offset_weeks === null || m.golive_offset_weeks === undefined ? '' : esc(String(m.golive_offset_weeks))}"
                 aria-label="${esc(t('adm.js.ms_offset_title'))}"
                 data-on-input="_msTplOffset(${i}, this.value)">
        </label>
        <button class="btn btn-ghost btn-mini" style="color:var(--danger,#c8392b);" data-on-click="msTplRemove(${i})" title="${esc(t('adm.js.remove'))}">✕</button>
      </div>
      <input type="text" value="${esc(m.ai_keywords || '')}" aria-label="${esc(t('adm.js.ms_kw_ph'))}" placeholder="${esc(t('adm.js.ms_kw_ph'))}"
             style="width:100%;margin-bottom:6px;" data-on-input="_msTplSet(${i}, 'ai_keywords', this.value)" autocomplete="off">
      <textarea rows="2" aria-label="${esc(t('adm.js.ms_desc_ph'))}" placeholder="${esc(t('adm.js.ms_desc_ph'))}" style="width:100%;font-size:12px;"
                data-on-input="_msTplSet(${i}, 'description', this.value)">${esc(m.description || '')}</textarea>
    </div>
  `).join('');
}

function msTplAdd() {
  _msTemplate.push({ name: '', description: '', ai_keywords: '' });
  renderMilestoneTemplate();
  const inputs = $('ms-tpl-list').querySelectorAll('.ms-tpl-row input[type="text"]');
  if (inputs.length) inputs[inputs.length - 2]?.focus();
}

function msTplRemove(i) {
  _msTemplate.splice(i, 1);
  renderMilestoneTemplate();
}

function msTplMove(i, dir) {
  const j = i + dir;
  if (j < 0 || j >= _msTemplate.length) return;
  [_msTemplate[i], _msTemplate[j]] = [_msTemplate[j], _msTemplate[i]];
  renderMilestoneTemplate();
}

async function saveMilestoneTemplate() {
  const clean = _msTemplate
    .map(m => ({ name: (m.name || '').trim(), description: (m.description || '').trim(), ai_keywords: (m.ai_keywords || '').trim(),
                 golive_offset_weeks: m.golive_offset_weeks ?? null }))
    .filter(m => m.name);
  try {
    const r = await api('PUT', `/api/admin/milestone-template?template=${_msTplWhich()}`, { template: clean });
    _msTemplate = Array.isArray(r.template) ? r.template : clean;
    renderMilestoneTemplate();
    showMsg('ms-tpl-msg', t('adm.js.ms_saved', { n: _msTemplate.length }), true);
  } catch (e) { showMsg('ms-tpl-msg', e.message, false); }
}

/* ── HubSpot ─────────────────────────────────────────────────────────────── */
function _fmtSyncTime(iso) {
  if (!iso) return t('adm.js.hs_never');
  const d = new Date(iso);
  return t('adm.js.hs_last', { d: d.toLocaleString(_locale()) });
}

async function loadHubspot() {
  const s = await api('GET', '/api/admin/hubspot-settings');
  $('hs-enabled').checked     = s.hubspot_enabled === '1';
  $('hs-updates').checked     = s.hubspot_updates_enabled === '1';
  $('hs-customers-enabled').checked = s.hubspot_customers_enabled === '1';
  $('hs-token').value         = '';
  $('hs-token').placeholder   = s.hubspot_token ? t('adm.js.key_saved_ph') : 'pat-…';
  $('hs-interval').value      = s.hubspot_poll_interval || '300';
  $('hs-last-sync').textContent = _fmtSyncTime(s.hubspot_last_sync);
  $('hs-customers-last-sync').textContent = t('adm.hs.customers_last', { status: _fmtSyncTime(s.hubspot_customers_last_sync) });
  _renderHsResult(s.hubspot_last_result);
}

/* Ergebnis des letzten Laufs: Warnungen sichtbar machen (Deckel erreicht, Teilfehler) —
   ein unvollständiger Abgleich darf nie wie ein vollständiger aussehen. */
function _hsWarnText(w) {
  const tx = t('adm.hs.warn.' + w.code, { n: w.n || 0, d: w.detail || '' });
  return tx;
}
function _renderHsResult(r) {
  const el = $('hs-last-result');
  if (!el) return;
  if (!r) { el.textContent = ''; return; }
  if (!r.ok) { el.textContent = '❌ ' + t('adm.hs.last_run_failed', { e: r.error || '' }); return; }
  const warns = (r.warnings || []).map(_hsWarnText);
  el.textContent = warns.length ? '⚠ ' + warns.join(' · ')
                                : '✓ ' + t('adm.hs.last_run_ok', { f: r.fetched || 0, c: r.created || 0 });
}

async function saveHubspot() {
  try {
    await api('PUT', '/api/admin/hubspot-settings', {
      hubspot_enabled:       $('hs-enabled').checked ? '1' : '0',
      hubspot_updates_enabled: $('hs-updates').checked ? '1' : '0',
      hubspot_customers_enabled: $('hs-customers-enabled').checked ? '1' : '0',
      hubspot_token:         $('hs-token').value,
      hubspot_poll_interval: $('hs-interval').value,
    });
    showMsg('hs-msg', t('adm.js.saved'), true);
    loadHubspot();
  } catch (e) { showMsg('hs-msg', e.message, false); }
}

/* ── Stammdaten-Führung ──────────────────────────────────────────────────── */
async function loadMasterDataSettings() {
  const s = await api('GET', '/api/admin/master-data-settings');
  $('md-system').value = s.customer_master_system || 'none';
}

async function saveMasterDataSettings() {
  try {
    await api('PUT', '/api/admin/master-data-settings', { customer_master_system: $('md-system').value });
    showMsg('md-msg', t('adm.js.saved_now'), true);
  } catch (e) { showMsg('md-msg', e.message, false); }
}

async function testHubspot() {
  const btn = $('btn-hs-test');
  btn.disabled = true; btn.textContent = t('adm.js.testing');
  try {
    const r = await api('POST', '/api/admin/hubspot/test');
    if (r.ok) showMsg('hs-msg', t('adm.js.hs_conn_ok', { p: r.portal }), true);
    else      showMsg('hs-msg', `❌ ${r.error}`, false);
  } catch (e) { showMsg('hs-msg', e.message, false); }
  btn.disabled = false; btn.textContent = t('adm.hs.test');
}

async function syncHubspot() {
  const btn = $('btn-hs-sync');
  btn.disabled = true; btn.textContent = t('adm.js.syncing');
  try {
    const r = await api('POST', '/api/admin/hubspot/sync');
    if (r.ok) {
      const dup = r.duplicates?.length || 0;
      const cr = r.customers_result;
      showMsg('hs-msg', t('adm.js.sync_result', { f: r.fetched, c: r.created })
                        + (dup ? t('adm.js.sync_dup', { d: dup }) : '')
                        + (r.updated?.length ? t('adm.js.sync_upd', { u: r.updated.length }) : '')
                        + (r.update_error ? t('adm.js.sync_upd_err', { e: r.update_error }) : '')
                        + (cr ? t('adm.js.sync_customers', { co: cr.companies_fetched || 0, ct: cr.contacts_fetched || 0 }) : '')
                        + (r.customers_error ? t('adm.js.sync_customers_err', { e: r.customers_error }) : '') + '.'
                        + ((r.warnings || []).length ? ' ⚠ ' + r.warnings.map(_hsWarnText).join(' · ') : ''),
                        !r.update_error && !r.customers_error && !(r.warnings || []).length);
      loadHubspot();
    } else {
      showMsg('hs-msg', `❌ ${r.error}`, false);
    }
  } catch (e) { showMsg('hs-msg', e.message, false); }
  btn.disabled = false; btn.textContent = t('adm.hs.sync');
}

/* ── Schnittstellen-Schalter ─────────────────────────────────────────────── */
async function loadIngestSettings() {
  const s = await api('GET', '/api/admin/ingest-settings');
  $('ig-enabled').checked = s.ingest_enabled === '1';
  $('ig-updates').checked = s.ingest_updates_enabled === '1';
  $('ig-status').checked  = s.ingest_status_enabled === '1';
  $('ig-close').value     = s.ingest_close_behavior || 'mark';
  // Issue #7: doppelte Ticketnummern im Bestand → Eindeutigkeit noch nicht erzwungen
  const dups = s.ticket_duplicates || [];
  const box = $('ig-dups');
  box.classList.toggle('hidden', !dups.length);
  if (dups.length) {
    const list = dups.slice(0, 10).map(d => `${esc(d.ticket_id)} (${d.count}×)`).join(', ')
               + (dups.length > 10 ? ' …' : '');
    box.innerHTML = `<strong>${esc(t('adm.api.dups_title'))}</strong> ${esc(t('adm.api.dups_text'))}<br>${list}`;
  }
}

async function saveIngestSettings() {
  try {
    await api('PUT', '/api/admin/ingest-settings', {
      ingest_enabled:         $('ig-enabled').checked ? '1' : '0',
      ingest_updates_enabled: $('ig-updates').checked ? '1' : '0',
      ingest_status_enabled:  $('ig-status').checked ? '1' : '0',
      ingest_close_behavior:  $('ig-close').value,
    });
    showMsg('ig-msg', t('adm.js.saved_now'), true);
  } catch (e) { showMsg('ig-msg', e.message, false); }
}

/* ── Outlook-Add-in ──────────────────────────────────────────────────────── */
let _olSavedUrl = '';

function _olList(v) { return (v || '').split(',').filter(Boolean).join(', '); }

async function loadOutlook() {
  const s = await api('GET', '/api/admin/outlook-settings').catch(() => ({}));
  $('ol-enabled').checked   = !!s.outlook_enabled;
  $('ol-learn').checked     = !!s.outlook_learn_domains;
  $('ol-ai').checked        = !!s.outlook_domain_ai_fallback;
  $('ol-classify').checked  = !!s.outlook_auto_classify;
  $('ol-blocklist').value   = _olList(s.outlook_domain_blocklist);
  $('ol-internal').value    = _olList(s.outlook_internal_domains);
  $('ol-ambiguous').value   = _olList(s.outlook_ambiguous_domains);
  // Die Adresszeile ist nur ein VORSCHLAG (Platzhalter), kein Wert: früher stand sie als
  // Wert im Feld und wurde bei jedem Speichern mitgeschickt — über http://host:5050 schlug
  // dann schon das Speichern eines Häkchens fehl, über :5443 landete still die interne
  // Adresse im Manifest. Gesendet wird die Adresse nur, wenn sie geändert wurde.
  _olSavedUrl = s.outlook_public_url || '';
  $('ol-public-url').value = _olSavedUrl;
  $('ol-public-url').placeholder = location.protocol === 'https:' ? location.origin
                                                                  : 'https://dispatch.meinefirma.de';
  const emp = s.employee_domains || [];
  $('ol-employee-domains').textContent = emp.length
    ? t('adm.js.ol_emp_domains', { list: emp.join(', ') })
    : t('adm.js.ol_emp_domains_none');
  _olRenderStatus(s);
  loadOutlookStats();
  loadClientTokens();
}

function _olRenderStatus(s) {
  const notes = [];
  if (!s.addin_available) notes.push(t('adm.js.ol_no_build'));
  if (s.outlook_enabled && !s.outlook_public_url) notes.push(t('adm.js.ol_no_url'));
  if (s.outlook_enabled && !(s.outlook_internal_domains || '').trim()
      && !(s.employee_domains || []).length) notes.push(t('adm.js.ol_no_internal'));
  const box = $('ol-status');
  const vers = s.addin_version
    ? t('adm.js.ol_version', { build: s.addin_version, pkg: s.manifest_version || '—' }) : '';
  box.innerHTML = notes.map(n => `<div>⚠ ${esc(n)}</div>`).join('')
    + (vers ? `<div style="opacity:.8;">${esc(vers)}</div>` : '');
  // Gelb nur bei echten Warnungen — die reine Versionsangabe ist ein neutraler Hinweis.
  box.className = notes.length ? 'warn-note' : 'hint';
  box.classList.toggle('hidden', !notes.length && !vers);
}

async function loadOutlookStats() {
  const st = await api('GET', '/api/admin/outlook-stats').catch(() => null);
  if (!st) { $('ol-stats').textContent = ''; return; }
  const k = st.kinds || {}, m = st.methods || {};
  const tasks = k.task || 0, comments = k.comment || 0;
  const found = tasks - (m.none || 0);
  $('ol-stats').textContent = t('adm.js.ol_stats', {
    tasks, comments,
    pct: tasks ? Math.round(found * 100 / tasks) : 0,
  });
}

async function saveOutlook() {
  const body = {
    outlook_enabled:            $('ol-enabled').checked ? '1' : '0',
    outlook_learn_domains:      $('ol-learn').checked ? '1' : '0',
    outlook_domain_ai_fallback: $('ol-ai').checked ? '1' : '0',
    outlook_auto_classify:      $('ol-classify').checked ? '1' : '0',
    outlook_domain_blocklist:   $('ol-blocklist').value,
    outlook_internal_domains:   $('ol-internal').value,
    outlook_ambiguous_domains:  $('ol-ambiguous').value,
  };
  const url = $('ol-public-url').value.trim();
  if (url !== _olSavedUrl) body.outlook_public_url = url;
  try {
    await api('PUT', '/api/admin/outlook-settings', body);
    showMsg('ol-msg', t('adm.js.saved_now'), true);
    loadOutlook();
    return true;
  } catch (e) { showMsg('ol-msg', e.message, false); return false; }
}

async function downloadOutlookPackage() {
  // Leeres Feld: den Vorschlag aus der Adresszeile übernehmen — aber sichtbar, damit der
  // Admin sieht, welche Adresse ins Manifest geht.
  if (!$('ol-public-url').value.trim() && location.protocol === 'https:') {
    $('ol-public-url').value = location.origin;
  }
  if (!$('ol-public-url').value.trim()) {
    return showMsg('ol-msg', t('adm.js.ol_url_missing'), false);
  }
  // Erst speichern: der Server baut das Paket aus dem GESPEICHERTEN Wert. Ohne das
  // lieferte der Knopf nach einer ungespeicherten Änderung stillschweigend das Paket
  // zur alten Adresse.
  if (!await saveOutlook()) return;
  // Hausmuster für Downloads (vgl. extras.js): GET mit Session-Cookie, der Server
  // schickt Content-Disposition.
  window.location.href = '/api/admin/outlook-addin-package';
}

async function loadClientTokens() {
  const list = await api('GET', '/api/admin/client-tokens').catch(() => []);
  list.sort((a, b) => (a.username || '').localeCompare(b.username || '')
                      || (b.last_used_at || '').localeCompare(a.last_used_at || ''));
  const perUser = {};
  list.forEach(k => { perUser[k.user_id] = (perUser[k.user_id] || 0) + 1; });
  $('ol-tokens').innerHTML =
    `<tr><th>${esc(t('adm.js.tok_user'))}</th><th>${esc(t('adm.js.tok_device'))}</th><th>${esc(t('adm.js.keys_created'))}</th><th>${esc(t('adm.js.keys_used'))}</th><th>${esc(t('adm.js.tok_expires'))}</th><th></th></tr>` +
    (list.length ? list.map(k => `
      <tr>
        <td>${esc(k.username || '—')}</td>
        <td>${esc(k.name || '—')}</td>
        <td>${(k.created_at || '').slice(0, 10)}</td>
        <td>${k.last_used_at ? k.last_used_at.slice(0, 16).replace('T', ' ') : '—'}</td>
        <td>${(k.expires_at || '').slice(0, 10) || '—'}</td>
        <td style="text-align:right;white-space:nowrap;">
          <button class="btn btn-danger" data-on-click="deleteClientToken('${k.id}', '${escJs((k.username || '') + ' · ' + (k.name || ''))}')">${esc(t('adm.js.revoke'))}</button>
          ${perUser[k.user_id] > 1 ? `<button class="btn" data-on-click="deleteUserTokens('${k.user_id}', '${escJs(k.username || '')}')">${esc(t('adm.js.tok_revoke_all'))}</button>` : ''}
        </td>
      </tr>`).join('')
    : `<tr><td colspan="6" style="color:var(--muted);">${esc(t('adm.js.no_devices'))}</td></tr>`);
}

async function deleteClientToken(id, label) {
  if (!confirm(t('adm.js.tok_confirm', { name: label }))) return;
  try {
    await api('DELETE', '/api/admin/client-tokens/' + id);
    loadClientTokens();
  } catch (e) { showMsg('ol-tokens-msg', e.message, false); }
}

async function deleteUserTokens(userId, name) {
  if (!confirm(t('adm.js.tok_confirm_all', { name }))) return;
  try {
    await api('DELETE', '/api/admin/client-tokens/user/' + userId);
    loadClientTokens();
  } catch (e) { showMsg('ol-tokens-msg', e.message, false); }
}

/* ── API-Schlüssel ───────────────────────────────────────────────────────── */
async function loadApiKeys() {
  const list = await api('GET', '/api/admin/api-keys');
  $('keys-table').innerHTML =
    `<tr><th>${esc(t('adm.js.keys_name'))}</th><th>${esc(t('adm.api.scope_label'))}</th><th>${esc(t('adm.js.keys_key'))}</th><th>${esc(t('adm.js.keys_created'))}</th><th>${esc(t('adm.js.keys_used'))}</th><th></th></tr>` +
    (list.length ? list.map(k => `
      <tr>
        <td>${esc(k.name)}</td>
        <td>${esc(t('adm.api.scope_' + (k.scope || 'ingest').replace('-', '_')))}</td>
        <td><code>${esc(k.prefix)}…</code></td>
        <td>${(k.created_at || '').slice(0, 10)}</td>
        <td>${k.last_used_at ? k.last_used_at.slice(0, 16).replace('T', ' ') : '—'}</td>
        <td style="text-align:right;">
          <button class="btn btn-danger" data-on-click="deleteApiKey('${k.id}', '${escJs(k.name)}')">${esc(t('adm.js.revoke'))}</button>
        </td>
      </tr>`).join('')
    : `<tr><td colspan="6" style="color:var(--muted);">${esc(t('adm.js.no_keys'))}</td></tr>`);
}

async function createApiKey() {
  try {
    const r = await api('POST', '/api/admin/api-keys', { name: $('nk-name').value, scope: $('nk-scope').value });
    $('nk-name').value = '';
    $('token-box').classList.remove('hidden');
    $('token-box').innerHTML =
      `${esc(t('adm.js.token_note'))}<br><br><strong>${esc(r.token)}</strong>`;
    loadApiKeys();
  } catch (e) { showMsg('keys-msg', e.message, false); }
}

async function deleteApiKey(id, name) {
  if (!confirm(t('adm.js.key_revoke_confirm', { n: name }))) return;
  try {
    await api('DELETE', `/api/admin/api-keys/${id}`);
    loadApiKeys();
  } catch (e) { showMsg('keys-msg', e.message, false); }
}

/* ── CSV-Vorlage für den manuellen Import ───────────────────────────────────
   Spalten & Reihenfolge spiegeln die Zielfelder des Aufgabenimports (import.js
   _IMP_FIELDS); Überschriften sind so gewählt, dass die Auto-Zuordnung greift.
   Semikolon-getrennt, UTF-8 mit BOM (Excel-freundlich). */
function downloadImportTemplate() {
  const headers = ['Titel', 'Kunde', 'Nummer', 'Projekt', 'Beschreibung', 'Frist', 'Priorität', 'Aufwand (h)'];
  const rows = [
    ['Software-Update auf aktuelle Version', 'Muster GmbH',       'SV-1001', 'Wartung 2026',        'Update inkl. Vorabprüfung und Test in der Testumgebung.', '15.08.2026', 'Hoch',     '8'],
    ['Neuer Benutzer anlegen',               'Beispiel AG',        'SV-1002', '',                    'Anlage eines Hotline-Benutzers, Rechte wie Kollege Meier.', '18.07.2026', 'Niedrig',  '0,5'],
    ['Crystal-Report Rechnung anpassen',      'Muster GmbH',        'SV-1003', 'Belegwesen',          'Zusätzliches Feld „Bestellnummer" im Rechnungsformular.',  '31.07.2026', 'Mittel',   '4'],
    ['Datenmigration SQL-Server 2022',        'Nordwind Handel KG', 'SV-1004', 'Serverumzug',         'Migration der Datenbank auf den neuen SQL-Server.',   '05.09.2026', 'Kritisch', '16'],
    ['Schulung Warenwirtschaft',              'Beispiel AG',        'SV-1005', 'Einführung WaWi',     'Ganztagsschulung Modul Warenwirtschaft für 6 Anwender.',   '22.08.2026', 'Mittel',   '8'],
  ];
  const esc = v => {
    const s = String(v == null ? '' : v);
    return /[";\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  };
  const lines = [headers, ...rows].map(r => r.map(esc).join(';'));
  const csv = '﻿' + lines.join('\r\n') + '\r\n';
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'dispatcher-import-vorlage.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  showMsg('csvtpl-msg', t('adm.js.csv_downloaded'), true);
}

/* ── Auswertung: wer hat Aufgaben angelegt ──────────────────────────────── */
function _viaLabel(via) {
  const labels = {
    'manuell': t('adm.js.via_web'), 'app': t('adm.js.via_app'),
    'excel-import': t('adm.js.via_excel'), 'erp': 'ERP', 'hubspot': 'HubSpot',
    'outlook': 'Outlook', 'mcp': 'MCP', 'ki-text': t('adm.js.via_kitext'),
    'angebot': t('menu.orders'), '': '—',
  };
  return labels[via] ?? via;
}

async function loadReport() {
  try {
    const r = await api('GET', `/api/admin/task-creations?days=${$('report-days').value}`);
    $('report-summary').innerHTML =
      `<tr><th>${esc(t('adm.js.rep_by'))}</th><th>${esc(t('adm.js.rep_via'))}</th><th style="text-align:right;">${esc(t('adm.js.rep_count'))}</th></tr>` +
      (r.summary.length ? r.summary.map(s => `
        <tr>
          <td>${esc(s.created_by) || '—'}</td>
          <td>${esc(_viaLabel(s.created_via))}</td>
          <td style="text-align:right;font-weight:700;">${s.count}</td>
        </tr>`).join('')
      : `<tr><td colspan="3" style="color:var(--muted);">${esc(t('adm.js.rep_none'))}</td></tr>`);
    $('report-recent').innerHTML =
      `<tr><th>${esc(t('adm.js.rep_date'))}</th><th>${esc(t('adm.js.rep_task'))}</th><th>${esc(t('adm.js.rep_customer'))}</th><th>${esc(t('adm.js.rep_by'))}</th><th>${esc(t('adm.js.rep_via'))}</th></tr>` +
      (r.recent.length ? r.recent.map(task => `
        <tr>
          <td style="white-space:nowrap;">${esc((task.created_at || '').slice(0, 16).replace('T', ' '))}</td>
          <td>${esc(task.title)}</td>
          <td>${esc(task.customer) || '—'}</td>
          <td>${esc(task.created_by) || '—'}</td>
          <td>${esc(_viaLabel(task.created_via))}</td>
        </tr>`).join('')
      : `<tr><td colspan="5" style="color:var(--muted);">${esc(t('adm.js.rep_none'))}</td></tr>`);
  } catch (e) { showMsg('report-msg', e.message, false); }
}

/* ── Login-Historie ───────────────────────────────────────────────────────
   „Aktuell angemeldet" = Aktivitätsfenster (letzte 10 Min, users.last_activity);
   darunter je Benutzer die protokollierten Logins inkl. Fehlversuche. */
function _uaShort(ua) {
  ua = ua || '';
  const br = /Edg\//.test(ua) ? 'Edge'
    : /OPR\/|Opera/.test(ua) ? 'Opera'
    : /Firefox\//.test(ua) ? 'Firefox'
    : /Chrome\//.test(ua) ? 'Chrome'
    : /Safari\//.test(ua) ? 'Safari' : '';
  const os = /iPhone|iPad|iPod/.test(ua) ? 'iOS'
    : /Android/.test(ua) ? 'Android'
    : /Mac OS X|Macintosh/.test(ua) ? 'macOS'
    : /Windows/.test(ua) ? 'Windows'
    : /Linux/.test(ua) ? 'Linux' : '';
  const s = [br, os].filter(Boolean).join('/');
  return s || (ua ? ua.slice(0, 24) : '—');
}

function _agoMin(iso) {
  const then = new Date(iso).getTime();
  if (!then) return '';
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  return mins <= 0 ? t('adm.js.login_now') : t('adm.js.login_ago', { n: mins });
}

/* „Aktuell angemeldet" ist der grüne Punkt in der Benutzerliste. Fokus in der
   Liste bleibt beim 30-s-Neuaufbau erhalten (Pfeiltasten-Bedienung). */
async function loadLoginOnline() {
  try {
    const r = await api('GET', '/api/admin/online-users');
    _userOnline = Object.fromEntries((r.users || []).map(u => [u.username, u.last_activity]));
    const focusId = document.activeElement?.closest?.('#user-list .emp-item')?.dataset.id;
    _renderUserList();
    if (focusId) $('user-list').querySelector(`.emp-item[data-id="${CSS.escape(focusId)}"]`)?.focus();
  } catch (e) { /* stiller Fehler beim Auto-Refresh */ }
}

/* Anmeldungen des gewählten Benutzers (inkl. Fehlversuchen) unter dem Detail. */
async function loadUserLogins(id) {
  const box = $('user-logins');
  try {
    const r = await api('GET', `/api/admin/login-history?user_id=${encodeURIComponent(id)}`);
    if (id !== _userSelected || _userNew) return;   // inzwischen anderer Eintrag gewählt
    box.innerHTML = `<h4>${esc(t('adm.users.grp_logins'))}</h4><table>` +
      `<tr><th>${esc(t('adm.js.login_time'))}</th><th>${esc(t('adm.js.login_status'))}</th><th>${esc(t('adm.js.login_ip'))}</th><th>${esc(t('adm.js.login_browser'))}</th></tr>` +
      (r.rows.length ? r.rows.map(row => `
        <tr>
          <td style="white-space:nowrap;">${esc((row.created_at || '').slice(0, 16).replace('T', ' '))}</td>
          <td style="white-space:nowrap;"${row.success ? '' : ' class="is-fail"'}>${row.success ? '✓ ' + esc(t('adm.js.login_ok')) : '✗ ' + esc(t('adm.js.login_fail'))}</td>
          <td>${esc(row.ip) || '—'}</td>
          <td title="${esc(row.user_agent)}">${esc(_uaShort(row.user_agent))}</td>
        </tr>`).join('')
      : `<tr><td colspan="4" style="color:var(--muted);">${esc(t('adm.js.login_none'))}</td></tr>`) + '</table>';
  } catch (e) { box.innerHTML = ''; showMsg('users-msg', e.message, false); }
}

/* ── Sicherung & Rücksicherung (Tab „Datenbank", Abschnitt 1) ─────────────
   Die Sicherungen liegen im Daten-Volume; der nächtliche backup-Service und
   diese Oberfläche teilen sich denselben Ordner. Zwei Stellen kommen ohne den
   api()-Helfer aus: Downloads laufen über location.href (Session-Cookie +
   Content-Disposition, Hausmuster) und der Upload über FormData. */

function _bkSize(bytes) {
  const mb = bytes / (1024 * 1024);
  return (mb >= 1 ? mb.toFixed(1) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB');
}

function _bkKind(kind) {
  const key = 'adm.js.bk_kind_' + String(kind).replace(/-/g, '_');
  const label = t(key);
  return label === key ? kind : label;
}

async function loadBackups() {
  try {
    const r = await api('GET', '/api/admin/backups');
    const rows = r.backups || [];
    $('backup-list').innerHTML =
      `<tr><th>${esc(t('adm.js.bk_col_file'))}</th><th>${esc(t('adm.js.bk_col_kind'))}</th>` +
      `<th>${esc(t('adm.js.bk_col_size'))}</th><th>${esc(t('adm.js.bk_col_created'))}</th><th></th></tr>` +
      (rows.length ? rows.map(b => `
        <tr>
          <td style="font-family:ui-monospace,monospace;font-size:12.5px;">${esc(b.name)}</td>
          <td><span class="badge badge-kind">${esc(_bkKind(b.kind))}</span></td>
          <td>${esc(_bkSize(b.size))}</td>
          <td>${esc(String(b.created).replace('T', ' '))}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-ghost btn-sm" data-on-click="downloadBackup('${escJs(b.name)}')"><svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V3"/><path d="m7 10 5 5 5-5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/></svg>${esc(t('adm.js.bk_download'))}</button>
            <button class="btn btn-ghost btn-sm" data-on-click="restoreBackup('${escJs(b.name)}')">${esc(t('adm.js.bk_restore'))}</button>
            <button class="btn btn-danger btn-sm" data-on-click="deleteBackup('${escJs(b.name)}')">${esc(t('adm.js.bk_delete'))}</button>
          </td>
        </tr>`).join('')
        : `<tr><td colspan="5" style="color:var(--muted);">${esc(t('adm.js.bk_empty'))}</td></tr>`);
    $('backup-keep').textContent = t('adm.js.bk_keep', { d: r.keep_days, m: r.keep_manual });
    $('backup-files').textContent = r.project_files?.count
      ? t('adm.js.bk_files', { n: r.project_files.count, size: _bkSize(r.project_files.bytes) }) : '';
  } catch (e) { showMsg('backup-msg', e.message, false); }
}

async function createBackup() {
  try {
    const r = await api('POST', '/api/admin/backups');
    showMsg('backup-msg', t('adm.js.bk_created', { f: r.backup.name }), true);
    loadBackups();
  } catch (e) { showMsg('backup-msg', e.message, false); }
}

function downloadBackup(name) {
  // Hausmuster für Downloads: GET mit Session-Cookie, Server schickt Content-Disposition
  window.location.href = '/api/admin/backups/' + encodeURIComponent(name);
}

async function deleteBackup(name) {
  if (!confirm(t('adm.js.bk_del_confirm', { f: name }))) return;
  try {
    await api('DELETE', '/api/admin/backups/' + encodeURIComponent(name));
    showMsg('backup-msg', t('adm.js.bk_deleted'), true);
    loadBackups();
  } catch (e) { showMsg('backup-msg', e.message, false); }
}

function _bkFertig(r) {
  // Nach dem Zurücksichern ist die Session serverseitig geleert — neu laden
  // führt auf die Anmeldung.
  alert(t('adm.js.bk_restored', { s: r.sicherheitskopie || '—' }));
  window.location.reload();
}

async function restoreBackup(name) {
  if (!confirm(t('adm.js.bk_restore_confirm', { f: name }))) return;
  try {
    _bkFertig(await api('POST', '/api/admin/restore', { name }));
  } catch (e) { showMsg('backup-msg', e.message, false); }
}

function pickRestoreFile() {
  $('restore-file').value = '';
  $('restore-file').click();
}

async function _restoreFileSelected(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  if (!confirm(t('adm.js.bk_restore_confirm', { f: file.name }))) return;
  // Multipart — der api()-Helfer kann nur JSON
  const fd = new FormData();
  fd.append('file', file);
  if (/\.enc$/i.test(file.name)) {
    // verschlüsselte Kopie: Passphrase abfragen (leer = die hinterlegte dieser Installation)
    const pw = prompt(t('adm.js.bk_ask_pass'));
    if (pw === null) return;
    fd.append('passphrase', pw);
  }
  try {
    const res = await fetch('/api/admin/restore/upload', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showMsg('backup-msg', data.error || `HTTP ${res.status}`, false); return; }
    _bkFertig(data);
  } catch (e) { showMsg('backup-msg', e.message, false); }
}


/* ── Datensicherung: externe Kopie + Abruf-Schlüssel (Tab „Datensicherung") ──
   Geheimnisse (Passwort, privater Schlüssel, Passphrase) kommen nie zurück an den
   Client — nur „gesetzt ja/nein". Leeres Feld beim Speichern = unverändert. */
let _offCfg = null;

function offTypeChanged() {
  const typ = $('off-type').value;
  const set = (id, show) => $(id).classList.toggle('hidden', !show);
  set('off-f-port', typ === 'sftp');
  set('off-f-bucket', typ === 's3');
  set('off-f-user', !!typ);
  set('off-f-privkey', typ === 'sftp');
  $('off-f-tls').classList.toggle('hidden', typ === 'sftp' || !typ);
  $('off-url-label').textContent = t(typ === 'sftp' ? 'adm.off.url_sftp' : typ === 's3' ? 'adm.off.url_s3' : 'adm.off.url_dav');
  $('off-user-label').textContent = t(typ === 's3' ? 'adm.off.user_s3' : 'adm.off.user');
  $('off-secret-label').textContent = t(typ === 's3' ? 'adm.off.secret_s3' : 'adm.off.secret');
  $('off-f-url').classList.toggle('hidden', !typ);
}

function _offFmt(iso) { return (iso || '').slice(0, 16).replace('T', ' '); }

async function loadOffsite() {
  let c;
  try { c = await api('GET', '/api/admin/offsite'); } catch (e) { return; }
  _offCfg = c;
  $('bk-no-offsite').classList.toggle('hidden', !!c.offsite_ok);   // Issue #6
  $('off-enabled').checked = c.enabled === '1';
  $('off-type').value = c.type || '';
  $('off-url').value = c.url || '';
  $('off-port').value = c.port || '';
  $('off-user').value = c.user || '';
  $('off-bucket').value = c.bucket || '';
  $('off-region').value = c.region || '';
  $('off-path').value = c.path || '';
  $('off-verify-tls').checked = c.verify_tls !== '0';
  $('off-encrypt').checked = c.encrypt === '1';
  $('off-secret').value = ''; $('off-pass').value = ''; $('off-privkey').value = '';
  $('off-secret').placeholder = c.has_secret ? t('adm.off.is_set') : '';
  $('off-pass').placeholder = c.has_passphrase ? t('adm.off.is_set') : t('adm.off.pass_ph');
  $('off-privkey-state').textContent = c.has_privkey ? t('adm.off.privkey_set') : '';
  $('off-hostkey').textContent = c.type === 'sftp' && c.hostkey ? t('adm.off.hostkey', { k: c.hostkey }) : '';
  const l = c.last;
  $('off-last').innerHTML = l
    ? `${l.ok ? '✓' : '✗'} <strong>${esc(_offFmt(l.time))}</strong> — ${esc(l.name || '')}: ${esc(l.message || '')}`
    : esc(t('adm.off.never'));
  $('off-last').style.color = l && !l.ok ? 'var(--danger, #b3261e)' : '';
  $('off-push-btn').disabled = !c.configured;
  offTypeChanged();
}

async function saveOffsite(quiet) {
  const body = {
    enabled: $('off-enabled').checked, type: $('off-type').value, url: $('off-url').value,
    port: $('off-port').value, user: $('off-user').value, secret: $('off-secret').value,
    privkey: $('off-privkey').value, bucket: $('off-bucket').value, region: $('off-region').value,
    path: $('off-path').value, verify_tls: $('off-verify-tls').checked,
    encrypt: $('off-encrypt').checked, passphrase: $('off-pass').value,
  };
  try {
    await api('PUT', '/api/admin/offsite', body);
    if (!quiet) showMsg('off-msg', t('adm.off.saved'), true);
    await loadOffsite();
    return true;
  } catch (e) { showMsg('off-msg', e.message, false); return false; }
}

async function testOffsite(resetHost) {
  if (!(await saveOffsite(true))) return;
  $('off-test-btn').disabled = true;
  showMsg('off-msg', t('adm.off.testing'), true);
  try {
    const r = await api('POST', '/api/admin/offsite/test', resetHost ? { reset_hostkey: true } : {});
    showMsg('off-msg', r.message, !!r.ok);
    if (!r.ok && /Host-Schlüssel des Servers hat sich geändert/.test(r.message || '')
        && confirm(t('adm.off.hostkey_changed'))) { $('off-test-btn').disabled = false; return testOffsite(true); }
    await loadOffsite();
  } catch (e) { showMsg('off-msg', e.message, false); }
  $('off-test-btn').disabled = false;
}

async function pushOffsite() {
  if (!(await saveOffsite(true))) return;
  $('off-push-btn').disabled = true;
  showMsg('off-msg', t('adm.off.pushing'), true);
  try {
    const r = await api('POST', '/api/admin/offsite/push', {});
    showMsg('off-msg', r.message || '', !!r.ok);
    await loadOffsite();
  } catch (e) { showMsg('off-msg', e.message, false); }
  $('off-push-btn').disabled = false;
}

async function loadBackupKeys() {
  let list;
  try { list = await api('GET', '/api/admin/backup-keys'); } catch (e) { return; }
  $('bkkeys-table').innerHTML =
    `<tr><th>${esc(t('adm.js.keys_name'))}</th><th>${esc(t('adm.js.keys_key'))}</th><th>${esc(t('adm.js.keys_created'))}</th><th>${esc(t('adm.js.keys_used'))}</th><th></th></tr>` +
    (list.length ? list.map(k => `
      <tr>
        <td>${esc(k.name)}</td>
        <td><code>${esc(k.prefix)}…</code></td>
        <td>${(k.created_at || '').slice(0, 10)}</td>
        <td>${k.last_used_at ? k.last_used_at.slice(0, 16).replace('T', ' ') : '—'}</td>
        <td style="text-align:right;">
          <button class="btn btn-danger" data-on-click="deleteBackupKey('${escJs(k.id)}', '${escJs(k.name)}')">${esc(t('adm.js.revoke'))}</button>
        </td>
      </tr>`).join('')
    : `<tr><td colspan="5" style="color:var(--muted);">${esc(t('adm.pull.no_keys'))}</td></tr>`);
  _renderPullExamples();
}

function _renderPullExamples(token) {
  const base = location.origin;
  const key = token || 'DEIN_SCHLÜSSEL';
  $('bkpull-examples').textContent =
`# ${t('adm.pull.ex_status')}
curl -s -H "X-API-Key: ${key}" ${base}/backup-api/status

# ${t('adm.pull.ex_download')}
curl -f -H "X-API-Key: ${key}" -OJ ${base}/backup-api/latest

# ${t('adm.pull.ex_cron')}
15 3 * * *  curl -sf -H "X-API-Key: ${key}" -o /backup/pnd-$(date +\\%F).db ${base}/backup-api/latest`;
}

async function createBackupKey() {
  try {
    const r = await api('POST', '/api/admin/backup-keys', { name: $('bkkey-name').value });
    $('bkkey-name').value = '';
    $('bkkey-token').classList.remove('hidden');
    $('bkkey-token').innerHTML = `${esc(t('adm.js.token_note'))}<br><br><strong>${esc(r.token)}</strong>`;
    _renderPullExamples(r.token);
    loadBackupKeys();
  } catch (e) { showMsg('bkkeys-msg', e.message, false); }
}

async function deleteBackupKey(id, name) {
  if (!confirm(t('adm.pull.revoke_confirm', { n: name }))) return;
  try {
    await api('DELETE', `/api/admin/backup-keys/${id}`);
    loadBackupKeys();
  } catch (e) { showMsg('bkkeys-msg', e.message, false); }
}

/* ── Konfigurations-Export/-Import (Tab „Datensicherung", Abschnitt 4) ──────────
   Benutzer + globale Einstellungen als lesbares JSON, ohne Geheimnisse. Der
   Import läuft zweistufig: erst dry_run für die Vorschau, dann nach Bestätigung
   der echte Lauf. */

function exportConfig() {
  window.location.href = '/api/admin/config-export';
  showMsg('config-msg', t('adm.js.cfg_exported'), true);
}

function pickConfigFile() {
  $('config-file').value = '';
  $('config-file').click();
}

async function _configFileSelected(input) {
  const file = input.files && input.files[0];
  if (!file) return;
  let daten;
  try {
    daten = JSON.parse(await file.text());
  } catch (e) { showMsg('config-msg', t('adm.js.cfg_badfile'), false); return; }

  try {
    const v = await api('POST', '/api/admin/config-import', { daten, dry_run: true });
    let frage = t('adm.js.cfg_confirm', {
      neu: v.neu.length, akt: v.aktualisiert.length, set: v.einstellungen });
    const unbekannt = (v.unbekannte_teams || []).concat(v.unbekannte_standorte || []);
    if (unbekannt.length) frage += '\n\n' + t('adm.js.cfg_unknown', { l: unbekannt.join(', ') });
    if ((v.ungueltige_einstellungen || []).length) {
      frage += '\n\n' + t('adm.js.cfg_invalid', { l: v.ungueltige_einstellungen.join(', ') });
    }
    if (!confirm(frage)) return;

    const r = await api('POST', '/api/admin/config-import', { daten });
    let meldung = t('adm.js.cfg_done', {
      neu: r.neu.length, akt: r.aktualisiert.length, set: r.einstellungen });
    const namen = Object.keys(r.passwoerter || {});
    if (namen.length) meldung += ' ' + t('adm.js.cfg_pw', { l: namen.join(', ') });
    showMsg('config-msg', meldung, true);
    loadUsers();
  } catch (e) { showMsg('config-msg', e.message, false); }
}

/* ── Datenbank (read-only Viewer) ─────────────────────────────────────────
   Nur-Lese-Einblick in die Rohtabellen (Whitelist serverseitig). Geheimnisse
   sind bereits maskiert. Cleanup läuft NICHT hier — s. INSTALL.md. */
const _dbv = {
  table: '', cols: [], masked: [], filters: {}, sort: '', dir: 'asc',
  offset: 0, limit: 50, total: 0, req: 0, rows: [], timer: null, built: '',
};
const _DBV_KEY = 'pnd-admin-dbv';

function _dbvSave() {
  try {
    sessionStorage.setItem(_DBV_KEY, JSON.stringify({
      table: _dbv.table, filters: _dbv.filters, sort: _dbv.sort, dir: _dbv.dir, limit: _dbv.limit }));
  } catch (e) { /* Speicher gesperrt — nur Komfort */ }
}

function _dbvRestore() {
  try {
    const o = JSON.parse(sessionStorage.getItem(_DBV_KEY) || 'null');
    if (!o || typeof o !== 'object') return;
    _dbv.table = String(o.table || '');
    _dbv.filters = (o.filters && typeof o.filters === 'object') ? o.filters : {};
    _dbv.sort = String(o.sort || '');
    _dbv.dir = o.dir === 'desc' ? 'desc' : 'asc';
    _dbv.limit = [50, 100, 200].includes(+o.limit) ? +o.limit : 50;
  } catch (e) { /* ignorieren */ }
}

async function loadDbTables() {
  try {
    _dbvRestore();
    const r = await api('GET', '/api/admin/db/tables');
    const sel = $('db-table');
    sel.innerHTML = `<option value="">${esc(t('adm.js.db_pick'))}</option>` +
      r.tables.map(x => `<option value="${esc(x.name)}">${esc(x.name)} (${x.count})</option>`).join('');
    $('db-limit').value = String(_dbv.limit);
    if (_dbv.table && r.tables.some(x => x.name === _dbv.table)) {
      sel.value = _dbv.table;
      loadDbRows();
    } else { _dbv.table = ''; }
  } catch (e) { showMsg('db-msg', e.message, false); }
}

function dbSelectTable() {
  _dbv.table = $('db-table').value;
  _dbv.offset = 0; _dbv.filters = {}; _dbv.sort = ''; _dbv.dir = 'asc';
  _dbv.built = ''; _dbv.cols = [];
  $('db-rows').innerHTML = '';
  _dbvSave();
  loadDbRows();
}

function dbLimitChanged() {
  _dbv.limit = +$('db-limit').value || 50;
  _dbv.offset = 0;
  _dbvSave();
  loadDbRows();
}

function dbReset() {
  _dbv.filters = {}; _dbv.sort = ''; _dbv.dir = 'asc'; _dbv.offset = 0;
  document.querySelectorAll('#db-rows .dbv-filter').forEach(i => { i.value = ''; });
  _dbvSave();
  loadDbRows();
}

function dbFilterInput(input) {
  const col = input.dataset.col;
  const v = input.value;
  if (v.trim()) _dbv.filters[col] = v; else delete _dbv.filters[col];
  clearTimeout(_dbv.timer);
  _dbv.timer = setTimeout(() => { _dbv.offset = 0; _dbvSave(); loadDbRows(); }, 300);
  $('db-reset').disabled = !(Object.keys(_dbv.filters).length || _dbv.sort);
}

function dbSort(col) {
  if (_dbv.sort === col) {
    if (_dbv.dir === 'asc') _dbv.dir = 'desc';
    else { _dbv.sort = ''; _dbv.dir = 'asc'; }      // dritter Klick: Sortierung aufheben
  } else { _dbv.sort = col; _dbv.dir = 'asc'; }
  _dbv.offset = 0;
  _dbvSave();
  loadDbRows();
}

function dbPage(dir) {
  const next = _dbv.offset + dir * _dbv.limit;
  if (next < 0 || next >= _dbv.total) return;
  _dbv.offset = next;
  loadDbRows();
  $('db-scroll').scrollTop = 0;
}

const _DBV_SORT_SVG = '<svg viewBox="0 0 9 12" aria-hidden="true"><path class="up" d="M4.5 0 9 5H0z"/><path class="dn" d="M4.5 12 0 7h9z"/></svg>';

function _dbvBuildHead() {
  const masked = new Set(_dbv.masked);
  $('db-rows').innerHTML = '<thead><tr>' + _dbv.cols.map(c => {
    const lock = masked.has(c);
    return `<th data-col="${esc(c)}" aria-sort="none">
      ${lock ? `<span class="dbv-sort" style="cursor:default;" title="${esc(t('adm.js.db_masked'))}"><span>${esc(c)}</span></span>`
             : `<button type="button" class="dbv-sort" data-on-click="dbSort('${escJs(c)}')"><span>${esc(c)}</span>${_DBV_SORT_SVG}</button>`}
      <input type="text" class="dbv-filter" data-col="${esc(c)}" autocomplete="off" spellcheck="false"
             placeholder="${esc(t('adm.js.db_filter_ph'))}" aria-label="${esc(t('adm.js.db_filter_for', { c }))}"
             value="${esc(_dbv.filters[c] || '')}" ${lock ? `disabled title="${esc(t('adm.js.db_masked'))}"` : ''}
             data-on-input="dbFilterInput(this)">
    </th>`;
  }).join('') + '</tr></thead><tbody></tbody>';
  _dbv.built = _dbv.table;
}

function _dbvCell(v) {
  if (v === null || v === undefined) return `<span class="dbv-null">${esc(t('adm.js.db_null'))}</span>`;
  const str = String(v);
  if (str.length > 300) return esc(str.slice(0, 300)) + '…';
  return esc(str);
}

async function loadDbRows() {
  if (!_dbv.table) {
    $('db-rows').innerHTML = '';
    $('db-range').textContent = '';
    $('db-reset').disabled = true;
    $('db-prev').disabled = $('db-next').disabled = true;
    return;
  }
  const my = ++_dbv.req;
  const scroll = $('db-scroll');
  scroll.classList.add('is-loading');
  scroll.setAttribute('aria-busy', 'true');
  try {
    const r = await api('GET', `/api/admin/db/rows?table=${encodeURIComponent(_dbv.table)}`
      + `&limit=${_dbv.limit}&offset=${_dbv.offset}`
      + `&filters=${encodeURIComponent(JSON.stringify(_dbv.filters))}`
      + (_dbv.sort ? `&sort=${encodeURIComponent(_dbv.sort)}&dir=${_dbv.dir}` : ''));
    if (my !== _dbv.req) return;                 // veraltete Antwort (schneller getippt) verwerfen
    if (r.error) throw new Error(r.error);
    _dbv.total = r.total; _dbv.rows = r.rows;
    if (_dbv.built !== _dbv.table) { _dbv.cols = r.columns; _dbv.masked = r.masked || []; _dbvBuildHead(); }
    // Sortierzustand an den Köpfen
    document.querySelectorAll('#db-rows thead th').forEach(th => {
      th.setAttribute('aria-sort', th.dataset.col === _dbv.sort
        ? (_dbv.dir === 'desc' ? 'descending' : 'ascending') : 'none');
    });
    const n = _dbv.cols.length;
    const tb = $('db-rows').querySelector('tbody');
    if (!r.rows.length) {
      const filtered = Object.keys(_dbv.filters).length > 0;
      tb.innerHTML = `<tr><td class="dbv-msg" colspan="${n}">${esc(t(filtered ? 'adm.js.db_no_hits' : 'adm.js.db_empty'))}`
        + (filtered ? ` <button type="button" class="btn btn-ghost btn-sm" data-on-click="dbReset()">${esc(t('adm.db.reset'))}</button>` : '')
        + '</td></tr>';
    } else {
      tb.innerHTML = r.rows.map((row, i) => '<tr>' + _dbv.cols.map((c, j) =>
        `<td tabindex="${i === 0 && j === 0 ? 0 : -1}" data-r="${i}" data-c="${j}">${_dbvCell(row[c])}</td>`
      ).join('') + '</tr>').join('');
    }
    const from = r.total ? _dbv.offset + 1 : 0;
    const to = Math.min(_dbv.offset + _dbv.limit, r.total);
    $('db-range').textContent = t('adm.js.db_range', { from, to, total: r.total });
    $('db-prev').disabled = _dbv.offset <= 0;
    $('db-next').disabled = _dbv.offset + _dbv.limit >= r.total;
    $('db-reset').disabled = !(Object.keys(_dbv.filters).length || _dbv.sort);
    const m = $('db-msg'); m.textContent = ''; m.className = 'msg';
  } catch (e) {
    if (my === _dbv.req) showMsg('db-msg', e.message, false);   // letzte Anzeige bleibt stehen
  } finally {
    if (my === _dbv.req) { scroll.classList.remove('is-loading'); scroll.removeAttribute('aria-busy'); }
  }
}

/* Zelle öffnen: Klick oder Eingabe/Leertaste; Pfeiltasten bewegen den Fokus im Raster
   (ein Tab-Stopp für die ganze Tabelle statt Hunderter). */
function _dbvCellEl(i, j) { return $('db-rows').querySelector(`td[data-r="${i}"][data-c="${j}"]`); }

function _dbvFocusCell(el) {
  if (!el) return;
  const cur = $('db-rows').querySelector('td[tabindex="0"]');
  if (cur) cur.tabIndex = -1;
  el.tabIndex = 0;
  el.focus();
  el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

document.addEventListener('click', e => {
  const td = e.target.closest && e.target.closest('#db-rows tbody td[data-r]');
  if (td) dbOpenCell(+td.dataset.r, +td.dataset.c);
});

document.addEventListener('keydown', e => {
  const td = e.target.closest && e.target.closest('#db-rows tbody td[data-r]');
  if (!td) return;
  const i = +td.dataset.r, j = +td.dataset.c;
  const last = _dbv.cols.length - 1;
  const move = {
    ArrowRight: [i, Math.min(j + 1, last)], ArrowLeft: [i, Math.max(j - 1, 0)],
    ArrowDown: [Math.min(i + 1, _dbv.rows.length - 1), j], ArrowUp: [Math.max(i - 1, 0), j],
    Home: [i, 0], End: [i, last],
  }[e.key];
  if (move) { e.preventDefault(); _dbvFocusCell(_dbvCellEl(...move)); }
  else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); dbOpenCell(i, j); }
});

let _dbvCellText = '';
function dbOpenCell(i, j) {
  const col = _dbv.cols[j];
  const v = (_dbv.rows[i] || {})[col];
  let text, note = '';
  if (v === null || v === undefined) { text = t('adm.js.db_null'); }
  else {
    text = String(v);
    if (/^\s*[{\[]/.test(text)) {
      try { text = JSON.stringify(JSON.parse(text), null, 2); note = t('adm.js.db_json'); } catch (e) { /* kein JSON */ }
    }
    if (text === '') text = t('adm.js.db_empty_val');
  }
  _dbvCellText = (v === null || v === undefined) ? '' : String(v);
  $('dbv-dialog-title').textContent = t('adm.js.db_cell_title', { t: _dbv.table, c: col, n: _dbv.offset + i + 1 });
  $('dbv-dialog-body').textContent = text;
  $('dbv-dialog-note').textContent = note || t('adm.js.db_len', { n: _dbvCellText.length });
  $('dbv-copy').textContent = t('adm.js.db_copy');
  const dlg = $('dbv-dialog');
  if (!dlg.open) dlg.showModal();
}

function dbCloseCell() {
  const dlg = $('dbv-dialog');
  if (dlg.open) dlg.close();
}

async function dbCopyCell() {
  try {
    await navigator.clipboard.writeText(_dbvCellText);
  } catch (e) {
    const r = document.createRange(); r.selectNodeContents($('dbv-dialog-body'));
    const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);   // Rückfall: markieren
    return;
  }
  $('dbv-copy').textContent = t('adm.js.db_copied');
}

/* ── API-Doku (Abschnitt 5 im Tab „Schnittstellen") ────────────────────────────────────────────
   Quelle: GET /api/admin/api-doc (liefert API_INGEST.md aus dem Image).
   Mini-Markdown-Renderer, bewusst dependency-frei (kein npm/Build im Projekt):
   deckt genau ab, was API_INGEST.md nutzt — Überschriften, ```-Codeblöcke,
   |-Tabellen, Listen, Inline-Code, fett, Links. Der Renderer selbst liegt geteilt
   in static/md.js (mdRender), vor admin.js geladen. */

async function loadApiDoc() {
  const box = $('apidoc-content');
  try {
    const r = await api('GET', '/api/admin/api-doc?lang=' + (typeof LANG !== 'undefined' ? LANG : 'de'));
    if (r.error) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    $('apidoc-mtime').textContent = '(' + t('adm.js.doc_stand', { d: String(r.mtime || '').replace('T', ' ') }) + ')';
    box.innerHTML = mdRender(r.markdown || '');
  } catch (e) { box.innerHTML = `<p class="hint">${esc(e.message)}</p>`; }
}

/* ── Kopfleiste: Konto-Menü (wie Board, main.js toggleMenu/closeMenu) ──────────
   WAI-Menümuster: Öffnen fokussiert den ersten Eintrag, Pfeile/Pos1/Ende wandern,
   Esc schließt und gibt den Fokus an den Knopf, Klick daneben schließt. */
function toggleAccountMenu(e) {
  e.stopPropagation();
  const menu = $('account-menu'), open = menu.classList.contains('hidden');
  closeAccountMenu();
  if (!open) return;
  menu.classList.remove('hidden');
  $('btn-account').setAttribute('aria-expanded', 'true');
  menu.querySelector('[role="menuitem"]')?.focus();
}

function closeAccountMenu(restoreFocus) {
  const menu = $('account-menu');
  if (!menu || menu.classList.contains('hidden')) return;
  menu.classList.add('hidden');
  $('btn-account').setAttribute('aria-expanded', 'false');
  if (restoreFocus) $('btn-account').focus();
}

document.addEventListener('click', e => { if (!e.target.closest?.('.menu-wrap')) closeAccountMenu(); });
document.addEventListener('keydown', e => {
  const menu = e.target.closest?.('#account-menu');
  if (!menu) return;
  if (e.key === 'Escape') { e.preventDefault(); closeAccountMenu(true); return; }
  if (e.key === 'Tab') { closeAccountMenu(); return; }
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
  e.preventDefault();
  const items = [...menu.querySelectorAll('[role="menuitem"]')], i = items.indexOf(e.target);
  const next = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1
    : (i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
  items[next]?.focus();
});

/* Avatar wie main.js _renderAccountButton: Profilfoto, sonst Initialen. */
function _renderAdminAccount(me) {
  const name = me.username || '';
  const parts = name.split(/[\s._@-]+/).filter(Boolean);
  const ini = (parts.length > 1 ? parts[0][0] + parts[1][0] : name.slice(0, 2)).toUpperCase();
  const av = me.avatar_url ? `<img class="avatar" src="${esc(me.avatar_url)}" alt="">` : '';
  for (const id of ['user-initials', 'user-initials-lg']) {
    if (av) $(id).innerHTML = av; else $(id).textContent = ini;
  }
  $('btn-account').classList.toggle('has-avatar', !!av);
  $('btn-account').setAttribute('aria-label', `${t('tt.account')}: ${name}`);
  $('user-name').textContent = name;
  if (!me.can_birdview) document.body.classList.add('no-birdview');
}

async function adminLogout() {
  await api('POST', '/api/logout');
  window.location = '/login';
}

/* ── Go ──────────────────────────────────────────────────────────────────── */
(async function initAdmin() {
  // Systemsprache des Benutzers laden und statisches Markup übersetzen,
  // BEVOR die load*-Funktionen dynamische Inhalte rendern (nutzen t()).
  let me = {};
  try {
    me = await api('GET', '/api/me');
    setLang(me.language || 'en');
    _meName = me.username || '';   // eigenes Konto: kein Löschen-Knopf
  } catch (e) { setLang('en'); }
  applyI18n();
  try { _renderAdminAccount(me); } catch (e) { /* Kopf bleibt mit leerem Avatar bedienbar */ }
  document.title = 'Admin – Plan and Dispatch AI';

  loadUsers();
  loadMailSettings();
  loadCalendars();
  loadEmployees();
  loadAiSettings();
  $('ai-conn-form').addEventListener('input', _aiConnDirty);
  $('ai-conn-form').addEventListener('change', _aiConnDirty);
  loadAiSkills();
  loadAgents();
  loadHubspot();
  loadIngestSettings();
  loadMasterDataSettings();
  loadApiKeys();
  loadOutlook();
  loadReport();
  loadLoginOnline();
  setInterval(loadLoginOnline, 30000);   // grüner Punkt in der Benutzerliste live halten
  loadBackups();
  loadOffsite();
  loadBackupKeys();
  loadDbTables();
  loadAppearance();
  loadHolidays();
  loadTimeSettings();
  loadReminderSettings();
  loadProjectSettings();
  loadMilestoneTemplate();
  loadTicketSettings();
  loadApiDoc();

  // Deep-Link: /admin#absence usw. öffnet direkt den passenden Tab
  let _hashTab = location.hash.slice(1);
  _hashTab = ADMIN_TAB_ALIASES[_hashTab] || _hashTab;   // alte Adressen leiten um (Issue #27)
  if (ADMIN_TABS.includes(_hashTab)) {
    switchTab(_hashTab);
  } else {
    switchTab('users');   // Start-Tab: setzt auch die breite Liste+Detail-Seite
  }
  // Auch ein Link auf /admin#… innerhalb der Seite wechselt den Bereich (alte Adressen inklusive)
  window.addEventListener('hashchange', () => {
    const h = location.hash.slice(1);
    const tab = ADMIN_TAB_ALIASES[h] || h;
    if (ADMIN_TABS.includes(tab) && tab !== _admTab) switchTab(tab);
  });
})();


/* ── AI Agents ───────────────────────────────────────────────────────────────
   Die Karten entstehen aus GET /api/admin/agents. Ein weiterer Agent = ein Eintrag in
   AGENT_UI (Aufbau + Speichern) und ein Eintrag in agents.AGENTS (Server). */
const AGENT_UI = {
  dispatch: {
    render(a) {
      const c = a.config;
      return `
      <h2>${esc(t('adm.agents.dispatch.title'))}</h2>
      <p class="hint" style="margin-bottom:12px;">${esc(t('adm.agents.dispatch.intro'))}</p>
      <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
        <input type="checkbox" id="ag-dispatch-enabled" style="width:auto;" ${c.enabled ? 'checked' : ''}>
        <span>${esc(t('adm.agents.enabled'))}</span>
      </label>
      <label for="ag-dispatch-interval">${esc(t('adm.agents.interval'))}</label>
      <input id="ag-dispatch-interval" type="number" min="1" max="1440" value="${esc(c.interval_min)}" style="max-width:140px;">
      <label for="ag-dispatch-conf">${esc(t('adm.agents.confidence'))}</label>
      <input id="ag-dispatch-conf" type="number" min="0" max="1" step="0.05" value="${esc(c.min_confidence)}" style="max-width:140px;">
      <div class="hint">${esc(t('adm.agents.confidence_hint'))}</div>
      <label for="ag-dispatch-mode">${esc(t('adm.agents.mode'))}</label>
      <select id="ag-dispatch-mode">
        <option value="direct" ${c.mode === 'direct' ? 'selected' : ''}>${esc(t('adm.agents.mode_direct'))}</option>
        <option value="propose" ${c.mode === 'propose' ? 'selected' : ''}>${esc(t('adm.agents.mode_propose'))}</option>
      </select>
      <div class="hint">${esc(t('adm.agents.mode_hint'))}</div>
      <label style="display:flex;align-items:center;gap:8px;margin-top:12px;cursor:pointer;">
        <input type="checkbox" id="ag-dispatch-window" style="width:auto;" ${c.window ? 'checked' : ''}>
        <span>${esc(t('adm.agents.window'))}</span>
      </label>
      <div class="row" style="align-items:flex-end;">
        <div style="flex:0 0 130px;"><label for="ag-dispatch-wstart">${esc(t('adm.agents.window_start'))}</label>
          <input id="ag-dispatch-wstart" type="time" value="${esc(c.window_start)}"></div>
        <div style="flex:0 0 130px;"><label for="ag-dispatch-wend">${esc(t('adm.agents.window_end'))}</label>
          <input id="ag-dispatch-wend" type="time" value="${esc(c.window_end)}"></div>
      </div>
      <div class="hint">${esc(t('adm.agents.window_hint'))}</div>
      <label>${esc(t('adm.agents.sources'))}</label>
      <div id="ag-dispatch-sources" role="group" aria-label="${esc(t('adm.agents.sources'))}" style="display:flex;flex-wrap:wrap;gap:6px 16px;">
        ${a.sources.map(sr => `<label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0;">
          <input type="checkbox" data-src="${esc(sr.key)}" style="width:auto;" ${!c.sources.length || c.sources.includes(sr.key) ? 'checked' : ''}>
          <span>${esc(sr.key === '' ? t('adm.agents.src_unknown') : _viaLabel(sr.key))}</span></label>`).join('')}
      </div>
      <div class="hint">${esc(t('adm.agents.sources_hint'))}</div>
      <label for="ag-dispatch-pause">${esc(t('adm.agents.pause_after'))}</label>
      <input id="ag-dispatch-pause" type="number" min="0" max="20" value="${esc(c.pause_after)}" style="max-width:140px;">
      <div class="hint">${esc(t('adm.agents.pause_hint'))}</div>
      <label for="ag-dispatch-prompt">${esc(t('adm.agents.prompt'))}</label>
      <textarea id="ag-dispatch-prompt" rows="6" maxlength="4000" placeholder="${esc(t('adm.agents.prompt_ph'))}">${esc(c.prompt)}</textarea>
      <div class="hint">${esc(t('adm.agents.prompt_hint'))}</div>`;
    },
    collect() {
      return {
        enabled:        $('ag-dispatch-enabled').checked,
        interval_min:   $('ag-dispatch-interval').value,
        min_confidence: $('ag-dispatch-conf').value,
        mode:           $('ag-dispatch-mode').value,
        prompt:         $('ag-dispatch-prompt').value,
        window:         $('ag-dispatch-window').checked,
        window_start:   $('ag-dispatch-wstart').value,
        window_end:     $('ag-dispatch-wend').value,
        sources:        [...document.querySelectorAll('#ag-dispatch-sources input[data-src]:checked')]
                          .map(i => i.dataset.src),
        pause_after:    $('ag-dispatch-pause').value,
      };
    },
  },
  briefing: {
    result: r => t('adm.agents.briefing.result', { p: r.placed, c: r.checked }),
    render(a) {
      const c = a.config;
      return `
      <h2>${esc(t('adm.agents.briefing.title'))}</h2>
      <p class="hint" style="margin-bottom:12px;">${esc(t('adm.agents.briefing.intro'))}</p>
      <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
        <input type="checkbox" id="ag-briefing-enabled" style="width:auto;" ${c.enabled ? 'checked' : ''}>
        <span>${esc(t('adm.agents.enabled'))}</span>
      </label>
      <label for="ag-briefing-start">${esc(t('adm.agents.briefing.start'))}</label>
      <input id="ag-briefing-start" type="time" value="${esc(c.start)}" style="max-width:140px;">
      <div class="hint">${esc(t('adm.agents.briefing.start_hint'))}</div>
      <div class="hint">${esc(t('adm.agents.briefing.run_hint'))}</div>`;
    },
    collect() {
      return { enabled: $('ag-briefing-enabled').checked, start: $('ag-briefing-start').value };
    },
  },
};

function _agentRunLine(r, ui) {
  const when = r.started_at ? new Date(r.started_at).toLocaleString(_locale()) : '';
  const trig = t(r.trigger === 'manual' ? 'adm.agents.trigger_manual' : 'adm.agents.trigger_auto');
  const res = (ui.result ? ui.result(r) : t('adm.agents.result', { c: r.checked, p: r.placed, m: r.parked, s: r.skipped }))
            + (r.errors ? ' · ' + t('adm.agents.result_errors', { e: r.errors }) : '');
  return `<tr><td>${esc(when)}</td><td>${esc(trig)}</td><td>${esc(res)}</td>`
       + `<td>${r.error ? esc(r.error) : ''}</td></tr>`;
}

function _renderAgent(a) {
  const ui = AGENT_UI[a.id];
  if (!ui) return '';
  const last = a.runs[0];
  const status = a.running ? t('adm.agents.running')
    : last ? t('adm.agents.last', { d: new Date(last.started_at).toLocaleString(_locale()) })
           : t('adm.agents.never');
  const hist = a.runs.length ? `
      <details class="apidoc-fold" style="margin-top:12px;">
        <summary>${esc(t('adm.agents.history'))}</summary>
        <div style="overflow-x:auto;"><table><thead><tr>
          <th>${esc(t('adm.agents.col_when'))}</th><th>${esc(t('adm.agents.col_trigger'))}</th>
          <th>${esc(t('adm.agents.col_result'))}</th><th>${esc(t('adm.agents.col_error'))}</th>
        </tr></thead><tbody>${a.runs.map(r => _agentRunLine(r, ui)).join('')}</tbody></table></div>
      </details>` : '';
  const c = a.config;
  const paused = c.paused ? `<div class="msg error" style="display:block;margin-bottom:12px;">
        <b>${esc(t('adm.agents.paused'))}:</b> ${esc(c.paused)}
        <button class="btn btn-primary" style="margin-left:12px;" data-on-click="resumeAgent('${escJs(a.id)}')">${esc(t('adm.agents.resume'))}</button></div>` : '';
  const win = a.window && c.window && !a.window.open
    ? `<p class="hint">${esc(t(a.window.reason === 'no_one' ? 'adm.agents.window_no_one' : 'adm.agents.window_outside', { s: a.window.start, e: a.window.end }))}</p>` : '';
  return `<div class="card" id="agent-${esc(a.id)}">
      ${paused}
      ${ui.render(a)}
      ${win}
      <p class="hint" style="margin-top:12px;"><b>${esc(t('adm.agents.status'))}:</b> ${esc(status)}${last && last.error ? ' — ' + esc(last.error) : ''}</p>
      ${hist}
      <div class="actions actions-end">
        <button class="btn btn-ghost" data-on-click="runAgent('${escJs(a.id)}')">${esc(t('adm.agents.run_now'))}</button>
        <div class="spacer"></div>
        <button class="btn btn-primary" data-on-click="saveAgent('${escJs(a.id)}')">${esc(t('adm.save'))}</button>
      </div>
      <div class="msg" id="agent-msg-${esc(a.id)}"></div>
    </div>`;
}

async function loadAgents() {
  try {
    const data = await api('GET', '/api/admin/agents');
    $('agents-list').innerHTML = data.agents.map(_renderAgent).join('');
  } catch (e) { $('agents-list').textContent = e.message; }
}

async function saveAgent(id) {
  try {
    await api('PUT', '/api/admin/agents/' + encodeURIComponent(id), AGENT_UI[id].collect());
    await loadAgents();
    showMsg('agent-msg-' + id, t('adm.js.agents_saved'), true);
  } catch (e) { showMsg('agent-msg-' + id, e.message, false); }
}

async function resumeAgent(id) {
  try {
    await api('POST', '/api/admin/agents/' + encodeURIComponent(id) + '/resume');
    await loadAgents();
    showMsg('agent-msg-' + id, t('adm.js.agents_resumed'), true);
  } catch (e) { showMsg('agent-msg-' + id, e.message, false); }
}

async function runAgent(id) {
  try {
    await api('POST', '/api/admin/agents/' + encodeURIComponent(id) + '/run');
    showMsg('agent-msg-' + id, t('adm.js.agents_started'), true);
    setTimeout(loadAgents, 4000);
  } catch (e) { showMsg('agent-msg-' + id, e.message, false); }
}

/* API-Doku als Markdown herunterladen (Issue #3: statt Inline-Ausdruck) */
function downloadApiDoc() {
  location.href = '/api/admin/api-doc?download=1&lang=' + LANG;
}

/* Listen-Bearbeitung ohne Inline-Zuweisungen (Issue #3) */
async function _lockMonthToggle(month, lock) {
  if (!await _saveLockMonth(month, lock)) { $('lock-months-msg').scrollIntoView({ block: 'center' }); return; }
  $('lock-months-list').querySelector(`[data-month="${month}"]`)?.focus();   // Neuzeichnen verliert den Fokus
}
function _actTypeSet(i, field, value, rerenderWarranty) {
  _actTypes[i][field] = value;
  if (rerenderWarranty) renderActWarranty();
}
function _actTypeRemove(i) { _actTypes.splice(i, 1); renderActTypes(); }
function _msTplSet(i, field, value) { _msTemplate[i][field] = value; }
function _msTplOffset(i, value) { _msTemplate[i].golive_offset_weeks = value === '' ? null : Number(value); }
