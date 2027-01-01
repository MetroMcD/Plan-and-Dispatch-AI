/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Project Master ──────────────────────────────────────────────────────── */
/* ERP-Phasenmodell, angelehnt an PRINCE2 (Initiierung → Phasen mit Gates → Abschluss).
   Die Beschreibungen sind bewusst stichwortreich — die AI nutzt Name + Beschreibung,
   um Aufgaben automatisch dem passenden Meilenstein zuzuordnen. */
const _PM_MS_TEMPLATE = [
  { name: '1. Projektstart und Rahmenklärung',                    description: 'Kick-off, Projektauftrag (PID), Ziele und Scope, Ansprechpartner und Rollen, Terminrahmen, Infrastruktur-Check, Angebots-/Budgetklärung.' },
  { name: '2. Aufnahme der Geschäftsprozesse, Systeme und Daten', description: 'Ist-Analyse: Prozessaufnahme, Workshops, Altsystem und Datenbestand sichten, Mengengerüst, GAP-Analyse, Anforderungsaufnahme.' },
  { name: '3. Soll-Konzept und Anforderungsfestlegung',           description: 'Sollkonzept/Pflichtenheft, funktionale Anforderungen, Modulauswahl, Berechtigungskonzept, Budget- und Terminplan festlegen.' },
  { name: '4. Umsetzungs- und Einführungsplanung',                description: 'Implementierungsplan, Meilensteintermine, Ressourcen und Verantwortlichkeiten, Teilprojekte, Koordination.' },
  { name: '5. Systemeinrichtung und Konfiguration',               description: 'Installation Server und Datenbank, Software-Setup, Firmen-Konfiguration, Benutzer und Berechtigungen, Nummernkreise, Grundeinstellungen, Moduleinrichtung, Test- und Produktivumgebung, Datensicherung, Customizing.' },
  { name: '6. Anpassungen und technische Anbindungen',            description: 'Belegdesign, Crystal Reports, Formulare und Etiketten, Auswertungen, Schnittstellen (EDI, DMS, CRM, Online-Shop, Zahlungsverkehr), Workflows und Freigaben, E-Mail-Vorlagen, Add-ons, Partnermodule, Individualprogrammierung.' },
  { name: '7. Probedatenübernahme und Datenprüfung',              description: 'Testmigration: Stammdaten und Bewegungsdaten aus dem Altsystem übernehmen, Datenqualität prüfen, Salden abstimmen, Datenimport testen.' },
  { name: '8. Schulung der Schlüsselanwender und Prozessprüfung', description: 'Key-User-Schulung, Basisschulung, Anwenderdokumentation, Geschäftsprozesse im Testsystem durchspielen.' },
  { name: '9. Fachliche Tests und Abnahme',                       description: 'Integrationstest, Testszenarien, Fehlerbehebung, Bugfixes, formale Abnahme durch den Kunden (Phasen-Gate).' },
  { name: '10. Produktivvorbereitung und finale Datenübernahme',  description: 'Cutover-Plan, finale Echtdatenübernahme, Systemcheck, Go-Live-Freigabe (Phasen-Gate).' },
  { name: '11. Produktivstart',                                   description: 'Go-Live, Produktivbetrieb starten, Vor-Ort- oder Remote-Begleitung, Störungen sofort beheben (Hypercare).' },
  { name: '12. Nachbetreuung und Übergabe in den Regelbetrieb',   description: 'Projektabschluss: offene Punkte, Lessons Learned, Übergabe an Support und Hotline, Abschlussbericht, Regelbetrieb.' },
];

/* ── Zustand ──────────────────────────────────────────────────────────────
   Seit v2.151 EINE kundenübergreifende, durchsuchbare Projektliste (links,
   .mask-panel — wie die Kundenliste) statt „erst Kunde wählen, dann dessen
   Projekte sehen". _pmAllProjects wird einmal je Dialog-Öffnung geladen und
   bleibt beim Reiterwechsel innerhalb derselben Sitzung im Speicher (sonst
   gingen unsaved Edits beim Hin- und Herwechseln der Reiter verloren).

   Ein neues, ungespeichertes Projekt lebt in _pmDraft — NICHT in
   _pmAllProjects — exakt das Muster von Kunden (_cmNew/_cmCreating): ein
   unfertiger Entwurf taucht nie in der linken Liste auf, nur im rechten
   Formular. Die erste Fassung hängte den Entwurf sofort in die Liste —
   verließ man die Seite ohne zu speichern, blieb eine Geisterzeile
   „Projektname / <Kunde>" stehen (v2.151 Nachbesserung). */
let _pmAllProjects      = [];
let _pmProjDel          = new Set();
let _pmSelProjId        = null;                // Projekt-ID oder '__draft__'
let _pmDraft            = null;                // das eine unfertige, ungespeicherte Projekt
let _pmContacts         = [];                  // Ansprechpartner des gewählten/neuen Projekt-Kunden
let _pmMilestonesByProj = new Map();           // projectId (oder '__draft__') → { milestones: [], toDelete: Set }
let _pmBudgets          = {};                  // projectId → Budgetübersicht (/api/project-master/<id>/budget)
let _pmProgress         = {};                  // projectId → { progress, status, ref, days_to_golive } (/api/project-progress)

function _resetProjectsMaster() {
  _pmAllProjects      = [];
  _pmProjDel          = new Set();
  _pmSelProjId        = null;
  _pmDraft            = null;
  _pmContacts         = [];
  _pmMilestonesByProj = new Map();
  _pmProgress         = {};
  _pmBudgets          = {};
}

/* Fortschritt + Ampel aller Projekte — eine Anfrage, dieselbe Rechnung wie im
   Projektplan (routes._project_health). Fehler sind still: die Liste ist auch
   ohne Balken voll bedienbar. */
