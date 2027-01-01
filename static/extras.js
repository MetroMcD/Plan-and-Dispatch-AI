/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Menü-Extras: Board-Export, Layout-Reset, Archiv, Briefing, Hilfe ────── */

/* Board-Export — respektiert die aktuellen Filter der Kopfleiste */
function exportBoard() {
  const params = new URLSearchParams();
  if ($('filter-status').value)   params.set('status',   $('filter-status').value);
  if ($('filter-customer').value) params.set('customer', $('filter-customer').value);
  if ($('filter-team').value)     params.set('team',     $('filter-team').value);
  if ($('filter-change-request').checked) params.set('change_request', '1');
  if ($('search').value.trim())   params.set('q',        $('search').value.trim());
  window.location.href = '/api/export/board' + (params.toString() ? `?${params}` : '');
}

/* Spalten-Layout (Breiten + Reihenfolge) zurücksetzen */
async function resetBoardLayout() {
  if (!confirm(t('extras.reset_layout_confirm'))) return;
  await _saveUserSetting('colWidths', '{}');
  await _saveUserSetting('colOrder', '[]');
  await _saveUserSetting('colOrderGrouped', '[]');
  await _saveUserSetting('boardGroupCollapsed', '{}');
  buildBoard();
  renderBoard();
  loadStats();
}

/* ── Archiv ──────────────────────────────────────────────────────────────── */
function openArchive() {
  $('archive-backdrop').classList.remove('hidden');
  $('archive-search').value = '';
  loadArchive();
}

function closeArchive() {
  $('archive-backdrop').classList.add('hidden');
}

async function loadArchive() {
  const q    = $('archive-search').value.trim();
  const list = await api('GET', `/api/tasks/archived${q ? `?q=${encodeURIComponent(q)}` : ''}`);
  $('archive-msg').textContent = list.length
    ? t('extras.archive_count', { n: list.length }) + (q ? t('extras.archive_for', { q }) : '')
    : (q ? t('extras.archive_no_hits', { q }) : t('extras.archive_empty'));
  $('archive-list').innerHTML = list.map(task => `
    <div class="archive-row">
      <div class="archive-info">
        <strong>${esc(task.title)}</strong>
        <span class="archive-meta">
          ${task.ticket_id ? `<code>${esc(task.ticket_id)}</code> · ` : ''}${task.customer ? esc(task.customer) + ' · ' : ''}
          ${t('extras.done_on')} ${task.updated_at ? fmtDate(task.updated_at.slice(0, 10)) : '—'}
        </span>
      </div>
      <button class="btn btn-ghost-sm" data-on-click="unarchiveTask('${escJs(task.id)}')">${t('extras.restore')}</button>
    </div>`).join('');
}

async function archiveOldTasks() {
  if (!confirm(t('extras.archive_old_confirm'))) return;
  const r = await api('POST', '/api/tasks/archive', { weeks: 4 });
  $('archive-msg').textContent = t('extras.archived_done', { n: r.archived });
  await loadArchive();
  await loadAll();
}

async function unarchiveTask(id) {
  await api('POST', `/api/tasks/${id}/unarchive`);
  await loadArchive();
  await loadAll();
}

/* ── AI-Wochenbriefing ───────────────────────────────────────────────────── */
/* Erzeugt wird im Hintergrund (Server: briefings.py); fertig meldet sich die Glocke. Der Dialog
   zeigt beim Öffnen das letzte Briefing — das zählt als Nutzung. „Neu erzeugen" startet einen
   neuen Lauf mit der gewählten Person; der Dialog darf dabei geschlossen werden. */
let _briefing = null;        // angezeigtes Briefing (für den kopierten Kopf)

function _briefingFillEmployees() {
  const sel = $('briefing-employee');
  const own = (currentUser && currentUser.employee_role) || '';
  sel.innerHTML = `<option value="">${esc(t('tex.all_employees'))}</option>`
    + Object.entries(employees || {})
        .filter(([role]) => role !== 'inbox' && (!config.visible_roles || config.visible_roles.includes(role)))
        .sort((a, b) => (a[1].name || a[0]).localeCompare(b[1].name || b[0], _locale()))
        .map(([role, e]) => `<option value="${esc(role)}">${esc(e.name || role)}${role === own ? ' ' + esc(t('mt.person_me')) : ''}</option>`)
        .join('');
  sel.value = own && employees[own] ? own : '';
}

function _briefingStatus(ico, text) { $('briefing-status').innerHTML = icon(ico, 14) + `<span>${esc(text)}</span>`; }

/* Kopfzeile: Zeitpunkt der Erstellung und Auslöser */
function _briefingStamp(b) {
  return t('briefing.created', {
    d: new Date(b.created_at).toLocaleString(_locale(), { dateStyle: 'medium', timeStyle: 'short' }),
    how: t(b.trigger === 'auto' ? 'briefing.how_auto' : 'briefing.how_manual') });
}

