/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Sammel-E-Mail ───────────────────────────────────────────────────────── */
function openBulkEmail() {
  $('bulk-email-overlay').classList.remove('hidden');
  _refreshBulkCustomerFilter();
  _refreshBulkTeamFilter();
  renderBulkSections();
}

function _refreshBulkTeamFilter() {
  const sel     = $('bulk-team-filter');
  const current = sel.value;
  sel.innerHTML = `<option value="">${t('blk.all_teams')}</option>` +
    (teams || []).map(t => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('');
  if ([...sel.options].some(o => o.value === current)) sel.value = current;
}

function _refreshBulkCustomerFilter() {
  const sel     = $('bulk-customer-filter');
  const current = sel.value;
  const names   = [...new Set(tasks.map(t => t.customer).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'de'));
  sel.innerHTML = `<option value="">${t('blk.all_customers')}</option>` + names.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join('');
  if ([...sel.options].some(o => o.value === current)) sel.value = current;
}

function renderBulkSections() {
  _bulkData = {};
  const filterVal      = $('bulk-filter').value;
  const customerFilter = $('bulk-customer-filter').value;
  const teamFilter     = $('bulk-team-filter').value;
  const active         = filterVal === 'all' ? ['Neu', 'In Bearbeitung'] : [filterVal];
  const pm             = employees['pm']?.name || 'PM';

  const roles = _allRoles().filter(r =>
    r !== 'inbox' && (!teamFilter || employees[r]?.team_id === teamFilter)
  );

  const sections = roles.map(role => {
    const roleTasks = tasks.filter(t =>
      t.role === role &&
      active.includes(t.status) &&
      (!customerFilter || t.customer === customerFilter)
    );
    if (!roleTasks.length) return '';

    const emp     = employees[role] ?? {};
    const name    = emp.name  || config.roles[role]?.label || role;
    const to      = emp.email || '';
    const label   = config.roles[role]?.label || emp.name || role;
    const color   = _roleColor(role);
    const subject = customerFilter
      ? t('blk.subject_customer', { customer: customerFilter })
      : t('blk.subject_general');
    const body    = _buildBulkBody(roleTasks, name, pm);

    _bulkData[role] = { to, subject, body };

    const taskRows = roleTasks.map(t =>
      `<div class="bulk-task" data-priority="${esc(t.priority)}">` +
        `<span class="prio-dot"></span><span class="prio-warn-icon">${icon('warning', 10)}</span>` +
        `<span>${esc(t.title)}${t.customer ? `<span class="bulk-task-meta"> – ${esc(t.customer)}</span>` : ''}</span>` +
      `</div>`
    ).join('');

    return `
      <div class="bulk-role-section">
        <div class="bulk-role-header">
          <span class="bulk-role-label" style="color:${color}" title="${esc(label)} – ${esc(name)}">${esc(label)} – ${esc(name)}</span>
          <span class="bulk-role-count">${t('blk.task_count', { n: roleTasks.length })}</span>
          <button class="btn btn-email" data-on-click="openBulkMail('${escJs(role)}')">${icon('mail', 14)}${esc(t('blk.open_outlook'))}</button>
        </div>
        <div class="bulk-task-list">${taskRows}</div>
      </div>`;
  }).join('');

  $('bulk-email-sections').innerHTML = sections.trim()
    || `<div class="bulk-empty">${esc(t('blk.no_open_tasks'))}</div>`;
}

function closeBulkEmail() {
  $('bulk-email-overlay').classList.add('hidden');
  _bulkData = {};
}

async function triggerOverdueMails() {
  const btn = $('btn-overdue-mails');
  btn.disabled = true;
  // setBtnLabel statt textContent: der Knopf trägt ein Icon, das sonst bei
  // jedem Zustandswechsel verloren ginge (DESIGN.md "Falle 1").
  setBtnLabel(btn, 'mail', t('blk.creating'));
  try {
    const result = await api('POST', '/api/overdue-mails');
    if (!result.mails || result.tasks === 0) {
      setBtnLabel(btn, 'mail', t('blk.no_overdue'));
    } else {
      // mailto-Links im Browser öffnen — gestaffelt, damit der Mail-Client alle Entwürfe anlegt
      result.mails.forEach((m, i) => {
        setTimeout(() => {
          window.open(`mailto:${encodeURIComponent(m.to)}?subject=${encodeURIComponent(m.subject)}&body=${encodeURIComponent(m.body)}`, '_self');
        }, i * 800);
      });
      setBtnLabel(btn, 'mail', t('blk.overdue_result', { tasks: result.tasks, recipients: result.recipients, n: result.tasks }));
    }
  } catch (err) {
    setBtnLabel(btn, 'mail', t('blk.create_error'));
    console.error(err);
  }
  setTimeout(() => {
    btn.disabled = false;
    setBtnLabel(btn, 'mail', t('bulkmail.overdue_mails'));
  }, 3000);
}

function openBulkMail(role) {
  const d = _bulkData[role];
  if (!d) return;
  window.location.href =
    `mailto:${encodeURIComponent(d.to)}?subject=${encodeURIComponent(d.subject)}&body=${encodeURIComponent(d.body)}`;
}

function _buildBulkBody(roleTasks, recipientName, pmName) {
  const sep   = '─'.repeat(50);
  const prioEmoji = { Kritisch: '🚨', Hoch: '🔴', Mittel: '🟡', Niedrig: '🟢' };
  const lines = [
    t('blk.mail_greeting', { name: recipientName }), '',
    t('blk.mail_intro'), '',
  ];
  roleTasks.forEach((task, i) => {
    const prio = `${prioEmoji[task.priority] || '•'} ${tPrio(task.priority)}`;
    lines.push(sep);
    lines.push(`${i + 1}. ${task.title}${task.ticket_id ? '   ' + task.ticket_id : ''}`);
    lines.push(`   ${t('blk.mail_priority')}: ${prio}   |   ${t('blk.mail_status')}: ${tStatus(task.status)}`);
    if (task.customer) lines.push(`   ${t('blk.mail_customer')}: ${task.customer}`);
    if (task.project)  lines.push(`   ${t('blk.mail_project')}: ${task.project}`);
    if (task.due_date) lines.push(`   ${t('blk.mail_due')}: ${fmtDate(task.due_date)}`);
    const desc = task.structured_description || task.description;
    if (desc) { lines.push(''); lines.push(desc); }
    lines.push('');
  });
  lines.push(sep, '', t('blk.mail_footer'), '', t('blk.mail_regards'), pmName);
  return lines.join('\n');
}

/* ── Auto-Dispatch: Eingang per AI + Kapazitätsprüfung verteilen ─────────── */
let _autoDispatchBtn = null;
let _dispatchTarget  = 'inbox';   // 'inbox' (Header) | 'bulk' (Auswahl in der Aktionsleiste)

// Einstieg Header: Bei aktiver Mitarbeiter-AI-Verplanung fragen (mit/ohne Mitarbeiter),
// sonst direkt im „Ohne"-Modus laufen (nur Felder befüllen, Aufgaben bleiben im Eingang).
async function autoDispatch(btn) {
  _autoDispatchBtn = btn;
  _dispatchTarget  = 'inbox';
  // Läuft schon eine Planung, führt der Knopf zu ihr — statt einen zweiten Lauf
  // anzubieten, den der Server ohnehin mit 409 abweisen würde.
  const laufend = (typeof _bellRuns !== 'undefined') && _bellRuns.find(r => r.status === 'running');
  if (laufend) { dpOpenRun(laufend.id); return; }
  _openDispatchChoice();
}

// Einstieg Bulk-Bar: dieselbe Mit/Ohne-Logik, aber auf die aktuell gewählten Aufgaben.
async function bulkDispatch() {
  if (!selectedIds.size) return;
  _autoDispatchBtn = $('bulk-btn-dispatch');
  _dispatchTarget  = 'bulk';
  _openDispatchChoice();
}

async function _openDispatchChoice() {
  if (config.dispatch_assign_employee) {
    document.getElementById('auto-dispatch-backdrop').classList.remove('hidden');
  } else {
    await runAutoDispatch(false);
  }
}

function closeAutoDispatch() {
  document.getElementById('auto-dispatch-backdrop').classList.add('hidden');
}

async function runAutoDispatch(withEmployees) {
  closeAutoDispatch();
  // Der Board-Weg (Eingang verteilen) läuft über die Bestätigungsmaske; die Auswahl
  // in der Bulk-Leiste behält den Direktweg, nur blockweise (s. _bulkDispatchRun).
  if (_dispatchTarget !== 'bulk') { await dpStart(withEmployees); return; }
  return _bulkDispatchRun(withEmployees);
}

async function _bulkDispatchRun(withEmployees) {
  const btn    = _autoDispatchBtn;
  const isBulk = true;
  if (!btn) return;
  btn.disabled = true;
  const orig = btn.innerHTML;
  btn.textContent = '…';
  try {
    // Blockweise: bulk-dispatch arbeitet sequenziell, eine 60er-Auswahl wären 60
    // serielle LLM-Aufrufe in EINER Anfrage — das reißt bei einem gunicorn-Worker
    // alle gleichzeitig bedienten Anfragen mit.
    const ids   = [...selectedIds];
    const size  = Math.max(1, _dpMaxChunk || 3);
    const r     = { candidates: 0, dispatched: 0, manual: 0, filled: 0, skipped: 0, errors: [] };
    for (let i = 0; i < ids.length; i += size) {
      const part = await api('POST', '/api/tasks/bulk-dispatch',
        { task_ids: ids.slice(i, i + size), with_employees: withEmployees });
      // Ein fehlgeschlagener Lauf zeigte bisher „✓ 0" — nicht zu unterscheiden
      // von „es gab nichts zu verteilen".
      if (!apiOk(part)) {
        showToast(t('err.dispatch', { msg: apiErr(part) }));
        btn.innerHTML = orig;
        return;
      }
      r.candidates += part.candidates ?? 0;
      r.dispatched += part.dispatched ?? 0;
      r.manual     += part.manual ?? 0;
      r.filled     += part.filled ?? 0;
      r.skipped    += part.skipped ?? 0;
      r.errors.push(...(part.errors || []));
    }
    if ((r.candidates ?? 0) === 0) {
      btn.textContent = '✓';
    } else {
      btn.textContent = withEmployees
        ? `✓ ${r.dispatched ?? 0}${r.manual ? ` · 📌 ${r.manual}` : ''}`
        : `✓ ${r.filled ?? 0}`;
      if (isBulk) { selectedIds.clear(); updateBulkBar(); }
      await loadAll();
    }
    if (r.errors && r.errors.length) {
      showToast(t('blk.dispatch_errors') + ' ' + r.errors.join(' · '));
    }
    setTimeout(() => { btn.innerHTML = orig; }, 3000);
  } finally {
    btn.disabled = false;
  }
}


/* ══════════════════════════════════════════════════════════════════════════
   Auto-Dispatch mit Bestätigungsmaske

   Zwei Phasen: die Analyse klassifiziert BLOCKWEISE (der Server deckelt die
   Blockgröße aus `ai_timeout`, der Client wächst von unten heran) und speichert
   die Feldanreicherung sofort. Offen bleibt allein die Mitarbeiterzuordnung —
   die schreibt erst `dpConfirm()`, genau so, wie sie in der Maske steht.
   ══════════════════════════════════════════════════════════════════════════ */

let _dpRows      = [];     // Zeilen der Maske (Reihenfolge = Anzeige)
let _dpMeta      = {};     // id → Kandidatendaten aus /candidates
let _dpCap       = {};     // role → {cap, load, free} — Grundlast vom Server
let _dpQueue     = [];     // noch nicht analysierte ids
let _dpTotal     = 0;
let _dpDone      = 0;
let _dpCancelled = false;
let _dpAssign    = true;
let _dpMaxChunk  = 3;      // Serverdeckel; auch der Bulk-Weg nutzt ihn
let _dpChunk     = 3;      // aktuelle Blockgröße (wächst, solange die Blöcke flott sind)
let _dpBusy      = false;

const _DP_GROW_UNDER_MS = 45000;   // Block war schnell → nächster darf größer sein

function _dpEl(id) { return document.getElementById(id); }

/* ── Hintergrund-Planung ─────────────────────────────────────────────────
   Der Server plant allein (POST …/runs), der Dialog schließt sofort. Das Ergebnis
   holt die Glocke ab (aibell.js); ein Klick dort öffnet diese Maske über
   dpOpenRun(). Die Maske rechnet mit denselben Zeilen und Funktionen wie zuvor —
   nur kommen die Zeilen jetzt aus dem gespeicherten Lauf statt aus einer
   Blockschleife im Browser. */
let _dpRunId     = null;   // gerade geöffneter Lauf
let _dpRunStatus = '';     // running | ready | error | done
let _dpPoll      = null;   // Takt, solange ein laufender Lauf offen ist
const _dpChoices = {};     // runId → {taskId: chosen} — Übersteuerungen überleben Schließen/Öffnen
const _DP_STALE_MS = 24 * 3600 * 1000;

async function dpStart(withEmployees) {
  const parked = !!_dpEl('dp-parked')?.checked;
  const res = await api('POST', '/api/tasks/auto-dispatch/runs',
    { with_employees: !!withEmployees, include_parked: parked });
  if (!apiOk(res)) {
    // Eigene laufende Planung: dorthin führen statt nur abzulehnen.
    if (res?.run_id) { showToast(t('blk.dp_running_already')); dpOpenRun(res.run_id); return; }
    showToast(t('err.dispatch', { msg: apiErr(res) }));
    return;
  }
  if (!res.total) { showToast(t('blk.dp_nothing'), 'ok'); return; }
  showToast(t('blk.dp_started', { n: res.total }), 'ok');
  bellTrack();
}

async function dpOpenRun(runId) {
  const run = await api('GET', `/api/tasks/auto-dispatch/runs/${encodeURIComponent(runId)}?seen=1`);
  if (!apiOk(run)) { showToast(apiErr(run)); return; }
  if (_dpRunId !== runId) _dpHideMsg();
  _dpRunId = runId;
  _dpApplyRun(run);
  _dpEl('dispatch-preview-backdrop').classList.remove('hidden');
  loadBell();   // Zähler sofort nachziehen — das Öffnen hat den Lauf als gesehen markiert
  if (run.status === 'running') _dpStartPoll(); else _dpStopPoll();
}

function _dpApplyRun(run) {
  _dpAssign    = !!run.assign;
  _dpRunStatus = run.status;
  _dpTotal     = run.total || 0;
  _dpDone      = run.analyzed || 0;
  _dpBusy      = run.status === 'running';
  _dpQueue     = [];
  _dpCap       = run.capacity || {};
  const saved  = (_dpChoices[run.id] = _dpChoices[run.id] || {});
  _dpRows = (run.rows || []).map(row => ({
    ...row, chosen: saved[row.id] ?? _dpDefaultChoice(row, row),
  }));
  _dpMeta = Object.fromEntries(_dpRows.map(r => [r.id, r]));

  const offen = run.status === 'running' || run.status === 'ready';
  _dpEl('btn-dp-confirm').classList.toggle('hidden', !_dpAssign);
  _dpEl('btn-dp-discard').classList.toggle('hidden', !_dpAssign || !offen);
  const alt = Date.now() - new Date(run.created_at).getTime() > _DP_STALE_MS;
  _dpEl('dp-stale').hidden = !(alt && run.status === 'ready' && _dpAssign);
  if (run.status === 'error') _dpShowMsg(t('bell.run_error_msg', { msg: run.error || '' }));

  _dpRenderProgress();
  _dpRenderTable();
  _dpUpdateConfirm();
}

function _dpUpdateConfirm() {
  const btn   = _dpEl('btn-dp-confirm');
  const ready = _dpRows.filter(r => r.status === 'ok').length;
  btn.disabled    = !ready || _dpBusy || _dpRunStatus !== 'ready';
  btn.textContent = ready ? t('blk.dp_confirm_n', { n: ready }) : t('blk.dp_confirm');
}

/* Offene Maske eines laufenden Laufs live nachziehen. */
function _dpStartPoll() {
  if (_dpPoll) return;
  _dpPoll = setInterval(async () => {
    if (document.hidden || !_dpRunId) return;
    const run = await api('GET', `/api/tasks/auto-dispatch/runs/${encodeURIComponent(_dpRunId)}?seen=1`);
    if (!apiOk(run)) return;
    _dpApplyRun(run);
    if (run.status !== 'running') { _dpStopPoll(); loadBell(); }
  }, 3000);
}

function _dpStopPoll() {
  clearInterval(_dpPoll);
  _dpPoll = null;
}

/* Vorbelegung der Auswahl: geparkte Zeilen auf „manuell planen", sonst der Vorschlag. */
function _dpDefaultChoice(row, meta) {
  if (row.status !== 'ok') return '__retry__';
  if (row.parked || meta.parked) return '__park__';
  const role = row.proposed_role || 'inbox';
  return role === 'inbox' ? '__retry__' : role;
}

/* Vormerkungen für den nächsten Block — NUR id + Rolle; Stunden holt der Server
   aus der Datenbank, damit der Client die Kapazitätsrechnung nicht verfälschen kann. */
function _dpPending() {
  return _dpRows
    .filter(r => r.status === 'ok' && r.chosen && !String(r.chosen).startsWith('__'))
    .map(r => ({ id: r.id, role: r.chosen }));
}

function _dpRenderProgress() {
  const el = _dpEl('dp-progress');
  if (!el) return;
  const done = Math.min(_dpDone, _dpTotal);
  el.textContent = (done >= _dpTotal && !_dpQueue.length)
    ? t('blk.dp_progress_done', { total: _dpTotal })
    : t('blk.dp_progress', { done, total: _dpTotal });
  el.classList.toggle('dp-progress-busy', _dpBusy);
}

/* Freie Stunden einer Rolle: Grundlast vom Server minus das, was in der Maske
   aktuell auf sie steht. Rollen ohne gepflegte Wochenstunden fehlen in _dpCap —
   dort steht „keine Kapazitätsdaten", nie grün und nie rot. */
function _dpFree(role) {
  const base = _dpCap[role];
  if (!base) return null;
  const used = _dpRows
    .filter(r => r.chosen === role)
    .reduce((a, r) => a + (parseFloat(r.estimated_hours) || 0), 0);
  return { free: base.cap - base.load - used, cap: base.cap };
}

function _dpCapCell(row) {
  if (row.status !== 'ok') return '';
  if (row.chosen === '__park__') return `<span class="imp-res-badge unknown">📌 ${esc(t('blk.dp_parked_badge'))}</span>`;
  if (row.chosen === '__retry__') return '';
  const f = _dpFree(row.chosen);
  if (!f) return `<span class="dp-unknown" title="${esc(t('blk.dp_no_capacity_title'))}">— ${esc(t('blk.dp_no_capacity'))}</span>`;
  const cls  = f.free < 0 ? ' dp-over' : '';
  const txt  = f.free < 0
    ? t('blk.dp_over', { over: fmtHours(-f.free) })
    : t('blk.dp_free', { free: fmtHours(f.free), cap: fmtHours(f.cap) });
  // Der Server urteilt je Aufgabe gegen deren eigene Frist, die Spalte zeigt EIN
  // gemeinsames Fenster — der tatsächliche Serverbefund gehört daher ins title.
  const note = row.dispatch_note ? ` ${row.dispatch_note}` : '';
  return `<span class="dp-free${cls}" title="${esc((row.reason || '') + note)}">${esc(txt)}</span>`;
}


function _dpRoleOptions(row) {
  // _subtaskRoleOptions (modal.js) baut die kanonische Mitarbeiterliste inkl.
  // „selected" — dieselbe Beschriftung wie überall sonst im Board.
  const emps = _subtaskRoleOptions(String(row.chosen).startsWith('__') ? '' : row.chosen)
    .replace(/<option value="inbox"[^>]*>.*?<\/option>/, '');
  return `<option value="__retry__"${row.chosen === '__retry__' ? ' selected' : ''}>${esc(t('blk.dp_inbox_retry'))}</option>`
       + `<option value="__park__"${row.chosen === '__park__' ? ' selected' : ''}>${esc(t('blk.dp_inbox_park'))}</option>`
       + emps;
}

function _dpRenderTable() {
  const head = `<thead><tr>
      <th>${esc(t('blk.dp_col_ticket'))}</th>
      <th>${esc(t('blk.dp_col_task'))}</th>
      <th>${esc(t('blk.dp_col_customer'))}</th>
      <th>${esc(t('blk.dp_col_due'))}</th>
      <th>${esc(t('blk.dp_col_prio'))}</th>
      <th class="dp-num">${esc(t('blk.dp_col_est'))}</th>
      ${_dpAssign ? `<th>${esc(t('blk.dp_col_role'))}</th><th>${esc(t('blk.dp_col_capacity'))}</th>` : ''}
    </tr></thead>`;
  // Loopvariable heißt `row`, NIEMALS `t` — das würde die globale t() überschatten.
  const body = _dpRows.map(row => {
    const ticket = row.ticket_id
      ? esc(row.ticket_id)
      : (row.parent_title
          ? `<span class="dp-subtask" title="${esc(t('blk.dp_subtask_of', { title: row.parent_title }))}">↳ ${esc(row.parent_title)}</span>`
          : '');
    const bad = row.status !== 'ok';
    const note = row.status === 'error' ? (row.error || t('blk.dp_row_error'))
               : row.status === 'skipped' ? (row.skip_reason || '') : '';
    return `<tr data-id="${esc(row.id)}"${bad ? ' class="dp-bad"' : ''}>
      <td>${ticket}</td>
      <td title="${esc(row.title || '')}">${esc(row.title || '')}${note ? `<div class="dp-note">${esc(note)}</div>` : ''}${row.fallback ? `<div class="dp-fallback">${esc(t('blk.dp_fallback'))}</div>` : ''}</td>
      <td title="${esc(row.customer || '')}">${esc(row.customer || '')}</td>
      <td>${esc(row.due_date ? fmtDate(row.due_date) : '')}</td>
      <td>${esc(row.priority ? tPrio(row.priority) : '')}</td>
      <td class="dp-num">${esc(row.estimated_hours ? fmtEstimate(row.estimated_hours) : '')}</td>
      ${_dpAssign ? `<td>${bad
          ? `<button class="btn-ghost-sm" data-on-click="dpRetryRow('${escJs(row.id)}')">${esc(t('blk.dp_retry_row'))}</button>`
          : `<select class="dp-sel" data-on-change="dpSelChange(this)">${_dpRoleOptions(row)}</select>`}</td>
        <td class="dp-cap">${_dpCapCell(row)}</td>` : ''}
    </tr>`;
  }).join('');
  _dpEl('dp-table').innerHTML = head + `<tbody>${body}</tbody>`;

  // Zweiter Durchgang: prüfen, ob die Vorbelegung gehaftet hat. Fehlt die
  // vorgeschlagene Rolle in der Optionsliste (gelöschter Mitarbeiter, Sichtbarkeits-
  // filter), fällt ein <select> STILL auf die erste Option und würde den falschen
  // Menschen zuweisen.
  let missing = 0;
  document.querySelectorAll('#dp-table tbody tr').forEach(tr => {
    const sel = tr.querySelector('.dp-sel');
    if (!sel) return;
    const row = _dpRows.find(r => r.id === tr.dataset.id);
    if (!row) return;
    sel.value = row.chosen;
    if (sel.value !== row.chosen) {
      row.chosen = '__retry__';
      sel.value  = '__retry__';
      tr.classList.add('dp-warn');
      missing++;
    }
  });

  const ready  = _dpRows.filter(r => r.status === 'ok').length;
  const errors = _dpRows.length - ready;
  _dpEl('dp-summary').textContent =
    t('blk.dp_summary', { n: ready, total: _dpTotal, errors })
    + (missing ? ' · ' + t('blk.dp_role_missing') : '');
}

function dpSelChange(sel) {
  const tr  = sel.closest('tr');
  const row = _dpRows.find(r => r.id === tr.dataset.id);
  if (!row) return;
  row.chosen = sel.value;
  if (_dpRunId) (_dpChoices[_dpRunId] = _dpChoices[_dpRunId] || {})[row.id] = sel.value;
  tr.classList.remove('dp-warn');
  // Eine Änderung verschiebt Stunden zwischen zwei Mitarbeitern → alle Zellen neu.
  document.querySelectorAll('#dp-table tbody tr').forEach(other => {
    const target = other.querySelector('.dp-cap');
    const r      = _dpRows.find(x => x.id === other.dataset.id);
    if (target && r) target.innerHTML = _dpCapCell(r);
  });
  _dpUpdateConfirm();
}

/* Einzelne Fehlerzeile erneut analysieren. */
async function dpRetryRow(id) {
  const idx = _dpRows.findIndex(r => r.id === id);
  if (idx < 0) return;
  const r = await api('POST', '/api/tasks/auto-dispatch/analyze', {
    with_employees: _dpAssign, task_ids: [id], pending: _dpPending(),
  });
  if (!apiOk(r)) { showToast(t('err.dispatch', { msg: apiErr(r) })); return; }
  const row = (r.rows || [])[0];
  if (row) {
    const meta = _dpMeta[id] || {};
    _dpRows[idx] = { ...meta, ...row, chosen: _dpDefaultChoice(row, meta) };
  }
  Object.assign(_dpCap, r.capacity_base || {});
  _dpRenderTable();
}

async function dpConfirm() {
  const rows = _dpRows.filter(r => r.status === 'ok');
  if (!rows.length) return;
  const btn  = _dpEl('btn-dp-confirm');
  const orig = btn.innerHTML;
  btn.disabled  = true;
  btn.innerHTML = '<span class="spinner"></span> ' + esc(t('blk.dp_confirming'));
  const assignments = rows.map(r => ({
    task_id: r.id,
    role:    String(r.chosen).startsWith('__') ? 'inbox' : r.chosen,
    park:    r.chosen === '__park__',
  }));
  const res = await api('POST', '/api/tasks/auto-dispatch/confirm', { assignments, run_id: _dpRunId });
  if (!apiOk(res)) {
    // Maske offen lassen — die Übersteuerungen des Benutzers sind sonst verloren.
    _dpShowMsg(apiErr(res));
    btn.disabled  = false;
    btn.innerHTML = orig;
    return;
  }
  delete _dpChoices[_dpRunId];
  dpClose();
  await loadAll();
  showToast(t('blk.dp_done', { written: res.written ?? 0, parked: res.parked ?? 0 }), 'ok');
  if ((res.conflicts || []).length) {
    const detail = res.conflicts.slice(0, 5).map(c => {
      const why = { moved: t('blk.dp_conflict_moved', { role: c.role || '?' }),
                    done: t('blk.dp_conflict_done'), archived: t('blk.dp_conflict_archived'),
                    manual: t('blk.dp_conflict_manual'), gone: t('blk.dp_conflict_gone') }[c.reason] || c.reason;
      return `${c.title || c.task_id}: ${why}`;
    }).join(' · ');
    showToast(t('blk.dp_skipped', { n: res.conflicts.length }) + ' ' + detail);
  }
  if ((res.errors || []).length) showToast(res.errors.join(' · '));
  // Aufwand, der nicht vollständig in den Planungshorizont passte — nicht still teilverplanen.
  if ((res.schedule_gaps || []).length) {
    const h = res.schedule_gaps.reduce((x, g) => x + (g.unscheduled || 0), 0);
    showToast(t('blk.dp_gap', { n: res.schedule_gaps.length, h: h.toLocaleString(_locale(), { maximumFractionDigits: 1 }) }));
  }
}

/* Ergebnis verwerfen: bereits befüllte Felder bleiben, die Zuordnung entfällt,
   die Aufgaben bleiben unzugewiesen im Eingang. */
async function dpDiscard() {
  const id = _dpRunId;
  if (!id) return;
  await api('POST', `/api/tasks/auto-dispatch/runs/${encodeURIComponent(id)}/cancel`);
  delete _dpChoices[id];
  dpClose();
  loadAll();
}

/* Schließen hebt den Lauf auf — er bleibt unter der Glocke wieder zu öffnen. */
function dpClose() {
  _dpStopPoll();
  _dpEl('dispatch-preview-backdrop').classList.add('hidden');
  _dpRunId = null;
  loadBell();
}

function _dpShowMsg(text) {
  const el = _dpEl('dp-msg');
  if (!el) return;
  el.textContent = text;
  el.hidden = false;
}

function _dpHideMsg() {
  const el = _dpEl('dp-msg');
  if (el) { el.hidden = true; el.textContent = ''; }
}
