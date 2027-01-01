/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Aktionsliste: betroffene Aufgaben einer Abwesenheit klären ─────────────
   Öffnet sich direkt nach dem Speichern einer Abwesenheit, sobald Aufgaben der
   Person in den Zeitraum fallen; außerdem über die Liste im Melde-Dialog und per
   Direktlink /?absence=<id> aus dem Admin-Bereich.

   Je Zeile drei Entscheidungen:
     ignorieren  — nichts wird geschrieben, der Engpass bleibt bewusst stehen
     verschieben — Datumsfeld, vorbelegt mit dem ersten freien Arbeitstag nach
                   der Abwesenheit (Server: routes._first_free_day)
     umverteilen — erst dann erscheint die Mitarbeiterauswahl mit Kapazitätslage

   Geschrieben wird gesammelt über POST /api/absences/<id>/resolve, je Zeile als
   bedingtes UPDATE gegen den Stand, aus dem die Liste gebaut wurde — wer die
   Aufgabe inzwischen bewegt hat, erzeugt eine Konfliktmeldung statt eines
   stillen Überschreibens. Danach öffnet sich der Sammel-Mailentwurf an den
   Mitarbeiter (mailto:, kein SMTP); am Ende nennt er je Kunde den
   Hauptansprechpartner aus dem Kundenstamm.

   Die Kapazitätszelle rechnet mit _colCapacity() aus board.js — derselbe Wert
   wie im Spaltenkopf — und zieht die in der Liste bereits umverteilten Stunden
   ab, analog zu _dpFree in der Auto-Verteilung. */

let _acAbsence = null;
let _acRows    = [];
let _acAi      = null;    // { chunk } wenn die AI-Umverteilung angeboten wird
let _acRun     = 0;       // Lauf-Marke: ein geschlossener/neu geöffneter Dialog bricht den Lauf ab

async function openAbsConflicts(absenceId, opts) {
  const o = opts || {};
  const res = await api('GET', `/api/absences/${encodeURIComponent(absenceId)}/conflicts`);
  if (!apiOk(res)) { reportFail(res, 'ac.err_load'); return false; }
  const rows = Array.isArray(res.rows) ? res.rows : [];
  if (!rows.length) {
    if (!o.quiet) showToast(t('ac.none'), 'ok');
    return false;
  }
  _acAbsence = res.absence;
  _acRun++;
  _acAi = res.ai ? { chunk: Math.max(1, res.max_chunk || 3) } : null;
  _acRows = rows.map(r => ({ ...r, choice: 'ignore', newDue: r.suggested_due || '', target: '', ai: '', aiNote: '' }));
  _acHideMsg();
  _acAiButton(false);
  $('ac-who').textContent = `— ${_absName(_acAbsence.role)}, ${_absRange(_acAbsence)}`;
  _acRender();
  $('abs-conflicts-backdrop').classList.remove('hidden');
  return true;
}

function closeAbsConflicts() {
  $('abs-conflicts-backdrop').classList.add('hidden');
  _acRun++;
  _acAbsence = null;
  _acRows = [];
}

/* ── Kapazität ──────────────────────────────────────────────────────────── */
function _acFree(role) {
  const cap = _colCapacity();
  if (!(_netCapWeek(employees[role]) > 0)) return null;
  const moved = _acRows
    .filter(r => r.choice === 'handover' && r.target === role)
    .reduce((s, r) => s + (parseFloat(r.estimated_hours) || 0), 0);
  const total = cap.cap[role] || 0;
  return { free: total - (cap.load[role] || 0) - moved, cap: total, period: _periodText(cap.days, cap.horizon) };
}

function _acCapCell(row) {
  if (row.choice !== 'handover' || !row.target || row.target === 'inbox') return '';
  const f = _acFree(row.target);
  if (!f) return `<span class="dp-unknown" title="${esc(t('blk.dp_no_capacity_title'))}">— ${esc(t('blk.dp_no_capacity'))}</span>`;
  const over = f.free < 0;
  const txt = over
    ? t('blk.dp_over', { over: fmtHours(-f.free) })
    : t('blk.dp_free', { free: fmtHours(f.free), cap: fmtHours(f.cap) });
  return `<span class="dp-free${over ? ' dp-over' : ''}" title="${esc(t('ac.cap_title', { period: f.period }))}">${esc(txt)}</span>`;
}

/* Mitarbeiter-Auswahl: dieselbe Beschriftung wie überall im Board (Muster
   _subtaskRoleOptions in modal.js), ohne die abwesende Person selbst. Der Eingang bleibt
   wählbar — „zurück in den Eingang" ist eine legitime Entscheidung. */