async function _pmLoadProgress() {
  const res = await api('GET', '/api/project-progress');
  _pmProgress = apiOk(res) && res && typeof res === 'object' ? res : {};
  _renderPmProjList();
}

/* Gemeinsamer Balken (Ist-Füllung + Soll-Strich) — auch vom Projektplan und von
   Soll/Ist genutzt, damit alle drei gleich aussehen und dasselbe sagen. */
function progressBarHtml(pr, opts) {
  if (!pr || !pr.tasks) return '';
  const o = opts || {};
  const ist = Math.max(0, Math.min(100, pr.ist_pct || 0));
  const soll = Math.max(0, Math.min(100, pr.soll_pct || 0));
  const tip = t(pr.basis === 'hours' ? 'golive.progress_tt' : 'golive.progress_tt_count',
                { ist, soll, delta: (pr.delta_pp > 0 ? '+' : '') + pr.delta_pp,
                  done: pr.done, total: pr.tasks, h: pr.total_h,
                  a: _fmtHours2(pr.actual_h || 0), fc: _fmtHours2(pr.forecast_h || 0) });
  return `<span class="gl-bar${o.mini ? ' gl-bar-mini' : ''}${pr.delta_pp < -10 ? ' gl-bar-behind' : ''}"
               role="img" aria-label="${esc(tip)}" title="${esc(tip)}">
            <span class="gl-bar-fill" style="width:${ist}%"></span>
            <span class="gl-bar-soll" style="left:${soll}%"></span>
          </span>`;
}

/* Statusmarke der Go-Live-Ampel — nur die handlungsbedürftige Ausnahme wird gezeigt
   (Grün und „kein Go-Live" zeigen nichts, DESIGN.md: Farbe nur für die Ausnahme).
   Die FORM trägt die Aussage (warning = gefährdet, clock = beobachten), die Farbe
   verstärkt sie nur — PRODUCT.md: Farbe ist nie der alleinige Träger.
   withText: zusätzlich der Statustext als tonale Pille (Chip, Dialog, Soll/Ist). */
function statusMarkHtml(status, withText) {
  if (status !== 'red' && status !== 'yellow') return '';
  const label = t('golive.status_' + status);
  const ico = icon(status === 'red' ? 'warning' : 'clock', 12);
  return withText
    ? `<span class="gl-mark gl-mark-${status} has-text">${ico}${esc(label)}</span>`
    : `<span class="gl-mark gl-mark-${status}" role="img" aria-label="${esc(label)}" title="${esc(label)}">${ico}</span>`;
}

function _pmCurrProj() {
  if (_pmSelProjId === '__draft__') return _pmDraft;
  return _pmAllProjects.find(p => p.id === _pmSelProjId) || null;
}

async function _renderProjectsTab() {
  $('stam-panel-body').innerHTML = `
    <div class="form-group">
      <label for="pm-search">${esc(t('pm.search'))}</label>
      <input id="pm-search" type="text" data-on-input="_pmFilter()" placeholder="${esc(t('pm.search_ph'))}" autocomplete="off">
    </div>
    <button type="button" class="btn-add-emp" data-on-click="_pmNewProject()">${icon('plus', 14)}${esc(t('pm.add_project'))}</button>
    <div id="pm-proj-list" class="custm-list" role="listbox" aria-label="${esc(t('pm.projects'))}"></div>
  `;
  if (!_pmAllProjects.length) {
    _pmAllProjects = await api('GET', '/api/project-master');
  }
  _renderPmProjList();
  _renderPmBody();
  _pmLoadProgress();
}

function _pmCurrMs() {
  return _pmSelProjId ? _pmMilestonesByProj.get(_pmSelProjId) : null;
}

// Owner-Dropdown: leere Option + je verfügbarem Mitarbeiter (employees-Global).
// Ein verwaister owner_role (Mitarbeiter gelöscht) matcht keine Option → „kein Owner".
function _pmOwnerOptions(selected) {
  const opts = [`<option value="">${esc(t('pm.owner_none'))}</option>`];
  Object.keys(employees).forEach(role => {
    const name = employees[role]?.name || role;
    opts.push(`<option value="${esc(role)}"${role === selected ? ' selected' : ''}>${esc(name)}</option>`);
  });
  return opts.join('');
}

function _pmSetOwner(role) {
  const proj = _pmCurrProj();
  if (proj) proj.owner_role = role;
}

// Ansprechpartner-Dropdown: nur aktive Personen des Kunden; ein inaktiver oder
// entfernter Eintrag matcht keine Option → „Hauptansprechpartner des Kunden".
function _pmContactOptions(selected) {
  const opts = [`<option value="">${esc(t('pm.contact_none'))}</option>`];
  _pmContacts.filter(c => c.active !== 0).forEach(c => {
    const name = [c.first_name, c.last_name].filter(Boolean).join(' ') || c.email || '—';
    opts.push(`<option value="${esc(c.id)}"${c.id === selected ? ' selected' : ''}>${esc(name)}</option>`);
  });
  return opts.join('');
}

function _pmSetContact(id) {
  const proj = _pmCurrProj();
  if (proj) proj.contact_id = id;
}

async function _pmLoadContactsForCustomer(customerId) {
  _pmContacts = [];
  if (!customerId) return;
  const dir = await api('GET', `/api/customers/${encodeURIComponent(customerId)}/directory`);
  _pmContacts = (dir && dir.contacts) || [];
}

function _pmCustomerName(customerId) {
  return customers.find(c => c.id === customerId)?.name || '';
}

/* ── Linke Liste (.mask-panel): alle Projekte, durchsuchbar ────────────────── */

function _pmFilter() { _renderPmProjList(); }

function _pmProjMatches(p, q) {
  if (!q) return true;
  q = q.toLowerCase();
  return (p.name || '').toLowerCase().includes(q)
      || _pmCustomerName(p.customer_id).toLowerCase().includes(q);
}

