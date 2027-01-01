/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* helpbot.js — kontextbezogener Hilfe-Assistent für Board und Admin-Bereich.
   Baut Schaltfläche und Panel selbst auf (nur <link helpbot.css> + <script> nötig), ermittelt
   den Bildschirm-Kontext als Anker-Key der Handbücher (<!-- help: key -->) und fragt
   POST /api/help/ask. Die Antwort kommt ausschließlich aus den Hilfedateien (helpkb.py);
   ohne AI zeigt das Panel die passenden Abschnitte. Die Keys unten prüft
   tools/check_help.py gegen die Handbücher. */

/* Offene Dialoge: Element-ID → Key. Reihenfolge = Vorrang (oberster Dialog zuerst).
   Gilt auch im Admin-Bereich (dort vor dem aktiven Reiter, z. B. Team-Rechte). */
const HELP_DIALOGS = [
  ['cmdk-backdrop', 'board.cmdk'],
  ['tr-backdrop', 'admin.team_rights'],
  ['pw-backdrop', 'board.settings'],
  ['task-history-backdrop', 'modal.history'],
  ['budget-notice-backdrop', 'review.overbooking'],
  ['review-backdrop', 'review.overbooking'],
  ['email-overlay', 'modal.email'],
  ['bulk-email-overlay', 'bulk.email'],
  ['calexp-overlay', 'modal.calendar'],
  ['help-backdrop', 'board.legend'],
  ['filter-backdrop', 'board.filter'],
  ['time-export-backdrop', 'time.export'],
  ['time-report-backdrop', 'time.report'],
  ['snooze-mail-backdrop', 'board.cards'],
  ['info-backdrop', 'board.menu'],
  ['legal-backdrop', 'board.menu'],
  ['terms-backdrop', 'board.login'],
  ['setup-lang-backdrop', 'board.login'],
  ['golive-backdrop', 'golive'],
  ['depcascade-backdrop', 'modal.deps'],
  ['abs-conflicts-backdrop', 'absence.conflicts'],
  ['calev-backdrop', 'view.mytasks.events'],
  ['absence-backdrop', 'absence.report'],
  ['time-backdrop', 'time.dialog'],
  ['import-backdrop', 'import'],
  ['orders-backdrop', 'orders'],
  ['stammdaten-backdrop', 'stammdaten'],
  ['archive-backdrop', 'archive'],
  ['briefing-backdrop', 'briefing'],
  ['auto-dispatch-backdrop', 'ai.dispatch'],
  ['dispatch-preview-backdrop', 'ai.dispatch.preview'],
  ['modal-backdrop', 'modal.task'],
  ['bell-menu', 'board.bell'],
];
/* Board-Sichten (nicht-modal). */
const HELP_VIEWS = [
  ['mytasks-view', 'view.mytasks'], ['workload-view', 'view.workload'],
  ['project-view', 'view.project'],
  ['birdview-view', 'view.birdview'],
];
/* Admin-Reiter (data-tab) → Key. */
const HELP_ADMIN_TABS = {
  users: 'admin.users', employees: 'admin.employees', org: 'admin.org', system: 'admin.system',
  absence: 'admin.absence', ai: 'admin.ai', aiskills: 'admin.aiskills', agents: 'admin.agents',
  milestones: 'admin.milestones', budget: 'admin.budget', projects: 'admin.projects',
  hubspot: 'admin.hubspot', report: 'admin.report',
  backup: 'admin.backup', db: 'admin.db',
};

function _hbVisible(id) {
  const el = document.getElementById(id);
  return !!el && !el.classList.contains('hidden') && el.style.display !== 'none';
}

/* Zuletzt fokussiertes Element AUSSERHALB des Panels: beim Fragen liegt der Fokus im Eingabefeld,
   der Kontext soll aber die Stelle sein, an der der Benutzer gerade gearbeitet hat (data-help). */
let _hbLastFocus = null;
document.addEventListener('focusin', e => {
  if (e.target && e.target.closest && !e.target.closest('#helpbot-panel, #helpbot-btn')) _hbLastFocus = e.target;
});

/* Aktueller Hilfe-Kontext: data-help an der zuletzt bearbeiteten Stelle > offener Dialog >
   Admin-Reiter > Sicht. */
function helpContext() {
  if (typeof window.HB_CONTEXT === 'function') return window.HB_CONTEXT();   // z. B. Handbuch-Seite
  const last = _hbLastFocus && _hbLastFocus.isConnected && _hbLastFocus.getClientRects().length
    ? _hbLastFocus : document.activeElement;
  const f = last && last.closest ? last.closest('[data-help]') : null;
  if (f) return f.dataset.help;
  for (const [id, key] of HELP_DIALOGS) if (_hbVisible(id)) return key;
  const tab = document.querySelector('.adm-nav .tab.active');
  if (tab) return HELP_ADMIN_TABS[tab.dataset.tab] || 'admin.users';
  for (const [id, key] of HELP_VIEWS) {
    if (!_hbVisible(id)) continue;
    // Projektseite: Hilfe je Reiter (project.js _pvHelpKey)
    return id === 'project-view' && typeof _pvHelpKey === 'function' ? _pvHelpKey() : key;
  }
  return 'board.header';
}