function _acRoleOptions(row) {
  const opts = _allRoles().filter(role => role !== row.role).map(role => {
    const label = role === 'inbox'
      ? tRole('inbox', config.roles[role]?.label ?? 'Eingang')
      : (employees[role]?.name || tRole(role, config.roles[role]?.label || role));
    return `<option value="${esc(role)}"${role === row.target ? ' selected' : ''}>${esc(label)}</option>`;
  }).join('');
  return `<option value="">${esc(t('ac.pick_person'))}</option>` + opts;
}

/* ── Darstellung ────────────────────────────────────────────────────────── */
function _acRender() {
  const heute = _isoDay(new Date());
  const head = `<thead><tr>
      <th>${esc(t('ac.col_task'))}</th>
      <th>${esc(t('ac.col_due'))}</th>
      <th class="dp-num">${esc(t('blk.dp_col_est'))}</th>
      <th>${esc(t('ac.col_decision'))}</th>
      <th>${esc(t('ac.col_detail'))}</th>
    </tr></thead>`;
  // Loopvariable heißt `row`, NIEMALS `t` — das würde die globale t() überschatten.
  const body = _acRows.map(row => {
    const ticket = row.ticket_id ? `<span class="ac-ticket">${esc(row.ticket_id)}</span> ` : '';
    const detail = row.choice === 'shift'
      ? `<input type="date" class="ac-date" min="${heute}" value="${esc(row.newDue)}" aria-label="${esc(t('ac.new_due_al', { title: row.title }))}">`
      : row.choice === 'handover'
        ? `<div class="ac-handover"><select class="ac-role" aria-label="${esc(t('ac.target_al', { title: row.title }))}">${_acRoleOptions(row)}</select>
             <span class="ac-cap">${_acCapCell(row)}</span>
             ${row.ai === 'proposed' ? `<span class="ac-ai-note" title="${esc(row.aiNote || '')}">${icon('sparkles', 11)}${esc(t('ac.ai_proposed'))}${row.aiNote ? ` — ${esc(row.aiNote)}` : ''}</span>` : ''}</div>`
        : row.ai === 'unplaceable'
          ? `<span class="ac-ai-note ac-ai-bad" title="${esc(row.aiNote || '')}">${esc(t('ac.ai_unplaceable'))}${row.aiNote ? ` — ${esc(row.aiNote)}` : ''}</span>`
          : row.ai === 'error'
            ? `<span class="ac-ai-note ac-ai-bad">${esc(t('ac.ai_row_err', { msg: row.aiNote || '' }))}</span>`
            : `<span class="ac-ignore-note">${esc(t('ac.ignore_note'))}</span>`;
    return `<tr data-id="${esc(row.id)}" class="ac-row ac-row-${row.choice}">
      <td class="ac-task">
        <div class="ac-title-line">${ticket}<span class="ac-title">${esc(row.title || '')}</span>${row.customer ? ` <span class="ac-cust">${esc(row.customer)}</span>` : ''}</div>
        ${row.description ? `<div class="ac-desc">${esc(row.description)}</div>` : ''}
        ${row.next_step ? `<div class="ac-next">${icon('chevron', 11)}${esc(row.next_step)}</div>` : ''}
      </td>
      <td class="ac-due">${esc(fmtDate(row.due_date))}${row.priority ? `<div class="ac-prio">${esc(tPrio(row.priority))}</div>` : ''}</td>
      <td class="dp-num">${esc(row.estimated_hours ? fmtEstimate(row.estimated_hours) : '')}</td>
      <td><select class="ac-choice" aria-label="${esc(t('ac.choice_al', { title: row.title }))}">
          <option value="ignore"${row.choice === 'ignore' ? ' selected' : ''}>${esc(t('ac.act_ignore'))}</option>
          <option value="shift"${row.choice === 'shift' ? ' selected' : ''}>${esc(t('ac.act_shift'))}</option>
          <option value="handover"${row.choice === 'handover' ? ' selected' : ''}>${esc(t('ac.act_handover'))}</option>
        </select></td>
      <td class="ac-detail">${detail}</td>
    </tr>`;
  }).join('') || `<tr><td colspan="5" class="ac-empty">${esc(t('ac.none'))}</td></tr>`;
  $('ac-table').innerHTML = head + `<tbody>${body}</tbody>`;

  // Zweiter Durchgang: hat die gespeicherte Auswahl gehaftet? Fehlt die Person in
  // der Optionsliste (Sichtbarkeit, gelöscht), fiele ein <select> STILL auf die
  // erste Option — hier also auf „Mitarbeiter wählen", was beim Übernehmen auffällt.
  document.querySelectorAll('#ac-table .ac-role').forEach(sel => {
    const row = _acRows.find(r => r.id === sel.closest('tr').dataset.id);
    if (!row) return;
    sel.value = row.target;
    if (sel.value !== row.target) row.target = '';
  });
  _acSummary();
}

