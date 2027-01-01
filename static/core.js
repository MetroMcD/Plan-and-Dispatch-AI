/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── State ───────────────────────────────────────────────────────────────── */
let tasks       = [];
let config      = { roles: {}, statuses: [], priorities: [] };
let employees   = {};     // { role: { role, name, email, skills } }
let editing     = null;   // task id in modal, null = new task
let dragId      = null;
let defaultRole = null;   // pre-select when opening via column button
let _emailData  = {};     // cached email subject/body for current task
let _bulkData   = {};     // { role: { to, subject, body } } for bulk email
let _taskTypesToDelete = new Set(); // ids to DELETE on saveTaskTypes()
let taskTypes          = [];        // [{id, name}]
let selectedIds   = new Set(); // task ids selected for bulk actions
let customers     = [];        // [{id, name}]
let teams         = [];        // [{id, name}] — für den Team-Filter
let locations     = [];        // [{id, name, logo, color}] — für Standort-Logos
let holidays      = [];        // [{date, name, location_id}] aus /api/config; location_id '' = alle
let absences      = [];        // [{role, start_date, end_date, start_half, end_half, kind}]
let goliveRisks   = {};        // {task_id: {risk:'late', reason, forecast, ref, project, customer}} — /api/golive-risks

/* Rote Pille „Go-Live" auf Board-Kachel und in „Meine Aufgaben": nur Aufgaben, deren
   Prognose hinter dem Go-Live ihres Projekts liegt (routes.golive_risks). */
function goliveBadgeHtml(taskId, override) {
  const r = override || goliveRisks[taskId];   // override: Live-Bewertung im Projektplan
  if (!r) return '';
  const tip = t('board.golive_badge_tt', { project: r.project || '', ref: fmtDate(r.ref),
                                          forecast: r.forecast ? fmtDate(r.forecast) : '—' });
  return `<span class="card-golive-badge" title="${esc(tip)}" aria-label="${esc(tip)}">${icon('flag', 12)}${esc(t('board.golive_badge'))}</span>`;
}
                               // — Abwesenheiten im Anzeigefenster. Eigener Endpunkt statt
                               // /api/config: der wird einmal beim Start geholt und nie
                               // aufgefrischt, eine neu erfasste Abwesenheit bliebe sonst
                               // bis zum Neuladen ohne Wirkung auf Spaltenkopf und Auslastung.
let currentUser   = {};        // { username, is_admin } — aus /api/me
let userSettings  = {};        // serverseitig gespeicherte Board-Einstellungen (pro Konto)
let lastStats     = {};        // letzter /api/stats-Stand (Team-Aggregat)
let _lastStatsJson = '';       // Baseline für den Änderungs-Hinweis (Polling)

/* Board-Einstellung am Benutzerkonto speichern (fire-and-forget) */
function _saveUserSetting(key, value) {
  userSettings[key] = value;
  api('PUT', '/api/user-settings', { [key]: value });
}

/* ── Icon-Katalog ────────────────────────────────────────────────────────────
   Gezeichnete Linien-Icons im Board-Header-Stil (Lucide, seit v2.83 die Hausform):
   24er-viewBox, `stroke="currentColor"`, Strichstärke 2, runde Enden — sie färben
   sich also mit der Textfarbe ihrer Umgebung und brauchen keine eigene
   Dunkelmodus-Regel.

   Diese Map ist die Quelle für **JS-erzeugtes** Markup (Kacheln, AI-Box,
   Unteraufgaben-Zeilen). Markup in den HTML-Dateien trägt sein SVG weiterhin
   inline — das ist Bestand und braucht keinen Renderschritt. Wo dasselbe Symbol
   an beiden Orten vorkommt, ist die Zeichnung hier die maßgebliche.

   Größen: 14 px auf Kacheln, 16 px in Dialogen, 18 px in der Kopfleiste. */
