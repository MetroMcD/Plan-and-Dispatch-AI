/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Aufgabe zu einem Kunden außerhalb der eigenen Standorte: Projekt, Meilenstein und
   Ansprechpartner stehen fest (der Server behält sie), hier nur die Anzeige. */
let _modalFixed = null;

/* ── Project dropdown (filtered by customer) ─────────────────────────────── */
async function _loadModalProjects(initialProject, initialMilestoneId) {
  const customer = $('modal-customer').value.trim();
  const projSel  = $('modal-project');

  // Reset project + milestone dropdowns
  projSel.innerHTML = '<option value="">' + t('mdl.no_project') + '</option>';
  $('modal-milestone-row').style.display = 'none';
  $('modal-milestone').value = '';
  $('modal-project-open').style.display = 'none';

  if (!customer) return;

  const cust = customers.find(c => c.name === customer);
  if (!cust) {
    if (initialProject !== undefined) _modalFixed = { customer, project: initialProject, milestone: initialMilestoneId || '' };
    if (_modalFixed && _modalFixed.customer === customer) {
      if (_modalFixed.project) projSel.add(new Option(_modalFixed.project, _modalFixed.project, true, true));
      if (_modalFixed.milestone) $('modal-milestone').add(new Option('', _modalFixed.milestone, true, true));
    }
    return;
  }

  const projects = await api('GET',
    `/api/project-master?customer_id=${encodeURIComponent(cust.id)}`
  ).catch(() => []);

  if (!projects.length) return;

  projSel.innerHTML = '<option value="">' + t('mdl.no_project') + '</option>' +
    projects.map(p => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join('');

  if (initialProject) projSel.value = initialProject;
  _loadBudgetRelease();

  await _loadModalMilestones(initialMilestoneId);
}

/* ── Contact dropdown (aktive Ansprechpartner des Kunden) ────────────────── */
let _contactReq = 0;
let _modalContact = null;   // { customer, id }: beim Öffnen eingetragener Ansprechpartner
async function _loadModalContacts(initialId) {
  const row = $('modal-contact-row');
  const sel = $('modal-contact');
  const req = ++_contactReq;
  const keep = initialId !== undefined ? initialId : sel.value;
  const customer = $('modal-customer').value.trim();
  if (initialId !== undefined) _modalContact = { customer, id: initialId };
  const cust = customer && customers.find(c => c.name === customer);
  sel.innerHTML = '<option value="">' + t('modal.contact_none') + '</option>';
  row.style.display = 'none';
  if (!cust) {
    if (!customer || !editing) return;
    const { contact } = await api('GET', `/api/tasks/${encodeURIComponent(editing)}/contact`).catch(() => ({}));
    if (req !== _contactReq || !contact || customer !== $('modal-customer').value.trim()) return;
    sel.add(new Option(_modalContactLabel(contact), keep || '', true, true));
    row.style.display = '';
    return;
  }
  const dir = await api('GET', `/api/customers/${encodeURIComponent(cust.id)}/directory`).catch(() => ({}));
  if (req !== _contactReq) return;   // zwischenzeitlich anderer Kunde gewählt
  const list = ((dir && dir.contacts) || []).filter(c => c.active !== 0 && c.active !== false);
  // Eingetragen, aber nicht in der Liste (inaktiv oder Adresse eines anderen Standorts): trotzdem
  // anbieten — sonst stünde die Auswahl auf „keiner“ und Speichern würde ihn entfernen.
  let extra = null;
  if (keep && editing && _modalContact?.id === keep && _modalContact.customer === customer
      && !list.some(c => c.id === keep)) {
    const { contact } = await api('GET', `/api/tasks/${encodeURIComponent(editing)}/contact`).catch(() => ({}));
    if (req !== _contactReq) return;
    extra = new Option(contact?.id === keep ? _modalContactLabel(contact) : '—', keep);
  }
  if (!list.length && !extra) return;
  sel.innerHTML += list.map(c => {
    const name = [c.first_name, c.last_name].filter(Boolean).join(' ') || '—';
    return `<option value="${esc(c.id)}">${esc(name)}</option>`;
  }).join('');
  if (extra) sel.add(extra);
  if (keep) sel.value = keep;
  row.style.display = '';
}

function _modalContactLabel(c) {
  const name = [c.first_name, c.last_name].filter(Boolean).join(' ') || c.email || '—';
  return [name, c.phone || c.mobile, c.email].filter(Boolean).join(' · ');
}

/* ── Milestone dropdown ──────────────────────────────────────────────────── */
async function _loadModalMilestones(initialId) {
  const customer = $('modal-customer').value.trim();
  const project  = $('modal-project').value.trim();
  const row = $('modal-milestone-row');
  const sel = $('modal-milestone');
  // Link zur Projektseite (Issue #20) — nur mit Kunde und Projekt
  $('modal-project-open').style.display = customer && project ? '' : 'none';

  if (!customer || !project) {
    row.style.display = 'none';
    sel.value = '';
    return;
  }

  const milestones = await api('GET',
    `/api/milestones?customer=${encodeURIComponent(customer)}&project=${encodeURIComponent(project)}`
  ).catch(() => []);

  if (!milestones.length) {
    row.style.display = 'none';
    sel.value = '';
    return;
  }

  const target = initialId !== undefined ? initialId : sel.value;
  sel.innerHTML = '<option value="">' + t('mdl.no_milestone') + '</option>' +
    milestones.map(m =>
      `<option value="${esc(m.id)}">${esc(m.name)}${m.due_date ? ' (' + fmtDate(m.due_date) + ')' : ''}</option>`
    ).join('');
  if (target) sel.value = target;
  row.style.display = '';
}

/* Team + Standort des zugewiesenen Mitarbeiters: Logos, wenn hinterlegt —
   sonst Teamname als Text-Badge (Standort ohne Logo bleibt unsichtbar) */
function _updateModalTeam() {
  const img    = $('modal-team-logo');
  const locImg = $('modal-location-logo');
  const name   = $('modal-team-name');
  if (!img || !name) return;
  img.classList.add('hidden');
  locImg?.classList.add('hidden');
  const av = $('modal-role-avatar');
  if (av) av.innerHTML = roleAvatar($('modal-role').value, 'avatar-card');
  name.classList.add('hidden');
  const role = $('modal-role').value;
  const team = (teams || []).find(t => t.id === employees[role]?.team_id);
  const loc  = (locations || []).find(l => l.id === employees[role]?.location_id);
  if (locImg && loc?.logo) {
    locImg.src   = loc.logo;
    locImg.title = loc.name;
    locImg.classList.remove('hidden');
  }
  if (!team) return;
  if (team.logo) {
    img.src   = team.logo;
    img.title = team.name;
    img.classList.remove('hidden');
  } else {
    name.textContent = team.name;
    name.classList.remove('hidden');
  }
}

/* ── Gestufte Neuanlage ──────────────────────────────────────────────────── */
/* Reduziert = nur die Felder, die vor dem Einfügen eines Textes sinnvoll sind.
   „Zugewiesen an" bleibt bewusst sichtbar: „+ Aufgabe hinzufügen" im Spaltenkopf
   belegt es vor, und eine verborgene Voreinstellung wäre eine stille Zuweisung. */
function _setTaskFieldsReduced(reduced) {
  // Die betroffenen .js-more-Felder liegen jetzt auf BEIDEN Seiten der Schale.
  $('task-shell').classList.toggle('is-reduced', reduced);
  const btn = $('task-more-toggle');
  btn.style.display = reduced ? '' : 'none';
  btn.setAttribute('aria-expanded', reduced ? 'false' : 'true');
}

function showAllTaskFields() {
  _setTaskFieldsReduced(false);
}

/* ── Selten Gebrauchtes erst bei Bedarf ──────────────────────────────────── */
/* Beim Bearbeiten stehen Unteraufgaben, Verkettung und Beteiligte nur da, wenn es
   welche gibt oder der Benutzer sie über „Hinzufügen“ geholt hat. Einmal gezeigt,
   bleibt ein Abschnitt bis zum Schließen stehen. Die Neuanlage zeigt weiter alles. */
let _taskExtras = new Set();

function _renderTaskExtras() {
  const isNew = !editing;
  if (_subtasks.length) _taskExtras.add('subtasks');
  if (_deps.predecessors.length || _deps.successors.length || _deps.hidden_predecessors || _deps.hidden_successors) _taskExtras.add('deps');
  if ($('modal-participants').querySelector('.p-chip.active')) _taskExtras.add('participants');
  const top = !isNew && !document.body.classList.contains('read-only') && $('subtasks-section').style.display !== 'none';     // Unteraufgaben haben keine eigenen
  const chain = !isNew && $('deps-section').style.display !== 'none';       // Serien lassen sich nicht verketten
  const people = (config.participants ?? []).length > 0;
  $('subtasks-section').hidden = !_taskExtras.has('subtasks');
  $('deps-section').hidden = !_taskExtras.has('deps');
  $('participants-section').hidden = !people || !(isNew || _taskExtras.has('participants'));
  $('btn-add-subtask').hidden = $('btn-add-change-request').hidden = !top;
  $('btn-add-deps').hidden = !chain || _taskExtras.has('deps');
  $('btn-add-participants').hidden = !people || _taskExtras.has('participants');
  const any = [...$('task-add-row').querySelectorAll('button')].some(b => !b.hidden);
  $('task-add-row').style.display = !isNew && any ? '' : 'none';
}

function showTaskExtra(key) {
  _taskExtras.add(key);
  _renderTaskExtras();
  // Der Knopf ist jetzt weg — der Fokus geht in den Abschnitt, den er geöffnet hat.
  const target = key === 'deps' ? $('dep-input-pred') : $('modal-participants').querySelector('.p-chip');
  target?.focus();
  target?.scrollIntoView({ block: 'nearest' });
}

/* „Weitere Angaben“ steht offen, sobald dort etwas gesetzt ist — nichts Gesetztes ist verborgen. */
function _openTaskMore() {
  $('task-more').open = !editing || !!$('modal-followup').value || $('modal-series').checked
    || $('modal-manual-planning').checked || $('modal-change-request').checked;
}

/* Zugeklappte Blöcke beim Öffnen des Dialogs. Die Beschreibung bleibt offen, solange es
   noch keine strukturierte Aufgabe gibt: dann ist sie der einzige Inhalt. */
function _initTaskFolds(task) {
  _taskExtras = new Set();
  $('budget-more').open = !task;
  _openTaskMore();
  const desc = (task?.description ?? '').trim();
  $('desc-more').hidden = !task;
  $('desc-more').open = !!task && !!desc && !(task.structured_description ?? '').trim();
  $('desc-more-sum').textContent = desc.split('\n').find(l => l.trim()) ?? '';
  _renderTaskExtras();
}

/* ── Modal: open ─────────────────────────────────────────────────────────── */
/* `opts.intakeText` füllt bei der Neuanlage das Rohtext-Feld vor — genutzt vom
   Wiedereinstieg aus einem gescheiterten Glocken-Eintrag. */
let _modalBaseUpdated = '';   // updated_at der Aufgabe beim Öffnen des Dialogs

function openModal(taskId, opts) {
  editing    = taskId ?? null;
  _emailData = {};
  const task = taskId ? tasks.find(t => t.id === taskId) : null;
  // Versionsstand, auf dem diese Maske aufbaut (Lost-Update-Schutz, s. saveTask)
  _modalBaseUpdated = task ? (task.updated_at || '') : '';

  $('modal-title-label').textContent = task ? t('mdl.edit_task') : t('mdl.new_task');

  // Rohtext-Block umhängen: bei der Neuanlage steht er als Eingangstor ganz oben
  // („Aufgabe aus Text erzeugen"), beim Bearbeiten wieder an seiner alten Stelle als
  // CRM-Beschreibung — der Rohtext aus Ingest/Outlook/HubSpot bleibt so sichtbar.
  // Beschriftungen werden bei JEDEM Öffnen gesetzt: applyI18n schreibt beim Laden die
  // Edit-Fassung aus data-i18n.
  const _neu = !task;
  (_neu ? $('intake-slot') : $('desc-slot')).appendChild($('desc-block'));
  // Beschriftung und Hinweis sind in BEIDEN Modi gleich: das Feld ist immer der
  // Eingang der Maske. Unterschiedlich bleiben nur Platzhalter und Knopftext.
  $('modal-desc-label-text').textContent = t('modal.crm_desc');
  $('modal-desc-hint').textContent       = t('modal.crm_desc_hint');
  $('modal-desc').placeholder            = t(_neu ? 'modal.intake_ph'    : 'modal.crm_desc_ph');
  setBtnLabel($('btn-classify'), 'sparkles', t(_neu ? 'modal.intake_btn' : 'modal.ai_classify'));
  $('classify-hint').textContent         = t(_neu ? 'modal.intake_btn_hint' : 'modal.ai_classify_hint');
  // „& schließen“ gibt es nur bei der Neuanlage — beim Bearbeiten existiert die
  // Aufgabe bereits, da wäre „erzeugen“ sinnlos. setBtnLabel auch hier, weil
  // applyI18n beim Laden schon einmal geschrieben hat.
  $('btn-classify-close').classList.toggle('hidden', !_neu);
  setBtnLabel($('btn-classify-close'), 'sparkles', t('modal.intake_btn_close'));

  // Neuanlage startet reduziert: Eingangstor, Ticket/Titel, Kunde/Projekt und die
  // Zuweisung. Der Rest kommt, sobald die AI gelaufen ist oder der Benutzer ihn
  // anfordert — ein leerer Dialog ist sonst eine Wand aus leeren Feldern.
  _setTaskFieldsReduced(_neu);

  $('modal-ticket').value     = task?.ticket_id              ?? '';
  // Interner Nummernkreis aktiv → Nummer vergibt der Server; Feld read-only.
  const _ticketField = $('modal-ticket');
  _ticketField.readOnly = !!config.ticket_autonumber;
  _ticketField.placeholder = (config.ticket_autonumber && !task) ? t('modal.ticket_auto') : '';
  $('modal-title').value      = task?.title                  ?? '';
  $('modal-customer').value   = task?.customer               ?? '';
  _loadModalProjects(task?.project ?? '', task?.milestone_id ?? '');
  _loadModalContacts(task?.contact_id ?? '');
  $('modal-desc').value       = task?.description            ?? '';
  $('modal-structured').value = task?.structured_description ?? '';
  $('modal-priority').value   = task?.priority               ?? 'Mittel';
  $('modal-status').value     = task?.status                 ?? 'Neu';
  _applyRoleLocks(task ? (task.role || 'inbox') : null);
  $('modal-role').value       = task?.role                   ?? (defaultRole ?? 'inbox');
  $('modal-due').value        = task?.due_date               ?? '';
  $('modal-followup').value   = task?.followup_date          ?? '';
  $('modal-estimate').value   = task?.estimated_hours || '';
  $('modal-remaining').value  = (task && task.remaining_hours !== null && task.remaining_hours !== undefined && task.remaining_hours !== '') ? task.remaining_hours : '';
  $('modal-remaining-group').hidden = !task;
  $('modal-change-request').checked = !!task?.change_request;
  // Ad-hoc (Issue #22): nur Hauptaufgaben; neue Aufgaben ohne Haken
  $('modal-adhoc').checked = !!task?.adhoc;
  $('modal-adhoc-row').hidden = !!task?.parent_task_id;
  $('modal-adhoc-hint').hidden = !task?.adhoc;
  _initBudgetRelease(task);
  $('task-menu-wrap').style.display = task ? '' : 'none';
  _modalBooked = 0;
  _subtasks = [];   // erst nach loadSubtasks gefüllt — keine Reste der vorher geöffneten Aufgabe
  resetDeps();      // dito Verkettung
  updateBudgetInfo();
  const ext = task?.due_extensions ?? 0;
  $('modal-due-ext').textContent = ext > 0 ? t('mdl.due_shifted', { n: ext }) : '';
  $('modal-tags').value       = task?.tags                   ?? '';
  $('modal-task-type').value  = task?.task_type              ?? '';
  $('modal-next-step').value  = task?.next_step              ?? '';
  $('modal-waiting-customer').checked = task?.waiting_for_customer ? true : false;
  $('modal-manual-planning').checked  = task?.manual_planning ? true : false;
  _clearNextStepSuggestion();
  _updateModalTeam();
  _buildParticipantChips((task?.participants ?? '').split(',').filter(Boolean));

  if (task?.ai_reasoning) {
    showAiBox({ reasoning: task.ai_reasoning, confidence: task.ai_confidence, role: task.role, priority: task.priority });
  } else {
    hideAiBox();
  }

  $('btn-email').style.display  = (task && task.role !== 'inbox') ? '' : 'none';

  $('sources-section').style.display = 'none';
  if (task) {
    loadComments(task.id);
    loadActivity(task.id);
    loadBudgetHistory(task.id);
    $('btn-time').style.display = '';
    updateTimeButton(task.id);
    $('deps-section').style.display = '';
    loadDeps(task.id);
    loadTaskSources(task);
    // Unteraufgaben nur für echte (Top-Level-)Aufgaben, nicht selbst in Unteraufgaben
    if (task.parent_task_id) {
      $('subtasks-section').style.display = 'none';
    } else {
      $('subtasks-section').style.display = '';
      loadSubtasks(task.id);
    }
  } else {
    $('comments-section').style.display = 'none';
    $('comments-list').innerHTML = '';
    $('activity-section').style.display = 'none';
    $('activity-list').innerHTML = '';
    $('budget-history-section').style.display = 'none';
    $('budget-history-list').innerHTML = '';
    $('btn-time').style.display = 'none';
    $('deps-section').style.display = 'none';
    $('subtasks-section').style.display = 'none';
    $('subtasks-list').innerHTML = '';
  }

  initSeries(task);
  _initTaskFolds(task);
  _renderRelated();
  if (!taskId && opts?.intakeText) $('modal-desc').value = opts.intakeText;
  // Ausgangsstand für die Rückfrage beim Sprung in eine verbundene Aufgabe
  _modalAsyncDirty = false;
  _modalSnap = _modalSnapshot();
  $('modal-backdrop').classList.remove('hidden');
  // Bei der Neuanlage liegt der Fokus im Intake-Feld — dort beginnt der Weg.
  setTimeout(() => (taskId ? $('modal-title') : $('modal-desc')).focus(), 50);
  defaultRole = null;
}

function _adhocChanged() {
  $('modal-adhoc-hint').hidden = !$('modal-adhoc').checked;
  _renderBudgetSummary();
}

/* Aufgabendialog → Projektseite; ungespeicherte Eingaben nur nach Rückfrage verwerfen. */
function openProjectFromModal() {
  const customer = $('modal-customer').value.trim(), project = $('modal-project').value.trim();
  if (!customer || !project) return;
  if (_modalDirty() && !confirm(t('pp.modal_leave'))) return;
  closeModal();
  openProjectPage(customer, project, 'overview');
}

function closeModal() {
  closeMenu();
  $('modal-backdrop').classList.add('hidden');
  editing    = null;
  _emailData = {};
  _hideModalMsg();   // sonst stünde die Fehlermeldung beim nächsten Öffnen noch da
}

/* ── Modal: next step done ───────────────────────────────────────────────── */
function _clearNextStepSuggestion() {
  const el = $('modal-next-step');
  el.classList.remove('is-suggestion');
}

async function markNextStepDone() {
  const nextStepInput = $('modal-next-step');
  const text = nextStepInput.value.trim();
  if (!text) return;

  const entry = _nextStepEntry(text);
  nextStepInput.value = '';
  nextStepInput.classList.remove('is-suggestion');

  if (!editing) return;
  await _completeNextStep(entry);
}

/* ✓⏱: Schritt erledigen UND direkt eine Zeit dazu buchen. Öffnet den bestehenden
   Zeit-Dialog (Budgetprüfung + AI-Text inklusive), vorbefüllt mit dem Schritt-Text. */
async function markNextStepDoneWithTime() {
  const nextStepInput = $('modal-next-step');
  const stepText = nextStepInput.value.trim();
  if (!stepText) return;

  // Ohne persistierte Aufgabe gibt es keine task_id für die Zeitbuchung → wie „✓ Erledigt".
  if (!editing) { markNextStepDone(); return; }

  const entry = _nextStepEntry(stepText);
  nextStepInput.value = '';
  nextStepInput.classList.remove('is-suggestion');

  // Zeit-Dialog öffnen (ruft intern resetTimeForm) und danach den Schritt-Text einsetzen.
  openTimeTracking(editing);
  $('time-text').value = stepText;   // Sofort-Fallback (AI ggf. langsam/aus)

  // AI leitet aus dem geplanten Schritt ab, was getan wurde; ersetzt den Rohtext –
  // clobber-sicher: nur, wenn der Nutzer das Feld inzwischen nicht verändert hat.
  (async () => {
    try {
      const r = await api('POST', `/api/tasks/${editing}/next-step-activity`, { next_step: stepText });
      if (r && r.text && $('time-text').value.trim() === stepText) $('time-text').value = r.text;
    } catch (_) { /* Rohtext bleibt stehen */ }
  })();

  // Kommentar-Protokoll + neuer AI-Vorschlag laufen parallel weiter (nicht blockierend).
  _completeNextStep(entry);
}

/* Baut den „ERLEDIGT - DD.MM.YYYY HH:MM - <text>"-Eintrag (Basis für Kommentar + Suggest). */
function _nextStepEntry(text) {
  const now = new Date();
  const dateStr = now.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  const timeStr = now.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return `${t('mdl.done_prefix')} - ${dateStr} ${timeStr} - ${text}`;
}

/* Protokolliert den erledigten Schritt als Kommentar und lädt einen neuen AI-Vorschlag nach. */
async function _completeNextStep(entry) {
  const nextStepInput = $('modal-next-step');
  await api('POST', `/api/tasks/${editing}/comments`, { text: entry });
  await loadComments(editing);

  const btn = document.querySelector('.btn-next-step-done');
  if (btn) { btn.disabled = true; btn.textContent = '…'; }
  const origPlaceholder = nextStepInput.placeholder;
  try {
    const structuredCtx = [$('modal-structured').value.trim(), entry].filter(Boolean).join('\n');
    const result = await api('POST', `/api/tasks/${editing}/suggest-next-step`, {
      description:            $('modal-desc').value.trim(),
      structured_description: structuredCtx,
    });
    if (result && result.suggestion) {
      nextStepInput.value = result.suggestion;
      nextStepInput.classList.add('is-suggestion');
    } else {
      nextStepInput.placeholder = result?.code === 'prompt_injection'
        ? `⚠️ ${t('ai.guard_blocked')}`
        : result?.error ? `⚠️ ${result.error}` : t('mdl.no_ai_suggestion');
      setTimeout(() => { nextStepInput.placeholder = origPlaceholder; }, 5000);
    }
  } catch (_) {
    nextStepInput.placeholder = t('mdl.no_ai_suggestion');
    setTimeout(() => { nextStepInput.placeholder = origPlaceholder; }, 4000);
  }
  finally {
    if (btn) { btn.disabled = false; setBtnLabel(btn, 'check', t('mdl.done_check')); }
  }
}

/* Ticketnummer fürs Speichern: bei aktivem Nummernkreis unverändert durchreichen
   (Server vergibt/erhält die interne Nummer), sonst wie bisher normalisieren. */
function ticketIdForSave() {
  return config.ticket_autonumber
    ? $('modal-ticket').value.trim()
    : normalizeTicketId($('modal-ticket').value);
}

/* ── Modal: Feldstand, Dirty-Check, Sprung ───────────────────────────────── */
/* Alleinige Stelle, die die Maske in den Speicher-Body übersetzt (saveTask und
   der Dirty-Check lesen beide hier). */
function _modalCollect() {
  return {
    ticket_id:              ticketIdForSave(),
    title:                  $('modal-title').value.trim(),
    customer:               $('modal-customer').value.trim(),
    project:                $('modal-project').value.trim(),
    contact_id:             $('modal-contact').value,
    description:            $('modal-desc').value.trim(),
    structured_description: $('modal-structured').value.trim(),
    priority:               $('modal-priority').value,
    status:                 $('modal-status').value,
    role:                   $('modal-role').value,
    due_date:               $('modal-due').value,
    followup_date:          $('modal-followup').value,
    estimated_hours:        parseFloat($('modal-estimate').value) || 0,
    adhoc:                  $('modal-adhoc').checked ? 1 : 0,
    // '' = Restaufwand wieder ableiten (Issue #21)
    remaining_hours:        $('modal-remaining').value === '' ? '' : (parseFloat($('modal-remaining').value) || 0),
    tags:                   $('modal-tags').value.trim(),
    task_type:              $('modal-task-type').value,
    next_step:              $('modal-next-step').value.trim().slice(0, 50),
    participants:           [...$('modal-participants').querySelectorAll('.p-chip.active')].map(b => b.dataset.name).join(','),
    milestone_id:           $('modal-milestone').value,
    waiting_for_customer:   $('modal-waiting-customer').checked ? 1 : 0,
    manual_planning:        $('modal-manual-planning').checked ? 1 : 0,
    change_request:         $('modal-change-request').checked ? 1 : 0,
    series:                 seriesCollect(),        // undefined = keine Serie, null = Serie beenden
    budget_release:         _budgetReleaseValue(),   // undefined = unverändert, geht nicht mit raus
  };
}

/* Projekt, Ansprechpartner und Meilenstein werden beim Öffnen asynchron nachgeladen —
   ihr Wert steht beim Schnappschuss noch nicht fest. Sie zählen deshalb nicht in den
   Vergleich, sondern über ein Flag, das nur echte Benutzer-Änderungen setzen
   (programmatisches Setzen löst kein change aus). */
const _MODAL_ASYNC_FIELDS = { 'modal-project': 'project', 'modal-contact': 'contact_id', 'modal-milestone': 'milestone_id' };
let _modalSnap = '';
let _modalAsyncDirty = false;

function _modalSnapshot() {
  const data = _modalCollect();
  Object.values(_MODAL_ASYNC_FIELDS).forEach(k => delete data[k]);
  return JSON.stringify(data);
}

function _modalDirty() {
  return _modalAsyncDirty || _modalSnapshot() !== _modalSnap;
}

document.addEventListener('change', e => {
  if (e.target && e.target.id === 'modal-status') updateBudgetInfo();   // erledigt → Restaufwand 0
  if (e.target && _MODAL_ASYNC_FIELDS[e.target.id]) _modalAsyncDirty = true;
  if (e.target && (e.target.id === 'modal-project' || e.target.id === 'modal-customer')) _loadBudgetRelease();
});

/* Wechselt den offenen Dialog auf eine andere Aufgabe (Kacheln „Verbundene Aufgaben").
   Ungespeicherte Eingaben gehen dabei verloren — deshalb nur dann eine Rückfrage. */
function switchModalTask(id) {
  if (!id || id === editing) return;
  if (!tasks.some(x => x.id === id)) { showToast(t('bell.not_visible')); return; }
  if (_modalDirty() && !confirm(t('mdl.confirm_discard'))) return;
  _hideModalMsg();
  openModal(id);
}

document.addEventListener('click', e => {
  const tile = e.target.closest && e.target.closest('#related-list .rel-tile');
  if (tile) switchModalTask(tile.dataset.id);
});

/* ── Modal: save ─────────────────────────────────────────────────────────── */
async function saveTask() {
  const data = _modalCollect();

  if (!data.title) { _hideModalMsg(); $('modal-title').focus(); return; }
  if (_renderChangeRequest()) { _showModalMsg(t('cr.need_budget')); $('modal-estimate').focus(); return; }
  let res;

  // Doppel-Absenden verhindern: bei langsamer Verbindung war der Speichern-Knopf
  // bisher mehrfach klickbar und legte mehrere Aufgaben an.
  const saveBtn = document.querySelector('.modal-footer .btn-save');
  if (saveBtn) saveBtn.disabled = true;
  try {
    // Gelesenen Versionsstand mitsenden: hat jemand die Aufgabe inzwischen geändert,
    // antwortet der Server mit 409 'stale' statt dessen Änderung still zu überschreiben.
    if (editing && _modalBaseUpdated) data.base_updated_at = _modalBaseUpdated;
    res = editing
      ? await apiPutTask(editing, data)        // fragt bei offenen Vorgängern nach (Verkettung)
      : await api('POST', '/api/tasks', data);
    // Schlägt das Speichern fehl, bleibt der Dialog offen und alle Eingaben
    // stehen — vorher schloss er sich und die Änderung war stillschweigend weg.
    if (!apiOk(res)) {
      if (res.__res?.cancelled) return;            // Rückfrage zu offenen Vorgängern verneint: Dialog bleibt offen
      if (res.code === 'dep_order') { _showDepOrderMsg(res); return; }
      if (res.__res?.status === 409 && res.code === 'stale') { _showStaleMsg(res.current_updated_at); return; }
      _showModalMsg(t('err.save_task', { msg: apiErr(res) }));
      return;
    }
  } finally {
    if (saveBtn) saveBtn.disabled = false;
  }
  _hideModalMsg();
  closeModal();
  if (data.series !== undefined || res.recurring) _calSchedReset();
  await loadAll();
  depMovedToast(res);
}

function _showModalMsg(text) {
  const el = $('modal-form-msg');
  if (!el) return;
  el.textContent = text;
  el.hidden = false;
  el.scrollIntoView({ block: 'nearest' });
}

/* Konflikt: jemand anderes hat die Aufgabe geändert, seit dieser Dialog sie geladen hat.
   Zwei bewusste Auswege statt stillem Überschreiben: neu laden (eigene Eingaben gehen
   verloren) oder die eigenen Werte ausdrücklich über den neuen Stand schreiben. */
function _showStaleMsg(currentUpdatedAt) {
  const el = $('modal-form-msg');
  if (!el) return;
  el.textContent = t('err.task_stale') + ' ';
  const reload = document.createElement('button');
  reload.type = 'button'; reload.className = 'btn-ghost-sm';
  reload.textContent = t('err.task_stale_reload');
  reload.onclick = async () => { const id = editing; await loadAll(); openModal(id); };
  const force = document.createElement('button');
  force.type = 'button'; force.className = 'btn-ghost-sm';
  force.textContent = t('err.task_stale_force');
  force.onclick = () => { _modalBaseUpdated = currentUpdatedAt || ''; saveTask(); };
  el.append(reload, ' ', force);
  el.hidden = false;
  el.scrollIntoView({ block: 'nearest' });
}

/* Verkettung: die Frist läge vor dem Ende des Vorgängers — frühesten Termin anbieten. */
function _showDepOrderMsg(res) {
  const el = $('modal-form-msg');
  if (!el) return;
  el.textContent = depOrderText(res) + ' ';
  const take = document.createElement('button');
  take.type = 'button'; take.className = 'btn-ghost-sm';
  take.textContent = t('deps.take_earliest', { date: fmtDate(res.earliest) });
  take.onclick = () => { $('modal-due').value = res.earliest; _hideModalMsg(); saveTask(); };
  el.append(take);
  el.hidden = false;
  el.scrollIntoView({ block: 'nearest' });
}

function _hideModalMsg() {
  const el = $('modal-form-msg');
  if (el) { el.hidden = true; el.textContent = ''; }
}

/* ── Modal: delete ───────────────────────────────────────────────────────── */
async function deleteTask() {
  if (!editing) return;
  // Die Rückfrage nennt jetzt, WAS gelöscht wird und dass die Löschung
  // kaskadiert (db.delete_task nimmt Unteraufgaben, Zeiteinträge, Kommentare
  // und E-Mail-Herkunft mit) — vorher stand dort nur „Aufgabe löschen?".
  const task   = tasks.find(x => x.id === editing);
  const title  = task?.title || $('modal-title').value.trim();
  const ticket = task?.ticket_id ? ` (${task.ticket_id})` : '';
  if (!confirm(t('mdl.delete_confirm_full', { title, ticket }))) return;
  const id = editing;
  const res = await api('DELETE', `/api/tasks/${id}`);
  // api() wirft nicht — der frühere try/catch hier hat nie gegriffen und
  // ein 403 (nur Admins dürfen löschen) sah aus wie ein Erfolg.
  if (!apiOk(res)) { _showModalMsg(t('err.delete_task', { msg: apiErr(res) })); return; }
  _hideModalMsg();
  closeModal();
  await loadAll();
}

/* ── Intake: Kopffelder aus dem eingefügten Text ─────────────────────────── */
/* Läuft NUR bei der Neuanlage, vor der Klassifizierung. Füllt ausschließlich
   LEERE Felder — was der Benutzer selbst getippt hat, bleibt stehen.
   Rückgabe: false = Anfrage gescheitert (Meldung steht am Dialog, Abbruch),
   sonst ein Objekt mit dem, was übernommen wurde (für die AI-Box). */
async function _runIntake() {
  const text = $('modal-desc').value.trim();
  if (!text) return null;

  const res = await api('POST', '/api/intake', { text });
  if (!apiOk(res)) {
    _showModalMsg(t('err.intake', { msg: apiErr(res) }));
    return false;
  }

  const genommen = {};
  // Ticketnummer: bei aktivem internem Nummernkreis vergibt der Server — eine im
  // Text gefundene Nummer wird dort bewusst verworfen (Feld ist read-only).
  if (res.ticket_id && config.ticket_autonumber) {
    genommen.ticket_ignored = res.ticket_id;   // nicht still verwerfen — Hinweis in der AI-Box
  } else if (res.ticket_id && !$('modal-ticket').value.trim()) {
    $('modal-ticket').value = normalizeTicketId(res.ticket_id);
    genommen.ticket = $('modal-ticket').value;
  }
  if (res.title && !$('modal-title').value.trim()) {
    $('modal-title').value = res.title;
    genommen.title = res.title;
  }
  if (res.due_date && !$('modal-due').value) {
    $('modal-due').value = res.due_date;
    genommen.due_date = res.due_date;
  }

  const kundeLeer = !$('modal-customer').value.trim();
  if (res.customer && kundeLeer) {
    $('modal-customer').value = res.customer;
    genommen.customer = res.customer;
  }
  // Projekt-/Meilenstein-Dropdown nachziehen und abwarten: die Klassifizierung liest
  // gleich das Projekt und prüft ihre milestone_id gegen die dann vorhandenen Optionen.
  if (genommen.customer || (res.project && !$('modal-project').value)) {
    await _loadModalProjects(res.project || '', '');
    _loadModalContacts();
    if ($('modal-project').value) genommen.project = $('modal-project').value;
  }

  if (res.error) { genommen.error = res.error; genommen.code = res.code; }
  return genommen;
}

function _resetClassifyBtn() {
  const btn = $('btn-classify');
  btn.disabled    = false;
  setBtnLabel(btn, 'sparkles', editing ? t('mdl.ai_suggest_structure') : t('modal.intake_btn'));
}

/* ── Anlage im Hintergrund („Aufgabe erzeugen & schließen") ───────────────── */
/* Schickt den Rohtext an den Server und schließt den Dialog. Intake, Klassifizierung
   und Speichern laufen dort weiter; das Ergebnis erscheint in der Glocke.

   Bereits getippte Kopffelder gehen als `prefill` mit — der Server füllt daraus nur
   leere Felder, Getipptes gewinnt (dieselbe Regel wie _runIntake im Vordergrund).

   Geschlossen wird erst NACH der Antwort (ein INSERT, ~30 ms — kein AI-Wartetakt):
   fällt der Server aus, bleibt der Rohtext im offenen Dialog stehen, statt still
   verloren zu gehen. */
async function intakeAndClose() {
  const text = $('modal-desc').value.trim();
  if (!text) {
    _showModalMsg(t('mdl.intake_empty'));
    $('modal-desc').focus();
    return;
  }
  const btn = $('btn-classify-close');
  btn.disabled = $('btn-classify').disabled = true;   // Doppelklick = zwei Aufgaben
  setBtnLabel(btn, 'sparkles', t('mdl.intake_queued'));
  const res = await api('POST', '/api/intake/auto', {
    text,
    prefill: {
      ticket_id: ticketIdForSave(),
      title:     $('modal-title').value.trim(),
      customer:  $('modal-customer').value.trim(),
      project:   $('modal-project').value,
      role:      $('modal-role').value === 'inbox' ? '' : $('modal-role').value,
      due_date:  $('modal-due').value,
    },
  });
  btn.disabled = $('btn-classify').disabled = false;
  setBtnLabel(btn, 'sparkles', t('modal.intake_btn_close'));
  if (!apiOk(res)) { _showModalMsg(t('err.intake_auto', { msg: apiErr(res) })); return; }
  closeModal();
  showToast(t('mdl.intake_queued'), 'ok');
  bellTrack();   // schneller Takt, bis der Lauf durch ist
}

/* ── AI Classification ───────────────────────────────────────────────────── */
async function classifyTask() {
  const btn = $('btn-classify');
  btn.disabled  = true;
  hideAiBox();
  _hideModalMsg();

  // Neuanlage: erst die Kopffelder aus dem eingefügten Text holen, dann wie gewohnt
  // klassifizieren — Meilenstein, Aufgabentyp, Aufwand und die kapazitätsgeprüfte
  // Mitarbeiterzuordnung hängen unverändert an /api/classify.
  let intake = null;
  if (!editing) {
    btn.innerHTML = '<span class="spinner"></span> ' + esc(t('mdl.intake_running'));
    intake = await _runIntake();
    if (intake === false) { _resetClassifyBtn(); return; }
  }
  btn.innerHTML = '<span class="spinner"></span> ' + esc(t('mdl.analyzing'));

  const title   = $('modal-title').value.trim();
  const desc    = $('modal-desc').value.trim();
  const cust    = $('modal-customer').value.trim();
  const project = $('modal-project').value.trim();

  if (!title && !desc) {
    // Bei der Neuanlage ist der Knopf der einzige Weg — ohne Text bliebe er sonst wirkungslos.
    if (!editing) { _showModalMsg(t('mdl.intake_empty')); $('modal-desc').focus(); }
    _resetClassifyBtn();
    return;
  }

  const result = await api('POST', '/api/classify',
    { title, description: desc, customer: cust, project, due_date: $('modal-due').value });

  // Titel-Korrektur (reine Rechtschreibung/Grammatik) nur übernehmen, wenn der Titel
  // während des Laufs nicht von Hand geändert wurde — gleiche Clobber-Regel wie
  // auto_correct_title_async; sonst auch keinen Hinweis in der AI-Box zeigen.
  if (result.corrected_title && $('modal-title').value.trim() === title) {
    $('modal-title').value = result.corrected_title;
  } else {
    delete result.corrected_title;
  }

  // AI-Vorschlag nur übernehmen, wenn die Zuweisung für den Benutzer erlaubt ist
  // (ausgegraute Option = Zuweisungsrechte) — sonst bliebe ein unspeicherbarer Wert stehen.
  const roleOpt = result.role ? [...$('modal-role').options].find(o => o.value === result.role) : null;
  if (roleOpt && !roleOpt.disabled) $('modal-role').value = result.role;
  $('modal-priority').value = result.priority ?? $('modal-priority').value;
  if (result.tags && !$('modal-tags').value)
    $('modal-tags').value = result.tags;
  if (result.structured_description)
    $('modal-structured').value = result.structured_description;
  if (result.milestone_id) {
    const milSel = $('modal-milestone');
    if ([...milSel.options].some(o => o.value === result.milestone_id)) {
      milSel.value = result.milestone_id;
    }
  }
  // Aufgabentyp + nächster Schritt nur übernehmen, wenn noch nichts gesetzt ist
  if (result.task_type && !$('modal-task-type').value) {
    const typeSel = $('modal-task-type');
    if ([...typeSel.options].some(o => o.value === result.task_type)) {
      typeSel.value = result.task_type;
    }
  }
  if (result.next_step && !$('modal-next-step').value) {
    $('modal-next-step').value = result.next_step;
  }
  // Aufwandsschätzung nur übernehmen, wenn noch keine manuelle Schätzung gesetzt ist
  if (result.estimated_hours && !$('modal-estimate').value) {
    $('modal-estimate').value = result.estimated_hours;
  }
  // Kapazitäts-Dispatching: beide Treffer voll → Kennzeichen „Manuell planen"
  if (result.manual_planning) { $('modal-manual-planning').checked = true; $('task-more').open = true; }

  // Die AI hat gefüllt — Gefülltes zu verbergen wäre falsch.
  if (!editing) showAllTaskFields();

  if (intake) result.intake = intake;
  // Scheitert nur die Intake-Stufe (Klassifizierung aber nicht), bliebe ihr Fehler
  // sonst unsichtbar — beide hängen zwar am selben AI-Server, aber nicht zwingend.
  if (!result.error && intake?.error) { result.error = intake.error; result.code = intake.code; }
  showAiBox(result);
  _resetClassifyBtn();
}

/* Was die Intake-Stufe aus dem Text gezogen hat — sichtbar machen, damit
   erkennbar bleibt, was aus dem Text kam und was die Klassifizierung ergänzt hat. */
function _intakeNote(intake) {
  const teile = [];
  if (intake.ticket)   teile.push(t('modal.ticket')   + ' ' + intake.ticket);
  if (intake.customer) teile.push(t('modal.customer') + ' ' + intake.customer);
  if (intake.project)  teile.push(t('modal.project')  + ' ' + intake.project);
  if (intake.due_date) teile.push(t('modal.due')      + ' ' + fmtDate(intake.due_date));
  if (intake.title)    teile.push(t('mdl.intake_title'));
  return teile.length ? t('mdl.intake_recognized', { list: teile.join(' · ') }) : '';
}

function showAiBox(result) {
  const role = result.role ? tRole(result.role, config.roles[result.role]?.label ?? result.role) : '';
  const pct  = result.confidence ? t('mdl.confidence', { n: Math.round(result.confidence * 100) }) : '';
  // AI-Wächter (code prompt_injection): eigene Meldung — es gibt hier keinen Fallback
  const errorHtml = result.code === 'prompt_injection'
    ? `<div class="ai-error">${icon('warning', 14)}${esc(t('ai.guard_blocked'))}</div>`
    : result.error
      ? `<div class="ai-error">${icon('warning', 14)}${esc(result.error)} — ${t('mdl.fallback_active')}</div>`
      : '';
  const intakeNote = result.intake ? _intakeNote(result.intake) : '';
  const ticketNote = result.intake?.ticket_ignored
    ? t('mdl.intake_ticket_ignored', { ticket: result.intake.ticket_ignored }) : '';
  $('ai-box').innerHTML = `
    <div class="ai-header">${icon('sparkles')}${t('mdl.ai_suggestion')}</div>
    ${errorHtml}
    ${intakeNote ? `<div class="ai-dispatch-note">${icon('inbox', 14)}${esc(intakeNote)}</div>` : ''}
    ${ticketNote ? `<div class="ai-dispatch-note">${icon('hash', 14)}${esc(ticketNote)}</div>` : ''}
    <div class="ai-reasoning">${esc(result.reasoning ?? '')}</div>
    ${result.corrected_title ? `<div class="ai-dispatch-note">${icon('pencil', 14)}${esc(t('mdl.title_corrected'))}</div>` : ''}
    ${result.dispatch_note ? `<div class="ai-dispatch-note">${icon('pin', 14)}${esc(result.dispatch_note)}</div>` : ''}
    <div class="ai-badges">
      ${role ? `<span class="ai-badge">${esc(role)}</span>` : ''}
      ${pct  ? `<span class="ai-badge">${esc(pct)}</span>`  : ''}
      ${result.estimated_hours ? `<span class="ai-badge" title="${esc(t('mdl.estimated_effort'))}">≈ ${esc(fmtEstimate(result.estimated_hours))}</span>` : ''}
    </div>`;
  $('ai-box').classList.add('visible');
}

function _buildParticipantChips(active) {
  const container = $('modal-participants');
  if (!container) return;
  container.innerHTML = '';
  (config.participants ?? []).forEach(name => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'p-chip' + (active.includes(name) ? ' active' : '');
    btn.dataset.name = name;
    btn.textContent = name;
    btn.addEventListener('click', () => btn.classList.toggle('active'));
    container.appendChild(btn);
  });
}

