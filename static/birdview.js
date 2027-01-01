/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Birdview: Management-Gesamtüberblick ─────────────────────────────────
   Kennzahlen, kritische Aufgaben (Stufe `late`) und Projekte aus GET /api/birdview —
   unternehmensweit, Berechtigung `may_birdview` (Menü-Eintrag nur für Berechtigte;
   der Server erzwingt das Recht). Filter = Abfrageparameter. Schnellfilter
   (Kennzahl-Knöpfe) wirken nur clientseitig auf die geladene Liste.
   Seitenpanel: Projekt → Tickets mit Risiko (GET /api/birdview/project/<id>).
   Ticket öffnet den Aufgabendialog nur, wenn es in der geladenen Aufgabenliste steht
   (= für den Benutzer sichtbar); sonst ist es vorab als nicht öffenbar markiert. */

let _bvData = null;          // letzte Antwort von /api/birdview
let _bvDrillPid = null;      // Projekt im Seitenpanel
let _bvQuick = '';           // Schnellfilter: '' | 'critical' | 'red' | 'yellow'
let _bvTrigger = null;       // Element, das das Panel geöffnet hat (Fokus zurück)
let _bvBusy = false;

function toggleBirdviewView() {
  $('birdview-view').classList.contains('hidden') ? _openBirdview() : _closeBirdview();
}

function _openBirdview() {
  $('board').classList.add('hidden');
  $('followup-bar')?.classList.add('hidden');
  ['workload-view', 'project-view', 'mytasks-view'].forEach(id => $(id)?.classList.add('hidden'));
  $('birdview-view').classList.remove('hidden');
  _bvFillFilters();
  _bvLoad();
}

function _closeBirdview() {
  _bvClosePanel(true);
  $('birdview-view').classList.add('hidden');
  $('board').classList.remove('hidden');
  if (typeof _renderFollowupBar === 'function') _renderFollowupBar();
}

/* Filter-Auswahl aus den ohnehin geladenen Stammdaten; die aktuelle Auswahl bleibt erhalten. */
function _bvFillFilters() {
  const fill = (sel, items, allLabel) => {
    const cur = sel.value;
    sel.innerHTML = `<option value="">${esc(allLabel)}</option>` +
      items.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join('');
    sel.value = [...sel.options].some(o => o.value === cur) ? cur : '';
  };
  const byName = (a, b) => a[1].localeCompare(b[1], _locale());
  fill($('bv-team'), (teams || []).map(x => [x.id, x.name]).sort(byName), t('bv.all_teams'));
  fill($('bv-loc'), (locations || []).map(x => [x.id, x.name]).sort(byName), t('bv.all_locations'));
  const people = Object.entries(employees || {}).map(([role, e]) => [role, e.name || role]).sort(byName);
  fill($('bv-person'), people, t('bv.all_people'));
}

function _bvFilterActive() {
  return !!($('bv-team').value || $('bv-loc').value || $('bv-person').value);
}

function _bvQuery() {
  const q = new URLSearchParams();
  const team = $('bv-team').value, loc = $('bv-loc').value, per = $('bv-person').value;
  if (team) q.set('team_id', team);
  if (loc)  q.set('location_id', loc);
  if (per)  q.set('role', per);
  return q.toString();
}

function _bvResetFilters() {
  $('bv-team').value = '';
  $('bv-loc').value = '';
  $('bv-person').value = '';
  _bvLoad();
}

async function _bvLoad() {
  const qs = _bvQuery();
  const body = $('bv-body');
  _bvBusy = true;
  body.classList.add('bv-busy');
  body.setAttribute('aria-busy', 'true');
  try {
    _bvData = await api('GET', '/api/birdview' + (qs ? '?' + qs : ''));
  } catch (e) {
    _bvData = null;
    $('bv-subtitle').textContent = '';
    $('bv-kpis').innerHTML = '';
    $('bv-critical').innerHTML = `<div class="bv-state" role="alert">${esc(t('bv.load_error'))}<br><button type="button" class="bv-btn" data-on-click="_bvLoad()">${esc(t('bv.retry'))}</button></div>`;
    $('bv-projects').innerHTML = '';
    return;
  } finally {
    _bvBusy = false;
    body.classList.remove('bv-busy');
    body.removeAttribute('aria-busy');
  }
  _bvRender();
  if (_bvDrillPid) _bvDrill(_bvDrillPid, true);
}

/* Projekte nach Schnellfilter (Ampel bzw. „mit kritischen Aufgaben"). */
function _bvQuickProjects() {
  const ps = _bvData?.projects || [];
  if (_bvQuick === 'red' || _bvQuick === 'yellow') return ps.filter(p => p.status === _bvQuick);
  if (_bvQuick === 'critical') return ps.filter(p => p.critical > 0);
  return ps;
}