const ICONS = {
  // aus dem Bestand übernommen (Kopfleiste / ☰-Menü / Admin) — nicht neu zeichnen
  bot:       '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2M20 14h2M15 13v2M9 13v2"/>',
  sparkles:  '<path d="M12 3l-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3z"/><path d="M5 3v4M3 5h4M19 17v4M17 19h4"/>',
  clock:     '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  mail:      '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  rows:      '<rect x="3" y="4" width="18" height="7" rx="1"/><rect x="3" y="13" width="18" height="7" rx="1"/>',

  // neu, in derselben Geometrie-Sprache
  check:     '<polyline points="20 6 9 17 4 12"/>',
  plus:      '<path d="M12 5v14M5 12h14"/>',
  x:         '<path d="M18 6 6 18M6 6l12 12"/>',
  chevron:   '<polyline points="6 9 12 15 18 9"/>',
  trash:     '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6M14 11v6"/>',
  pencil:    '<path d="M17 3a2.83 2.83 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/>',
  target:    '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2"/>',
  warning:   '<path d="M10.3 4.3 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  pin:       '<path d="M12 17v5"/><path d="M9 10.8a2 2 0 0 1-1.1 1.8l-1.8.9A2 2 0 0 0 5 15.2V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.8a2 2 0 0 0-1.1-1.7l-1.8-.9A2 2 0 0 1 15 10.8V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>',
  inbox:     '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.4 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.4-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.8 1.1z"/>',
  hash:      '<path d="M4 9h16M4 15h16M10 3 8 21M16 3l-2 18"/>',
  search:    '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  ticket:    '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 17v2M13 11v2"/>',
  calendar:  '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  hourglass: '<path d="M5 2h14M5 22h14"/><path d="M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4a2 2 0 0 0-.6 1.4V22"/><path d="M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4a2 2 0 0 0 .6-1.4V2"/>',
  bell:      '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  folder:    '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9L9.6 3.9A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',
  branch:    '<path d="M6 3v12"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>',
  // eigene Zeichnung, damit Anlage- und Fälligkeitsdatum nicht dasselbe Symbol tragen
  calendarPlus: '<path d="M8 2v4M16 2v4"/><path d="M21 13V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h8"/><path d="M3 10h18M16 19h6M19 16v6"/>',
  // Doppelhäkchen: vom Quellsystem geschlossen — unterscheidbar vom „erledigt"-Häkchen
  checkCheck:   '<path d="M18 6 7 17l-5-5"/><path d="m22 10-7.5 7.5L13 16"/>',
  // Person mit Häkchen: „Meine Aufgaben"
  message:      '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  userCheck:    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
  // Person mit Minus: „abwesend" — Zwilling zu userCheck, gilt für jede Art
  // (Urlaub, krank, Fortbildung), deshalb kein Flugzeug/Palme.
  userMinus:    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M16 11h6"/>',
  repeat:       '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
  refresh:      '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
  copy:         '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  archive:      '<rect width="20" height="5" x="2" y="3" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
  upload:       '<path d="M12 3v12"/><path d="m17 8-5-5-5 5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
  download:     '<path d="M12 15V3"/><path d="m7 10 5 5 5-5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
  database:     '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/>',
  // wortgleich mit dem inline-SVG am Header-Auto-Dispatch-Knopf — dieselbe
  // Zeichnung, damit Knopf und der Dialog, den er öffnet, sichtbar zusammengehören
  dispatch:     '<path d="M16 3h5v5"/><path d="M8 3H3v5"/><path d="M21 3l-7 7"/><path d="M3 3l7 7"/><path d="M12 22v-8"/><path d="M9 17l3-3 3 3"/>',
  help:         '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
  chat:         '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M9.5 9a2.5 2.5 0 0 1 4.8.8c0 1.7-2.3 2.2-2.3 2.2"/><path d="M12 14h.01"/>',
  keyboard:     '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="M6 8h.01M10 8h.01M14 8h.01M18 8h.01M8 12h.01M12 12h.01M16 12h.01M7 16h10"/>',
  info:         '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  filePlus:     '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M9 15h6M12 12v6"/>',
  fileText:     '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
  settings:     '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  lock:         '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  sun:          '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon:         '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  monitor:      '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8M12 17v4"/>',
  globe:        '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
  building:     '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
  tag:          '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42Z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
  users:        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  // Zielflagge: Go-Live eines Projekts (Projektplan, Stammdaten, Go-Live-Dialog)
  flag:         '<path d="M4 22V4"/><path d="M4 4h13l-2 4 2 4H4"/>',
  // Kettenglied: Aufgabenverkettung (Vorgänger/Nachfolger)
  link:         '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
};

/* Icon als Markup-Schnipsel. `aria-hidden`, weil neben jedem Icon entweder Text
   oder ein aria-label des Knopfes steht — die Grafik selbst hat nichts zu sagen. */
