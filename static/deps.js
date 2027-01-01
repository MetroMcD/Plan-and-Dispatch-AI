/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Aufgabenverkettung (Vorgänger / Nachfolger, N:N, Finish-to-Start) ───────
   • Abschnitt #deps-section im Aufgabendialog (Liste + Suchfeld je Richtung),
   • „blockiert"-Badge für Board und „Meine Aufgaben" (depBlockedBadgeHtml),
   • Dialog „Nachfolger neu planen" (#depcascade-backdrop): Vorschau → Übernehmen.

   Server: /api/tasks/<id>/dependencies (+ /preview, /apply). Zyklen, Duplikate und
   Eltern↔Unteraufgabe-Paare weist der Server mit 409 {code} ab. Das Verketten schreibt
   sofort (wie Unteraufgaben), hängt also nicht am „Speichern" des Dialogs.
   Achtung: „blockiert" heißt im Board-CSS schon „Zurückgestellt" — hier durchgängig `dep-`. */

let _deps = { predecessors: [], successors: [], hidden_predecessors: 0, hidden_successors: 0 };
let _depsFor = '';            // Aufgabe, zu der _deps gehört (verwirft späte Antworten)
let _depSugg = { pred: [], succ: [] };
let _depActive = { pred: -1, succ: -1 };

/* Badge „wartet auf n Vorgänger" — Board-Karte und Meine Aufgaben */
function depBlockedBadgeHtml(task) {
  if (!task || !task.open_pred_count) return '';
  return `<span class="card-dep-badge" title="${esc(t('deps.badge_tt', { n: task.open_pred_count }))}">`
       + `${icon('link', 12)}${esc(t('deps.badge', { n: task.open_pred_count }))}</span>`;
}

/* Frist vor dem Ende des Vorgängers (409 dep_order) als Text */
function depOrderText(res) {
  return t(res.predecessor ? 'deps.err_order' : 'deps.err_order_hidden',
           { title: res.predecessor, date: fmtDate(res.earliest) });
}

/* Meldung nach dem Speichern: welche Nachfolger automatisch mitgerückt sind */
function depMovedToast(res) {
  const moved = [...new Map((res?.moved_successors || []).map(m => [m.id, m])).values()];
  const hidden = res?.moved_hidden || 0;
  if (res?.due_lifted) showToast(t('deps.lifted', { date: fmtDate(res.due_date) }), 'ok');
  if (!moved.length && !hidden) return;
  const list = moved.slice(0, 3).map(m => t('deps.moved_item', { title: m.title, date: fmtDate(m.new_due) })).join(', ')
             + (moved.length > 3 ? ' …' : '');
  showToast([t('deps.moved', { n: moved.length + hidden }), list].filter(Boolean).join(' '), 'ok');
}

function resetDeps() {
  _deps = { predecessors: [], successors: [], hidden_predecessors: 0, hidden_successors: 0 };
  _depsFor = '';
  // Nur die beiden Listen leeren — #deps-list enthält auch die Eingabefelder.
  for (const id of ['deps-pred', 'deps-succ']) { const el = $(id); if (el) el.innerHTML = ''; }
  for (const d of ['pred', 'succ']) { const i = $('dep-input-' + d); if (i) i.value = ''; _depClose(d); }
}

async function loadDeps(taskId) {
  _depsFor = taskId;
  const res = await api('GET', `/api/tasks/${encodeURIComponent(taskId)}/dependencies`);
  if (_depsFor !== taskId) return;                      // Dialog inzwischen anderweitig geöffnet
  if (apiOk(res)) _deps = { ..._deps, ...res };
  _renderDeps();
}

function _depRow(entry, dir) {
  const id = escJs(entry.id);
  const done = !entry.open;
  const st = entry.archived ? t('deps.archived') : tStatus(entry.status);
  return `<li class="dep-row${done ? ' is-done' : ''}">`
    + `<span class="dep-state" title="${esc(st)}">${icon(done ? 'check' : 'hourglass', 13)}</span>`
    + `<span class="dep-title">${esc(entry.title)}`
    + `${entry.customer ? ` <span class="dep-sub">· ${esc(entry.customer)}</span>` : ''}</span>`
    + `<span class="dep-due">${entry.due_date ? esc(fmtDate(entry.due_date)) : '–'}</span>`
    + `<button type="button" class="btn-icon-sm" title="${esc(t('deps.remove'))}" aria-label="${esc(t('deps.remove'))}"`
    + ` data-on-click="depRemove('${id}','${dir}')">${icon('x', 14)}</button></li>`;
}

