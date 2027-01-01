/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Glocke: Freitext-Anlagen, Auto-Dispatch-Planungen, Zuweisungen, Agent-Hinweise ──
   (4) Sammelhinweise des AI-Agenten (bell_notices, siehe _bellNoticeHtml): „manuell zu
   planen" nur für Planer (auth.can_plan), „neue Tickets" für die Empfänger, Fehler für
   Admins und Planer. Glocke geöffnet = gelesen.

   Drei Eintragsarten: (1) „Aufgabe erzeugen & schließen" im Hintergrund — die
   letzten 20 eigenen Einträge, höchstens 7 Tage alt, Klick öffnet die Aufgabe
   zum schnellen Nachbessern; (2) Auto-Dispatch-Planungen (seit v2.128, läuft
   serverseitig im Hintergrund, Glocke meldet „bereit" und öffnet die
   Bestätigungsmaske, bulk.js dpOpenRun, siehe _bellRunHtml); (3) Zuweisungen
   (seit v2.153) — jemand/etwas anderes hat dir eine Aufgabe gegeben (manuell,
   bestätigter Auto-Dispatch, Abwesenheits-Aktionsliste, ERP/HubSpot/MCP).
   Violettes Personen-Haken-Symbol statt des grauen Hakens, damit „von dir
   selbst per AI-Text angelegt" und „dir zugewiesen" auf den ersten Blick
   unterscheidbar bleiben, siehe _bellAssignHtml.

   Ein gescheiterter AI-Text-Lauf hat KEINE Aufgabe — nur den Rohtext. Er steht
   als rote Zeile hier und öffnet beim Klick die Neuanlage mit vorbelegtem
   Text; der Benutzer entscheidet dann selbst, ob er es erneut versucht.

   Kein WebSocket (hat das Projekt nirgends): die Liste kommt per Polling, im
   Normalfall am bestehenden 60-s-Takt aus main.js, direkt nach einem Absenden
   für kurze Zeit schneller (bellTrack). */

let _bellItems = [];      // letzter Serverstand (Freitext-Anlagen)
let _bellRuns  = [];      // Auto-Dispatch-Läufe im Hintergrund (bulk.js dpOpenRun)
let _bellAssignments = []; // Dir zugewiesene Aufgaben (von anderen/AI/Schnittstelle)
let _bellNotices = [];     // Hinweise: manual | assigned | error (AI-Agent) | budget (Projekt-Owner)
let _bellOrders = [];      // „Auftrag einlesen" (orders.js)
let _bellBriefing = '';    // ID des laufenden Wochenbriefings, leer = keines (extras.js)
let _bellFast  = null;    // Timer des schnellen Takts, null = aus
let _bellUntil = 0;       // Ende des schnellen Takts (ms seit Epoche)
let _bellRunden = 0;      // Runden im schnellen Takt (die ersten zwei immer)