function icon(name, size = 16) {
  const d = ICONS[name];
  if (!d) return '';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 24 24"`
       + ` fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"`
       + ` stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
}

/* Knopfbeschriftung mit Icon setzen. `textContent` würde das SVG löschen — jede
   Stelle, die eine Beschriftung neu schreibt, muss deshalb hierdurch. */
function setBtnLabel(btn, iconName, text, size = 16) {
  if (!btn) return;
  // Text als BLANKER Textknoten hinter dem Icon — nur so ersetzt applyI18n ihn
  // später, statt eine zweite Beschriftung davorzusetzen.
  btn.innerHTML = icon(iconName, size) + esc(text);
}

/* ── Role colours ────────────────────────────────────────────────────────── */
const _INBOX_COLOR   = '#8a8886';
const _STACKED_ROLES = []; // Rollen, die vertikal gestapelt würden — aktuell keine (alle Spalten einzeln)

function _roleColor(role) {
  if (role === 'inbox') return _INBOX_COLOR;
  // Auflösung: eigene Mitarbeiterfarbe → Teamfarbe → Grau (Pflege: Admin-Grundlagen)
  const emp = employees[role];
  if (emp?.color) return emp.color;
  const teamColor = (teams || []).find(t => t.id === emp?.team_id)?.color;
  return teamColor || '#9e9e9e';
}

/* Netto-Wochenkapazität: Wochenstunden abzüglich Planungspuffer (buffer_pct auf
   0–90 % geklemmt). 0 = keine Kapazitätspflege → nirgends eine Auslastung zeigen.
   ZWILLING von routes._net_cap_week — beide identisch halten. Genutzt von der
   Auslastungssicht und dem Board-Spaltenkopf; eine zweite Formel würde erst
   auffallen, wenn zwei Ansichten verschiedene Zahlen für dieselbe Person nennen. */
function _netCapWeek(emp) {
  const gross  = parseFloat((emp || {}).weekly_hours) || 0;
  const buffer = Math.min(90, Math.max(0, parseFloat((emp || {}).buffer_pct) || 0));
  return gross * (1 - buffer / 100);
}

/* ── Abwesenheit & Arbeitstage ─────────────────────────────────────────────
   ZWILLINGE von db.work_days / db.absence_factor / routes._net_cap_window —
   alle drei Paare identisch halten. Die Abwesenheiten kommen über /api/config
   (config.absences), gekürzt auf das Fenster, das das Board anzeigt. */

const _DEFAULT_WORK_DAYS = [1, 2, 3, 4, 5];   // Mo–Fr, wenn nichts gepflegt ist

/* Datum → 'JJJJ-MM-TT' in ORTSZEIT. Bewusst nicht toISOString(): das rechnet nach
   UTC und liefert östlich von Greenwich am frühen Morgen den Vortag.
   workload.js hat mit _wlFmtIso dieselbe Funktion; core.js darf aber nicht nach
   oben in ein später geladenes Modul greifen, deshalb hier eigenständig. */
/* Kennzahlen einer Aufgabe (Issue #21) — Zwilling von db.task_figures: Restaufwand =
   erledigt 0, sonst korrigierter Wert, sonst Aufwand − Ist (nie negativ); Prognose =
   Ist + Restaufwand; Fortschritt = Ist ÷ Prognose. Ist = booked_hours (gemergt). */
function taskFigures(task) {
  const effort = parseFloat(task.estimated_hours) || 0;
  const ist = parseFloat(task.booked_hours) || 0;
  const done = task.status === 'Erledigt';
  const raw = task.remaining_hours;
  let rest, source;
  if (done) { rest = 0; source = 'done'; }
  else if (raw !== null && raw !== undefined && raw !== '') { rest = Math.max(parseFloat(raw) || 0, 0); source = 'manual'; }
  else { rest = Math.max(effort - ist, 0); source = 'derived'; }
  const r2 = v => Math.round(v * 100) / 100;
  const forecast = ist + rest;
  const progress = done ? 100 : (forecast > 0 ? Math.round(ist / forecast * 100) : 0);
  return { effort: r2(effort), actual: r2(ist), remaining: r2(rest), remaining_source: source,
           forecast: r2(forecast), progress };
}

/* Last EINER Aufgabe im Fenster [heute, horizon] (Issue #26) — Zwilling von
   routes._task_load: Restaufwand statt Aufwand; Frist im Fenster → ganzer Restaufwand,
   sonst das, was die Tagesplanung (`plan_ahead`, Tage ab heute) in die Kapazitätsspanne
   (ganze Wochen ab heute, wie _netCapWindow) legt; ohne
   Planung terminlose als Grundlast, spätere Fristen gar nicht. */
function _taskLoad(task, horizon) {
  const rest = taskFigures(task).remaining;
  const due = task.due_date || '';
  // Serie: die Frist ist nur der nächste Termin, es zählen die Termine im Fenster
  if (due && due <= horizon && !task.recurring) return rest;
  const plan = task.plan_ahead || [];
  if (!plan.length) return due ? 0 : rest;
  // Plantage bis zum Ende der Kapazitätsspanne (ganze Wochen ab heute, wie _netCapWindow)
  const heute = new Date(); heute.setHours(0, 0, 0, 0);
  const cutD = new Date(heute); cutD.setDate(cutD.getDate() + 7 * _windowWeeks(_isoDay(heute), horizon));
  const cut = _isoDay(cutD);
  return Math.min(rest, plan.reduce((s, [d, h]) => s + (d < cut ? (parseFloat(h) || 0) : 0), 0));
  return due ? 0 : rest;
}

function _isoDay(d) {
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const t = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${t}`;
}

/* Arbeitstage als ISO-Wochentage (1 = Montag). Leeres Feld ⇒ Mo–Fr, damit
   Installationen ohne gepflegte Arbeitstage unverändert rechnen. */
function _workDays(emp) {
  const roh = String((emp || {}).work_days || '')
    .split(/[,;]/).map(t => parseInt(t, 10))
    .filter(n => n >= 1 && n <= 7);
  const uniq = [...new Set(roh)].sort();
  return uniq.length ? uniq : _DEFAULT_WORK_DAYS;
}