function hideAiBox() {
  $('ai-box').classList.remove('visible');
  $('ai-box').innerHTML = '';
}

/* ── Comments ───────────────────────────────────────────────────────────── */
async function loadComments(taskId) {
  const list = $('comments-list');
  list.innerHTML = '<span class="spinner"></span>';
  const comments = await api('GET', `/api/tasks/${taskId}/comments`);
  if (!Array.isArray(comments) || !comments.length) {
    list.innerHTML = '';   // leer = ausgeblendet (style.css), das Eingabefeld genügt
  } else {
    list.innerHTML = comments.map(c => `
      <div class="comment-item">
        <span class="comment-text">${esc(c.text)}</span>
        ${c.username ? `<span class="comment-author">${avatarImg(c.avatar_url, 'avatar-inline')}${esc(c.username)}</span>` : ''}
        <span class="comment-time">${new Date(c.created_at).toLocaleDateString('de-DE')} ${new Date(c.created_at).toLocaleTimeString('de-DE', {hour:'2-digit',minute:'2-digit'})}</span>
        <button class="comment-del" data-on-click="deleteComment('${escJs(c.id)}')" title="${esc(t('mdl.delete'))}" aria-label="${esc(t('mdl.delete'))}">${icon('x', 14)}</button>
      </div>
    `).join('');
  }
  $('comments-section').style.display = '';
}