function _bvRender() {
  const d = _bvData, k = d.kpis;
  const stand = d.generated_at ? d.generated_at.slice(11, 16) : '';
  $('bv-subtitle').textContent = `${t('bv.updated', { time: stand })} · ${d.filtered ? t('bv.scoped') : t('bv.company_wide')}`;
  $('bv-reset').classList.toggle('hidden', !_bvFilterActive());

  const kpi = (id, n, label, cls, quick) => {
    if (!quick) {
      return `<div class="bv-kpi ${cls}"><span class="bv-kpi-n">${esc(String(n))}</span><span class="bv-kpi-l">${esc(label)}</span></div>`;
    }
    const on = _bvQuick === quick;
    return `<button type="button" class="bv-kpi is-btn ${cls}" aria-pressed="${on}" data-bv-quick="${quick}">` +
      `<span class="bv-kpi-n">${esc(String(n))}</span><span class="bv-kpi-l">${esc(label)}</span></button>`;
  };
  $('bv-kpis').innerHTML =
    kpi('open_projects', k.open_projects, t('bv.kpi_projects'), 'main') +
    kpi('open_tasks', k.open_tasks, t('bv.kpi_tasks'), 'main') +
    kpi('critical', k.critical, t('bv.kpi_critical'), 'crit', 'critical') +
    kpi('red', k.red_projects, t('bv.kpi_red'), 'crit', 'red') +
    kpi('yellow', k.yellow_projects, t('bv.kpi_yellow'), 'watch', 'yellow') +
    kpi('unassigned', k.unassigned, t('bv.kpi_unassigned'), 'quiet') +
    // Stunden in Budgetklärung (Issue #22)
    kpi('clarification', fmtHours(k.clarification_hours || 0) + ' h', t('bv.kpi_clarification'),
        (k.clarification_hours || 0) > 0.005 ? 'watch' : 'quiet');

  _bvRenderCritical();
  _bvRenderProjects();
}

function _bvRenderCritical() {
  const d = _bvData;
  const pstatus = Object.fromEntries(d.projects.map(p => [p.id, p.status]));
  let list = d.critical;
  if (_bvQuick === 'red' || _bvQuick === 'yellow') list = list.filter(c => pstatus[c.project_id] === _bvQuick);
  const box = $('bv-critical');
  if (!list.length) {
    box.innerHTML = `<p class="bv-state">${esc(t(_bvQuick ? 'bv.quick_empty' : 'bv.critical_empty'))}</p>`;
    return;
  }
  box.innerHTML = `<ul class="bv-list">${list.map(c => {
    const visible = _bvVisibleTask(c.id);
    const reason = _bvReason(c);
    const title = visible
      ? `<button type="button" class="bv-link" data-bv-task="${esc(c.id)}"><span class="bv-link-main">${esc(c.title || c.id)}</span></button>`
      : `<span class="bv-locked">${icon('lock', 13)}<span class="bv-link-main">${esc(c.title || c.id)}</span></span>`;
    return `<li>${title}` +
      `<span class="bv-sub"><button type="button" class="bv-link bv-sub-link" data-bv-pid="${esc(c.project_id)}">${esc(c.customer)} · ${esc(c.project)}</button>` +
      (c.role ? ` · ${roleAvatar(c.role, 'avatar-inline')}${esc(c.role === 'inbox' ? t('role.inbox') : (employees[c.role]?.name || c.role))}` : '') + `</span>` +
      `<span class="bv-sub">${icon('warning', 12)} ${esc(reason)}</span>` +
      `</li>`;
  }).join('')}</ul>`;
}

