/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Stats ───────────────────────────────────────────────────────────────── */
/* Keine Statusleiste mehr — die Zahlen (offen/zurückgestellt) stehen direkt
   im Spaltenkopf. /api/stats wird weiter geladen: als Baseline für den
   „Board aktualisieren"-Hinweis (Polling in main.js). */
async function loadStats() {
  const stats = await api('GET', '/api/stats');
  lastStats      = stats;
  _lastStatsJson = JSON.stringify(stats);   // Baseline für den Änderungs-Hinweis
}

/* ── Board ───────────────────────────────────────────────────────────────── */
function _allRoles() {
  const roles = [...Object.keys(config.roles)];
  for (const role of Object.keys(employees)) {
    if (!roles.includes(role)) roles.push(role);
  }
  return roles;
}

/* ── Spalten-Layout (Breite + Reihenfolge, am Benutzerkonto gespeichert) ─── */
let _colDragKey = null;   // Unit-Key der gerade gezogenen Spalte
let _grpDragKey = null;   // Gruppen-Key der gerade gezogenen Gruppe ('' = ohne Team/Standort)
let _grpBarObserver = null;

function _loadColWidths() { try { return JSON.parse(userSettings.colWidths || '{}') || {}; } catch { return {}; } }
function _saveColWidth(key, px) {
  const w = _loadColWidths();
  w[key] = px;
  _saveUserSetting('colWidths', JSON.stringify(w));
}
function _clearColWidth(key) {
  const w = _loadColWidths();
  delete w[key];
  _saveUserSetting('colWidths', JSON.stringify(w));
}

/* Eine "Unit" ist ein verschiebbares Board-Element: eine Einzelspalte oder der
   Finance/Support-Stapel (Key 'stack'). Inbox ist keine Unit — sie steht fix links. */
function _loadOrder(key) {
  let saved = [];
  try { saved = JSON.parse(userSettings[key] || '[]') || []; } catch { /* ignore */ }
  if (!Array.isArray(saved)) return [];
  // Migration: früher waren finance+support als Stapel-Unit 'stack' gespeichert
  if (saved.includes('stack')) saved = saved.flatMap(k => k === 'stack' ? ['finance', 'support'] : [k]);
  return saved;
}

function _colUnits() {
  const units = [];
  for (const role of _allRoles()) {
    if (role === 'inbox') continue;
    if (_STACKED_ROLES.includes(role)) {
      let s = units.find(u => u.key === 'stack');
      if (!s) { s = { key: 'stack', roles: [] }; units.push(s); }
      s.roles.push(role);
    } else {
      units.push({ key: role, roles: [role] });
    }
  }
  // Zwei getrennte Reihenfolgen: colOrder = das eigene Layout OHNE Gruppierung,
  // colOrderGrouped = die Reihenfolge innerhalb der Gruppen. So stellt das
  // Ausschalten der Gruppierung exakt die selbst eingerichtete Anordnung wieder her.
  const dim = _groupDim();
  let saved = dim ? _loadOrder('colOrderGrouped') : [];
  if (!saved.length) saved = _loadOrder('colOrder');
  const pos = k => { const i = saved.indexOf(k); return i === -1 ? saved.length + units.findIndex(u => u.key === k) : i; };
  units.sort((a, b) => pos(a.key) - pos(b.key));
  // Gruppierung: Spalten einer Gruppe stehen zusammen. Die Gruppen folgen der
  // Position ihrer ersten Spalte, innerhalb der Gruppe bleibt die gemerkte
  // Reihenfolge (Array.sort ist stabil).
  if (dim) {
    const rank = {};
    units.forEach((u, i) => { const g = _groupKeyOf(u.roles[0], dim); if (!(g in rank)) rank[g] = i; });
    units.sort((a, b) => rank[_groupKeyOf(a.roles[0], dim)] - rank[_groupKeyOf(b.roles[0], dim)]);
  }
  return units;
}

/* ── Spaltengruppen (Team / Standort, einklappbar) ─────────────────────────
   Sieht jemand Mitarbeiter aus mehr als einem Team bzw. Standort, stehen die
   Spalten gruppenweise unter einer Leiste, die sich wie eine Excel-Gruppierung
   auf- und zuklappen lässt. Die Leiste trägt die Summen der Gruppe — dieselben
   Werte wie die Spaltenköpfe (Stunden ungefiltert, Anzahl gefiltert). */
function _groupCount(dim) {
  const f = dim === 'location' ? 'location_id' : 'team_id';
  return new Set(_allRoles().filter(r => r !== 'inbox').map(r => employees[r]?.[f] || '')).size;
}

// Aktive Dimension. boardGroupBy: 'off' = keine Gruppierung; 'team'/'location' =
// genau diese Dimension (auch wenn sie nur eine Gruppe ergibt — dann bleibt die
// Leiste aus, s. board-single-group). Nicht gesetzt (bisherige Konten): wie bisher
// automatisch die Dimension mit mehreren Gruppen, Team vor Standort.
function _groupDim() {
  const pref = userSettings.boardGroupBy;
  if (pref === 'off') return null;
  if (pref === 'team' || pref === 'location') return pref;
  if (_groupCount('team') > 1)     return 'team';
  if (_groupCount('location') > 1) return 'location';
  return null;
}

function _groupKeyOf(role, dim) {
  return employees[role]?.[dim === 'location' ? 'location_id' : 'team_id'] || '';
}

function _groupEntity(key, dim) {
  return ((dim === 'location' ? locations : teams) || []).find(x => x.id === key) || null;
}

function _groupLabel(key, dim) {
  return _groupEntity(key, dim)?.name
    || t(dim === 'location' ? 'board.group_no_location' : 'board.group_no_team');
}

function _loadGroupCollapsed() {
  try {
    const v = JSON.parse(userSettings.boardGroupCollapsed || '{}') || {};
    return { team: Array.isArray(v.team) ? v.team : [], location: Array.isArray(v.location) ? v.location : [] };
  } catch { return { team: [], location: [] }; }
}

// Klasse + aria setzen und in `all` eintragen — gespeichert wird beim Aufrufer,
// damit „alle zuklappen" nur EINEN Speichervorgang auslöst.
function _applyGroupCollapsed(grpEl, collapsed, all) {
  const dim = grpEl.dataset.groupDim, key = grpEl.dataset.groupKey;
  grpEl.classList.toggle('collapsed', collapsed);
  grpEl.querySelector('.col-group-bar')?.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  all[dim] = all[dim].filter(k => k !== key);
  if (collapsed) all[dim].push(key);
}

function _setGroupCollapsed(grpEl, collapsed) {
  const all = _loadGroupCollapsed();
  _applyGroupCollapsed(grpEl, collapsed, all);
  _saveUserSetting('boardGroupCollapsed', JSON.stringify(all));
  _refreshGroupMenu();
}

function _setAllGroupsCollapsed(collapsed) {
  const all = _loadGroupCollapsed();
  document.querySelectorAll('#board .col-group:not(.hidden)').forEach(g => _applyGroupCollapsed(g, collapsed, all));
  _saveUserSetting('boardGroupCollapsed', JSON.stringify(all));
  _refreshGroupMenu();
}

// Schaltflächen „Alle einklappen/ausklappen" über dem Eingang: gesperrt, wenn es
// nichts zu tun gibt. (Die Gruppierung selbst wählt man unter ☰ → Darstellung.)
function _refreshGroupMenu() {
  const groups = [...document.querySelectorAll('#board .col-group:not(.hidden)')];
  const open   = groups.filter(g => !g.classList.contains('collapsed')).length;
  const col = $('grp-collapse-all'), exp = $('grp-expand-all');
  if (col) col.disabled = open === 0;
  if (exp) exp.disabled = open === groups.length;
}

// Streifen über dem Eingang bei aktiver Gruppierung: ersetzt den früheren
// margin-top-Versatz und trägt die beiden Sammel-Schaltflächen.
function _makeGroupActions() {
  const bar = document.createElement('div');
  bar.className = 'grp-actions';
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', t('board.groups_all'));
  bar.innerHTML =
    `<button type="button" class="grp-act" id="grp-collapse-all" data-on-click="_setAllGroupsCollapsed(true)">` +
      `<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="15 6 9 12 15 18"/></svg>` +
      `<span>${esc(t('board.groups_collapse_all'))}</span></button>` +
    `<button type="button" class="grp-act" id="grp-expand-all" data-on-click="_setAllGroupsCollapsed(false)">` +
      `<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>` +
      `<span>${esc(t('board.groups_expand_all'))}</span></button>`;
  return bar;
}

/* Ist die Spalte einer Rolle gerade sichtbar (nicht per Team-Filter versteckt,
   nicht in einer zugeklappten Gruppe)? Für das Tastatur-Verschieben (a11y.js). */
function _roleColumnShown(role) {
  const col = document.querySelector(`#board .column[data-role="${CSS.escape(role)}"]`);
  if (!col || col.classList.contains('hidden')) return false;
  if ($('board').classList.contains('board-single-group')) return true;
  return !col.closest('.col-group.collapsed');
}