/* Protokoll-Listen: der neueste Eintrag steht da, ältere klappen auf. */
function _logListHtml(rows) {
  if (rows.length < 2) return rows.join('');
  return rows[0] + `<details class="log-more"><summary>${esc(t('mdl.log_more', { n: rows.length - 1 }))}</summary>${rows.slice(1).join('')}</details>`;
}

/* ── Aktivitätsprotokoll (read-only) ─────────────────────────────────────── */
async function loadActivity(taskId) {
  const section = $('activity-section');
  const list    = $('activity-list');
  const entries = await api('GET', `/api/tasks/${taskId}/activity`).catch(() => []);
  if (!Array.isArray(entries) || !entries.length) {
    section.style.display = 'none';
    list.innerHTML = '';
    return;
  }
  list.innerHTML = _logListHtml(entries.map(a => `
    <div class="activity-item">
      <span class="activity-action">${esc(tAction(a.action))}</span>
      <span class="activity-meta">${esc(tActor(a.username) || t('mdl.system'))} · ${new Date(a.created_at).toLocaleDateString('de-DE')} ${new Date(a.created_at).toLocaleTimeString('de-DE', {hour:'2-digit',minute:'2-digit'})}</span>
    </div>
  `));
  section.style.display = '';
}

/* ── Budget-Aufschlüsselung (Budget / erfasst / Rest) ────────────────────── */
let _modalBooked = 0; // gemergte erfasste Zeit der offenen Aufgabe (aus updateTimeButton)