function _renderPmProjList() {
  const q = ($('pm-search')?.value || '').trim();
  const list = _pmAllProjects.filter(p => _pmProjMatches(p, q))
    .slice().sort((a, b) =>
      _pmCustomerName(a.customer_id).localeCompare(_pmCustomerName(b.customer_id), _locale())
      || (a.name || '').localeCompare(b.name || '', _locale()));
  const box = $('pm-proj-list');
  if (!box) return;
  box.innerHTML = list.length ? list.map(_pmProjRowHtml).join('')
    : `<p class="custm-empty">${esc(t('pm.no_projects'))}</p>`;
}

function _pmProjRowHtml(p) {
  const custName = _pmCustomerName(p.customer_id) || t('pm.no_customer');
  const pg = _pmProgress[p.id];
  const ref = p.go_live || p.go_live_wish;
  return `<button type="button" class="custm-row pm-proj-row${p.id === _pmSelProjId ? ' selected' : ''}${p.done ? ' pm-row-done' : ''}"
            role="option" aria-selected="${p.id === _pmSelProjId}" data-on-click="_pmSelectProjectRow('${escJs(p.id)}')">
    <span class="custm-row-name">${esc(custName)}</span>
    <span class="custm-row-number">${esc(p.name) || esc(t('pm.project_name'))}</span>
    ${['planned', 'paused'].includes(_pmStatus(p)) ? `<span class="pm-row-state">${esc(t('pm.status_' + _pmStatus(p)))}</span>` : ''}
    ${pg && pg.progress && pg.progress.tasks ? `<span class="pm-row-progress">
      ${progressBarHtml(pg.progress, { mini: true })}
      <span class="pm-row-pct">${pg.progress.ist_pct}%</span>
      ${p.done ? '' : statusMarkHtml(pg.status)}
      ${ref ? `<span class="pm-row-golive">${icon('flag', 11)}${esc(fmtDate(ref))}</span>` : ''}
    </span>` : (ref ? `<span class="pm-row-progress"><span class="pm-row-golive">${icon('flag', 11)}${esc(fmtDate(ref))}</span></span>` : '')}
  </button>`;
}

async function _pmSelectProjectRow(id) {
  if (id === _pmSelProjId) return;
  // Ein ungespeicherter Entwurf wird beim Wechsel verworfen — wie bisher, kein
  // Dirty-Check in diesem (Sammel-Speichern-)Reiter.
  _pmDraft = null;
  _pmMilestonesByProj.delete('__draft__');
  _pmSelProjId = id;
  _renderPmProjList();
  _pmLoadBudget(id);
  const proj = _pmAllProjects.find(p => p.id === id);
  if (!proj) { _renderPmBody(); return; }
  await _pmLoadContactsForCustomer(proj.customer_id);
  if (_pmSelProjId !== id) return;   // inzwischen umgeschaltet
  if (!_pmMilestonesByProj.has(id)) {
    const ms = await api('GET', `/api/milestones?project_id=${encodeURIComponent(id)}`);
    _pmMilestonesByProj.set(id, { milestones: ms, toDelete: new Set() });
  }
  _renderPmBody();
}

function _pmNewProject() {
  _pmDraft = { id: '__draft__', customer_id: '', name: '', sort_order: 0, owner_role: '', contact_id: '', done: 0,
               go_live_wish: '', go_live: '', budget_hours: null };
  _pmMilestonesByProj.set('__draft__', { milestones: [], toDelete: new Set() });
  _pmContacts = [];
  _pmSelProjId = '__draft__';
  _renderPmProjList();   // kein neuer Listeneintrag — der Entwurf erscheint links erst nach dem Speichern
  _renderPmBody();
  document.querySelector('#stam-body .stam-card-title')?.focus();
}

function _pmSetProjectName(value) {
  const proj = _pmCurrProj();
  if (proj) proj.name = value;
}

async function _pmSetProjectCustomer(customerId) {
  const proj = _pmCurrProj();
  if (!proj) return;
  proj.customer_id = customerId;
  await _pmLoadContactsForCustomer(customerId);
  _renderPmBody();
}

function _pmDeleteProject(id) {
  if (id === '__draft__') {
    _pmDraft = null;
  } else {
    _pmProjDel.add(id);
    _pmAllProjects = _pmAllProjects.filter(p => p.id !== id);
  }
  _pmMilestonesByProj.delete(id);
  if (_pmSelProjId === id) _pmSelProjId = null;
  _renderPmProjList();
  _renderPmBody();
}

/* Projektstatus (Issue #16): Geplant / Aktiv / Pausiert / Abgeschlossen. Wird sofort
   gespeichert, nicht mit dem Sammel-„Speichern“: Pausieren stellt offene Aufgaben
   zurück, Abschließen fragt nach, was mit offenen Aufgaben geschieht. */
const _PM_STATUSES = ['planned', 'active', 'paused', 'closed'];
let _pmClosing = null;   // {proj} solange der Abschlussdialog offen ist

function _pmStatus(p) { return (p && p.status) || (p && p.done ? 'closed' : 'active'); }

function _pmStatusOptions(cur) {
  return _PM_STATUSES.map(s => `<option value="${s}"${s === cur ? ' selected' : ''}>${esc(t('pm.status_' + s))}</option>`).join('');
}

async function _pmSetStatus(status, openTasks) {
  const proj = _pmCurrProj();
  if (!proj || proj.id === '__draft__') return;
  if (status === 'paused' && !confirm(t('pm.confirm_pause'))) { _renderPmBody(); return; }
  const body = { status };
  if (openTasks) body.open_tasks = openTasks;
  const res = await api('POST', `/api/project-master/${proj.id}/status`, body);
  if (res && res.code === 'open_tasks') { _pmCloseOpen(proj, res); return; }
  if (!reportFail(res, 'stam.dir_save_failed')) { _renderPmBody(); return; }
  Object.assign(proj, res);
  _renderPmProjList();
  _renderPmBody();
  await loadAll();
}