/* Abwesenheiten einer Rolle aus dem Global. */
function _absencesFor(role) {
  return (absences || []).filter(a => a.role === role);
}

/* Welcher Anteil des Tages fällt aus: 0, 0.5 oder 1. Halbe Tage nur an den
   Rändern; überlappende Abwesenheiten werden addiert und bei 1 gedeckelt. */
function _absenceFactor(iso, absences) {
  let anteil = 0;
  for (const a of absences || []) {
    if (!(a.start_date <= iso && iso <= a.end_date)) continue;
    if (iso === a.start_date && a.start_half === 'pm')    anteil += 0.5;
    else if (iso === a.end_date && a.end_half === 'am')   anteil += 0.5;
    else                                                  anteil += 1;
  }
  return Math.min(1, anteil);
}

/* Ein Feiertag, der für diesen Mitarbeiter gilt: globale Einträge plus die seines
   Standorts. ZWILLING von db.holiday_dates. */
function _holidayDates(emp, list) {
  const ort = (emp || {}).location_id || '';
  const out = new Set();
  for (const h of list || []) if (!h.location_id || h.location_id === ort) out.add(h.date);
  return out;
}

/* Summe der abwesenden ARBEITSTAGE im Fenster (halbe Tage zählen 0,5).
   Nur Arbeitstage dieses Mitarbeiters zählen. Ein Feiertag ist ein ganzer Tag und
   verdrängt eine Abwesenheit am selben Tag (kostet nie doppelt). `feiertage`
   fehlt ⇒ das Global `holidays`; leere Tabelle ⇒ Zahlen wie vor den Feiertagen.
   ZWILLING von routes._absent_day_sum. */
function _absentDaySum(emp, absences, vonIso, bisIso, feiertage) {
  const frei = _holidayDates(emp, feiertage === undefined ? holidays : feiertage);
  if ((!absences || !absences.length) && !frei.size) return 0;
  const tage = _workDays(emp);
  const start = new Date(vonIso + 'T00:00:00');
  const ende  = new Date(bisIso + 'T00:00:00');
  if (isNaN(start) || isNaN(ende) || ende < start) return 0;
  let summe = 0;
  for (const d = new Date(start); d <= ende; d.setDate(d.getDate() + 1)) {
    const wt = ((d.getDay() + 6) % 7) + 1;           // JS 0=So → ISO 1=Mo
    if (!tage.includes(wt)) continue;
    const iso = _isoDay(d);
    summe += frei.has(iso) ? 1 : _absenceFactor(iso, absences || []);
  }
  return summe;
}

/* Was eine einzelne Abwesenheit zusätzlich kostet: Feiertage in ihrem Zeitraum
   sind ohnehin frei und zählen hier nicht mit. */
function _absenceDelta(emp, absences, vonIso, bisIso) {
  return _absentDaySum(emp, absences, vonIso, bisIso)
       - _absentDaySum(emp, [], vonIso, bisIso);
}

/* ceil(Tage/7), mindestens 1 — ZWILLING von routes._window_weeks. */
function _windowWeeks(vonIso, bisIso) {
  const ms = Date.parse(bisIso + 'T00:00:00') - Date.parse(vonIso + 'T00:00:00');
  return Math.max(1, Math.ceil(ms / 6048e5));
}

/* Stunden, die Kalendertermine im Fenster kosten (emp.calendar_loss, vom Server berechnet).
   Je Tag höchstens, was Feiertag und Abwesenheit übrig lassen.
   ZWILLING von routes._calendar_loss_sum. */
function _calendarLossSum(emp, absences, vonIso, bisIso) {
  const loss = (emp || {}).calendar_loss;
  if (!loss) return 0;
  const frei = _holidayDates(emp, holidays);
  const satz = _netCapWeek(emp) / _workDays(emp).length;
  let summe = 0;
  for (const [iso, h] of Object.entries(loss)) {
    if (iso < vonIso || iso > bisIso || frei.has(iso)) continue;
    summe += Math.min(h, satz * (1 - _absenceFactor(iso, absences || [])));
  }
  return summe;
}

/* Netto-Kapazität im Fenster [vonIso, bisIso], in Stunden.
   Grundlage bleibt die bisherige Rechnung (Netto-Wochenstunden x Wochen im
   Fenster); NEU ist allein der Abzug der abwesenden Arbeitstage. Ohne erfasste
   Abwesenheit ist der Abzug 0 — Bestandszahlen bleiben damit exakt gleich.
   ZWILLING von routes._net_cap_window — beide identisch halten. */
function _netCapWindow(emp, vonIso, bisIso, absences) {
  const woche = _netCapWeek(emp);
  if (woche <= 0) return 0;
  const tage = _workDays(emp);
  const satzProTag = woche / tage.length;
  const verloren = satzProTag * _absentDaySum(emp, absences, vonIso, bisIso)
    + _calendarLossSum(emp, absences, vonIso, bisIso);
  return Math.max(0, woche * _windowWeeks(vonIso, bisIso) - verloren);
}