function _fmtBudgetH(h) {
  return `${fmtNum(h, 2, 2)} h`; // immer 2 Nachkommastellen (0 & negativ)
}

/* ── Budgetfreigabe ───────────────────────────────────────────────────────── */
/* Entschieden wird auf dem Server (db.apply_budget_rules). Der Dialog schickt
   `budget_release` nur, wenn der Benutzer einen Haken wirklich geändert hat. */
let _br = { task: null, may: false, remaining: null, req: 0 };

function _initBudgetRelease(task) {
  _br = { task, may: false, mayUnflag: false, remaining: null, req: _br.req };
  $('modal-budget-released').checked = !!task?.budget_released;
  $('modal-budget-ext').checked = false;
  _loadBudgetRelease(task?.customer ?? '', task?.project ?? '', task);
}

/* Recht und Restbudget für Kunde/Projekt; ohne Argumente zählt der Stand der Maske. */
async function _loadBudgetRelease(customer, project, openedTask) {
  const req = ++_br.req;
  customer = customer ?? $('modal-customer').value.trim();
  project  = project  ?? $('modal-project').value;
  _renderBudgetRelease();
  const res = await api('GET', `/api/budget-release/preview?customer=${encodeURIComponent(customer)}&project=${encodeURIComponent(project)}`);
  if (!apiOk(res)) return;
  // „Neuanforderung" entfernen: es zählt das gespeicherte Projekt, nicht das gerade gewählte
  if (openedTask && _br.task === openedTask) {
    _br.mayUnflag = !!res.may_release;
    if (_subtasks.length) _renderSubtasks();
    else _renderChangeRequest();
  }
  if (req !== _br.req) return;
  _br.may = !!res.may_release;
  _br.remaining = res.remaining;
  _renderBudgetRelease();
}

