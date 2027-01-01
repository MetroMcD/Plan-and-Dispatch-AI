/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Project View ────────────────────────────────────────────────────────── */
let _pvTasks      = [];
let _pvMilestones = [];
let _pvChanges    = {};      // { taskId: weekKey | 'no-date' }
let _pvDragId     = null;
let _pvZoom       = 'week';  // week | month | quarter
let _pvHistory    = false;   // ganze Historie statt Heute-Fokus
let _pvHealth     = null;    // /api/project-health: Go-Live, Risiko je Aufgabe, Fortschritt
let _pvProject    = null;    // Stammdatensatz des gewählten Projekts (für den Go-Live-Dialog)

const _PV_MS_COLORS = ['#8764b8','#0078d4','#107c10','#ca5010','#038387','#d4780a',
                       '#c8392b','#8e8cd8','#00b7c3','#a4262c','#498205','#5c2d91'];
const _PV_PRIO_COLORS = { 'Kritisch':'#c8392b', 'Hoch':'#ca5010', 'Mittel':'#b58a00', 'Niedrig':'#107c10' };
const _PV_MONTHS = ['Jan','Feb','Mär','Apr','Mai','Jun','Jul','Aug','Sep','Okt','Nov','Dez'];

// ── ISO 8601 week helpers ──────────────────────────────────────────────────
function _isoWeekOf(date) {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dow = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dow);  // Thursday of same week
  const y    = d.getUTCFullYear();
  const jan1 = new Date(Date.UTC(y, 0, 1));
  return { year: y, week: Math.ceil(((d - jan1) / 86400000 + 1) / 7) };
}

function _isoWeekMonday(year, week) {
  const jan4 = new Date(Date.UTC(year, 0, 4));
  const dow  = jan4.getUTCDay() || 7;
  const mon  = new Date(jan4);
  mon.setUTCDate(jan4.getUTCDate() - (dow - 1) + (week - 1) * 7);
  return mon;
}

function _isoWeekFriday(year, week) {
  const mon = _isoWeekMonday(year, week);
  return new Date(Date.UTC(mon.getUTCFullYear(), mon.getUTCMonth(), mon.getUTCDate() + 4))
    .toISOString().slice(0, 10);
}

function _weekKey(year, week) { return `${year}-W${String(week).padStart(2, '0')}`; }
function _parseWeekKey(key)   { const [y, w] = key.split('-W'); return { year: +y, week: +w }; }
function _wkNum(wk)           { return wk.year * 100 + wk.week; }

function _nextIsoWeek(year, week) {
  const d31  = new Date(Date.UTC(year, 11, 31)).getUTCDay() || 7;
  const maxW = d31 >= 4 ? 53 : 52;
  return week < maxW ? { year, week: week + 1 } : { year: year + 1, week: 1 };
}

// Periode (Spalten-Schlüssel) je Zoomstufe für ein ISO-Datum
function _pvPeriodOf(iso) {
  const d = new Date(iso + 'T00:00:00');
  if (_pvZoom === 'week') {
    const wk = _isoWeekOf(d);
    return _weekKey(wk.year, wk.week);
  }
  if (_pvZoom === 'month')  return `${d.getFullYear()}-M${String(d.getMonth() + 1).padStart(2, '0')}`;
  return `${d.getFullYear()}-Q${Math.floor(d.getMonth() / 3) + 1}`;
}

// ── Toggle / open / close ──────────────────────────────────────────────────
function toggleProjectView() {
  if ($('project-view').classList.contains('hidden')) { _openProjectView(); return; }
  if (!_pvConfirmDiscard()) return;
  _closeProjectView();
}

