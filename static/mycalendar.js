/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Meine Aufgaben: Kalender (dritte Anordnung neben Woche und Kunde) ───────
   Echte Tageszellen, Monat oder Woche umschaltbar. Die Aufgabenauswahl kommt
   unverändert aus _mtTasks() (Person, Kunden-/Freitextsuche, Häkchen), das
   Neuzeichnen hängt wie die übrigen Anordnungen am Ende von renderBoard().

   Monat und Woche teilen EINE Tageszelle (_calDay) — sie unterscheiden sich in
   Größe und Dichte, nicht in der Logik: im Monat kompakte Chips (max. 3, dann
   „+n" → Woche dieses Tages), in der Woche die vollen Kacheln aus mytasks.js.

   Über jeder Wochenzeile liegt — nur wenn belegt — das Team-Band: wer aus dem
   Kollegium an diesem Tag fehlt. Die Abwesenheit der angezeigten Person selbst
   steht als Balken oben in der Zelle; nebeneinanderliegende Tage stoßen
   aneinander und lesen sich als durchgehender Balken, halbe Tage füllen die
   halbe Breite (vormittags links, nachmittags rechts).

   Ziehen: eine Aufgabe auf einen Tag ziehen setzt die Frist auf GENAU diesen
   Tag (anders als in der Wochenansicht, wo ein Wochentag gehalten wird). Tage
   vor heute sind kein Ablageziel. „Zu planen" entfernt den Termin.
   Tastatur: Strg+←/→ ein Tag, Strg+↑/↓ eine Woche.

   Abwesenheiten: das absences-Global deckt nur das Standardfenster des Boards
   ab (heute −7 … +120 Tage) und speist die Kapazität — es wird hier NIE
   überschrieben. Liegt der sichtbare Zeitraum außerhalb, lädt der Kalender
   ihn in einen eigenen Cache nach. */

const _CAL_CHIPS = 3;           // Chips je Tag in der Monatsansicht, danach „+n"
const _CAL_TEAM  = 3;           // Kürzel je Tag im Team-Band, danach „+n"
const _CAL_WIN_PAST   = 7;      // Spiegel von routes._ABSENCE_PAST_DAYS
const _CAL_WIN_FUTURE = 120;    // Spiegel von routes._ABSENCE_FUTURE_DAYS

// Angezeigter Zeitraum gilt nur für die Sitzung — ein gespeicherter Monat wäre
// beim nächsten Anmelden falsch (gleiche Begründung wie _mtSessionRole).
let _calAnchor = null;
const _calAbsCache = {};        // 'von|bis' → [abwesenheit] | 'loading'
const _calGapCache = {};        // rolle → [{task_id, ticket_id, title, unscheduled, …}] (nicht vollständig verplant)
const _calSchedCache = {};      // 'rolle|von|bis' → [task_day_allocations-Zeile] | 'loading'

function _calAnchorDate() {
  return _calAnchor ? new Date(_calAnchor + 'T00:00:00') : new Date();
}

/* ── Steuerung ──────────────────────────────────────────────────────────── */
function calSetRange(range) {
  _saveUserSetting('calRange', range);
  _renderMyTasks();
}

function calStep(delta) {
  const cfg = _mtSettings();
  const d = _calAnchorDate();
  if (cfg.calRange === 'week') d.setDate(d.getDate() + 7 * delta);
  else { d.setDate(1); d.setMonth(d.getMonth() + delta); }
  _calAnchor = _wlFmtIso(d);
  _renderMyTasks();
}

function calToday() {
  _calAnchor = null;
  _renderMyTasks();
}

/* Sichtbare Tage: Monat = Mo vor dem 1. bis So nach dem Letzten, Woche = Mo–So. */
function _calDays(cfg) {
  const a = _calAnchorDate();
  let von, bis;
  if (cfg.calRange === 'week') {
    von = _wlWeekStart(a);
    bis = new Date(von); bis.setDate(bis.getDate() + 6);
  } else {
    von = _wlWeekStart(new Date(a.getFullYear(), a.getMonth(), 1));
    const letzter = new Date(a.getFullYear(), a.getMonth() + 1, 0);
    bis = _wlWeekStart(letzter); bis.setDate(bis.getDate() + 6);
  }
  const tage = [];
  for (const d = new Date(von); d <= bis; d.setDate(d.getDate() + 1)) tage.push(_wlFmtIso(d));
  return { tage, month: a.getMonth() };
}

/* Abwesenheiten für den sichtbaren Zeitraum: aus dem Global, solange er im
   Standardfenster liegt, sonst aus dem Cache (wird bei Bedarf nachgeladen). */
function _calAbsences(von, bis) {
  const h = new Date();
  const winVon = _wlFmtIso(new Date(h.getFullYear(), h.getMonth(), h.getDate() - _CAL_WIN_PAST));
  const winBis = _wlFmtIso(new Date(h.getFullYear(), h.getMonth(), h.getDate() + _CAL_WIN_FUTURE));
  if (von >= winVon && bis <= winBis) return absences || [];
  const key = `${von}|${bis}`;
  const hit = _calAbsCache[key];
  if (Array.isArray(hit)) return hit;
  if (hit !== 'loading') {
    _calAbsCache[key] = 'loading';
    api('GET', `/api/absences?from=${von}&to=${bis}`).then(res => {
      _calAbsCache[key] = (apiOk(res) && Array.isArray(res.items)) ? res.items : [];
      if (_mtVisible() && _mtSettings().mode === 'calendar') _renderMyTasks();
    });
  }
  return [];
}

/* Tagesgenaue Verplanung (seit v2.154, `task_day_allocations`) für den sichtbaren
   Zeitraum — eigener, pro Rolle/Fenster lazy geladener Cache (kein globales
   Vorab-Fenster wie bei den Abwesenheiten, da serverseitig nur für die gezeigte
   Rolle abgefragt wird). Seit 2.155 füllt der Scheduler Tage auf — an einem Tag
   können also MEHRERE Aufgaben derselben Rolle liegen, jede mit ihrem Stundenanteil. */
/* „Planung neu berechnen" wirkt auf die ANGEZEIGTE Person — die eigene Spalte darf
   jeder neu planen, eine fremde nur ein Admin (Server prüft dasselbe). */
function _calMayRebuild(role) {
  if (!role || role === 'inbox' || !employees[role]) return false;
  return role === (currentUser.employee_role || '') || !!currentUser.is_admin;
}

function _calSchedReset() { Object.keys(_calSchedCache).forEach(k => delete _calSchedCache[k]); }

function _calSchedule(von, bis, role) {
  if (!role) return [];
  const key = `${role}|${von}|${bis}`;
  const hit = _calSchedCache[key];
  if (Array.isArray(hit)) return hit;
  if (hit !== 'loading') {
    _calSchedCache[key] = 'loading';
    api('GET', `/api/task-schedule?from=${von}&to=${bis}&role=${encodeURIComponent(role)}`).then(res => {
      _calSchedCache[key] = (apiOk(res) && Array.isArray(res.items)) ? res.items : [];
      _calGapCache[role] = (apiOk(res) && Array.isArray(res.gaps)) ? res.gaps : [];
      if (_mtVisible() && _mtSettings().mode === 'calendar') _renderMyTasks();
    });
  }
  return [];
}

/* Welcher Teil des Tages fehlt: 'full' | 'am' | 'pm' | '' (Spiegel von
   _absenceFactor, aber mit Lage statt Anteil — der Balken braucht die Seite). */
function _calPart(iso, a) {
  if (!(a.start_date <= iso && iso <= a.end_date)) return '';
  if (iso === a.start_date && a.start_half === 'pm') return 'pm';
  if (iso === a.end_date && a.end_half === 'am') return 'am';
  return 'full';
}

function _calDayAbs(iso, list) {
  let am = false, pm = false, first = null;
  for (const a of list) {
    const p = _calPart(iso, a);
    if (!p) continue;
    first = first || a;
    if (p === 'full' || p === 'am') am = true;
    if (p === 'full' || p === 'pm') pm = true;
  }
  if (!first) return null;
  return { part: am && pm ? 'full' : am ? 'am' : 'pm', abs: first };
}

function _calInitials(name) {
  const w = String(name || '').trim().split(/\s+/).filter(Boolean);
  if (!w.length) return '?';
  return (w.length > 1 ? w[0][0] + w[w.length - 1][0] : w[0].slice(0, 2)).toUpperCase();
}

/* ── Darstellung ────────────────────────────────────────────────────────── */
/* Zweizeilig: Zeile 1 Kunde + Ticket-ID (fehlte bisher ganz, stand nur im
   title-Tooltip), Zeile 2 die Aufgabenbezeichnung — sonst ist im dichten
   Monatsraster nicht erkennbar, zu welchem Kunden eine Kachel gehört. Ohne
   Kunde bleibt Zeile 1 auf die Ticket-ID beschränkt (kein Platzhaltertext ohne
   Aussagewert). */
function _calChip(it) {
  const task = it.task;
  const sc = statusClass(task.status);
  const drag = task.status !== 'Erledigt' && !task.recurring;
  const line1 = (task.customer ? `<span class="cal-chip-cust">${esc(task.customer)}</span>` : '')
    + (task.ticket_id ? `<span class="cal-chip-ticket">${esc(task.ticket_id)}</span>` : '');
  return `<button type="button" class="cal-chip mt-st-${sc}${it.overdue ? ' overdue' : ''}" data-id="${esc(task.id)}"
      data-priority="${esc(task.priority || '')}" ${drag ? 'draggable="true"' : ''}
      title="${esc((task.ticket_id ? task.ticket_id + ' · ' : '') + (task.title || '') + (task.customer ? ' · ' + task.customer : ''))}"
      aria-label="${esc(t('mt.tile_al', { title: task.title || '', due: task.due_date ? fmtDate(task.due_date) : t('mt.no_due'), status: tStatus(task.status) }))}">
    <span class="prio-dot"></span><span class="cal-chip-body">${line1 ? `<span class="cal-chip-line1">${line1}</span>` : ''}<span class="cal-chip-title">${esc(task.title || '')}</span></span>
  </button>`;
}

/* Feiertage, die für diese Person gelten: ISO-Tag → Name (Standort-Eintrag vor
   globalem, falls beide am selben Tag stehen). */
function _calHolidayNames(emp) {
  const ort = (emp || {}).location_id || '';
  const m = new Map();
  for (const h of holidays || []) {
    if (!h.location_id) { if (!m.has(h.date)) m.set(h.date, h.name); }
    else if (h.location_id === ort) m.set(h.date, h.name);
  }
  return m;
}

function _calDay(iso, ctx) {
  const { cfg, byDay, ownAbs, workDays, today, month, dense, mayReport, frei, schedByDay, schedStarts } = ctx;
  const d = new Date(iso + 'T00:00:00');
  const wt = ((d.getDay() + 6) % 7) + 1;
  const items = (byDay.get(iso) || []).sort(_mtSort);
  const abw = _calDayAbs(iso, ownAbs);
  const cls = ['cal-day'];
  if (!workDays.includes(wt)) cls.push('cal-off');
  if (iso === today) cls.push('cal-today');
  if (iso < today) cls.push('cal-past');
  if (dense && d.getMonth() !== month) cls.push('cal-out');
  if (abw) cls.push('cal-away');
  const feiertag = frei.get(iso) || '';
  if (feiertag) cls.push('cal-holiday');
  // Ablageziel nur ab heute — eine Frist in der Vergangenheit setzt man nicht per Ziehen.
  const drop = iso >= today ? ` data-day="${iso}"` : '';

  const dayLabel = d.toLocaleDateString(_locale(), { weekday: 'long', day: 'numeric', month: 'long' });
  // Im Monat nur die Zahl — der Wochentag steht im Spaltenkopf. Der eingebettete
  // Kurzname erscheint nur, wenn das Raster schmal zur Liste umbricht.
  const num = dense
    ? `<span class="cal-wd-inline">${esc(d.toLocaleDateString(_locale(), { weekday: 'short' }))}</span>${d.getDate()}`
    : esc(d.toLocaleDateString(_locale(), { day: 'numeric', month: 'short' }));
  const numHtml = mayReport
    ? `<button type="button" class="cal-num" data-cal-report="${iso}" title="${esc(t('cal.report_tt'))}"
         aria-label="${esc(t('cal.report_al', { day: dayLabel }))}">${num}</button>`
    : `<span class="cal-num">${num}</span>`;

  // Balken: Art auf dem ersten Tag und am Zeilenanfang (Montag) beschriften,
  // sonst schweigt er — sieben Mal „Urlaub" nebeneinander wäre Lärm.
  let absHtml = '';
  if (abw) {
    const a = abw.abs;
    const label = (iso === a.start_date || wt === 1) ? esc(tAbsKind(a.kind)) : '';
    const art = tAbsKind(a.kind);
    const titel = esc(art + ' · ' + _absRange(a) + (a.note ? ' · ' + a.note : ''));
    // Bearbeitbar nur, wer die Abwesenheit auch ändern darf — sonst ein stiller Balken.
    absHtml = mayReport
      ? `<button type="button" class="cal-abs cal-abs-${abw.part} cal-kind-${esc(a.kind || 'sonstiges')}"
          data-cal-abs="${esc(a.id)}" title="${titel}"
          aria-label="${esc(t('cal.abs_al', { kind: art, range: _absRange(a) }))}"><span>${label}</span></button>`
      : `<div class="cal-abs cal-abs-${abw.part} cal-kind-${esc(a.kind || 'sonstiges')} is-static" title="${titel}"><span>${label}</span></div>`;
  }

  // Tages-Planungsbalken: analog zum Abwesenheits-Balken — eine volle Zellbreite,
  // Beschriftung nur am ersten geplanten Tag der Aufgabe oder am Wochenanfang
  // (sonst sieben Mal dieselbe Ticketnummer nebeneinander). Additiv zur
  // Fälligkeits-Kachel unten (die bleibt der Termin-Marker, dieser Balken zeigt
  // die Arbeitstage davor).
  let schedHtml = '';
  const scheds = (schedByDay && schedByDay.get(iso)) || [];
  if (scheds.length) {
    // Feste Reihenfolge je Aufgabe (Startdatum, dann id) — so liegt ein mehrtägiger
    // Balken an jedem Tag in derselben Zeile und liest sich als durchgehend.
    // Beschriftung nur am ersten geplanten Tag der Aufgabe oder am Wochenanfang.
    const max = dense ? 2 : scheds.length;
    schedHtml = scheds.slice(0, max).map(sched => {
      const label = (sched.recurring || iso === schedStarts.get(sched.task_id) || wt === 1)
        ? esc((sched.ticket_id ? sched.ticket_id + ' ' : '') + (sched.title || '')) : '';
      const titel = esc((sched.ticket_id ? sched.ticket_id + ' · ' : '') + (sched.title || '')
        + (sched.customer ? ' · ' + sched.customer : '') + ' · ' + fmtHours(sched.hours) + ' h');
      const std = dense ? '' : `<em>${esc(fmtHours(sched.hours))} h</em>`;
      return `<button type="button" class="cal-sched-bar${sched.recurring ? ' is-series' : ''}" data-id="${esc(sched.task_id)}"
          ${sched.recurring ? `data-day="${esc(sched.date)}" data-hours="${esc(sched.hours)}"` : ''}
          title="${titel}" aria-label="${titel}">${sched.recurring ? icon('repeat', 11) : ''}<span>${label}</span>${std}</button>`;
    }).join('');
    if (scheds.length > max) {
      schedHtml += `<div class="cal-sched-more">${esc(t('cal.sched_more', { n: scheds.length - max }))}</div>`;
    }
  }

  let body;
  if (dense) {
    const shown = items.slice(0, _CAL_CHIPS).map(_calChip).join('');
    const more = items.length > _CAL_CHIPS
      ? `<button type="button" class="cal-more" data-cal-week="${iso}">${esc(t('cal.more', { n: items.length - _CAL_CHIPS }))}</button>` : '';
    body = shown + more;
  } else {
    body = items.map(it => _mtTile(it, 'calendar')).join('') || '';
  }
  const hours = _mtHours(items);
  const over = _calOverbooked(iso, employees[cfg.role] || {}, cfg.role, scheds.reduce((x, r) => x + (r.hours || 0), 0));
  return `<div class="${cls.join(' ')}"${drop} role="gridcell" aria-label="${esc(dayLabel)}">
    <div class="cal-day-head">${numHtml}${!dense && hours ? `<span class="cal-day-h">${esc(fmtHours(hours))} h</span>` : ''}${over ? `<span class="cal-over" title="${esc(t('calev.over_tt', { h: fmtHours(over) }))}">${icon('warning', 12)}${esc(t('calev.over', { h: fmtHours(over) }))}</span>` : ''}</div>
    ${feiertag ? `<div class="cal-hol" title="${esc(feiertag)}">${esc(feiertag)}</div>` : ''}
    ${absHtml}
    ${_calEventsHtml(iso, ctx.events.items, dense)}
    ${schedHtml}
    <div class="cal-items">${body}</div>
  </div>`;
}

function _calTeamBand(week, ctx) {
  const { cfg, allAbs } = ctx;
  const proTag = week.map(iso => {
    const wer = [];
    const wt = ((new Date(iso + 'T00:00:00').getDay() + 6) % 7) + 1;
    for (const [role, list] of allAbs) {
      if (role === cfg.role || !employees[role]) continue;
      // Nur an Arbeitstagen dieses Kollegen — wer sonntags „krank" ist, fehlt
      // niemandem; im Band wäre es nur Lärm.
      if (!_workDays(employees[role]).includes(wt)) continue;
      const hit = _calDayAbs(iso, list);
      if (hit) wer.push({ role, part: hit.part, kind: hit.abs.kind });
    }
    return wer.sort((a, b) => (employees[a.role].name || a.role).localeCompare(employees[b.role].name || b.role, _locale()));
  });
  if (!proTag.some(w => w.length)) return '';
  const zellen = proTag.map(wer => {
    if (!wer.length) return '<div class="cal-team-cell"></div>';
    const titel = wer.map(w => `${employees[w.role].name || w.role} — ${tAbsKind(w.kind)}`
      + (w.part === 'am' ? ' ' + t('abs.am_short') : w.part === 'pm' ? ' ' + t('abs.pm_short') : '')).join('\n');
    const kuerzel = wer.slice(0, _CAL_TEAM).map(w =>
      `<span class="cal-team-chip${w.part !== 'full' ? ' half' : ''}">${esc(_calInitials(employees[w.role].name || w.role))}</span>`).join('');
    const mehr = wer.length > _CAL_TEAM ? `<span class="cal-team-more">+${wer.length - _CAL_TEAM}</span>` : '';
    return `<div class="cal-team-cell" title="${esc(titel)}" aria-label="${esc(t('cal.team_al', { names: titel.replace(/\n/g, ', ') }))}">${kuerzel}${mehr}</div>`;
  }).join('');
  return `<div class="cal-team" role="row"><div class="cal-team-label">${icon('users', 12)}<span>${esc(t('cal.team'))}</span></div>${zellen}</div>`;
}

function _calStrip(kind, items) {
  const leer = kind === 'plan' ? t('cal.plan_none') : '';
  if (kind === 'overdue' && !items.length) return '';
  return `<section class="cal-strip cal-strip-${kind}"${kind === 'plan' ? ' data-day=""' : ''}>
    <div class="cal-strip-head">${icon(kind === 'plan' ? 'calendarPlus' : 'warning', 14)}<span>${esc(t(kind === 'plan' ? 'mt.plan' : 'cal.overdue_before'))}</span>
      ${items.length ? `<span class="cal-strip-n">${esc(String(items.length))}</span>` : ''}</div>
    <div class="cal-strip-items">${items.length ? items.sort(_mtSort).map(_calChip).join('') : `<span class="cal-strip-empty">${esc(leer)}</span>`}</div>
  </section>`;
}

function _renderCalendar(cfg, items) {
  const body = $('mt-body');
  const { tage, month } = _calDays(cfg);
  const von = tage[0], bis = tage[tage.length - 1];
  const today = _mtIsoToday();
  const dense = cfg.calRange !== 'week';

  const byDay = new Map();
  const plan = [], vorher = [];
  for (const it of items) {
    const due = it.task.due_date;
    if (!due) { plan.push(it); continue; }
    if (due < von) { if (it.overdue) vorher.push(it); continue; }
    if (due > bis) continue;
    if (!byDay.has(due)) byDay.set(due, []);
    byDay.get(due).push(it);
  }

  const absList = _calAbsences(von, bis);
  const allAbs = new Map();
  for (const a of absList) {
    if (!allAbs.has(a.role)) allAbs.set(a.role, []);
    allAbs.get(a.role).push(a);
  }
  const schedList = _calSchedule(von, bis, cfg.role);
  const schedByDay = new Map();
  const schedStarts = new Map();
  for (const r of schedList) {
    if (!schedByDay.has(r.date)) schedByDay.set(r.date, []);
    schedByDay.get(r.date).push(r);
    if (!schedStarts.has(r.task_id) || r.date < schedStarts.get(r.task_id)) schedStarts.set(r.task_id, r.date);
  }
  for (const liste of schedByDay.values()) {
    liste.sort((a, b) => (schedStarts.get(a.task_id) || '').localeCompare(schedStarts.get(b.task_id) || '')
                        || a.task_id.localeCompare(b.task_id));
  }

  const emp = employees[cfg.role] || {};
  const ctx = {
    cfg, byDay, today, month, dense, allAbs,
    ownAbs: allAbs.get(cfg.role) || [],
    workDays: _workDays(emp),
    frei: _calHolidayNames(emp),
    mayReport: typeof _absAllowedRoles === 'function' && _absAllowedRoles().includes(cfg.role),
    schedByDay, schedStarts,
    events: _calEvents(cfg.role),
  };

  const a = _calAnchorDate();
  const titel = dense
    ? a.toLocaleDateString(_locale(), { month: 'long', year: 'numeric' })
    : `${t('mt.kw', { n: _wlIsoWeekNo(new Date(von + 'T00:00:00')) })} · ${fmtDate(von).slice(0, 6)}–${fmtDate(bis)}`;
  const enthaeltHeute = von <= today && today <= bis;

  const bar = `<div class="cal-bar">
    <div class="cal-seg" role="group" aria-label="${esc(t('cal.range_al'))}">
      <button type="button" class="${dense ? 'active' : ''}" aria-pressed="${dense}" data-on-click="calSetRange('month')">${esc(t('cal.month'))}</button>
      <button type="button" class="${dense ? '' : 'active'}" aria-pressed="${!dense}" data-on-click="calSetRange('week')">${esc(t('cal.week'))}</button>
    </div>
    <div class="cal-nav">
      <button type="button" class="cal-step" data-on-click="calStep(-1)" aria-label="${esc(t(dense ? 'cal.prev_month' : 'cal.prev_week'))}">${icon('chevron', 16)}</button>
      <h3 class="cal-title" aria-live="polite">${esc(titel)}</h3>
      <button type="button" class="cal-step cal-step-next" data-on-click="calStep(1)" aria-label="${esc(t(dense ? 'cal.next_month' : 'cal.next_week'))}">${icon('chevron', 16)}</button>
    </div>
    <button type="button" class="cal-today-btn" data-on-click="calToday()" ${enthaeltHeute ? 'disabled' : ''}>${esc(t('cal.today'))}</button>
    ${_calMayRebuild(cfg.role) ? `<button type="button" class="cal-today-btn" id="btn-cal-rebuild" title="${esc(t('cal.rebuild_title'))}">${esc(t('cal.rebuild'))}</button>` : ''}
  </div>`;

  const kopf = `<div class="cal-head" role="row"><div class="cal-kw-head"></div>${tage.slice(0, 7).map(iso =>
    `<div class="cal-wd" role="columnheader">${esc(new Date(iso + 'T00:00:00').toLocaleDateString(_locale(), { weekday: dense ? 'short' : 'long' }))}</div>`).join('')}</div>`;

  let zeilen = '';
  for (let i = 0; i < tage.length; i += 7) {
    const woche = tage.slice(i, i + 7);
    const mon = woche[0];
    const capHtml = _mtWeekCapHtml(cfg.role, mon);
    const aktuell = mon === _wlFmtIso(_wlWeekStart(new Date()));
    zeilen += `${_calTeamBand(woche, ctx)}
      <div class="cal-row${aktuell ? ' cal-row-current' : ''}" role="row">
        <div class="cal-kw">
          <button type="button" class="cal-kw-num" data-cal-week="${mon}" title="${esc(t('cal.open_week'))}">${esc(t('mt.kw', { n: _wlIsoWeekNo(new Date(mon + 'T00:00:00')) }))}</button>
          ${capHtml}
        </div>
        ${woche.map(iso => _calDay(iso, ctx)).join('')}
      </div>`;
  }

  // Aufwand, der nicht vollständig in den Planungshorizont passte — nie still teilverplanen.
  const luecken = _calGapCache[cfg.role] || [];
  const _fmtH = h => (h || 0).toLocaleString(_locale(), { maximumFractionDigits: 1 });
  const gapHtml = luecken.length
    ? `<div class="cal-gap" role="status">${esc(t('cal.gap', { n: luecken.length, h: _fmtH(luecken.reduce((x, g) => x + (g.unscheduled || 0), 0)) }))}
        <span class="cal-gap-list">${luecken.slice(0, 5).map(g => esc((g.ticket_id ? g.ticket_id + ' ' : '') + (g.title || '') + ' (' + _fmtH(g.unscheduled) + ' h' + (g.reason === 'predecessor' ? ', ' + t('cal.gap_waits') : '') + ')')).join(' · ')}</span></div>`
    : '';

  body.innerHTML = `<div class="cal ${dense ? 'cal-month' : 'cal-weekview'}">
    ${bar}
    ${gapHtml}
    ${ctx.events.stale ? `<div class="cal-gap" role="status">${esc(t('calev.stale', { d: ctx.events.as_of ? new Date(ctx.events.as_of).toLocaleString(_locale(), { dateStyle: 'short', timeStyle: 'short' }) : '—' }))}</div>` : ''}
    <div class="cal-strips">${_calStrip('plan', plan)}${_calStrip('overdue', vorher)}</div>
    <div class="cal-grid" role="grid" aria-label="${esc(titel)}">${kopf}${zeilen}</div>
  </div>`;

  const rebuildBtn = document.getElementById('btn-cal-rebuild');
  if (rebuildBtn) rebuildBtn.onclick = async () => {
    rebuildBtn.disabled = true;
    const res = await api('POST', '/api/my-schedule/rebuild', { role: cfg.role });
    rebuildBtn.disabled = false;
    if (!apiOk(res)) { showToast(apiErr(res), 'error'); return; }
    _calSchedReset();
    _renderMyTasks();
    showToast(t('cal.rebuild_done', { n: res.rescheduled }));
  };
}

/* ── Ereignisse (aus _mtWire delegiert) ─────────────────────────────────── */
function _calClick(e) {
  const ev = e.target.closest('[data-cal-ev]');
  if (ev) { openCalendarEvent(ev.dataset.calEv); return true; }
  const rep = e.target.closest('[data-cal-report]');
  if (rep) { openAbsence({ role: _mtSettings().role, date: rep.dataset.calReport }); return true; }
  const ab = e.target.closest('[data-cal-abs]');
  if (ab) { openAbsence({ id: ab.dataset.calAbs }); return true; }
  const wk = e.target.closest('[data-cal-week]');
  if (wk) {
    _calAnchor = wk.dataset.calWeek;
    if (_mtSettings().calRange !== 'week') calSetRange('week'); else _renderMyTasks();
    return true;
  }
  return false;
}

/* Ablegen auf einem Tag: Frist = genau dieser Tag. Wochenende/Nicht-Arbeitstag
   ist erlaubt, wird aber benannt. */
function _calDropOn(id, iso) {
  const task = tasks.find(x => x.id === id);
  if (!task) return;
  if (iso === '' && !task.due_date) return;   // war schon ungeplant
  let hint = '';
  if (iso) {
    const wt = ((new Date(iso + 'T00:00:00').getDay() + 6) % 7) + 1;
    if (!_workDays(employees[_mtSettings().role] || {}).includes(wt)) hint = t('cal.no_workday');
    else if (_calDayAbs(iso, _absencesFor(_mtSettings().role))) hint = t('cal.day_absent');
  }
  _mtFocusId = id;
  _mtSetDue(id, iso, hint);
}

function _calKey(e, id) {
  if (!(e.ctrlKey || e.metaKey)) return;
  const schritt = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
  if (!schritt) return;
  e.preventDefault();
  const task = tasks.find(x => x.id === id);
  if (!task || task.status === 'Erledigt') return;
  const heute = _mtIsoToday();
  // Ohne Termin: vorwärts plant auf heute ein, rückwärts tut nichts.
  if (!task.due_date) { if (schritt > 0) _calDropOn(id, heute); return; }
  const d = new Date((task.due_date < heute ? heute : task.due_date) + 'T00:00:00');
  d.setDate(d.getDate() + schritt);
  const ziel = _wlFmtIso(d);
  if (ziel < heute) return;
  // Springt die Frist aus dem sichtbaren Zeitraum, folgt der Kalender mit.
  const { tage } = _calDays(_mtSettings());
  if (ziel < tage[0] || ziel > tage[tage.length - 1]) _calAnchor = ziel;
  _calDropOn(id, ziel);
}