/* Beispielfragen je Kontext (Texte: i18n helpbot.ex.<key mit _>.1/.2, DE+EN) — für jede Ansicht, jeden
   Dialog und Admin-Reiter mit Hilfe-Anker. Neuer Kontext ⇒ zwei Fragen je Sprache (Skill hilfe). */
const HELP_EXAMPLES = ['board.header', 'modal.task', 'view.workload', 'view.project', 'admin.ai',
  'admin.agents', 'admin.backup', 'admin.hubspot', 'board.cmdk', 'admin.team_rights',
  'board.settings', 'board.settings.briefing', 'admin.users.briefing', 'review.overbooking', 'budget.clarification', 'modal.history', 'modal.email', 'bulk.email', 'modal.calendar',
  'board.legend', 'board.filter', 'time.export', 'board.cards', 'board.menu', 'board.login',
  'golive', 'modal.deps', 'modal.series', 'absence.conflicts', 'absence.report', 'time.dialog', 'import',
  'stammdaten', 'archive', 'briefing', 'ai.dispatch', 'ai.dispatch.preview', 'board.bell',
  'view.mytasks', 'view.sollist', 'view.birdview', 'admin.users', 'admin.employees', 'admin.org',
  'admin.system', 'admin.absence', 'admin.aiskills', 'admin.milestones', 'admin.budget', 'admin.projects', 'admin.report',
  'admin.db'];

let _hbBusy = false;
let _hbTitles = {};          // Key → Titel, je Sprache einmal geladen
let _hbTitlesLang = '';
let _hbHistory = [];         // letzte Austausche {q, a} für Rückfragen (nur im Speicher)
let _hbTopics = null;        // Themenverzeichnis, je Sprache einmal geladen
let _hbTopicsLang = '';
let _hbView = null;          // aktuelle Ansicht im Panel (Funktion, die sie zeichnet)
let _hbBack = [];            // vorige Ansichten für „Zurück" (höchstens _HB_BACK_MAX)
const _HB_BACK_MAX = 20;
const _hbSecCache = {};      // lang|doc|anchor|q → Abschnitt
let _hbAskedLang = '';       // Sprache/Kontext der letzten Frage — wechseln sie, beginnt alles neu
let _hbAskedCtx = '';
let _hbLastQ = '';           // letzte Frage (markiert den passenden Absatz beim Öffnen einer Quelle)
let _hbTopicsAdmin = true;   // Themenliste sortiert für Admins? (sonst Admin-Themen am Ende, mit Trenner)
const _HB_STATE = 'hb-state';
let _hbRestored = false;

/* Jede Ansicht trägt eine speicherbare Beschreibung (desc) — so übersteht der Panel-Zustand
   (Ansicht, Zurück-Stapel, Rückfrage-Verlauf, offen/zu, Größe) Neuladen und den Wechsel
   Board ↔ Admin im selben Tab (sessionStorage). */
function _hbMk(desc, fn) { fn.desc = desc; return fn; }
function _hbAnswerView(res, q) { return _hbMk({ t: 'answer', res, q }, () => _hbShow(res, q)); }
function _hbViewFor(d) {
  if (!d || !d.t) return null;
  if (d.t === 'answer') return _hbAnswerView(d.res, d.q);
  if (d.t === 'section') return _hbShowSection(d.doc, d.anchor, d.q);
  if (d.t === 'topics') return _hbShowTopics(d.filter || '');
  return null;
}

function _hbSave() {
  try {
    const panel = document.getElementById('helpbot-panel');
    sessionStorage.setItem(_HB_STATE, JSON.stringify({
      lang: _hbLang(),
      open: !!panel && !panel.classList.contains('hidden'),
      wide: document.body.classList.contains('hb-wide'),
      view: (_hbView && _hbView.desc) || null,
      back: _hbBack.map(v => (v && v.desc) || null).slice(-_HB_BACK_MAX),
      history: _hbHistory.slice(-2),
    }));
  } catch (e) { /* ohne Storage: wie bisher, nur ohne Gedächtnis */ }
}

/* Erst in der Sprache des Kontos wiederherstellen — die steht auf Board/Admin erst nach
   /api/me fest (setLang feuert dann 'pnd:lang'). */
function _hbTryRestore() {
  if (_hbRestored) return;
  let st = null;
  try { st = JSON.parse(sessionStorage.getItem(_HB_STATE) || "null"); } catch (e) { st = null; }
  if (!st) { _hbRestored = true; return; }
  if (st.lang !== _hbLang()) return;
  _hbRestored = true;
  _hbHistory = Array.isArray(st.history) ? st.history : [];
  _hbBack = (Array.isArray(st.back) ? st.back : []).map(d => _hbViewFor(d) || _hbEmptyState);
  _hbSetWide(!!st.wide, false);
  if (st.open) {
    toggleHelpBot(true, { focus: false });
    const v = _hbViewFor(st.view);
    if (v) _hbSet(v, { focus: false });
  }
}

function _hbManualUrl() { return '/help/?lang=' + _hbLang(); }

function _hbEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function _hbLang() { return (typeof LANG !== 'undefined' && LANG === 'de') ? 'de' : 'en'; }

