/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Soll/Ist-Vergleich (Budget vs. erfasste Zeit, projektbezogen) ─────────
   Drei Ebenen: Gesamtprojekt (Karte oben), je Meilenstein (aufklappbare
   Tabellenzeilen), je Aufgabe (Zeilen unter dem Meilenstein). Daten aus
   GET /api/soll-ist; Excel-Export über GET /api/export/soll-ist. */
let _siData = null;

/* Seit v2.193 ein Reiter der Projektseite („Zeiten“, project.js): Kunde und Projekt
   kommen aus deren Auswahl, Von/Bis und Export stehen in deren Kopfzeile. */
function _siCust() { return $('pv-customer-input').value; }
function _siProj() { return $('pv-project-sel').value; }

async function _siLoad() {
  const cust = _siCust();
  const proj = _siProj();
  if (!cust) return;
  $('si-body').innerHTML = `<p class="pv-empty">${esc(t('common.loading'))}</p>`;
  $('btn-si-export').disabled = true;
  // Voreinstellung: Von = Tag der ersten Zeiterfassung, Bis = heute (Ortszeit); danach frei änderbar
  const fEl = $('si-from'), tEl = $('si-to');
  if (!tEl.value) tEl.value = _isoDay(new Date());
  const q = `customer=${encodeURIComponent(cust)}&project=${encodeURIComponent(proj)}`;
  const rng = () => `&from=${fEl.value}&to=${tEl.value}`;
  if (!fEl.value) {
    const first = await api('GET', `/api/soll-ist?${q}`);   // ungefiltert, liefert first_date
    fEl.value = first.first_date || tEl.value;
  }
  _siData = await api('GET', `/api/soll-ist?${q}${rng()}`);
  _renderSollIst();
  $('btn-si-export').disabled = false;
}

function exportSollIst() {
  const cust = _siCust();
  const proj = _siProj();
  if (!cust) return;
  window.location = `/api/export/soll-ist?customer=${encodeURIComponent(cust)}&project=${encodeURIComponent(proj)}` +
    `&from=${$('si-from').value}&to=${$('si-to').value}`;
}