function _pmCloseOpen(proj, res) {
  _pmClosing = { proj };
  const rows = res.open_tasks || [];
  $('pmclose-who').textContent = proj.name || '';
  $('pmclose-intro').textContent = t('pm.close_intro', { n: rows.length + (res.hidden || 0) });
  $('pmclose-list').innerHTML = rows.map(r =>
    `<li><span class="status-badge ${statusClass(r.status)}">${esc(tStatus(r.status))}</span> ${esc(r.title || '')}</li>`).join('')
    + (res.hidden ? `<li class="field-hint">${esc(t('pm.close_hidden', { n: res.hidden }))}</li>` : '');
  $('pmclose-backdrop').classList.remove('hidden');
}

function _pmCloseCancel() {
  $('pmclose-backdrop').classList.add('hidden');
  _pmClosing = null;
  _renderPmBody();   // Auswahl zurück auf den gespeicherten Status
}

async function _pmCloseConfirm(action) {
  if (!_pmClosing) return;
  $('pmclose-backdrop').classList.add('hidden');
  _pmClosing = null;
  await _pmSetStatus('closed', action);
}

/* ── Rechte Seite (.mask-content): Eigenschaften des gewählten Projekts ────── */

/* Stammdaten → Projektseite (Issue #20); Stammdaten schließen, ungespeicherte Sammeländerungen gehen verloren */
function _pmOpenPage(pid) {
  const p = _pmAllProjects.find(x => x.id === pid);
  if (!p) return;
  closeStammdaten();
  openProjectPage(_pmCustomerName(p.customer_id), p.name, 'overview');
}

function _renderPmBody() {
  const box = $('stam-body');
  if (!box) return;

  const proj = _pmCurrProj();
  if (!_pmSelProjId || !proj) {
    box.innerHTML = `<p class="custm-empty">${esc(t('pm.choose_project_first'))}</p>`;
    return;
  }

  const isDraft = proj.id === '__draft__';
  const custField = isDraft
    ? `<select class="pm-cust-pick" aria-label="${esc(t('pm.choose_customer'))}" data-on-change="_pmSetProjectCustomer(this.value)">
         <option value="">${esc(t('pm.choose_customer'))}</option>
         ${customers.map(c => `<option value="${esc(c.id)}"${c.id === proj.customer_id ? ' selected' : ''}>${esc(c.name)}</option>`).join('')}
       </select>`
    : `<span class="pm-cust-badge">${esc(_pmCustomerName(proj.customer_id))}</span>`;

  const state      = _pmMilestonesByProj.get(proj.id);
  const milestones = state ? state.milestones : [];

  box.innerHTML = `
    <div class="custm-section-hdr">${esc(t('pm.project_data'))}${isDraft ? '' :
      ` <button type="button" class="link-btn" style="float:right;font-weight:400;" data-on-click="_pmOpenPage('${escJs(proj.id)}')">${esc(t('pp.open_link'))}</button>`}</div>
    <div class="pm-fields">
    <div class="stam-card-head">
      ${custField}
      <input type="text" class="stam-card-title" style="flex:1;" value="${esc(proj.name)}"
             aria-label="${esc(t('pm.project_name'))}" placeholder="${esc(t('pm.project_name'))}" data-on-input="_pmSetProjectName(this.value)" autocomplete="off">
      <button class="emp-del-btn" data-on-click="_pmDeleteProject('${escJs(proj.id)}')" title="${esc(t('pm.remove'))}">✕</button>
    </div>
    <div class="stam-card-row">
      ${isDraft ? `<div class="form-group">
        <label for="pm-template-sel">${esc(t('pm.template'))}</label>
        <select id="pm-template-sel" data-on-change="_pmDraftSet('template', this.value)">${
        ['it', 'general', 'empty'].map(k => `<option value="${k}"${k === (proj.template || config.project_template_default || 'it') ? ' selected' : ''}>${esc(t('pm.template_' + k))}</option>`).join('')}</select>
        <span class="field-hint">${esc(t('pm.template_hint'))}</span>
      </div>` : `<div class="form-group">
        <label for="pm-status-sel">${esc(t('pm.status'))}</label>
        <select id="pm-status-sel" data-on-change="_pmSetStatus(this.value)">${_pmStatusOptions(_pmStatus(proj))}</select>
        <span class="field-hint">${esc(t('pm.status_hint'))}</span>
      </div>`}
      <div class="form-group">
        <label for="pm-owner-sel">${esc(t('pm.owner'))}</label>
        <select id="pm-owner-sel" data-on-change="_pmSetOwner(this.value)">${_pmOwnerOptions(proj.owner_role || '')}</select>
        <span class="field-hint">${esc(t('pm.owner_hint'))}</span>
      </div>
      <div class="form-group">
        <label for="pm-contact-sel">${esc(t('pm.contact'))}</label>
        <select id="pm-contact-sel" data-on-change="_pmSetContact(this.value)">${_pmContactOptions(proj.contact_id || '')}</select>
      </div>
    </div>
    </div>
    ${_pmGoLiveHtml(proj, isDraft)}
    ${_pmBudgetHtml(proj, isDraft)}
    ${isDraft || !_pmSeesFiles(proj) ? '' : `<div class="dir-head custm-section-hdr" data-help="orders.files"><span>${esc(t('ord.files'))}</span>
      ${currentUser.can_import_orders ? `<button type="button" class="btn-ghost-sm" data-on-click="_pmImportOrder()">${icon('fileText', 12)}${esc(t('menu.orders'))}</button>` : ''}</div>
    <div id="pm-files" data-pid="${esc(proj.id)}"></div>`}

    <div class="dir-head custm-section-hdr">
      <span>${esc(t('pm.milestones'))}</span>
      <span style="display:flex;gap:6px;">
        <button type="button" class="btn-ghost-sm" data-on-click="_pmAddMilestone()">${icon('plus', 12)}${esc(t('pm.add_milestone'))}</button>
        <button type="button" class="btn-ghost-sm" data-on-click="_pmApplyMsTemplate()">${icon('rows', 12)}${esc(t('pm.milestone_template'))}</button>
      </span>
    </div>
    <div id="pm-ms-list" class="pm-ms-list">${_pmMsListHtml(milestones)}</div>
  `;
  if ($('pm-files')) loadProjectFiles(proj.id);
}

