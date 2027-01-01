/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Init ────────────────────────────────────────────────────────────────── */
async function init() {
  let me, abs;
  [config, employees, customers, taskTypes, teams, locations, me, userSettings, abs] = await Promise.all([
    api('GET', '/api/config'),
    api('GET', '/api/employees').catch(() => ({})),
    api('GET', '/api/customers').catch(() => []),
    api('GET', '/api/task-types').catch(() => []),
    api('GET', '/api/teams').catch(() => []),
    api('GET', '/api/locations').catch(() => []),
    api('GET', '/api/me').catch(() => ({})),
    api('GET', '/api/user-settings').catch(() => ({})),
    api('GET', '/api/absences').catch(() => ({})),
  ]);
  absences = (abs && Array.isArray(abs.items)) ? abs.items : [];
  holidays = Array.isArray(config.holidays) ? config.holidays : [];
  currentUser = me || {};
  // Systemsprache setzen und statische Texte übersetzen, bevor gerendert wird
  setLang(currentUser.language || 'en');
  applyI18n();
  $('user-name').textContent = currentUser.username || '';
  _renderAccountButton();
  if (currentUser.is_admin) {
    $('menu-admin').classList.remove('hidden');
  }
  if (!currentUser.is_admin) document.body.classList.add('no-admin');
  // Stammdaten-Pflege nur für Berechtigte (Admins sind serverseitig immer true)
  if (!currentUser.may_edit_master_data) document.body.classList.add('no-master-data');
  // Zusatzrechte (serverseitig erzwungen; hier nur Knöpfe ausblenden)
  if (!currentUser.can_delete_tasks) document.body.classList.add('no-delete');
  if (!currentUser.can_plan)         document.body.classList.add('no-plan');
  if (currentUser.can_import_orders) $('menu-orders').classList.remove('hidden');
  if (!currentUser.can_birdview)     document.body.classList.add('no-birdview');
  if (currentUser.can_time_report)   $('menu-time-report').classList.remove('hidden');
  if (currentUser.read_only)         document.body.classList.add('read-only');
  // Ersteinrichtung (frischer Container, erster Admin-Login), Reihenfolge:
  // (1) Lizenzbedingungen → (2) Passwortwechsel → (3) Prompt-/UI-Sprache.
  // Jede Stufe stößt nach Abschluss die nächste an (acceptTerms/savePassword).
  if (currentUser.terms_needed) openTermsDialog();
  else if (currentUser.must_change_password) openPasswordDialog(true);
  else if (currentUser.prompt_setup_needed) openSetupLanguage();

  // Einmalige Migration: Layout-Einstellungen aus localStorage aufs Benutzerkonto heben
  for (const [lsKey, key] of [['pdColWidths', 'colWidths'], ['pdColOrder', 'colOrder'], ['pdTeamFilter', 'teamFilter']]) {
    const local = localStorage.getItem(lsKey);
    if (local && !userSettings[key]) _saveUserSetting(key, local);
    if (local) localStorage.removeItem(lsKey);
  }

  _applyCompanyColor(config.company_color);
  _applyAccentColor(config.accent_color);
  _refreshTeamFilter();
  // Ohne Fremdeinträge-Berechtigung (Web) den Team-Filter ausblenden — der
  // Benutzer sieht ohnehin nur seine eigenen Aufgaben (serverseitig erzwungen).
  if (currentUser.web_see_foreign === false) {
    const tf = $('filter-team');
    if (tf) tf.style.display = 'none';
  }
  _refreshCustomerList();
  _refreshCustomerFilter();
  initA11y();   // nach applyI18n: Dialoge auszeichnen, Fokusfalle scharf schalten
  buildBoard();
  _refreshRoleSelect();
  _refreshTaskTypeSelect();
  _buildParticipantChips([]);
  $('filter-status').value = 'offen';
  if (userSettings.compactView === '1') document.body.classList.add('compact');
  _updateCompactLabel();
  await loadAll();
  _updateFilterIndicator();
  _checkOverdueReminder();
  loadBell();   // Abzeichen der Glocke gleich beim Start stimmen lassen
  loadReviews();   // offene Budgetfälle für die Glocke (reviews.js)
  $('greet-bar').classList.toggle('hidden', userSettings.greetGuide !== '1');
  _initViewNav();   // nach loadAll: eine Ansicht aus der Adresse braucht die Daten
  _openDeepLinkTask();
  _openDeepLinkAbsence();
  _openDeepLinkCalendar();
}

/* ── Begrüßungszeile „Neu hier?“: nur neue Konten, bis sie geöffnet oder geschlossen wird ── */
function greetDone() {
  $('greet-bar').classList.add('hidden');
  _saveUserSetting('greetGuide', '0');
}

function greetOpen() {
  openDocsTab('guide');
  greetDone();
}

/* ── Direktlink /?task=<id> (Outlook-Add-in „Im Board öffnen") ──────────────
   Öffnet die Aufgabe, sobald das Board steht. Nicht sichtbare oder archivierte
   Aufgaben liefert /api/tasks nicht aus → Hinweis statt leerem Dialog.
   Der Parameter wird danach aus der Adresse entfernt, damit ein Neuladen
   den Dialog nicht erneut öffnet. */
function _openDeepLinkTask() {
  const params = new URLSearchParams(location.search);
  const id = params.get('task'), order = params.get('order');
  if (!id && !order) return;
  history.replaceState(null, '', location.pathname + location.hash);
  if (currentUser.terms_needed || currentUser.must_change_password
      || currentUser.prompt_setup_needed) return;   // Pflichtdialog hat Vorrang
  if (order) { if (currentUser.can_import_orders) openOrderImport(null, order); return; }   // Link aus Outlook
  if (tasks.some(x => x.id === id)) openModal(id);
  else showToast(t('bell.not_visible'));
}