/* ── Formatierung / Farblogik ────────────────────────────────────────────── */
function _siH(v) {
  const n = parseFloat(v) || 0;
  return n.toLocaleString(_locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' h';
}
function _siPct(p) { return (p === null || p === undefined) ? '–' : Math.round(p) + ' %'; }
function _siOver(row) { return row.soll > 0 && row.ist > row.soll; }
function _siCls(row) {
  if (!(row.soll > 0)) return 'si-none';
  if (row.ist > row.soll) return 'si-over';
  if (row.pct >= 90)      return 'si-warn';
  return 'si-ok';
}
function _siSign(v) { return v > 0 ? '+' : ''; }
function _siFcOver(row) { return row.soll > 0 && row.forecast !== undefined && row.forecast > row.soll; }

/* Zweite Zeile der Gesamt-Karte: Projektfortschritt Ist gegen Soll-Plan + Go-Live —
   dieselben Werte wie Projektplan und Stammdaten (routes._project_health). Budget
   (oben) und Fortschritt (hier) sind bewusst getrennt: viel gebucht heißt nicht weit. */
function _siProgressHtml(d) {
  const pr = d.progress, gl = d.golive || {};
  if (!pr || !pr.tasks) return '';
  const ref = gl.go_live || gl.go_live_wish;
  return `<div class="si-progress">
      <div class="si-sum-head">
        <span class="si-sum-title">${esc(t('golive.progress_title'))}</span>
        <span class="si-sum-pct">${pr.ist_pct}%</span>
      </div>
      ${progressBarHtml(pr)}
      <div class="si-sum-nums">
        <span>${esc(t('golive.ist'))}: <b>${pr.ist_pct}%</b></span>
        <span>${esc(t('golive.soll'))}: <b>${pr.soll_pct}%</b></span>
        <span class="${pr.delta_pp < -10 ? 'si-over' : ''}">${esc(t(pr.delta_pp < 0 ? 'golive.behind' : 'golive.ahead', { n: Math.abs(pr.delta_pp) }))}</span>
        ${ref ? `<span class="si-golive">${icon('flag', 12)} ${esc(t(gl.go_live ? 'golive.chip' : 'golive.chip_wish'))}: <b>${esc(fmtDate(ref))}</b>${statusMarkHtml(gl.status, true)}</span>` : ''}
      </div>
    </div>`;
}

function _renderSollIst() {
  const d  = _siData;
  const el = $('si-body');
  const hasData = d && ((d.milestones && d.milestones.length) ||
                        (d.unassigned && d.unassigned.tasks && d.unassigned.tasks.length) ||
                        (d.totals && (d.totals.soll || d.totals.ist)));
  if (!hasData) { el.innerHTML = `<p class="pv-empty">${esc(t('si.no_data'))}</p>`; return; }

  const tot     = d.totals;
  const barPct  = tot.soll > 0 ? Math.min(100, Math.round(tot.ist / tot.soll * 100)) : (tot.ist > 0 ? 100 : 0);
  const overBar = _siOver(tot);

  let html = `
    <div class="si-summary">
      <div class="si-sum-head">
        <span class="si-sum-title">${esc(t('si.total'))}</span>
        <span class="si-sum-pct ${_siCls(tot)}">${_siPct(tot.pct)}</span>
      </div>
      <div class="si-bar"><div class="si-bar-fill ${overBar ? 'si-bar-over' : ''}" style="width:${barPct}%"></div></div>
      <div class="si-sum-nums">
        <span>${esc(t('si.soll'))}: <b>${_siH(tot.soll)}</b></span>
        <span>${esc(t('si.ist'))}: <b>${_siH(tot.ist)}</b></span>
        <span>${esc(t('si.diff'))}: <b class="${_siCls(tot)}">${_siSign(tot.diff)}${_siH(tot.diff)}</b></span>
        ${d.clarification_hours > 0.005 ? `<span>${esc(t('pp.kpi_clarification'))}: <b class="si-over">${_siH(d.clarification_hours)}</b></span>` : ''}
        ${tot.forecast !== undefined ? `<span>${esc(t('si.remaining'))}: <b>${_siH(tot.remaining)}</b></span>
        <span>${esc(t('si.forecast'))}: <b class="${tot.soll > 0 && tot.forecast > tot.soll ? 'si-over' : ''}">${_siH(tot.forecast)}</b></span>` : ''}
      </div>
      ${d.change_requests?.count ? `<div class="si-sum-nums">
        <span>${icon('filePlus', 12)} ${esc(t('si.change_requests', { n: d.change_requests.count }))}</span>
        <span>${esc(t('si.soll'))}: <b>${_siH(d.change_requests.soll)}</b></span>
        <span>${esc(t('si.ist'))}: <b class="${_siOver(d.change_requests) ? 'si-over' : ''}">${_siH(d.change_requests.ist)}</b></span>
      </div>` : ''}
      ${_siProgressHtml(d)}
    </div>
    <table class="si-table">
      <thead><tr>
        <th>${esc(t('si.col_name'))}</th>
        <th class="si-num">${esc(t('si.soll'))}</th>
        <th class="si-num">${esc(t('si.ist'))}</th>
        <th class="si-num">${esc(t('si.diff'))}</th>
        <th class="si-num">${esc(t('si.util'))}</th>
        <th class="si-num">${esc(t('si.remaining'))}</th>
        <th class="si-num">${esc(t('si.forecast'))}</th>
      </tr></thead>
      <tbody>`;

  const groups = [...(d.milestones || [])];
  if (d.unassigned && d.unassigned.tasks && d.unassigned.tasks.length)
    groups.push(Object.assign({ id: '__none__', name: t('si.no_milestone') }, d.unassigned));

  groups.forEach((g, gi) => {
    html += `<tr class="si-ms-row" data-on-click="_siToggle(${gi})">
      <td><span class="si-caret" id="si-caret-${gi}">▾</span> ${esc(g.name)}</td>
      <td class="si-num">${_siH(g.soll)}</td>
      <td class="si-num ${_siCls(g)}">${_siH(g.ist)}</td>
      <td class="si-num ${_siCls(g)}">${_siSign(g.diff)}${_siH(g.diff)}</td>
      <td class="si-num ${_siCls(g)}">${_siPct(g.pct)}</td>
      <td class="si-num">${g.remaining !== undefined ? _siH(g.remaining) : '–'}</td>
      <td class="si-num${_siFcOver(g) ? ' si-over' : ''}">${g.forecast !== undefined ? _siH(g.forecast) : '–'}</td>
    </tr>`;
    // Gekennzeichnete Unteraufgaben bekommen eine eigene Zeile unter ihrer Hauptaufgabe
    // (ihre Stunden stecken schon in deren Werten)
    const rows = (g.tasks || []).flatMap(tk =>
      [tk, ...(tk.subtasks || []).filter(s => s.change_request).map(s => ({ ...s, isSub: true }))]);
    rows.forEach(tk => {
      html += `<tr class="si-task-row si-task-link si-grp-${gi}" data-si-task="${esc(tk.id)}" data-on-click="_siEntries('${escJs(tk.id)}',${gi})">
        <td class="si-task-name${tk.isSub ? ' si-sub' : ''}"><button type="button" class="si-task-btn" aria-expanded="false" title="${esc(t('si.show_entries'))}"><span class="si-caret" aria-hidden="true">▸</span>${tk.isSub ? '↳ ' : ''}${tk.ticket_id ? `<span class="si-tkt">${esc(tk.ticket_id)}</span> ` : ''}${esc(tk.title)}</button> ${changeRequestBadgeHtml(tk)}</td>
        <td class="si-num">${_siH(tk.soll)}</td>
        <td class="si-num ${_siCls(tk)}">${_siH(tk.ist)}</td>
        <td class="si-num ${_siCls(tk)}">${_siSign(tk.diff)}${_siH(tk.diff)}</td>
        <td class="si-num ${_siCls(tk)}">${_siPct(tk.pct)}</td>
        <td class="si-num"${tk.remaining_source === 'manual' ? ` title="${esc(t('modal.remaining_manual', { forecast: _siH(tk.forecast), pct: tk.progress }))}"` : ''}>${tk.remaining !== undefined ? _siH(tk.remaining) + (tk.remaining_source === 'manual' ? ' ✎' : '') : '–'}</td>
        <td class="si-num${_siFcOver(tk) ? ' si-over' : ''}">${tk.forecast !== undefined ? _siH(tk.forecast) : '–'}</td>
      </tr>`;
    });
    if (!(g.tasks || []).length) {
      html += `<tr class="si-task-row si-grp-${gi} si-empty-grp"><td colspan="7">${esc(t('si.no_tasks'))}</td></tr>`;
    }
  });

  html += `</tbody></table>`;
  el.innerHTML = html;
}

/* Einzelne Buchungen einer Aufgabe unter ihrer Zeile auf- und zuklappen, im gewählten Zeitraum.
   Der Klick auf den Knopf (auch per Tastatur) steigt zur Zeile auf. */
async function _siEntries(id, gi) {
  const row = document.querySelector(`#si-body tr[data-si-task="${CSS.escape(id)}"]`);
  if (!row) return;
  const btn = row.querySelector('.si-task-btn'), caret = row.querySelector('.si-caret');
  const old = row.nextElementSibling;
  if (old && old.classList.contains('si-entries-row')) {
    old.remove();
    btn.setAttribute('aria-expanded', 'false');
    caret.textContent = '▸';
    return;
  }
  btn.setAttribute('aria-expanded', 'true');
  caret.textContent = '▾';
  row.insertAdjacentHTML('afterend',
    `<tr class="si-task-row si-entries-row si-grp-${gi}"><td colspan="7"><p class="hint">${esc(t('common.loading'))}</p></td></tr>`);
  const cell = row.nextElementSibling.firstElementChild;   // nach Zuklappen/Neuladen nicht mehr im Dokument
  const d = await api('GET', `/api/tasks/${encodeURIComponent(id)}/time-entries?from=${$('si-from').value}&to=${$('si-to').value}`);
  if (!apiOk(d)) { cell.innerHTML = `<p class="hint">${esc(d.error || 'Error')}</p>`; return; }
  cell.innerHTML = _siEntriesHtml(d, id);
}

function _siEntriesHtml(d, id) {
  const list = [...(d.entries || [])].sort((a, b) => (a.entry_date || '').localeCompare(b.entry_date || ''));
  const hidden = d.hidden_hours
    ? `<p class="hint">${esc(t('timejs.hidden_entries', { h: _fmtHours2(d.hidden_hours) }))}</p>` : '';
  if (!list.length) return hidden || `<p class="hint">${esc(t('si.no_entries'))}</p>`;
  return `<table class="si-entries"><thead><tr>
      <th>${esc(t('timejs.th_date'))}</th><th>${esc(t('timejs.th_employee'))}</th><th>${esc(t('timejs.th_activity'))}</th>
      <th>${esc(t('time.text_label'))}</th><th class="si-num">${esc(t('timejs.th_hours'))}</th></tr></thead>
    <tbody>${list.map(e => `<tr>
      <td class="si-e-date">${esc(fmtDate(e.entry_date))}</td>
      <td>${esc(employees[e.employee_role]?.name || e.employee_role || '–')}</td>
      <td>${esc(tActivity(e.activity_type))}</td>
      <td class="si-e-text">${e.subtask_id && e.subtask_id !== id ? `<span class="si-e-sub">↳ ${esc(e.subtask_title)}</span>` : ''}${esc(e.text || '–')}${
        e.over_budget_reason ? `<span class="si-e-reason">${esc(t('timejs.budget_reason_label'))} ${esc(e.over_budget_reason)}</span>` : ''}</td>
      <td class="si-num">${_siH(e.hours)}</td></tr>`).join('')}</tbody></table>${hidden}`;
}

function _siToggle(gi) {
  const rows  = document.querySelectorAll('.si-grp-' + gi);
  const caret = $('si-caret-' + gi);
  let collapsed = false;
  rows.forEach(r => {
    r.classList.toggle('si-collapsed');
    if (r.classList.contains('si-collapsed')) collapsed = true;
  });
  if (caret) caret.textContent = collapsed ? '▸' : '▾';
}