/* Tooltip-Zeile zum Abzug durch Kalendertermine ('' ohne Abzug) */
function _calLossTip(emp, absences, vonIso, bisIso) {
  const h = _calendarLossSum(emp, absences, vonIso, bisIso);
  return h > 0.01 ? '\n' + t('cal.loss_tip', { h: fmtHours(h) }) : '';
}

/* ── Utilities ───────────────────────────────────────────────────────────── */
const $   = id => document.getElementById(id);
// Wichtig: auch Anführungszeichen escapen — Werte landen in HTML-Attributen
// (value="…", title="…"); ohne &quot; wäre ein Attribut-Ausbruch (Stored XSS) möglich.
const esc = s  => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
                                 .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
// & zuerst escapen: sonst decodiert der HTML-Attribut-Parser ein vom Nutzer
// eingegebenes "&#39;" zu einem echten Anführungszeichen, BEVOR JS den String
// sieht — das bricht aus dem String aus, obwohl escJs das Zeichen "korrekt"
// als \' maskiert hat (Stored-XSS-Lücke, gefunden im Audit 2026-10).
const escJs = s => String(s ?? '').replace(/&/g,'&amp;').replace(/\\/g,'\\\\').replace(/'/g,"\\'").replace(/"/g,'&quot;').replace(/</g,'\\x3C');

function fmtDate(iso) {
  // Ohne Maskierung ausgegeben (HTML, Titel, Text) — deshalb nur echte Datumswerte durchlassen
  const p = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  return p ? `${p[3]}.${p[2]}.${p[1]}` : '';
}

/* Ausgang eines Aufrufs NICHT-AUFZÄHLBAR an das Ergebnis heften.
   Nicht-aufzählbar ist wesentlich: der Rückgabewert wird an anderen Stellen
   gespreadet und als PUT-Body zurückgeschickt — eine normale Eigenschaft
   würde dabei mitwandern. Bestandsaufrufe bleiben dadurch unverändert:
   sie lesen weiterhin nur die Nutzdaten. */
function _tagResult(data, ok, status, message) {
  const out = (data !== null && typeof data === 'object') ? data : {};
  Object.defineProperty(out, '__res', {
    value: { ok, status, message: message || '' },
    enumerable: false, configurable: true, writable: true,
  });
  return out;
}

async function api(method, path, body) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  try {
    const r = await fetch(path, opts);
    if (r.status === 401) { window.location = '/login'; return _tagResult({}, false, 401); }
    const text = await r.text();
    let data;
    try { data = JSON.parse(text); } catch { data = {}; }
    if (!r.ok) console.error(`API ${method} ${path} → ${r.status}`, data);
    return _tagResult(data, r.ok, r.status, data && data.error);
  } catch (err) {
    console.error(`API ${method} ${path} fehlgeschlagen:`, err);
    return _tagResult({}, false, 0);
  }
}

/* Gelang der Aufruf? Ergebnisse ohne Markierung (kommen nicht von api())
   gelten als erfolgreich — so verhält sich fremder Code wie bisher. */
function apiOk(res) { return res?.__res ? res.__res.ok : true; }

/* Lesbarer Fehlertext für die Oberfläche. Vorrang hat immer die Meldung des
   Servers ({'error': …}); erst danach greift der Text zum Statuscode. */
function apiErr(res) {
  const m = res?.__res;
  if (!m || m.ok) return '';
  if (m.message) return String(m.message);
  if (m.status === 0)   return t('err.offline');
  if (m.status === 403) return t('err.forbidden');
  if (m.status === 404) return t('err.notfound');
  if (m.status === 409) return t('err.conflict');
  if (m.status >= 500)  return t('err.server',  { status: m.status });
  return t('err.generic', { status: m.status });
}

/* ── Meldungen (Toasts) ────────────────────────────────────────────────────
   Fehler aus Hintergrund-Schreibvorgängen (Inline-Bearbeitung auf der Kachel,
   Bulk-Aktionen, Drag & Drop) haben kein Formular, in dem sie stehen könnten.
   Sie landen hier: unten rechts, bis zum Schließen sichtbar, gestapelt.
   Für Formulare ist die Inline-Box am Formular selbst der richtige Ort. */
function showToast(text, kind) {
  const region = $('toast-region');
  if (!region) { console.error(text); return; }
  const el = document.createElement('div');
  el.className = 'toast' + (kind ? ' toast-' + kind : '');
  if (kind !== 'ok') el.setAttribute('role', 'alert');
  const msg = document.createElement('span');
  msg.className = 'toast-text';
  msg.textContent = text;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'toast-close';
  btn.setAttribute('aria-label', t('toast.dismiss'));
  btn.textContent = '✕';
  btn.addEventListener('click', () => el.remove());
  el.append(msg, btn);
  region.appendChild(el);
  // Erfolgsmeldungen verschwinden von selbst; Fehler bleiben stehen,
  // damit ein verlorener Schreibvorgang nicht unbemerkt wegläuft.
  if (kind === 'ok') setTimeout(() => el.remove(), 4000);
  while (region.children.length > 4) region.firstElementChild.remove();
}