/* Gruppenfolge speichern. Kein eigener Schlüssel: _colUnits() leitet die Folge
   der Gruppen aus der ersten Spalte je Gruppe ab — also colOrderGrouped
   gruppenweise neu schreiben (innerhalb der Gruppe bleibt die Reihenfolge).
   colOrder (eigenes Layout ohne Gruppierung) bleibt unberührt. */
function _saveGroupOrder(groupKeys) {
  const groups = [...document.querySelectorAll('#board .col-group')];
  const order = [];
  for (const k of groupKeys) {
    groups.find(g => g.dataset.groupKey === k)
      ?.querySelectorAll('[data-unit-key]').forEach(u => order.push(u.dataset.unitKey));
  }
  _saveUserSetting('colOrderGrouped', JSON.stringify(order));
  buildBoard();
  loadStats();
  renderBoard();
}

// Alt+←/→ auf der Leiste: Gruppe tauscht mit der nächsten SICHTBAREN Gruppe
function _moveGroupByKeyboard(key, dir) {
  const groups = [...document.querySelectorAll('#board .col-group')];
  const keys = groups.map(g => g.dataset.groupKey);
  const i = keys.indexOf(key);
  let j = i + dir;
  while (j >= 0 && j < groups.length && groups[j].classList.contains('hidden')) j += dir;
  if (i < 0 || j < 0 || j >= groups.length) return;
  keys.splice(i, 1);
  keys.splice(j, 0, key);
  _saveGroupOrder(keys);
  [...document.querySelectorAll('#board .col-group')]
    .find(g => g.dataset.groupKey === key)?.querySelector('.col-group-bar')?.focus();
}