/* Dateien enthalten Angebote mit Preisen: Admins, Planer, Projekt-Owner (Server erzwingt das). */
function _pmSeesFiles(proj) {
  return !!(currentUser.can_plan || (proj.owner_role && proj.owner_role === currentUser.employee_role));
}

function _pmImportOrder() {
  const proj = _pmCurrProj();
  const preset = { customer: _pmCustomerName(proj.customer_id), project: proj.name };
  closeStammdaten();
  openOrderImport(preset);
}

/* ── Projektbudget ─────────────────────────────────────────────────────────
   Passende neue Aufgaben werden daraus automatisch freigegeben — deshalb nur für
   Planer/Admins änderbar (Server erzwingt das). Gespeichert wird mit „Speichern",
   aber nur, wenn hier geändert: das Sammel-Speichern schickt sonst alle Projekte und
   überschriebe einen inzwischen von anderen gesetzten Wert. */
async function _pmLoadBudget(id) {
  const res = await api('GET', `/api/project-master/${encodeURIComponent(id)}/budget`);
  if (!apiOk(res)) return;
  _pmBudgets[id] = res;
  const proj = _pmAllProjects.find(p => p.id === id);
  if (proj && !proj._budgetDirty) proj.budget_hours = res.budget;
  const box = $('pm-budget-box');
  if (box && _pmSelProjId === id) box.outerHTML = _pmBudgetHtml(proj, false);
}

function _pmSetBudget(value) {
  const proj = _pmCurrProj();
  if (!proj) return;
  proj.budget_hours = value.trim() === '' ? null : value.trim().replace(',', '.');
  proj._budgetDirty = true;
}

function _pmBudgetHtml(proj, isDraft) {
  const b = isDraft ? null : _pmBudgets[proj.id];
  const h = v => `${_fmtBudgetH(v)}`;
  const cell = v => `<td class="time-num${v < 0 ? ' pm-budget-neg' : ''}">${esc(h(v))}</td>`;
  const none = '<td class="time-num">–</td>';
  const last = b && b.last_change;
  return `<div id="pm-budget-box" class="pm-budget" data-help="stammdaten.project_budget">
    <div class="custm-section-hdr">${esc(t('pm.budget_head'))}</div>
    <div class="form-group pm-budget-field">
      <label for="pm-budget">${esc(t('pm.budget'))}</label>
      <input id="pm-budget" type="number" min="0" max="100000" step="0.5" value="${proj.budget_hours ?? ''}"
             placeholder="${esc(t('pm.budget_ph'))}"${currentUser.can_plan ? '' : ' disabled'} data-on-input="_pmSetBudget(this.value)">
      <span class="field-hint">${esc(t(currentUser.can_plan ? 'pm.budget_hint' : 'pm.budget_hint_ro'))}</span>
    </div>
    ${b ? `<table class="time-table pm-budget-table">
      <tr><th></th><th class="time-num">${esc(t('pm.budget_sum'))}</th><th class="time-num">${esc(t('pm.budget_unreleased'))}</th></tr>
      <tr><td>${esc(t('pm.budget'))}</td>${b.budget === null ? none : cell(b.budget)}${none}</tr>
      <tr><td>${esc(t('pm.budget_distributed'))}</td>${cell(b.distributed.total)}${cell(b.distributed.open)}</tr>
      ${b.distributed.requests.total ? `<tr class="pm-budget-sub"><td>${esc(t('pm.budget_dist_requests'))}</td>${cell(b.distributed.requests.total)}${cell(b.distributed.requests.open)}</tr>` : ''}
      <tr><td>${esc(t('pm.budget_requests'))}</td>${cell(b.requests.total)}${cell(b.requests.open)}</tr>
      <tr><td>${esc(t(b.budget === null ? 'pm.budget_without' : 'pm.budget_over'))}</td>${cell(b.over.total)}${cell(b.over.open)}</tr>
      <tr class="pm-budget-rest"><td>${esc(t('pm.budget_remaining'))}</td>${b.remaining === null ? none : cell(b.remaining)}<td></td></tr>
    </table>` : ''}
    ${last ? `<div class="field-hint">${esc(t('pm.budget_last', { user: last.username || '—', when: fmtDate(last.created_at.slice(0, 10)) }))}</div>` : ''}
  </div>`;
}

/* Go-Live: Beim Entwurf zwei freie Datumsfelder (gehen mit dem POST raus — es gibt
   noch nichts abzuleiten). Bei gespeicherten Projekten nur Anzeige + Knopf: die
   Änderung läuft sofort über den Go-Live-Dialog mit Vorschau, NICHT über das
   Sammel-Speichern — sie verschiebt ggf. Fristen fremder Aufgaben (wie „erledigt"). */