/* Serverstand holen, Abzeichen und Liste neu aufbauen. */
async function loadBell() {
  const res = await api('GET', '/api/ai-intakes');
  if (!apiOk(res) || !Array.isArray(res?.items)) return;
  const vorher = _bellItems;
  const runsVorher = _bellRuns;
  const assignVorher = _bellAssignments;
  const noticesVorher = _bellNotices;
  _bellItems = res.items;
  _bellRuns  = Array.isArray(res.runs) ? res.runs : [];
  _bellAssignments = Array.isArray(res.assignments) ? res.assignments : [];
  _bellNotices = Array.isArray(res.notices) ? res.notices : [];

  const briefingVorher = _bellBriefing;
  _bellBriefing = res.briefing_running || '';

  // Agent-Hinweise: neue bzw. fortgeschriebene ungelesene melden sich einmal per Toast
  // („manual" bewusst nicht — nur der Glockenzähler, kein Dauerrauschen für Planer).
  const key = n => `${n.id}|${n.updated_at}`;
  const bekannt = new Set(noticesVorher.map(key));
  for (const n of _bellNotices.filter(x => !x.seen && !bekannt.has(key(x)))) {
    if (n.kind === 'assigned') showToast(t('bell.notice_assigned_toast', { n: n.count }), 'ok');
    else if (n.kind === 'error') showToast(t('bell.notice_error_toast'));
    else if (n.kind === 'briefing' && $('briefing-backdrop').classList.contains('hidden')) showToast(_bellBriefingTitle(n), _bellBudgetSnap(n).failed ? undefined : 'ok');
    else if (n.kind === 'budget') showToast(t('bell.notice_budget_toast', { title: _bellBudgetSnap(n).title || t('bell.untitled') }));
    else if (n.kind === 'golive' || n.kind === 'golive_risk') showToast(_bellGoliveTitle(n));
    else if (n.kind === 'series') showToast(_bellSeriesTitle(n));
    else if (n.kind === 'dep_free' || n.kind === 'dep_moved') showToast(_bellDepTitle(n), 'ok');
    else if (n.kind === 'skill_req') showToast(t('bell.notice_skillreq', { who: _bellBudgetSnap(n).user || '?' }));
    else if (n.kind === 'skill_req_done') showToast(t('bell.notice_skilldone_' + (_bellBudgetSnap(n).status || 'done')), 'ok');
    else if (n.kind === 'comment') showToast(t('bell.notice_comment_toast', { title: _bellBudgetSnap(n).title || t('bell.untitled') }), 'ok');
    else if (n.kind === 'review_result') showToast(t('bell.notice_review_toast', { title: _bellBudgetSnap(n).title || t('bell.untitled') }), 'ok');
  }

  // Neu hinzugekommene Zuweisungen melden sich einmal per Toast — Übergang wie
  // bei done_toast/run_ready_toast, nicht einfach „alles Ungelesene".
  const neueZuweisungen = _bellAssignments.filter(a => !assignVorher.some(p => p.id === a.id));
  for (const a of neueZuweisungen) {
    showToast(t('bell.assign_toast', { title: a.title || t('bell.untitled') }), 'ok');
  }

  // Planungsläufe: fertig gewordene melden sich einmal per Toast. Board nachladen,
  // weil die Analyse Felder befüllt hat (Priorität, Aufwand, Meilenstein …).
  const runLief = new Set(runsVorher.filter(r => r.status === 'running').map(r => r.id));
  const runFertig = _bellRuns.filter(r => runLief.has(r.id) && r.status !== 'running');
  for (const r of runFertig) {
    if (r.status === 'error')  showToast(t('bell.run_failed_toast'));
    else if (r.assign)         showToast(t('bell.run_ready_toast', { n: r.total }), 'ok');
    else                       showToast(t('bell.run_filled_toast', { n: r.total }), 'ok');
  }
  const ordVorher = new Set(_bellOrders.filter(o => o.status === 'running').map(o => o.id));
  _bellOrders = Array.isArray(res.orders) ? res.orders : [];
  for (const o of _bellOrders.filter(x => ordVorher.has(x.id) && x.status !== 'running')) {
    if (!$('orders-backdrop').classList.contains('hidden')) continue;   // Dialog zeigt es selbst
    showToast(t(o.status === 'error' ? 'bell.order_error' : 'bell.order_ready'), o.status === 'error' ? undefined : 'ok');
  }
  if (briefingVorher && !_bellBriefing) briefingFinished();
  _bellDispatchBusy();
  // Neu geladener Tab mit laufender Planung: schnellen Takt aufnehmen, sonst käme
  // die Fertigmeldung erst mit dem 60-s-Takt.
  if ((_bellBriefing || _bellRuns.some(r => r.status === 'running') || _bellOrders.some(o => o.status === 'running')) && !_bellFast) bellTrack();

  // Fertig gewordene Läufe: Board nachladen, damit die Kachel ohne Zutun da ist.
  const warLaufend = new Set(vorher.filter(i => i.status === 'running').map(i => i.id));
  const fertig     = _bellItems.filter(i => warLaufend.has(i.id) && i.status === 'ok');
  const gescheitert = _bellItems.filter(i => warLaufend.has(i.id) && i.status === 'error');
  for (const i of fertig)      showToast(t('bell.done_toast', { title: i.title }), 'ok');
  for (const _ of gescheitert) showToast(t('bell.failed_toast'));
  if (fertig.length || runFertig.length) await loadAll();

  _bellBadge();
  if (!$('bell-menu').classList.contains('hidden')) _bellRender();
}

/* Zähler = abgeschlossene Läufe, die nach dem letzten Glockenklick entstanden sind.
   `running` zählt bewusst NICHT mit: sonst spränge das Abzeichen schon beim
   Schließen des Dialogs hoch, obwohl die Aufgabe noch gar nicht existiert — es
   soll melden, dass etwas fertig ist, nicht dass etwas begonnen wurde.
   Fehlläufe zählen mit: auch sie sind abgeschlossen und verlangen eine Reaktion;
   würden sie stumm bleiben, ginge der gerettete Rohtext leicht unter. */
function _bellBadge() {
  const seit = userSettings.aiBellSeen || '';
  // Planungsläufe zählen über ihr eigenes `seen`-Flag, nicht über aiBellSeen: ein
  // Lauf entsteht lange vor seiner Fertigstellung (der Zeitstempelvergleich würde
  // ihn verschlucken), und gelesen ist er erst, wenn die MASKE geöffnet wurde —
  // nicht schon beim Blick in die Glocke.
  const n = _bellItems.filter(i => i.status !== 'running' && (!seit || i.created_at > seit)).length
          + _bellRuns.filter(r => (r.status === 'ready' || r.status === 'error') && !r.seen).length
          + _bellOrders.filter(o => (o.status === 'ready' || o.status === 'error') && !o.seen).length
          + _bellAssignments.filter(a => !a.seen).length
          + _bellNotices.filter(x => !x.seen).length
          + budgetCases().length;   // Entscheidungen zählen, bis sie getroffen sind (reviews.js)
  const el = $('bell-badge');
  el.textContent = n > 99 ? '99+' : String(n);
  el.classList.toggle('hidden', n === 0);
  $('btn-bell').setAttribute('aria-label',
    n ? t('bell.badge_al', { n }) : t('tt.bell'));
}

/* Rollenschlüssel → Anzeigename, gleiche Auflösung wie der Board-Spaltenkopf
   (board.js): Mitarbeitername → Rollen-Label aus /api/config → Schlüssel. */
function _bellRolle(role) {
  if (!role) return t('bell.no_role');
  if (role === 'inbox') return tRole('inbox', config.roles?.inbox?.label ?? 'Eingang');
  return employees[role]?.name || tRole(role, config.roles?.[role]?.label || role);
}

/* Auto-Dispatch-Knopf zeigt eine laufende Planung an (Klick öffnet sie, bulk.js). */
function _bellDispatchBusy() {
  const btn = $('btn-auto-dispatch');
  if (!btn) return;
  const lauf = _bellRuns.find(r => r.status === 'running');
  btn.classList.toggle('is-busy', !!lauf);
  const tip = lauf ? t('tt.autodispatch_running', { done: lauf.analyzed || 0, total: lauf.total || 0 })
                   : t('tt.autodispatch');
  btn.dataset.tooltip = tip;
  btn.setAttribute('aria-label', tip);
}

