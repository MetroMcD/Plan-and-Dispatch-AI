/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Zeiterfassung: Untermaske pro Ticket (15-Minuten-Basis) ─────────────────
   Öffnet sich aus dem Aufgabendialog; Einträge liegen in der eigenen Tabelle
   time_entries (Referenz task_id). Von/Bis optional — alternativ nur Dauer,
   der Server leitet die Zeiten dann ab 00:00 ab und rundet auf 15 Minuten. */

let _timeTaskId  = null;   // Snapshot von `editing` — Overlay liegt über dem Modal
let _timeEntries = [];
let _timeGate    = '';     // '' | 'warn' | 'block' — Budget der Aufgabe nicht freigegeben
let _timeEditId  = null;   // gesetzt = Formular bearbeitet bestehenden Eintrag

function _fmtHours2(h) {
  return fmtNum(h, 2, 2); // immer 2 Nachkommastellen
}

function openTimeTracking(taskId, taskTitle) {
  const id = (typeof taskId === 'string' && taskId) ? taskId : editing;
  if (!id) return;
  _timeTaskId = id;
  const task = tasks.find(t => t.id === _timeTaskId);
  $('time-task-title').textContent = taskTitle || (task ? task.title : '');

  // Mitarbeiter-Auswahl (ohne Eingang), vorbelegt mit dem verknüpften Mitarbeiter
  const empSel = $('time-employee');
  empSel.innerHTML = Object.entries(employees)
    .filter(([role]) => role !== 'inbox')
    .sort((a, b) => (a[1].name || a[0]).localeCompare(b[1].name || b[0], 'de'))
    .map(([role, e]) => `<option value="${esc(role)}">${esc(e.name || role)}</option>`)
    .join('');
  if (currentUser.employee_role && employees[currentUser.employee_role]) {
    empSel.value = currentUser.employee_role;
  }

  $('time-activity').innerHTML = (config.activity_types || [])
    .map(t => `<option value="${esc(t)}">${tActivity(t)}</option>`).join('');

  _timeGate = '';
  resetTimeForm();
  $('time-backdrop').classList.remove('hidden');
  loadTimeEntries();
}

function closeTimeTracking() {
  $('time-backdrop').classList.add('hidden');
  _timeTaskId = null;
  // War die Erfassung für eine Unteraufgabe (oder direkt), die Hauptaufgabe auffrischen:
  // gemergte Zeitsumme + erfasste Stunden je Unteraufgabe.
  if (editing && $('subtasks-section')?.style.display !== 'none') {
    if (typeof loadSubtasks === 'function') loadSubtasks(editing);
    updateTimeButton(editing);
  }
}

function resetTimeForm() {
  _timeEditId = null;
  $('time-date').value  = new Date().toISOString().slice(0, 10);
  $('time-start').value = '';
  $('time-end').value   = '';
  $('time-hours').value = '';
  $('time-text').value  = '';
  $('time-save-btn').textContent = t('timejs.save');
  $('time-cancel-btn').style.display = 'none';
  $('time-close-btn').style.display = '';
  _setBudgetRow(false);
  _hideTimeMsg();
  _renderTimeGate();
}

/* Hinweis „Budget nicht freigegeben"; bei 'block' ist nur das Erfassen gesperrt —
   eigene Einträge lassen sich weiter korrigieren (mehr Stunden lehnt der Server ab). */
function _renderTimeGate() {
  const el = $('time-release-msg');
  el.hidden = !_timeGate;
  el.classList.toggle('info', _timeGate === 'warn');
  el.textContent = _timeGate ? t(_timeGate === 'block' ? 'timejs.gate_block' : 'timejs.gate_warn') : '';
  $('time-save-btn').disabled = $('time-save-ai-btn').disabled = _timeGate === 'block' && !_timeEditId;
}

/* Begründungsfeld für Budgetüberschreitung ein-/ausblenden.
   readOnly: bestehende Begründungen dürfen nur Admins ändern (Server erzwingt das). */
function _setBudgetRow(show, value, readOnly) {
  const row = $('time-budget-row'), ta = $('time-budget-reason');
  row.classList.toggle('hidden', !show);
  ta.value = value || '';
  ta.readOnly = !!readOnly;
}

function _showTimeMsg(text, info) {
  const el = $('time-form-msg');
  el.textContent = text;
  el.classList.toggle('info', !!info);
  el.style.display = '';
}

function _hideTimeMsg() {
  $('time-form-msg').style.display = 'none';
}