function _makeGroupEl(key, dim) {
  const ent   = _groupEntity(key, dim);
  const label = _groupLabel(key, dim);
  const collapsed = _loadGroupCollapsed()[dim].includes(key);
  const grp = document.createElement('div');
  grp.className = 'col-group' + (collapsed ? ' collapsed' : '');
  grp.dataset.groupKey = key;
  grp.dataset.groupDim = dim;
  grp.setAttribute('role', 'group');
  grp.setAttribute('aria-label', label);
  grp.innerHTML = `
    <button type="button" class="col-group-bar" aria-expanded="${collapsed ? 'false' : 'true'}">
      <span class="grp-caret">${icon('chevron', 14)}</span>
      ${ent?.logo ? `<img class="col-team-logo" src="${ent.logo}" alt="">` : ''}
      <span class="grp-name">${esc(label)}</span>
      <span class="grp-over-dot hidden" role="img"></span>
      <span class="grp-count"></span>
      <span class="col-cap grp-hours"></span>
      <span class="col-cap grp-pct"></span>
    </button>
    <div class="col-group-cols"></div>`;
  const bar = grp.querySelector('.col-group-bar');
  bar.title = t('board.group_toggle', { name: label });
  // Gruppe als Ganzes verschieben: Leiste ziehen oder Alt+←/→ (s. _setupColumnReorder)
  bar.draggable = true;
  bar.setAttribute('aria-keyshortcuts', 'Alt+ArrowLeft Alt+ArrowRight');
  bar.addEventListener('dragstart', e => {
    _grpDragKey = key;
    grp.classList.add('col-dragging');
    e.dataTransfer.effectAllowed = 'move';
  });
  bar.addEventListener('dragend', () => {
    _grpDragKey = null;
    grp.classList.remove('col-dragging');
    document.querySelectorAll('.col-insert-before, .col-insert-after')
      .forEach(el => el.classList.remove('col-insert-before', 'col-insert-after'));
  });
  bar.addEventListener('keydown', e => {
    if (!e.altKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    e.preventDefault();
    _moveGroupByKeyboard(key, e.key === 'ArrowRight' ? 1 : -1);
  });
  bar.addEventListener('click', e => {
    const collapse = !grp.classList.contains('collapsed');
    if (e.shiftKey) _setAllGroupsCollapsed(collapse);    // Umschalt+Klick: alle Gruppen
    else _setGroupCollapsed(grp, collapse);
  });
  // Karte über ein zugeklapptes Register halten → Gruppe klappt auf, damit die
  // Spalten darin als Ablageziel erreichbar sind.
  let timer = 0;
  const cancel = () => { clearTimeout(timer); timer = 0; };
  bar.addEventListener('dragover', () => {
    if (!dragId || _colDragKey || timer || !grp.classList.contains('collapsed')) return;
    timer = setTimeout(() => { timer = 0; _setGroupCollapsed(grp, false); }, 700);
  });
  bar.addEventListener('dragleave', cancel);
  bar.addEventListener('drop', cancel);
  return grp;
}

/* Leisten füllen — nach jeder Neuzeichnung. Gezählt werden nur die sichtbaren
   Spalten der Gruppe (Team-Filter). Überbucht-Punkt: dieselbe Regel wie die rote
   Pille im Spaltenkopf (_renderColMeta), für mindestens eine Person. */
function _renderGroupBars(openByRole, cap, hitsByRole = {}, narrowed = false) {
  const board  = $('board');
  const groups = [...board.querySelectorAll('.col-group')];
  let shown = 0;
  for (const grp of groups) {
    const roles = [...grp.querySelectorAll('.column:not(.hidden)')].map(c => c.dataset.role);
    grp.classList.toggle('hidden', roles.length === 0);
    if (!roles.length) continue;
    shown++;
    let open = 0, hits = 0, used = 0, total = 0, anyOver = false;
    for (const r of roles) {
      const c = cap.cap[r] || 0, l = cap.load[r] || 0;
      open += openByRole[r] || 0;
      hits += hitsByRole[r] || 0;
      used += l; total += c;
      if (c > 0 && l - c > 0.01) anyOver = true;
    }
    // Suche/Kunden-/Projektfilter aktiv: die Leiste nennt die Treffer — sonst blieben
    // sie in einer zugeklappten Gruppe unbemerkt (Akzentkante am Register, style.css).
    grp.querySelector('.grp-count').textContent = narrowed
      ? t('board.group_hits', { n: hits }) : t('board.col_open', { n: open });
    grp.classList.toggle('grp-hits', narrowed && hits > 0);
    const dot = grp.querySelector('.grp-over-dot');
    dot.classList.toggle('hidden', !anyOver);
    if (anyOver) { dot.title = t('board.group_over_tip'); dot.setAttribute('aria-label', t('board.group_over_tip')); }
    else { dot.removeAttribute('title'); dot.removeAttribute('aria-label'); }
    // Aufgeklappt: Stundenpille; zugeklappt: dieselbe Lage als % (passt waagerecht
    // in das schmale Register, Stunden im Tooltip). Beide mit Füllbalken.
    const pct  = total > 0 ? Math.round(used / total * 100) : 0;
    const over = total > 0 && used - total > 0.01;
    const tip  = total > 0 ? t('board.group_cap_tip', { pct, load: fmtHours(used), cap: fmtHours(total), period: _periodText(cap.days, cap.horizon), n: roles.length }) : '';
    for (const [sel, text, base] of [
      ['.grp-hours', t('board.col_cap', { load: fmtHours(used), cap: fmtHours(total) }), 'col-cap grp-hours'],
      ['.grp-pct',   pct + ' %', 'col-cap grp-pct'],
    ]) {
      const el = grp.querySelector(sel);
      if (total <= 0) {
        el.textContent = '';
        el.className = base;
        el.style.removeProperty('--cap-pct');
        el.removeAttribute('title');
      } else {
        el.textContent = text;
        el.className = base + (over ? ' col-cap-over' : '');
        el.style.setProperty('--cap-pct', Math.max(0, Math.min(100, pct)) + '%');
        el.title = tip;
      }
    }
  }
  // Nur eine Gruppe sichtbar (Team-Filter): Leiste weg, Spalten immer offen.
  board.classList.toggle('board-single-group', groups.length > 0 && shown <= 1);
  _refreshGroupMenu();
}

function _orderedRoles() {
  return ['inbox', ..._colUnits().flatMap(u => u.roles)];
}

function _applyColWidth(el, key) {
  const w = _loadColWidths()[key];
  if (w) {
    el.style.flex     = `0 0 ${w}px`;
    el.style.minWidth = `${w}px`;
  }
}

function _addResizeHandle(el, key) {
  const handle = document.createElement('div');
  handle.className = 'col-resize-handle';
  handle.title = t('board.resize_handle_title');
  handle.addEventListener('dblclick', () => {
    _clearColWidth(key);
    el.style.flex = '';
    el.style.minWidth = '';
  });
  handle.addEventListener('mousedown', e => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = el.getBoundingClientRect().width;
    document.body.classList.add('col-resizing');
    const onMove = ev => {
      const w = Math.max(180, Math.min(900, Math.round(startW + ev.clientX - startX)));
      el.style.flex     = `0 0 ${w}px`;
      el.style.minWidth = `${w}px`;
    };
    const onUp = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      document.body.classList.remove('col-resizing');
      _saveColWidth(key, Math.round(el.getBoundingClientRect().width));
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
  el.appendChild(handle);
}

function _makeUnitDraggable(unitEl) {
  unitEl.querySelectorAll('.col-header').forEach(header => {
    header.draggable = true;
    header.addEventListener('dragstart', e => {
      _colDragKey = unitEl.dataset.unitKey;
      unitEl.classList.add('col-dragging');
      e.dataTransfer.effectAllowed = 'move';
    });
    header.addEventListener('dragend', () => {
      _colDragKey = null;
      unitEl.classList.remove('col-dragging');
      document.querySelectorAll('.col-insert-before, .col-insert-after')
        .forEach(el => el.classList.remove('col-insert-before', 'col-insert-after'));
    });
  });
}

// Auto-Scroll beim Ziehen: nähert sich der Zeiger beim Drag (Kachel oder
// Spalte) dem linken/rechten Board-Rand, rollt das Board mit — sonst ist eine
// Spalte außerhalb des Sichtbereichs kein Ablageziel. Kein preventDefault, die
// Drop-Logik bleibt unberührt. #board bleibt über Neuaufbauten bestehen,
// deshalb nur einmal verdrahtet.
const _AUTOSCROLL_ZONE = 60;   // px ab Rand
const _AUTOSCROLL_MAX  = 18;   // px pro Frame direkt am Rand
function _setupDragAutoScroll(board) {
  if (board._autoScrollWired) return;
  board._autoScrollWired = true;
  let speed = 0, raf = 0;
  const step = () => {
    if (!speed) { raf = 0; return; }
    board.scrollLeft += speed;
    raf = requestAnimationFrame(step);
  };
  const stop = () => { speed = 0; };
  board.addEventListener('dragover', e => {
    const r = board.getBoundingClientRect();
    const dl = e.clientX - r.left, dr = r.right - e.clientX;
    if (dl < _AUTOSCROLL_ZONE)      speed = -Math.ceil(_AUTOSCROLL_MAX * (1 - Math.max(dl, 0) / _AUTOSCROLL_ZONE));
    else if (dr < _AUTOSCROLL_ZONE) speed =  Math.ceil(_AUTOSCROLL_MAX * (1 - Math.max(dr, 0) / _AUTOSCROLL_ZONE));
    else speed = 0;
    if (speed && !raf) raf = requestAnimationFrame(step);
  });
  board.addEventListener('dragleave', e => {
    if (!board.contains(e.relatedTarget)) stop();
  });
  board.addEventListener('drop', stop);
  document.addEventListener('dragend', stop);
}

function _setupColumnReorder(board) {
  board.addEventListener('dragover', e => {
    if (_grpDragKey !== null) {               // ganze Gruppe wird gezogen
      e.preventDefault();
      const groups = [...board.querySelectorAll('.col-group:not(.hidden)')];
      groups.forEach(g => g.classList.remove('col-insert-before', 'col-insert-after'));
      const others = groups.filter(g => g.dataset.groupKey !== _grpDragKey);
      const target = others.find(g => {
        const r = g.getBoundingClientRect();
        return e.clientX < r.left + r.width / 2;
      });
      if (target) target.classList.add('col-insert-before');
      else if (others.length) others[others.length - 1].classList.add('col-insert-after');
      return;
    }
    if (!_colDragKey) return;
    e.preventDefault();
    // Verschieben nur innerhalb der eigenen Gruppe (ohne Gruppierung: null === null)
    const all  = [...board.querySelectorAll('[data-unit-key]')];
    const grp  = all.find(u => u.dataset.unitKey === _colDragKey)?.closest('.col-group') || null;
    all.forEach(u => u.classList.remove('col-insert-before', 'col-insert-after'));
    const units = all.filter(u => u.dataset.unitKey !== _colDragKey
      && !u.classList.contains('hidden') && (u.closest('.col-group') || null) === grp);
    const target = units.find(u => {
      const r = u.getBoundingClientRect();
      return e.clientX < r.left + r.width / 2;
    });
    if (target) target.classList.add('col-insert-before');
    else if (units.length) units[units.length - 1].classList.add('col-insert-after');
  });

  board.addEventListener('drop', e => {
    if (_grpDragKey !== null) {
      e.preventDefault();
      const dragged = _grpDragKey;
      _grpDragKey = null;
      const groups = [...board.querySelectorAll('.col-group')];
      const target = groups.find(g => g.classList.contains('col-insert-before'));
      const after  = groups.find(g => g.classList.contains('col-insert-after'));
      const keys   = groups.map(g => g.dataset.groupKey).filter(k => k !== dragged);
      const idx    = target ? keys.indexOf(target.dataset.groupKey)
                   : after  ? keys.indexOf(after.dataset.groupKey) + 1 : keys.length;
      keys.splice(idx, 0, dragged);
      _saveGroupOrder(keys);
      return;
    }
    if (!_colDragKey) return;
    e.preventDefault();
    const dragged = _colDragKey;
    _colDragKey = null;
    const units  = [...board.querySelectorAll('[data-unit-key]')];
    const target = units.find(u => u.classList.contains('col-insert-before'));
    const after  = units.find(u => u.classList.contains('col-insert-after'));
    const order  = units.map(u => u.dataset.unitKey).filter(k => k !== dragged);
    const idx    = target ? order.indexOf(target.dataset.unitKey)
                 : after  ? order.indexOf(after.dataset.unitKey) + 1 : order.length;
    order.splice(idx, 0, dragged);
    // Mit Gruppierung nie das eigene Layout überschreiben (s. _colUnits)
    _saveUserSetting(_groupDim() ? 'colOrderGrouped' : 'colOrder', JSON.stringify(order));
    buildBoard();
    loadStats();
    renderBoard();
  });
}

// Initialen für den Identity-Chip im Spaltenkopf: erste zwei Wörter des
// (bereits aufgelösten) Namens, je erster Buchstabe, groß.
function _colInitials(name) {
  return (name || '').split(' ').filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
}

function _makeColEl(role) {
  // Spaltenkopf: Mitarbeitername (bzw. „Eingang") + Team-Logo, Zähler = offen / zurückgestellt
  const label = role === 'inbox'
    ? tRole('inbox', config.roles[role]?.label ?? 'Eingang')
    : (employees[role]?.name || tRole(role, config.roles[role]?.label || role));
  const color = _roleColor(role);
  const team  = role === 'inbox' ? null
    : (teams || []).find(t => t.id === employees[role]?.team_id);
  const loc   = role === 'inbox' ? null
    : (locations || []).find(l => l.id === employees[role]?.location_id);
  const logoHtml = (team?.logo
      ? `<img class="col-team-logo" src="${team.logo}" alt="" title="${esc(team.name)}">`
      : '')
    + (loc?.logo
      ? `<img class="col-team-logo" src="${loc.logo}" alt="" title="${esc(loc.name)}">`
      : '');
  // Identity-Chip: Eingang bekommt das inbox-Icon, alle anderen ihre Initialen
  // (aus dem bereits aufgelösten Namen — funktioniert also auch für tRole()-
  // Fallbacks ohne gepflegten Mitarbeiter). aria-hidden, .col-title liest den
  // vollen Namen schon vor.
  const dotInitials = role === 'inbox' ? '' : _colInitials(label);
  const dotInner    = role === 'inbox' ? icon('inbox', 12) : '';
  const col = document.createElement('div');
  col.className = 'column' + (role === 'inbox' ? ' column-inbox' : '');
  col.dataset.role = role;
  col.style.setProperty('--col-color', color);
  // Benannter Bereich mit Überschrift: der Screenreader kann die Spalten sonst
  // weder ansagen noch überspringen.
  col.setAttribute('role', 'group');
  col.setAttribute('aria-label', t('a11y.column_label', { name: label }));
  // Zweizeilig: Überschrift trägt NUR den Namen — die Zahlen gehören in eine
  // eigene Zeile, sonst liest ein Screenreader „Anna Berger 3 offen 18 von 32
  // Stunden" als Spaltenüberschrift vor.
  col.innerHTML = `
    <div class="col-header">
      <div class="col-header-top">
        <div class="col-header-text" role="heading" aria-level="2">
          ${roleDot(role, dotInitials, dotInner)}<span class="col-title">${esc(label)}</span>${logoHtml}
        </div>
      </div>
      <div class="col-meta">
        <span class="col-count"></span>
        <span class="col-cap"></span>
      </div>
    </div>
    <div class="cards"></div>
    <button class="col-add-btn">${t('board.add_task')}</button>
  `;
  return col;
}

function buildBoard() {
  const board = $('board');
  board.innerHTML = '';

  // Inbox: immer ganz links, nicht verschiebbar (aber in der Breite anpassbar).
  // Bei Gruppierung steht er in einer Hülle unter dem Streifen „Alle ein-/ausklappen"
  // (bündig mit den Spaltenköpfen); Breite und Griff sitzen dann an der Hülle.
  const dim = _groupDim();
  const inboxCol = _makeColEl('inbox');
  let inboxEl = inboxCol;
  if (dim) {
    inboxEl = document.createElement('div');
    inboxEl.className = 'inbox-stack';
    inboxEl.appendChild(_makeGroupActions());
    inboxEl.appendChild(inboxCol);
  }
  _applyColWidth(inboxEl, 'inbox');
  _addResizeHandle(inboxEl, 'inbox');
  board.appendChild(inboxEl);
  const div = document.createElement('div');
  div.className = 'col-divider';
  board.appendChild(div);

  // Übrige Spalten als verschieb- und ziehbare Units (gemerkte Reihenfolge),
  // bei mehreren Teams/Standorten je Gruppe in einem einklappbaren Rahmen.
  const groupEls = {};
  for (const unit of _colUnits()) {
    let unitEl;
    if (unit.key === 'stack') {
      unitEl = document.createElement('div');
      unitEl.className = 'col-stack';
      unit.roles.forEach(r => unitEl.appendChild(_makeColEl(r)));
    } else {
      unitEl = _makeColEl(unit.roles[0]);
    }
    unitEl.dataset.unitKey = unit.key;
    _applyColWidth(unitEl, unit.key);
    _addResizeHandle(unitEl, unit.key);
    _makeUnitDraggable(unitEl);
    if (dim) {
      const gk = _groupKeyOf(unit.roles[0], dim);
      if (!groupEls[gk]) { groupEls[gk] = _makeGroupEl(gk, dim); board.appendChild(groupEls[gk]); }
      groupEls[gk].querySelector('.col-group-cols').appendChild(unitEl);
    } else {
      board.appendChild(unitEl);
    }
  }
  board.classList.remove('board-single-group');
  board.classList.toggle('board-grouped', !!dim);
  // Schmale Leiste (Gruppe mit wenig Breite): %-Pille statt Stunden, der Name bleibt lesbar
  _grpBarObserver?.disconnect();
  if (dim && typeof ResizeObserver === 'function') {
    _grpBarObserver = new ResizeObserver(entries => {
      for (const en of entries) {
        // Erst mit Stunden messen: passt der Name nicht (oder ist die Leiste sehr schmal) → %
        const bar = en.target, name = bar.querySelector('.grp-name');
        bar.classList.remove('grp-narrow');
        bar.classList.toggle('grp-narrow', en.contentRect.width < 250 || name.scrollWidth > name.clientWidth);
      }
    });
    board.querySelectorAll('.col-group-bar').forEach(b => _grpBarObserver.observe(b));
  }

  setupDragAndDrop();
  _setupColumnReorder(board);
  _setupDragAutoScroll(board);
  board.querySelectorAll('.col-add-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      defaultRole = btn.closest('.column').dataset.role;
      openModal(null);
    });
  });
}