/* Alter eines Eintrags grob in Worten — Planungen können liegen bleiben, und ob ein
   Vorschlag von eben oder von gestern ist, ändert, wie viel man ihm glaubt. */
function _bellAge(iso) {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (min < 1)    return t('bell.age_now');
  if (min < 60)   return t('bell.age_min', { n: min });
  if (min < 1440) return t('bell.age_h', { n: Math.round(min / 60) });
  return t('bell.age_d', { n: Math.round(min / 1440) });
}

function _bellRunHtml(r) {
  const id  = escJs(r.id);
  const act = ` role="menuitem" tabindex="0" data-on-click="bellOpenRun('${id}')"`
            + ` data-on-keydown="pressEnter(event, 'bellOpenRun', '${id}')"`;
  const x   = (label) => `<button type="button" class="bell-dismiss" title="${esc(label)}"`
            + ` aria-label="${esc(label)}" data-on-click="bellDismissRun(event, '${id}')">✕</button>`;
  const alter = _bellAge(r.created_at);
  if (r.status === 'running') {
    return `<div class="bell-item is-run-running"${act}><span class="spinner"></span>`
         + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.run_running'))}</span>`
         + `<span class="bell-item-sub">${esc(t('bell.run_progress', { done: r.analyzed || 0, total: r.total || 0 }))}</span></span></div>`;
  }
  if (r.status === 'error') {
    return `<div class="bell-item is-error"${act}>${icon('warning', 14)}`
         + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.run_error'))}</span>`
         + `<span class="bell-item-sub">${esc(alter)}</span></span>${x(t('bell.dismiss'))}</div>`;
  }
  if (r.status === 'ready') {
    const titel = r.assign ? t('bell.run_ready_assign', { n: r.total }) : t('bell.run_ready_fill', { n: r.total });
    const sub   = (r.assign ? t('bell.run_ready_sub') + ' · ' : '') + alter;
    return `<div class="bell-item is-run-ready${r.seen ? '' : ' is-new'}"${act}>${icon('rows', 14)}`
         + `<span class="bell-item-body"><span class="bell-item-title">${esc(titel)}</span>`
         + `<span class="bell-item-sub">${esc(sub)}</span></span>`
         + `${r.assign ? x(t('bell.run_discard')) : x(t('bell.dismiss'))}</div>`;
  }
  // done: Ergebnis als Nachweis, nicht mehr zu öffnen
  const res   = r.result || {};
  const titel = r.assign
    ? t('bell.run_done', { written: res.written ?? 0, parked: res.parked ?? 0 })
    : t('bell.run_ready_fill', { n: r.total });
  return `<div class="bell-item is-run-done">${icon('check', 14)}`
       + `<span class="bell-item-body"><span class="bell-item-title">${esc(titel)}</span>`
       + `<span class="bell-item-sub">${esc(alter)}</span></span>${x(t('bell.dismiss'))}</div>`;
}

/* „Auftrag einlesen": offen bis zur Übernahme; ✕ nur am Ergebnis (ein offener Import wird
   bewusst nur im Dialog verworfen — dort hängen die Dateien dran). */
function _bellOrderHtml(o) {
  const id = escJs(o.id), run = o.status === 'running' || o.status === 'writing', done = o.status === 'done';
  const act = done ? '' : ` role="menuitem" tabindex="0" data-on-click="bellOpenOrder('${id}')" data-on-keydown="pressEnter(event, 'bellOpenOrder', '${id}')"`;
  const sub = [o.customer, o.project, run && o.total ? t('ord.progress', { done: o.analyzed, total: o.total }) : _bellAge(o.updated_at)].filter(Boolean).join(' · ');
  return `<div class="bell-item ${run ? 'is-run-running' : done ? 'is-run-done' : o.status === 'error' ? 'is-error' : `is-run-ready${o.seen ? '' : ' is-new'}`}"${act}>`
       + (run ? '<span class="spinner"></span>' : icon(done ? 'check' : o.status === 'error' ? 'warning' : 'fileText', 14))
       + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.order_' + (run ? 'running' : o.status)))}</span>`
       + `<span class="bell-item-sub">${esc(sub)}</span></span>`
       + (done ? `<button type="button" class="bell-dismiss" title="${esc(t('bell.dismiss'))}" aria-label="${esc(t('bell.dismiss'))}" data-on-click="bellDismissOrder(event, '${id}')">✕</button>` : '') + '</div>';
}

function bellOpenOrder(id) { closeBell(); openOrderImport(null, id); }

async function bellDismissOrder(e, id) {
  e.stopPropagation();
  await api('DELETE', `/api/order-imports/${encodeURIComponent(id)}`);
  await loadBell();
  _bellRender();
}

function bellOpenRun(id) {
  closeBell();
  dpOpenRun(id);
}

/* ✕ an einem Lauf: bei offener Planung = verwerfen (Aufgaben bleiben im Eingang),
   sonst nur aus der Liste nehmen. Beides über dieselbe Route. */
async function bellDismissRun(e, id) {
  e.stopPropagation();
  await api('POST', `/api/tasks/auto-dispatch/runs/${encodeURIComponent(id)}/cancel`);
  await loadBell();
  _bellRender();
}