/* ── Direktlink /?absence=<id> (Admin → Abwesenheit „Aufgaben klären") ────────
   Der Admin-Bereich ist eine eigene Seite ohne Board-Globals; die Aktionsliste
   lebt im Board und wird von dort per Direktlink geöffnet. /?absence=new öffnet
   die Abwesenheitsmeldung selbst — den einen Hauptzugang (☰), Issue #28. */
function _openDeepLinkAbsence() {
  const id = new URLSearchParams(location.search).get('absence');
  if (!id) return;
  history.replaceState(null, '', location.pathname + location.hash);
  if (currentUser.terms_needed || currentUser.must_change_password
      || currentUser.prompt_setup_needed) return;
  if (id === 'new') { openAbsence(); return; }
  openAbsConflicts(id, { quiet: false });
}

/* ── Kopfleisten-Menüs: Werkzeuge (☰) und Konto (Avatar) ─────────────────────
   Beide liegen in einem eigenen .menu-wrap; es ist immer höchstens eins offen.
   Bedienung nach WAI-Menümuster: Öffnen setzt den Fokus auf den ersten Eintrag,
   Pfeiltasten/Pos1/Ende wandern, Esc schließt und gibt den Fokus an den Knopf. */
const _MENUS = { 'main-menu': 'btn-menu', 'account-menu': 'btn-account', 'task-menu': 'btn-task-menu' };

function toggleMenu(e, id = 'main-menu') {
  e.stopPropagation();
  const open = $(id).classList.contains('hidden');
  closeMenu();
  if (!open) return;
  if (id === 'main-menu') _updateGroupMenu();
  $(id).classList.remove('hidden');
  $(_MENUS[id]).setAttribute('aria-expanded', 'true');
  _menuItems($(id))[0]?.focus();
}

function closeMenu(restoreFocus) {
  for (const [id, btn] of Object.entries(_MENUS)) {
    const m = $(id);
    if (!m || m.classList.contains('hidden')) continue;
    m.classList.add('hidden');
    $(btn).setAttribute('aria-expanded', 'false');
    if (restoreFocus) $(btn).focus();
  }
}

function _menuOpen() {
  return Object.keys(_MENUS).some(id => !$(id).classList.contains('hidden'));
}

/* Sichtbare Einträge — per CSS ausgeblendete (Rechte) zählen nicht mit. */
function _menuItems(menu) {
  return [...menu.querySelectorAll('[role^="menuitem"]')].filter(el => el.getClientRects().length);
}