function _briefingShow(b) {
  _briefing = b;
  $('briefing-stamp').textContent = b ? _briefingStamp(b) : '';
  $('briefing-text').value = b ? b.text || '' : '';
  if (!b) { _briefingStatus('hourglass', t('extras.briefing_idle')); return; }
  const sel = $('briefing-employee');
  if ([...sel.options].some(o => o.value === b.role)) sel.value = b.role;
  const err = b.code === 'prompt_injection' ? t('ai.guard_blocked') : (b.error || t('extras.unknown'));
  if (b.status === 'error') _briefingStatus('warning', t('extras.briefing_error', { error: err }));
  else if (b.ai) _briefingStatus('check', t('extras.briefing_check'));
  else _briefingStatus('warning', t('extras.briefing_unavailable', { error: err }));
}

function _briefingBusy(on) {
  $('briefing-regen').disabled = on;
  if (!on) return;
  _briefing = null;
  $('briefing-stamp').textContent = '';
  $('briefing-text').value = '';
  _briefingStatus('clock', t('extras.briefing_loading'));
}

/* id = bestimmtes Briefing (aus der Glocke); ohne: das letzte */
async function openBriefing(id) {
  $('briefing-backdrop').classList.remove('hidden');
  _briefingFillEmployees();
  _briefingShow(null);
  await refreshBriefing(id);
}

async function refreshBriefing(id) {
  const st = await api('GET', '/api/briefing');
  if (!apiOk(st)) { _briefingStatus('warning', apiErr(st) || t('extras.unknown')); return; }
  _briefingBusy(!!st.running && !id);
  if (st.running && !id) return;
  const want = id || st.latest?.id;
  if (!want) { _briefingShow(null); return; }
  const b = await api('POST', `/api/briefing/${encodeURIComponent(want)}/open`);
  if (!apiOk(b)) {   // aus der Glocke, inzwischen aufgeräumt → das letzte zeigen
    if (id && st.latest && st.latest.id !== id) return refreshBriefing();
    _briefingShow(null);
    return;
  }
  _briefingShow(b);
  _bellNotices = _bellNotices.filter(n => n.kind !== 'briefing' && n.kind !== 'briefing_unused');
  _bellBadge();
}

async function createBriefing() {
  _briefingBusy(true);
  const r = await api('POST', '/api/briefing', { role: $('briefing-employee').value || null });
  if (!apiOk(r) && r?.code !== 'briefing_running') {
    $('briefing-regen').disabled = false;
    _briefingStatus('warning', t('extras.briefing_error', { error: apiErr(r) || t('extras.unknown') }));
    return;
  }
  _bellBriefing = (r && r.id) || 'running';
  bellTrack();
}

/* aibell.js: der Hintergrundlauf ist fertig */
function briefingFinished() {
  if (!$('briefing-backdrop').classList.contains('hidden')) refreshBriefing();
}

function closeBriefing() {
  $('briefing-backdrop').classList.add('hidden');
}

function copyBriefing(btn) {
  const head = _briefing ? `${t('briefing.title')} · ${_briefingStamp(_briefing)}\n\n` : '';
  navigator.clipboard.writeText(head + $('briefing-text').value).then(() => {
    setBtnLabel(btn, 'check', t('extras.copied'));
    setTimeout(() => { setBtnLabel(btn, 'copy', t('extras.copy')); }, 2000);
  });
}

/* ── Benutzereinstellungen → Wochenbriefing ──────────────────────────────────
   Die Automatik schaltet ein Administrator ein; hier wählt man die Tage oder geht zurück auf manuell. */
let _briefingSet = { mode: 'manual', days: [] };

async function loadBriefingSettings() {
  const st = await api('GET', '/api/briefing');
  if (!apiOk(st)) { $('us-briefing').textContent = apiErr(st) || ''; return; }
  _renderBriefingSettings(st.settings);
}