/* Dir zugewiesene Aufgabe — optisch (violettes Personen-Haken-Symbol, Fläche nur
   solange ungelesen) klar von den grauen „von dir per AI-Text erzeugt"-Zeilen
   unterschieden. `actor` ist ein Benutzername oder 'KI'/'MCP (...)'/
   'ERP-Schnittstelle'/'HubSpot' — ein Text reicht für alle Quellen. */
function _bellAssignHtml(a) {
  const id  = escJs(a.id);
  const act = ` role="menuitem" tabindex="0" data-on-click="bellOpenAssign('${id}')"`
            + ` data-on-keydown="pressEnter(event, 'bellOpenAssign', '${id}')"`;
  const sub = [a.customer || t('bell.no_customer'), t('bell.assign_by', { who: a.actor })].join(' · ');
  return `<div class="bell-item is-assign${a.seen ? '' : ' is-new'}"${act}>${icon('userCheck', 14)}`
       + `<span class="bell-item-body"><span class="bell-item-title">${esc(a.title || t('bell.untitled'))}</span>`
       + `<span class="bell-item-sub">${esc(sub)}</span></span>`
       + `<button type="button" class="bell-dismiss" title="${esc(t('bell.dismiss'))}"`
       + ` aria-label="${esc(t('bell.dismiss'))}" data-on-click="bellDismissAssign(event, '${id}')">✕</button></div>`;
}

async function bellOpenAssign(id) {
  const a = _bellAssignments.find(x => x.id === id);
  if (!a) return;
  closeBell();
  if (!tasks.some(x => x.id === a.task_id)) await loadAll();
  if (!tasks.some(x => x.id === a.task_id)) { showToast(t('bell.not_visible')); return; }
  openModal(a.task_id);
}

async function bellDismissAssign(e, id) {
  e.stopPropagation();
  await api('DELETE', `/api/task-assignments/${encodeURIComponent(id)}`);
  _bellAssignments = _bellAssignments.filter(x => x.id !== id);
  _bellRender();
  _bellBadge();
}

/* Sammelhinweise des AI-Agenten (Server: bell_notices). Eine Zeile je Art:
   manual   → Planer: „N Aufgaben warten auf manuelle Planung" (Klick: Eingang)
   assigned → Empfänger: „N neue Tickets" (Klick: Meine Aufgaben)
   error    → Admin + Planer: Lauf-/Datensatzfehler, Pause (Klick: Admin → AI Agent) */
function _bellBudgetSnap(n) {
  try { return JSON.parse(n.detail || '{}') || {}; } catch (_) { return {}; }
}

/* Go-Live-Hinweise: `golive` = geplanter Go-Live verschoben (an Owner + Beteiligte),
   `golive_risk` = Ampel auf Rot gesprungen (Wächter, an den Owner). detail = JSON. */
function _bellGoliveTitle(n) {
  const s = _bellBudgetSnap(n);
  const proj = [s.customer, s.project].filter(Boolean).join(' · ');
  if (n.kind === 'golive') {
    return t('bell.notice_golive', { project: proj, old: s.old ? fmtDate(s.old) : '—', new: fmtDate(s.new) });
  }
  return t('bell.notice_golive_risk', { project: proj, n: n.count || 0 });
}

/* `dep_free` = ein Vorgänger wurde erledigt, die Folgeaufgabe ist startbereit; `dep_moved` = die
   Frist ist mit dem Vorgänger nach hinten gerückt (detail = JSON). */
function _bellDepTitle(n) {
  const s = _bellBudgetSnap(n);
  if (n.kind === 'dep_moved') {
    return t('bell.notice_dep_moved', { title: s.title || t('bell.untitled'), date: s.due ? fmtDate(s.due) : '—' });
  }
  return t('bell.notice_dep_free', { title: s.title || t('bell.untitled'), pred: s.pred || '' });
}

/* `series` = Serie an das Projektende angepasst bzw. Kontingent reicht nicht (detail = JSON). */
function _bellSeriesTitle(n) {
  const s = _bellBudgetSnap(n), title = s.title || t('bell.untitled');
  if (s.type === 'quota') return t('bell.notice_series_quota', { title, date: s.reach ? fmtDate(s.reach) : '—' });
  return t('bell.notice_series_end', { title, date: fmtDate(s.new), old: fmtHours(s.old_hours), new: fmtHours(s.new_hours) })
    + (s.open > 0 ? ' ' + t('bell.notice_series_open', { h: fmtHours(s.open) }) : '');
}

function _bellBriefingTitle(n) {
  const s = _bellBudgetSnap(n);
  return t(s.failed ? 'bell.briefing_failed' : s.ai ? 'bell.briefing_ready' : 'bell.briefing_ready_raw');
}

/* Automatisches Briefing vier Wochen nicht geöffnet: Frage mit Ja/Nein direkt an der Meldung, ohne ✕ —
   sie bleibt, bis sie beantwortet oder ein Briefing geöffnet ist. */
function _bellBriefingAskHtml(n) {
  return `<div class="bell-item is-ask${n.seen ? '' : ' is-new'}" role="group" aria-label="${esc(t('bell.briefing_unused'))}">${icon('bot', 14)}`
       + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.briefing_unused'))}</span>`
       + `<span class="bell-item-sub">${esc(t('bell.briefing_unused_ask'))}</span>`
       + `<span class="bell-ask-btns"><button type="button" data-on-click="bellAnswerBriefing(event, true)">${esc(t('bell.yes'))}</button>`
       + `<button type="button" data-on-click="bellAnswerBriefing(event, false)">${esc(t('bell.no'))}</button></span></span></div>`;
}