document.addEventListener('keydown', e => {
  const menu = e.target.closest?.('.main-menu');
  if (!menu || !['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
  e.preventDefault();
  const items = _menuItems(menu), i = items.indexOf(e.target);
  const next = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1
    : (i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
  items[next]?.focus();
});

let _userInitials = '';
/* Avatar: Initialen aus dem Benutzernamen („rene.muenz" → RM, „René Münz" → RM). */
function _renderAccountButton() {
  const name = currentUser.username || '';
  const parts = name.split(/[\s._@-]+/).filter(Boolean);
  const ini = (parts.length > 1 ? parts[0][0] + parts[1][0] : name.slice(0, 2)).toUpperCase();
  // Eigenes Profilfoto (auch ohne Freigabe) statt Initialen
  const av = avatarImg(currentUser.avatar_url);
  for (const id of ['user-initials', 'user-initials-lg']) {
    if (av) $(id).innerHTML = av; else $(id).textContent = ini;
  }
  $('btn-account').classList.toggle('has-avatar', !!av);
  _userInitials = ini;
  $('btn-account').setAttribute('aria-label', `${t('tt.account')}: ${name}`);
  $('menu-cmdk-kbd').textContent = _cmdkKbdLabel();
}

/* ── Ansichten ────────────────────────────────────────────────────────────────
   Alle Sichten zeigen denselben Aufgabenbestand; der Umschalter in der Kopfleiste
   wechselt zwischen ihnen. Die _open…/_close…-Funktionen der Module bleiben die
   eigentliche Arbeit; switchView schließt die aktuelle Sicht sauber (Projektplan
   fragt bei ungespeicherten Änderungen) und öffnet die neue. Den Aktiv-Zustand
   setzt ein MutationObserver auf die Sicht-Container — so stimmt er auch, wenn
   eine Sicht über einen anderen Weg (Glocke, Stammdaten, Zurück-Knopf) wechselt.
   Die Sicht steht in der Adresse (#auslastung …): Zurück-Taste und Neuladen
   behalten sie. Die Kürzel sind sprachneutral fest, damit Links überall gelten. */
const _VIEWS = {
  board:    { el: 'board',         slug: '' },
  mytasks:  { el: 'mytasks-view',  slug: 'meine-aufgaben', open: () => _openMyTasks(),      close: () => _closeMyTasks() },
  workload: { el: 'workload-view', slug: 'auslastung',     open: () => _openWorkloadView(), close: () => _closeWorkloadView() },
  project:  { el: 'project-view',  slug: 'projektplan',    open: () => _openProjectView(),  close: () => _closeProjectView() },
  birdview: { el: 'birdview-view', slug: 'birdview',       open: () => _openBirdview(),     close: () => _closeBirdview() },
};

function _currentView() {
  for (const [id, v] of Object.entries(_VIEWS)) {
    if (id !== 'board' && $(v.el) && !$(v.el).classList.contains('hidden')) return id;
  }
  return 'board';
}

function switchView(id) {
  if (!_VIEWS[id] || (id === 'birdview' && !currentUser.can_birdview)) id = 'board';
  const cur = _currentView();
  if (cur === id) { _syncViewNav(); return; }
  if (cur === 'project' && !_pvConfirmDiscard()) { _syncViewNav(); return; }
  if (cur !== 'board') _VIEWS[cur].close();
  if (id !== 'board') _VIEWS[id].open();
  _syncViewNav();
}

function _syncViewNav() {
  const cur = _currentView();
  document.querySelectorAll('.view-btn').forEach(b => {
    if (b.dataset.view === cur) b.setAttribute('aria-current', 'page');
    else b.removeAttribute('aria-current');
  });
  const want = _VIEWS[cur].slug ? '#' + _VIEWS[cur].slug : '';
  if (location.hash !== want) history.pushState(null, '', location.pathname + location.search + want);
}

function _viewFromHash() {
  const slug = decodeURIComponent(location.hash.slice(1));
  // Soll/Ist ist seit v2.193 der Reiter „Zeiten“ der Projektseite — alte Links gelten weiter
  if (slug === 'soll-ist') { _pvTab = 'times'; return 'project'; }
  return Object.keys(_VIEWS).find(k => _VIEWS[k].slug && _VIEWS[k].slug === slug) || 'board';
}

function _initViewNav() {
  const mo = new MutationObserver(_syncViewNav);
  Object.values(_VIEWS).forEach(v => $(v.el) && mo.observe($(v.el), { attributes: true, attributeFilter: ['class'] }));
  window.addEventListener('popstate', () => switchView(_viewFromHash()));
  const start = _viewFromHash();
  if (start !== 'board') switchView(start);
  else _syncViewNav();
}

/* Zurück zum Board aus jeder Sonderansicht — über den Ansichtswechsel, damit
   der Projektplan bei ungespeicherten Änderungen nachfragt. */
function showBoard() {
  switchView('board');
}

document.addEventListener('click', e => {
  if (!e.target.closest('.menu-wrap')) closeMenu();
  if (!e.target.closest('.bell-wrap')) closeBell();
});

/* ── Tägliche Erinnerung: Überfälligkeitsmails über den lokalen Mail-Client ─ */
function _checkOverdueReminder() {
  if (!config.overdue_reminder) return;   // Admin → System, Standard aus (dann nur ☰ → Status-Mail)
  const today = new Date().toISOString().slice(0, 10);
  if (localStorage.getItem('overdueRemindDate') === today) return;
  const n = tasks.filter(t =>
    t.due_date && t.due_date < today && t.status !== 'Erledigt' && t.role !== 'inbox'
  ).length;
  if (!n) return;
  const pill = $('overdue-pill');
  $('overdue-pill-text').innerHTML = icon('mail', 14) + esc(t('pill.overdue', { n }));
  pill.classList.remove('hidden');
}

function overdueRemindSend() {
  localStorage.setItem('overdueRemindDate', new Date().toISOString().slice(0, 10));
  $('overdue-pill').classList.add('hidden');
  triggerOverdueMails();
}

function overdueRemindDismiss() {
  localStorage.setItem('overdueRemindDate', new Date().toISOString().slice(0, 10));
  $('overdue-pill').classList.add('hidden');
}

/* ── Keyboard ────────────────────────────────────────────────────────────── */
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    // Lizenz-Onboarding ist nicht schließbar → Escape schluckt (nichts dahinter schließen)
    if (!$('terms-backdrop').classList.contains('hidden'))     { return; }
    if (!$('cmdk-backdrop').classList.contains('hidden'))      { closeCmdk(); return; }
    if (_menuOpen())                                            { closeMenu(true); return; }
    if (typeof _mtClosePopover === 'function' && _mtClosePopover(true)) return;
    if (!$('bell-menu').classList.contains('hidden'))          { closeBell(); return; }
    if (!$('help-backdrop').classList.contains('hidden'))      { closeHelp(); return; }
    if (!$('legal-backdrop').classList.contains('hidden'))     { closeLegal(); return; }
    if (!$('info-backdrop').classList.contains('hidden'))      { closeInfo(); return; }
    if (!$('briefing-backdrop').classList.contains('hidden'))  { closeBriefing(); return; }
    if (!$('archive-backdrop').classList.contains('hidden'))   { closeArchive(); return; }
    if (!$('pw-backdrop').classList.contains('hidden'))        { closePasswordDialog(); return; }
    if (!$('task-history-backdrop').classList.contains('hidden')) { closeTaskHistory(); return; }
    if (!$('review-backdrop').classList.contains('hidden')) { closeReviews(); return; }
    if (!$('budget-notice-backdrop').classList.contains('hidden')) { closeBudgetNotice(); return; }
    if (!$('bulk-email-overlay').classList.contains('hidden')) { closeBulkEmail(); return; }
    if (!$('email-overlay').classList.contains('hidden'))      { closeEmail();     return; }
    if (!$('import-backdrop').classList.contains('hidden'))    { closeImport();    return; }
    if (!$('orders-backdrop').classList.contains('hidden'))    { closeOrderImport(); return; }
    if (!$('filter-backdrop').classList.contains('hidden'))    { closeFilterDialog(); return; }
    // Go-Live-Dialog liegt über Stammdaten bzw. Projektplan → zuerst schließen
    if (!$('golive-backdrop').classList.contains('hidden'))     { closeGoLive(); return; }
    if (!$('stammdaten-backdrop').classList.contains('hidden')) { closeStammdaten(); return; }
    // Diese drei fehlten in der Kette — sie ließen sich nur mit der Maus schließen.
    // Vorschau-Maske über dem Auswahldialog: Escape bricht die Analyse ab.
    if (!$('dispatch-preview-backdrop').classList.contains('hidden')) { dpClose(); return; }
    if (!$('time-backdrop').classList.contains('hidden'))        { closeTimeTracking(); return; }
    if (!$('time-export-backdrop').classList.contains('hidden')) { closeTimeExport(); return; }
    if (!$('time-report-backdrop').classList.contains('hidden')) { closeTimeReport(); return; }
    if (!$('abs-conflicts-backdrop').classList.contains('hidden')) { closeAbsConflicts(); return; }
    if (!$('calev-backdrop').classList.contains('hidden'))     { closeCalendarEvent(); return; }
    if (!$('absence-backdrop').classList.contains('hidden'))   { closeAbsence(); return; }
    if (!$('auto-dispatch-backdrop').classList.contains('hidden')) { closeAutoDispatch(); return; }
    // Escape = „ohne E-Mail": die Frist ist schon verschoben, offen ist nur die Mail.
    if (!$('snooze-mail-backdrop').classList.contains('hidden')) { closeSnoozeMail(); return; }
    if (!$('modal-backdrop').classList.contains('hidden'))     { closeModal();     return; }
    // Birdview-Seitenpanel: erst nach dem Aufgabendialog darüber schließen
    if (typeof _bvPanelOpen === 'function' && _bvPanelOpen()) { _bvClosePanel(); return; }
  }
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    if (!$('modal-backdrop').classList.contains('hidden')) saveTask();
  }
});