function _renderBriefingSettings(s) {
  _briefingSet = s;
  const auto = s.mode === 'auto';
  // 1.1.2024 = Montag
  const day = (n, style) => new Date(2024, 0, n).toLocaleDateString(_locale(), { weekday: style });
  $('us-briefing').innerHTML = `<p style="font-size:13px;margin:0 0 10px;">${esc(t(auto ? 'settings.briefing_auto' : 'settings.briefing_manual'))}</p>`
    + (auto ? `<label id="us-briefing-days-lbl">${esc(t('settings.briefing_days'))}</label>
      <div class="theme-seg" role="group" aria-labelledby="us-briefing-days-lbl">${[1, 2, 3, 4, 5].map(n =>
        `<button type="button" data-day="${n}" class="${s.days.includes(n) ? 'active' : ''}" aria-pressed="${s.days.includes(n)}" aria-label="${esc(day(n, 'long'))}"
          data-on-click="toggleBriefingDay(${n})">${esc(day(n, 'short'))}</button>`).join('')}</div>
      ${s.days.length > 2 ? `<p class="us-hint us-warn">${esc(t('settings.briefing_many', { n: s.days.length }))}</p>` : ''}
      ${s.on_demand ? `<p class="us-hint us-warn">${esc(t('settings.briefing_on_demand'))}</p>` : ''}` : '')
    + `<p class="us-hint" style="margin-top:8px;">${esc(t('settings.briefing_recommend'))}</p>`
    + (auto ? `<button type="button" class="btn btn-cancel" data-on-click="setBriefingManual()">${esc(t('settings.briefing_to_manual'))}</button>` : '');
}

async function _saveBriefingSettings(body) {
  const res = await api('PUT', '/api/briefing/settings', body);
  if (!apiOk(res)) { showToast(apiErr(res) || t('extras.unknown')); return false; }
  _renderBriefingSettings(res);
  return true;
}

async function toggleBriefingDay(n) {
  const days = _briefingSet.days.includes(n) ? _briefingSet.days.filter(d => d !== n) : [..._briefingSet.days, n];
  if (!days.length) { showToast(t('settings.briefing_one_day')); return; }
  if (await _saveBriefingSettings({ days })) document.querySelector(`#us-briefing [data-day="${n}"]`)?.focus();
}

async function setBriefingManual() {
  if (await _saveBriefingSettings({ mode: 'manual' })) showToast(t('bell.briefing_now_manual'), 'ok');
}