/* Von+Bis gesetzt → Dauer live berechnen; Dauer getippt → Von/Bis leeren */
function _timeCoupling() {
  const start = $('time-start'), end = $('time-end'), hours = $('time-hours');
  const recompute = () => {
    if (start.value && end.value) {
      const [sh, sm] = start.value.split(':').map(Number);
      const [eh, em] = end.value.split(':').map(Number);
      const diff = (eh * 60 + em - sh * 60 - sm) / 60;
      hours.value = diff > 0 ? Math.floor(diff * 4 + 0.5) / 4 : '';
    }
  };
  start.addEventListener('input', recompute);
  end.addEventListener('input', recompute);
  hours.addEventListener('input', () => { start.value = ''; end.value = ''; });
}

async function loadTimeEntries() {
  if (!_timeTaskId) return;
  const data = await api('GET', `/api/tasks/${_timeTaskId}/time-entries`);
  _timeEntries = data.entries || [];
  _timeGate = data.release_gate || '';
  _renderTimeGate();
  const canEdit = e => e.username === currentUser.username || currentUser.is_admin;

  $('time-list').innerHTML = _timeEntries.length
    ? `<table class="time-table">
        <tr><th>${t('timejs.th_date')}</th><th>${t('timejs.th_employee')}</th><th>${t('timejs.th_activity')}</th><th>${t('timejs.th_from_to')}</th><th class="time-num">${t('timejs.th_hours')}</th><th>${t('timejs.th_recorded_by')}</th><th></th></tr>` +
      _timeEntries.map(e => `
        <tr>
          <td>${fmtDate(e.entry_date)}</td>
          <td>${esc(employees[e.employee_role]?.name || e.employee_role)}</td>
          <td>${tActivity(e.activity_type)}</td>
          <td>${e.start_time && e.start_time !== '00:00' ? `${esc(e.start_time)}–${esc(e.end_time)}` : '–'}</td>
          <td class="time-num">${_fmtHours2(e.hours)} h</td>
          <td class="time-muted">${esc(e.username || '')}</td>
          <td class="time-actions">${canEdit(e)
            ? `<button class="time-btn" title="${t('timejs.edit')}" data-on-click="editTimeEntry('${escJs(e.id)}')">✎</button>
               <button class="time-btn time-btn-del" title="${t('timejs.delete')}" data-on-click="deleteTimeEntry('${escJs(e.id)}')">✕</button>`
            : ''}</td>
        </tr>` +
        (e.text ? `<tr class="time-text-line"><td colspan="7">${esc(e.text)}</td></tr>` : '') +
        (e.over_budget_reason
          ? `<tr class="time-text-line time-budget-line"><td colspan="7">${t('timejs.budget_reason_label')} ${esc(e.over_budget_reason)}</td></tr>` : '')).join('') +
      '</table>'
    : `<div class="hint">${t('timejs.no_entries')}</div>`;

  if (data.hidden_hours) {
    $('time-list').insertAdjacentHTML('beforeend',
      `<div class="hint">${esc(t('timejs.hidden_entries', { h: _fmtHours2(data.hidden_hours) }))}</div>`);
  }

  const s = data.sums || {};
  $('time-sums').innerHTML = _timeEntries.length || data.hidden_hours
    ? `<div class="time-sums">${(config.activity_types || [])
        .map(t => `<span>${tActivity(t)}: <b>${_fmtHours2(s[t] || 0)} h</b></span>`).join(' · ')}
        · <span class="time-total">${t('timejs.total')} <b>${_fmtHours2(s.total || 0)} h</b></span></div>`
    : '';

  _updateTimeButtonLabel(s.total || 0);
  _modalBooked = s.total || 0;
  updateBudgetInfo();
}

function _updateTimeButtonLabel(total) {
  // setBtnLabel statt textContent: der Knopf trägt ein Icon, das sonst verloren ginge.
  setBtnLabel($('btn-time'), 'clock', total > 0
    ? t('timejs.btn_time_hours', { h: _fmtHours2(total) })
    : t('timejs.btn_time'));
}

/* Beim Öffnen des Aufgabendialogs: Summe auf dem Button anzeigen */
async function updateTimeButton(taskId) {
  _updateTimeButtonLabel(0);
  _modalBooked = 0;
  updateBudgetInfo();
  try {
    const data = await api('GET', `/api/tasks/${taskId}/time-entries`);
    _updateTimeButtonLabel(data.sums?.total || 0);
    _modalBooked = data.sums?.total || 0;
    updateBudgetInfo();
  } catch { /* Anzeige bleibt neutral */ }
}