function _bvRenderProjects() {
  const all = _bvData.projects;
  const list = _bvQuickProjects();
  const shown = $('bv-shown');
  shown.textContent = (_bvQuick || _bvFilterActive()) && all.length !== list.length
    ? t('bv.shown_of', { n: list.length, m: all.length }) : '';
  const box = $('bv-projects');
  if (!all.length) {
    box.innerHTML = `<p class="bv-state">${esc(t('bv.projects_empty'))}</p>`;
    return;
  }
  if (!list.length) {
    box.innerHTML = `<div class="bv-state">${esc(t('bv.filter_empty'))}<br>` +
      `<button type="button" class="bv-linkbtn" data-on-click="_bvSetQuick('')">${esc(t('bv.filter_reset'))}</button></div>`;
    return;
  }
  box.innerHTML = `<div class="bv-table-wrap"><table class="bv-table"><thead><tr>` +
    `<th scope="col">${esc(t('bv.col_project'))}</th>` +
    `<th scope="col">${esc(t('bv.col_status'))}</th>` +
    `<th scope="col">${esc(t('bv.col_progress'))}</th>` +
    `<th scope="col" class="num">${esc(t('bv.col_forecast'))}</th>` +
    `<th scope="col" class="num">${esc(t('bv.col_open'))}</th>` +
    `<th scope="col" class="num">${esc(t('bv.col_critical'))}</th>` +
    `<th scope="col">${esc(t('bv.col_golive'))}</th></tr></thead><tbody>` +
    list.map(p => {
      const open = _bvDrillPid === p.id;
      return `<tr class="${open ? 'is-open' : ''}">` +
        `<td><button type="button" class="bv-link" data-bv-pid="${esc(p.id)}" ${open ? 'aria-current="true"' : ''}>` +
        `<span class="bv-link-main">${esc(p.name)}</span></button>` +
        `<div class="bv-sub">${esc(p.customer)}</div></td>` +
        `<td>${_bvStatusHtml(p.status)}</td>` +
        `<td class="bv-progress">${p.progress ? progressBarHtml(p.progress, { mini: true }) : ''}</td>` +
        `<td class="num">${_bvForecastHtml(p)}</td>` +
        `<td class="num">${p.open_tasks}</td>` +
        `<td class="num">${p.critical ? `<span class="bv-crit-n">${p.critical}</span>` : '0'}</td>` +
        `<td>${p.ref ? esc(fmtDate(p.ref)) + (p.days_to_golive !== null ? ` <span class="bv-sub">${esc(t('bv.days_to_golive', { n: p.days_to_golive }))}</span>` : '') : `<span class="bv-sub">${esc(t('bv.no_golive'))}</span>`}</td>` +
        `</tr>`;
    }).join('') +
    `</tbody></table></div>`;
}

/* Prognose gegen Projektbudget (Issue #21): „Prognose / Budget“, rot bei Überschreitung */
function _bvForecastHtml(p) {
  if (p.forecast === null || p.forecast === undefined) return '';
  const h = v => (parseFloat(v) || 0).toLocaleString(_locale(), { maximumFractionDigits: 1 });
  const has = p.budget !== null && p.budget !== undefined && p.budget !== '';
  const over = has && p.forecast > parseFloat(p.budget);
  return `<span class="${over ? 'bv-crit-n' : ''}" title="${esc(t(has ? 'bv.forecast_title' : 'bv.forecast_title_nb'))}">` +
    `${h(p.forecast)}${has ? ` / ${h(p.budget)}` : ''} h</span>`;
}

function _bvSetQuick(q) {
  _bvQuick = (q && _bvQuick !== q) ? q : '';   // zweiter Klick hebt auf
  if (_bvData) _bvRender();
}

/* Ticket ist für den Benutzer sichtbar, wenn es in der geladenen Aufgabenliste steht. */
function _bvVisibleTask(id) {
  return typeof tasks !== 'undefined' && tasks.some(x => x.id === id);
}

function _bvReason(c) {
  const key = 'golive.reason_' + c.reason;
  const txt = t(key, { date: c.forecast ? fmtDate(c.forecast) : '' });
  return txt === key ? c.reason : txt;       // Fallback: Code, falls kein Schlüssel existiert
}

/* Ampel mit Form + Farbe (DESIGN.md: Farbe nie allein). */
function _bvStatusHtml(s) {
  const map = {
    red:    ['warning',   'bv.st_red'],
    yellow: ['hourglass', 'bv.st_yellow'],
    green:  ['check',     'bv.st_green'],
    none:   [null,        'bv.st_none'],
  };
  const [ic, key] = map[s] || map.none;
  return `<span class="bv-status bv-status-${esc(s || 'none')}">${ic ? icon(ic, 12) : ''}${esc(t(key))}</span>`;
}

function _bvRiskLabel(risk, reason, forecast) {
  return reason ? _bvReason({ reason, forecast }) : t('bv.risk_' + risk);
}