async function bellAnswerBriefing(e, manual) {
  e.stopPropagation();
  const res = await api('POST', '/api/briefing/unused', { manual });
  if (!apiOk(res)) { showToast(apiErr(res)); return; }
  _bellNotices = _bellNotices.filter(x => x.kind !== 'briefing_unused');
  _bellRender();
  _bellBadge();
  showToast(t(manual ? 'bell.briefing_now_manual' : 'bell.briefing_stays_auto'), 'ok');
}

function _bellNoticeHtml(n) {
  if (n.kind === 'briefing_unused') return _bellBriefingAskHtml(n);
  const id = escJs(n.id);
  const snap = ['budget', 'comment', 'review_result'].includes(n.kind) ? _bellBudgetSnap(n) : {};
  const bp = { who: snap.who || '', title: snap.title || t('bell.untitled') };
  const titles = {
    manual:   t('bell.notice_manual', { n: n.count }),
    assigned: t('bell.notice_assigned', { n: n.count }),
    error:    t('bell.notice_error'),
    budget:   t(n.updated_at > n.created_at ? 'bell.notice_budget_again' : 'bell.notice_budget', bp),
    comment:  t('bell.notice_comment', { n: n.count, who: bp.who, title: bp.title }),
    review_result: t('bell.notice_review_' + (snap.outcome || 'ok'), { who: bp.who, title: bp.title, hours: snap.hours || '' }),
    golive:      n.kind === 'golive' ? _bellGoliveTitle(n) : '',
    golive_risk: n.kind === 'golive_risk' ? _bellGoliveTitle(n) : '',
    series: n.kind === 'series' ? _bellSeriesTitle(n) : '',
    dep_free: n.kind === 'dep_free' ? _bellDepTitle(n) : '',
    dep_moved: n.kind === 'dep_moved' ? _bellDepTitle(n) : '',
    briefing: n.kind === 'briefing' ? _bellBriefingTitle(n) : '',
    skill_req: n.kind === 'skill_req' ? t('bell.notice_skillreq', { who: _bellBudgetSnap(n).user || '?' }) : '',
    skill_req_done: n.kind === 'skill_req_done' ? t('bell.notice_skilldone_' + (_bellBudgetSnap(n).status || 'done')) : '',
  };
  const ico = n.kind === 'error' ? 'warning' : n.kind === 'briefing' ? 'bot' : n.kind === 'budget' ? 'clock' : n.kind === 'manual' ? 'pin' : n.kind === 'comment' ? 'message'
            : (n.kind === 'golive' || n.kind === 'golive_risk') ? 'flag' : n.kind === 'series' ? 'repeat' : (n.kind === 'dep_free' || n.kind === 'dep_moved') ? 'link' : (n.kind === 'skill_req' || n.kind === 'skill_req_done') ? 'userCheck' : 'userCheck';
  let sub = n.kind === 'error' ? (n.detail || '') : n.kind === 'comment' ? (snap.text || '') : _bellAge(n.updated_at || n.created_at);
  if (n.kind === 'skill_req' || n.kind === 'skill_req_done') { const sm = _bellBudgetSnap(n).summary; if (sm) sub = sm + ' · ' + sub; }
  if (n.kind === 'dep_moved') sub = t('bell.notice_dep_moved_why', { pred: _bellBudgetSnap(n).pred || '' }) + ' · ' + sub;
  if (n.kind === 'briefing') sub = t(_bellBudgetSnap(n).trigger === 'auto' ? 'briefing.how_auto' : 'briefing.how_manual') + ' · ' + sub;
  if (n.kind === 'golive') { const by = _bellBudgetSnap(n).by; if (by) sub = t('bell.assign_by', { who: by }) + ' · ' + sub; }
  return `<div class="bell-item is-notice is-notice-${esc(n.kind)}${n.seen ? '' : ' is-new'}" role="menuitem" tabindex="0"`
       + ` data-on-click="bellOpenNotice('${id}')" data-on-keydown="pressEnter(event, 'bellOpenNotice', '${id}')">${icon(ico, 14)}`
       + `<span class="bell-item-body"><span class="bell-item-title">${esc(titles[n.kind] || n.kind)}</span>`
       + `<span class="bell-item-sub">${esc(sub)}</span></span>`
       + `<button type="button" class="bell-dismiss" title="${esc(t('bell.dismiss'))}"`
       + ` aria-label="${esc(t('bell.dismiss'))}" data-on-click="bellDismissNotice(event, '${id}')">✕</button></div>`;
}

function bellOpenNotice(id) {
  const n = _bellNotices.find(x => x.id === id);
  if (!n) return;
  closeBell();
  if (n.kind === 'manual') {
    document.querySelector('.column[data-role="inbox"]')?.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
  } else if (n.kind === 'assigned') {
    if ($('mytasks-view')?.classList.contains('hidden')) toggleMyTasksView();
  } else if (n.kind === 'error' && currentUser.is_admin) {
    window.location = '/admin#agents';
  } else if (n.kind === 'briefing') {
    openBriefing(_bellBudgetSnap(n).id);
  } else if (n.kind === 'budget') {
    openBudgetNotice(id);
  } else if (n.kind === 'skill_req') {
    openSkillReq(n.task_id);
  } else if (n.kind === 'skill_req_done') {
    _usSec = 'skills'; openUserSettings(false);
  } else if (n.kind === 'dep_free' || n.kind === 'dep_moved' || n.kind === 'series') {
    if (n.task_id && tasks.some(x => x.id === n.task_id)) openModal(n.task_id);
  } else if (n.kind === 'golive' || n.kind === 'golive_risk') {
    const s = _bellBudgetSnap(n);
    // Öffnen = gelesen (wie bei den übrigen Hinweisen über mark-seen beim Glocke-Öffnen)
    if (s.customer) openProjectPlan(s.customer, s.project || '');
  } else if ((n.kind === 'comment' || n.kind === 'review_result') && n.task_id) {
    if (tasks.some(x => x.id === n.task_id)) openModal(n.task_id);
  }
}