/* ── Ticket-ID Listener ──────────────────────────────────────────────────── */
$('modal-ticket').addEventListener('blur', () => {
  $('modal-ticket').value = normalizeTicketId($('modal-ticket').value);
});

/* ── Project / Milestone reload on customer / project change ─────────────── */
$('modal-customer').addEventListener('blur',   () => { _loadModalProjects(); _loadModalContacts(); });
$('modal-project').addEventListener('change',  () => _loadModalMilestones());

/* ── Filters ─────────────────────────────────────────────────────────────── */
function _refreshTeamFilter() {
  const sel = $('filter-team');
  sel.innerHTML = `<option value="">${esc(t('filter.teams_all'))}</option>` +
    (teams || []).map(t => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('');
  const saved = userSettings.teamFilter || '';
  if ([...sel.options].some(o => o.value === saved)) sel.value = saved;
}

// Kundensuche des Boards bleibt oben & live (wiederverwendbares Standard-Muster, core.js)
_boardCS = attachCustomerSuggest('filter-customer', 'customer-suggest', {
  names:   () => window._customerNames || [],
  onInput: renderBoard,   // Board live nach Teilstring filtern
  onPick:  renderBoard,
});
// Projektsuche im Filter-Dialog — greift erst bei „Anwenden" (kein Live-Render)
_projectCS = attachCustomerSuggest('filter-project', 'project-suggest', {
  names: () => window._projectNames || [],
});
// Status/Team/Sortierung liegen im Filter-Dialog und wirken erst über „Anwenden".

/* ── Filter-Dialog (Status/Team/Sortierung/Projekt) ─────────────────────── */
function openFilterDialog()  { $('filter-backdrop').classList.remove('hidden'); }
function closeFilterDialog() { $('filter-backdrop').classList.add('hidden'); }

function applyFilterDialog() {
  _saveUserSetting('teamFilter', $('filter-team').value);
  _updateFilterIndicator();
  closeFilterDialog();
  renderBoard();
}

// Nur die Dialog-Felder auf den Standard-Arbeitsstand setzen (Status „Offen",
// wie beim App-Start; Anwendung erst per „Anwenden")
function resetFilterDialog() {
  $('filter-status').value  = 'offen';
  $('filter-team').value    = '';
  $('filter-sort').value    = 'manual';
  $('filter-project').value = '';
  $('filter-change-request').checked = false;
}

// Kopf-Button „Filter löschen": ALLE Filter inkl. Suche + Kunde leeren und rendern
function clearAllFilters() {
  $('search').value          = '';
  $('filter-customer').value = '';
  resetFilterDialog();
  _saveUserSetting('teamFilter', '');
  _updateFilterIndicator();
  renderBoard();
}

// Kennzeichnung am Filter-Button, wenn ein Dialog-Filter vom Standard abweicht
// (Standard = Status „Offen", kein Team, Sortierung „Manuell", kein Projekt).
// Der Tooltip nennt zusätzlich die abweichenden Felder — so ist ohne Öffnen des
// Dialogs erkennbar, WAS gesetzt ist, nicht nur DASS etwas gesetzt ist.
function _updateFilterIndicator() {
  const btn = $('btn-filter');
  if (!btn) return;
  const gesetzt = [];
  if ($('filter-status').value !== 'offen') gesetzt.push(t('filterdlg.status'));
  if ($('filter-team')?.value)              gesetzt.push(t('filterdlg.team'));
  if ($('filter-sort').value !== 'manual')  gesetzt.push(t('filterdlg.sort'));
  if ($('filter-project')?.value)           gesetzt.push(t('filterdlg.project'));
  if ($('filter-change-request').checked)  gesetzt.push(t('cr.filter'));
  btn.classList.toggle('filter-active', gesetzt.length > 0);
  btn.dataset.tooltip = gesetzt.length
    ? t('tt.filter_active', { list: gesetzt.join(', ') })
    : t('tt.filter');
}

/* ── Änderungs-Hinweis: alle 60s prüfen, ob Kollegen etwas geändert haben ── */
setInterval(async () => {
  if (document.hidden) return;
  try {
    const stats = await api('GET', '/api/stats');
    if (_lastStatsJson && JSON.stringify(stats) !== _lastStatsJson) {
      $('refresh-pill').classList.remove('hidden');
    }
    loadBell();   // Glocke am selben Takt — keine zweite Weckquelle
    loadReviews();
  } catch { /* Server kurz weg — nächster Versuch in 60s */ }
}, 60000);

async function refreshFromPill() {
  $('refresh-pill').classList.add('hidden');
  await loadAll();
}
$('search').addEventListener('input', renderBoard);
$('comment-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); addComment(); }
});