/* ── Zeiterfassungs-Export (☰-Menü) ──────────────────────────────────────── */
function openTimeExport() {
  // Default-Zeitraum: laufender Monat
  const now   = new Date();
  const first = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-01`;
  $('tex-since').value = first;
  $('tex-until').value = now.toISOString().slice(0, 10);
  const sel = $('tex-employee');
  sel.innerHTML = `<option value="">${esc(t('tex.all_employees'))}</option>`
    + Object.entries(employees)
        .filter(([role]) => role !== 'inbox')
        .sort((a, b) => (a[1].name || a[0]).localeCompare(b[1].name || b[0], _locale()))
        .map(([role, e]) => `<option value="${esc(role)}">${esc(e.name || role)}</option>`)
        .join('');
  $('time-export-backdrop').classList.remove('hidden');
}

function closeTimeExport() {
  $('time-export-backdrop').classList.add('hidden');
}

function runTimeExport() {
  const params = new URLSearchParams();
  if ($('tex-since').value)    params.set('since', $('tex-since').value);
  if ($('tex-until').value)    params.set('until', $('tex-until').value);
  if ($('tex-employee').value) params.set('employee', $('tex-employee').value);
  window.location.href = '/api/export/time-entries?' + params.toString();
  closeTimeExport();
}

/* ── Zeitauswertung (☰-Menü, Issue #23) ────────────────────────────────────
   Ist-Stunden im Zeitraum je Projekt, Auftraggeber, Mitarbeiter, Leistungsart.
   Admins/Planer sehen alles, Projektleiter ihre Projekte (Server: /api/time-report). */
function openTimeReport() {
  timeReportMonth(-1);   // Standard: Vormonat (typischer Abrechnungslauf)
  $('time-report-backdrop').classList.remove('hidden');
}

function closeTimeReport() { $('time-report-backdrop').classList.add('hidden'); }

function timeReportMonth(offset) {
  const now = new Date();
  const first = new Date(now.getFullYear(), now.getMonth() + offset, 1);
  const last  = new Date(now.getFullYear(), now.getMonth() + offset + 1, 0);
  $('trp-since').value = _isoDay(first);
  $('trp-until').value = _isoDay(last);
  loadTimeReport();
}

function _trpQuery() {
  const p = new URLSearchParams();
  if ($('trp-since').value) p.set('since', $('trp-since').value);
  if ($('trp-until').value) p.set('until', $('trp-until').value);
  return p.toString();
}

async function loadTimeReport() {
  const box = $('trp-body');
  box.innerHTML = `<p class="hint">${esc(t('trp.loading'))}</p>`;
  const r = await api('GET', '/api/time-report?' + _trpQuery());
  if (!apiOk(r)) { box.innerHTML = `<p class="hint">${esc(apiErr(r))}</p>`; return; }
  const h = v => fmtHours(v) + ' h';
  const table = (title, cols, rows, cells) => `
    <section class="trp-sec"><h3>${esc(title)}</h3>
      ${rows.length ? `<table class="trp-table"><thead><tr>${cols.map(c => `<th scope="col">${esc(c)}</th>`).join('')}
        <th scope="col" class="num">${esc(t('trp.hours'))}</th><th scope="col" class="num">${esc(t('trp.counting'))}</th></tr></thead>
        <tbody>${rows.map(x => `<tr>${cells(x).map(c => `<td>${esc(c)}</td>`).join('')}
          <td class="num">${esc(h(x.hours))}</td><td class="num">${esc(h(x.counting))}</td></tr>`).join('')}</tbody></table>`
        : `<p class="hint">${esc(t('trp.empty'))}</p>`}
    </section>`;
  const locked = (r.locked_months || []).filter(m => (!r.since || m >= r.since.slice(0, 7)) && (!r.until || m <= r.until.slice(0, 7)));
  box.innerHTML = `
    <p class="trp-total"><b>${esc(h(r.total))}</b> · ${esc(t('trp.entries', { n: r.entries }))}${r.scoped ? ' · ' + esc(t('trp.scoped')) : ''}
      ${locked.length ? ` · <span class="trp-locked">🔒 ${esc(t('trp.locked', { m: locked.map(m => m.slice(5) + '/' + m.slice(0, 4)).join(', ') }))}</span>` : ''}</p>
    ${table(t('trp.by_project'), [t('trp.client'), t('trp.project')], r.project, x => [x.customer || '—', x.project || '—'])}
    ${table(t('trp.by_client'), [t('trp.client')], r.customer, x => [x.customer || '—'])}
    ${table(t('trp.by_employee'), [t('trp.employee')], r.employee, x => [x.name || '—'])}
    ${table(t('trp.by_activity'), [t('trp.activity')], r.activity, x => [x.activity_type || '—'])}`;
}

function exportTimeReport() {
  window.location.href = '/api/export/time-report?' + _trpQuery();
}

/* ── Hilfe & Legende ─────────────────────────────────────────────────────── */
function openHelp() {
  $('help-version').textContent =
    `Plan and Dispatch AI v${config.version || '?'} · github.com/MetroMcD/Plan-and-Dispatch-AI`;
  $('help-backdrop').classList.remove('hidden');
}

function closeHelp() {
  $('help-backdrop').classList.add('hidden');
}

/* Handbuch bzw. Anleitung „So funktioniert's“ im neuen Tab öffnen —
   in der aktuellen UI-Sprache (LANG). Container serviert /help/ und /guide/. */
function openDocsTab(which) {
  window.open(`/${which}/?lang=${LANG}`, '_blank', 'noopener');
}

/* ── Über diese App ──────────────────────────────────────────────────────── */
function openInfo() {
  $('info-version').textContent = `v${config.version || '?'}`;
  if (currentUser.source_url) $('info-source').href = currentUser.source_url;
  $('info-backdrop').classList.remove('hidden');
}

function closeInfo() {
  $('info-backdrop').classList.add('hidden');
}

/* ── Rechts-Viewer: Impressum / Lizenz ─────────────── */
async function openLegal(doc) {
  $('legal-title').innerHTML = icon('fileText', 16) + esc(t(`legal.${doc}_title`));
  $('legal-backdrop').classList.remove('hidden');
  await showLegal(doc, 'legal-body', LANG);
}

/* Rechtstext in ein Feld laden (auch Erst-Login, main.js) — mit Umschalter, wenn es zwei Fassungen gibt */
async function showLegal(doc, bodyId, lang, refocus) {
  const body = $(bodyId);
  body.innerHTML = '<p class="hint">…</p>';
  try {
    const r = await api('GET', `/api/legal/${doc}?lang=${encodeURIComponent(lang)}`);
    const sw = r.other_lang ? `<p><button type="button" class="btn-ghost-sm" lang="${esc(r.other_lang)}"
      data-on-click="showLegal('${escJs(doc)}','${escJs(bodyId)}','${escJs(r.other_lang)}',true)">${r.other_lang === 'de' ? 'Deutsche Fassung' : 'English version'}</button></p>` : '';
    body.innerHTML = r.text ? `<pre class="legal-plain" lang="en">${esc(r.text)}</pre>` : r.markdown ? sw + mdRender(r.markdown) : `<p class="hint">${esc(r.error || 'Error')}</p>`;
    body.scrollTop = 0;
    if (refocus) body.querySelector('button')?.focus();
  } catch (e) {
    body.innerHTML = `<p class="hint">${esc(e.message || 'Error')}</p>`;
  }
}

function closeLegal() {
  $('legal-backdrop').classList.add('hidden');
}

/* Suche im Archiv live (Skript lädt am Body-Ende — DOM ist da) */
$('archive-search').addEventListener('input', () => {
  clearTimeout(window._archiveT);
  window._archiveT = setTimeout(loadArchive, 300);
});