function _brExtension() {   // noch nicht freigegebene Stunden einer freigegebenen Aufgabe
  if (!_br.task?.budget_released) return 0;
  const est = parseFloat($('modal-estimate').value) || 0;
  return Math.max(0, est - (parseFloat(_br.task.budget_approved_hours) || 0));
}

function _budgetReleaseValue() {
  if (!_br.may || _br.task?.parent_task_id) return undefined;
  const now = $('modal-budget-released').checked;
  if (now !== !!_br.task?.budget_released) return now;
  return now && _brExtension() > 0 && $('modal-budget-ext').checked ? true : undefined;
}

/* Kennzeichen „Neuanforderung": braucht ein Projekt; als eigenständige Aufgabe ist der
   Aufwand Pflicht. Maßgeblich prüft der Server (routes._check_change_request). */
function _renderChangeRequest() {
  const box = $('modal-change-request'), hint = $('modal-cr-hint'), task = _br.task;
  const project = task?.parent_task_id ? task.project : $('modal-project').value;
  const locked = !!task?.change_request && !_br.mayUnflag;
  box.disabled = locked || (!project && !box.checked);
  $('modal-cr-label').title = t(locked ? 'cr.locked' : box.disabled ? 'cr.need_project' : 'cr.title');
  const own = box.checked && !task?.parent_task_id;
  $('modal-estimate-req').hidden = !own;
  $('modal-estimate').setAttribute('aria-required', own);
  const missing = own && !(parseFloat($('modal-estimate').value) > 0);
  const text = missing ? t('cr.need_budget') : box.checked && !project ? t('cr.need_project') : '';
  hint.hidden = !text;
  hint.textContent = text;
  return missing;
}