/* ── Next-step suggestion confirm ────────────────────────────────────────── */
$('modal-next-step').addEventListener('input', _clearNextStepSuggestion);
$('modal-next-step').addEventListener('keydown', e => {
  if (e.key === 'Enter' && $('modal-next-step').classList.contains('is-suggestion')) {
    e.preventDefault();
    _clearNextStepSuggestion();
  }
  if (e.key === 'Escape') {
    e.stopPropagation();   // verhindert, dass das Modal geschlossen wird
    $('modal-next-step').value = '';
    _clearNextStepSuggestion();
  }
});

/* ── Company-Farbe: Header-Verlauf links (kräftig) → rechts (schwach) ────── */
function _applyCompanyColor(hex) {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex || '')) return;
  const mix = (c, t, p) => Math.round(c + (t - c) * p);
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  // rechtes Ende: 85 % Richtung Standard-Header-Dunkel (#1b1a19) ausgefadet
  const weak = `rgb(${mix(r, 27, .85)}, ${mix(g, 26, .85)}, ${mix(b, 25, .85)})`;
  const header = document.querySelector('header');
  if (header) header.style.background = `linear-gradient(90deg, ${hex} 0%, ${weak} 100%)`;
}

/* ── Akzentfarbe: app-weite Primär-Buttons (getrennt von der Header-Farbe) ─
   Eigene, zweite Farbe statt des Header-Werts: der Header-Verlauf ist für
   eine große Fläche kalibriert (rechtes Ende fadet immer Richtung Dunkel
   aus) und wäre auf einer kleinen Button-Fläche unpassend; eine dunkel
   gewählte Headerfarbe muss außerdem nicht automatisch als Button-Akzent
   taugen. --btn-accent-fg wird aus der WCAG-Luminanz der Akzentfarbe berechnet
   (nie fix weiß) — sonst wird ein hell gewählter Akzent unlesbar; die
   Buttonfläche selbst ist in Hell/Dunkel identisch (kein body.dark-Override
   für .btn-primary & Co.), die berechnete Textfarbe gilt also für beide
   Modi gleichermaßen. */
