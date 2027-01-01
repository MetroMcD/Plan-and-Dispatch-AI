/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ══════════════════════════════════════════════════════════════════════════
   a11y — Tastatur- und Screenreader-Grundlagen des Boards

   Das Board war per Tastatur nicht bedienbar: die Kachel ist ein <div> mit
   Klick-Listener, die Kopfleisten-Knöpfe tragen ihren Namen nur in einem
   CSS-::after-Tooltip, und kein Dialog hielt den Fokus fest.

   Bewusst zentral und generisch statt an 15 Stellen von Hand: Dialoge werden
   im DOM gefunden und ausgezeichnet, das Öffnen/Schließen erkennt ein
   MutationObserver an der hidden-Klasse. Ein neuer Dialog bekommt Rolle,
   Beschriftung, Fokusfalle und Fokusrückgabe damit automatisch.
   ══════════════════════════════════════════════════════════════════════════ */

/* Alles, was Fokus annehmen kann — Reihenfolge = Tab-Reihenfolge im Dialog. */
const _FOCUSABLE = [
  'a[href]', 'button:not([disabled])', 'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])', 'textarea:not([disabled])', 'summary', '[tabindex]:not([tabindex="-1"])',
].join(',');

function _visible(el) {
  if (!el || el.classList.contains('hidden')) return false;
  // ACHTUNG: offsetParent ist bei position:fixed IMMER null — und genau das
  // sind alle Dialoge hier. Als Sichtbarkeitstest ist es damit unbrauchbar.
  // getClientRects() deckt beide Fälle ab (leer bei display:none, auch geerbt).
  return el.getClientRects().length > 0;
}

function _focusablesIn(root) {
  return [...root.querySelectorAll(_FOCUSABLE)]
    // checkVisibility: Felder in einem zugeklappten <details> haben Maße, sind aber nicht erreichbar
    .filter(el => (el.offsetWidth || el.offsetHeight || el.getClientRects().length) && el.checkVisibility?.() !== false);
}

/* Alle Dialogflächen der Seite — jeder Dialog trägt .modal-backdrop, damit
   ist die Erkennung rein generisch (kein manuelles Nachtragen neuer Dialoge). */
function _dialogRoots() {
  return [...document.querySelectorAll('.modal-backdrop')];
}

/* Der oberste offene Dialog: höchster z-index, bei Gleichstand der spätere
   im DOM. Relevant für gestapelte Fälle (Zeiterfassung über Aufgabendialog,
   Lizenztext über der Hilfe). */
function _topDialog() {
  let best = null, bestZ = -1, bestIdx = -1;
  _dialogRoots().forEach((el, i) => {
    if (!_visible(el)) return;
    const z = parseInt(getComputedStyle(el).zIndex, 10) || 0;
    if (z > bestZ || (z === bestZ && i > bestIdx)) { best = el; bestZ = z; bestIdx = i; }
  });
  return best;
}

/* Rolle, Modalität und Beschriftung an jeden Dialog — die Überschrift im Kopf
   ist die Beschriftung, sie bekommt bei Bedarf eine generierte id. */
let _dlgSeq = 0;
function _labelDialog(root) {
  // Die Fläche mit dem Rahmen ist der eigentliche Dialog; der Backdrop ist nur Hintergrund.
  const box = root.querySelector('.modal') || root;
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-modal', 'true');
  if (!box.getAttribute('aria-labelledby')) {
    const head = box.querySelector('.modal-header h1, .modal-header h2, .modal-header h3, h2, h3');
    if (head) {
      if (!head.id) head.id = `dlg-title-${++_dlgSeq}`;
      box.setAttribute('aria-labelledby', head.id);
    }
  }
  return box;
}

/* Fokus beim Öffnen hineinsetzen, beim Schließen zurückgeben. Ohne die
   Rückgabe landet der Fokus nach jedem Dialog wieder am Seitenanfang. */
const _returnFocus = new WeakMap();

function _dialogOpened(root) {
  const box = _labelDialog(root);
  _returnFocus.set(root, document.activeElement);
  // Ein Feld, das der Dialog selbst fokussiert (z.B. modal.js), hat Vorrang.
  setTimeout(() => {
    if (!_visible(root)) return;
    if (box.contains(document.activeElement) && document.activeElement !== document.body) return;
    const first = _focusablesIn(box).find(el => !el.classList.contains('modal-close'));
    (first || _focusablesIn(box)[0] || box).focus?.();
  }, 0);
}

function _dialogClosed(root) {
  const back = _returnFocus.get(root);
  _returnFocus.delete(root);
  if (back && document.contains(back) && back.getClientRects().length) back.focus();
}

/* ── Kacheln ───────────────────────────────────────────────────────────────
   Die Kachel wird ein benannter, fokussierbarer Bereich: Eingabe/Leertaste
   öffnet die Aufgabe, Strg+Pfeil verschiebt sie in die Nachbarspalte — das
   ist der Tastaturweg für das, was bisher nur Drag & Drop konnte.
   Die Kachel bekommt bewusst role="group" und nicht role="button": sie
   enthält Auswahlfelder, Textfelder und Knöpfe, und ein Knopf darf keine
   interaktiven Kinder haben. */