/* Budget-Hinweis (Projekt-Owner): Soll/Ist, alle Zeiten, Begründungstext. */
let _budgetNoticeTask = '';

const _bnH = h => (Number(h) || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });

async function openBudgetNotice(id) {
  const res = await api('GET', `/api/bell-notices/${encodeURIComponent(id)}/budget`);
  if (!apiOk(res)) return;
  _budgetNoticeTask = res.task_exists ? res.task_id : '';
  const rows = (res.entries || []).map(e => `<tr><td>${esc(e.date)}</td><td>${esc(e.who)}${e.subtask ? ` <span class="bn-sub">(${esc(e.subtask)})</span>` : ''}</td>`
    + `<td class="num">${esc(_bnH(e.hours))}</td><td>${esc(e.activity)}</td>`
    + `<td>${esc(e.text)}${e.reason ? `<div class="bn-reason">${esc(e.reason)}</div>` : ''}</td></tr>`).join('');
  const reasons = (res.entries || []).filter(e => e.reason).map(e => e.reason);
  const reason = reasons[0] || (res.snapshot && res.snapshot.reason) || '';
  const sub = [res.customer, res.project, res.ticket].filter(Boolean).join(' · ');
  $('budget-notice-body').innerHTML =
    `<div class="bn-head"><b>${esc(res.title || t('bell.untitled'))}</b><div class="bn-sub">${esc(sub)}</div></div>`
    + `<div class="bn-sums"><div><span>${esc(t('bell.budget_target'))}</span><b>${esc(_bnH(res.budget))} h</b></div>`
    + `<div><span>${esc(t('bell.budget_actual'))}</span><b>${esc(_bnH(res.total))} h</b></div>`
    + `<div class="is-over"><span>${esc(t('bell.budget_over'))}</span><b>+${esc(_bnH(res.over_pct))} %</b></div></div>`
    + `<div class="bn-sub">${esc(t('bell.budget_reason'))}</div>`
    + `<div class="bn-reason">${esc(reason || t('bell.budget_no_reason'))}</div>`
    + (res.task_exists ? `<div class="bn-sub">${esc(t('bell.budget_entries'))}</div><div class="bn-table-wrap"><table class="bn-table"><thead><tr>`
      + `<th>${esc(t('bell.budget_col_date'))}</th><th>${esc(t('bell.budget_col_who'))}</th><th class="num">${esc(t('bell.budget_col_hours'))}</th>`
      + `<th>${esc(t('bell.budget_col_type'))}</th><th>${esc(t('bell.budget_col_text'))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
        + (res.hidden_hours ? `<div class="bn-sub">${esc(t('timejs.hidden_entries', { h: _bnH(res.hidden_hours) }))}</div>` : '')
      : `<div class="bn-sub">${esc(t('bell.budget_gone'))}</div>`);
  $('budget-notice-open').classList.toggle('hidden', !_budgetNoticeTask);
  $('budget-notice-backdrop').classList.remove('hidden');
}

function closeBudgetNotice() { $('budget-notice-backdrop').classList.add('hidden'); }

function budgetNoticeOpenTask() {
  const id = _budgetNoticeTask;
  closeBudgetNotice();
  if (id) openModal(id);
}

async function bellDismissNotice(e, id) {
  e.stopPropagation();
  await api('DELETE', `/api/bell-notices/${encodeURIComponent(id)}`);
  _bellNotices = _bellNotices.filter(x => x.id !== id);
  _bellRender();
  _bellBadge();
}

/* Offene Budgetfälle (reviews.js): je Fall eine Zeile, ab dem sechsten eine Sammelzeile. Ohne ✕ —
   der Eintrag verschwindet mit der Entscheidung, nicht durch Wegklicken. */
const _BELL_BUDGET_MAX = 5;
function _bellBudgetHtml() {
  const cases = budgetCases();
  const row = (key, title, sub) => `<div class="bell-item is-notice-budget" role="menuitem" tabindex="0"`
    + ` data-on-click="bellOpenBudget('${escJs(key)}')" data-on-keydown="pressEnter(event, 'bellOpenBudget', '${escJs(key)}')">${icon('clock', 14)}`
    + `<span class="bell-item-body"><span class="bell-item-title">${esc(title)}</span>`
    + `<span class="bell-item-sub">${esc(sub)}</span></span></div>`;
  const shown = cases.slice(0, _BELL_BUDGET_MAX);
  return shown.map(c => row(c.key,
    t(c.kind === 'clar' ? 'bell.budget_clarify' : 'bell.budget_review', { title: c.title || t('bell.untitled') }),
    [_clH(c.hours), c.customer, c.project].filter(Boolean).join(' · '))).join('')
    + (cases.length > shown.length
      ? row('', t('bell.budget_more', { n: cases.length - shown.length }), t('bell.budget_more_sub')) : '');
}

function bellOpenBudget(key) { closeBell(); openReviews(key || budgetCases()[_BELL_BUDGET_MAX]?.key); }

function _bellRender() {
  const box = $('bell-list');
  if (!_bellBriefing && !_bellItems.length && !_bellRuns.length && !_bellAssignments.length && !_bellNotices.length && !_bellOrders.length && !budgetCases().length) {
    box.innerHTML = `<div class="bell-empty">${esc(t('bell.empty'))}</div>`;
    return;
  }
  // Planungen zuerst (verlangen eine Entscheidung), dann Zuweisungen (sofort
  // relevant für die eigene Auslastung), zuletzt die eigenen Anlagen (reine
  // Bestätigung, am wenigsten dringend).
  box.innerHTML = _bellRuns.map(_bellRunHtml).join('')
    + _bellOrders.map(_bellOrderHtml).join('')
    + _bellBudgetHtml()
    + (_bellBriefing ? `<div class="bell-item is-running"><span class="spinner"></span><span class="bell-item-body">`
      + `<span class="bell-item-title">${esc(t('bell.briefing_running'))}</span></span></div>` : '')
    + _bellNotices.map(_bellNoticeHtml).join('')
    + _bellAssignments.map(_bellAssignHtml).join('')
    + _bellItems.map(i => {
    if (i.status === 'running') {
      return `<div class="bell-item is-running"><span class="spinner"></span>`
           + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.running'))}</span></span></div>`;
    }
    if (i.status === 'error') {
      // Rohtext gekürzt als Wiedererkennung — der volle Text landet im Dialog.
      const vorschau = (i.raw_text || '').replace(/\s+/g, ' ').slice(0, 70);
      return `<div class="bell-item is-error" role="menuitem" tabindex="0"`
           + ` data-on-click="bellOpen('${escJs(i.id)}')" data-on-keydown="pressEnter(event, 'bellOpen', '${escJs(i.id)}')">`
           + icon('warning', 14)
           + `<span class="bell-item-body"><span class="bell-item-title">${esc(t('bell.error'))}</span>`
           + `<span class="bell-item-sub">${esc(vorschau)}</span></span>`
           + `<button type="button" class="bell-dismiss" title="${esc(t('bell.dismiss'))}"`
           + ` aria-label="${esc(t('bell.dismiss'))}" data-on-click="bellDismiss(event, '${escJs(i.id)}')">✕</button></div>`;
    }
    // Erfolg: Titel, Kunde und Zuständigkeit — damit auf einen Blick klar ist,
    // ob die AI richtig verteilt hat, ohne die Aufgabe öffnen zu müssen.
    const teile = [i.customer || t('bell.no_customer'), _bellRolle(i.role)];
    return `<div class="bell-item" role="menuitem" tabindex="0"`
         + ` data-on-click="bellOpen('${escJs(i.id)}')" data-on-keydown="pressEnter(event, 'bellOpen', '${escJs(i.id)}')">`
         + icon('check', 14)
         + `<span class="bell-item-body"><span class="bell-item-title">${esc(i.title || t('bell.untitled'))}</span>`
         + `<span class="bell-item-sub">${esc(teile.join(' · '))}</span></span></div>`;
  }).join('');
}