function _pmGoLiveHtml(proj, isDraft) {
  if (isDraft) {
    return `<div class="pm-golive">
      <div class="form-group">
        <label for="pm-gl-wish">${esc(t('golive.wish'))}</label>
        <input id="pm-gl-wish" type="date" value="${esc(proj.go_live_wish || '')}" data-on-change="_pmDraftSet('go_live_wish', this.value)">
      </div>
      <div class="form-group">
        <label for="pm-gl-live">${esc(t('golive.planned'))}</label>
        <input id="pm-gl-live" type="date" value="${esc(proj.go_live || '')}" data-on-change="_pmDraftSet('go_live', this.value)">
      </div>
    </div>`;
  }
  const pg = _pmProgress[proj.id];
  const val = iso => iso ? esc(fmtDate(iso)) : `<span class="pm-gl-empty">${esc(t('golive.not_set'))}</span>`;
  // Drei gleich gebaute Label/Wert-Paare in EINER Zeile, Knopf rechts
  return `<div class="pm-golive">
    <div class="pm-gl-field"><span class="pm-gl-label">${esc(t('golive.wish'))}</span><span class="pm-gl-val">${val(proj.go_live_wish)}</span></div>
    <div class="pm-gl-field"><span class="pm-gl-label">${esc(t('golive.planned'))}</span><span class="pm-gl-val">${val(proj.go_live)}</span></div>
    ${proj.baseline_go_live ? `<div class="pm-gl-field" title="${esc(t('golive.baseline_since', { since: fmtDate((proj.baseline_set_at || '').slice(0, 10)) }))}">
      <span class="pm-gl-label">${esc(t('golive.col_baseline'))}</span>
      <span class="pm-gl-val">${esc(fmtDate(proj.baseline_go_live))} ${slipHtml(pg && pg.slip_days)}</span></div>` : ''}
    <button type="button" class="btn-ghost-sm pm-gl-btn" data-on-click="_pmOpenGoLive()">${icon('flag', 12)}${esc(t('golive.change'))}</button>
  </div>
  ${pg && pg.progress && pg.progress.tasks ? `<div class="pm-gl-progress">
    ${progressBarHtml(pg.progress)}
    <span>${esc(t('golive.progress_short', { ist: pg.progress.ist_pct, soll: pg.progress.soll_pct }))}</span>
    ${proj.done ? '' : statusMarkHtml(pg.status, true)}
  </div>` : ''}`;
}

/* Abweichung zum Basisplan in Arbeitstagen: Verspätung = rote tonale Pille (die
   Ausnahme), Vorsprung = stiller Text, 0/unbekannt = nichts. short: „+2 W"-Form
   für enge Stellen (Meilenstein-Fähnchen), dort nur bei Verspätung. */
function slipHtml(days, short) {
  if (!days) return '';
  const sign = days > 0 ? '+' : '−';
  if (short) {
    if (days < 0) return '';
    const w = Math.round(days / 5);
    return `<span class="gl-slip is-late">${esc(w ? t('golive.slip_w', { n: '+' + w }) : t('golive.slip_short', { n: '+' + days }))}</span>`;
  }
  return `<span class="gl-slip${days > 0 ? ' is-late' : ''}">${esc(t('golive.slip', { n: sign + Math.abs(days) }))}</span>`;
}

function _pmOpenGoLive() {
  const proj = _pmCurrProj();
  if (!proj || proj.id === '__draft__') return;
  openGoLive(proj, {
    customer: _pmCustomerName(proj.customer_id),
    onDone: async (updated, changed) => {
      if (updated) Object.assign(proj, updated);
      if (changed) {   // Meilensteintermine neu laden — sie können sich verschoben haben
        const ms = await api('GET', `/api/milestones?project_id=${encodeURIComponent(proj.id)}`);
        if (apiOk(ms)) _pmMilestonesByProj.set(proj.id, { milestones: ms, toDelete: new Set() });
      }
      if (_pmSelProjId === proj.id) _renderPmBody();
      await _pmLoadProgress();
      if (_pmSelProjId === proj.id) _renderPmBody();
    },
  });
}

/* Hinweis je Meilenstein: weicht der Termin vom aus dem Go-Live berechneten ab,
   ist er „von Hand" — er zieht dann beim Verschieben des Go-Live nicht mit.
   Rechnung = db.milestone_due_from_golive (Zwilling, identisch halten). */
function _pmDueFromGoLive(ref, offsetWeeks) {
  if (!ref || offsetWeeks === null || offsetWeeks === undefined || offsetWeeks === '') return '';
  const d = new Date(ref + 'T00:00:00');
  d.setDate(d.getDate() - 7 * Number(offsetWeeks));
  return _isoDay(_pmSnapWorkday(d));
}

/* Letzter Arbeitstag ≤ d: Wochenende und GLOBALE Feiertage (location_id leer) zählen
   nicht. ZWILLING: db.snap_workday. Das holidays-Global deckt heute −35 … +400 Tage ab
   (routes._holidays_for_board) — weiter entfernte Feiertage kennt nur der Server;
   der Hinweis ist dann im Zweifel um einen Tag ungenau, geschrieben wird serverseitig. */
function _pmSnapWorkday(d) {
  const hol = new Set((typeof holidays !== 'undefined' && Array.isArray(holidays) ? holidays : [])
    .filter(h => !h.location_id).map(h => h.date));
  for (let i = 0; i < 30; i++) {
    if (d.getDay() !== 0 && d.getDay() !== 6 && !hol.has(_isoDay(d))) break;
    d.setDate(d.getDate() - 1);
  }
  return d;
}

function _pmMsDerivedHint(ms) {
  const proj = _pmCurrProj();
  const ref = proj ? (proj.go_live || proj.go_live_wish || '') : '';
  const calc = _pmDueFromGoLive(ref, ms.golive_offset_weeks);
  if (!calc) return '';
  if (!ms.due_date) return `<span class="field-hint pm-ms-hint">${esc(t('golive.ms_will_be', { date: fmtDate(calc) }))}</span>`;
  if (ms.due_date !== calc) return `<span class="field-hint pm-ms-hint pm-ms-hint-manual">${esc(t('golive.ms_manual', { date: fmtDate(calc) }))}</span>`;
  return `<span class="field-hint pm-ms-hint">${esc(t('golive.ms_derived'))}</span>`;
}