function _refreshTaskTypeSelect() {
  const sel = $('modal-task-type');
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = `<option value="">${t('board.opt_none')}</option>` +
    taskTypes.map(t => `<option value="${esc(t.name)}">${esc(t.name)}</option>`).join('');
  if ([...sel.options].some(o => o.value === current)) sel.value = current;
}

/* Zuweisungsrechte (Berechtigungen v2) — Zwilling von routes.assign_allowed.
   oldRole null = Neuanlage. Immer erlaubt: unverändert, ich → Eingang, Neuanlage im
   Eingang oder für mich. Nehmen (→ ich) und Abgeben (ich →) je nach Recht für das
   eigene Team bzw. andere Teams; alles zwischen Dritten nur für Planer. Der Server
   prüft dasselbe — hier wird nur ausgegraut bzw. ein Drop abgefangen. */
function _assignAllowed(rights, own, oldRole, newRole) {
  newRole = newRole || 'inbox';
  if (oldRole !== null && oldRole !== undefined) {
    oldRole = oldRole || 'inbox';
    if (newRole === oldRole) return true;
  }
  const team = r => (employees[r] && employees[r].team_id) || '';
  const myTeam = team(own);
  const kind = r => r === 'inbox' ? 'inbox' : r === own ? 'self'
    : (myTeam && team(r) === myTeam ? 'team' : 'other');
  const kOld = (oldRole === null || oldRole === undefined) ? 'new' : kind(oldRole);
  const kNew = kind(newRole);
  if (kNew === 'self') {
    if (kOld === 'new' || kOld === 'self') return true;
    return !!rights[{ inbox: 'take_inbox', team: 'take_team', other: 'take_other' }[kOld]];
  }
  if (kNew === 'inbox') return kOld === 'new' || kOld === 'self';
  if (kOld === 'new' || kOld === 'self') return !!rights[kNew === 'team' ? 'give_team' : 'give_other'];
  return false;
}

function _mayAssignTo(role, oldRole = null) {
  const rights = currentUser.assign;
  if (!rights) return true;   // Admin, Planer, ohne Mitarbeiter-Verknüpfung
  return _assignAllowed(rights, currentUser.employee_role || '', oldRole, role);
}

/* Rollen-Auswahl im Aufgabendialog: nicht erlaubte Ziele ausgrauen (sichtbar, aber
   nicht wählbar). oldRole = aktuelle Rolle der Aufgabe, null bei der Neuanlage. */
function _applyRoleLocks(oldRole) {
  [...$('modal-role').options].forEach(o => { o.disabled = !_mayAssignTo(o.value, oldRole); });
}

function _refreshRoleSelect() {
  const sel = $('modal-role');
  const current = sel.value;
  sel.innerHTML = _allRoles().map(role => {
    const label = role === 'inbox'
      ? tRole('inbox', config.roles[role]?.label ?? 'Eingang') + ' ' + t('board.unassigned')
      : (employees[role]?.name || tRole(role, config.roles[role]?.label || role));
    // Zuweisungsrechte setzt _applyRoleLocks beim Öffnen der Aufgabe (braucht die alte Rolle)
    return `<option value="${esc(role)}">${esc(label)}</option>`;
  }).join('');
  if ([...sel.options].some(o => o.value === current)) sel.value = current;
}

function _refreshCustomerList() {
  const dl = document.getElementById('customer-list');
  if (!dl) return;
  dl.innerHTML = customers.map(c => `<option value="${esc(c.name)}">`).join('');
}

// Wiederverwendbare Kunden-/Projektsuche (core.js attachCustomerSuggest) — in main.js verdrahtet
let _boardCS = null;
let _projectCS = null;

function _refreshCustomerFilter() {
  window._customerNames = [...new Set(tasks.map(t => t.customer).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'de'));
  window._projectNames = [...new Set(tasks.map(t => t.project).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'de'));
  // Dropdowns live aktualisieren, falls gerade offen
  if (!$('customer-suggest').classList.contains('hidden')) _boardCS?.render();
  if (!$('project-suggest')?.classList.contains('hidden')) _projectCS?.render();
}

function _customerMatch(task, filterText) {
  return !filterText || (task.customer || '').toLowerCase().includes(filterText.toLowerCase());
}

function _projectMatch(task, filterText) {
  return !filterText || (task.project || '').toLowerCase().includes(filterText.toLowerCase());
}

// Freitextsuche: Titel ODER Kunde ODER Projekt (q bereits lowercase)
function _textMatch(task, q) {
  return (task.title || '').toLowerCase().includes(q)
      || (task.customer || '').toLowerCase().includes(q)
      || (task.project || '').toLowerCase().includes(q);
}

function _roleInTeam(role, teamFilter) {
  return !teamFilter || role === 'inbox' || (employees[role]?.team_id === teamFilter);
}

/* ── Wiedervorlage-Leiste ────────────────────────────────────────────────── */
function _renderFollowupBar() {
  const bar = $('followup-bar');
  if (!bar) return;
  const today = new Date().toISOString().slice(0, 10);
  const due = tasks
    .filter(t => (t.followup_date || '') && t.followup_date <= today && t.status !== 'Erledigt')
    .sort((a, b) => a.followup_date.localeCompare(b.followup_date));
  if (!due.length) { bar.classList.add('hidden'); bar.innerHTML = ''; return; }
  bar.innerHTML =
    `<span class="fu-bar-label">${icon('bell', 14)}${t('board.followup_due', {n: due.length})}</span>` +
    due.slice(0, 12).map(task =>
      `<button class="fu-chip" data-on-click="openModal('${escJs(task.id)}')" title="${t('board.followup_since', {date: fmtDate(task.followup_date)})}">
         ${esc(task.title)}${task.customer ? `<span class="fu-chip-meta"> · ${esc(task.customer)}</span>` : ''}
       </button>`).join('') +
    (due.length > 12 ? `<span class="fu-more">${t('board.more_count', {n: due.length - 12})}</span>` : '');
  bar.classList.remove('hidden');
}