function _accentFg(hex) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
  const lin = c => c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  const L = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  const contrastWhite = 1.05 / (L + 0.05);
  const contrastBlack = (L + 0.05) / 0.05;
  return contrastBlack > contrastWhite ? '#201f1e' : '#ffffff';
}
function _applyAccentColor(hex) {
  const root = document.documentElement.style;
  if (!/^#[0-9a-fA-F]{6}$/.test(hex || '')) { root.removeProperty('--btn-accent'); root.removeProperty('--btn-accent-fg'); return; }
  root.setProperty('--btn-accent', hex);
  root.setProperty('--btn-accent-fg', _accentFg(hex));
}

/* ── Systemsprache (in den Benutzereinstellungen) ────────────────────────── */
async function setLanguage(code) {
  if (code === LANG) return;
  await api('POST', '/api/set-language', { language: code });
  // robust für hunderte Strings: nach dem Speichern neu laden
  window.location.reload();
}

/* ── Kompakte Ansicht ────────────────────────────────────────────────────── */
function _updateCompactLabel() {
  const el = $('menu-compact');
  if (!el) return;
  const on = document.body.classList.contains('compact');
  // Icon aus dem Katalog statt einer zweiten Kopie des Markups aus index.html.
  el.innerHTML = icon('rows') + ' <span id="menu-compact-label">' +
    esc(t(on ? 'menu.compact_off' : 'menu.compact_on')) + '</span>';
}

/* ☰ → Darstellung → „Spalten gruppieren“: einzige Stelle für die Gruppierung
   (Nicht gruppieren / Team / Standort). Eine Dimension steht nur da, wenn sie mehr
   als eine Gruppe ergibt; ohne beide entfällt der ganze Block. */
function _updateGroupMenu() {
  const el = $('menu-group');
  if (!el) return;
  const shown = dim => dim === 'off' || _groupCount(dim) > 1;
  const cur = _groupDim();
  const active = cur && shown(cur) ? cur : 'off';
  el.classList.toggle('hidden', !shown('team') && !shown('location'));
  el.querySelectorAll('[data-group]').forEach(b => {
    b.classList.toggle('hidden', !shown(b.dataset.group));
    b.setAttribute('aria-checked', String(b.dataset.group === active));
  });
}

function setBoardGrouping(dim) {
  closeMenu(true);
  if (dim === (_groupDim() || 'off')) return;
  _saveUserSetting('boardGroupBy', dim);
  buildBoard();
  renderBoard();
}


function toggleCompactView() {
  const on = document.body.classList.toggle('compact');
  _saveUserSetting('compactView', on ? '1' : '0');
  _updateCompactLabel();
}

/* ── Erscheinungsbild: Hell / Dunkel / System (pro Gerät) ────────────────── */
const _themeMedia = window.matchMedia('(prefers-color-scheme: dark)');

function _themeMode() {
  // Migration vom alten Zwei-Wege-Schalter (localStorage 'darkMode')
  let m = localStorage.getItem('theme');
  if (!m) {
    const old = localStorage.getItem('darkMode');
    m = old === '1' ? 'dark' : old === '0' ? 'light' : 'system';
    localStorage.setItem('theme', m);
    localStorage.removeItem('darkMode');
  }
  return m;
}

function _applyTheme(mode) {
  const dark = mode === 'dark' || (mode === 'system' && _themeMedia.matches);
  document.body.classList.toggle('dark', dark);
}

function _initTheme() {
  _applyTheme(_themeMode());
  // Systemwechsel live übernehmen, solange „System" aktiv ist
  _themeMedia.addEventListener('change', () => {
    if (_themeMode() === 'system') _applyTheme('system');
  });
}

function setTheme(mode) {
  localStorage.setItem('theme', mode);
  _applyTheme(mode);
  _updateThemeButtons();
}

function _updateThemeButtons() {
  const cur = _themeMode();
  document.querySelectorAll('#us-theme button').forEach(b =>
    b.classList.toggle('active', b.dataset.theme === cur));
}

/* ── Logout ──────────────────────────────────────────────────────────────── */
async function logout() {
  await api('POST', '/api/logout');
  window.location = '/login';
}

/* ── Benutzereinstellungen (Sprache · Erscheinungsbild · Passwort) ────────── */
let _pwForced = false;
let _usSec = 'profile';

// Menü links: zeigt genau einen Bereich rechts. Der Passwort-Knopf im Fuß
// gehört nur zum Passwort-Bereich.
function switchUserSettingsSec(sec) {
  const nav = document.querySelector(`[data-us-nav="${sec}"]`);
  if (!nav || nav.hidden) sec = _pwForced ? 'password' : 'profile';
  _usSec = sec;
  document.querySelectorAll('[data-us-sec]').forEach(el => { el.hidden = el.dataset.usSec !== sec; });
  document.querySelectorAll('[data-us-nav]').forEach(el => {
    if (el.dataset.usNav === sec) el.setAttribute('aria-current', 'true'); else el.removeAttribute('aria-current');
  });
  $('pw-save').style.display = sec === 'password' ? '' : 'none';
  if (sec === 'twofa') renderTwoFactor();
  if (sec === 'calendar') renderCalendarSettings();
  if (sec === 'briefing') loadBriefingSettings();
}

function openUserSettings(forced) {
  _pwForced = !!forced;
  $('pw-old').value = ''; $('pw-new').value = ''; $('pw-new2').value = '';
  $('pw-error').style.display = 'none';
  $('pw-forced-hint').style.display = _pwForced ? '' : 'none';
  $('pw-close').style.display  = _pwForced ? 'none' : '';
  $('pw-cancel').style.display = _pwForced ? 'none' : '';
  // Erzwungener Passwortwechsel: nur der Passwort-Bereich, kein Menü
  $('us-panel').style.display = _pwForced ? 'none' : '';
  const hasEmp = !!currentUser.employee_role && !!employees[currentUser.employee_role];
  $('us-nav-calendar').hidden = !hasEmp;
  $('us-nav-skills').hidden = !(hasEmp && !currentUser.read_only);
  $('us-ident-user').textContent = currentUser.username || '';
  const emp = hasEmp ? employees[currentUser.employee_role] : null;
  $('us-ident-emp').textContent = emp
    ? (emp.name ? `${emp.name} (${currentUser.employee_role})` : currentUser.employee_role)
    : t('settings.ident_none');
  $('us-nav-calfeed').hidden = !currentUser.employee_role;
  if (!_pwForced) {
    $('us-lang').innerHTML = AVAILABLE_LANGS.map(l =>
      `<option value="${esc(l.code)}"${l.code === LANG ? ' selected' : ''}>${esc(l.label)}</option>`).join('');
    _updateThemeButtons();
    _renderAvatarSettings();
    _renderMySkills();
    // Kalender-Abo: nur sinnvoll mit eigener Zuständigkeit (sonst gibt es nichts
    // Terminiertes, das abonniert werden könnte).
    $('us-calfeed').style.display = '';
    if (currentUser.employee_role) _renderCalendarFeedState();
  }
  switchUserSettingsSec(_pwForced ? 'password' : _usSec);
  $('pw-backdrop').classList.remove('hidden');
  setTimeout(() => { if (_usSec === 'password') $('pw-old').focus({ preventScroll: true }); }, 50);
}

/* ── Profilbild ─────────────────────────────────────────────────────────────
   Das Bild wird im Browser quadratisch (Mitte) zugeschnitten und auf 192 px
   verkleinert — der Server bekommt nur das kleine JPEG. Fremde sehen es erst
   nach der Freigabe; danach Mitarbeiter neu laden, damit Spaltenköpfe und
   Karten den neuen Stand zeigen. */
function _renderAvatarSettings() {
  const has = !!currentUser.avatar_url;
  const pv = $('us-avatar-preview');
  if (has) pv.innerHTML = avatarImg(currentUser.avatar_url); else pv.textContent = _userInitials;
  $('us-avatar-remove').style.display = has ? '' : 'none';
  $('us-avatar-public').disabled = !has;
  $('us-avatar-public').checked = has && !!currentUser.avatar_public;
}

async function _avatarChanged(res) {
  currentUser.avatar_url = res.avatar_url || '';
  currentUser.avatar_public = !!res.avatar_public;
  _renderAccountButton();
  _renderAvatarSettings();
  const emps = await api('GET', '/api/employees');
  if (apiOk(emps)) { employees = emps; buildBoard(); renderBoard(); }
}

function _squareJpeg(file, size = 192) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const canvas = Object.assign(document.createElement('canvas'), { width: size, height: size });
      const g = canvas.getContext('2d');
      g.fillStyle = '#fff';            // transparente PNGs bekommen Weiß statt Schwarz
      g.fillRect(0, 0, size, size);
      g.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, size, size);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL('image/jpeg', 0.85));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image')); };
    img.src = url;
  });
}