function _pmSetMsOffset(i, value) {
  const st = _pmCurrMs();
  if (!st) return;
  st.milestones[i].golive_offset_weeks = value === '' ? null : Number(value);
  _pmRefreshMsHint(i);
}

function _pmRefreshMsHint(i) {
  const st = _pmCurrMs();
  const hint = document.querySelectorAll('#pm-ms-list .pm-ms-hint-slot')[i];
  if (st && hint) hint.innerHTML = _pmMsDerivedHint(st.milestones[i]);
}

/* Jede Phase trägt eine automatische Positions-Nummer (.pm-step-badge) statt
   einer manuell in den Namen getippten „1. "/„2. " — beim Umsortieren zieht
   die Zahl von selbst mit, das war der Haupt-Reibungspunkt beim Erfassen
   vieler Phasen von Hand. */
function _pmMsListHtml(milestones) {
  if (milestones.length === 0) return `<p class="pm-empty">${esc(t('pm.no_milestones'))}</p>`;
  return milestones.map((ms, i) => `
    <div class="stam-card pm-ms-row">
      <div class="stam-card-head">
        <span class="pm-step-badge">${i + 1}</span>
        <div class="pm-order-btns">
          <button class="pm-order-btn" data-on-click="_pmMoveMs(${i},-1)"
                  ${i === 0 ? 'disabled' : ''} title="${esc(t('pm.move_up'))}">▲</button>
          <button class="pm-order-btn" data-on-click="_pmMoveMs(${i},1)"
                  ${i === milestones.length - 1 ? 'disabled' : ''} title="${esc(t('pm.move_down'))}">▼</button>
        </div>
        <input class="pm-ms-name stam-card-title" type="text" value="${esc(ms.name)}" aria-label="${esc(t('pm.milestone_name'))}" placeholder="${esc(t('pm.milestone_name'))}"
               data-on-input="_pmMsSet(${i}, 'name', this.value)" autocomplete="off">
        <input class="pm-ms-date" type="date" value="${esc(ms.due_date || '')}" title="${esc(t('pm.due_date'))}" aria-label="${esc(t('pm.due_date'))}"
               data-on-change="_pmMsSet(${i}, 'due_date', this.value); _pmRefreshMsHint(${i})">
        <button class="emp-del-btn" data-on-click="_pmDeleteMilestone('${escJs(ms.id)}')"
                title="${esc(t('pm.remove'))}">✕</button>
      </div>
      <div class="stam-card-row">
        <div class="form-group pm-ms-offset">
          <label for="pm-ms-off-${i}" title="${esc(t('golive.offset_title'))}">${esc(t('golive.offset_label'))}</label>
          <input id="pm-ms-off-${i}" type="number" min="-52" max="104" step="1"
                 value="${ms.golive_offset_weeks === null || ms.golive_offset_weeks === undefined ? '' : esc(String(ms.golive_offset_weeks))}"
                 title="${esc(t('golive.offset_title'))}" data-on-change="_pmSetMsOffset(${i}, this.value)">
          <span class="pm-ms-hint-slot">${_pmMsDerivedHint(ms)}</span>
        </div>
        <div class="form-group">
          <label for="pm-ms-desc-${i}" title="${esc(t('pm.desc_title'))}">${esc(t('pm.desc_label'))}</label>
          <input id="pm-ms-desc-${i}" class="pm-ms-desc" type="text" value="${esc(ms.description || '')}"
                 placeholder="${esc(t('pm.desc_placeholder'))}" title="${esc(t('pm.desc_title'))}"
                 data-on-input="_pmMsSet(${i}, 'description', this.value)" autocomplete="off">
        </div>
        <div class="form-group">
          <label for="pm-ms-kw-${i}" title="${esc(t('pm.kw_title'))}">${esc(t('pm.kw_label'))}</label>
          <input id="pm-ms-kw-${i}" class="pm-ms-kw" type="text" value="${esc(ms.ai_keywords || '')}"
                 placeholder="${esc(t('pm.kw_placeholder'))}" title="${esc(t('pm.kw_title'))}"
                 data-on-input="_pmMsSet(${i}, 'ai_keywords', this.value)" autocomplete="off">
        </div>
      </div>
    </div>
  `).join('');
}

function _renderPmMsListOnly() {
  const list = $('pm-ms-list');
  if (!list) return;
  const state = _pmCurrMs();
  list.innerHTML = _pmMsListHtml(state ? state.milestones : []);
}

// ── CRUD helpers ───────────────────────────────────────────────────────────

function _pmAddMilestone() {
  if (!_pmSelProjId) return;
  if (!_pmMilestonesByProj.has(_pmSelProjId)) {
    _pmMilestonesByProj.set(_pmSelProjId, { milestones: [], toDelete: new Set() });
  }
  const state = _pmCurrMs();
  state.milestones.push({
    id: '__new__' + Date.now(), project_id: _pmSelProjId,
    name: '', description: '', ai_keywords: '', due_date: '', sort_order: state.milestones.length,
    golive_offset_weeks: null,
  });
  _renderPmMsListOnly();
  const inputs = $('pm-ms-list').querySelectorAll('.pm-ms-name');
  if (inputs.length) inputs[inputs.length - 1].focus();
}

function _pmDeleteMilestone(msId) {
  const state = _pmCurrMs();
  if (!state) return;
  if (!msId.startsWith('__new__')) state.toDelete.add(msId);
  state.milestones = state.milestones.filter(ms => ms.id !== msId);
  _renderPmMsListOnly();
}