function _renderDeps() {
  const list = $('deps-list');
  if (!list) return;
  const block = (dir, key, hid) => {
    const items = _deps[key];
    const rows = items.map(e => _depRow(e, dir)).join('');
    const hidden = _deps[hid] ? `<li class="dep-hidden">${esc(t('deps.hidden_n', { n: _deps[hid] }))}</li>` : '';
    return `<ul class="dep-list" aria-label="${esc(t('deps.' + dir + '_label'))}">`
         + (rows || hidden ? rows + hidden : `<li class="dep-none">${esc(t('deps.none_' + dir))}</li>`) + '</ul>';
  };
  $('deps-pred').innerHTML = block('pred', 'predecessors', 'hidden_predecessors');
  $('deps-succ').innerHTML = block('succ', 'successors', 'hidden_successors');
  const open = _deps.predecessors.filter(p => p.open).length;
  const w = $('deps-warn');
  if (w) { w.hidden = !open; w.textContent = open ? t('deps.blocked_note', { n: open }) : ''; }
  const c = _deps.conflicts || {};
  $('deps-replan').hidden = !(c.dates || c.days);
  _renderTaskExtras();
}

/* ── Aufgaben-Suche (Wortanfang zuerst; Titel, Ticket, Kunde, Projekt) ──────── */
function _depCandidates(dir, q) {
  const cur = tasks.find(x => x.id === editing);
  const linked = new Set([editing,
    ..._deps.predecessors.map(p => p.id), ..._deps.successors.map(p => p.id)]);
  const ql = q.trim().toLowerCase();
  const scored = [];
  for (const x of tasks) {
    if (linked.has(x.id) || x.archived) continue;
    if (cur && (x.parent_task_id === cur.id || cur.parent_task_id === x.id)) continue;   // Eltern↔Kind: Server lehnt ab
    const hay = [x.title, x.ticket_id, x.customer, x.project].map(v => (v || '').toLowerCase());
    if (ql && !hay.some(h => h.includes(ql))) continue;
    let s = 0;
    if (ql && hay[0].startsWith(ql)) s -= 4;
    if (cur && x.customer && x.customer === cur.customer) s -= 2;
    if (cur && x.project && x.project === cur.project) s -= 2;
    if (dir === 'pred' && x.status === 'Erledigt') s += 3;      // erledigte Vorgänger sind selten gemeint
    scored.push([s, x]);
  }
  scored.sort((a, b) => a[0] - b[0] || (a[1].title || '').localeCompare(b[1].title || ''));
  return scored.slice(0, 8).map(a => a[1]);
}

function depSuggest(dir) {
  const q = $('dep-input-' + dir).value;
  const items = _depCandidates(dir, q);
  _depSugg[dir] = items;
  _depActive[dir] = items.length ? 0 : -1;
  const box = $('dep-suggest-' + dir);
  if (!q.trim() && !items.length) { _depClose(dir); return; }
  box.innerHTML = items.length
    ? items.map((x, i) => `<button type="button" role="option" id="dep-opt-${dir}-${i}" aria-selected="${i === 0}"`
        + `${i === 0 ? ' class="active"' : ''} data-on-mousedown="event.preventDefault()"`
        + ` data-on-click="depPick('${dir}','${escJs(x.id)}')">${esc(x.title)}`
        + `<span class="dep-sub"> · ${esc([x.customer, x.project].filter(Boolean).join(' / ') || tStatus(x.status))}</span></button>`).join('')
    : `<div class="customer-suggest-empty">${esc(t('deps.no_match'))}</div>`;
  box.classList.remove('hidden');
  $('dep-input-' + dir).setAttribute('aria-expanded', 'true');
}

function _depClose(dir) {
  const box = $('dep-suggest-' + dir);
  if (box) { box.classList.add('hidden'); box.innerHTML = ''; }
  const inp = $('dep-input-' + dir);
  if (inp) inp.setAttribute('aria-expanded', 'false');
  _depSugg[dir] = []; _depActive[dir] = -1;
}

function depKey(e, dir) {
  const n = _depSugg[dir].length;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    if (!n) { depSuggest(dir); return; }
    e.preventDefault();
    _depActive[dir] = (_depActive[dir] + (e.key === 'ArrowDown' ? 1 : -1) + n) % n;
    $('dep-suggest-' + dir).querySelectorAll('button').forEach((b, i) => {
      b.classList.toggle('active', i === _depActive[dir]);
      b.setAttribute('aria-selected', String(i === _depActive[dir]));
    });
  } else if (e.key === 'Enter') {
    if (n && _depActive[dir] >= 0) { e.preventDefault(); depPick(dir, _depSugg[dir][_depActive[dir]].id); }
  } else if (e.key === 'Escape' && n) {
    e.stopPropagation(); _depClose(dir);
  }
}