function toggleBell(e) {
  e.stopPropagation();
  const menu = $('bell-menu');
  const auf  = menu.classList.toggle('hidden') === false;
  $('btn-bell').setAttribute('aria-expanded', auf ? 'true' : 'false');
  if (!auf) return;
  closeMenu();          // ☰ und Glocke nie gleichzeitig offen
  _bellRender();
  bellMarkSeen();
  loadReviews();
  loadBell();           // frischer Stand, während das Fenster offen ist
}

function closeBell() {
  $('bell-menu').classList.add('hidden');
  $('btn-bell').setAttribute('aria-expanded', 'false');
}

/* „gelesen" am Konto merken (nicht im localStorage) — sonst zählt die Glocke
   auf jedem Gerät wieder von vorn.

   Gespeichert wird das `created_at` des NEUESTEN Eintrags, nicht die Uhrzeit des
   Browsers: der Server schreibt `created_at` als lokale Zeit ohne Zonenangabe
   (`datetime.now().isoformat()`), `new Date().toISOString()` liefert dagegen UTC.
   Im Stringvergleich läge die Serverzeit damit immer „später" und das Abzeichen
   ginge nie aus. Der Marker stammt so aus derselben Quelle wie die Werte, gegen
   die er verglichen wird — Zeitzone und Uhrendrift spielen keine Rolle mehr.
   Was währenddessen neu hereinkommt, zählt korrekt wieder als ungelesen.

   Herangezogen wird nur das neueste ABGESCHLOSSENE Element: zeigte der Marker
   auf einen noch laufenden Eintrag, wäre dessen Fertigmeldung gleich mit
   abgehakt und das Abzeichen bliebe aus, obwohl die Aufgabe erst danach
   entsteht. */
function bellMarkSeen() {
  const fertig = _bellItems.filter(i => i.status !== 'running');
  if (fertig.length) {
    const neuester = fertig.reduce((a, b) => (b.created_at > a ? b.created_at : a), '');
    if (neuester && neuester !== userSettings.aiBellSeen) _saveUserSetting('aiBellSeen', neuester);
  }
  if (_bellAssignments.some(a => !a.seen)) {
    api('POST', '/api/task-assignments/mark-seen');
    _bellAssignments.forEach(a => { a.seen = true; });
  }
  if (_bellNotices.some(x => !x.seen)) {   // Glocke geöffnet = Agent-Hinweise gelesen
    api('POST', '/api/bell-notices/mark-seen');
    _bellNotices.forEach(x => { x.seen = true; });
  }
  _bellBadge();
}

