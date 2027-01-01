/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Auslastungssicht: offene Aufgaben je Mitarbeiter × Fälligkeitswoche ─── */

const _WL_WEEKS = 8;   // aktuelle Woche + 7 Folgewochen

function toggleWorkloadView() {
  $('workload-view').classList.contains('hidden') ? _openWorkloadView() : _closeWorkloadView();
}

function _openWorkloadView() {
  $('board').classList.add('hidden');
  $('followup-bar').classList.add('hidden');
  $('project-view').classList.add('hidden');
  $('birdview-view').classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('mytasks-view')?.classList.add('hidden');
  $('birdview-view')?.classList.add('hidden');
  $('workload-view').classList.remove('hidden');
  renderWorkload();
}

function _closeWorkloadView() {
  _wlClosePanel(true);
  $('workload-view').classList.add('hidden');
  $('birdview-view').classList.add('hidden');
  $('board').classList.remove('hidden');
  _renderFollowupBar();
}

function _wlFmtIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function _wlWeekStart(date) {
  const d = new Date(date);
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));   // Montag
  return d;
}

function _wlIsoWeekNo(date) {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const day = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil(((d - yearStart) / 86400000 + 1) / 7);
}

/* Farblogik: die Zelle füllt sich von unten bis zur Auslastung (100 % = ganze Zelle).
   Farbskala: gelb (wenig Last, bis ~50 %) → grün (optimal, ~55–75 %) → orange (knapp,
   ab ~85 %) → rot erst bei Überbuchung (> 100 %, wl-over; Rot bleibt „überbucht“).
   Übergänge nur ±5 % um 50 und 80 %, gemischt in OKLCH. Farben: --wl-lo/-ok/-hi (style.css). */
function _wlPctCls(pct) {
  return pct > 100 ? 'wl-over' : 'wl-cell';
}

function _wlCellCls(count, hours, cap, absent) {
  if (!count) return 'wl-c0';
  // Volle Abwesenheit bei geplanter Arbeit: keine Kapazität, aber Stunden im Plan.
  if (cap <= 0 && absent > 0 && hours > 0) return 'wl-cover';
  if (cap > 0 && hours > 0) return _wlPctCls(Math.round(hours / cap * 100));
  return 'wl-cell';
}

/* Farbton der Füllung (CSS-Ausdruck aus den Tokens) je Auslastung in % */
function _wlTone(pct) {
  const mix = (from, to, p) => `color-mix(in oklch, var(--wl-${from}), var(--wl-${to}) ${Math.round(p)}%)`;
  if (pct < 45) return 'var(--wl-lo)';
  if (pct < 55) return mix('lo', 'ok', (pct - 45) * 10);
  if (pct < 75) return 'var(--wl-ok)';
  if (pct < 85) return mix('ok', 'hi', (pct - 75) * 10);
  return 'var(--wl-hi)';
}

/* Füllhöhe (0–100 %) und Farbton als Inline-Variablen; leer ohne Auslastungswert */
function _wlFill(pct) {
  return pct ? ` style="--wl-fill:${Math.min(100, pct)}%;--wl-c:${_wlTone(pct)}"` : '';
}

/* Stunden einer Aufgabe in einer Zelle (Issue #26): gerechnet wird mit dem RESTAUFWAND,
   verteilt nach der Tagesplanung (`plan_ahead`, Tage ab heute). Plantage nach der Frist
   zählen nicht in ihrer Woche — der Teil, der bis zur Frist nicht eingeplant ist, steht
   in der Fälligkeitswoche (so bleibt Überbuchung sichtbar). Bis zu einem Horizont H
   ergibt das in Summe dasselbe wie _taskLoad (core.js ↔ routes._task_load). */
function _wlTaskHours(task, kind, w, today) {
  const rest = taskFigures(task).remaining;
  if (kind !== 'week') return rest;
  const due = task.due_date || '';
  if (due && due < today) return 0;            // steht unter „Überfällig“
  let h = 0, upToDue = 0;
  for (const [d, x] of task.plan_ahead || []) {
    if (due && d > due && !task.recurring) continue;
    const v = parseFloat(x) || 0;
    if (d >= w.von && d <= w.end) h += v;
    upToDue += v;
  }
  if (due && due >= w.von && due <= w.end && !task.recurring) h += Math.max(0, rest - upToDue);
  return h;
}
function _wlSumHours(list, kind = 'nodue', w = null, today = '') {
  return list.reduce((sum, t) => sum + _wlTaskHours(t, kind, w, today), 0);
}