/* Die eine Budgetzeile der grauen Fläche: Stand in Worten, damit niemand aufklappen muss,
   um zu sehen, was gebucht, freigegeben oder von Hand gesetzt ist. */
function _renderBudgetSummary() {
  const est = parseFloat($('modal-estimate').value) || 0, booked = _modalBooked || 0;
  const parts = [];
  const add = (text, warn) => parts.push(`<span class="bi-paar${warn ? ' over' : ''}">${esc(text)}</span>`);
  if (editing && (est > 0 || booked > 0)) {
    add(t('modal.sum_booked', { h: _fmtBudgetH(booked) }));
    add(t('modal.sum_rest', { h: _fmtBudgetH(est - booked) }), est - booked < 0);
  }
  if ($('modal-remaining').value !== '' && editing) add(t('modal.sum_remaining', { h: _fmtBudgetH(parseFloat($('modal-remaining').value) || 0) }));
  if (!_br.task?.parent_task_id) {
    const ext = _brExtension();
    if (!$('modal-budget-released').checked) add(t('modal.sum_open'));
    else if (ext > 0 && !$('modal-budget-ext').checked) add(t('modal.sum_ext', { h: _fmtBudgetH(ext) }), true);
    else add(t('modal.sum_released'));
    if ($('modal-adhoc').checked) add(t('modal.sum_adhoc'));
  }
  $('budget-more-sum').innerHTML = parts.join('');
}

function _renderBudgetRelease() {
  _renderChangeRequest();
  _renderBudgetSummary();
  const info = $('modal-budget-release-info'), row = $('modal-budget-released-row');
  const extRow = $('modal-budget-ext-row'), task = _br.task;
  if (task?.parent_task_id) {
    row.hidden = extRow.hidden = true;
    const parent = tasks.find(x => x.id === task.parent_task_id);
    info.textContent = !parent ? t('br.sub_hint')
      : t(parent.budget_released ? 'br.sub_released' : 'br.sub_open');
    return;
  }
  row.hidden = false;
  $('modal-budget-released').disabled = $('modal-budget-ext').disabled = !_br.may;
  const checked = $('modal-budget-released').checked;
  const ext = checked ? _brExtension() : 0;
  extRow.hidden = !(ext > 0);
  $('modal-budget-ext-label').textContent = t('br.extension', { h: _fmtBudgetH(ext) });
  const est = parseFloat($('modal-estimate').value) || 0;
  const rest = _br.remaining;
  let text = '';
  if (checked && task?.budget_released) {
    const when = task.budget_released_at ? `${fmtDate(task.budget_released_at.slice(0, 10))} ${task.budget_released_at.slice(11, 16)}` : '';
    text = task.budget_release_source === 'user' ? t('br.by', { user: task.budget_released_by || '—', when })
      : t(task.budget_release_source === 'project' ? 'br.auto' : 'br.legacy', { when });
    if (ext > 0) text += ' · ' + t('br.ext_hint', { h: _fmtBudgetH(task.budget_approved_hours) });
  } else if (!checked && !task) {
    text = rest > 0 && est <= rest ? t('br.will_auto', { h: _fmtBudgetH(rest) })
      : rest !== null && rest !== undefined ? t('br.no_fit', { h: _fmtBudgetH(Math.max(0, rest)) }) : t('br.new_open');
  } else if (!checked && !_br.may) {
    text = t('br.who');
  }
  info.textContent = text;
}

/* ── Aufgabenhistorie (⋯-Menü im Dialogkopf) ──────────────────────────────── */
let _taskHistory = [];