/* Fehlgeschlagenen Hintergrund-Schreibvorgang melden. Gibt true zurück,
   wenn alles gut ging — Aufrufer: `if (!reportFail(res, …)) return;` */
function reportFail(res, key, vars) {
  if (apiOk(res)) return true;
  if (res?.__res?.cancelled) return false;      // bewusst abgebrochen (Rückfrage verneint) — kein Fehler
  showToast(t(key, { ...(vars || {}), msg: apiErr(res) }));
  return false;
}

/* Aufgabenverkettung: Setzt ein Statuswechsel „In Bearbeitung"/„Erledigt" vor noch offene
   Vorgänger, antwortet der Server mit 409 {code:'blocked', predecessors}. apiPutTask fragt
   dann einmal nach und schickt bei „Ja" mit ignore_deps erneut. „Nein" liefert ein als
   `cancelled` markiertes Fehlergebnis (reportFail bleibt dafür still). */
function depBlockedText(res) {
  const names = (res.predecessors || []).map(p => '• ' + p.title);
  if (res.hidden) names.push('• ' + t('deps.hidden_n', { n: res.hidden }));
  return t('deps.confirm_blocked') + '\n\n' + names.join('\n');
}
async function apiPutTask(id, body) {
  const url = `/api/tasks/${encodeURIComponent(id)}`;
  const res = await api('PUT', url, body);
  if (apiOk(res) || res.__res?.status !== 409 || res.code !== 'blocked') return res;
  if (!confirm(depBlockedText(res))) {
    const c = _tagResult({}, false, 0, '');
    c.__res.cancelled = true;
    return c;
  }
  return api('PUT', url, { ...body, ignore_deps: true });
}

/* Kachel kurz rot aufblitzen lassen — zeigt, WO der Schreibvorgang scheiterte. */
function flashCardError(taskId) {
  const card = document.querySelector(`.card[data-id="${CSS.escape(String(taskId))}"]`);
  if (!card) return;
  card.classList.add('save-failed');
  setTimeout(() => card.classList.remove('save-failed'), 1600);
}

function statusClass(s) {
  return { 'Neu':'neu', 'In Bearbeitung':'inprogress', 'Erledigt':'done', 'Zurückgestellt':'blocked' }[s] ?? '';
}

const PRIO_RANK = { 'Kritisch': 0, 'Hoch': 1, 'Mittel': 2, 'Niedrig': 3 };

function isNew(task) {
  if (!task.created_at) return false;
  return (Date.now() - new Date(task.created_at)) < 48 * 3600 * 1000;
}

function isOverdue(due) {
  if (!due) return false;
  return new Date(due) < new Date(new Date().toDateString());
}

/* ── Ticket-ID Normalisierung ────────────────────────────────────────────── */
function normalizeTicketId(raw) {
  const s = raw.trim();
  if (!s) return '';
  if (/^[A-Za-z]/.test(s)) return s;                    // alphanumerisches Präfix (interner Nummernkreis) → unverändert
  if (!/\d/.test(s)) return s;                          // keine Ziffern → unverändert lassen
  // Bis 9 Stellen `#ID.000.000.000#`; längere Nummern verlustfrei in weiteren
  // Dreiergruppen (Zwilling von ingest.normalize_ticket_id — identisch halten).
  let d = s.replace(/\D/g, '').replace(/^0+/, '');
  d = d.length <= 9 ? d.padStart(9, '0') : d.padStart(Math.ceil(d.length / 3) * 3, '0');
  return '#ID.' + d.match(/\d{3}/g).join('.') + '#';
}

/* Zahl in der Sprache des Benutzers („2,5" / „2.5"). Für jede sichtbare Zahl mit
   Nachkommastellen — nie .replace('.', ','). */
function fmtNum(v, max = 1, min = 0) {
  return (parseFloat(v) || 0).toLocaleString(_locale(),
    { minimumFractionDigits: min, maximumFractionDigits: max, useGrouping: false });
}

/* Aufwand formatieren: immer in Stunden */
function fmtEstimate(hours) {
  const h = parseFloat(hours) || 0;
  if (!h) return '';
  return `${fmtNum(h, 2, 2)} h`; // immer 2 Nachkommastellen
}

/* Knappe Stundenangabe für enge Flächen (Spaltenkopf): eine Nachkommastelle,
   glatte Werte ohne ",0". `fmtEstimate` erzwingt bewusst zwei Stellen — im
   Spaltenkopf wären daraus „18,00 / 32,00 h" statt „18 / 32 h". */