async function bellOpen(id) {
  const eintrag = _bellItems.find(i => i.id === id);
  if (!eintrag || eintrag.status === 'running') return;
  closeBell();
  if (eintrag.status === 'error') {
    openModal(null, { intakeText: eintrag.raw_text || '' });
    return;
  }
  // openModal liest ausschließlich aus dem tasks-Global; ein GET /api/tasks/<id>
  // gibt es nicht. Fehlt die Aufgabe dort, erst nachladen — und wenn sie danach
  // immer noch fehlt (Sichtbarkeitsfilter), lieber sagen warum, als einen leeren
  // „Neue Aufgabe"-Dialog zu öffnen.
  if (!tasks.some(x => x.id === eintrag.task_id)) await loadAll();
  if (!tasks.some(x => x.id === eintrag.task_id)) { showToast(t('bell.not_visible')); return; }
  openModal(eintrag.task_id);
}

async function bellDismiss(e, id) {
  e.stopPropagation();
  await api('DELETE', `/api/ai-intakes/${encodeURIComponent(id)}`);
  await loadBell();
  _bellRender();
}

/* Schneller Takt nach dem Absenden: alle 3 s, höchstens 2 Minuten, und nur
   solange wirklich etwas läuft. Der Normalfall kostet damit nichts.
   Die ersten beiden Runden laufen immer — der eben abgeschickte Eintrag steht
   beim ersten Blick noch nicht zwingend im Serverstand. */
function bellTrack() {
  _bellUntil = Date.now() + 120000;
  _bellRunden = 0;
  loadBell();
  if (_bellFast) return;
  _bellFast = setInterval(async () => {
    if (document.hidden) return;
    // Eine Planung über viele Aufgaben dauert länger als zwei Minuten — solange sie
    // läuft, gilt der Deckel nicht.
    const planung = _bellBriefing || _bellRuns.some(r => r.status === 'running');
    if (Date.now() > _bellUntil && !planung) return _bellStop();
    await loadBell();
    _bellRunden++;
    if (_bellRunden >= 2 && !_bellItems.some(i => i.status === 'running')
        && !_bellBriefing && !_bellRuns.some(r => r.status === 'running')) _bellStop();
  }, 3000);
}

function _bellStop() {
  clearInterval(_bellFast);
  _bellFast = null;
}


/* Änderungsantrag zu Fähigkeiten (nur Admins): Vorher/Nachher, Bestätigen oder von Hand erledigen. */
let _skillReq = null;

async function openSkillReq(id) {
  const res = await api('GET', `/api/admin/skill-requests/${encodeURIComponent(id)}`);
  if (!apiOk(res)) { showToast(apiErr(res)); return; }
  _skillReq = res;
  const open = res.status === 'clear' || res.status === 'manual';
  const who = `${res.user || '?'}${res.employee_name ? ' (' + res.employee_name + ')' : ''}`;
  let h = `<div class="bn-head"><b>${esc(who)}</b></div>`;
  if (res.text) h += `<div class="bn-sub">${esc(t('bell.skillreq_wish'))}</div><div class="sr-box">${esc(res.text)}</div>`;
  if (res.summary) h += `<div class="bn-sub">${esc(t('bell.skillreq_change'))}</div><div class="sr-box">${esc(res.summary)}</div>`;
  if (res.comment) h += `<div class="bn-sub">${esc(t('bell.skillreq_comment'))}</div><div class="sr-box">${esc(res.comment)}</div>`;
  h += `<div class="bn-sub">${esc(t('bell.skillreq_before'))}</div><div class="sr-box">${esc(res.current || '—')}</div>`;
  if (res.can_apply) h += `<div class="bn-sub">${esc(t('bell.skillreq_after'))}</div><div class="sr-box">${esc(res.preview || '—')}</div>`;
  else if (open) h += `<div class="bn-sub">${esc(t('bell.skillreq_manual_hint'))}</div>`;
  if (!open) h += `<div class="bn-sub">${esc(t('settings.skills_st_' + res.status))}${res.decided_by ? ' · ' + esc(res.decided_by) : ''}</div>`;
  $('skillreq-body').innerHTML = h;
  $('skillreq-apply').classList.toggle('hidden', !(open && res.can_apply));
  $('skillreq-open').classList.toggle('hidden', !open || res.can_apply);
  $('skillreq-done').classList.toggle('hidden', !open || res.can_apply);
  $('skillreq-reject').classList.toggle('hidden', !open);
  $('skillreq-backdrop').classList.remove('hidden');
}

function closeSkillReq() { $('skillreq-backdrop').classList.add('hidden'); }

function skillReqOpenEmployee() { window.location = '/admin#employees'; }

async function decideSkillReq(action) {
  if (!_skillReq) return;
  const res = await api('POST', `/api/admin/skill-requests/${_skillReq.id}/decide`, { action });
  if (!apiOk(res)) {
    showToast(apiErr(res) || t('bell.skillreq_failed'));
    if (res && res.code === 'stale') openSkillReq(_skillReq.id);
    return;
  }
  closeSkillReq();
  showToast(t('bell.skillreq_decided_' + res.status), 'ok');
  if (res.status === 'applied') { const emps = await api('GET', '/api/employees'); if (apiOk(emps)) { employees = emps; buildBoard(); renderBoard(); } }
  if (typeof loadBell === 'function') loadBell();
}