function _wlTip(list) {
  return list.slice(0, 10)
    .map(t => `• ${t.title}${t.customer ? ' — ' + t.customer : ''}${t.due_date ? ' (' + fmtDate(t.due_date) + ')' : ''}${t.estimated_hours ? ' ≈ ' + fmtEstimate(t.estimated_hours) : ''}`)
    .join('\n') + (list.length > 10 ? '\n' + t('wl.more', { n: list.length - 10 }) : '');
}

function _wlHours(list, kind, w, today) {
  const h = _wlSumHours(list, kind, w, today);
  return h ? `<span class="wl-h">${fmtHours(h)}h</span>` : '';
}

/* Aufgaben einer Zelle: EINE Quelle für Zählung und Drilldown.
   kind 'week' (idx) | 'overdue' | 'nodue'. In der aktuellen Woche zählen Überfällige nicht doppelt. */
function _wlCellTasks(role, kind, idx, weeks, today) {
  const mine = tasks.filter(t => t.status !== 'Erledigt' && t.role === role);
  if (kind === 'overdue') return mine.filter(t => t.due_date && t.due_date < today);
  // ohne Frist: nur, was die Tagesplanung im Anzeigezeitraum nicht unterbringt
  if (kind === 'nodue')   return mine.filter(t => !t.due_date && !(t.plan_ahead || []).some(([d]) => d <= weeks[weeks.length - 1].end));
  const w = weeks[idx];
  return mine.filter(t => _wlTaskHours(t, 'week', w, today) > 0.005
    || (t.due_date && t.due_date >= w.von && t.due_date <= w.end));
}

let _wlSel = null;      // { role, kind, idx } der geöffneten Zelle
let _wlTrigger = null;

function _wlCellAttrs(role, kind, idx) {
  return ` data-wl-role="${esc(role)}" data-wl-kind="${kind}"${idx != null ? ` data-wl-idx="${idx}"` : ''} tabindex="0" role="button"`;
}

/* Aufgabenkachel: dichte Schwester der .mt-tile (Prio-Punkt, tonaler Kunden-Chip, Status-Pille) */
function _wlTile(x) {
  const sc = statusClass(x.status);
  const today = _wlFmtIso(new Date());
  const cust = typeof _mtCustColor === 'function' ? _mtCustColor(x.customer) : '';
  const overdue = x.due_date && x.due_date < today;
  return `<article class="mt-tile wl-tile" data-wl-task="${esc(x.id)}" data-priority="${esc(x.priority || '')}" tabindex="0" role="button">
    <div class="mt-row1"><span class="mt-ticket">${x.ticket_id ? esc(x.ticket_id) : ''}</span><span class="status-badge ${sc} mt-status">${esc(tStatus(x.status))}</span></div>
    <div class="mt-title-row"><span class="prio-dot"></span><span class="prio-warn-icon">${icon('warning', 12)}</span><span class="mt-title">${esc(x.title || x.id)}</span></div>
    ${x.customer ? `<div class="mt-ctx"><span class="card-customer mt-cust"${cust ? ` style="--cust:${esc(cust)}"` : ''}>${esc(x.customer)}</span></div>` : ''}
    <div class="mt-meta">${x.estimated_hours ? `<span class="mt-effort">${esc(fmtEstimate(x.estimated_hours))}</span>` : '<span></span>'}
      ${x.due_date ? `<span class="mt-due${overdue ? ' overdue' : ''}">${icon('calendar', 12)}${esc(fmtDate(x.due_date))}</span>` : `<span class="mt-due mt-due-none">${esc(t('mt.no_due'))}</span>`}</div>
  </article>`;
}