function renderBoard() {
  _renderFollowupBar();
  const statusFilter   = $('filter-status').value;
  const customerFilter = $('filter-customer').value;
  const projectFilter  = $('filter-project')?.value || '';
  const search         = $('search').value.toLowerCase();
  const sortMode       = $('filter-sort').value;
  const teamFilter     = $('filter-team')?.value || '';
  const onlyRequests   = $('filter-change-request').checked;

  // Team-Filter: Spalten von Mitarbeitern außerhalb des Teams ausblenden
  for (const role of _allRoles()) {
    const visible = _roleInTeam(role, teamFilter);
    document.querySelector(`.column[data-role="${role}"]`)?.classList.toggle('hidden', !visible);
  }
  document.querySelectorAll('#board .col-stack').forEach(s => {
    const allHidden = [...s.querySelectorAll('.column')].every(c => c.classList.contains('hidden'));
    s.classList.toggle('hidden', allHidden);
  });

  const cap = _colCapacity();   // einmal je Neuzeichnung, nicht je Spalte
  const openByRole = {};        // für die Gruppenleisten
  const hitsByRole = {};
  const narrowed = search.length >= 3 || !!customerFilter || !!projectFilter || onlyRequests;

  for (const role of _allRoles()) {
    const colEl = document.querySelector(`.column[data-role="${role}"]`);
    if (!colEl) continue;

    const searchActive = search.length >= 3;
    // Basis: Kunden-/Suchfilter ja, Statusfilter nein — daraus speist sich der Kopf-Zähler
    const base = tasks.filter(t =>
      t.role === role &&
      _customerMatch(t, customerFilter) &&
      _projectMatch(t, projectFilter) &&
      (!onlyRequests || t.change_request) &&
      (!searchActive || _textMatch(t, search))
    );
    const filtered = base.filter(t =>
      !statusFilter || (statusFilter === 'offen' ? ['Neu', 'In Bearbeitung'].includes(t.status) : t.status === statusFilter)
    );

    if (sortMode === 'priority') {
      filtered.sort((a, b) => (PRIO_RANK[a.priority] ?? 9) - (PRIO_RANK[b.priority] ?? 9));
    } else if (sortMode === 'due_date') {
      filtered.sort((a, b) => {
        if (!a.due_date && !b.due_date) return 0;
        if (!a.due_date) return 1;
        if (!b.due_date) return -1;
        return a.due_date.localeCompare(b.due_date);
      });
    } else if (sortMode === 'customer') {
      filtered.sort((a, b) => (a.customer || '').localeCompare(b.customer || '', 'de'));
    } else if (sortMode === 'created') {
      filtered.sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
    }

    const col = colEl.querySelector('.cards');
    col.innerHTML = '';

    if (filtered.length === 0) {
      col.innerHTML = `<div class="empty-col">${icon('inbox', 20)}<span>${t('board.no_tasks')}</span></div>`;
    } else {
      filtered.forEach(t => col.appendChild(makeCard(t)));
    }

    // Kopfzeile: Anzahlen (folgen dem Filter) + Kapazität (bewusst nicht)
    const open    = base.filter(t => ['Neu', 'In Bearbeitung'].includes(t.status)).length;
    const blocked = base.filter(t => t.status === 'Zurückgestellt').length;
    _renderColMeta(colEl, role, open, blocked, cap);
    openByRole[role] = open;
    hitsByRole[role] = filtered.length;
  }
  _renderGroupBars(openByRole, cap, hitsByRole, narrowed);
  a11yRestoreFocus();   // Fokus überlebt das Neuzeichnen nach einem Tastatur-Verschieben
  // „Meine Aufgaben" hängt an denselben Auslösern (Kundenfilter, Suche, loadAll).
  if (typeof _mtVisible === 'function' && _mtVisible()) {
    $('followup-bar')?.classList.add('hidden');
    _renderMyTasks();
  }
  // Auslastung ebenso: offene Ansicht nach jedem loadAll() nachziehen, sonst zeigt
  // sie nach einer Abwesenheits-/Aufgabenänderung einen veralteten Stand, bis man
  // die Ansicht verlässt und neu öffnet.
  if (typeof renderWorkload === 'function' && !$('workload-view')?.classList.contains('hidden')) {
    renderWorkload();
  }
}

/* Kapazitätslage je Spalte — SPIEGEL von routes._role_load/_planning_snapshot:
   Fenster [heute, heute + config.dispatch_default_days], Last = Σ geschätzte
   Stunden offener, nicht zurückgestellter Aufgaben mit Frist ≤ Horizont
   (terminlose als Grundlast), Kapazität = Netto-Wochenstunden × Wochen im
   Fenster. Nennt damit dieselbe Zahl wie die Bestätigungsmaske der
   Auto-Verteilung; weicht eine Seite ab, ist es ein Fehler, kein Geschmack.

   ZWEI Festlegungen, die nicht offensichtlich sind:
   • Gerechnet wird über ALLE Aufgaben der Rolle, NIE über die gefilterten.
     Sonst zeigte der Kopf bei aktivem Kunden- oder Suchfilter eine Teilsumme
     als Auslastung — eine Zahl, die eine überbuchte Person frei aussehen lässt.
     Der Zähler „offen / zurückgestellt" folgt dem Filter weiterhin; genau
     deshalb stehen beide sichtbar nebeneinander.
   • EIN Durchlauf über `tasks`, nicht einer je Spalte: renderBoard() läuft an
     jedem input-Ereignis der Suche, und 30 Spalten × n Aufgaben wären dort
     spürbar.
   Unteraufgaben zählen mit ihrem eigenen Budget mit — wie auf dem Server, mit
   derselben bekannten Doppelzählung (siehe UNRELEASED.md, „Noch offen"). */
function _periodText(days, horizon) {
  // „nächste 3 Wochen (bis 15.01.2027)“; unter zwei Wochen und bei krummen Altwerten in Tagen
  const weeks = days % 7 === 0 && days > 7;
  return t(weeks ? 'board.period_weeks' : 'board.period_days', { n: weeks ? days / 7 : days, d: fmtDate(horizon) });
}

function _colCapacity() {
  const days    = Math.min(365, Math.max(1, parseInt(config.dispatch_default_days, 10) || 14));
  const heute   = _isoDay(new Date());
  const horizon = _isoDay(new Date(Date.now() + days * 864e5));
  const load    = {};
  for (const task of tasks) {
    if (task.status === 'Erledigt' || task.status === 'Zurückgestellt') continue;
    load[task.role] = (load[task.role] || 0) + _taskLoad(task, horizon);   // Restaufwand, Issue #26
  }
  // Ist überhaupt irgendwo Kapazität gepflegt? Wenn nicht, bleibt die Pille GANZ
  // weg — auf einer Installation ohne Wochenstunden stünde sonst in jeder Spalte
  // ein „—", also sechs Gedankenstriche als Information über nichts. Sobald eine
  // Person Wochenstunden hat, zeigen die übrigen wieder „—": dann ist die Lücke
  // ein Befund und kein Ausgangszustand.
  const anyCap = _allRoles().some(r => r !== 'inbox' && _netCapWeek(employees[r]) > 0);
  // Kapazität je Rolle tagesgenau über [heute, Horizont] — abzüglich Abwesenheiten
  // und nach den gepflegten Arbeitstagen. Einmal hier für alle Spalten, nicht je
  // Spaltenkopf: renderBoard() läuft bei jedem Tastendruck in der Suche.
  const cap = {};
  for (const r of _allRoles()) {
    if (r === 'inbox') continue;
    cap[r] = _netCapWindow(employees[r], heute, horizon, _absencesFor(r));
  }
  return { load, cap, days, heute, horizon, anyCap };
}

/* Kopfzeile einer Spalte: Anzahlen (gefiltert) + Kapazität (ungefiltert).
   Farbe markiert nur die handlungsbedürftige Ausnahme — Überbuchung. Bewusst
   NICHT die Ampel der Auslastungssicht: dort ist Unterauslastung ein
   Planungsbefund, auf dem Arbeitsboard wäre ein rotes „nur 40 % belegt"
   Lärm ohne Handlung. Der Prozentwert steht im Tooltip. */
function _renderColMeta(colEl, role, open, blocked, cap) {
  const countEl = colEl.querySelector('.col-count');
  const capEl   = colEl.querySelector('.col-cap');
  countEl.textContent = t('board.col_open', {n: open})
    + (blocked ? ' · ' + t('board.col_blocked', {n: blocked}) : '');
  countEl.title = t('board.count_open_blocked', {open, blocked});
  if (!capEl) return;

  if (role === 'inbox') {                    // Eingang ist kein Mensch
    capEl.textContent = '';
    capEl.className = 'col-cap';
    capEl.style.removeProperty('--cap-pct');
    capEl.removeAttribute('title');
    return;
  }
  const emp   = employees[role] || {};
  const net   = _netCapWeek(emp);
  const total = cap.cap[role] || 0;
  const used  = cap.load[role] || 0;
  // Abwesenheitstage im Fenster — für den Tooltip, damit eine gesunkene Kapazität
  // erklärt ist statt nur kleiner zu sein.
  const abw   = _absentDaySum(emp, _absencesFor(role), cap.heute, cap.horizon);

  if (total <= 0) {                          // keine Wochenstunden gepflegt
    capEl.textContent = cap.anyCap ? '—' : '';
    capEl.className = 'col-cap' + (cap.anyCap ? ' col-cap-unknown' : '');
    capEl.style.removeProperty('--cap-pct');
    if (cap.anyCap) capEl.title = t('board.col_cap_none');
    else capEl.removeAttribute('title');
    return;
  }
  const pct  = Math.round(used / total * 100);
  const over = used - total;
  capEl.textContent = t('board.col_cap', {load: fmtHours(used), cap: fmtHours(total)});
  capEl.className = 'col-cap' + (over > 0.01 ? ' col-cap-over' : '');
  // Mikro-Füllbalken in der Pille — verstärkt nur die Zahl, die ohnehin schon
  // dasteht (DESIGN.md). Geklemmt auf 100%, damit eine massive Überbuchung
  // die Pille nicht optisch sprengt.
  capEl.style.setProperty('--cap-pct', Math.max(0, Math.min(100, pct)) + '%');
  capEl.title = t('board.col_cap_tip', {pct, load: fmtHours(used), cap: fmtHours(total), period: _periodText(cap.days, cap.horizon)})
    + (emp.weekly_hours ? '\n' + t('board.col_cap_tip_emp', {
        net: fmtHours(net), gross: fmtHours(emp.weekly_hours),
        buffer: Math.round(parseFloat(emp.buffer_pct) || 0)}) : '')
    + (abw > 0 ? '\n' + t('board.col_cap_absent', {d: fmtHours(abw)}) : '')
    + _calLossTip(emp, _absencesFor(role), cap.heute, cap.horizon)
    + (over > 0.01 ? '\n' + t('board.col_cap_over', {h: fmtHours(over)}) : '');
}