async function openTaskHistory() {
  if (!editing) return;
  const id = editing;
  const res = await api('GET', `/api/tasks/${id}/history`);
  if (!reportFail(res, 'br.hist_failed') || editing !== id) return;
  _taskHistory = Array.isArray(res) ? res : [];
  const task = tasks.find(x => x.id === id);
  $('task-history-title').textContent = task?.title || $('modal-title').value;
  $('task-history-filter').value = '';
  _renderTaskHistory();
  $('task-history-backdrop').classList.remove('hidden');
}

function closeTaskHistory() { $('task-history-backdrop').classList.add('hidden'); }

function _renderTaskHistory() {
  const rows = _taskHistory.filter(h => !$('task-history-filter').value || h.budget);
  $('task-history-list').innerHTML = rows.length ? `<table class="time-table task-history-table">
      <tr><th>${esc(t('br.th_date'))}</th><th>${esc(t('br.th_time'))}</th><th>${esc(t('br.th_user'))}</th><th>${esc(t('br.th_action'))}</th></tr>
      ${rows.map(h => `<tr><td>${esc(fmtDate(h.created_at.slice(0, 10)))}</td><td>${esc(h.created_at.slice(11, 16))}</td>
        <td>${esc(tActor(h.username) || t('mdl.system'))}</td><td>${esc(tAction(h.action))}</td></tr>`).join('')}
    </table>` : `<div class="hint">${esc(t('br.hist_empty'))}</div>`;
}

function updateBudgetInfo() {
  _renderBudgetRelease();
  const el = $('modal-budget-info');
  if (!el) return;
  const budget = parseFloat($('modal-estimate').value) || 0;
  const booked = _modalBooked || 0;
  // Unteraufgaben-Anteile (nur Top-Level-Aufgaben haben welche): verteiltes Budget
  // und die davon gebuchte Zeit — beides steckt bereits im gemergten `booked`.
  const alloc     = _subtasks.reduce((a, s) => a + (parseFloat(s.estimated_hours) || 0), 0);
  const subBooked = _subtasks.reduce((a, s) => a + (parseFloat(s.booked_hours)    || 0), 0);
  // Restaufwand/Prognose (Issue #21) — dieselbe Rechnung wie der Server (core.js taskFigures)
  const fig = taskFigures({ estimated_hours: budget, booked_hours: booked, status: $('modal-status').value,
                            remaining_hours: $('modal-remaining').value });
  if (editing) {
    $('modal-remaining').placeholder = fig.remaining_source === 'manual' ? '' : _fmtHours2(Math.max(budget - booked, 0));
    $('modal-remaining-hint').textContent = fig.remaining_source === 'done'
      ? t('modal.remaining_done')
      : t(fig.remaining_source === 'manual' ? 'modal.remaining_manual' : 'modal.remaining_derived',
          { forecast: _fmtBudgetH(fig.forecast), pct: fig.progress });
  }
  if (budget <= 0 && booked <= 0 && alloc <= 0) { el.style.display = 'none'; el.innerHTML = ''; el.title = ''; return; }
  const rem = budget - booked;
  // Jedes Paar aus Beschriftung und Wert bleibt zusammen: in der schmalen
  // Farbfläche brach die Zeile sonst zwischen „4,00“ und „h“ um.
  const paar = (label, wert) => `<span class="bi-paar">${label}: ${wert}</span>`;
  let html =
    paar(t('modal.budget_label'),  _fmtBudgetH(budget)) +
    paar(t('modal.budget_booked'), _fmtBudgetH(booked)) +
    paar(t('modal.budget_rest'),   `<strong class="${rem < 0 ? 'over' : ''}">${_fmtBudgetH(rem)}</strong>`) +
    paar(t('modal.forecast'),      `<span class="${budget > 0 && fig.forecast > budget ? 'over' : ''}">${_fmtBudgetH(fig.forecast)}</span>`);
  if (_subtasks.length) {
    // Frei zur Verteilung = Budget − direkt (auf der Hauptaufgabe) gebucht − an Unteraufgaben verteilt.
    const free = budget - (booked - subBooked) - alloc;
    html +=
      paar(t('modal.budget_subtasks'), _fmtBudgetH(alloc)) +
      paar(t('modal.budget_free'),     `<strong class="${free < 0 ? 'over' : ''}">${_fmtBudgetH(free)}</strong>`);
  }
  el.innerHTML = html;
  el.title = t('modal.budget_info_help');
  el.style.display = '';
}

/* ── Budgetverlauf (Änderungen am Aufwand, read-only) ────────────────────── */
async function loadBudgetHistory(taskId) {
  const section = $('budget-history-section');
  const list    = $('budget-history-list');
  const entries = await api('GET', `/api/tasks/${taskId}/budget-history`).catch(() => []);
  if (!Array.isArray(entries) || !entries.length) {
    section.style.display = 'none';
    list.innerHTML = '';
    return;
  }
  const f = h => (parseFloat(h) > 0) ? _fmtBudgetH(h) : '—';
  list.innerHTML = _logListHtml(entries.map(b => `
    <div class="activity-item">
      <span class="activity-action">${esc(f(b.old_hours))} → ${esc(f(b.new_hours))}</span>
      <span class="activity-meta">${esc(tActor(b.username) || t('mdl.system'))} · ${new Date(b.created_at).toLocaleDateString('de-DE')} ${new Date(b.created_at).toLocaleTimeString('de-DE', {hour:'2-digit',minute:'2-digit'})}</span>
    </div>
  `));
  section.style.display = '';
}

/* ── Unteraufgaben ───────────────────────────────────────────────────────── */
let _subtasks = [];

async function loadSubtasks(taskId) {
  _subtasks = await api('GET', `/api/tasks/${taskId}/subtasks`).catch(() => []);
  _renderSubtasks();
}

function _roleLabel(role) {
  return role === 'inbox'
    ? tRole('inbox', config.roles[role]?.label ?? 'Eingang')
    : (employees[role]?.name || tRole(role, config.roles[role]?.label || role));
}

function _subtaskRoleOptions(selected) {
  return _allRoles().map(role =>
    `<option value="${esc(role)}"${role === selected ? ' selected' : ''}>${esc(_roleLabel(role))}</option>`
  ).join('');
}

/* ── Verbundene Aufgaben (Sprung-Kacheln in der Seitenfläche) ────────────────
   Hauptaufgabe → ihre Unteraufgaben; Unteraufgabe → Hauptaufgabe + Geschwister.
   Quelle ist bewusst das globale `tasks` (sichtbarkeitsgefiltert, ohne Archiv):
   was dort fehlt, ließe sich ohnehin nicht öffnen und erscheint nicht als Kachel. */
function _renderRelated() {
  const section = $('related-section');
  const cur = editing ? tasks.find(x => x.id === editing) : null;
  const order = (a, b) => ((a.sort_order || 0) - (b.sort_order || 0))
    || String(a.created_at || '').localeCompare(String(b.created_at || ''));
  let parent = null, rest = [];
  if (cur) {
    const parentId = cur.parent_task_id || cur.id;
    if (cur.parent_task_id) parent = tasks.find(x => x.id === cur.parent_task_id) || null;
    rest = tasks.filter(x => x.parent_task_id === parentId && x.id !== cur.id).sort(order);
  }
  const tile = (rel, isParent) => {
    const meta = [
      isParent ? t('mdl.related_parent') : '',
      rel.ticket_id || '',
      tStatus(rel.status),
      _roleLabel(rel.role || 'inbox'),
    ].filter(Boolean).join(' · ');
    return `<button type="button" class="rel-tile${rel.status === 'Erledigt' ? ' is-done' : ''}${isParent ? ' is-parent' : ''}" data-id="${esc(rel.id)}">
      <span class="rel-title">${isParent ? icon('branch', 14) : ''}${esc(rel.title || '')}</span>
      <span class="rel-meta">${esc(meta)}</span>
    </button>`;
  };
  const html = (parent ? tile(parent, true) : '') + rest.map(rel => tile(rel, false)).join('');
  $('related-list').innerHTML = html;
  section.hidden = !html;
  if (cur) _loadRelatedHidden(cur.id);
}

/* Verbundene Aufgaben, die der Benutzer nicht sehen darf: der Server nennt nur Anzahl,
   Team und Standort. Hinweis-Kachel ohne Sprung — bewusst kein <button>, keine data-id. */
async function _loadRelatedHidden(taskId) {
  const res = await api('GET', `/api/tasks/${taskId}/related-hidden`).catch(() => null);
  if (editing !== taskId) return;                       // inzwischen andere Aufgabe offen
  const groups = (res && apiOk(res) && Array.isArray(res.hidden)) ? res.hidden : [];
  if (!groups.length) return;
  const list = $('related-list');
  list.querySelectorAll('.rel-hidden').forEach(el => el.remove());   // Doppel-Lauf
  list.insertAdjacentHTML('beforeend', groups.map(grp => {
    const where = [
      grp.team     ? t('mdl.related_team', { name: grp.team })         : '',
      grp.location ? t('mdl.related_location', { name: grp.location }) : '',
    ].filter(Boolean).join(' · ');
    return `<div class="rel-tile rel-hidden">
      <span class="rel-title">${icon('lock', 14)}${esc(t('mdl.related_hidden', { n: grp.count }))}</span>
      <span class="rel-meta">${esc(where || t('mdl.related_hidden_nowhere'))}</span>
    </div>`;
  }).join(''));
  $('related-section').hidden = false;
}

