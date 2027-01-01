/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Meine Aufgaben: persönliche Ansicht in Wochen- oder Kundenbändern ──────
   Nur die Aufgaben EINES Mitarbeiters (Standard: der eigene, users.employee_role;
   umschaltbar für Disponenten). Zwei Anordnungen mit demselben Bauprinzip:
   links eine Leiste (Woche bzw. Kunde), rechts ein Raster, das nach Fensterbreite
   umbricht — „mehrere Spalten je Woche".

   Rein clientseitig aus dem tasks-Global (wie die Auslastungssicht), keine eigene
   API. Neu gerendert wird am Ende von renderBoard(): damit greifen Kundenfilter,
   Suche und jedes loadAll() hier automatisch mit.

   Ganz oben in der Wochenansicht steht „Zu planen": Aufgaben ohne Termin. Von
   dort in eine Woche ziehen setzt die Frist (Freitag der Woche), zurück nach
   „Zu planen" ziehen entfernt sie.

   Direkt in der Ansicht: Status schnell setzen (Popover) und — nur in der
   Wochenansicht — Ziehen zwischen Wochen. Die Frist rückt dabei auf denselben
   Wochentag der Zielwoche (Sa/So → Freitag, nie vor heute). Tastaturweg:
   Strg+↑/↓ um eine Woche, Zwilling zu Strg+←/→ auf dem Board. */

const _MT_WEEKS     = 8;                        // aktuelle Woche + 7 Folgewochen immer sichtbar
const _MT_DONE_DAYS = 14;                       // Erledigte nur aus diesem Rückblick
const _MT_STATUSES  = ['Neu', 'In Bearbeitung', 'Erledigt', 'Zurückgestellt'];

let _mtDragId   = null;
let _mtFocusId  = null;   // Kachel, die nach dem Neuzeichnen den Fokus zurückbekommt
// Personenwahl gilt bewusst nur bis zum nächsten Schließen der Ansicht (nicht
// am Konto gespeichert, s. _openMyTasks): "Meine Aufgaben" soll IMMER mit den
// eigenen Aufgaben starten. Vormals wurde die zuletzt gewählte Person dauerhaft
// server-seitig gemerkt — ein Disponent, der einmal kurz bei einem Kollegen
// nachsieht, landete danach bei jedem Öffnen wieder auf dessen Aufgaben statt
// den eigenen. Ein Zwischenstand setzte nur beim Seiten-Neuladen zurück, nicht
// beim erneuten Öffnen innerhalb derselben Sitzung — fühlte sich für Disponenten
// an wie ein hängengebliebener Filter.
let _mtSessionRole = null;

function _mtSettings() {
  const s = userSettings || {};
  const own = (currentUser && currentUser.employee_role) || '';
  let role = _mtSessionRole !== null ? _mtSessionRole : own;
  if (role && !employees[role]) role = own && employees[own] ? own : '';
  return {
    mode:       ['customer', 'calendar'].includes(s.myTasksMode) ? s.myTasksMode : 'week',
    calRange:   s.calRange === 'week' ? 'week' : 'month',
    role,
    showDone:   s.myTasksShowDone === true || s.myTasksShowDone === '1',
    showParked: s.myTasksShowParked === true || s.myTasksShowParked === '1',
  };
}

/* ── Öffnen / Schließen (Muster der übrigen Sonderansichten) ─────────────── */
function toggleMyTasksView() {
  $('mytasks-view').classList.contains('hidden') ? _openMyTasks() : _closeMyTasks();
}