/* Lesbarer Titel zum Kontext-Key (Überschrift aus dem Handbuch); bis er geladen ist: der Key. */
async function _hbLoadTitles() {
  const lang = _hbLang();
  if (_hbTitlesLang === lang) return;
  try {
    const r = await fetch('/api/help/context?lang=' + lang);
    if (r.ok) { _hbTitles = (await r.json()).titles || {}; _hbTitlesLang = lang; }
  } catch (e) { /* Titel sind nur Komfort */ }
}

function _hbCtxLabel(ctx) {
  if (!ctx || !_hbTitles[ctx]) return '';             // Handbuch-Seite oder Titel noch nicht geladen
  return t('helpbot.context', { ctx: _hbTitles[ctx] });
}

/* Kurze Ansage für Screenreader (eigenes aria-live-Element statt der ganzen Ausgabe). */
function _hbAnnounce(text) {
  const s = document.getElementById('helpbot-status');
  if (!s) return;
  s.textContent = '';
  setTimeout(() => { s.textContent = text; }, 30);
}

/* Kontextzeile „Ansicht: …" — ein Klick öffnet das Hilfethema dieser Ansicht. */
function _hbCtxRender(ctx) {
  const el = document.getElementById('helpbot-ctx');
  el.textContent = '';
  const label = _hbCtxLabel(ctx);
  if (!label) return;
  const b = _hbEl('button', 'helpbot-ctx-btn', label);
  b.type = 'button';
  b.title = t('helpbot.open_topic_title');
  b.addEventListener('click', () => _hbOpenContext(ctx));
  el.appendChild(b);
}

/* ── Ansichten im Panel: Antwort, Themenliste, Abschnitt ─────────────────────
   _hbGo merkt sich die vorige Ansicht für „Zurück"; eine neue Frage beginnt von vorn. */
async function _hbSet(view, opts = {}) {
  _hbView = view;
  await view();
  _hbSave();
  if (opts.focus === false) return;
  // Der angeklickte Knopf ist mit der alten Ansicht verschwunden → Fokus nicht verlieren
  // (sonst greift auch Esc im Panel nicht mehr).
  const panel = document.getElementById('helpbot-panel');
  if (!panel.contains(document.activeElement)) {
    const target = panel.querySelector('.helpbot-sec-title, .helpbot-back') || document.getElementById('helpbot-q');
    if (target) target.focus();
  }
}
function _hbGo(view) {
  _hbBack.push(_hbView || _hbEmptyState);
  if (_hbBack.length > _HB_BACK_MAX) _hbBack.shift();
  _hbSet(view);
}
function _hbGoBack() {
  const v = _hbBack.pop();
  if (v && v !== _hbEmptyState) _hbSet(v);
  else { _hbView = null; _hbEmptyState(); _hbSave(); document.getElementById('helpbot-q').focus(); }
}

/* Sprache oder Ansicht gewechselt: Rückfrage-Verlauf und Zurück-Stapel passen nicht mehr. */
function _hbResetIfMoved(ctx) {
  const lang = _hbLang();
  if ((_hbAskedLang && _hbAskedLang !== lang) || (_hbAskedCtx && _hbAskedCtx !== ctx)) {
    _hbHistory = [];
    _hbBack = [];
  }
  _hbAskedLang = lang;
  _hbAskedCtx = ctx;
}

function _hbOut() {
  const out = document.getElementById('helpbot-out');
  out.textContent = '';
  out.dataset.hint = '0';
  out.scrollTop = 0;
  if (_hbBack.length) {                               // haftende Leiste: „Zurück“ bleibt beim Scrollen sichtbar
    const bar = _hbEl('div', 'helpbot-backbar');
    const b = _hbEl('button', 'helpbot-back', t('helpbot.back'));
    b.type = 'button';
    b.addEventListener('click', _hbGoBack);
    bar.appendChild(b);
    out.appendChild(bar);
  }
  return out;
}

async function _hbJson(url) {
  try {
    const r = await fetch(url);
    if (r.status === 401) { window.location = '/login'; return null; }
    return r.ok ? await r.json() : null;
  } catch (e) { return null; }
}

async function _hbLoadTopics() {
  const lang = _hbLang();
  if (_hbTopics && _hbTopicsLang === lang) return _hbTopics;
  const d = await _hbJson('/api/help/topics?lang=' + lang);
  if (d && d.topics) { _hbTopics = d.topics; _hbTopicsLang = lang; _hbTopicsAdmin = d.is_admin !== false; }
  return _hbTopicsLang === lang ? _hbTopics : null;   // null = nicht ladbar (≠ keine Treffer)
}

/* Fehler mit Ausweg: Meldung, „Erneut versuchen“ und der Weg ins Handbuch. */
function _hbError(box, retry) {
  box.textContent = '';
  const p = _hbEl('p', 'helpbot-error', t('helpbot.error') + ' ');
  p.appendChild(_hbManualLink(t('helpbot.open_manual')));
  box.appendChild(p);
  if (retry) {
    const b = _hbEl('button', 'helpbot-back helpbot-error-btn', t('helpbot.retry'));
    b.type = 'button';
    b.addEventListener('click', retry);
    box.appendChild(b);
  }
  _hbAnnounce(t('helpbot.error'));
}