async function depPick(dir, otherId) {
  if (!editing) return;
  _depClose(dir);
  $('dep-input-' + dir).value = '';
  const body = dir === 'pred' ? { predecessor_id: otherId } : { successor_id: otherId };
  const res = await api('POST', `/api/tasks/${encodeURIComponent(editing)}/dependencies`, body);
  if (!apiOk(res)) {
    const key = { cycle: 'deps.err_cycle', duplicate: 'deps.err_duplicate', self: 'deps.err_self',
                  parent_child: 'deps.err_parent_child' }[res.code];
    _showModalMsg(key ? t(key) : t('deps.err_generic', { msg: apiErr(res) }));
    return;
  }
  _hideModalMsg();
  await loadDeps(editing);
  loadAll();                                    // Zähler/Badges auf den Karten
}

async function depRemove(otherId, dir) {
  if (!editing) return;
  const res = await api('DELETE', `/api/tasks/${encodeURIComponent(editing)}/dependencies/${encodeURIComponent(otherId)}?as=${dir === 'succ' ? 'succ' : 'pred'}`);
  if (!reportFail(res, 'deps.err_generic')) return;
  await loadDeps(editing);
  loadAll();
}

/* ── Nachfolger neu planen (Vorschau → Übernehmen) ──────────────────────────
   Beim normalen Speichern rückt der Server die Kette selbst nach. Dieser Dialog ist für
   Bestand, der schon vor der Verkettung falsch lag. Betrifft es nur die Tagesplanung,
   gibt es keine Termine auszuwählen — dann wird direkt neu verteilt. */
let _dc = null;     // { id, due, oldDue, moves, hidden }

async function replanSuccessors() {
  const taskId = editing;
  if (!taskId) return;
  const url = `/api/tasks/${encodeURIComponent(taskId)}/dependencies`;
  const res = await api('POST', `${url}/preview`, {});
  if (!reportFail(res, 'deps.err_generic')) return;
  if (!(res.moves || []).length) {
    const done = await api('POST', `${url}/apply`, {});
    if (!reportFail(done, 'deps.err_generic')) return;
    showToast(t('deps.days_done'), 'ok');
    await loadAll();
    if (editing === taskId) await loadDeps(taskId);
    return;
  }
  _dc = { id: taskId, hidden: res.hidden || 0, moves: res.moves };
  const task = tasks.find(x => x.id === taskId);
  $('dc-who').textContent = task ? task.title : '';
  $('dc-msg').hidden = true;
  $('dc-intro').textContent = t('deps.cascade_intro', { n: res.moves.length });
  $('dc-rows').innerHTML = res.moves.map((m, i) => `<li class="dc-row">`
    + `<label><input type="checkbox" checked data-id="${esc(m.id)}" data-on-change="_dcSync()">`
    + `<span class="dc-title">${esc(m.title)}`
    + `${m.customer ? ` <span class="dep-sub">· ${esc(m.customer)}</span>` : ''}</span></label>`
    + `<span class="dc-dates">${esc(fmtDate(m.old_due))} → <b>${esc(fmtDate(m.new_due))}</b></span>`
    + `<span class="dep-sub dc-via">${m.via ? esc(t('deps.cascade_via', { title: m.via })) : ''}</span></li>`).join('');
  $('dc-hidden').textContent = _dc.hidden ? t('deps.hidden_n', { n: _dc.hidden }) : '';
  _dcSync();
  $('depcascade-backdrop').classList.remove('hidden');
  $('dc-confirm').focus();
}

function _dcSync() {
  const n = $('dc-rows').querySelectorAll('input:checked').length;
  $('dc-confirm').disabled = !n;
}

function closeDepCascade() {
  $('depcascade-backdrop').classList.add('hidden');
  _dc = null;
}

async function dcConfirm() {
  if (!_dc) return;
  const ids = [...$('dc-rows').querySelectorAll('input:checked')].map(i => i.dataset.id);
  $('dc-confirm').disabled = true;
  const res = await api('POST', `/api/tasks/${encodeURIComponent(_dc.id)}/dependencies/apply`,
                        { task_ids: ids });
  if (!apiOk(res)) { $('dc-msg').textContent = apiErr(res); $('dc-msg').hidden = false; $('dc-confirm').disabled = false; return; }
  const taskId = _dc.id, _dcMoves = _dc.moves;
  closeDepCascade();
  showToast(t('deps.cascade_done', { n: res.tasks_updated }) +
            (res.conflicts?.length ? ' ' + t('deps.cascade_conflicts', { n: res.conflicts.length }) : ''),
            res.conflicts?.length ? undefined : 'ok');
  await loadAll();
  if (editing !== taskId) return;
  // Die eigene Frist kann mitgerückt sein: nachziehen, ohne andere offene Eingaben zu verlieren
  const own = _dcMoves.find(m => m.id === taskId && ids.includes(m.id));
  const cur = tasks.find(x => x.id === taskId);
  if (own && cur) { $('modal-due').value = cur.due_date || ''; _modalBaseUpdated = cur.updated_at; }
  await loadDeps(taskId);
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('depcascade-backdrop') && !$('depcascade-backdrop').classList.contains('hidden')) {
    e.stopPropagation(); closeDepCascade();
  }
}, true);