function _openProjectView() {
  $('board').classList.add('hidden');
  $('followup-bar')?.classList.add('hidden');
  $('workload-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('mytasks-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('project-view').classList.remove('hidden');
  pvSetTab(_pvTab, true);
  // zuletzt gewählter Kunde bleibt im Feld; ohne Kunde zeigt die Projektliste ihren Hinweis
  _loadProjectList();
}

/* ── Projektseite: Reiter (Issue #20) ──────────────────────────────────────
   Überblick · Plan · Aufgaben · Zeiten · Einstellungen. Plan ist der bisherige
   Projektplan, Zeiten der bisherige Soll/Ist-Vergleich (sollist.js liest Kunde und
   Projekt aus dieser Seite). Kunde/Projekt oben gelten für alle Reiter. */
const _PV_TABS = ['overview', 'plan', 'tasks', 'times', 'settings'];
let _pvTab = 'overview';
let _pvOverview = null;   // {key, budget, si} — Kennzahlen des Überblicks, je Projekt geladen

function pvSetTab(tab, silent) {
  if (!_PV_TABS.includes(tab)) tab = 'overview';
  _pvTab = tab;
  document.querySelectorAll('#project-view .pv-tab').forEach(b => {
    const on = b.dataset.tab === tab;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;
  });
  document.querySelectorAll('#project-view .pv-pane').forEach(p => p.classList.toggle('hidden', p.id !== 'pv-pane-' + tab));
  document.querySelectorAll('#project-view .pv-plan-only').forEach(e => e.classList.toggle('hidden', tab !== 'plan'));
  document.querySelectorAll('#project-view .pv-times-only').forEach(e => e.classList.toggle('hidden', tab !== 'times'));
  if (!silent) _pvRenderTab();
}

/* Pfeiltasten zwischen den Reitern (WAI-ARIA Tabs) */
document.addEventListener('keydown', e => {
  const tab = e.target.closest && e.target.closest('#project-view .pv-tab');
  if (!tab || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
  e.preventDefault();
  let i = _PV_TABS.indexOf(_pvTab);
  i = e.key === 'Home' ? 0 : e.key === 'End' ? _PV_TABS.length - 1
    : (i + (e.key === 'ArrowRight' ? 1 : -1) + _PV_TABS.length) % _PV_TABS.length;
  pvSetTab(_PV_TABS[i]);
  document.querySelector(`#project-view .pv-tab[data-tab="${_PV_TABS[i]}"]`)?.focus();
});

function _pvKey() {
  return $('pv-customer-input').value + '\u0000' + $('pv-project-sel').value;
}

let _pvLoaded = false;   // ein Projekt ist geladen (_loadProjectTimeline)
function _pvHasProject() {
  return _pvLoaded && !!$('pv-customer-input').value;
}

function _pvRenderTab() {
  if (_pvTab === 'overview') _renderPvOverview();
  else if (_pvTab === 'tasks') _renderPvTasks();
  else if (_pvTab === 'times') {
    if (_pvHasProject()) _siLoad();
    else $('si-body').innerHTML = `<p class="pv-empty">${esc(t('si.empty'))}</p>`;
  }
  else if (_pvTab === 'settings') _renderPvSettings();
}

function _pvEmptyHtml() {
  return `<p class="pv-empty">${esc(t('pvjs.pick_project'))}</p>`;
}

function _pvNum(v) {
  return (v === null || v === undefined) ? '–' : _siH(v);
}

async function _renderPvOverview() {
  const el = $('pv-pane-overview');
  if (!_pvHasProject() || !_pvHealth) { el.innerHTML = _pvEmptyHtml(); return; }
  const key = _pvKey();
  if (!_pvOverview || _pvOverview.key !== key) {
    el.innerHTML = `<p class="pv-empty">${esc(t('common.loading'))}</p>`;
    const cust = $('pv-customer-input').value, proj = $('pv-project-sel').value;
    const pid = _pvHealth.project_id;
    const q = `customer=${encodeURIComponent(cust)}&project=${encodeURIComponent(proj)}`;
    const [budget, si, cl] = await Promise.all([
      pid ? api('GET', `/api/project-master/${encodeURIComponent(pid)}/budget`).catch(() => null) : null,
      api('GET', `/api/soll-ist?${q}`).catch(() => null),
      api('GET', `/api/budget-clarifications?${q}`).catch(() => null),
    ]);
    if (_pvKey() !== key) return;   // inzwischen umgeschaltet
    _pvOverview = { key, budget: budget && apiOk(budget) ? budget : null, si: si && apiOk(si) ? si : null,
                    clar: cl && apiOk(cl) && Array.isArray(cl.items) ? cl.items : [] };
  }
  const { budget: b, si, clar } = _pvOverview;
  const sum = _pvHealth.summary || {}, pr = _pvHealth.progress, sig = sum.signals || {};
  const tot = (si && si.totals) || {};
  const today = _isoDay(new Date());
  const open = _pvTasks.filter(x => !['Erledigt', 'Zurückgestellt'].includes(x.status));
  const overdue = open.filter(x => x.due_date && x.due_date < today).length;
  const st = _pvProject ? (_pvProject.status || (_pvProject.done ? 'closed' : 'active')) : '';
  const ref = _pvHealth.go_live || _pvHealth.go_live_wish;
  const quiet = ['paused', 'closed'].includes(st);
  const signals = [
    sig.milestone_overdue ? t('pp.sig_ms_overdue') : '',
    sig.over_budget ? t('pp.sig_over_budget') : '',
    sig.over_effort ? t('pp.sig_over_effort') : '',
    overdue ? t('pp.sig_tasks_overdue', { n: overdue }) : '',
  ].filter(Boolean);
  const kpi = (label, val, cls = '', hint = '') =>
    `<div class="pp-kpi ${cls}"><div class="pp-kpi-label">${esc(label)}</div><div class="pp-kpi-val">${val}</div>${hint ? `<div class="pp-kpi-hint">${esc(hint)}</div>` : ''}</div>`;
  const hasBudget = b && b.budget !== null && b.budget !== undefined;
  const over = hasBudget && (tot.ist || 0) > b.budget;
  // Prognose gegen Budget (Issue #21): ohne Projektbudget gegen den Aufwand
  const cmp = hasBudget ? b.budget : (tot.soll || 0);
  const fcOver = cmp > 0 && (tot.forecast || 0) > cmp;
  el.innerHTML = `
    <div class="pp-head">
      ${st ? `<span class="pp-state pp-state-${esc(st)}">${esc(t('pm.status_' + st))}</span>` : ''}
      ${quiet ? '' : statusMarkHtml(sum.status, true)}
      ${ref ? `<span class="pp-golive">${icon('flag', 12)} ${esc(t(_pvHealth.go_live ? 'golive.chip' : 'golive.chip_wish'))}: <b>${esc(fmtDate(ref))}</b></span>` : ''}
      ${_pvProject && _pvProject.owner_role ? `<span class="pp-owner">${esc(t('pp.owner'))}: <b>${esc(_roleLabel(_pvProject.owner_role))}</b></span>` : ''}
    </div>
    ${signals.length && !quiet ? `<ul class="pp-signals">${signals.map(s => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
    <div class="pp-kpis">
      ${kpi(t('pp.kpi_budget'), b && b.budget !== null && b.budget !== undefined ? _pvNum(b.budget) : esc(t('pp.no_budget')))}
      ${kpi(t('pp.kpi_effort'), _pvNum(tot.soll), '', t('pp.kpi_effort_hint'))}
      ${kpi(t('pp.kpi_actual'), _pvNum(tot.ist), over ? 'pp-kpi-over' : '')}
      ${kpi(t('pp.kpi_remaining'), _pvNum(tot.remaining))}
      ${kpi(t('pp.kpi_forecast'), _pvNum(tot.forecast), fcOver ? 'pp-kpi-over' : '',
            fcOver && hasBudget ? t('pp.kpi_forecast_over', { n: _siH(tot.forecast - b.budget) }) : t('pp.kpi_forecast_hint'))}
      ${kpi(t('pp.kpi_progress'), tot.progress === null || tot.progress === undefined ? '–' : tot.progress + ' %', '', t('pp.kpi_progress_hint'))}
      ${kpi(t('pp.kpi_remaining_budget'), b && b.remaining !== null && b.remaining !== undefined ? _pvNum(b.remaining) : '–', b && b.remaining < 0 ? 'pp-kpi-over' : '', t('pp.kpi_remaining_budget_hint'))}
      ${kpi(t('pp.kpi_clarification'), _pvNum(si ? si.clarification_hours || 0 : null),
            si && si.clarification_hours > 0.005 ? 'pp-kpi-over' : '', t('pp.kpi_clarification_hint'))}
      ${kpi(t('pp.kpi_tasks'), `${open.length} / ${_pvTasks.length}`, '', t('pp.kpi_tasks_hint'))}
      ${si && si.change_requests && si.change_requests.count ? kpi(t('pp.kpi_requests'), `${si.change_requests.count} · ${_pvNum(si.change_requests.soll)}`) : ''}
    </div>
    ${pr && pr.tasks ? `<div class="pp-progress">
      <div class="pp-progress-head"><span>${esc(t('golive.progress_title'))}</span>
        <span>${esc(t('golive.ist'))} <b>${pr.ist_pct}%</b> · ${esc(t('golive.soll'))} <b>${pr.soll_pct}%</b></span></div>
      ${progressBarHtml(pr)}
    </div>` : ''}
    ${clar.length ? `<h3 class="pp-h3">${esc(t('clar.title'))}</h3>${clarifyListHtml(clar)}` : ''}`;
}

function _renderPvTasks() {
  const el = $('pv-pane-tasks');
  if (!_pvHasProject()) { el.innerHTML = _pvEmptyHtml(); return; }
  if (!_pvTasks.length) { el.innerHTML = `<p class="pv-empty">${esc(t('pp.no_tasks'))}</p>`; return; }
  const msName = Object.fromEntries((_pvMilestones || []).map(m => [m.id, m.name]));
  const today = _isoDay(new Date());
  const order = { 'Neu': 0, 'In Bearbeitung': 1, 'Zurückgestellt': 3, 'Erledigt': 4 };
  const rows = [..._pvTasks].sort((a, b) => (order[a.status] ?? 2) - (order[b.status] ?? 2)
    || (a.due_date || '9999').localeCompare(b.due_date || '9999'));
  el.innerHTML = `<table class="pp-task-table">
    <thead><tr><th>${esc(t('pp.col_title'))}</th><th>${esc(t('pp.col_ms'))}</th><th>${esc(t('pp.col_emp'))}</th>
      <th>${esc(t('pp.col_status'))}</th><th>${esc(t('pp.col_due'))}</th><th class="time-num">${esc(t('pp.col_effort'))}</th></tr></thead>
    <tbody>${rows.map(x => {
      const late = x.due_date && x.due_date < today && x.status !== 'Erledigt';
      const known = tasks.some(k => k.id === x.id);
      const title = known
        ? `<button type="button" class="link-btn" data-on-click="openModal('${escJs(x.id)}')">${esc(x.title || '—')}</button>`
        : esc(x.title || '—');
      return `<tr class="${x.status === 'Erledigt' ? 'pp-row-done' : ''}">
        <td>${title}</td><td>${esc(msName[x.milestone_id] || '')}</td>
        <td>${esc(_roleLabel(x.role || 'inbox'))}</td><td>${esc(tStatus(x.status))}</td>
        <td class="${late ? 'pp-late' : ''}">${x.due_date ? esc(fmtDate(x.due_date)) : ''}</td>
        <td class="time-num">${x.estimated_hours ? esc(_fmtHours2(x.estimated_hours)) + ' h' : ''}</td></tr>`;
    }).join('')}</tbody></table>`;
}

function _renderPvSettings() {
  const el = $('pv-pane-settings');
  if (!_pvHasProject()) { el.innerHTML = _pvEmptyHtml(); return; }
  if (!_pvProject) { el.innerHTML = `<p class="pv-empty">${esc(t('pp.settings_no_master'))}</p>`; return; }
  const p = _pvProject;
  const row = (label, val) => `<tr><th>${esc(label)}</th><td>${val || '–'}</td></tr>`;
  el.innerHTML = `<table class="pp-settings">
      ${row(t('pp.set_status'), esc(t('pm.status_' + (p.status || (p.done ? 'closed' : 'active')))))}
      ${row(t('pp.owner'), p.owner_role ? esc(_roleLabel(p.owner_role)) : '')}
      ${row(t('pp.kpi_budget'), p.budget_hours !== null && p.budget_hours !== undefined && p.budget_hours !== '' ? esc(_siH(p.budget_hours)) : '')}
      ${row(t('golive.chip_wish'), p.go_live_wish ? esc(fmtDate(p.go_live_wish)) : '')}
      ${row(t('golive.chip'), p.go_live ? esc(fmtDate(p.go_live)) : '')}
      ${row(t('pp.set_milestones'), String((_pvMilestones || []).length))}
    </table>
    <div class="actions"><button type="button" class="btn btn-primary" data-on-click="pvOpenSettings()">${esc(t('pp.settings_open'))}</button></div>`;
}

/* Bearbeiten in Stammdaten → Projekte, mit diesem Projekt gewählt */
async function pvOpenSettings() {
  if (!_pvProject) return;
  const pid = _pvProject.id;
  await openStammdaten('projects');
  await _pmSelectProjectRow(pid);
}

/* Einstieg von Kachel, Aufgabendialog, Portfolio, Projektliste: Projektseite mit
   Kunde und Projekt öffnen (Reiter optional). */
async function openProjectPage(customer, project, tab) {
  if (tab) _pvTab = _PV_TABS.includes(tab) ? tab : 'overview';
  await openProjectPlan(customer, project, true);
  pvSetTab(_pvTab);
}

/* Nach einer Budgetklärung (clarify.js): Überblick neu laden */
function _pvClarifyRefresh() {
  if ($('project-view').classList.contains('hidden')) return;
  _pvOverview = null;
  if (_pvTab === 'overview') _renderPvOverview();
}

/* Hilfe-Kontext je Reiter (helpbot.js) */
function _pvHelpKey() {
  return _pvTab === 'times' ? 'view.sollist' : _pvTab === 'plan' ? 'view.project' : 'view.project.page';
}

function _closeProjectView() {
  $('project-view').classList.add('hidden');
  $('birdview-view').classList.add('hidden');
  $('board').classList.remove('hidden');
  if (typeof _renderFollowupBar === 'function') _renderFollowupBar();
  _hidePvTip();
}

// ── Data loaders ──────────────────────────────────────────────────────────
let _pvProjPrev = '';   // zuletzt geladene Projektwahl — Rücksprung bei verworfenem Wechsel

async function _loadProjectList(focusSel) {
  const cust    = $('pv-customer-input').value;
  const projSel = $('pv-project-sel');
  _pvProjPrev = '';
  projSel.innerHTML = `<option value="">${esc(t(cust ? 'pv.choose_project' : 'pv.choose_customer_first'))}</option>`;
  projSel.disabled  = true;
  $('pv-timeline').innerHTML = `<p class="pv-empty">${esc(t('pvjs.pick_project'))}</p>`;
  $('pv-summary').classList.add('hidden');
  $('btn-pv-save').disabled   = true;
  $('btn-pv-export').disabled = true;
  _pvChanges = {};
  _pvHealth = null;
  _pvProject = null;
  $('pv-change-hint').textContent = '';
  _pvOverview = null;
  _pvLoaded = false;
  if (_pvTab !== 'plan') _pvRenderTab();
  if (!cust) return;

  // Nur die in den Stammdaten gepflegten Projekte DIESES Kunden anbieten —
  // plus "(ohne Projekt)", wenn der Kunde Aufgaben ohne Projektzuordnung hat.
  const custObj = customers.find(c => c.name === cust);
  const [master, taskProjects] = await Promise.all([
    custObj
      ? api('GET', `/api/project-master?customer_id=${encodeURIComponent(custObj.id)}`).catch(() => [])
      : Promise.resolve([]),
    api('GET', `/api/projects?customer=${encodeURIComponent(cust)}`).catch(() => []),
  ]);

  const names = master.map(p => p.name);
  if (taskProjects.includes('')) names.push('');
  // Projektnamen nur an Aufgaben (ohne Stammdaten) — bisher nur im Soll/Ist wählbar
  taskProjects.forEach(p => { if (p && !names.includes(p)) names.push(p); });

  names.forEach(p => {
    const o = document.createElement('option');
    o.value = p; o.textContent = p || t('pvjs.no_project');
    projSel.appendChild(o);
  });
  projSel.disabled = names.length === 0;
  if (names.length === 0) {
    $('pv-timeline').innerHTML = `<p class="pv-empty">${esc(t('pvjs.no_projects_master'))}</p>`;
  }
  if (names.length === 1) { projSel.value = names[0]; _pvProjPrev = names[0]; _loadProjectTimeline(); }
  else if (names.length > 1 && focusSel) projSel.focus();
}

function _pvProjectChanged(sel) {
  if (!_pvConfirmDiscard()) { sel.value = _pvProjPrev; return; }
  _pvProjPrev = sel.value;
  _loadProjectTimeline();
}

async function _loadProjectTimeline() {
  const cust = $('pv-customer-input').value;
  const proj = $('pv-project-sel').value;
  _pvChanges = {};
  $('pv-change-hint').textContent = '';
  $('btn-pv-save').disabled = true;
  if (!cust) return;
  $('pv-timeline').innerHTML = `<p class="pv-empty">${esc(t('common.loading'))}</p>`;
  const q = `customer=${encodeURIComponent(cust)}&project=${encodeURIComponent(proj)}`;
  let health;
  [_pvTasks, _pvMilestones, health] = await Promise.all([
    api('GET', `/api/project-tasks?${q}`),
    api('GET', `/api/milestones?${q}`).catch(() => []),
    api('GET', `/api/project-health?${q}`).catch(() => null),
  ]);
  _pvHealth = health && apiOk(health) && health.tasks ? health : null;
  _pvProject = null;
  if (_pvHealth && _pvHealth.project_id) {
    const custObj = customers.find(c => c.name === cust);
    if (custObj) {
      const list = await api('GET', `/api/project-master?customer_id=${encodeURIComponent(custObj.id)}`).catch(() => []);
      _pvProject = (Array.isArray(list) ? list : []).find(p => p.id === _pvHealth.project_id) || null;
    }
  }
  _renderPv();
  $('btn-pv-save').disabled   = false;
  $('btn-pv-export').disabled = false;
  _pvOverview = null;
  _pvLoaded = true;
  $('si-from').value = ''; $('si-to').value = '';   // neues Projekt → Zeitraum neu vorbelegen
  if (_pvTab !== 'plan') _pvRenderTab();
}

/* Einstieg von außen (Glocke: Go-Live verschoben/gefährdet) — Projektplan mit Kunde
   und Projekt öffnen, ohne dass der Benutzer beides erst suchen muss. */
async function openProjectPlan(customer, project, keepTab) {
  if (!keepTab) _pvTab = 'plan';
  if ($('project-view').classList.contains('hidden')) {
    if (typeof showBoard === 'function') showBoard();
    _openProjectView();
  } else if (!_pvConfirmDiscard()) {
    return;
  }
  $('pv-customer-input').value = customer || '';
  await _loadProjectList();
  const sel = $('pv-project-sel');
  // genau ein Projekt → _loadProjectList hat es schon geladen
  if (sel.value !== project && [...sel.options].some(o => o.value === project)) {
    sel.value = project;
    _pvProjPrev = project;
    _loadProjectTimeline();
  }
}

function exportProjectPlan() {
  const cust = $('pv-customer-input').value;
  const proj = $('pv-project-sel').value;
  if (!cust) return;
  window.location = `/api/export/project-plan?customer=${encodeURIComponent(cust)}&project=${encodeURIComponent(proj)}`;
}

// ── View-Umschalter (Zoom / Historie / Heute) ──────────────────────────────
function _pvConfirmDiscard() {
  if (!Object.keys(_pvChanges).length) return true;
  if (!confirm(t('pvjs.confirm_discard'))) return false;
  _pvChanges = {};
  $('pv-change-hint').textContent = '';
  return true;
}

function pvSetZoom(sel) {
  if (!_pvConfirmDiscard()) { sel.value = _pvZoom; return; }
  _pvZoom = sel.value;
  _renderPv();
}

function pvToggleHistory(btn) {
  if (!_pvConfirmDiscard()) return;
  _pvHistory = !_pvHistory;
  btn.classList.toggle('pv-btn-active', _pvHistory);
  _renderPv();
}

function pvScrollToday() {
  const el = $('pv-timeline').querySelector('.pv-now');
  if (el) el.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
}

// ── Kopfzeile (Fortschritt, nächster Meilenstein, Legende) ─────────────────
function _msColor(msId) {
  const idx = _pvMilestones.findIndex(m => m.id === msId);
  return idx === -1 ? '' : _PV_MS_COLORS[idx % _PV_MS_COLORS.length];
}

/* ── Go-Live-Risiko ─────────────────────────────────────────────────────────
   ZWILLING zu routes._task_risk — paarweise identisch halten. planned_end (letzter
   verplanter Tag) und gap (Aufwand nicht voll verplant) kommen vom Server; hier
   wird nur die Frist ausgetauscht, damit eine gezogene Karte sofort zeigt, ob die
   neue Woche den Go-Live gefährdet. */
function _pvRisk(task, due) {
  const h = _pvHealth;
  if (!h || task.status === 'Erledigt' || task.status === 'Zurückgestellt') return null;
  const srv = h.tasks[task.id] || {};
  const pe = srv.planned_end || '';
  const depEnd = srv.dep_end || '';      // frühester Start laut offenen Vorgängern (Verkettung, vom Server)
  const forecast = [pe, due, depEnd].filter(Boolean).sort().pop() || '';
  const hard = h.ref || '';
  const wish = h.go_live ? (h.go_live_wish || '') : '';
  // Eine Serie läuft über ihren Meilenstein hinaus, das ist kein Verzug
  const msDue = task.recurring ? '' : (h.milestones[task.milestone_id] || {}).due_date || '';
  const today = h.today;
  if (hard && forecast && forecast > hard)            return { risk: 'late', reason: 'after_golive', forecast };
  if (due && due < today)                             return { risk: 'ms', reason: 'overdue', forecast };
  if (depEnd && due && depEnd > due)                  return { risk: 'ms', reason: 'pred_late', forecast };
  if (msDue && forecast && forecast > msDue)          return { risk: 'ms', reason: 'after_milestone', forecast };
  if (wish && wish !== hard && forecast && forecast > wish) return { risk: 'wish', reason: 'after_wish', forecast };
  if ((task.role || 'inbox') === 'inbox')             return { risk: 'unplanned', reason: 'unassigned', forecast };
  if (!forecast)                                      return { risk: 'unplanned', reason: 'no_date', forecast };
  if (!Number(task.estimated_hours || 0))             return { risk: 'unplanned', reason: 'no_estimate', forecast };
  if (srv.gap)                                        return { risk: 'unplanned', reason: 'unscheduled', forecast };
  return { risk: 'ok', reason: '', forecast };
}

// Frist einer Karte nach ungespeichertem Ziehen (sonst die gespeicherte)
function _pvDueOf(task) {
  const key = _pvChanges[task.id];
  if (key === undefined) return task.due_date || '';
  if (key === 'no-date') return '';
  const { year, week } = _parseWeekKey(key);
  return _isoWeekFriday(year, week);
}

function _pvOpenGoLive() {
  if (!_pvProject) { showToast(t('golive.no_master')); return; }
  if (!_pvConfirmDiscard()) return;
  openGoLive(_pvProject, {
    customer: $('pv-customer-input').value,
    onDone: async () => { await _loadProjectTimeline(); },
  });
}

function _pvGoLiveChip() {
  const h = _pvHealth;
  if (!h) return '';
  if (!h.ref) {
    // Ampel auch ohne Zieltermin (Issue #17): überfällige Meilensteine, Budgetlage
    const st = (h.summary || {}).status;
    const mark = (st === 'red' || st === 'yellow') ? ' ' + statusMarkHtml(st, true) : '';
    return _pvProject
      ? `<button type="button" class="pv-golive-chip pv-golive-empty" data-on-click="_pvOpenGoLive()">${icon('flag', 13)}${esc(t('golive.set'))}</button>${mark}`
      : mark;
  }
  const s = h.summary || {};
  const days = s.days_to_golive;
  const when = days === 0 ? t('pvjs.today_word') : days > 0 ? t('pvjs.in_days', { n: days })
             : t('golive.days_ago', { n: -days });
  const wish = h.go_live && h.go_live_wish && h.go_live_wish !== h.go_live
    ? ` <span class="pv-golive-wish">(${esc(t('golive.wish_short', { date: fmtDate(h.go_live_wish) }))})</span>` : '';
  const label = h.go_live ? t('golive.chip') : t('golive.chip_wish');
  const counts = s.counts || {};
  const tip = [t('golive.status_' + s.status),
               s.forecast_end ? t('golive.forecast', { date: fmtDate(s.forecast_end) }) : '',
               s.buffer_days !== null && s.buffer_days !== undefined
                 ? t(s.buffer_days >= 0 ? 'golive.buffer' : 'golive.buffer_neg', { n: Math.abs(s.buffer_days) }) : '',
               t('golive.counts', { late: counts.late || 0, ms: counts.ms || 0, wish: counts.wish || 0,
                                    unplanned: counts.unplanned || 0 })].filter(Boolean).join(' · ');
  // Abweichung zum Basisplan (Arbeitstage) — wie Slippage in MS Project/Smartsheet;
  // rot nur bei Verspätung, Vorsprung als stiller Text (slipHtml)
  const b = h.baseline || {};
  const slip = slipHtml(b.slip_days);
  // Der Go-Live selbst ist ein neutraler Anker; Farbe trägt nur die Statusmarke
  // (gefährdet/beobachten) — im Plan ist der Chip ruhig.
  return `<button type="button" class="pv-golive-chip" data-on-click="_pvOpenGoLive()" title="${esc(tip)}"${_pvProject ? '' : ' disabled'}>
      ${icon('flag', 13)}<b>${esc(label)} ${esc(fmtDate(h.ref))}</b>
      <span class="pv-golive-when">${esc(when)}</span>${wish}${slip ? ' ' + slip : ''}${statusMarkHtml(s.status, true)}</button>`;
}

// Aufgaben mit Meilenstein, aber ohne Frist — lassen sich aus dem Go-Live ableiten
function _pvDerivableCount() {
  if (!_pvHealth || !_pvHealth.ref) return 0;
  return _pvTasks.filter(t => !t.due_date && t.milestone_id && t.status !== 'Erledigt'
    && t.status !== 'Zurückgestellt' && (_pvHealth.milestones[t.milestone_id] || {}).due_date).length;
}

function _renderPvSummary() {
  const el = $('pv-summary');
  if (!_pvTasks.length && !(_pvHealth && _pvHealth.ref)) { el.classList.add('hidden'); return; }

  const today   = new Date().toISOString().slice(0, 10);
  const total   = _pvTasks.length;
  const done    = _pvTasks.filter(t => t.status === 'Erledigt').length;
  const overdue = _pvTasks.filter(t => t.due_date && t.due_date < today && t.status !== 'Erledigt').length;
  const pct     = total ? Math.round(done / total * 100) : 0;
  const pr      = _pvHealth && _pvHealth.progress;

  const nextMs = _pvMilestones
    .filter(m => m.due_date && m.due_date >= today)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))[0];
  let msHtml = '';
  if (nextMs) {
    const days = Math.ceil((new Date(nextMs.due_date) - new Date(today)) / 86400000);
    msHtml = `<span class="pv-sum-ms" style="--ms:${_msColor(nextMs.id)}">🏁 ${esc(nextMs.name)}
              <b>${days === 0 ? t('pvjs.today_word') : t('pvjs.in_days', { n: days })}</b> (${fmtDate(nextMs.due_date)})</span>`;
  }

  const roles = [...new Set(_pvTasks.map(t => t.role))];
  const legend = roles.map(r => {
    const name = tRole(r, employees[r]?.name || config.roles[r]?.label || r);
    return `<span class="pv-legend-chip"><span class="pv-legend-dot" style="background:${_roleColor(r)}"></span>${esc(name)}</span>`;
  }).join('');

  // Aufwandsbasiert (Ist gegen Soll, routes._project_progress); ohne Server-Stand
  // bleibt der bisherige Zählbalken als Rückfall.
  const progressHtml = pr && pr.tasks
    ? `<div class="pv-progress-wrap">
         ${progressBarHtml(pr)}
         <span class="pv-progress-label">${esc(t('golive.progress_label', { ist: pr.ist_pct, soll: pr.soll_pct }))}
           <span class="pv-delta${pr.delta_pp < -10 ? ' pv-delta-neg' : ''}">${esc(t(pr.delta_pp < 0 ? 'golive.behind' : 'golive.ahead', { n: Math.abs(pr.delta_pp) }))}</span>
           ${pr.unestimated ? `<span class="pv-unest">${esc(t('golive.unestimated', { n: pr.unestimated }))}</span>` : ''}
         </span>
       </div>`
    : `<div class="pv-progress-wrap" title="${esc(t('pvjs.done_of', { done, total }))}">
         <div class="pv-progress-bar"><div class="pv-progress-fill" style="width:${pct}%"></div></div>
         <span class="pv-progress-label">${t('pvjs.pct_done', { pct, done, total })}</span>
       </div>`;
  const derivable = _pvDerivableCount();

  el.innerHTML = `
    ${_pvGoLiveChip()}
    ${progressHtml}
    ${overdue ? `<span class="pv-sum-overdue">${icon('warning', 13)} ${t('pvjs.overdue_count', { n: overdue })}</span>` : ''}
    ${derivable && _pvProject ? `<button type="button" class="btn-ghost-sm" data-on-click="_pvOpenGoLive()">${icon('calendar', 12)}${esc(t('golive.derive', { n: derivable }))}</button>` : ''}
    ${msHtml}
    <div class="spacer"></div>
    <div class="pv-legend">${legend}</div>`;
  el.classList.remove('hidden');
}

// ── Timeline bauen ─────────────────────────────────────────────────────────
function _renderPv() {
  _renderPvSummary();
  const container = $('pv-timeline');
  if (!_pvTasks.length) {
    container.innerHTML = `<p class="pv-empty">${esc(t('pvjs.no_tasks'))}</p>`;
    return;
  }
  container.innerHTML = '';
  container.appendChild(_pvZoom === 'week' ? _buildWeekGrid() : _buildAggGrid());
  if (_pvZoom === 'week') _initPvDragDrop(container.querySelector('.pv-weeks-grid'));
  setTimeout(pvScrollToday, 40);
}

function _buildWeekGrid() {
  const today = new Date();
  const nowWk = _isoWeekOf(today);

  // Startwoche: Heute-Fokus (2 Wochen zurück) oder ganze Historie
  let startWk;
  if (_pvHistory) {
    const earliest = _pvTasks.reduce((min, t) => {
      const d = new Date(t.created_at);
      return d < min ? d : min;
    }, new Date(_pvTasks[0].created_at));
    startWk = _isoWeekOf(earliest);
  } else {
    const d = new Date(today);
    d.setDate(d.getDate() - 14);
    startWk = _isoWeekOf(d);
  }

  // Endwoche: spätester Termin (Aufgabe/Meilenstein), mind. heute + 26 Wochen
  const dates = [
    ..._pvTasks.map(t => t.due_date).filter(Boolean),
    ..._pvMilestones.map(m => m.due_date).filter(Boolean),
    _pvHealth?.ref, _pvHealth?.go_live_wish,
  ].filter(Boolean).sort();
  const horizon = new Date(today);
  horizon.setDate(horizon.getDate() + 26 * 7);
  let endWk = _isoWeekOf(horizon);
  if (dates.length) {
    const lastWk = _isoWeekOf(new Date(dates[dates.length - 1] + 'T00:00:00'));
    if (_wkNum(lastWk) > _wkNum(endWk)) endWk = lastWk;
  }

  const weeks = [];
  let { year: y, week: w } = startWk;
  for (let i = 0; i < 160 && _wkNum({ year: y, week: w }) <= _wkNum(endWk); i++) {
    weeks.push({ year: y, week: w, key: _weekKey(y, w) });
    ({ year: y, week: w } = _nextIsoWeek(y, w));
  }

  // Aufgaben/Meilensteine den Spalten zuordnen; Älteres in die "Früher"-Spalte
  const byKey = {}, noDate = [], earlier = [];
  const startNum = _wkNum(startWk);
  for (const t of _pvTasks) {
    const due = _pvDueOf(t);         // ungespeicherte Verschiebung zählt mit
    if (!due) { noDate.push(t); continue; }
    const wk = _isoWeekOf(new Date(due + 'T00:00:00'));
    if (_wkNum(wk) < startNum) earlier.push(t);
    else (byKey[_weekKey(wk.year, wk.week)] = byKey[_weekKey(wk.year, wk.week)] || []).push(t);
  }
  const msByKey = {}, msEarlier = [];
  for (const m of _pvMilestones) {
    if (!m.due_date) continue;
    const wk = _isoWeekOf(new Date(m.due_date + 'T00:00:00'));
    if (_wkNum(wk) < startNum) msEarlier.push(m);
    else (msByKey[_weekKey(wk.year, wk.week)] = msByKey[_weekKey(wk.year, wk.week)] || []).push(m);
  }

  const grid = document.createElement('div');
  grid.className = 'pv-weeks-grid';
  if (noDate.length)
    grid.appendChild(_makePvCol('no-date', t('pvjs.no_date'), noDate, [], { noDate: true }));
  if (!_pvHistory && (earlier.length || msEarlier.length))
    grid.appendChild(_makePvCol('earlier', t('pvjs.earlier', { n: earlier.length }), earlier, msEarlier, { earlier: true }));

  const glKey   = _pvHealth?.ref ? _pvPeriodOf(_pvHealth.ref) : '';
  const wishKey = _pvHealth?.go_live && _pvHealth?.go_live_wish ? _pvPeriodOf(_pvHealth.go_live_wish) : '';
  let prevYear = null;
  for (const { year, week, key } of weeks) {
    const isNow  = year === nowWk.year && week === nowWk.week;
    const isPast = _wkNum({ year, week }) < _wkNum(nowWk);
    const label  = `${t('pvjs.cw')}&thinsp;${week}${year !== prevYear ? `<small>${year}</small>` : ''}`;
    grid.appendChild(_makePvCol(key, label, byKey[key] || [], msByKey[key] || [],
                                { now: isNow, past: isPast, yearStart: year !== prevYear,
                                  golive: key === glKey, wish: key === wishKey && key !== glKey,
                                  afterGolive: glKey && key > glKey }));
    prevYear = year;
  }
  return grid;
}

function _buildAggGrid() {
  // Monats-/Quartals-Ansicht: kompakte Übersicht, nur lesend (kein Drag & Drop)
  const todayKey = _pvPeriodOf(new Date().toISOString().slice(0, 10));
  const byKey = {}, noDate = [];
  for (const t of _pvTasks) {
    if (!t.due_date) { noDate.push(t); continue; }
    const k = _pvPeriodOf(t.due_date);
    (byKey[k] = byKey[k] || []).push(t);
  }
  const msByKey = {};
  for (const m of _pvMilestones) {
    if (!m.due_date) continue;
    const k = _pvPeriodOf(m.due_date);
    (msByKey[k] = msByKey[k] || []).push(m);
  }

  const glKey   = _pvHealth?.ref ? _pvPeriodOf(_pvHealth.ref) : '';
  const wishKey = _pvHealth?.go_live && _pvHealth?.go_live_wish ? _pvPeriodOf(_pvHealth.go_live_wish) : '';
  const keys = [...new Set([...Object.keys(byKey), ...Object.keys(msByKey), todayKey,
                            glKey, wishKey].filter(Boolean))].sort();
  const grid = document.createElement('div');
  grid.className = 'pv-weeks-grid';
  if (noDate.length)
    grid.appendChild(_makePvCol('no-date', t('pvjs.no_date'), noDate, [], { noDate: true, agg: true }));
  for (const k of keys) {
    let label;
    if (_pvZoom === 'month') {
      const [yy, mm] = k.split('-M');
      label = `${t('pvjs.month_' + (+mm))}<small>${yy}</small>`;
    } else {
      const [yy, qq] = k.split('-Q');
      label = `Q${qq}<small>${yy}</small>`;
    }
    grid.appendChild(_makePvCol(k, label, byKey[k] || [], msByKey[k] || [],
                                { now: k === todayKey, past: k < todayKey, agg: true,
                                  golive: k === glKey, wish: k === wishKey && k !== glKey,
                                  afterGolive: glKey && k > glKey }));
  }
  return grid;
}

function _makePvCol(key, labelHtml, tasks, milestones, flags = {}) {
  const col = document.createElement('div');
  col.className = 'pv-week'
    + (flags.now ? ' pv-now' : '')
    + (flags.past ? ' pv-past' : '')
    + (flags.noDate ? ' pv-no-date-col' : '')
    + (flags.earlier ? ' pv-earlier-col' : '')
    + (flags.golive ? ' pv-golive' : '')
    // neutraler Anker; rot nur, wenn die Ampel rot ist (Aufgaben gefährden den Go-Live)
    + (flags.golive && _pvHealth?.summary?.status === 'red' ? ' pv-golive-risk' : '')
    + (flags.wish ? ' pv-wish' : '')
    + (flags.afterGolive ? ' pv-after-golive' : '');
  col.dataset.wk = key;

  const hClass = 'pv-week-header' + (flags.now ? ' pv-now-header' : '')
    + (flags.golive ? ' pv-golive-header' : '')
    + (flags.yearStart ? ' pv-year-start' : '');
  col.innerHTML = `<div class="${hClass}">${labelHtml}</div>`;
  if (flags.golive || flags.wish) {
    const h = _pvHealth;
    const iso = flags.golive ? h.ref : h.go_live_wish;
    const g = document.createElement('div');
    g.className = flags.golive ? 'pv-golive-flag' : 'pv-wish-flag';
    g.innerHTML = `${icon('flag', 12)}<span>${esc(flags.golive ? (h.go_live ? t('golive.chip') : t('golive.chip_wish'))
                                                               : t('golive.wish_flag'))}</span> <b>${esc(fmtDate(iso))}</b>`;
    col.appendChild(g);
  }

  // Kapazitätszeile: ein Quadrat pro Aufgabe, gefärbt nach Bearbeiter
  if (tasks.length) {
    const cap = document.createElement('div');
    cap.className = 'pv-cap';
    const perRole = {};
    tasks.forEach(t => { perRole[t.role] = (perRole[t.role] || 0) + 1; });
    cap.title = Object.entries(perRole)
      .map(([r, n]) => `${tRole(r, employees[r]?.name || config.roles[r]?.label || r)}: ${n}`)
      .join(' · ');
    tasks.slice(0, 14).forEach(t => {
      const sq = document.createElement('span');
      sq.className = 'pv-cap-sq';
      sq.style.background = _roleColor(t.role);
      cap.appendChild(sq);
    });
    if (tasks.length > 14) {
      const more = document.createElement('span');
      more.className = 'pv-cap-more';
      more.textContent = `+${tasks.length - 14}`;
      cap.appendChild(more);
    }
    col.appendChild(cap);
  }

  // Meilenstein-Fähnchen
  for (const m of milestones) {
    const msTasks = _pvTasks.filter(t => t.milestone_id === m.id);
    const msDone  = msTasks.filter(t => t.status === 'Erledigt').length;
    const flag = document.createElement('div');
    flag.className = 'pv-ms-flag';
    flag.style.setProperty('--ms', _msColor(m.id));
    const mh = (_pvHealth?.milestones || {})[m.id] || {};
    // Abweichung nur bei Verspätung („+2 W"); Vorsprung steht nur im Tooltip — der
    // Name des Meilensteins soll lesbar bleiben
    const slip = slipHtml(mh.slip_days, true);
    flag.innerHTML = `🏁 <span class="pv-ms-name">${esc(m.name)}</span>`
      + (slip ? ' ' + slip : '')
      + (msTasks.length ? ` <span class="pv-ms-count">${msDone}/${msTasks.length}</span>` : '');
    flag.title = t('pvjs.ms_due', { name: m.name, date: fmtDate(m.due_date) })
      + (msTasks.length ? ' · ' + t('pvjs.ms_done', { done: msDone, total: msTasks.length }) : '')
      + (mh.baseline_due ? ' · ' + t('golive.ms_baseline_tt', { base: fmtDate(mh.baseline_due),
                                                              n: (mh.slip_days > 0 ? '+' : '') + (mh.slip_days || 0) }) : '');
    col.appendChild(flag);
  }

  const body = document.createElement('div');
  body.className = 'pv-week-body';
  for (const t of tasks) body.appendChild(_makePvCard(t, !flags.agg));
  col.appendChild(body);
  return col;
}

function _makePvCard(task, draggable) {
  const today   = new Date().toISOString().slice(0, 10);
  const isDone  = task.status === 'Erledigt';
  const overdue = !isDone && task.due_date && task.due_date < today;

  const card = document.createElement('div');
  card.className = 'pv-card' + (isDone ? ' pv-done' : '') + (overdue ? ' pv-overdue' : '');
  card.draggable  = !!draggable && !isDone && !task.recurring;   // Serien-Termine stehen fest
  card.dataset.id = task.id;
  card.style.borderLeftColor = _roleColor(task.role || 'inbox');
  const msColor = task.milestone_id ? _msColor(task.milestone_id) : '';
  if (msColor) card.style.setProperty('--ms', msColor);

  const who  = task.role === 'inbox' ? t('role.inbox')
    : (employees[task.role]?.name || config.roles[task.role]?.label || task.role).split(' ')[0];
  const prio = _PV_PRIO_COLORS[task.priority] || '#8a8886';

  card.innerHTML = `
    <div class="pv-card-top">
      <span class="pv-prio-dot" style="background:${prio}"></span>
      <span class="pv-card-title">${isDone ? '✓ ' : ''}${esc(task.title)}</span>
    </div>
    <div class="pv-card-meta">${task.ticket_id ? esc(task.ticket_id) + ' · ' : ''}${roleAvatar(task.role, 'avatar-inline')}${esc(who)}${_pvDepMark(task)}</div>
    ${task.change_request ? `<div class="pv-card-cr">${changeRequestBadgeHtml(task)}</div>` : ''}
    <div class="pv-card-risk">${_pvRiskBadge(task)}</div>`;

  card.addEventListener('mouseenter', e => _showPvTip(e, task));
  card.addEventListener('mousemove',  e => _movePvTip(e));
  card.addEventListener('mouseleave', _hidePvTip);
  return card;
}

/* Verkettung: Kettenglied + Zähler, wenn die Aufgabe auf andere wartet bzw. andere auf sie
   (Server: _pvHealth.tasks[id].after/before, nur offene Aufgaben dieses Projekts). */
function _pvDepMark(task) {
  const srv = (_pvHealth?.tasks || {})[task.id] || {};
  const a = (srv.after || []).length, b = (srv.before || []).length;
  if (!a && !b) return '';
  return ` <span class="pv-dep-mark${a ? ' is-waiting' : ''}" title="${esc(t('deps.counts_tt', { pred: a, succ: b }))}">${icon('link', 11)}${a}→${b}</span>`;
}

// ── Tooltip ────────────────────────────────────────────────────────────────
function _showPvTip(e, task) {
  const tip  = $('pv-tooltip');
  const rows = [];
  if (task.ticket_id) rows.push(`<b>${t('pvjs.tip_ticket')}:</b> ${esc(task.ticket_id)}`);
  const ms = _pvMilestones.find(m => m.id === task.milestone_id);
  if (ms)             rows.push(`<b>${t('pvjs.tip_milestone')}:</b> ${esc(ms.name)}`);
  if (task.next_step) rows.push(`<b>${t('pvjs.tip_next_step')}:</b> ${esc(task.next_step)}`);
  rows.push(`<b>${t('pvjs.tip_created')}:</b> ${fmtDate((task.created_at || '').slice(0, 10))}`);
  if (task.due_date)  rows.push(`<b>${t('pvjs.tip_due')}:</b> ${fmtDate(task.due_date)}`);
  const dsrv = (_pvHealth?.tasks || {})[task.id] || {};
  const nameOf = id => (_pvTasks.find(x => x.id === id) || {}).title || '';
  if ((dsrv.after || []).length)  rows.push(`<b>${esc(t('deps.tip_after'))}:</b> ${esc(dsrv.after.map(nameOf).filter(Boolean).join(', '))}`);
  if ((dsrv.before || []).length) rows.push(`<b>${esc(t('deps.tip_before'))}:</b> ${esc(dsrv.before.map(nameOf).filter(Boolean).join(', '))}`);
  const rk = _pvRisk(task, _pvDueOf(task));
  if (rk) {
    const srv = (_pvHealth?.tasks || {})[task.id] || {};
    if (srv.planned_end) rows.push(`<b>${esc(t('golive.tip_planned_end'))}:</b> ${fmtDate(srv.planned_end)}`);
    rows.push(`<b>${esc(t('golive.tip_risk'))}:</b> <span class="pv-tip-risk pv-tip-risk-${rk.risk}">${esc(t('golive.risk_' + rk.risk))}</span>`
      + (rk.reason ? ` — ${esc(t('golive.reason_' + rk.reason, { date: rk.forecast ? fmtDate(rk.forecast) : '' }))}` : ''));
  }
  if (task.status)    rows.push(`<b>${t('pvjs.tip_status')}:</b> ${esc(tStatus(task.status))}`);
  if (task.priority)  rows.push(`<b>${t('pvjs.tip_priority')}:</b> ${esc(tPrio(task.priority))}`);
  tip.innerHTML = rows.join('<br>');
  _movePvTip(e);
  tip.classList.add('pv-tip-show');
}
function _movePvTip(e) {
  const tip = $('pv-tooltip');
  let x = e.clientX + 14, y = e.clientY + 14;
  if (x + 275 > window.innerWidth)  x = e.clientX - 280;
  if (y + 130 > window.innerHeight) y = e.clientY - 135;
  tip.style.left = x + 'px';
  tip.style.top  = y + 'px';
}
function _hidePvTip() { $('pv-tooltip').classList.remove('pv-tip-show'); }

// ── Drag & Drop (nur Wochen-Ansicht) ───────────────────────────────────────
function _initPvDragDrop(grid) {
  grid.addEventListener('dragstart', e => {
    const card = e.target.closest('.pv-card');
    if (!card) return;
    _pvDragId = card.dataset.id;
    card.classList.add('pv-dragging');
    e.dataTransfer.effectAllowed = 'move';
  });
  grid.addEventListener('dragend', e => {
    e.target.closest?.('.pv-card')?.classList.remove('pv-dragging');
    grid.querySelectorAll('.pv-drag-over').forEach(el => el.classList.remove('pv-drag-over'));
    _pvDragId = null;
    _hidePvTip();
  });
  grid.addEventListener('dragover', e => {
    const body = e.target.closest('.pv-week-body');
    if (!body || !_pvDragId) return;
    if (body.closest('.pv-earlier-col')) return;   // "Früher" ist kein Drop-Ziel
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    grid.querySelectorAll('.pv-drag-over').forEach(el => el.classList.remove('pv-drag-over'));
    body.classList.add('pv-drag-over');
  });
  grid.addEventListener('dragleave', e => {
    if (!e.relatedTarget?.closest('.pv-week-body'))
      grid.querySelectorAll('.pv-drag-over').forEach(el => el.classList.remove('pv-drag-over'));
  });
  grid.addEventListener('drop', e => {
    e.preventDefault();
    const body = e.target.closest('.pv-week-body');
    if (!body || !_pvDragId) return;
    body.classList.remove('pv-drag-over');
    const col  = body.closest('.pv-week');
    if (col.classList.contains('pv-earlier-col')) { _pvDragId = null; return; }
    const card = grid.querySelector(`.pv-card[data-id="${_pvDragId}"]`);
    if (card && card.parentElement !== body) {
      body.appendChild(card);
      _pvChanges[_pvDragId] = col.dataset.wk;
      _pvUpdateCardRisk(card, _pvDragId);
      _pvUpdateChangeHint();
      $('btn-pv-save').disabled = false;
    }
    _pvDragId = null;
  });
}

// Nach dem Ziehen sofort neu bewerten (Zwilling _pvRisk) — die Karte färbt sich,
// bevor gespeichert wird; so sieht man, welche Verschiebung den Go-Live gefährdet.
function _pvUpdateCardRisk(card, id) {
  const task = _pvTasks.find(x => x.id === id);
  if (!task) return;
  const slot = card.querySelector('.pv-card-risk');
  if (slot) slot.innerHTML = _pvRiskBadge(task);
}

/* Auf der Karte nur die Ausnahme: dieselbe tonale „Go-Live"-Pille wie auf dem Board,
   ausschließlich für `late`. Meilenstein-/Wunschtermin-/nicht-bewertbar-Risiken
   stehen im Tooltip und als Zähler am Go-Live-Chip — kein farbiger Seitenbalken
   (DESIGN.md: Kacheln ohne farbigen Rand). Bewertet live mit der gezogenen Frist. */
function _pvRiskBadge(task) {
  const rk = _pvRisk(task, _pvDueOf(task));
  if (!rk || rk.risk !== 'late') return '';
  return goliveBadgeHtml(task.id, { project: $('pv-project-sel').value, ref: _pvHealth.ref,
                                    forecast: rk.forecast });
}

function _pvUpdateChangeHint() {
  const ids = Object.keys(_pvChanges);
  const late = ids.filter(id => {
    const task = _pvTasks.find(x => x.id === id);
    return task && _pvRisk(task, _pvDueOf(task))?.risk === 'late';
  }).length;
  // Verkettung: gezogene Karte liegt jetzt nicht mehr vor ihren Nachfolgern (bzw. hinter ihren Vorgängern)
  const chain = ids.filter(id => {
    const task = _pvTasks.find(x => x.id === id);
    const srv = (_pvHealth?.tasks || {})[id] || {};
    const due = task ? _pvDueOf(task) : '';
    if (!due) return false;
    const dueOf = oid => { const o = _pvTasks.find(x => x.id === oid); return o ? _pvDueOf(o) : ''; };
    return (srv.before || []).some(s => { const d = dueOf(s); return d && d < due; })
        || (srv.after || []).some(p => { const d = dueOf(p); return d && d > due; });
  }).length;
  const el = $('pv-change-hint');
  el.textContent = t('pvjs.moved_count', { n: ids.length })
    + (late ? ' · ' + t('golive.moves_endanger', { n: late }) : '')
    + (chain ? ' · ' + t('deps.moves_conflict', { n: chain }) : '');
  el.title = el.textContent;   // bei Platzmangel gekürzt (CSS) — voller Text im Tooltip
  el.classList.toggle('pv-change-warn', late > 0 || chain > 0);
}

// ── Save ───────────────────────────────────────────────────────────────────
function _pvSaveOrder(ids) {
  const out = [], seen = new Set(), all = new Set(ids);
  const visit = id => {
    if (seen.has(id)) return;
    seen.add(id);
    ((_pvHealth?.tasks || {})[id]?.after || []).forEach(visit);
    if (all.has(id)) out.push(id);
  };
  ids.forEach(visit);
  return out;
}

async function saveProjectPlan() {
  const btn  = $('btn-pv-save');
  const hint = $('pv-change-hint');
  btn.disabled = true;
  btn.textContent = '…';

  // Vorgänger zuerst: wandern beide, muss der neue Termin des Vorgängers schon stehen.
  // Abgelehnte Karten bleiben als ungespeicherte Verschiebung liegen.
  const failed = {}, moved = { moved_successors: [], moved_hidden: 0 };
  for (const id of _pvSaveOrder(Object.keys(_pvChanges))) {
    const key = _pvChanges[id];
    const { year, week } = key === 'no-date' ? {} : _parseWeekKey(key);
    const res = await api('PUT', `/api/tasks/${id}`, { due_date: key === 'no-date' ? '' : _isoWeekFriday(year, week) });
    if (!apiOk(res)) {
      failed[id] = key;
      const title = _pvTasks.find(x => x.id === id)?.title || '';
      showToast(`${title}: ${res.code === 'dep_order' ? depOrderText(res) : apiErr(res)}`);
      continue;
    }
    // Was der Benutzer selbst gezogen hat, meldet er sich nicht noch einmal
    moved.moved_successors.push(...(res.moved_successors || []).filter(m => !(m.id in _pvChanges)));
    moved.moved_hidden += res.moved_hidden || 0;
  }
  depMovedToast(moved);

  btn.textContent = t('common.save');
  btn.disabled = false;
  await _loadProjectTimeline();      // verwirft alle Verschiebungen …
  hint.classList.remove('pv-change-warn');
  if (Object.keys(failed).length) {  // … die abgelehnten bleiben offen
    _pvChanges = failed;
    _renderPv();
    _pvUpdateChangeHint();
  } else {
    hint.textContent = t('pvjs.saved');
    setTimeout(() => { if (!Object.keys(_pvChanges).length) hint.textContent = ''; }, 2000);
  }
  loadAll();
}

// ── Kundensuche (gleiches Standard-Muster wie im Board, core.js) ────────────
attachCustomerSuggest('pv-customer-input', 'pv-customer-suggest', {
  names:     _customerNamesAll,
  strict:    true,
  canChange: _pvConfirmDiscard,
  onPick:    () => _loadProjectList(true),
  onClear:   () => _loadProjectList(),
});