function a11yCard(card, task) {
  const parts = [t('a11y.card_label', { title: task.title || '' })];
  if (task.ticket_id) parts.push(t('a11y.card_ticket', { id: task.ticket_id }));
  if (task.customer)  parts.push(t('a11y.card_customer', { name: task.customer }));
  parts.push(tStatus(task.status), tPrio(task.priority));
  const emp = employees[task.role];
  parts.push(t('a11y.card_assignee', { name: emp?.name || tRole(task.role, config.roles[task.role]?.label || task.role) }));
  if (task.due_date) {
    const overdue = isOverdue(task.due_date) && task.status !== 'Erledigt';
    parts.push(t(overdue ? 'a11y.card_overdue' : 'a11y.card_due', { date: fmtDate(task.due_date) }));
  }

  card.tabIndex = 0;
  card.setAttribute('role', 'group');
  card.setAttribute('aria-label', parts.join(', '));
  card.setAttribute('aria-keyshortcuts', 'Enter Control+ArrowLeft Control+ArrowRight');

  card.addEventListener('keydown', e => {
    // Nur Tastendrücke auf der Kachel selbst — in Feldern und Knöpfen darauf
    // gilt weiterhin deren eigenes Verhalten.
    if (e.target !== card) return;
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
      e.preventDefault();
      openModal(task.id);
      return;
    }
    if ((e.ctrlKey || e.metaKey) && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      e.preventDefault();
      _moveCardByKeyboard(task, e.key === 'ArrowRight' ? 1 : -1);
    }
  });
}

/* Kachel per Tastatur in die Nachbarspalte verschieben — gleicher Server-Aufruf
   wie beim Ablegen per Maus, inklusive Fehlerbehandlung. */
async function _moveCardByKeyboard(task, dir) {
  const roles = _orderedRoles();
  const idx   = roles.indexOf(task.role);
  if (idx < 0) return;
  // Nächste SICHTBARE Spalte — zugeklappte Gruppen und per Team-Filter
  // ausgeblendete Spalten überspringen, sonst verschwände die Kachel samt Fokus.
  let j = idx + dir;
  while (j >= 0 && j < roles.length && !_roleColumnShown(roles[j])) j += dir;
  const next = roles[j];
  if (!next) return;

  const res = await api('PUT', `/api/tasks/${task.id}`, { role: next });
  if (!reportFail(res, 'err.not_saved', { what: t('fld.assignee') })) { flashCardError(task.id); return; }

  _focusTaskAfterRender = task.id;      // Fokus überlebt das Neuzeichnen
  await loadAll();
  const emp = employees[next];
  _announce(t('a11y.moved', { name: emp?.name || tRole(next, config.roles[next]?.label || next) }));
}

/* Nach renderBoard() den Fokus auf die zuletzt bewegte Kachel zurückholen. */
let _focusTaskAfterRender = null;
function a11yRestoreFocus() {
  if (!_focusTaskAfterRender) return;
  const card = document.querySelector(`.card[data-id="${CSS.escape(String(_focusTaskAfterRender))}"]`);
  _focusTaskAfterRender = null;
  card?.focus();
}

/* Kurze Ansage an Screenreader für Dinge ohne sichtbare Meldung. */
function _announce(text) {
  const el = $('a11y-live');
  if (!el) return;
  el.textContent = '';
  setTimeout(() => { el.textContent = text; }, 30);
}

/* ── Start ─────────────────────────────────────────────────────────────── */
function initA11y() {
  // Board und Spalten benennen, damit der Screenreader die Struktur ansagt.
  const board = $('board');
  if (board) {
    board.setAttribute('role', 'group');
    board.setAttribute('aria-label', t('a11y.board_label'));
  }

  _dialogRoots().forEach(root => {
    _labelDialog(root);
    // Öffnen/Schließen erkennen wir an der hidden-Klasse — die ~15 Öffner-
    // Funktionen müssen dafür nicht angefasst werden.
    let wasOpen = _visible(root);
    new MutationObserver(() => {
      const open = _visible(root);
      if (open === wasOpen) return;
      wasOpen = open;
      open ? _dialogOpened(root) : _dialogClosed(root);
    }).observe(root, { attributes: true, attributeFilter: ['class', 'style'] });
  });

  // Fokusfalle: Tab verlässt einen offenen Dialog nicht mehr.
  document.addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    // Der Hilfe-Assistent liegt neben/über dem Dialog und hat seinen eigenen Tab-Zyklus
    // (helpbot.js) — die Dialog-Falle darf ihn nicht aussperren.
    if (document.activeElement && document.activeElement.closest
        && document.activeElement.closest('#helpbot-panel, #helpbot-btn')) return;
    const root = _topDialog();
    if (!root) return;
    const box  = root.querySelector('.modal') || root;
    const list = _focusablesIn(box);
    if (!list.length) return;
    const first = list[0], last = list[list.length - 1];
    if (!box.contains(document.activeElement)) { e.preventDefault(); first.focus(); return; }
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }, true);
}