function _acSummary() {
  const n = c => _acRows.filter(r => r.choice === c).length;
  $('ac-summary').textContent = t('ac.summary', {
    total: _acRows.length, ignore: n('ignore'), shift: n('shift'), handover: n('handover') });
  $('ac-confirm').disabled = !(n('shift') + n('handover'));
}

function _acRefreshCaps() {
  document.querySelectorAll('#ac-table tbody tr').forEach(tr => {
    const row = _acRows.find(r => r.id === tr.dataset.id);
    const cell = tr.querySelector('.ac-cap');
    if (row && cell) cell.innerHTML = _acCapCell(row);
  });
}

function acSetAll(choice) {
  _acRows.forEach(r => { r.choice = choice; });
  _acHideMsg();
  _acRender();
}


/* ── AI-Umverteilung ────────────────────────────────────────────────────────
   Ein Klick schlägt für alle noch offenen Zeilen eine Person vor (ohne die
   abwesende). Blockweise wie die Analyse der Auto-Verteilung — gunicorn läuft mit
   einem Worker, ein einzelner Riesen-Request würde das Zeitlimit reißen. Vorschläge
   sind nur Vorbelegungen: gespeichert wird erst über „Entscheidungen übernehmen".
   Unterbringbare Zeilen werden auf „umverteilen" gestellt, nicht unterbringbare
   bleiben „ignorieren" und tragen die Begründung. */
function _acAiButton(running, done, total) {
  const btn = $('ac-ai');
  if (!btn) return;
  btn.hidden = !_acAi;
  btn.disabled = !!running;
  const label = btn.querySelector('.ac-ai-label');
  if (label) label.textContent = running ? t('ac.ai_running', { done, total }) : t('ac.ai_btn');
}

function _acAiEligible(row) {
  return row.choice === 'ignore' || (row.choice === 'handover' && row.ai === 'proposed');
}

async function acAiPropose() {
  if (!_acAi || !_acAbsence) return;
  const run = ++_acRun;
  const absId = _acAbsence.id;
  const todo = _acRows.filter(_acAiEligible);
  if (!todo.length) { _acShowMsg(t('ac.ai_nothing')); return; }
  _acHideMsg();
  // Bisherige Vorschläge der Wiederholung zurücknehmen, damit sie nicht doppelt zählen.
  todo.forEach(r => { r.ai = ''; r.aiNote = ''; if (r.choice === 'handover') { r.choice = 'ignore'; r.target = ''; } });
  _acRender();

  const queue = todo.map(r => r.id);
  let done = 0, ok = 0, none = 0, failed = 0;
  const retried = new Set();
  _acAiButton(true, 0, queue.length);
  const chunk = _acAi.chunk;
  while (queue.length) {
    const ids = queue.splice(0, chunk);
    // Hilfsbuch: alles, was in der Liste schon einer Person zugedacht ist (außer diesem Block).
    const pending = _acRows
      .filter(r => r.choice === 'handover' && r.target && r.target !== 'inbox' && !ids.includes(r.id))
      .map(r => ({ id: r.id, role: r.target }));
    const res = await api('POST', `/api/absences/${encodeURIComponent(absId)}/ai-propose`, { task_ids: ids, pending });
    if (run !== _acRun) return;            // Dialog zwischenzeitlich geschlossen/neu geöffnet
    if (!apiOk(res)) {
      _acAiButton(false);
      _acShowMsg(t('ac.ai_err', { msg: apiErr(res) }));
      _acRender();
      return;
    }
    const seen = new Set();
    for (const out of (res.rows || [])) {
      const row = _acRows.find(r => r.id === out.id);
      if (!row) continue;
      seen.add(out.id);
      if (out.status === 'skipped') {
        if (!retried.has(out.id)) { retried.add(out.id); queue.push(out.id); } else { row.ai = 'error'; row.aiNote = t('ac.ai_timeout'); failed++; }
        continue;
      }
      if (out.status === 'error') { row.ai = 'error'; row.aiNote = out.error || ''; failed++; continue; }
      row.aiNote = out.dispatch_note || out.reason || '';
      if (out.unplaceable || !out.proposed_role) { row.ai = 'unplaceable'; none++; }
      else { row.ai = 'proposed'; row.choice = 'handover'; row.target = out.proposed_role; ok++; }
    }
    // Angeforderte, aber nicht beantwortete Zeilen (Server hat sie verworfen) als Fehler.
    ids.filter(id => !seen.has(id) && !queue.includes(id)).forEach(id => {
      const row = _acRows.find(r => r.id === id);
      if (row) { row.ai = 'error'; row.aiNote = ''; failed++; }
    });
    done = todo.length - queue.length;
    _acAiButton(true, done, todo.length);
    _acRender();
  }
  _acAiButton(false);
  _acRender();
  _acShowMsg(t('ac.ai_done', { ok, none, failed }));
}