/* Ein Thema als Knopf; showDoc nennt das Handbuch dazu (Listen ohne Gruppenkopf). */
function _hbTopicBtn(tp, showDoc, q) {
  const b = _hbEl('button', 'helpbot-topic' + (tp.level === 3 && !showDoc ? ' is-sub' : ''));
  b.type = 'button';
  b.appendChild(_hbEl('span', '', tp.heading));
  const meta = [showDoc && tp.doc_label, tp.admin && t('helpbot.admin_tag')].filter(Boolean).join(' · ');
  if (meta) b.appendChild(_hbEl('small', '', meta));
  b.addEventListener('click', () => _hbOpenSection(tp.doc, tp.anchor, q));
  return b;
}

/* Pfeiltasten zwischen den Themen-Knöpfen einer Liste. */
function _hbArrowNav(list, from) {
  (from || list).addEventListener('keydown', e => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const btns = [...list.querySelectorAll('.helpbot-topic')];
    if (!btns.length) return;
    e.preventDefault();
    const i = btns.indexOf(document.activeElement);
    const next = i < 0 ? 0 : Math.max(0, Math.min(btns.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)));
    btns[next].focus();
  });
}

/* Themenliste: alle Hilfethemen, nach Handbuch gruppiert, mit Filter. */
function _hbShowTopics(filter = '') {
  const view = async () => {
    const out = _hbOut();
    out.appendChild(_hbEl('p', 'helpbot-q-echo', t('helpbot.topics_title')));
    const f = _hbEl('input', 'helpbot-filter');
    f.type = 'search'; f.value = filter; f.autocomplete = 'off';
    f.placeholder = t('helpbot.topics_filter'); f.setAttribute('aria-label', t('helpbot.topics_filter'));
    const list = _hbEl('div', 'helpbot-topics', t('helpbot.thinking'));
    out.append(f, list);
    const all = await _hbLoadTopics();
    if (!all) { _hbError(list, () => _hbSet(_hbShowTopics(f.value))); return; }
    const draw = () => {
      const q = f.value.trim().toLowerCase();
      list.textContent = '';
      let group = '', n = 0, adminHead = false;
      all.forEach(tp => {
        if (q && !(tp.heading + ' ' + tp.doc_label).toLowerCase().includes(q)) return;
        if (!_hbTopicsAdmin && tp.admin && !adminHead) {          // Nicht-Admins: Admin-Themen stehen am Ende
          adminHead = true;
          list.appendChild(_hbEl('div', 'helpbot-topic-super', t('helpbot.admin_group')));
        }
        if (tp.doc_label !== group) { group = tp.doc_label; list.appendChild(_hbEl('div', 'helpbot-topic-group', group)); }
        list.appendChild(_hbTopicBtn(tp));
        n++;
      });
      if (!n) list.appendChild(_hbEl('p', 'helpbot-note', t('helpbot.no_topics')));
      return n;
    };
    f.addEventListener('input', () => {
      _hbAnnounce(t('helpbot.topics_count', { n: draw() }));
      _hbView = _hbShowTopics(f.value);
    });
    f.addEventListener('keydown', e => {             // Esc leert erst das Feld, schließt erst danach
      if (e.key === 'Escape' && f.value) {
        e.preventDefault(); e.stopPropagation();
        f.value = ''; f.dispatchEvent(new Event('input'));
      }
    });
    _hbArrowNav(list);
    _hbArrowNav(list, f);
    _hbAnnounce(t('helpbot.topics_count', { n: draw() }));
    f.focus();
  };
  return _hbMk({ t: 'topics', filter }, view);
}