/* Meilenstein-Listen je Kunde+Projekt — ein Request pro Paar, Reset in loadAll() */
let _cardMsCache = {};

/* Budget (noch) nicht freigegeben bzw. offene Erweiterung — nur auf offenen Hauptaufgaben. */
function changeRequestBadgeHtml(task) {
  return task.change_request
    ? `<span class="card-cr-badge" title="${esc(t('cr.legend'))}">${icon('filePlus', 12)}${esc(t('cr.label'))}</span>` : '';
}

function budgetOpenBadgeHtml(task) {
  if (task.parent_task_id || task.status === 'Erledigt') return '';
  const ext = (task.estimated_hours || 0) - (task.budget_approved_hours || 0);
  if (task.budget_released && ext <= 0) return '';
  const label = task.budget_released ? t('board.budget_ext', { h: fmtEstimate(ext) }) : t('board.budget_open');
  const tip = task.budget_released ? 'board.budget_ext_tt' : 'board.budget_open_tt';
  return `<span class="est-badge" title="${esc(t(tip))}">${icon('lock', 12)}${esc(label)}</span>`;
}

function _cardMilestones(customer, project) {
  const key = customer + '||' + project;
  if (!_cardMsCache[key]) {
    _cardMsCache[key] = api('GET',
      `/api/milestones?customer=${encodeURIComponent(customer)}&project=${encodeURIComponent(project)}`
    ).catch(() => []);
  }
  return _cardMsCache[key];
}

function makeCard(task) {
  const card = document.createElement('div');
  card.className        = 'card' + (selectedIds.has(task.id) ? ' selected' : '') + (task.waiting_for_customer ? ' waiting-for-customer' : '') + (task.manual_planning ? ' manual-planning' : '') + (task.parent_task_id ? ' is-subtask' : '') + (task.open_pred_count ? ' is-dep-blocked' : '');
  card.dataset.id       = task.id;
  card.dataset.priority = task.priority;
  card.draggable        = !currentUser.read_only;

  const sc       = statusClass(task.status);
  const over     = isOverdue(task.due_date) && task.status !== 'Erledigt';
  const newBadge = isNew(task) ? `<span class="new-badge">${t('board.new_badge')}</span>` : '';
  // Unteraufgabe? Verweis auf die Hauptaufgabe (aus dem tasks-Global auflösen)
  const parentTask = task.parent_task_id ? tasks.find(x => x.id === task.parent_task_id) : null;
  const subtaskTag = task.parent_task_id
    ? `<div class="card-subtask-tag" title="${t('modal.subtasks')}">↳ ${esc(parentTask ? (parentTask.ticket_id || parentTask.title) : t('modal.subtasks'))}</div>`
    : '';
  const custColor = task.customer
    ? (customers.find(c => c.name === task.customer)?.color || '')
    : '';

  // Restbudget = Budget − erfasste (gemergte) Zeit; nur relevant, wenn ein Budget gesetzt ist
  const budgetRem = (task.estimated_hours || 0) - (task.booked_hours || 0);
  const budgetRemStr = `${fmtNum(budgetRem, 2, 2)} h`; // Restbudget immer auf 2 Nachkommastellen (0 & negativ korrekt)

  const typeOptions = `<option value="">${t('board.opt_type')}</option>` +
    taskTypes.map(t =>
      `<option value="${esc(t.name)}"${task.task_type === t.name ? ' selected' : ''}>${esc(t.name)}</option>`
    ).join('');

  card.innerHTML = `
    <div class="card-main">
      <div class="card-left">
        <div class="card-top">
          <input type="checkbox" class="card-cb" aria-label="${esc(t('a11y.select_task', { title: task.title || '' }))}" ${selectedIds.has(task.id) ? 'checked' : ''}>
          <div class="prio-dot"></div><span class="prio-warn-icon">${icon('warning', 12)}</span>
          <div class="card-title${sc === 'done' ? ' done' : ''}">${esc(task.title)}</div>
          ${newBadge}
        </div>
        ${subtaskTag}
        ${task.ticket_id ? `<div class="card-ticket">${esc(task.ticket_id)}</div>` : ''}
        ${(task.customer || task.waiting_for_customer || task.source_closed || task.manual_planning || task.change_request || task.open_pred_count || goliveRisks[task.id]) ? `<div class="card-customer-row">
          ${task.customer ? `<div class="card-customer"${custColor ? ` style="--cust:${esc(custColor)}"` : ''}>${esc(task.customer)}</div>` : ''}
          ${goliveBadgeHtml(task.id)}
          ${task.waiting_for_customer ? `<span class="card-wfc-badge">${icon('hourglass', 12)}${t('board.badge_waiting_customer')}</span>` : ''}
          ${task.manual_planning ? `<span class="card-mp-badge">${icon('pin', 12)}${t('board.badge_manual_planning')}</span>` : ''}
          ${changeRequestBadgeHtml(task)}
          ${depBlockedBadgeHtml(task)}
          ${task.source_closed ? `<span class="card-src-closed">${icon('checkCheck', 12)}${t('board.badge_source_closed')}</span>` : ''}
        </div>` : ''}
        ${task.project   ? `<div class="card-meta${task.customer ? ' card-meta-link' : ''}"${task.customer ? ` title="${esc(t('pp.open_title'))}"` : ''}>${icon('folder', 12)}${esc(task.project)}</div>`  : ''}
        ${task.participants ? `<div class="card-participants">${task.participants.split(',').map(p => `<span class="card-p-chip">${esc(p)}</span>`).join('')}</div>` : ''}
      </div>
      <div class="card-right">
        <select class="card-ms-sel" style="display:none" title="${t('board.milestone')}"></select>
        <select class="card-type-sel">${typeOptions}</select>
        <textarea class="card-next-step-ta" data-original="${esc(task.next_step || '')}" maxlength="50" placeholder="${t('board.next_step_placeholder')}">${esc(task.next_step || '')}</textarea>
      </div>
    </div>
    <div class="card-footer">
      <span class="card-footer-left">${roleAvatar(task.role, 'avatar-card')}${task.created_at ? `<span class="card-created" title="${t('board.created_on')}">${icon('calendarPlus', 12)}${new Date(task.created_at).toLocaleDateString('de-DE')}</span>` : ''}</span>
      <div class="card-footer-right">
        ${task.subtask_count ? `<span class="est-badge" title="${t('modal.subtasks')}">${icon('branch', 12)}${task.subtask_count}</span>` : ''}
        ${(task.pred_count || task.succ_count) ? `<span class="est-badge" title="${esc(t('deps.counts_tt', { pred: task.pred_count || 0, succ: task.succ_count || 0 }))}">${icon('link', 12)}${task.pred_count || 0}→${task.succ_count || 0}</span>` : ''}
        ${seriesBadgeHtml(task)}
        ${budgetOpenBadgeHtml(task)}
        ${task.estimated_hours ? `<span class="est-badge${budgetRem < 0 ? ' over' : ''}" title="${t('board.est_title')}">${t('board.remaining_badge', {rem: budgetRemStr, total: fmtEstimate(task.estimated_hours)})}</span>` : ''}
        ${task.followup_date ? `<span class="fu-badge${task.followup_date <= new Date().toISOString().slice(0, 10) && task.status !== 'Erledigt' ? ' due' : ''}" title="${t('board.followup_on', {date: fmtDate(task.followup_date)})}">${icon('bell', 12)}${fmtDate(task.followup_date)}</span>` : ''}
        ${task.due_date ? `<span class="due-date${over ? ' overdue' : ''}">${icon('calendar', 12)}${fmtDate(task.due_date)}</span>${task.recurring ? '' : `<button class="snooze-btn" data-id="${task.id}" data-due="${task.due_date}" title="${t('board.snooze_week_title')}">${t('board.snooze_week_label')}</button>`}` : ''}
        ${sc !== 'neu' ? `<span class="status-badge ${sc}">${tStatus(task.status)}</span>` : ''}
        ${sc !== 'done' ? `<button class="card-done-btn" title="${t('board.mark_done_title')}" aria-label="${t('board.mark_done_title')}">${icon('check', 14)}</button>` : ''}
      </div>
    </div>
  `;

  card.querySelector('.card-cb').addEventListener('change', e => {
    e.stopPropagation();
    toggleSelect(task.id, e.target.checked);
  });

  const msSelect = card.querySelector('.card-ms-sel');
  if (task.customer && task.project) {
    _cardMilestones(task.customer, task.project).then(list => {
      if (!list.length || !card.isConnected) return;
      msSelect.innerHTML = `<option value="">${t('board.opt_milestone')}</option>` +
        list.map(m =>
          `<option value="${esc(m.id)}"${task.milestone_id === m.id ? ' selected' : ''}>${esc(m.name)}</option>`
        ).join('');
      msSelect.title = list.find(m => m.id === task.milestone_id)?.name || t('board.milestone');
      msSelect.dataset.saved = task.milestone_id ?? '';
      msSelect.style.display = '';
    });
    msSelect.addEventListener('mousedown', e => e.stopPropagation());
    msSelect.addEventListener('click',     e => e.stopPropagation());
    msSelect.addEventListener('change', async () => {
      const prev = msSelect.dataset.saved ?? '';
      const val  = msSelect.value;
      const res  = await api('PUT', `/api/tasks/${task.id}`, { milestone_id: val });
      if (!reportFail(res, 'err.not_saved', { what: t('fld.milestone') })) {
        msSelect.value = prev;              // Anzeige auf den echten Serverstand zurück
        flashCardError(task.id);
        return;
      }
      msSelect.dataset.saved = val;
      // Achtung: die Loop-Variable heißt bewusst NICHT `t` — das würde die
      // globale Übersetzungsfunktion t() überschatten (siehe CLAUDE.md).
      const entry = tasks.find(x => x.id === task.id);
      if (entry) entry.milestone_id = val;
      msSelect.title = msSelect.selectedOptions[0]?.textContent || t('fld.milestone');
    });
  }

  const typeSelect = card.querySelector('.card-type-sel');
  typeSelect.addEventListener('mousedown', e => e.stopPropagation());
  typeSelect.addEventListener('click',     e => e.stopPropagation());
  typeSelect.dataset.saved = task.task_type ?? '';
  typeSelect.addEventListener('change', async () => {
    const prev = typeSelect.dataset.saved ?? '';
    const val  = typeSelect.value;
    const res  = await api('PUT', `/api/tasks/${task.id}`, { task_type: val });
    if (!reportFail(res, 'err.not_saved', { what: t('fld.task_type') })) {
      typeSelect.value = prev;
      flashCardError(task.id);
      return;
    }
    typeSelect.dataset.saved = val;
    const entry = tasks.find(x => x.id === task.id);
    if (entry) entry.task_type = val;
  });

  const nextStepTa = card.querySelector('.card-next-step-ta');
  nextStepTa.addEventListener('mousedown', e => e.stopPropagation());
  nextStepTa.addEventListener('click',     e => e.stopPropagation());
  nextStepTa.addEventListener('focus',     e => e.stopPropagation());
  nextStepTa.addEventListener('keydown', e => {
    if (e.key === 'Enter')  { e.preventDefault(); nextStepTa.blur(); }
    if (e.key === 'Escape') { nextStepTa.value = nextStepTa.dataset.original; nextStepTa.blur(); }
  });
  nextStepTa.addEventListener('blur', async () => {
    const newVal   = nextStepTa.value.replace(/\n/g, ' ').trim().slice(0, 50);
    nextStepTa.value = newVal;
    const original = nextStepTa.dataset.original;
    if (newVal === original) return;
    const res = await api('PUT', `/api/tasks/${task.id}`, { next_step: newVal });
    if (!reportFail(res, 'err.not_saved', { what: t('fld.next_step') })) {
      nextStepTa.value = original;          // getippter Text war sonst spurlos weg
      flashCardError(task.id);
      return;
    }
    const entry = tasks.find(x => x.id === task.id);
    if (entry) entry.next_step = newVal;
    nextStepTa.dataset.original = newVal;
  });

  const doneBtn = card.querySelector('.card-done-btn');
  if (doneBtn) {
    doneBtn.addEventListener('click', async e => {
      e.stopPropagation();
      doneBtn.disabled = true;
      const res = await apiPutTask(task.id, { status: 'Erledigt' });
      if (!reportFail(res, 'err.not_saved', { what: t('fld.status') })) {
        doneBtn.disabled = false;
        flashCardError(task.id);
        return;
      }
      const entry = tasks.find(x => x.id === task.id);
      if (entry) entry.status = 'Erledigt';
      renderBoard();
    });
  }

  card.addEventListener('click', e => {
    if (e.target.closest('.card-meta-link')) { openProjectPage(task.customer, task.project, 'overview'); return; }
    if (e.target.closest('.card-cb') || e.target.closest('.snooze-btn') || e.target.closest('.card-right') || e.target.closest('.card-done-btn')) return;
    openModal(task.id);
  });

  const snoozeBtn = card.querySelector('.snooze-btn');
  if (snoozeBtn) {
    snoozeBtn.addEventListener('click', e => {
      e.stopPropagation();
      snoozeDue(task.id, snoozeBtn.dataset.due, task.due_extensions ?? 0);
    });
  }
  card.addEventListener('dragstart', e  => { dragId = task.id; card.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; });
  card.addEventListener('dragend',   ()  => card.classList.remove('dragging'));

  a11yCard(card, task);   // fokussierbar, benannt, per Tastatur zu öffnen und zu verschieben
  return card;
}

