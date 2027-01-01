/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Befehlspalette (Strg/⌘+K) ─────────────────────────────────────────────
   Ein Eingabefeld für alles, was sonst Klicks kostet: Ansicht wechseln, ein
   Werkzeug oder Konto-Eintrag aufrufen, eine Aufgabe per Ticketnummer oder
   Titel öffnen. Die Einträge werden bei jedem Öffnen aus dem DOM gelesen
   (Ansichten-Umschalter, Werkzeug- und Konto-Menü, ＋): was dort per Recht
   ausgeblendet ist, fehlt automatisch auch hier — keine zweite Rechteliste.
   Ausgeführt wird über den echten Knopf (.click()), damit es genau einen Weg
   je Funktion gibt. Aufgaben kommen aus der geladenen Liste `tasks` und sind
   damit schon auf die Sichtbarkeit des Benutzers beschnitten. */

let _cmdkItems = [];   // aktuell angezeigte Treffer
let _cmdkSel = 0;      // markierter Treffer
let _cmdkAll = [];     // Einträge dieser Öffnung (ohne Aufgaben)

const _CMDK_TASK_MAX = 8;

/* Menüeinträge liegen im geschlossenen Menü (display:none). Das Menü wird für
   die Prüfung kurz eingeblendet: sichtbar heißt dann, der Eintrag ist nicht per
   Klasse oder Recht (body.no-… in style.css) ausgeblendet. */
function _cmdkMenuItems(menu) {
  const was = menu.classList.contains('hidden');
  if (was) menu.classList.remove('hidden');
  const items = [...menu.querySelectorAll('.menu-group, [role^="menuitem"]')]
    .filter(el => el.classList.contains('menu-group') || el.getClientRects().length);
  if (was) menu.classList.add('hidden');
  return items;
}

function _cmdkLabel(el) {
  return (el.querySelector('span:not(.check):not([aria-hidden="true"])')?.textContent
    || el.getAttribute('aria-label') || el.textContent || '').trim();
}

function _cmdkSvg(el) { return el.querySelector('svg')?.outerHTML || icon('search', 16); }

function _cmdkCollect() {
  _updateGroupMenu();   // Auswahl und Sichtbarkeit wie beim Öffnen des Menüs
  const out = [];
  document.querySelectorAll('.view-switch .view-btn').forEach(b => {
    if (!b.getClientRects().length) return;
    out.push({ group: t('cmdk.grp_views'), label: b.getAttribute('data-tooltip') || _cmdkLabel(b),
               svg: _cmdkSvg(b), run: () => b.click(), current: b.hasAttribute('aria-current') });
  });
  const plus = document.querySelector('header .btn-plus');
  if (plus && plus.getClientRects().length) {
    out.push({ group: t('cmdk.grp_actions'), label: t('tt.newtask'), svg: icon('plus', 16), run: () => plus.click() });
  }
  const auto = $('btn-auto-dispatch');
  if (auto && auto.getClientRects().length) {
    out.push({ group: t('cmdk.grp_actions'), label: auto.getAttribute('data-tooltip'), svg: _cmdkSvg(auto), run: () => auto.click() });
  }
  const scan = (menuId, groupOf) => {
    const menu = $(menuId);
    if (!menu) return;
    let group = '';
    _cmdkMenuItems(menu).forEach(el => {
      if (el.classList.contains('menu-group')) { group = el.textContent.trim(); return; }
      if (el.getAttribute('data-on-click')?.includes('openCmdk')) return;   // sich selbst nicht anbieten
      // Auswahl-Einträge („Nach Team“) sagen allein zu wenig: Titel des Blocks davor
      const sub = el.closest('.menu-sub')?.querySelector('.menu-sub-title')?.textContent.trim();
      out.push({ group: groupOf(group), label: (sub ? sub + ': ' : '') + _cmdkLabel(el),
                 svg: sub ? icon('users', 16) : _cmdkSvg(el), run: () => el.click(),
                 current: el.getAttribute('aria-checked') === 'true' });
    });
  };
  scan('main-menu', g => g || t('tt.menu'));
  scan('account-menu', () => t('cmdk.grp_account'));
  return out;
}

const _cmdkNorm = s => (s || '').toLocaleLowerCase(_locale()).normalize('NFD').replace(/[̀-ͯ]/g, '');

function _cmdkTasks(q) {
  if (q.length < 2 || typeof tasks === 'undefined') return [];
  const nq = _cmdkNorm(q);
  const digits = q.replace(/\D/g, '');
  const hits = [];
  for (const task of tasks) {
    const tid = task.ticket_id || '';
    const byDigits = digits.length >= 3 && tid.replace(/\D/g, '').includes(digits);
    const byText = _cmdkNorm(`${tid} ${task.title} ${task.customer || ''}`).includes(nq);
    if (!byDigits && !byText) continue;
    hits.push({
      group: t('cmdk.grp_tasks'), label: task.title || tid, svg: icon('ticket', 16),
      hint: [tid, task.customer].filter(Boolean).join(' · '),
      rank: _cmdkNorm(task.title).startsWith(nq) ? 0 : 1,
      run: () => openModal(task.id),
    });
    if (hits.length >= 40) break;
  }
  return hits.sort((a, b) => a.rank - b.rank).slice(0, _CMDK_TASK_MAX);
}

/* Hilfethemen (Themenverzeichnis des Hilfe-Assistenten, beim Öffnen vorgeladen): Enter öffnet den
   Abschnitt im Hilfe-Panel. Nur wenn helpbot.js geladen ist. */