/* Interne Handbuch-Links im Abschnitt (vom Server als [Text](help:doc/anker)) → aufrufbar. */
function _hbXrefs(html) {
  return html.replace(/\[([^\]]+)\]\(help:([\w-]+)\/([^)\s"'<>]*)\)/g,
    (m, text, doc, anchor) => `<a href="#" class="helpbot-xref" data-doc="${doc}" data-anchor="${anchor}">${text}</a>`);
}

/* Abschnitt vollständig im Panel; „Im Handbuch öffnen ↗" springt an die Stelle der Online-Hilfe. */
function _hbShowSection(doc, anchor, q) {
  return _hbMk({ t: 'section', doc, anchor, q: q || '' }, async () => {
    const out = _hbOut();
    const box = _hbEl('div', 'helpbot-section', t('helpbot.thinking'));
    out.appendChild(box);
    const key = [_hbLang(), doc, anchor, q || ''].join('|');
    const s = _hbSecCache[key] || await _hbJson('/api/help/section?lang=' + _hbLang()
      + '&doc=' + encodeURIComponent(doc) + '&anchor=' + encodeURIComponent(anchor)
      + (q ? '&q=' + encodeURIComponent(q) : ''));
    if (!s) { _hbError(box, () => _hbSet(_hbShowSection(doc, anchor, q))); return; }
    _hbSecCache[key] = s;
    box.textContent = '';
    box.appendChild(_hbEl('div', 'helpbot-sec-doc', s.doc_label + (s.admin ? ' · ' + t('helpbot.admin_tag') : '')));
    const title = _hbEl('h3', 'helpbot-sec-title', s.heading);
    title.tabIndex = -1;
    box.appendChild(title);
    const body = _hbEl('div', 'helpbot-answer');
    body.innerHTML = _hbXrefs(mdRender(s.md));           // mdRender escapet vorab (md.js)
    body.addEventListener('click', e => {
      const a = e.target.closest('.helpbot-xref');
      if (!a) return;
      e.preventDefault();
      if (a.dataset.anchor) _hbOpenSection(a.dataset.doc, a.dataset.anchor);
      else _hbOpenDoc(a.dataset.doc);
    });
    box.appendChild(body);
    if (s.url) {
      const a = _hbEl('a', 'helpbot-manual', t('helpbot.open_in_manual'));
      a.href = s.url; a.target = '_blank'; a.rel = 'noopener';
      box.appendChild(a);
    }
    _hbAnnounce(s.heading);
    const hit = s.match && _hbFindBlock(body, s.match);
    if (hit) {
      hit.classList.add('helpbot-match');
      out.scrollTop = Math.max(0, hit.offsetTop - out.offsetTop - 40);
    }
  });
}

/* Absatz zum Treffer finden: kleinster Block (Listenpunkt, Tabellenzeile, Absatz), dessen Text
   den Anfang des passenden Absatzes enthält. */
function _hbFindBlock(root, probe) {
  const norm = x => x.replace(/[*_`]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
  const p = norm(probe).slice(0, 40);
  if (!p) return null;
  return [...root.querySelectorAll('li, tr, p')].find(el => norm(el.textContent).includes(p)) || null;
}

function _hbOpenSection(doc, anchor, q) { _hbGo(_hbShowSection(doc, anchor, q)); }

async function _hbOpenDoc(doc) {                          // Link auf ein ganzes Handbuch → erstes Thema
  const tp = ((await _hbLoadTopics()) || []).find(x => x.doc === doc);
  if (tp) _hbOpenSection(tp.doc, tp.anchor);
}

async function _hbOpenContext(ctx) {                      // erster Abschnitt mit diesem Key = der mit dem Anker
  const tp = ((await _hbLoadTopics()) || []).find(x => x.key === ctx);
  if (tp) _hbOpenSection(tp.doc, tp.anchor);
  else _hbGo(_hbShowTopics());
}

/* Leerer Zustand: Hinweis + (falls vorhanden) zwei Beispielfragen zum aktuellen Kontext. */
function _hbEmptyState() {
  const out = document.getElementById('helpbot-out');
  out.textContent = '';
  out.dataset.hint = '1';
  out.appendChild(_hbEl('p', 'helpbot-note', t('helpbot.hint')));
  const more = _hbEl('div', 'helpbot-sources');             // weitere Hilfen (Board: auch die Legende)
  if (typeof openHelp === 'function' && document.getElementById('help-backdrop')) {
    const lg = _hbEl('button', 'helpbot-src', t('menu.shortcuts'));
    lg.type = 'button';
    lg.addEventListener('click', () => { toggleHelpBot(false); openHelp(); });
    more.appendChild(lg);
  }
  more.appendChild(_hbManualLink(t('helpbot.open_manual') + ' ↗'));
  const ctx = helpContext();
  if (!HELP_EXAMPLES.includes(ctx)) { out.appendChild(more); return; }
  const k = ctx.replace(/\./g, '_');
  const box = _hbEl('div', 'helpbot-examples');
  [1, 2].forEach(n => {
    const b = _hbEl('button', 'helpbot-example', t(`helpbot.ex.${k}.${n}`));
    b.type = 'button';
    b.addEventListener('click', () => {
      document.getElementById('helpbot-q').value = b.textContent;
      askHelpBot();
    });
    box.appendChild(b);
  });
  out.append(box, more);
}

/* Sprache kann nach dem Aufbau wechseln (Benutzereinstellung lädt später) → beim Öffnen neu beschriften. */
function _hbRelabel() {
  const btn = document.getElementById('helpbot-btn');
  btn.title = t('helpbot.title'); btn.setAttribute('aria-label', t('helpbot.title'));
  const panel = document.getElementById('helpbot-panel');
  panel.setAttribute('aria-label', t('helpbot.title'));
  panel.querySelector('.helpbot-head strong').textContent = t('helpbot.title');
  panel.querySelector('.helpbot-close').setAttribute('aria-label', t('helpbot.close'));
  const tb = panel.querySelector('.helpbot-topics-btn');
  tb.textContent = t('helpbot.topics'); tb.title = t('helpbot.topics_title');
  _hbSetWide(document.body.classList.contains('hb-wide'), false);
  _hbRelabelDialogButtons();
  const q = document.getElementById('helpbot-q');
  q.placeholder = t('helpbot.placeholder'); q.setAttribute('aria-label', t('helpbot.placeholder'));
  document.getElementById('helpbot-send').textContent = t('helpbot.ask');
  const out = document.getElementById('helpbot-out');
  if (!out.firstChild || out.dataset.hint === '1') _hbEmptyState();   // Antworten bleiben beim Wiederöffnen stehen
}

function toggleHelpBot(force, opts = {}) {
  const panel = document.getElementById('helpbot-panel');
  const open = force !== undefined ? force : panel.classList.contains('hidden');
  panel.classList.toggle('hidden', !open);
  document.getElementById('helpbot-btn').setAttribute('aria-expanded', String(open));
  _hbPlace();
  if (open) {
    _hbRelabel();
    _hbCtxRender(helpContext());
    _hbLoadTitles().then(() => _hbCtxRender(helpContext()));
    if (opts.focus !== false) document.getElementById('helpbot-q').focus();
  }
  _hbSave();
}

/* ── Platz: neben dem Dialog statt darüber ───────────────────────────────────
   Ist ein Dialog offen, steht das Panel rechts in voller Höhe (body.hb-side) und der
   Dialog macht Platz (body.hb-side-push → Innenabstand rechts am Hintergrund). Unter
   1100 px reicht der Platz nicht: dann rechts über dem Dialogrand, ohne Verschieben. */
const _HB_DIALOGS_SEL = '.modal-backdrop, .vis-backdrop, #email-overlay, #bulk-email-overlay';
function _hbDialogOpen() {
  return [...document.querySelectorAll(_HB_DIALOGS_SEL)]
    .some(el => !el.classList.contains('hidden') && el.style.display !== 'none' && el.getClientRects().length);
}
function _hbPlace() {
  const panel = document.getElementById('helpbot-panel');
  if (!panel) return;
  const open = !panel.classList.contains('hidden');
  const side = open && _hbDialogOpen();
  document.body.classList.toggle('hb-side', side);
  document.body.classList.toggle('hb-side-push', side && window.innerWidth >= 1100);
  if (open) _hbCtxRender(helpContext());                // Kontext folgt Dialogen und Ansichten
}

/* „Größer lesen“: breiteres, höheres Panel für Abschnitte mit Tabellen (gemerkt). */
function _hbSetWide(on, save = true) {
  document.body.classList.toggle('hb-wide', on);
  const b = document.querySelector('.helpbot-wide-btn');
  if (b) {
    b.setAttribute('aria-pressed', String(on));
    b.title = t(on ? 'helpbot.narrow' : 'helpbot.wide');
    b.setAttribute('aria-label', b.title);
  }
  if (save) _hbSave();
}

/* Hilfe-Knopf im Kopf jedes Dialogs mit Hilfe-Anker (aus HELP_DIALOGS) — öffnet den Abschnitt
   dieses Dialogs. Kein Markup je Dialog: neue Dialoge bekommen ihn über ihren Eintrag oben. */
const _HB_ICON_HELP = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/></svg>';
function _hbDialogButtons() {
  for (const [id, key] of HELP_DIALOGS) {
    const root = document.getElementById(id);
    const head = root && root.querySelector('.modal-header, .vis-header');
    if (!head || head.querySelector('.modal-help')) continue;
    const b = _hbEl('button', 'modal-help');
    b.type = 'button';
    b.innerHTML = _HB_ICON_HELP;
    b.addEventListener('click', () => { toggleHelpBot(true); _hbOpenContext(key); });
    const close = head.querySelector('.modal-close, .vis-close');
    head.insertBefore(b, close || null);
  }
  _hbRelabelDialogButtons();
}
function _hbRelabelDialogButtons() {
  document.querySelectorAll('.modal-help').forEach(b => {
    b.title = t('helpbot.dialog_help'); b.setAttribute('aria-label', t('helpbot.dialog_help'));
  });
}

function _hbManualLink(text) {
  const a = _hbEl('a', 'helpbot-manual', text);
  a.href = _hbManualUrl(); a.target = '_blank'; a.rel = 'noopener';
  return a;
}

/* „Antwort als unklar melden": öffnet einen Mail-Entwurf an den Hersteller (geschwärzt, vom
   Server gebaut). Gesendet wird nur, was der Benutzer im eigenen Mail-Programm abschickt. */
function _hbReport(qid) {
  const box = _hbEl('div', 'helpbot-rate');
  const b = _hbEl('button', 'helpbot-rate-btn', t('helpbot.report'));
  b.type = 'button';
  b.addEventListener('click', () => {
    // Stufe 1: kurz erklären, was passiert; Stufe 2: Entwurf öffnen (kein confirm()-Fenster)
    box.textContent = '';
    box.classList.add('is-confirm');
    box.appendChild(_hbEl('p', 'helpbot-note', t('helpbot.report_confirm')));
    const go = _hbEl('button', 'helpbot-rate-btn', t('helpbot.report_open'));
    go.type = 'button';
    go.addEventListener('click', () => send(go));
    box.appendChild(go);
    go.focus();
  });
  const send = async go => {
    go.disabled = true;
    try {
      const r = await fetch('/api/help/report', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                  body: JSON.stringify({ qid }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.mailto) { box.textContent = d.error || t('helpbot.error'); return; }
      window.location.href = d.mailto;
      box.textContent = t('helpbot.report_done');
    } catch (e) { box.textContent = t('helpbot.error'); }
  };
  box.appendChild(b);
  return box;
}

function _hbShow(res, question) {
  const out = _hbOut();
  if (question) out.appendChild(_hbEl('p', 'helpbot-q-echo', question));
  if (res.mode === 'topics') {                         // „Welche Themen gibt es (zu …)?"
    const found = res.topics || [];
    out.appendChild(_hbEl('p', 'helpbot-note', found.length ? t('helpbot.topics_found') : t('helpbot.no_topics')));
    const list = _hbEl('div', 'helpbot-topics');
    found.forEach(tp => list.appendChild(_hbTopicBtn(tp, true)));
    _hbAnnounce(t('helpbot.topics_count', { n: found.length }));
    _hbArrowNav(list);
    const all = _hbEl('button', 'helpbot-example', t('helpbot.topics_title'));
    all.type = 'button';
    all.addEventListener('click', () => _hbGo(_hbShowTopics()));
    out.append(list, all);
    return;
  }
  if (res.limited) {
    const p = _hbEl('p', 'helpbot-limit', t('helpbot.limited') + ' ');
    p.appendChild(_hbManualLink(t('helpbot.open_manual')));
    out.appendChild(p);
  }
  if (res.guard_blocked) {                             // AI-Wächter: Suchtreffer statt AI-Antwort
    out.appendChild(_hbEl('p', 'helpbot-limit', t('ai.guard_blocked')));
  }
  if (res.mode === 'ai' && res.answer) {
    const a = _hbEl('div', 'helpbot-answer');
    a.innerHTML = mdRender(res.answer);           // mdRender escapet vorab (md.js)
    out.appendChild(a);
  } else {
    if (!res.limited) {
      out.appendChild(_hbEl('p', 'helpbot-note',
        res.sources && res.sources.length ? t('helpbot.no_ai') : t('helpbot.none')));
    }
    (res.hits || []).forEach(h => {                  // Treffer: Titel öffnet den ganzen Abschnitt
      const box = _hbEl('div', 'helpbot-hit');
      const b = _hbEl('button', 'helpbot-hit-title', h.heading + (h.admin ? ' · ' + t('helpbot.admin_tag') : ''));
      b.type = 'button';
      b.addEventListener('click', () => _hbOpenSection(h.doc, h.anchor, question));
      box.appendChild(b);
      box.appendChild(_hbEl('p', '', h.excerpt));
      out.appendChild(box);
    });
  }
  // Quellen: im Panel aufrufen (dort auch der Handbuch-Link). Im Suchmodus nur die, die nicht
  // schon als Treffer oben stehen — als „Weitere Treffer".
  const shown = new Set((res.hits || []).map(h => h.doc + '#' + h.anchor));
  const rest = (res.sources || []).filter(s => !shown.has(s.doc + '#' + s.anchor));
  if (rest.length) {
    const src = _hbEl('div', 'helpbot-sources');
    src.appendChild(_hbEl('span', '', t(res.mode === 'ai' ? 'helpbot.sources' : 'helpbot.more_hits')));
    rest.forEach(s => {
      const b = _hbEl('button', 'helpbot-src', s.heading + (s.admin ? ' (' + t('helpbot.admin_tag') + ')' : '')
        + (s.de_only ? ' (DE)' : ''));
      b.type = 'button';
      b.addEventListener('click', () => _hbOpenSection(s.doc, s.anchor, question));
      src.appendChild(b);
    });
    out.appendChild(src);
  }
  const nSrc = (res.sources || []).length;
  _hbAnnounce(res.mode === 'ai' && res.answer ? t('helpbot.answer_ready', { n: nSrc })
    : (res.hits || []).length ? t('helpbot.hits_ready', { first: res.hits[0].heading, n: res.hits.length })
    : t('helpbot.none'));
  if (res.qid && res.report_allowed) out.appendChild(_hbReport(res.qid));
  if (res.version) out.appendChild(_hbEl('p', 'helpbot-ver', t('helpbot.version', { v: res.version })));
}

async function askHelpBot(retryQuestion) {
  const q = document.getElementById('helpbot-q');
  const question = (typeof retryQuestion === 'string' ? retryQuestion : q.value).trim();
  if (!question || _hbBusy) return;
  _hbBusy = true;
  const out = document.getElementById('helpbot-out');
  const send = document.getElementById('helpbot-send');
  send.disabled = true;
  out.dataset.hint = '0';
  out.textContent = t('helpbot.thinking');
  out.setAttribute('aria-busy', 'true');
  _hbAnnounce(t('helpbot.thinking'));
  const context = helpContext();
  _hbCtxRender(context);
  _hbResetIfMoved(context);
  _hbLastQ = question;
  try {
    const r = await fetch('/api/help/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, context, lang: _hbLang(), history: _hbHistory }),
    });
    if (r.status === 401) { window.location = '/login'; return; }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) { out.textContent = data.error || t('helpbot.error'); _hbAnnounce(out.textContent); return; }
    _hbBack = [];                                    // neue Frage: „Zurück" beginnt hier
    _hbSet(_hbAnswerView(data, question));
    // Verlauf für Rückfragen — auch nach Suchantworten (dann mit den Treffer-Titeln als Antwort)
    const said = data.answer || (data.hits || data.topics || []).map(h => h.heading).join(' / ');
    if (data.mode !== 'topics' && said) _hbHistory = _hbHistory.concat([{ q: question, a: said }]).slice(-2);
    _hbSave();
    q.value = '';
    q.placeholder = t('helpbot.followup_ph');
  } catch (e) {
    _hbError(out, askHelpBot.bind(null, question));
  } finally {
    out.removeAttribute('aria-busy');
    _hbBusy = false;
    send.disabled = false;
  }
}

function initHelpBot() {
  if (document.getElementById('helpbot-btn')) return;
  const btn = _hbEl('button', 'helpbot-btn');
  // = ICONS.chat aus core.js (hier inline: helpbot.js läuft auch auf Seiten ohne core.js)
  btn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'
    + '<path d="M9.5 9a2.5 2.5 0 0 1 4.8.8c0 1.7-2.3 2.2-2.3 2.2"/><path d="M12 14h.01"/></svg>';
  btn.id = 'helpbot-btn'; btn.type = 'button';
  btn.setAttribute('aria-label', t('helpbot.title'));
  btn.setAttribute('aria-expanded', 'false');
  btn.setAttribute('aria-controls', 'helpbot-panel');
  btn.title = t('helpbot.title');
  btn.addEventListener('click', () => toggleHelpBot());

  const panel = _hbEl('section', 'helpbot-panel hidden');
  panel.id = 'helpbot-panel';
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', t('helpbot.title'));
  const head = _hbEl('div', 'helpbot-head');
  head.appendChild(_hbEl('strong', '', t('helpbot.title')));
  const topicsBtn = _hbEl('button', 'helpbot-topics-btn', t('helpbot.topics'));
  topicsBtn.type = 'button'; topicsBtn.title = t('helpbot.topics_title');
  topicsBtn.addEventListener('click', () => _hbGo(_hbShowTopics()));
  head.appendChild(topicsBtn);
  const wide = _hbEl('button', 'helpbot-wide-btn');
  wide.type = 'button';
  wide.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6"/><path d="M9 21H3v-6"/><path d="m21 3-7 7"/><path d="m3 21 7-7"/></svg>';
  wide.addEventListener('click', () => _hbSetWide(!document.body.classList.contains('hb-wide')));
  head.appendChild(wide);
  const close = _hbEl('button', 'helpbot-close', '×');
  close.type = 'button'; close.setAttribute('aria-label', t('helpbot.close'));
  close.addEventListener('click', () => { toggleHelpBot(false); btn.focus(); });
  head.appendChild(close);
  const ctx = _hbEl('div', 'helpbot-ctx'); ctx.id = 'helpbot-ctx';
  const form = _hbEl('form', 'helpbot-form');
  const q = _hbEl('input'); q.id = 'helpbot-q'; q.type = 'text'; q.maxLength = 1000;
  q.placeholder = t('helpbot.placeholder'); q.autocomplete = 'off';
  q.setAttribute('aria-label', t('helpbot.placeholder'));
  const send = _hbEl('button', 'helpbot-send', t('helpbot.ask')); send.id = 'helpbot-send'; send.type = 'submit';
  form.append(q, send);
  form.addEventListener('submit', e => { e.preventDefault(); askHelpBot(); });
  const out = _hbEl('div', 'helpbot-out'); out.id = 'helpbot-out';
  const status = _hbEl('div', 'helpbot-sr'); status.id = 'helpbot-status';   // Ansagen für Screenreader
  status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
  panel.append(head, ctx, form, out, status);
  panel.addEventListener('keydown', e => {
    // Esc schließt nur das Panel — nicht zusätzlich einen dahinter liegenden Dialog; der Fokus
    // geht dorthin zurück, wo gearbeitet wurde (z. B. ins Feld des Dialogs)
    if (e.key === 'Escape') {
      e.stopPropagation();
      toggleHelpBot(false);
      const back = _hbLastFocus && _hbLastFocus.isConnected && _hbLastFocus.getClientRects().length ? _hbLastFocus : btn;
      back.focus();
      return;
    }
    // Eigener Tab-Zyklus, solange ein Dialog offen ist (die Fokusfalle des Dialogs lässt das Panel aus)
    if (e.key === 'Tab' && _hbDialogOpen()) {
      const list = [...panel.querySelectorAll('button, input, a[href], [tabindex]:not([tabindex="-1"])')]
        .filter(el => !el.disabled && el.getClientRects().length);
      if (!list.length) return;
      const first = list[0], last = list[list.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.body.append(btn, panel);
  _hbEmptyState();
  _hbDialogButtons();
  // Dialoge auf/zu → Platz und Kontextzeile nachziehen (nur wenn das Panel offen ist)
  const watch = new MutationObserver(() => {
    if (!document.getElementById('helpbot-panel').classList.contains('hidden')) _hbPlace();
  });
  document.querySelectorAll(_HB_DIALOGS_SEL + ', ' + HELP_VIEWS.map(([id]) => '#' + id).join(', '))
    .forEach(el => watch.observe(el, { attributes: true, attributeFilter: ["class", "style"] }));
  window.addEventListener('resize', _hbPlace);
  window.addEventListener('hashchange', _hbPlace);
  document.addEventListener('pnd:lang', () => { _hbTryRestore(); _hbRelabelDialogButtons(); });
  _hbTryRestore();
}

/* Tastenwege: F1 öffnet die Hilfe zum aktuellen Kontext (auch aus Eingabefeldern heraus),
   „?“ außerhalb von Eingabefeldern und Menüs öffnet bzw. schließt das Panel. */
document.addEventListener('keydown', e => {
  if (e.key === 'F1' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    const ctx = helpContext();
    toggleHelpBot(true);
    if (ctx) _hbOpenContext(ctx);
    return;
  }
  if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
  const a = document.activeElement;
  if (a && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) return;
  if (document.querySelector('[role="menu"]:not(.hidden)')) return;
  if (!document.getElementById('helpbot-panel')) return;
  e.preventDefault();
  toggleHelpBot();
});

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initHelpBot);
else initHelpBot();