function fmtHours(hours) {
  return fmtNum(Math.round((parseFloat(hours) || 0) * 10) / 10);
}

/* ── Wiederverwendbare Kundensuche (Vorschlags-Dropdown) ───────────────────
   STANDARD für ALLE Kundensuchen (Board, Projektplan, künftige Suchfelder).
   Das Board-Suchfeld ist die Vorlage: eigenes Dropdown statt <datalist>
   (Safari filtert datalist-Vorschläge beim Tippen nicht), Teilstring-Filter
   (Wortanfang zuerst, Treffer fett), Pfeiltasten + Enter, ARIA-Combobox.
   Neue Kundensuche = ein <input> + ein .customer-suggest-<div> ins Markup und
   EINMAL attachCustomerSuggest() aufrufen.
   opts: { names:()=>string[], onPick:(name)=>void, onInput?:(value)=>void,
           strict?, canChange?:()=>bool, onClear? }
   strict = „Auswahlfeld": das Feld hält immer einen bekannten Namen oder ist
   leer. Enter bei genau einem Treffer / exaktem Namen und Verlassen mit exaktem
   Namen übernehmen; sonstiger Text springt auf den letzten gültigen Namen
   zurück (nie Feld A, Inhalt B). canChange wird vor jedem Wechsel gefragt
   (false = Wechsel verworfen, Feld zeigt wieder den alten Namen); onClear
   feuert, wenn das Feld bewusst geleert wird (✕ bzw. leer verlassen).
   Rückgabe: { render, close, setCommitted } — render() z.B. aufrufen, wenn sich
   die Namensliste ändert und das Dropdown gerade offen ist. */
function attachCustomerSuggest(inputId, boxId, opts) {
  const input = $(inputId), box = $(boxId);
  if (!input || !box) return null;
  const namesFn = opts.names || (() => window._customerNames || []);
  const onPick  = opts.onPick || (() => {});
  const strict  = !!opts.strict;
  let committed = '';           // letzter gültiger Name (nur strict)
  let uid = 0;

  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', boxId);
  box.setAttribute('role', 'listbox');

  function matches() {
    const q = input.value.trim().toLowerCase();
    const all = namesFn();
    if (!q) return all.slice();
    const starts = [], inside = [];
    all.forEach(n => {
      const l = n.toLowerCase();
      if (l.startsWith(q) || l.split(/[\s\-/.,()]+/).some(w => w.startsWith(q))) starts.push(n);
      else if (l.includes(q)) inside.push(n);
    });
    return starts.concat(inside);
  }
  function mark(n) {
    const q = input.value.trim().toLowerCase();
    const i = q ? n.toLowerCase().indexOf(q) : -1;
    if (i < 0) return esc(n);
    return esc(n.slice(0, i)) + '<mark>' + esc(n.slice(i, i + q.length)) + '</mark>' + esc(n.slice(i + q.length));
  }
  function render() {
    const names = matches();
    input.removeAttribute('aria-activedescendant');
    if (!names.length) {
      if (!strict) { close(); return; }
      box.innerHTML = `<div class="customer-suggest-empty">${esc(t('suggest.none'))}</div>`;
    } else {
      box.innerHTML = names.slice(0, 30).map(n =>
        `<button type="button" role="option" id="${boxId}-o${++uid}" data-name="${esc(n)}">${mark(n)}</button>`).join('');
    }
    box.classList.remove('hidden');
    input.setAttribute('aria-expanded', 'true');
  }
  function close() {
    box.classList.add('hidden'); box.innerHTML = '';
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  function exact(v) {
    const l = v.trim().toLowerCase();
    return l ? namesFn().find(n => n.toLowerCase() === l) : undefined;
  }
  function revert() { input.value = committed; close(); }
  function commit(name) {
    if (!strict) { input.value = name; close(); onPick(name); return; }
    close();
    if (name === committed) { input.value = committed; return; }
    if (opts.canChange && !opts.canChange()) { input.value = committed; return; }
    committed = name; input.value = name;
    if (name) onPick(name); else if (opts.onClear) opts.onClear();
  }
  function settle() {   // Feld verlassen / Enter ohne Auswahl
    if (!strict) return;
    const v = input.value.trim();
    if (!v) { commit(''); return; }
    const hit = exact(v);
    if (hit) { commit(hit); return; }
    const m = matches();
    if (m.length === 1 && document.activeElement === input) { commit(m[0]); return; }
    revert();
  }

  // mousedown statt click: preventDefault hält den Fokus im Suchfeld
  box.addEventListener('mousedown', e => {
    const b = e.target.closest('button[data-name]');
    if (b) { e.preventDefault(); commit(b.getAttribute('data-name')); }
  });
  input.addEventListener('input', () => { render(); if (opts.onInput) opts.onInput(input.value); });
  input.addEventListener('search', () => { if (strict && !input.value) commit(''); });   // natives ✕
  input.addEventListener('focus', render);
  input.addEventListener('blur', () => setTimeout(() => {
    if (strict && document.activeElement !== input) settle();
    close();
  }, 150));
  input.addEventListener('keydown', e => {
    if (box.classList.contains('hidden')) {
      if (e.key === 'ArrowDown') { e.preventDefault(); render(); }
      else if (e.key === 'Enter' && strict) { e.preventDefault(); settle(); }
      return;
    }
    const items = [...box.querySelectorAll('button')];
    let idx = items.findIndex(b => b.classList.contains('active'));
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!items.length) return;
      idx = e.key === 'ArrowDown' ? Math.min(idx + 1, items.length - 1) : Math.max(idx - 1, 0);
      items.forEach((b, i) => b.classList.toggle('active', i === idx));
      input.setAttribute('aria-activedescendant', items[idx].id);
      items[idx].scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (idx >= 0) commit(items[idx].getAttribute('data-name'));
      else if (strict) settle();
      else close();
    } else if (e.key === 'Escape') {
      e.stopPropagation(); close();
      if (strict) { e.preventDefault(); input.value = committed; }   // natives Esc-Leeren des Suchfelds unterdrücken
    }
  });
  return { render, close, setCommitted: n => { committed = n || ''; } };
}