function _wlOpenPanel(role, kind, idx, keepFocus) {
  const weeks = _wlWeeks, today = _wlFmtIso(new Date());
  const list = _wlCellTasks(role, kind, idx, weeks, today);
  const emp = employees[role] ?? {};
  const name = emp.name || config.roles[role]?.label || role;
  const w = kind === 'week' ? weeks[idx] : null;
  const title = name + ' · ' + (w ? `${w.label} (${w.range})` : t(kind === 'overdue' ? 'wl.overdue' : 'wl.no_due'));
  const wasOpen = !$('wl-panel').classList.contains('hidden');
  _wlSel = { role, kind, idx };
  $('wl-panel').classList.remove('hidden');
  $('wl-body').classList.add('has-panel');
  $('wl-panel-h').innerHTML =
    roleDot(role, _colInitials(name), '', `--col-color:${esc(_roleColor(role))}`) +
    `<span class="wl-panel-title">${esc(title)}</span>`;
  const fmtH = v => fmtHours(v);
  const hours = _wlSumHours(list, kind, w, today);
  let pct = null, cap = 0, abw = 0;
  if (w) {
    const von = idx === 0 ? today : w.start;
    cap = _netCapWindow(emp, von, w.end, _absencesFor(role));
    abw = _absentDaySum(emp, _absencesFor(role), von, w.end);
    if (cap > 0) pct = hours > 0 ? Math.round(hours / cap * 100) : 0;
  }
  const kpi = (n, l, cls) => `<div class="bv-kpi quiet ${cls || ''}"><span class="bv-kpi-n">${esc(String(n))}</span><span class="bv-kpi-l">${esc(l)}</span></div>`;
  $('wl-panel-meta').innerHTML =
    `<div class="wl-kpis">` +
      kpi(list.length, t('wl.kpi_tasks')) +
      kpi(fmtH(hours) + ' h', t('wl.kpi_hours')) +
      (pct != null ? kpi(pct + ' %', t('wl.kpi_util', { cap: fmtH(cap) }), pct > 100 ? 'crit' : '') : '') +
    `</div>` +
    (abw > 0 ? `<span>${esc(t('wl.tip_absent', { d: fmtNum(abw, 2) }))}</span>` : '')
    + (w ? `<span>${esc(_calLossTip(emp, _absencesFor(role), idx === 0 ? today : w.start, w.end).trim())}</span>` : '');
  const prioRank = p => { const i = (config.priorities || []).indexOf(p); return i < 0 ? 99 : i; };
  const sorted = list.slice().sort((a, b) => (a.due_date || '9999').localeCompare(b.due_date || '9999') || prioRank(a.priority) - prioRank(b.priority));
  $('wl-panel-body').innerHTML = sorted.length ? `<div class="wl-tiles">${sorted.map(_wlTile).join('')}</div>`
    : `<p class="bv-state">${esc(t('wl.drill_empty'))}</p>`;
  _wlMarkSel();
  if (!wasOpen && !keepFocus) {
    $('wl-panel-h').focus();
    _announce?.(t('wl.drill_opened', { name: title }));
  }
}

function _wlMarkSel() {
  document.querySelectorAll('#wl-table td.wl-sel').forEach(c => c.classList.remove('wl-sel'));
  if (!_wlSel) return;
  document.querySelectorAll('#wl-table td[data-wl-role]').forEach(c => {
    if (c.dataset.wlRole === _wlSel.role && c.dataset.wlKind === _wlSel.kind && (c.dataset.wlIdx ?? null) === (_wlSel.idx != null ? String(_wlSel.idx) : null)) c.classList.add('wl-sel');
  });
}

function _wlClosePanel(silent) {
  _wlSel = null;
  $('wl-panel')?.classList.add('hidden');
  $('wl-body')?.classList.remove('has-panel');
  _wlMarkSel();
  if (!silent) {
    if (_wlTrigger && document.contains(_wlTrigger)) _wlTrigger.focus?.();
  }
  _wlTrigger = null;
}

function _wlActivate(td) {
  _wlTrigger = td;
  _wlOpenPanel(td.dataset.wlRole, td.dataset.wlKind, td.dataset.wlIdx != null ? +td.dataset.wlIdx : null);
}