const _CMDK_HELP_MAX = 6;
function _cmdkHelp(q) {
  if (q.length < 2 || typeof _hbTopics === 'undefined' || !Array.isArray(_hbTopics)) return [];
  const nq = _cmdkNorm(q);
  return _hbTopics
    .filter(tp => _cmdkNorm(tp.heading).includes(nq))
    .sort((a, b) => (_cmdkNorm(a.heading).startsWith(nq) ? 0 : 1) - (_cmdkNorm(b.heading).startsWith(nq) ? 0 : 1)
                    || (a.admin ? 1 : 0) - (b.admin ? 1 : 0))
    .slice(0, _CMDK_HELP_MAX)
    .map(tp => ({ group: t('cmdk.grp_help'), label: tp.heading, svg: icon('help', 16), hint: tp.doc_label,
                  run: () => { toggleHelpBot(true); _hbOpenSection(tp.doc, tp.anchor); } }));
}

function _cmdkRender() {
  const q = $('cmdk-q').value.trim();
  const nq = _cmdkNorm(q);
  const base = !q ? _cmdkAll : _cmdkAll
    .filter(x => _cmdkNorm(`${x.label} ${x.group}`).includes(nq))
    .sort((a, b) => (_cmdkNorm(a.label).startsWith(nq) ? 0 : 1) - (_cmdkNorm(b.label).startsWith(nq) ? 0 : 1));
  // Gruppen zusammenhalten, Reihenfolge der ersten Fundstelle
  const order = [];
  base.forEach(x => { if (!order.includes(x.group)) order.push(x.group); });
  _cmdkItems = order.flatMap(g => base.filter(x => x.group === g)).concat(_cmdkTasks(q)).concat(_cmdkHelp(q));
  _cmdkSel = Math.min(_cmdkSel, Math.max(0, _cmdkItems.length - 1));

  const list = $('cmdk-list');
  if (!_cmdkItems.length) {
    list.innerHTML = `<div class="cmdk-empty">${esc(t('cmdk.empty'))}</div>`;
    $('cmdk-q').removeAttribute('aria-activedescendant');
    return;
  }
  let group = '', html = '';
  _cmdkItems.forEach((x, i) => {
    if (x.group !== group) { group = x.group; html += `<div class="cmdk-group" role="presentation">${esc(group)}</div>`; }
    html += `<div class="cmdk-item" role="option" id="cmdk-o-${i}" data-i="${i}" aria-selected="${i === _cmdkSel}">`
      + `${x.svg}<span class="cmdk-label">${esc(x.label)}</span>`
      + (x.current ? `<span class="cmdk-hint">${esc(t('cmdk.current'))}</span>` : '')
      + (x.hint ? `<span class="cmdk-hint">${esc(x.hint)}</span>` : '')
      + `</div>`;
  });
  list.innerHTML = html;
  $('cmdk-q').setAttribute('aria-activedescendant', `cmdk-o-${_cmdkSel}`);
  $(`cmdk-o-${_cmdkSel}`)?.scrollIntoView({ block: 'nearest' });
}

function _cmdkMove(d) {
  if (!_cmdkItems.length) return;
  _cmdkSel = (_cmdkSel + d + _cmdkItems.length) % _cmdkItems.length;
  _cmdkRender();
}

function _cmdkRun(i) {
  const x = _cmdkItems[i];
  if (!x) return;
  closeCmdk();
  // Nach dem Schließen ausführen: a11y.js gibt den Fokus sonst erst nach dem
  // Öffnen eines Dialogs zurück und reißt ihn ihm wieder weg.
  setTimeout(x.run, 0);
}

function openCmdk() {
  // Nur über dem Board — ein offener Dialog hat Vorrang.
  const other = [...document.querySelectorAll('.modal-backdrop, #bulk-email-overlay, #email-overlay')]
    .some(el => el.id !== 'cmdk-backdrop' && !el.classList.contains('hidden'));
  if (other) return;
  closeMenu();
  if (typeof closeBell === 'function') closeBell();
  _cmdkAll = _cmdkCollect();
  if (typeof _hbLoadTopics === 'function') _hbLoadTopics().then(() => { if (!$('cmdk-backdrop').classList.contains('hidden')) _cmdkRender(); });
  _cmdkSel = 0;
  $('cmdk-q').value = '';
  $('cmdk-backdrop').classList.remove('hidden');
  _cmdkRender();
  $('cmdk-q').focus();
}

function closeCmdk() {
  $('cmdk-backdrop').classList.add('hidden');
}

/* Tastenkürzel-Anzeige passend zum System (⌘ auf Apple, sonst Strg). */
function _cmdkKbdLabel() {
  return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent) ? '⌘ K' : t('cmdk.kbd');
}

document.addEventListener('DOMContentLoaded', () => {
  const q = $('cmdk-q');
  if (!q) return;
  q.addEventListener('input', () => { _cmdkSel = 0; _cmdkRender(); });
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); _cmdkMove(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); _cmdkMove(-1); }
    else if (e.key === 'Enter') { e.preventDefault(); _cmdkRun(_cmdkSel); }
  });
  $('cmdk-list').addEventListener('click', e => {
    const it = e.target.closest('.cmdk-item');
    if (it) _cmdkRun(+it.dataset.i);
  });
  $('cmdk-list').addEventListener('mousemove', e => {
    const it = e.target.closest('.cmdk-item');
    if (!it || +it.dataset.i === _cmdkSel) return;
    $(`cmdk-o-${_cmdkSel}`)?.setAttribute('aria-selected', 'false');
    _cmdkSel = +it.dataset.i;
    it.setAttribute('aria-selected', 'true');
    q.setAttribute('aria-activedescendant', it.id);
  });
});

document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== 'k') return;
  if (typeof currentUser === 'undefined' || !currentUser.username) return;   // vor dem Start
  e.preventDefault();
  $('cmdk-backdrop').classList.contains('hidden') ? openCmdk() : closeCmdk();
});