async function uploadAvatar(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file) return;
  let image;
  try { image = await _squareJpeg(file); }
  catch { showToast(t('settings.avatar_bad')); return; }
  const res = await api('PUT', '/api/me/avatar', { image });
  if (!apiOk(res)) { showToast(apiErr(res) || t('settings.avatar_bad')); return; }
  await _avatarChanged(res);
}

async function removeAvatar() {
  const res = await api('DELETE', '/api/me/avatar');
  if (!apiOk(res)) { showToast(apiErr(res) || t('settings.avatar_failed')); return; }
  await _avatarChanged(res);
}

async function setAvatarPublic(on) {
  const res = await api('PUT', '/api/me/avatar', { public: !!on });
  if (!apiOk(res)) { showToast(apiErr(res) || t('settings.avatar_failed')); _renderAvatarSettings(); return; }
  await _avatarChanged(res);
}

/* ── Eigene Fähigkeiten: nur ergänzen ───────────────────────────────────────
   Der Bestand ist schreibgeschützt (pflegt der Admin); neue Einträge hängt der
   Server kommagetrennt an employees.skills an. */
let _usSkillItems = [];
let _usSkillSel = -1;

function _renderMySkills() {
  const role = currentUser.employee_role;
  const show = !!role && !!employees[role] && !currentUser.read_only;
  $('us-skills').style.display = show ? '' : 'none';
  if (!show) return;
  _usSkillItems = (employees[role].skills || '').split(/[,;\n]/).map(x => x.trim()).filter(Boolean);
  $('us-skills-chips').innerHTML = _usSkillItems.length
    ? _usSkillItems.map((x, i) => `<button type="button" class="us-chip" data-on-click="openSkillEdit(${i})">${esc(x)}</button>`).join('')
    : `<span class="us-hint">${esc(t('settings.skills_none'))}</span>`;
  closeSkillEdit();
  $('us-skills-new').value = '';
  $('us-skills-req').value = '';
  loadMySkillRequests();
}

function openSkillEdit(i) {
  _usSkillSel = i;
  $('us-skill-edit-label').textContent = t('settings.skills_edit_label', { skill: _usSkillItems[i] });
  $('us-skill-edit-new').value = _usSkillItems[i];
  $('us-skill-edit').hidden = false;
  $('us-skill-edit-new').focus();
  $('us-skill-edit-new').select();
}

function closeSkillEdit() { _usSkillSel = -1; $('us-skill-edit').hidden = true; }

function _skillReqResult(res) {
  if (!apiOk(res)) { showToast(apiErr(res) || t('settings.skills_req_failed')); return false; }
  showToast(t('settings.skills_req_sent'), 'ok');
  loadMySkillRequests();
  return true;
}

async function submitSkillChange(kind) {
  const old = _usSkillItems[_usSkillSel];
  if (old === undefined) return;
  const op = kind === 'remove' ? { op: 'remove', old } : { op: 'replace', old, new: $('us-skill-edit-new').value.trim() };
  if (kind === 'replace' && (!op.new || op.new === old)) return;
  if (_skillReqResult(await api('POST', '/api/me/skill-requests', { mode: 'struct', ops: [op] }))) closeSkillEdit();
}

async function submitSkillFree() {
  const text = $('us-skills-req').value.trim();
  if (text.length < 3) return;
  const btn = $('us-skills-req-btn');
  btn.disabled = true;
  try {
    if (_skillReqResult(await api('POST', '/api/me/skill-requests', { mode: 'free', text }))) $('us-skills-req').value = '';
  } finally { btn.disabled = false; }
}

async function loadMySkillRequests() {
  const res = await api('GET', '/api/me/skill-requests');
  const box = $('us-skills-reqs');
  if (!apiOk(res) || !(res.requests || []).length) { box.innerHTML = `<span class="us-hint">${esc(t('settings.skills_reqs_none'))}</span>`; return; }
  box.innerHTML = res.requests.map(r => {
    const what = (r.ops || []).map(o => o.op === 'replace' ? `${o.old} → ${o.new}` : o.op === 'remove' ? `− ${o.old}` : `+ ${o.new}`).join(' · ') || r.text;
    const open = r.status === 'clear' || r.status === 'manual';
    return `<div class="us-req"><span class="us-req-what">${esc(what)}</span>`
      + `<span class="us-req-st is-${esc(r.status)}">${esc(t('settings.skills_st_' + r.status))}</span>`
      + (open ? `<button type="button" class="btn btn-cancel" data-on-click="withdrawSkillRequest(${Number(r.id)})">${esc(t('settings.skills_withdraw'))}</button>` : '')
      + (r.note ? `<div class="us-hint">${esc(r.note)}</div>` : '') + `</div>`;
  }).join('');
}

async function withdrawSkillRequest(id) {
  const res = await api('DELETE', `/api/me/skill-requests/${id}`);
  if (!apiOk(res)) { showToast(apiErr(res)); }
  loadMySkillRequests();
}

async function addMySkills() {
  const skills = $('us-skills-new').value.trim();
  if (!skills) return;
  const res = await api('POST', '/api/me/skills', { skills });
  if (!apiOk(res)) { showToast(apiErr(res) || t('settings.skills_failed')); return; }
  const role = currentUser.employee_role;
  if (employees[role]) employees[role].skills = res.skills || '';
  _renderMySkills();
  showToast(res.added?.length ? t('settings.skills_added', { list: res.added.join(', ') })
                              : t('settings.skills_known'), 'ok');
}

/* ── Kalender-Abo (iCalendar) ──────────────────────────────────────────────
   Das Klartext-Token wird nie gespeichert und kann serverseitig nicht erneut
   angezeigt werden (wie bei API-Schlüsseln) — nach dem Erzeugen zeigt die
   URL-Box es genau einmal, danach nur noch der „aktiv"-Zustand. */