document.addEventListener('click', e => {
  if (!e.target.closest?.('#workload-view')) return;
  const k = e.target.closest('[data-wl-task]');
  if (k) { openModal(k.dataset.wlTask); return; }
  if (e.target.closest('.wl-abs-btn')) return;
  const td = e.target.closest('#wl-table td[data-wl-role]');
  if (td) _wlActivate(td);
});
document.addEventListener('keydown', e => {
  if (!e.target.closest?.('#workload-view')) return;
  if (e.key === 'Escape' && _wlSel) { _wlClosePanel(); return; }
  if (e.key !== 'Enter' && e.key !== ' ') return;
  const td = e.target.closest?.('#wl-table td[data-wl-role]');
  if (td && e.target === td) { e.preventDefault(); _wlActivate(td); return; }
  const tile = e.target.closest?.('.wl-tile');
  if (tile && e.target === tile) { e.preventDefault(); openModal(tile.dataset.wlTask); }
});

let _wlWeeks = [];

function renderWorkload() {
  const teamFilter = $('filter-team')?.value || '';
  const today      = _wlFmtIso(new Date());
  const weekStart  = _wlWeekStart(new Date());

  // Wochenfenster [start, ende] als ISO-Strings
  const weeks = [];
  for (let i = 0; i < _WL_WEEKS; i++) {
    const s = new Date(weekStart); s.setDate(s.getDate() + i * 7);
    const e = new Date(s);         e.setDate(e.getDate() + 6);
    weeks.push({ start: _wlFmtIso(s), end: _wlFmtIso(e), von: i === 0 ? today : _wlFmtIso(s), label: t('wl.cw', { n: _wlIsoWeekNo(s) }),
                 range: `${s.getDate()}.${s.getMonth() + 1}.–${e.getDate()}.${e.getMonth() + 1}.` });
  }

  _wlWeeks = weeks;
  const roles = _orderedRoles().filter(r => r !== 'inbox' && _roleInTeam(r, teamFilter));

  let html = `
    <tr>
      <th class="wl-role-col">${t('wl.employee')}</th>
      <th class="wl-overdue-col">${t('wl.overdue')}</th>
      ${weeks.map((w, i) => `<th class="${i === 0 ? 'wl-now' : ''}">${w.label}<span class="wl-range">${w.range}</span></th>`).join('')}
      <th>${t('wl.no_due')}</th>
      <th class="wl-sum-col">${t('wl.sum_open')}</th>
    </tr>`;

  // Ø-Auslastung je Woche über alle Mitarbeiter mit gepflegter Kapazität
  const aggHours = weeks.map(() => 0);
  // Team-Kapazität JE WOCHE: durch Abwesenheiten ist sie nicht mehr in allen
  // Wochen gleich, eine einzelne Summe würde die Ø-Zeile verfälschen.
  const aggCapWeek = weeks.map(() => 0);
  let aggCap = 0;
  let rowsHtml = '';

  for (const role of roles) {
    const emp   = employees[role] ?? {};
    const name  = emp.name || config.roles[role]?.label || role;
    const label = config.roles[role]?.label || role;
    const gross  = parseFloat(emp.weekly_hours) || 0;
    const buffer = Math.min(90, Math.max(0, parseFloat(emp.buffer_pct) || 0));
    // Netto-Kapazität aus dem gemeinsamen Helfer (core.js, Zwilling zu
    // routes._net_cap_week) — gross/buffer bleiben für die Tooltips stehen.
    const cap    = _netCapWeek(emp);
    const mine   = tasks.filter(t => t.status !== 'Erledigt' && t.role === role);
    if (cap > 0) aggCap += cap;

    const overdue = _wlCellTasks(role, 'overdue', null, weeks, today);
    const noDue   = _wlCellTasks(role, 'nodue', null, weeks, today);
    // Gesamtauslastung über den Anzeigehorizont: alle Stunden mit Frist bis Horizontende
    // (inkl. Überfälliger) gegen die Netto-Kapazität aller angezeigten Wochen
    // Restaufwand, der bis Horizontende anfällt — dieselbe Regel wie der Spaltenkopf (_taskLoad)
    const horizonHours = mine.filter(t => t.status !== 'Zurückgestellt')
      .reduce((sum, t) => sum + _taskLoad(t, weeks[weeks.length - 1].end), 0);
    const spanCap = _netCapWindow(emp, today, weeks[weeks.length - 1].end, _absencesFor(role));
    const sumPct = (spanCap > 0 && horizonHours > 0) ? Math.round(horizonHours / spanCap * 100) : 0;

    let cells = '';
    for (let i = 0; i < weeks.length; i++) {
      const w = weeks[i];
      const list  = _wlCellTasks(role, 'week', i, weeks, today);
      const hours = _wlSumHours(list, 'week', w, today);
      // Kapazität JE WOCHE, nicht konstant: Abwesenheiten und gepflegte Arbeitstage
      // machen die Wochen ungleich. Die laufende Woche beginnt bei heute — sonst
      // zählte man Kapazität, die schon vergangen ist.
      const wVon  = i === 0 ? today : w.start;
      const wCap  = _netCapWindow(emp, wVon, w.end, _absencesFor(role));
      const wAbw  = _absentDaySum(emp, _absencesFor(role), wVon, w.end);
      const pct   = (wCap > 0 && hours > 0) ? Math.round(hours / wCap * 100) : 0;
      if (wCap > 0) { aggHours[i] += hours; aggCapWeek[i] += wCap; }
      let tip = list.length ? _wlTip(list) : '';
      if (hours) tip += '\n' + t('wl.tip_sum', { h: fmtHours(hours) });
      if (wAbw > 0) tip += '\n' + t('wl.tip_absent', { d: fmtNum(wAbw, 2) });
      tip += _calLossTip(emp, _absencesFor(role), wVon, w.end);
      if (pct) {
        tip += '\n' + t('wl.tip_util', { pct, cap: fmtHours(wCap) });
        if (buffer) tip += ' ' + t('wl.tip_buffer', { gross: fmtNum(gross, 2), buffer });
      }
      // Zelle: Anzahl Aufgaben + Auslastungs-% (Stunden im Tooltip)
      let content = '';
      if (!list.length && wAbw > 0) {
        // Leere Woche mit Abwesenheit: nicht einfach leer lassen — sonst sieht eine
        // Urlaubswoche aus wie eine freie Woche, und genau das ist sie nicht.
        content = `<span class="wl-abs-mark">${esc(t('wl.absent_short'))}</span>`;
      }
      if (list.length) {
        content = `<span class="wl-cnt">${t('wl.tasks_abbr', { n: list.length })}</span>`
          + (pct ? `<span class="wl-pct">${pct} %</span>` : _wlHours(list, 'week', w, today));
      }
      cells += `<td class="${_wlCellCls(list.length, hours, wCap, wAbw)}${i === 0 ? ' wl-now' : ''}"${_wlFill(pct)}${list.length ? _wlCellAttrs(role, 'week', i) : ''}${tip ? ` title="${esc(tip)}"` : ''}>${content}</td>`;
    }

    // Abwesenheit melden direkt aus der Auslastungssicht — selbe Maske wie überall
    // (absence.js openAbsence), vorbelegt mit der Rolle dieser Zeile. Nur zeigen, wer
    // sie auch wirklich melden darf (Spiegel von _absAllowedRoles): sonst würde der
    // Knopf auf einer fremden Zeile klaglos im eigenen Formular landen.
    const capTip = gross ? t('wl.cap_hpw', { gross: fmtNum(gross, 2) }) + (buffer ? ' ' + t('wl.cap_buffer', { buffer, cap: fmtHours(cap) }) : '') : '';
    const absBtn = _absAllowedRoles().includes(role)
      ? `<button type="button" class="btn-icon-sm wl-abs-btn" data-on-click="openAbsenceForRole('${escJs(role)}')" data-i18n-tt="mt.absence_tt" data-tooltip="${esc(t('mt.absence_tt'))}" aria-label="${esc(t('mt.absence_tt'))}">${icon('userMinus', 12)}</button>`
      : '';
    rowsHtml += `
      <tr>
        <td class="wl-role-col"${capTip ? ` title="${esc(capTip)}"` : ''}>
          ${roleDot(role, _colInitials(name), '', `--col-color:${esc(_roleColor(role))}`)}
          <span class="wl-role-txt"><strong>${esc(name)}</strong><span class="wl-role-label">${esc(tRole(role, label))}</span></span>
          ${absBtn}
        </td>
        <td class="wl-overdue-col ${overdue.length ? 'wl-overdue-on' : 'wl-c0'}"${overdue.length ? _wlCellAttrs(role, 'overdue') : ''}${overdue.length ? ` title="${esc(_wlTip(overdue))}"` : ''}>${overdue.length ? icon('warning', 12) + overdue.length : ''}</td>
        ${cells}
        <td class="${noDue.length ? 'wl-cnodue' : 'wl-c0'}"${noDue.length ? _wlCellAttrs(role, 'nodue') : ''}${noDue.length ? ` title="${esc(_wlTip(noDue))}"` : ''}>${noDue.length || ''}</td>
        <td class="wl-sum-col"${sumPct ? ` title="${esc(t('wl.tip_sum_cap', { weeks: weeks.length, pct: sumPct }))}"` : ''}>${mine.length}${_wlHours(mine)}${sumPct ? `<span class="col-cap${sumPct > 100 ? ' col-cap-over' : ''} wl-sum-pill" style="--cap-pct:${Math.min(100, sumPct)}%">${sumPct} %</span>` : ''}</td>
      </tr>`;
  }

  // Ø-Zeile direkt unter den KW-Köpfen: Team-Auslastung je Woche (Σ Stunden ÷ Σ Netto-Kapazität)
  if (aggCap > 0) {
    const fmtH = v => fmtHours(v);
    const avgCells = weeks.map((w, i) => {
      const pct = (aggCapWeek[i] > 0 && aggHours[i] > 0) ? Math.round(aggHours[i] / aggCapWeek[i] * 100) : 0;
      const cls = !pct ? 'wl-c0' : _wlPctCls(pct);
      const tip = pct ? ` title="${esc(t('wl.tip_avg', { week: w.label, pct, hours: fmtH(aggHours[i]), cap: fmtH(aggCapWeek[i]) }))}"` : '';
      return `<td class="${cls}${i === 0 ? ' wl-now' : ''}"${_wlFill(pct)}${tip}>${pct ? `<span class="wl-pct">${pct} %</span>` : ''}</td>`;
    }).join('');
    const aggCapTotal = aggCapWeek.reduce((a, b) => a + b, 0);
    const totalPct = aggCapTotal > 0
      ? Math.round(aggHours.reduce((a, b) => a + b, 0) / aggCapTotal * 100) : 0;
    html += `
      <tr class="wl-avg-row">
        <td class="wl-role-col"><span class="wl-role-txt"><strong>${t('wl.avg_util')}</strong><span class="wl-role-label">${t('wl.avg_cap', { cap: fmtH(aggCapWeek.reduce((a, b) => a + b, 0) / weeks.length) })}</span></span></td>
        <td class="wl-overdue-col"></td>
        ${avgCells}
        <td></td>
        <td class="wl-sum-col"${totalPct ? ` title="${esc(t('wl.avg_over', { weeks: weeks.length }))}"` : ''}>${totalPct ? `<span class="col-cap${totalPct > 100 ? ' col-cap-over' : ''} wl-sum-pill" style="--cap-pct:${Math.min(100, totalPct)}%">${totalPct} %</span>` : ''}</td>
      </tr>`;
  }

  html += rowsHtml;
  $('wl-table').innerHTML = html;
  // Panel offen halten und aktualisieren; verschwindet die Zeile (Filter), schließen
  if (_wlSel) {
    if (roles.includes(_wlSel.role)) { _wlOpenPanel(_wlSel.role, _wlSel.kind, _wlSel.idx, true); }
    else _wlClosePanel(true);
  }
  $('wl-subtitle').textContent =
    (teamFilter ? t('wl.team', { name: teams.find(t => t.id === teamFilter)?.name ?? '' }) + ' · ' : '') +
    t('wl.subtitle', { date: new Date().toLocaleDateString('de-DE') });
}