/* Kundenliste für Projektplan/Soll-Ist: Stammdaten ∪ Kunden mit Aufgaben —
   ein Kunde ohne Aufgabe, aber mit Projekt, muss dort auffindbar sein. */
function _customerNamesAll() {
  const set = new Set((customers || []).map(c => c.name).filter(Boolean));
  (window._customerNames || []).forEach(n => set.add(n));
  return [...set].sort((a, b) => a.localeCompare(b, 'de'));
}

/* ── Data refresh ────────────────────────────────────────────────────────── */
async function loadAll() {
  if (typeof _cardMsCache !== 'undefined') _cardMsCache = {};   // Meilenstein-Cache der Kacheln invalidieren
  const [res, abs, risks, emps] = await Promise.all([
    api('GET', '/api/tasks'),
    api('GET', '/api/absences').catch(() => ({})),
    api('GET', '/api/golive-risks').catch(() => ({})),
    api('GET', '/api/employees').catch(() => ({})),
    loadStats(),
  ]);
  // Abwesenheiten wandern mit jedem Board-Abruf mit — die Kapazität im Spaltenkopf
  // soll nicht erst nach einem Neuladen stimmen.
  if (abs && Array.isArray(abs.items)) absences = abs.items;
  // Ebenso der Abzug durch Kalendertermine (Mitarbeiter-Stammdaten selbst bleiben stehen)
  if (emps && apiOk(emps)) for (const r of Object.keys(employees)) {
    if (emps[r]) employees[r].calendar_loss = emps[r].calendar_loss;
  }
  // Go-Live-Risiko ist Zusatz: schlägt der Abruf fehl, bleibt der letzte Stand stehen
  if (risks && apiOk(risks) && typeof risks === 'object' && !Array.isArray(risks)) goliveRisks = risks;
  // Schlägt der Abruf fehl, liefert api() ein Objekt statt eines Arrays.
  // Ungeprüft übernommen stünde `tasks` danach auf {} und das Board wäre
  // leer — nicht zu unterscheiden von „es gibt keine Aufgaben".
  if (!apiOk(res) || !Array.isArray(res)) {
    showToast(t('err.load_board', { msg: apiErr(res) || t('err.generic', { status: 0 }) }));
    return;
  }
  tasks = res;
  _refreshCustomerFilter();
  renderBoard();
}

/* ── Profilfotos ─────────────────────────────────────────────────────────────
   Einzige Stelle, die ein Foto rendert. Die URL kommt fertig vom Server
   (/api/me bzw. avatar_url an Mitarbeitern/Kommentaren) — fremde Fotos nur,
   wenn der Benutzer sie freigegeben hat. Ohne URL: '' (Aufrufer zeigt Initialen
   oder nichts). Der Eingang hat nie ein Foto. */
function avatarImg(url, cls = '', title = '') {
  if (!url) return '';
  return `<img class="avatar${cls ? ' ' + cls : ''}" src="${esc(url)}" alt=""${title ? ` title="${esc(title)}"` : ''} loading="lazy">`;
}
function roleAvatar(role, cls = '') {
  const emp = role && role !== 'inbox' ? employees[role] : null;
  return emp?.avatar_url ? avatarImg(emp.avatar_url, cls, emp.name || '') : '';
}
/* Identity-Chip (Spaltenkopf Board/Auslastung): Foto statt Initialen, Farbring bleibt. */
function roleDot(role, initials, inner = '', style = '') {
  const av = roleAvatar(role);
  return `<span class="col-dot${av ? ' has-avatar' : ''}"${style ? ` style="${style}"` : ''} data-initials="${av ? '' : esc(initials)}" aria-hidden="true">${av || inner}</span>`;
}