function _pmMoveMs(index, dir) {
  const state = _pmCurrMs();
  if (!state) return;
  const swap = index + dir;
  if (swap < 0 || swap >= state.milestones.length) return;
  [state.milestones[index], state.milestones[swap]] = [state.milestones[swap], state.milestones[index]];
  _renderPmMsListOnly();
}

function _pmApplyMsTemplate() {
  if (!_pmSelProjId) return;
  if (!_pmMilestonesByProj.has(_pmSelProjId)) {
    _pmMilestonesByProj.set(_pmSelProjId, { milestones: [], toDelete: new Set() });
  }
  const state = _pmCurrMs();
  if (state.milestones.length > 0) {
    if (!confirm(t('pm.confirm_replace_template'))) return;
    for (const ms of state.milestones) {
      if (!ms.id.startsWith('__new__')) state.toDelete.add(ms.id);
    }
    state.milestones = [];
  }
  // Vorlage aus den Settings (Admin → Meilenstein-Vorlage) — Fallback auf den
  // eingebauten Const, falls /api/config noch keine Vorlage geliefert hat.
  const template = (Array.isArray(config.milestone_template) && config.milestone_template.length)
    ? config.milestone_template : _PM_MS_TEMPLATE;
  template.forEach((tpl, i) => {
    state.milestones.push({
      id: '__new__' + Date.now() + '_' + i,
      project_id: _pmSelProjId,
      name: tpl.name,
      description: tpl.description || '',
      ai_keywords: tpl.ai_keywords || '',
      golive_offset_weeks: tpl.golive_offset_weeks ?? null,
      due_date: '',
      sort_order: i,
    });
  });
  _renderPmMsListOnly();
}

// ── Save ───────────────────────────────────────────────────────────────────

async function saveProjectsMaster() {
  _stamHideMsg();
  for (const id of _pmProjDel) {
    await api('DELETE', `/api/project-master/${id}`);
    _pmMilestonesByProj.delete(id);
  }
  _pmProjDel.clear();

  let draftSkipped = false;
  if (_pmDraft) {
    const name = (_pmDraft.name || '').trim();
    if (name && _pmDraft.customer_id) {
      const created = await api('POST', '/api/project-master', {
        customer_id: _pmDraft.customer_id, name, sort_order: 0,
        owner_role: _pmDraft.owner_role || '', contact_id: _pmDraft.contact_id || '',
        go_live_wish: _pmDraft.go_live_wish || '', go_live: _pmDraft.go_live || '',
        template: _pmDraft.template || config.project_template_default || 'it',
        ...(_pmDraft._budgetDirty ? { budget_hours: _pmDraft.budget_hours } : {}),
      });
      if (apiOk(created)) {
        if (_pmMilestonesByProj.has('__draft__')) {
          _pmMilestonesByProj.set(created.id, _pmMilestonesByProj.get('__draft__'));
          _pmMilestonesByProj.delete('__draft__');
        }
        if (_pmSelProjId === '__draft__') _pmSelProjId = created.id;
        _pmAllProjects.push(created);
        _pmDraft = null;
      } else {
        _stamShowMsg(apiErr(created));
      }
    } else if (name || _pmDraft.customer_id) {
      // Angefangen, aber nicht vollständig (Name oder Kunde fehlt) — Entwurf bleibt
      // zum Weiterbearbeiten stehen statt still verworfen zu werden.
      draftSkipped = true;
    }
  }

  for (let i = 0; i < _pmAllProjects.length; i++) {
    const p    = _pmAllProjects[i];
    const name = (p.name || '').trim();
    if (!name) continue;
    const res = await api('PUT', `/api/project-master/${p.id}`, {
      name, sort_order: p.sort_order || 0, owner_role: p.owner_role || '', contact_id: p.contact_id || '',
      ...(p._budgetDirty ? { budget_hours: p.budget_hours } : {}),
    });
    if (!apiOk(res)) { _stamShowMsg(`${name}: ${apiErr(res)}`); continue; }   // Eingabe bleibt zum Korrigieren stehen
    if (p._budgetDirty) { p.budget_hours = res.budget_hours; p._budgetDirty = false; }
  }

  for (const [projId, state] of _pmMilestonesByProj) {
    if (projId === '__draft__') continue;   // ungespeichertes Projekt — Meilensteine warten
    for (const id of state.toDelete) {
      await api('DELETE', `/api/milestones/${id}`);
    }
    state.toDelete.clear();

    for (let i = 0; i < state.milestones.length; i++) {
      const ms   = state.milestones[i];
      const name = ms.name.trim();
      if (!name) continue;
      const description = (ms.description || '').trim();
      const ai_keywords = (ms.ai_keywords || '').trim();
      const golive_offset_weeks = ms.golive_offset_weeks ?? null;
      if (ms.id.startsWith('__new__')) {
        const created = await api('POST', '/api/milestones', {
          project_id: projId, name, due_date: ms.due_date || '', sort_order: i, description, ai_keywords,
          golive_offset_weeks,
        });
        state.milestones[i] = { ...created };
      } else {
        await api('PUT', `/api/milestones/${ms.id}`, {
          name, due_date: ms.due_date || '', sort_order: i, description, ai_keywords, golive_offset_weeks,
        });
      }
    }
  }

  if (draftSkipped) _stamShowMsg(t('pm.save_skipped_no_customer'));
  if (_pmSelProjId && _pmSelProjId !== '__draft__') await _pmLoadBudget(_pmSelProjId);
  _renderPmProjList();
  _renderPmBody();
}

/* Entwurf/Meilensteine bearbeiten ohne Inline-Zuweisungen (Issue #3) */
function _pmDraftSet(field, value) { _pmDraft[field] = value; }
function _pmMsSet(i, field, value) { _pmCurrMs().milestones[i][field] = value; }