/* ── Multi-Select ────────────────────────────────────────────────────────── */
function toggleSelect(id, checked) {
  if (checked) selectedIds.add(id); else selectedIds.delete(id);
  document.querySelector(`.card[data-id="${id}"]`)?.classList.toggle('selected', checked);
  updateBulkBar();
}

function updateBulkBar() {
  const n = selectedIds.size;
  $('bulk-bar').classList.toggle('hidden', n === 0);
  $('bulk-count').textContent = t('board.tasks_selected', {n});

  const selected = [...selectedIds].map(id => tasks.find(t => t.id === id)).filter(Boolean);
  const custSet  = [...new Set(selected.map(t => t.customer || ''))];
  const customer = custSet.length === 1 && custSet[0] ? custSet[0] : null;

  const projSel = $('bulk-project-sel');
  const projBtn = $('bulk-btn-project');
  if (customer) {
    _loadBulkProjects(customer);
  } else {
    projSel.innerHTML = `<option value="">${t('board.opt_project')}</option>`;
    projSel.disabled  = true;
    projBtn.disabled  = true;
  }
}

async function _loadBulkProjects(customerName) {
  const projSel = $('bulk-project-sel');
  const projBtn = $('bulk-btn-project');
  const cust    = customers.find(c => c.name === customerName);
  if (!cust) { projSel.disabled = true; projBtn.disabled = true; return; }

  const projects = await api('GET',
    `/api/project-master?customer_id=${encodeURIComponent(cust.id)}`
  ).catch(() => []);

  projSel.innerHTML = `<option value="">${t('board.opt_project')}</option>` +
    projects.map(p => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join('');
  projSel.disabled = projects.length === 0;
  projBtn.disabled = projects.length === 0;
}

function bulkDeselect() {
  selectedIds.clear();
  document.querySelectorAll('.card.selected').forEach(c => {
    c.classList.remove('selected');
    c.querySelector('.card-cb').checked = false;
  });
  updateBulkBar();
}

/* Ergebnisse einer Bulk-Schleife auswerten: wie viele Schreibvorgänge sind
   durchgefallen? Vorher liefen alle drei Bulk-Aktionen durch Promise.all und
   verwarfen jeden Fehler — die Auswahl wurde trotzdem geleert. */
function _reportBulk(results, total) {
  const failed = results.filter(r => !apiOk(r));
  if (!failed.length) return true;
  showToast(t('err.bulk', { n: failed.length, total, msg: apiErr(failed[0]) }));
  return false;
}

async function bulkSetStatus() {
  const status = $('bulk-status-sel').value;
  const ids = [...selectedIds];
  let results = await Promise.all(ids.map(id => api('PUT', `/api/tasks/${id}`, { status })));
  // Verkettung: Aufgaben mit offenen Vorgängern kommen als 409 'blocked' zurück — EINE
  // gemeinsame Rückfrage, bei „Ja" nur diese erneut mit ignore_deps schicken.
  const blocked = ids.map((id, i) => ({ id, res: results[i] }))
    .filter(x => !apiOk(x.res) && x.res.__res?.status === 409 && x.res.code === 'blocked');
  if (blocked.length) {
    const titles = blocked.map(x => '• ' + (tasks.find(tk => tk.id === x.id)?.title || x.id));
    if (confirm(t('deps.confirm_blocked_bulk', { n: blocked.length }) + '\n\n' + titles.join('\n'))) {
      const again = await Promise.all(blocked.map(x =>
        api('PUT', `/api/tasks/${encodeURIComponent(x.id)}`, { status, ignore_deps: true })));
      blocked.forEach((x, i) => { results[ids.indexOf(x.id)] = again[i]; });
    } else {
      results = results.filter(r => !(r.__res?.status === 409 && r.code === 'blocked'));   // bewusst übersprungen
    }
  }
  _reportBulk(results, ids.length);
  selectedIds.clear();
  updateBulkBar();
  await loadAll();
}

async function bulkSetProject() {
  const project = $('bulk-project-sel').value;
  if (!project) return;
  const ids = [...selectedIds];
  const results = await Promise.all(ids.map(id => api('PUT', `/api/tasks/${id}`, { project })));
  _reportBulk(results, ids.length);
  selectedIds.clear();
  updateBulkBar();
  await loadAll();
}

async function bulkAssignMilestones() {
  const ids = [...selectedIds];
  if (!ids.length) return;
  const btn = $('bulk-btn-milestone');
  btn.disabled    = true;
  btn.textContent = '…';
  const restore = () => { btn.textContent = '🤖 ' + t('board.milestone'); btn.disabled = false; };
  const result = await api('POST', '/api/tasks/bulk-milestone', { task_ids: ids });
  // api() wirft nicht — der frühere catch-Zweig hat nie gegriffen.
  if (!reportFail(result, 'err.not_saved', { what: t('fld.milestone') })) { restore(); return; }
  btn.textContent = t('board.assigned_count', { n: result.assigned ?? 0 });
  setTimeout(restore, 3000);
  selectedIds.clear();
  updateBulkBar();
  await loadAll();
}

async function bulkDelete() {
  const n = selectedIds.size;
  if (!confirm(t('board.confirm_delete', {n}))) return;
  const ids = [...selectedIds];
  const results = await Promise.all(ids.map(id => api('DELETE', `/api/tasks/${id}`)));
  _reportBulk(results, ids.length);
  selectedIds.clear();
  updateBulkBar();
  await loadAll();
}

/* Aufgabe, deren Erinnerungsmail zur Entscheidung steht (Dialog offen). */
let _snoozeTask = null;

async function snoozeDue(taskId, currentDue, extensions) {
  const d = new Date(currentDue);
  d.setDate(d.getDate() + 7);
  const newDue = d.toISOString().slice(0, 10);
  const res = await api('PUT', `/api/tasks/${taskId}`, { due_date: newDue, due_extensions: (extensions ?? 0) + 1 });
  // Erst speichern, dann fragen: eine Mail darf keine Frist ankündigen, die
  // nicht gespeichert wurde. Scheitert das Speichern, gibt es nichts zu fragen.
  if (res.code === 'dep_order') { showToast(depOrderText(res)); flashCardError(taskId); return; }
  if (!reportFail(res, 'err.not_saved', { what: t('fld.due_date') })) { flashCardError(taskId); return; }
  await loadAll();
  depMovedToast(res);

  // Die Frist ist der Zweck des Knopfes und steht jetzt. Die Erinnerungsmail
  // ist eine EIGENE Entscheidung — vorher öffnete derselbe Klick ungefragt den
  // Mail-Entwurf. Ohne hinterlegte Adresse gibt es nichts zu entscheiden: dann
  // bleibt es beim Verschieben, ohne Dialog (Verhalten wie bisher).
  const task = tasks.find(x => x.id === taskId);
  const emp  = employees[task?.role] ?? {};
  if (!task || !emp.email) return;

  _snoozeTask = task;
  $('snooze-ask-text').textContent = t('board.snooze_ask_text', {
    name: emp.name || tRole(task.role, config.roles[task.role]?.label || task.role),
    date: fmtDate(newDue),
  });
  $('snooze-mail-backdrop').classList.remove('hidden');
}

function closeSnoozeMail() {
  const id = _snoozeTask?.id || '';
  $('snooze-mail-backdrop').classList.add('hidden');
  _snoozeTask = null;
  // Fokus selbst zurückgeben: `snoozeDue` lädt das Board neu, BEVOR es fragt
  // (sonst behauptete der Dialog eine Frist, die die Kachel dahinter noch nicht
  // zeigt). Damit ist der Knopf, den a11y.js sich beim Öffnen gemerkt hat,
  // abgehängt — `_dialogClosed` überspringt ihn zu Recht und der Fokus fiele auf
  // <body>. setTimeout(0), damit dieser Aufruf NACH dem MutationObserver von
  // a11y.js läuft und nicht von ihm überschrieben wird.
  if (id) setTimeout(() => {
    document.querySelector(`.card[data-id="${id}"] .snooze-btn`)?.focus();
  }, 0);
}

/* Öffnet den Mail-Entwurf im lokalen Mail-Programm — die App versendet selbst
   nichts (kein SMTP), deshalb heißt die Schaltfläche „vorbereiten". */
function snoozeSendMail() {
  const task = _snoozeTask;
  closeSnoozeMail();
  if (!task) return;
  const emp = employees[task.role] ?? {};
  const to  = emp.email || '';
  if (!to) return;
  const name = emp.name || tRole(task.role, config.roles[task.role]?.label || task.role);
  const pm   = employees['pm']?.name || 'PM';
  const subject = [task.customer, task.title, task.ticket_id].filter(Boolean).join(' / ');
  const lines = [
    t('board.mail_greeting', {name}),
    '',
    t('board.mail_status_ask'),
    '',
    `${task.ticket_id ? task.ticket_id + ' ' : ''}${task.title}`,
  ];
  if (task.customer) lines.push(t('board.mail_customer', {name: task.customer}));
  lines.push('', t('board.mail_regards'), pm);
  window.location.href =
    `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(lines.join('\n'))}`;
}

/* ── Drag & Drop ─────────────────────────────────────────────────────────── */
function _getDropTarget(cardsEl, clientY) {
  const cards = [...cardsEl.querySelectorAll('.card:not(.dragging)')];
  for (const card of cards) {
    const rect = card.getBoundingClientRect();
    if (clientY < rect.top + rect.height / 2) return card;
  }
  return null;
}

function setupDragAndDrop() {
  document.querySelectorAll('.column').forEach(col => {
    const cardsEl = col.querySelector('.cards');

    col.addEventListener('dragover', e => {
      if (_colDragKey) return;   // Spalten-Drag läuft — Karten-Drop-Logik aussetzen
      e.preventDefault();
      cardsEl.classList.add('drag-over');
      const isManual = $('filter-sort').value === 'manual';
      cardsEl.querySelectorAll('.drop-indicator').forEach(el => el.remove());
      if (isManual) {
        const target = _getDropTarget(cardsEl, e.clientY);
        const indicator = document.createElement('div');
        indicator.className = 'drop-indicator';
        if (target) cardsEl.insertBefore(indicator, target);
        else cardsEl.appendChild(indicator);
      }
    });

    col.addEventListener('dragleave', e => {
      if (!col.contains(e.relatedTarget)) {
        cardsEl.classList.remove('drag-over');
        cardsEl.querySelectorAll('.drop-indicator').forEach(el => el.remove());
      }
    });

    col.addEventListener('drop', async e => {
      if (_colDragKey) return;   // Spalten-Drop übernimmt der Board-Handler
      e.preventDefault();
      cardsEl.classList.remove('drag-over');
      cardsEl.querySelectorAll('.drop-indicator').forEach(el => el.remove());
      if (!dragId) return;

      const dragTask   = tasks.find(t => t.id === dragId);
      const targetRole = col.dataset.role;
      const sameColumn = dragTask && dragTask.role === targetRole;
      const isManual   = $('filter-sort').value === 'manual';

      if (sameColumn && isManual) {
        const target   = _getDropTarget(cardsEl, e.clientY);
        const dragCard = cardsEl.querySelector(`.card[data-id="${dragId}"]`);
        if (dragCard) {
          if (target) cardsEl.insertBefore(dragCard, target);
          else cardsEl.appendChild(dragCard);
        }
        const order = [...cardsEl.querySelectorAll('.card')].map(c => c.dataset.id);
        const res = await api('PUT', '/api/tasks/reorder', { role: targetRole, order });
        reportFail(res, 'err.reorder');
        dragId = null;
        await loadAll();   // holt bei Fehlschlag die tatsächliche Reihenfolge zurück
      } else if (!sameColumn && !_mayAssignTo(targetRole, dragTask ? dragTask.role : null)) {
        dragId = null;
        showToast(t('err.reassign_locked'));
      } else if (!sameColumn) {
        const moved = dragId;
        const res = await api('PUT', `/api/tasks/${moved}`, { role: targetRole });
        dragId = null;
        if (!reportFail(res, 'err.not_saved', { what: t('fld.assignee') })) flashCardError(moved);
        await loadAll();   // Kachel springt zurück in ihre echte Spalte
      } else {
        dragId = null;
      }
    });
  });
}