/* Seitenpanel: Projekttickets. keepFocus = beim Aktualisieren nicht den Fokus verschieben. */
async function _bvDrill(pid, keepFocus) {
  const qs = _bvQuery();
  let r;
  try {
    r = await api('GET', `/api/birdview/project/${encodeURIComponent(pid)}` + (qs ? '?' + qs : ''));
  } catch (e) {
    _bvClosePanel(true);
    return;
  }
  const panel = $('bv-panel');
  const wasOpen = !panel.classList.contains('hidden');
  _bvDrillPid = pid;
  panel.classList.remove('hidden');
  $('bv-body').classList.add('has-panel');
  $('bv-panel-h').textContent = r.project.name;
  $('bv-panel-meta').innerHTML =
    `<span>${esc(r.project.customer)}</span>` +
    `<span>${_bvStatusHtml(r.project.status)}` +
    (r.project.ref ? ` · ${esc(t('bv.golive_on', { date: fmtDate(r.project.ref) }))}` : ` · ${esc(t('bv.no_golive'))}`) + `</span>` +
    `<button type="button" class="link-btn" data-on-click="openProjectPage('${escJs(r.project.customer)}','${escJs(r.project.name)}','overview')">${esc(t('pp.open_link'))}</button>`;
  const open = r.tasks.filter(x => x.status !== 'Erledigt' && x.status !== 'Zurückgestellt');
  const closed = r.tasks.filter(x => !open.includes(x));
  const row = x => {
    const vis = _bvVisibleTask(x.id);
    const head = vis
      ? `<button type="button" class="bv-link bv-task-title" data-bv-task="${esc(x.id)}"><span class="bv-link-main">${esc(x.title || x.id)}</span></button>`
      : `<span class="bv-locked bv-task-title">${icon('lock', 13)}<span>${esc(x.title || x.id)}</span></span>`;
    const risk = x.risk ? `<span class="bv-status bv-status-${esc(x.risk)}">${icon(x.risk === 'late' ? 'warning' : 'hourglass', 12)}${esc(_bvRiskLabel(x.risk, x.reason, x.forecast))}</span>` : '';
    return `<div class="bv-task">${head}${risk}` +
      `<div class="bv-task-meta">` +
      `<span>${esc(tStatus(x.status))}</span>` +
      `<span>${esc(tPrio(x.priority))}</span>` +
      `<span>${roleAvatar(x.role, 'avatar-inline')}${esc(x.role === 'inbox' ? t('role.inbox') : (employees[x.role]?.name || x.role))}</span>` +
      (x.due_date ? `<span>${esc(t('bv.due', { date: fmtDate(x.due_date) }))}</span>` : '') +
      (vis ? '' : `<span>${esc(t('bv.not_visible'))}</span>`) +
      `</div></div>`;
  };
  $('bv-panel-body').innerHTML =
    (open.length ? open.map(row).join('') : `<p class="bv-state">${esc(t('bv.drill_empty'))}</p>`) +
    (closed.length ? `<details class="bv-closed"><summary>${esc(t('bv.closed_tasks', { n: closed.length }))}</summary>${closed.map(row).join('')}</details>` : '');

  if (_bvData) _bvRenderProjects();
  if (!wasOpen && !keepFocus) {
    $('bv-panel-h').focus();
    _announce?.(t('bv.panel_opened', { name: r.project.name }));
  }
}

function _bvPanelOpen() {
  const p = $('bv-panel');
  return !!p && !p.classList.contains('hidden');
}

/* Schließt das Panel und gibt den Fokus an die auslösende Stelle zurück. */
function _bvClosePanel(silent) {
  if (!_bvPanelOpen() && silent) { _bvDrillPid = null; return; }
  _bvDrillPid = null;
  $('bv-panel').classList.add('hidden');
  $('bv-body').classList.remove('has-panel');
  if (_bvData) _bvRenderProjects();
  if (!silent) {
    const back = _bvTrigger && document.contains(_bvTrigger) ? _bvTrigger : $('bv-proj-h');
    back?.focus?.();
  }
  _bvTrigger = null;
}

/* Ticket öffnen: nur wenn für den Benutzer sichtbar; sonst bleibt es als gesperrt markiert. */
function _bvOpenTask(taskId) {
  if (_bvVisibleTask(taskId)) openModal(taskId);
}

function _bvExport() {
  const qs = _bvQuery();
  window.location = '/api/export/birdview' + (qs ? '?' + qs : '');
}

// Delegation: Kennzahl-Schnellfilter, Projekt- und Ticket-Links, auch nach Neurendern
document.addEventListener('click', e => {
  const root = e.target.closest?.('#birdview-view');
  if (!root) return;
  const q = e.target.closest('[data-bv-quick]');
  if (q) { _bvSetQuick(q.dataset.bvQuick); return; }
  const p = e.target.closest('[data-bv-pid]');
  if (p) { _bvTrigger = p; _bvDrill(p.dataset.bvPid); return; }
  const k = e.target.closest('[data-bv-task]');
  if (k) { _bvOpenTask(k.dataset.bvTask); }
});