function _renderCalendarFeedState() {
  $('calfeed-none').style.display   = currentUser.calendar_feed_active ? 'none' : '';
  $('calfeed-active').style.display = currentUser.calendar_feed_active ? '' : 'none';
  $('calfeed-url-box').style.display = 'none';
}

async function generateCalendarFeed() {
  const res = await api('POST', '/api/me/calendar-feed');
  if (!apiOk(res) || !res.token) { showToast(apiErr(res) || t('settings.calfeed_error')); return; }
  currentUser.calendar_feed_active = true;
  $('calfeed-url').value = `${location.origin}/calendar/${res.token}.ics`;
  $('calfeed-none').style.display    = 'none';
  $('calfeed-active').style.display  = 'none';
  $('calfeed-url-box').style.display = '';
}

async function revokeCalendarFeed() {
  const res = await api('DELETE', '/api/me/calendar-feed');
  if (!apiOk(res)) { showToast(apiErr(res)); return; }
  currentUser.calendar_feed_active = false;
  _renderCalendarFeedState();
}

function copyCalendarFeedUrl() {
  const input = $('calfeed-url');
  input.select();
  navigator.clipboard?.writeText(input.value).catch(() => {});
  showToast(t('settings.calfeed_copied'), 'ok');
}

// Rückwärtskompatibler Alias (wird u.a. beim erzwungenen Wechsel in init() genutzt)
function openPasswordDialog(forced) { openUserSettings(forced); }

function closePasswordDialog() {
  if (_pwForced) return;   // erzwungener Wechsel: kein Abbrechen
  $('pw-backdrop').classList.add('hidden');
}

async function savePassword() {
  const err = $('pw-error');
  err.style.display = 'none';
  if ($('pw-new').value !== $('pw-new2').value) {
    err.textContent = t('pw.mismatch');
    err.style.display = '';
    return;
  }
  const r = await api('POST', '/api/change-password', {
    old_password: $('pw-old').value,
    new_password: $('pw-new').value,
  });
  if (r.ok) {
    const wasForced = _pwForced;
    _pwForced = false;
    $('pw-backdrop').classList.add('hidden');
    // Beim ERZWUNGENEN Wechsel hat der Server sämtliche Init-Calls des Boards mit 403
    // abgewiesen (auth.enforce_password_change greift, solange das Flag gesetzt ist) —
    // Konfiguration, Stammdaten und Aufgaben sind also leer. Neu laden, sonst bliebe
    // das Board bis zu einem manuellen Reload leer. Die nächste Onboarding-Stufe
    // (Sprachwahl) stößt init() nach dem Reload selbst wieder an.
    if (wasForced) { location.reload(); return; }
    // Direkt nach dem erzwungenen Erst-Passwortwechsel die Sprachwahl anschließen
    if (currentUser.prompt_setup_needed) openSetupLanguage();
  } else {
    err.textContent = r.error || t('pw.change_failed');
    err.style.display = '';
  }
}

/* ── Ersteinrichtung Schritt 1: Lizenzhinweise zur Kenntnis nehmen ──────────────── */
async function openTermsDialog() {
  const agree   = $('terms-agree');
  const confirm = $('terms-confirm');
  $('terms-error').style.display = 'none';
  agree.checked = false;
  confirm.disabled = true;
  agree.onchange = () => { confirm.disabled = !agree.checked; };
  $('terms-backdrop').classList.remove('hidden');
  await showLegal('terms', 'terms-body', LANG);
}

async function acceptTerms() {
  if (!$('terms-agree').checked) return;
  const btn = $('terms-confirm');
  btn.disabled = true;
  const r = await api('POST', '/api/accept-terms');
  if (r.ok) {
    $('terms-backdrop').classList.add('hidden');
    // Nächste Onboarding-Stufe: Passwortwechsel (nur bei Default-Passwort) bzw. Sprachwahl
    if (currentUser.must_change_password) openPasswordDialog(true);
    else if (currentUser.prompt_setup_needed) openSetupLanguage();
  } else {
    btn.disabled = false;
    const box = $('terms-error');
    box.textContent = r.error || 'Error';
    box.style.display = '';
  }
}

/* ── Ersteinrichtung: Prompt-/UI-Sprache wählen ───────────────────────────── */
function openSetupLanguage() {
  $('setup-lang-error').style.display = 'none';
  $('setup-lang-backdrop').classList.remove('hidden');
}

async function chooseSetupLanguage(lang) {
  $('setup-lang-de').disabled = true;
  $('setup-lang-en').disabled = true;
  try {
    // Presets global setzen + eigene UI-Sprache setzen, dann neu laden
    await Promise.all([
      api('POST', '/api/admin/prompt-presets/apply', { language: lang }),
      api('POST', '/api/set-language', { language: lang }),
      // Opt-in „unklare Antworten melden" (Standard aus) — gleich mit festlegen
      api('PUT', '/api/admin/help-settings', { help_feedback_mail: $('setup-help-mail').checked }),
    ]);
    location.reload();
  } catch (e) {
    $('setup-lang-de').disabled = false;
    $('setup-lang-en').disabled = false;
    const box = $('setup-lang-error');
    box.textContent = e.message || 'Error';
    box.style.display = '';
  }
}

// Theme vor dem ersten Rendern anwenden (verhindert Flackern)
_initTheme();

/* ── Go ──────────────────────────────────────────────────────────────────── */
init();

/* Logo im Kopf: im Board bleiben statt neu zu laden (Issue #3: statt Inline-Ausdruck) */
function goHome(ev) {
  if (window.switchView) { ev.preventDefault(); switchView('board'); }
}