/* ── Übernehmen ─────────────────────────────────────────────────────────── */
async function acConfirm() {
  const heute = _isoDay(new Date());
  const decisions = [];
  for (const row of _acRows) {
    if (row.choice === 'ignore') continue;
    if (row.choice === 'shift' && (!row.newDue || row.newDue < heute)) {
      _acShowMsg(t('ac.err_date', { title: row.title })); return;
    }
    if (row.choice === 'handover' && !row.target) {
      _acShowMsg(t('ac.err_target', { title: row.title })); return;
    }
    decisions.push({
      task_id: row.id, action: row.choice,
      expected_role: row.role, expected_due: row.due_date,
      due_date: row.choice === 'shift' ? row.newDue : '',
      role: row.choice === 'handover' ? row.target : '',
    });
  }
  if (!decisions.length) return;
  const btn = $('ac-confirm');
  btn.disabled = true;
  const absId = _acAbsence.id;
  const res = await api('POST', `/api/absences/${encodeURIComponent(absId)}/resolve`, { decisions });
  btn.disabled = false;
  if (!apiOk(res)) { _acShowMsg(t('ac.err_save', { msg: apiErr(res) })); return; }

  const conflicts = res.conflicts || [];
  const errors = res.errors || [];
  if (res.mail) {
    const m = res.mail;
    window.location.href = `mailto:${encodeURIComponent(m.to || '')}?subject=${encodeURIComponent(m.subject)}&body=${encodeURIComponent(m.body)}`;
  }
  if ((res.shifted || 0) + (res.handed || 0)) {
    showToast(t('ac.done', { shift: res.shifted || 0, handover: res.handed || 0 }), 'ok');
  }
  await loadAll();

  if (conflicts.length || errors.length) {
    // Was geklappt hat, ist geschrieben; der Rest bleibt mit Begründung stehen.
    const gruende = conflicts.map(c => t('ac.conflict_' + (c.reason || 'moved'), { title: c.title || '' }));
    const left = await openAbsConflicts(absId, { quiet: true });
    if (!left) {
      // Nichts mehr offen (die Konfliktaufgaben liegen jetzt außerhalb) — die
      // Liste leert sich, die Meldung bleibt stehen.
      _acRows = [];
      _acRender();
      $('abs-conflicts-backdrop').classList.remove('hidden');
    }
    _acShowMsg([...gruende, ...errors].join(' · '));
    return;
  }
  closeAbsConflicts();
}

function _acShowMsg(text) {
  const el = $('ac-msg');
  el.textContent = text;
  el.hidden = false;
}

function _acHideMsg() {
  const el = $('ac-msg');
  if (el) { el.hidden = true; el.textContent = ''; }
}

/* ── Ereignisse (einmal am Container, überlebt jedes Neuzeichnen) ─────────── */
(function _acWire() {
  const tbl = $('ac-table');
  if (!tbl) return;
  tbl.addEventListener('change', e => {
    const tr = e.target.closest('tr');
    const row = tr && _acRows.find(r => r.id === tr.dataset.id);
    if (!row) return;
    if (e.target.classList.contains('ac-choice')) {
      row.choice = e.target.value;
      row.ai = ''; row.aiNote = '';
      _acHideMsg();
      _acRender();
      // Fokus zurück auf die Auswahl der Zeile — das Neuzeichnen hätte ihn genommen.
      tbl.querySelector(`tr[data-id="${CSS.escape(row.id)}"] .ac-choice`)?.focus();
      return;
    }
    if (e.target.classList.contains('ac-date')) { row.newDue = e.target.value; return; }
    if (e.target.classList.contains('ac-role')) {
      row.target = e.target.value;
      if (row.ai === 'proposed') { row.ai = ''; row.aiNote = ''; }
      // Eine Änderung verschiebt Stunden zwischen Menschen → alle Zellen neu.
      _acRefreshCaps();
    }
  });
})();