async function saveTimeEntry(aiText) {
  if (!_timeTaskId) return;
  _hideTimeMsg();
  const start = $('time-start').value, end = $('time-end').value;
  const body = {
    entry_date:    $('time-date').value,
    employee_role: $('time-employee').value,
    activity_type: $('time-activity').value,
    text:          $('time-text').value.trim(),
    ai_text:       !!aiText,
  };
  if (start && end) {
    body.start_time = start;
    body.end_time   = end;
  } else {
    body.start_time = '';
    body.end_time   = '';
    body.hours      = $('time-hours').value.replace(',', '.');
  }
  // Schritt 1 — Budgetprüfung: hat der Server sie angefordert, ist die
  // Begründung Pflicht (gilt für normales Speichern und AI-Speichern gleichermaßen)
  if (!$('time-budget-row').classList.contains('hidden')) {
    body.over_budget_reason = $('time-budget-reason').value.trim();
    if (!body.over_budget_reason) {
      _showTimeMsg(t('timejs.reason_required'));
      $('time-budget-reason').focus();
      return;
    }
  }
  const saveBtn = $('time-save-btn'), aiBtn = $('time-save-ai-btn');
  saveBtn.disabled = aiBtn.disabled = true;
  try {
    const data = _timeEditId
      ? await api('PUT', `/api/time-entries/${_timeEditId}`, body)
      : await api('POST', `/api/tasks/${_timeTaskId}/time-entries`, body);
    if (data.budget_exceeded) {
      // Budget überschritten → Begründung anfordern, Formular bleibt stehen
      _setBudgetRow(true, $('time-budget-reason').value);
      _showTimeMsg(data.error || t('timejs.budget_exceeded'));
      $('time-budget-reason').focus();
      return;
    }
    if (data.error) { _showTimeMsg(data.error); return; }
    // Erfasst ist erfasst — die Maske schließt nach erfolgreichem Speichern
    // (normal wie mit AI-Text), statt offen zu bleiben und auf den nächsten
    // Eintrag zu warten.
    const pending = data.ai_text_pending;
    const tid = _timeTaskId;
    if (data.budget_warning) showToast(t('timejs.saved_unreleased'), 'ok');
    resetTimeForm();
    closeTimeTracking();
    if (tasks.find(x => x.id === tid)?.recurring) {   // gebuchter Termin: Fälligkeit rückt weiter
      await seriesReload();
      if (editing === tid) _loadSeries(tid);
    }
    if (pending) {
      // Eintrag ist gespeichert — die AI formuliert im Hintergrund aus. Der Dialog
      // ist schon zu, der Hinweis läuft deshalb als Toast statt als Inline-Meldung.
      showToast(t('timejs.saved_ai_pending'), 'ok');
      [6000, 15000].forEach(ms => setTimeout(() => {
        if (_timeTaskId === tid) loadTimeEntries();
      }, ms));
    }
  } finally {
    saveBtn.disabled = aiBtn.disabled = false;
    _renderTimeGate();
  }
}

function editTimeEntry(id) {
  const e = _timeEntries.find(x => x.id === id);
  if (!e) return;
  _timeEditId = id;
  $('time-date').value     = e.entry_date;
  $('time-employee').value = e.employee_role;
  $('time-activity').value = e.activity_type;
  if (e.start_time && e.start_time !== '00:00') {
    $('time-start').value = e.start_time;
    $('time-end').value   = e.end_time;
  } else {
    $('time-start').value = '';
    $('time-end').value   = '';
  }
  $('time-hours').value = e.hours;
  $('time-text').value  = e.text || '';
  _setBudgetRow(!!e.over_budget_reason, e.over_budget_reason,
                !currentUser.is_admin);
  $('time-save-btn').textContent = t('timejs.save_change');
  $('time-cancel-btn').style.display = '';
  $('time-close-btn').style.display = 'none';
  _hideTimeMsg();
  _renderTimeGate();
}

async function deleteTimeEntry(id) {
  if (!confirm(t('timejs.confirm_delete'))) return;
  const data = await api('DELETE', `/api/time-entries/${id}`);
  if (data.error) { _showTimeMsg(data.error); return; }
  if (_timeEditId === id) resetTimeForm();
  loadTimeEntries();
}

_timeCoupling();