/* Nach Änderungen an Unteraufgaben: Board-Stand neu holen, dann Kacheln neu zeichnen. */
async function _refreshRelated() {
  await loadAll();
  _renderRelated();
}

function _subtaskStatusOptions(selected) {
  return (config.statuses || ['Neu', 'In Bearbeitung', 'Erledigt', 'Zurückgestellt'])
    .map(s => `<option value="${esc(s)}"${s === selected ? ' selected' : ''}>${esc(tStatus(s))}</option>`).join('');
}

/* Umschalter „Neuanforderung" je Unteraufgabe; entfernen darf nur, wer Budgets freigeben darf. */
function _subtaskCrBtn(s) {
  const on = !!s.change_request;
  const off = on ? !_br.mayUnflag : !_br.task?.project;
  const tip = on ? (off ? 'cr.locked' : 'cr.sub_on') : (off ? 'cr.need_project' : 'cr.sub_off');
  return `<button type="button" class="btn-icon-sm st-cr${on ? ' is-on' : ''}" aria-pressed="${on}"${off ? ' disabled' : ''} title="${esc(t(tip))}"
          aria-label="${esc(t('cr.label'))}" data-on-click="_saveSubtask('${esc(s.id)}','change_request',${!on})">${icon('filePlus', 14)}</button>`;
}

function _renderSubtasks() {
  const list = $('subtasks-list');
  if (!_subtasks.length) {
    list.innerHTML = '';
  } else {
    list.innerHTML = _subtasks.map(s => `
      <div class="subtask-row" data-id="${esc(s.id)}">
        <input class="st-title" type="text" value="${esc(s.title)}"
               data-on-change="_saveSubtask('${esc(s.id)}','title',this.value)" placeholder="${esc(t('modal.subtask_title'))}">
        <select class="st-role" data-on-change="_saveSubtask('${esc(s.id)}','role',this.value)">${_subtaskRoleOptions(s.role)}</select>
        <select class="st-status" data-on-change="_saveSubtask('${esc(s.id)}','status',this.value)">${_subtaskStatusOptions(s.status)}</select>
        <input class="st-budget" type="number" min="0" step="0.5" value="${s.estimated_hours || ''}"
               data-on-change="_saveSubtask('${esc(s.id)}','estimated_hours',this.value)" title="${esc(t('modal.subtask_budget'))}" placeholder="h">
        ${_subtaskCrBtn(s)}
        <span class="st-booked" title="${esc(t('modal.subtask_booked'))}">${s.booked_hours ? fmtEstimate(s.booked_hours) : '–'}</span>
        <button type="button" class="btn-icon-sm" title="${esc(t('modal.time_tracking'))}" aria-label="${esc(t('modal.time_tracking'))}" data-on-click="openTimeTracking('${esc(s.id)}', '${escJs(s.title)}')">${icon('clock', 14)}</button>
        <button type="button" class="btn-icon-sm" title="${esc(t('common.delete'))}" aria-label="${esc(t('common.delete'))}" data-on-click="_deleteSubtask('${esc(s.id)}')">${icon('trash', 14)}</button>
      </div>`).join('');
  }
  $('btn-add-change-request').disabled = !_br.task?.project;
  $('btn-add-change-request').title = t(_br.task?.project ? 'cr.sub_add' : 'cr.need_project');
  _renderTaskExtras();
  // Budget-Verteilung (verteilt/frei) läuft jetzt gebündelt über die eine Budget-Zeile.
  updateBudgetInfo();
}

async function addSubtask(changeRequest) {
  if (!editing) return;
  const parent = tasks.find(x => x.id === editing);
  const res = await api('POST', '/api/tasks', {
    parent_task_id: editing,
    title:  t(changeRequest ? 'cr.label' : 'modal.new_subtask'),
    role:   parent?.role || 'inbox',
    status: 'Neu',
    ...(changeRequest ? { change_request: true } : {}),
  });
  if (!reportFail(res, 'err.save_task')) return;
  await loadSubtasks(editing);
  const title = $('subtasks-list').querySelector('.subtask-row:last-child .st-title');
  title?.focus(); title?.select();      // neue Zeile gleich benennen
  await _refreshRelated();
}

async function _saveSubtask(id, field, value) {
  const body = {};
  body[field] = field === 'estimated_hours' ? (parseFloat(value) || 0) : value;
  const res = await apiPutTask(id, body);
  if (!reportFail(res, 'err.save_task')) { _renderSubtasks(); return; }   // alter Wert steht wieder da
  const s = _subtasks.find(x => x.id === id);
  if (s) s[field] = body[field];
  if (field === 'estimated_hours') _renderSubtasks();   // Budgetzeile neu berechnen
  else if (field === 'change_request') { _renderSubtasks(); await _refreshRelated(); }
  else await _refreshRelated();                          // Titel/Status/Rolle stehen auf der Kachel
}

async function _deleteSubtask(id) {
  if (!confirm(t('modal.subtask_delete_confirm'))) return;
  await api('DELETE', `/api/tasks/${id}`);
  await loadSubtasks(editing);
  await _refreshRelated();
}

async function addComment() {
  if (!editing) return;
  const input = $('comment-input');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  await api('POST', `/api/tasks/${editing}/comments`, { text });
  await loadComments(editing);
}

async function deleteComment(commentId) {
  await api('DELETE', `/api/comments/${commentId}`);
  if (editing) await loadComments(editing);
}

/* ── E-Mail ──────────────────────────────────────────────────────────────── */
async function showEmail() {
  if (!editing) return;

  const data = {
    ticket_id:              ticketIdForSave(),
    title:                  $('modal-title').value.trim(),
    customer:               $('modal-customer').value.trim(),
    project:                $('modal-project').value.trim(),
    contact_id:             $('modal-contact').value,
    description:            $('modal-desc').value.trim(),
    structured_description: $('modal-structured').value.trim(),
    priority:               $('modal-priority').value,
    status:                 $('modal-status').value,
    role:                   $('modal-role').value,
    due_date:               $('modal-due').value,
    tags:                   $('modal-tags').value.trim(),
  };
  if (data.title) {
    await api('PUT', `/api/tasks/${editing}`, data);
    tasks = await api('GET', '/api/tasks');
  }

  const result = await api('POST', `/api/tasks/${editing}/email`);
  _emailData = result;

  $('email-to').textContent      = result.to      ?? t('mdl.email_missing_config');
  $('email-subject').textContent = result.subject ?? '';
  $('email-body').value          = result.body    ?? '';

  $('email-overlay').classList.remove('hidden');
}

function closeEmail() {
  $('email-overlay').classList.add('hidden');
}

function openMail() {
  const to      = encodeURIComponent(_emailData.to      ?? '');
  const subject = encodeURIComponent(_emailData.subject ?? '');
  const body    = encodeURIComponent(_emailData.body    ?? '');
  window.location.href = `mailto:${to}?subject=${subject}&body=${body}`;
}

/* Kalender-Übergabe: Aufgabe als Termin ab 08:00 (Ende = Beginn + geplante Dauer) an
   Outlook/Google/Apple Kalender. Ein Termin je Planungstag; .ics enthält alle. */
let _calExp = null;

async function showCalendarExport() {
  if (!editing) return;
  const title = $('modal-title').value.trim();
  if (title) {
    // Erst speichern, damit Aufwand/Frist/Zuständiger im Termin stimmen
    await api('PUT', `/api/tasks/${editing}`, {
      title,
      due_date: $('modal-due').value,
      role:     $('modal-role').value,
    });
    tasks = await api('GET', '/api/tasks');
  }
  _calExp = await api('GET', `/api/tasks/${editing}/calendar-event`);
  const list = $('calexp-list');
  list.innerHTML = '';
  const many = _calExp.events.length > 1;
  $('calexp-hint').textContent = many ? t('calexp.hint_many') : t('calexp.hint_one');
  for (const ev of _calExp.events) {
    const row = document.createElement('div');
    row.className = 'calexp-row';
    const info = document.createElement('div');
    info.className = 'calexp-info';
    const when = document.createElement('strong');
    when.textContent = `${new Date(ev.date + 'T00:00:00').toLocaleDateString(_locale(), { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' })}  ${ev.start}–${ev.end}`;
    const what = document.createElement('span');
    what.textContent = ev.summary;
    info.append(when, what);
    const links = document.createElement('div');
    links.className = 'calexp-links';
    for (const [label, url] of [['Google', ev.google_url], ['Outlook Web', ev.outlook_url]]) {
      const a = document.createElement('a');
      a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = label;
      links.append(a);
    }
    row.append(info, links);
    list.append(row);
  }
  $('calexp-overlay').classList.remove('hidden');
}

function closeCalendarExport() {
  $('calexp-overlay').classList.add('hidden');
}

function downloadCalendarIcs() {
  if (_calExp) window.location.href = _calExp.ics_url;
}

/* Team-Anzeige folgt der Mitarbeiter-Auswahl */
$('modal-role').addEventListener('change', _updateModalTeam);