function _openMyTasks() {
  // Jedes Öffnen startet garantiert beim eigenen Benutzer — eine Personenwahl
  // galt bisher für den Rest der Browser-Sitzung (nur ein Seiten-Neuladen setzte
  // zurück), was wie ein hängengebliebener Filter wirkte.
  _mtSessionRole = null;
  $('board').classList.add('hidden');
  $('followup-bar')?.classList.add('hidden');
  $('workload-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('project-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('mytasks-view').classList.remove('hidden');
  _mtRenderPersonSelect();
  _renderMyTasks();
}

function _closeMyTasks() {
  $('mytasks-view').classList.add('hidden');
  $('birdview-view').classList.add('hidden');
  _mtClosePopover();
  $('board').classList.remove('hidden');
  _renderFollowupBar();
}

function _mtVisible() {
  const v = $('mytasks-view');
  return v && !v.classList.contains('hidden');
}

/* ── Steuerelemente ──────────────────────────────────────────────────────── */
function _mtRenderPersonSelect() {
  const sel = $('mt-person');
  const cfg = _mtSettings();
  const emps = Object.values(employees || {})
    .filter(e => e.role && e.role !== 'inbox')
    .sort((a, b) => (a.name || a.role).localeCompare(b.name || b.role, _locale()));
  const own = (currentUser && currentUser.employee_role) || '';
  sel.innerHTML = `<option value="">${esc(t('mt.person_pick'))}</option>`
    + emps.map(e => `<option value="${esc(e.role)}">${esc(e.name || e.role)}${e.role === own ? ' ' + esc(t('mt.person_me')) : ''}</option>`).join('');
  sel.value = cfg.role;
  sel.classList.toggle('mt-person-empty', !cfg.role);
}

function mtSetPerson(role) {
  _mtSessionRole = role;
  $('mt-person').classList.toggle('mt-person-empty', !role);
  _renderMyTasks();
}

function mtSetMode(mode) {
  _saveUserSetting('myTasksMode', mode);
  _renderMyTasks();
}

function mtToggle(key, on) {
  _saveUserSetting(key, on ? '1' : '0');
  _renderMyTasks();
}

/* ── Daten ───────────────────────────────────────────────────────────────── */
function _mtIsoToday() { return _wlFmtIso(new Date()); }

function _mtTasks(cfg) {
  const today    = _mtIsoToday();
  const doneFrom = _wlFmtIso(new Date(Date.now() - _MT_DONE_DAYS * 86400000));
  const custQ    = $('filter-customer')?.value.trim() || '';
  const q        = ($('search')?.value || '').trim().toLowerCase();
  return tasks.filter(task => {
    if (task.role !== cfg.role) return false;
    if (task.status === 'Erledigt') {
      if (!cfg.showDone) return false;
      if ((task.updated_at || '').slice(0, 10) < doneFrom) return false;
    }
    if (task.status === 'Zurückgestellt' && !cfg.showParked) return false;
    if (!_customerMatch(task, custQ)) return false;
    if (q && !_textMatch(task, q)) return false;
    return true;
  }).map(task => ({
    task,
    overdue: !!task.due_date && task.due_date < today && task.status !== 'Erledigt',
  }));
}

function _mtSort(a, b) {
  const da = a.task.due_date || '9999', db = b.task.due_date || '9999';
  if (da !== db) return da < db ? -1 : 1;
  const pa = PRIO_RANK[a.task.priority] ?? 9, pb = PRIO_RANK[b.task.priority] ?? 9;
  return pa - pb;
}

function _mtOpen(list) {
  return list.filter(x => x.task.status !== 'Erledigt' && x.task.status !== 'Zurückgestellt');
}

/* Offener Restaufwand (Issue #26) — nicht der volle Aufwand: Gebuchtes ist erledigt. */
function _mtHours(list) {
  return _mtOpen(list).reduce((s, x) => s + taskFigures(x.task).remaining, 0);
}

/* Wochenbänder: Überfällig, dann aktuelle + 7 Wochen (immer), danach nur belegte. */
function _mtWeeks(items) {
  const monday0 = _wlWeekStart(new Date());
  const byWeek  = new Map();
  const overdue = [];
  const plan = [];
  for (const it of items) {
    if (!it.task.due_date) { plan.push(it); continue; }
    if (it.overdue) { overdue.push(it); continue; }
    const key = _wlFmtIso(_wlWeekStart(new Date(it.task.due_date + 'T00:00:00')));
    if (!byWeek.has(key)) byWeek.set(key, []);
    byWeek.get(key).push(it);
  }
  // „Zu planen" steht immer ganz oben — auch leer, weil es zugleich das Ablageziel
  // ist, um einen Termin wieder zu entfernen.
  const lanes = [{ kind: 'plan', items: plan.sort(_mtSort) }];
  if (overdue.length) lanes.push({ kind: 'overdue', items: overdue.sort(_mtSort) });
  const keys = new Set();
  for (let i = 0; i < _MT_WEEKS; i++) {
    const d = new Date(monday0); d.setDate(d.getDate() + 7 * i);
    keys.add(_wlFmtIso(d));
  }
  for (const k of byWeek.keys()) keys.add(k);
  [...keys].sort().forEach(k => {
    if (k < _wlFmtIso(monday0)) return;   // vergangene Wochen stehen unter „Überfällig"
    lanes.push({ kind: 'week', week: k, current: k === _wlFmtIso(monday0),
                 items: (byWeek.get(k) || []).sort(_mtSort) });
  });
  return { lanes, planN: plan.length };
}

function _mtCustomers(items) {
  const by = new Map();
  for (const it of items) {
    const k = it.task.customer || '';
    if (!by.has(k)) by.set(k, []);
    by.get(k).push(it);
  }
  const lanes = [...by.entries()].map(([name, list]) => ({
    kind: 'customer', name, items: list.sort(_mtSort),
    first: list.map(x => x.task.due_date).filter(Boolean).sort()[0] || '',
  }));
  lanes.sort((a, b) => {
    if (!a.name !== !b.name) return a.name ? -1 : 1;          // „Ohne Kunde" zuletzt
    const fa = a.first || '9999', fb = b.first || '9999';
    if (fa !== fb) return fa < fb ? -1 : 1;
    return a.name.localeCompare(b.name, _locale());
  });
  return lanes;
}

/* ── Darstellung ─────────────────────────────────────────────────────────── */
function _mtCustColor(name) {
  return name ? (customers.find(c => c.name === name)?.color || '') : '';
}

function _mtDueLabel(iso) {
  if (!iso) return '';
  const d = new Date(iso + 'T00:00:00');
  const wd = d.toLocaleDateString(_locale(), { weekday: 'short' });
  return `${wd} ${fmtDate(iso).slice(0, 6)}`;
}

function _mtTile(it, mode) {
  const task = it.task;
  const sc   = statusClass(task.status);
  const cust = _mtCustColor(task.customer);
  const fig  = taskFigures(task);
  const rem  = fig.remaining_source === 'derived' ? fig.effort - fig.actual : fig.remaining;
  const parent = task.parent_task_id ? tasks.find(x => x.id === task.parent_task_id) : null;
  const effort = task.estimated_hours
    ? `<span class="mt-effort${rem < 0 ? ' over' : ''}" title="${esc(t('board.est_title'))}">${esc(rem < 0
        ? t('mt.over_budget', { h: fmtHours(-rem) })
        : t('mt.remaining', { rem: fmtHours(rem), total: fmtHours(task.estimated_hours) }))}</span>`
    : '';
  const due = task.due_date
    ? `<span class="mt-due${it.overdue ? ' overdue' : ''}">${icon('calendar', 12)}${esc(_mtDueLabel(task.due_date))}</span>`
    : `<span class="mt-due mt-due-none">${esc(t('mt.no_due'))}</span>`;
  const ctx = mode === 'customer'
    ? (task.project ? `<span class="mt-project">${icon('folder', 12)}${esc(task.project)}</span>` : '')
    : (task.customer ? `<span class="card-customer mt-cust"${cust ? ` style="--cust:${esc(cust)}"` : ''}>${esc(task.customer)}</span>` : '');
  const flags = goliveBadgeHtml(task.id)
              + (task.waiting_for_customer ? `<span class="card-wfc-badge">${icon('hourglass', 12)}${esc(t('board.badge_waiting_customer'))}</span>` : '')
              + (task.manual_planning ? `<span class="card-mp-badge">${icon('pin', 12)}${esc(t('board.badge_manual_planning'))}</span>` : '')
              + changeRequestBadgeHtml(task)
              + depBlockedBadgeHtml(task)
              + seriesBadgeHtml(task);
  const draggable = (mode === 'week' || mode === 'calendar') && task.status !== 'Erledigt' && !task.recurring;
  return `<article class="mt-tile mt-st-${sc}" data-id="${esc(task.id)}" data-priority="${esc(task.priority || '')}"
      tabindex="0" role="button" aria-label="${esc(t('mt.tile_al', { title: task.title || '', due: task.due_date ? fmtDate(task.due_date) : t('mt.no_due'), status: tStatus(task.status) }))}"
      ${draggable ? 'draggable="true"' : ''}>
    <div class="mt-row1">
      <span class="mt-ticket">${task.ticket_id ? esc(task.ticket_id) : (parent ? `↳ ${esc(parent.ticket_id || parent.title)}` : '')}</span>
      <button type="button" class="status-badge ${sc} mt-status" aria-haspopup="true"
        title="${esc(t('mt.status_change'))}" data-mt-status="${esc(task.id)}">${esc(tStatus(task.status))}</button>
    </div>
    <div class="mt-title-row">
      <span class="prio-dot"></span><span class="prio-warn-icon">${icon('warning', 12)}</span>
      <span class="mt-title">${esc(task.title || '')}</span>
    </div>
    ${flags ? `<div class="mt-flags">${flags}</div>` : ''}
    ${ctx ? `<div class="mt-ctx">${ctx}</div>` : ''}
    <div class="mt-meta">${effort || '<span></span>'}<span class="mt-meta-right">${roleAvatar(task.role, 'avatar-card')}${due}</span></div>
  </article>`;
}

function _mtLaneHead(lane, cfg) {
  if (lane.kind === 'plan') {
    return `<div class="mt-rail-title">${icon('calendarPlus', 14)}${esc(t('mt.plan'))}</div>
      <div class="mt-rail-meta">${esc(lane.items.length
        ? t('mt.count_hours', { n: lane.items.length, h: fmtHours(_mtHours(lane.items)) })
        : t('mt.plan_none'))}</div>`;
  }
  if (lane.kind === 'overdue') {
    return `<div class="mt-rail-title">${icon('warning', 14)}${esc(t('mt.overdue'))}</div>
      <div class="mt-rail-meta">${esc(t('mt.count_hours', { n: lane.items.length, h: fmtHours(_mtHours(lane.items)) }))}</div>`;
  }
  if (lane.kind === 'customer') {
    const col = _mtCustColor(lane.name);
    const chip = lane.name
      ? `<span class="card-customer mt-rail-cust"${col ? ` style="--cust:${esc(col)}"` : ''} title="${esc(lane.name)}">${esc(lane.name)}</span>`
      : `<span class="mt-rail-title">${esc(t('mt.no_customer'))}</span>`;
    return `${chip}
      <div class="mt-rail-meta">${esc(t('mt.count_hours', { n: lane.items.length, h: fmtHours(_mtHours(lane.items)) }))}</div>
      ${lane.first ? `<div class="mt-rail-meta">${esc(t('mt.first_due', { date: fmtDate(lane.first) }))}</div>` : ''}`;
  }
  // Woche
  const mon = new Date(lane.week + 'T00:00:00');
  const sun = new Date(mon); sun.setDate(sun.getDate() + 6);
  const span = `${fmtDate(_wlFmtIso(mon)).slice(0, 6)}–${fmtDate(_wlFmtIso(sun)).slice(0, 6)}`;
  const capHtml = _mtWeekCapHtml(cfg.role, lane.week);
  return `<div class="mt-rail-title">${esc(t('mt.kw', { n: _wlIsoWeekNo(mon) }))}${lane.current ? `<span class="mt-now">${esc(t('mt.this_week'))}</span>` : ''}</div>
    <div class="mt-rail-meta">${esc(span)}${lane.items.length ? ' · ' + esc(t('mt.count', { n: lane.items.length })) : ''}</div>
    ${capHtml}`;
}

/* Kapazitätspille einer Woche — geteilt von der Wochenansicht und den
   Wochenzeilen des Kalenders, damit beide dieselbe Zahl nennen. Kapazität
   tagesgenau über genau diese Woche, abzüglich Abwesenheiten; die laufende
   Woche beginnt bei heute, sonst zählte vergangene Kapazität mit. */
/* Kapazitätspille einer Woche. Die Stunden kommen NICHT aus den Kacheln der Woche (die
   stehen nach Frist), sondern aus der Tagesplanung aller offenen Aufgaben der Person —
   dieselbe Rechnung wie die Auslastungssicht (workload.js _wlTaskHours, Issue #26). */
function _mtWeekCapHtml(role, weekIso) {
  const sun = new Date(weekIso + 'T00:00:00'); sun.setDate(sun.getDate() + 6);
  const bis = _wlFmtIso(sun);
  const heute = _mtIsoToday();
  if (bis < heute) return '';
  const von = weekIso < heute ? heute : weekIso;
  const hours = tasks.filter(x => x.role === role && x.status !== 'Erledigt' && x.status !== 'Zurückgestellt')
    .reduce((sum, x) => sum + _wlTaskHours(x, 'week', { von, end: bis }, heute), 0);
  const cap = _netCapWindow(employees[role], von, bis, _absencesFor(role));
  const abw = _absentDaySum(employees[role], _absencesFor(role), von, bis);
  if (cap > 0) {
    const pct = Math.min(100, Math.round(hours / cap * 100));
    const over = hours > cap + 1e-6;
    return `<span class="col-cap mt-cap${over ? ' col-cap-over' : ''}" style="--cap-pct:${pct}%"
      title="${esc(t('mt.cap_title', { h: fmtHours(hours), cap: fmtHours(cap) })
        + (abw > 0 ? '\n' + t('mt.cap_absent', { d: fmtHours(abw) }) : '')
        + _calLossTip(employees[role], _absencesFor(role), von, bis))}">${esc(fmtHours(hours))} / ${esc(fmtHours(cap))} h</span>`;
  }
  if (abw > 0) {
    // Ganze Woche abwesend: keine Kapazität, aber das ist ein Befund und kein
    // fehlender Stammdatensatz — deshalb benannt statt leer.
    return `<span class="col-cap mt-cap col-cap-unknown"
      title="${esc(t('mt.cap_absent', { d: fmtHours(abw) }))}">${esc(t('mt.cap_away'))}</span>`;
  }
  return hours ? `<span class="mt-rail-meta">${esc(fmtHours(hours))} h</span>` : '';
}

function _renderMyTasks() {
  if (!_mtVisible()) return;
  const cfg  = _mtSettings();
  const body = $('mt-body');
  document.querySelectorAll('#mt-mode button').forEach(b => {
    const on = b.dataset.mode === cfg.mode;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  $('mt-show-done').checked   = cfg.showDone;
  $('mt-show-parked').checked = cfg.showParked;

  if (!cfg.role) {
    $('mt-summary').textContent = '';
    body.innerHTML = `<div class="mt-empty">${icon('rows', 28)}
      <p class="mt-empty-title">${esc(t('mt.empty_person'))}</p>
      <p class="mt-empty-sub">${esc(t('mt.empty_person_hint'))}</p></div>`;
    return;
  }

  const items = _mtTasks(cfg);
  const open  = _mtOpen(items);
  const overdueN = items.filter(x => x.overdue).length;
  const planN = _mtOpen(items).filter(x => !x.task.due_date).length;
  const lanes = cfg.mode === 'customer' ? _mtCustomers(items) : _mtWeeks(items).lanes;

  $('mt-summary').innerHTML = esc(t('mt.summary', { n: open.length, h: fmtHours(_mtHours(items)) }))
    + (overdueN ? ` · <span class="mt-sum-over">${esc(t('mt.summary_overdue', { n: overdueN }))}</span>` : '')
    + (planN ? ` · ${esc(t('mt.summary_plan', { n: planN }))}` : '');

  // Der Kalender zeigt auch ohne Aufgaben etwas (Abwesenheiten, Ablageziele) —
  // deshalb vor dem Leerzustand.
  if (cfg.mode === 'calendar') { _renderCalendar(cfg, items); _mtRestoreFocus(body); return; }

  if (!items.length) {
    const custQ = $('filter-customer')?.value.trim() || '';
    const q     = ($('search')?.value || '').trim();
    const filtered = custQ || q;
    body.innerHTML = `<div class="mt-empty">${icon('check', 28)}
      <p class="mt-empty-title">${esc(filtered ? t('mt.empty_filtered', { q: custQ || q }) : t('mt.empty_none'))}</p>
      ${filtered ? `<button type="button" class="mt-link" data-on-click="clearAllFilters()">${esc(t('mt.clear_filters'))}</button>` : ''}</div>`;
    return;
  }

  body.innerHTML = lanes.map(lane => {
    const cls = lane.kind === 'overdue' ? ' mt-lane-overdue'
              : lane.kind === 'plan' ? ' mt-lane-plan' + (lane.items.length ? '' : ' mt-lane-free')
              : (lane.current ? ' mt-lane-current' : '')
              + (lane.kind === 'week' && !lane.items.length ? ' mt-lane-free' : '');
    // Ablageziele: jede Woche und „Zu planen" (data-week="" = Termin entfernen)
    const drop = lane.kind === 'week' ? ` data-week="${esc(lane.week)}"`
               : lane.kind === 'plan' ? ' data-week=""' : '';
    const tiles = lane.items.length
      ? lane.items.map(it => _mtTile(it, cfg.mode)).join('')
      : `<div class="mt-free">${esc(t(lane.kind === 'plan' ? 'mt.plan_free' : 'mt.free'))}</div>`;
    return `<section class="mt-lane${cls}"${drop}>
      <div class="mt-rail">${_mtLaneHead(lane, cfg)}</div>
      <div class="mt-grid">${tiles}</div>
    </section>`;
  }).join('');

  _mtRestoreFocus(body);
}

function _mtRestoreFocus(body) {
  if (!_mtFocusId) return;
  body.querySelector(`.mt-tile[data-id="${CSS.escape(_mtFocusId)}"], .cal-chip[data-id="${CSS.escape(_mtFocusId)}"]`)?.focus();
  _mtFocusId = null;
}

/* ── Frist verschieben (Ziehen + Tastatur) ───────────────────────────────── */
function _mtTargetDate(task, weekIso) {
  // Ohne bisherigen Termin: Freitag der Zielwoche — eine Frist heißt „bis Ende der
  // Woche", nicht „am Montag". Sonst derselbe Wochentag, Sa/So → Freitag.
  const idx = task.due_date
    ? Math.min(4, (new Date(task.due_date + 'T00:00:00').getDay() + 6) % 7)   // Mo=0 … Fr=4
    : 4;
  const d = new Date(weekIso + 'T00:00:00');
  d.setDate(d.getDate() + idx);
  const iso = _wlFmtIso(d);
  const today = _mtIsoToday();
  return iso < today ? today : iso;
}

function _mtMoveTo(id, weekIso) {
  const task = tasks.find(x => x.id === id);
  if (!task) return;
  // weekIso === '' → nach „Zu planen" gezogen: Termin entfernen
  return _mtSetDue(id, weekIso ? _mtTargetDate(task, weekIso) : '');
}

/* Frist setzen — optimistisch, mit Rücksprung bei Fehler. Gemeinsamer Kern für
   das Ziehen zwischen Wochen und auf einen Kalendertag. `hint` hängt einen
   Zusatz an die Erfolgsmeldung (z.B. „kein Arbeitstag"). */
async function _mtSetDue(id, neu, hint) {
  const task = tasks.find(x => x.id === id);
  if (!task) return;
  if (neu === (task.due_date || '') || seriesFixed(task)) return;
  const alt = task.due_date;
  task.due_date = neu;                 // optimistisch — die Kachel springt sofort ins Band
  _mtFocusId = id;
  _renderMyTasks();
  const res = await api('PUT', `/api/tasks/${encodeURIComponent(id)}`, { due_date: neu });
  if (!apiOk(res)) {
    task.due_date = alt;
    _mtFocusId = id;
    _renderMyTasks();
    if (res.code === 'dep_order') showToast(depOrderText(res));
    else reportFail(res, 'mt.err_move');
    _mtFlash(id);
    return;
  }
  showToast((neu ? t('mt.moved', { date: fmtDate(neu) }) : t('mt.unplanned')) + (hint ? ' ' + hint : ''), 'ok');
  // loadAll() zeichnet die Ansicht ein zweites Mal neu — ohne erneute Markierung
  // wäre der Tastaturfokus danach weg und Strg+Pfeil liefe ins Leere.
  _mtFocusId = id;
  await loadAll();
  depMovedToast(res);
}

function _mtShiftWeek(id, delta) {
  const task = tasks.find(x => x.id === id);
  if (!task || task.status === 'Erledigt') return;
  // Ohne Termin: Strg+↓ plant in die aktuelle Woche ein, Strg+↑ tut nichts.
  if (!task.due_date) { if (delta > 0) _mtMoveTo(id, _wlFmtIso(_wlWeekStart(new Date()))); return; }
  const base = task.due_date < _mtIsoToday() ? new Date() : new Date(task.due_date + 'T00:00:00');
  const mon  = _wlWeekStart(base);
  mon.setDate(mon.getDate() + 7 * delta);
  _mtMoveTo(id, _wlFmtIso(mon));
}

function _mtFlash(id) {
  const el = document.querySelector(`.mt-tile[data-id="${CSS.escape(id)}"]`);
  if (!el) return;
  el.classList.add('save-failed');
  setTimeout(() => el.classList.remove('save-failed'), 1600);
}

/* ── Status schnell setzen ───────────────────────────────────────────────── */
function _mtOpenPopover(btn) {
  _mtClosePopover();
  const id   = btn.dataset.mtStatus;
  const task = tasks.find(x => x.id === id);
  if (!task) return;
  const pop = document.createElement('div');
  pop.className = 'mt-pop';
  pop.id = 'mt-pop';
  pop.setAttribute('role', 'menu');
  pop.innerHTML = _MT_STATUSES.map(s =>
    `<button type="button" role="menuitemradio" aria-checked="${s === task.status}" data-st="${esc(s)}"
       class="${s === task.status ? 'current' : ''}"><span class="status-badge ${statusClass(s)}">${esc(tStatus(s))}</span></button>`
  ).join('');
  document.body.appendChild(pop);
  const r = btn.getBoundingClientRect();
  const w = pop.offsetWidth;
  pop.style.top  = `${r.bottom + 6 + window.scrollY}px`;
  pop.style.left = `${Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w))}px`;
  pop.dataset.for = id;
  btn.setAttribute('aria-expanded', 'true');
  pop.querySelector('button.current, button')?.focus();
  pop.addEventListener('click', e => {
    const b = e.target.closest('button[data-st]');
    if (b) _mtSetStatus(id, b.dataset.st);
  });
  pop.addEventListener('keydown', e => {
    const items = [...pop.querySelectorAll('button')];
    const i = items.indexOf(document.activeElement);
    if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1) % items.length].focus(); }
    if (e.key === 'ArrowUp')   { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
    if (e.key === 'Escape')    { e.stopPropagation(); _mtClosePopover(true); }
    if (e.key === 'Tab')       { _mtClosePopover(); }
  });
}

function _mtClosePopover(refocus) {
  const pop = $('mt-pop');
  if (!pop) return false;
  const id = pop.dataset.for;
  pop.remove();
  const btn = document.querySelector(`[data-mt-status="${CSS.escape(id || '')}"]`);
  btn?.setAttribute('aria-expanded', 'false');
  if (refocus) btn?.focus();
  return true;
}

async function _mtSetStatus(id, status) {
  _mtClosePopover();
  const task = tasks.find(x => x.id === id);
  if (!task || task.status === status) return;
  const alt = task.status;
  task.status = status;
  if (status === 'Erledigt') task.updated_at = new Date().toISOString();
  _mtFocusId = id;
  _renderMyTasks();
  const res = await apiPutTask(id, { status });
  if (!apiOk(res)) {
    task.status = alt;
    _mtFocusId = id;
    _renderMyTasks();
    reportFail(res, 'mt.err_status');
    _mtFlash(id);
    return;
  }
  const cfg = _mtSettings();
  const weg = (status === 'Erledigt' && !cfg.showDone) || (status === 'Zurückgestellt' && !cfg.showParked);
  showToast(weg ? t('mt.status_hidden', { status: tStatus(status) }) : t('mt.status_set', { status: tStatus(status) }), 'ok');
  loadAll();
}

/* ── Ereignisse (einmal am Container, überlebt jedes Neuzeichnen) ─────────── */
(function _mtWire() {
  const body = $('mt-body');
  if (!body) return;

  body.addEventListener('click', e => {
    const st = e.target.closest('[data-mt-status]');
    if (st) { e.stopPropagation(); ($('mt-pop')?.dataset.for === st.dataset.mtStatus) ? _mtClosePopover() : _mtOpenPopover(st); return; }
    if (_calClick(e)) return;
    const tile = e.target.closest('.mt-tile, .cal-chip, .cal-sched-bar');
    if (tile?.dataset.day && openSeriesDay(tile.dataset.id, tile.dataset.day, Number(tile.dataset.hours))) return;
    if (tile) openModal(tile.dataset.id);
  });

  body.addEventListener('keydown', e => {
    const tile = e.target.closest('.mt-tile, .cal-chip');
    if (!tile || e.target.closest('[data-mt-status]')) return;
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openModal(tile.dataset.id); return; }
    if (_mtSettings().mode === 'calendar') { _calKey(e, tile.dataset.id); return; }
    if ((e.ctrlKey || e.metaKey) && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      if (_mtSettings().mode !== 'week') return;
      e.preventDefault();
      _mtShiftWeek(tile.dataset.id, e.key === 'ArrowDown' ? 1 : -1);
    }
  });

  body.addEventListener('dragstart', e => {
    const tile = e.target.closest('.mt-tile[draggable="true"], .cal-chip[draggable="true"]');
    if (!tile) return;
    _mtDragId = tile.dataset.id;
    tile.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', _mtDragId);
  });
  body.addEventListener('dragend', () => {
    _mtDragId = null;
    body.querySelectorAll('.dragging, .mt-drop').forEach(el => el.classList.remove('dragging', 'mt-drop'));
  });
  body.addEventListener('dragover', e => {
    if (!_mtDragId) return;
    const lane = e.target.closest('.mt-lane[data-week], [data-day]');
    body.querySelectorAll('.mt-drop').forEach(el => { if (el !== lane) el.classList.remove('mt-drop'); });
    if (!lane) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    lane.classList.add('mt-drop');
  });
  body.addEventListener('drop', e => {
    const day = e.target.closest('[data-day]');
    if (day) {
      body.querySelectorAll('.mt-drop').forEach(el => el.classList.remove('mt-drop'));
      if (!_mtDragId) return;
      e.preventDefault();
      _calDropOn(_mtDragId, day.dataset.day);
      return;
    }
    const lane = e.target.closest('.mt-lane[data-week]');
    const id = _mtDragId;
    if (lane && lane.dataset.week === '' && !tasks.find(x => x.id === id)?.due_date) {
      body.querySelectorAll('.mt-drop').forEach(el => el.classList.remove('mt-drop'));
      return;   // war schon ungeplant
    }
    body.querySelectorAll('.mt-drop').forEach(el => el.classList.remove('mt-drop'));
    if (!lane || !id) return;
    e.preventDefault();
    _mtMoveTo(id, lane.dataset.week);
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('#mt-pop') && !e.target.closest('[data-mt-status]')) _mtClosePopover();
  });
  window.addEventListener('resize', () => _mtClosePopover());
  window.addEventListener('scroll', () => _mtClosePopover(), true);
})();
