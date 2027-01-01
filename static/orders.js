/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Auftrag einlesen: E-Mails und Angebot → Aufgaben (Server: orders.py) ────
   Schritte: 1 Dateien + Ziel · 2 Auswertung (Hintergrund, Fenster darf zu) ·
   3 Vorschau mit Abgleich · 4 Ergebnis. Die AI schlägt vor, der Server prüft die
   Belege (`checks`), der Benutzer bestätigt. Auszüge und Namen sind Fremdtext → esc(). */

let _ord = null;            // geladener Import (Serverstand)
let _ordRows = [];          // bearbeitete Zeilen der Vorschau
const _ordKept = {};        // Import-id → bearbeitete Zeilen, solange der Tab offen ist
let _ordUses = {};          // Datei-id → offer|thread|ignore (von Hand gewählt)
let _ordProjects = [];      // Projekte des gewählten Kunden
let _ordTimer = null;
let _ordBusy = false;
let _ordBudget = null;      // {on, hours, replace}

const _ordNum = v => parseFloat(String(v ?? '').replace(',', '.')) || 0;
const _ordH = v => `${(Math.round(v * 100) / 100).toLocaleString(LANG === 'de' ? 'de-DE' : 'en-GB')} h`;

function _ordStep(n) {
  for (const i of [1, 2, 3, 4]) $('ord-step' + i).classList.toggle('hidden', i !== n);
  $('ord-analyze').classList.toggle('hidden', n !== 1);
  $('ord-store').classList.toggle('hidden', n !== 1);
  $('ord-confirm').classList.toggle('hidden', n !== 3);
  $('ord-back').classList.toggle('hidden', n !== 3);
  $('ord-discard').classList.toggle('hidden', n === 4 || !_ord);
  $('ord-close').textContent = t(n === 1 || n === 3 ? 'common.cancel' : 'common.close');
  $('ord-target').classList.toggle('hidden', n === 2 || n === 4);
}

function _ordMsg(text) {
  const el = $('ord-msg');
  el.textContent = text || '';
  el.classList.toggle('hidden', !text);
}

/* Öffnen: preset = {customer, project} aus den Stammdaten, id = Lauf aus der Glocke. */
async function openOrderImport(preset, id) {
  clearTimeout(_ordTimer);
  _ord = null; _ordUses = {}; _ordRows = []; _ordProjects = []; _ordBudget = null; _ordBusy = false;
  $('ord-customer').value = preset?.customer || '';
  $('ord-project').value = preset?.project || '';
  $('ord-text').value = '';
  _ordMsg('');
  _ordStep(1);
  _ordRenderFiles();
  $('orders-backdrop').classList.remove('hidden');
  if (!id) {                                   // angefangener Entwurf (auch aus Outlook)?
    const res = await api('GET', '/api/order-imports/open');
    id = apiOk(res) && res.draft ? res.draft.id : '';
  }
  if (id) await _ordLoad(id);
  await _ordLoadProjects();
}

function closeOrderImport() {
  clearTimeout(_ordTimer);
  if (_ord?.status === 'ready' && _ordRows.length) _ordKept[_ord.id] = _ordRows;
  $('orders-backdrop').classList.add('hidden');
  loadBell();
}

async function _ordLoad(id) {
  const res = await api('GET', `/api/order-imports/${encodeURIComponent(id)}`);
  if (!apiOk(res)) { _ordMsg(apiErr(res)); _ordStep(1); return; }
  _ordApply(res);
}

function _ordApply(res) {
  const fresh = !_ord || _ord.id !== res.id || _ord.status !== res.status;
  _ord = res;
  if (!$('ord-customer').value && res.customer) $('ord-customer').value = res.customer;
  if (!$('ord-project').value && res.project) $('ord-project').value = res.project;
  clearTimeout(_ordTimer);
  if (res.status === 'running' || res.status === 'writing') {
    _ordStep(2);
    $('ord-progress').textContent = res.total ? t('ord.progress', { done: res.analyzed, total: res.total }) : t('ord.starting');
    _ordTimer = setTimeout(() => { if (!$('orders-backdrop').classList.contains('hidden')) _ordLoad(res.id); }, 2000);
  } else if (res.status === 'ready') {
    if (fresh || !_ordRows.length) _ordTakeRows();
    _ordStep(3);
    _ordRenderReview();
    if (fresh) _ordLoadProjects();
  } else if (res.status === 'done') {
    _ordDone({ tasks: res.result?.tasks || 0, customer: res.customer, project: res.project });
  } else {
    _ordStep(1);
    _ordRenderFiles();
    if (res.status === 'error') _ordMsg(res.error === 'stale' ? t('ord.stale') : (res.error || t('ord.failed')));
  }
}

/* ── Schritt 1: Dateien ─────────────────────────────────────────────────────── */

const _ordSize = b => b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${fmtNum(b / 1048576, 1, 1)} MB`;

function _ordUse(f) {
  if (_ordUses[f.id]) return _ordUses[f.id];
  if (f.error && f.error !== 'limit') return 'ignore';
  return f.id === _ord.suggested_offer ? 'offer' : f.use;
}

function _ordRenderFiles() {
  const files = _ord?.files || [];
  $('ord-files').innerHTML = files.map(f => {
    const bad = f.error && f.error !== 'limit';
    const sub = [_ordSize(f.size), f.meta.date ? fmtDate(f.meta.date.slice(0, 10)) : '',
      f.meta.from_name || f.meta.from_addr || '', f.meta.pages ? t('ord.pages', { n: f.meta.pages }) : ''].filter(Boolean).join(' · ');
    const use = _ordUse(f);
    const opt = v => `<option value="${v}"${use === v ? ' selected' : ''}>${esc(t('ord.use_' + v))}</option>`;
    return `<li class="ord-file${f.parent_id ? ' is-child' : ''}${bad ? ' is-bad' : ''}">
      ${icon(f.kind === 'eml' || f.kind === 'msg' ? 'mail' : 'fileText', 15)}
      <span class="ord-file-name"><b>${esc(f.name)}</b><span class="field-hint">${esc(sub)}</span>
        ${f.error ? `<span class="ord-file-err">${esc(t('ord.err_' + f.error))}</span>` : f.meta.truncated ? `<span class="ord-file-err">${esc(t('ord.truncated'))}</span>` : ''}</span>
      ${bad ? '' : `<select aria-label="${esc(t('ord.use_al', { name: f.name }))}" data-on-change="_ordSetUse('${escJs(f.id)}', this.value)">${opt('offer')}${opt('thread')}${opt('ignore')}</select>`}
      <button type="button" class="btn-icon-sm" title="${esc(t('ord.remove_file'))}" aria-label="${esc(t('ord.remove_file'))}: ${esc(f.name)}" data-on-click="_ordRemoveFile('${escJs(f.id)}')">${icon('x', 14)}</button>
    </li>`;
  }).join('');
  const host = _ord?.ai_host;
  $('ord-ai').textContent = !files.length ? '' : host ? t('ord.ai_host', { host }) : t('ord.ai_off');
  $('ord-analyze').disabled = _ordBusy || !files.length || !host;
  $('ord-store').disabled = _ordBusy || !files.length;
  $('ord-discard').classList.toggle('hidden', !_ord);
}

function _ordSetUse(id, use) { _ordUses[id] = use; }

async function _ordUpload(fileList, text) {
  if (_ordBusy || (!fileList?.length && !text)) return;
  _ordMsg('');
  const fd = new FormData();
  for (const f of fileList || []) fd.append('files', f);
  if (text) fd.append('text', text);
  if (_ord) fd.append('import_id', _ord.id);
  _ordBusy = true;
  $('ord-drop').classList.add('is-busy');
  _ordRenderFiles();
  let res = {}, status = 0;
  try {
    const r = await fetch('/api/order-imports', { method: 'POST', body: fd });
    status = r.status;
    if (status === 401) { window.location = '/login'; return; }
    res = await r.json();
  } catch { /* Meldung unten */ }
  _ordBusy = false;
  $('ord-drop').classList.remove('is-busy');
  if (status === 200 && res.id) {
    if (text) $('ord-text').value = '';
    const problems = res.problems || [];
    _ord = null;                              // Serverstand vollständig übernehmen
    _ordApply({ ...res, status: 'draft' });
    _ordLoadProjects();
    if (problems.length) _ordMsg(problems.join(' '));
  } else {
    _ordRenderFiles();
    _ordMsg(res.error || t('ord.upload_failed'));
  }
}

async function _ordRemoveFile(id) {
  const res = await api('DELETE', `/api/order-imports/${encodeURIComponent(_ord.id)}/files/${encodeURIComponent(id)}`);
  if (!apiOk(res)) { _ordMsg(apiErr(res)); return; }
  _ord = { ...res, status: 'draft' };
  _ordRenderFiles();
}

async function _ordLoadProjects() {
  const c = customers.find(x => x.name.toLowerCase() === $('ord-customer').value.trim().toLowerCase());
  const res = c ? await api('GET', `/api/project-master?customer_id=${encodeURIComponent(c.id)}`) : [];
  _ordProjects = Array.isArray(res) ? res.filter(p => currentUser.can_plan || (p.owner_role && p.owner_role === currentUser.employee_role)) : [];
  _ordTargetChanged();
}

function _ordProject() {
  const n = $('ord-project').value.trim().toLowerCase();
  return _ordProjects.find(p => p.name.toLowerCase() === n);
}

function _ordTargetChanged() {
  const name = $('ord-project').value.trim();
  const known = customers.some(c => c.name.toLowerCase() === $('ord-customer').value.trim().toLowerCase());
  $('ord-target-hint').textContent = $('ord-customer').value.trim() && !known ? t('ord.customer_unknown')
    : known && name && !_ordProject() ? t(currentUser.can_plan ? 'ord.project_new' : 'ord.project_own') : '';
  if (_ord?.status === 'ready') _ordRenderReview();
}

async function orderAnalyze(retry) {
  if (!_ord || _ordBusy) return;
  const text = $('ord-text').value.trim();
  if (!retry && text) { await _ordUpload(null, text); if (!_ord) return; }   // Eingefügtes nie vergessen
  _ordMsg('');
  const uses = Object.fromEntries((_ord.files || []).map(f => [f.id, retry ? f.use : _ordUse(f)]));
  if (retry) _ordKept[_ord.id] = _ordRows;
  const res = await api('POST', `/api/order-imports/${encodeURIComponent(_ord.id)}/analyze`, retry ? { retry: true }
    : { uses, customer: $('ord-customer').value.trim(), project: $('ord-project').value.trim() });
  if (!apiOk(res)) { _ordMsg(apiErr(res)); return; }
  await _ordLoad(_ord.id);
  loadBell();
}

/* ── Schritt 3: Vorschau ────────────────────────────────────────────────────── */

/* Serverzeilen übernehmen; was der Benutzer schon geändert hat, bleibt. Unbelegtes bei
   Absprachen steht auf „bitte wählen", nicht stumm auf „weglassen". */
function _ordTakeRows() {
  const kept = new Map((_ordKept[_ord.id] || []).filter(r => r._edited).map(r => [r.id, r]));
  _ordRows = _ord.rows.map(r => kept.get(r.id)
    || { ...r, action: r.kind === 'offer' ? 'task' : (r.selected ? r.action : '') });
  if (!_ordBudget) {
    const c = _ord.compare;
    _ordBudget = { on: false, hours: c.stated ?? (c.read || ''), replace: false };
  }
}

const _ordActive = r => r.kind === 'offer' ? r.selected : ['task', 'request'].includes(r.action);

function _ordPlace(r) {
  const p = r.place || {};
  if (!p.file_name) return t('ord.no_place');
  return [p.mail && p.date ? t('ord.mail_of', { date: fmtDate(p.date) }) : p.file_name,
    p.page ? t('ord.page', { n: p.page }) : '', p.sheet || ''].filter(Boolean).join(' · ');
}

function _ordRowHtml(r, i) {
  const ref = r.ref ? _ordRows.find(x => x.id === r.ref) : null;
  const opts = r.kind === 'offer' ? ''
    : [['', 'ord.act_choose'], ...(ref ? [['note', 'ord.act_note']] : []), ['task', 'ord.act_task'], ['request', 'ord.act_request'], ['skip', 'ord.act_skip']]
      .map(([v, k]) => `<option value="${v}"${r.action === v ? ' selected' : ''}>${esc(t(k))}</option>`).join('');
  const unit = r.unit === 'days' ? t('ord.unit_days', { n: r.quantity }) : r.hours || r.kind !== 'offer' ? '' : t('ord.unit_' + r.unit);
  const marks = [
    ...(r.checks || []).map(c => `<span class="ord-mark is-warn">${esc(t('ord.check_' + c))}</span>`),
    r.optional ? `<span class="ord-mark">${esc(t('ord.optional'))}</span>` : '',
    unit ? `<span class="ord-mark">${esc(unit)}</span>` : '',
  ].join('');
  const al = k => `aria-label="${esc(t(k))}: ${esc(r.title)}"`;
  return `<tr class="${r.kind === 'offer' ? (r.selected ? '' : 'is-off') : (r.action === 'skip' ? 'is-off' : '')}">
    <td class="ord-c-sel">${r.kind === 'offer' ? `<input type="checkbox" ${al('ord.col_take')}${r.selected ? ' checked' : ''} data-on-change="_ordEdit(${i}, 'selected', this.checked)">` : ''}</td>
    <td class="ord-c-title">
      <input type="text" maxlength="300" value="${esc(r.title)}" ${al('ord.col_title')} data-on-change="_ordEdit(${i}, 'title', this.value)">
      ${ref && r.action === 'note' ? `<div class="ord-ref">${esc(t('ord.adds_to', { title: ref.title }))}</div>` : ''}
      <details${r._open ? ' open' : ''} data-on-toggle="_ordRowOpen(${i}, this.open)"><summary>${esc(_ordPlace(r))}${marks}</summary>
        ${r.quote ? `<blockquote>${esc(r.quote)}</blockquote>` : ''}
        <textarea rows="3" placeholder="${esc(t('ord.col_desc'))}" ${al('ord.col_desc')} data-on-change="_ordEdit(${i}, 'description', this.value)">${esc(r.description)}</textarea>
      </details>
    </td>
    <td class="ord-c-act">${opts ? `<select class="${r.action ? '' : 'is-open'}" ${al('ord.col_action')} data-on-change="_ordEdit(${i}, 'action', this.value)">${opts}</select>` : esc(t('ord.act_task'))}</td>
    <td class="ord-c-h">${r.action === 'note' ? '' : `<input type="number" min="0" max="1000" step="0.25" value="${r.hours || ''}" ${al('ord.col_hours')} data-on-change="_ordEdit(${i}, 'hours', this.value)">`}</td>
    <td class="ord-c-d"><input type="date" value="${esc(r.due_date || '')}" ${al('ord.col_due')} data-on-change="_ordEdit(${i}, 'due_date', this.value)"></td>
  </tr>`;
}

function _ordEdit(i, key, value) {
  _ordRows[i][key] = key === 'hours' ? _ordNum(value) : value;
  _ordRows[i]._edited = true;
  _ordMsg('');
  const focus = document.activeElement?.getAttribute('aria-label');
  _ordRenderReview();
  if (focus) [...$('ord-rows').querySelectorAll('[aria-label]')].find(x => x.getAttribute('aria-label') === focus)?.focus();
}

function _ordRenderReview() {
  const c = _ord.compare;
  const offer = _ordRows.map((r, i) => [r, i]).filter(([r]) => r.kind === 'offer');
  const extra = _ordRows.map((r, i) => [r, i]).filter(([r]) => r.kind !== 'offer');
  const sum = _ordRows.filter(_ordActive).reduce((s, r) => s + _ordNum(r.hours), 0);
  const open = extra.filter(([r]) => !r.action).length;
  const proj = _ordProject();
  const old = proj?.budget_hours ?? null;
  const b = _ordBudget;
  const after = b.on ? _ordNum(b.hours) : old;
  const row = (k, v, note, cls) => `<tr${cls ? ` class="${cls}"` : ''}><td>${esc(t(k))}</td><td class="time-num">${esc(v)}</td><td>${note || ''}</td></tr>`;
  const warn = s => `<span class="ord-mark is-warn">${esc(s)}</span>`;
  $('ord-compare').innerHTML = `<table class="time-table ord-compare">
    ${c.has_offer ? row('ord.cmp_stated', c.stated === null ? '–' : _ordH(c.stated), c.stated === null ? esc(t('ord.cmp_no_total')) : '') : ''}
    ${c.has_offer ? row('ord.cmp_read', _ordH(c.read), c.diff ? warn(t(c.diff > 0 ? 'ord.cmp_missing' : 'ord.cmp_more', { h: _ordH(Math.abs(c.diff)) })) : c.diff === 0 ? esc(t('ord.cmp_match')) : '') : ''}
    ${c.without_hours ? row('ord.cmp_without', String(c.without_hours), esc(t('ord.cmp_without_hint'))) : ''}
    ${row('ord.cmp_selected', _ordH(sum), esc(t('ord.cmp_tasks', { n: _ordRows.filter(_ordActive).length })))}
    ${c.has_offer ? row('ord.cmp_extra', String(c.extra), open ? warn(t('ord.cmp_open', { n: open })) : '') : open ? row('ord.cmp_undecided', String(open), '') : ''}
    ${row('ord.cmp_budget', `${old === null ? '–' : _ordH(old)} → ${after === null ? '–' : _ordH(after)}`, after !== null && sum > after ? warn(t('ord.cmp_over')) : '', 'ord-cmp-last')}
  </table>`;
  $('ord-errors').innerHTML = _ord.errors.length ? `<div class="ord-errors" role="alert"><b>${esc(t('ord.blocks_failed', { n: _ord.errors.length }))}</b>
    <ul>${_ord.errors.map(e => `<li>${esc(e.label)}: ${esc(e.error)}</li>`).join('')}</ul>
    <button type="button" class="btn btn-ghost" data-on-click="orderAnalyze(true)">${icon('refresh', 14)}${esc(t('ord.retry'))}</button></div>` : '';
  const head = `<thead><tr><th><span class="visually-hidden">${esc(t('ord.col_take'))}</span></th><th>${esc(t('ord.col_title'))}</th><th>${esc(t('ord.col_action'))}</th><th>${esc(t('ord.col_hours'))}</th><th>${esc(t('ord.col_due'))}</th></tr></thead>`;
  const group = (k, list) => list.length ? `<tr class="ord-group"><th colspan="5" scope="rowgroup">${esc(t(k))}</th></tr>${list.map(([r, i]) => _ordRowHtml(r, i)).join('')}` : '';
  const notes = extra.filter(([r]) => r.ref), news = extra.filter(([r]) => !r.ref);
  $('ord-rows').innerHTML = _ordRows.length
    ? `<table class="import-table ord-table">${head}<tbody>${group('ord.grp_offer', offer)}${group('ord.grp_notes', notes)}${group(c.has_offer ? 'ord.grp_extra' : 'ord.grp_mail', news)}</tbody></table>`
    : `<p class="pv-empty">${esc(t('ord.nothing'))}</p>`;
  $('ord-budget').innerHTML = !currentUser.can_plan ? '' : `
    <label class="dir-check"><input type="checkbox"${b.on ? ' checked' : ''} data-on-change="_ordBudgetSet('on', this.checked, true)"> ${esc(t('ord.set_budget'))}</label>
    <input type="number" min="0" max="100000" step="0.5" value="${esc(String(b.hours))}" aria-label="${esc(t('pm.budget'))}"${b.on ? '' : ' disabled'} data-on-change="_ordBudgetSet('hours', this.value, true)"> h
    ${b.on && old !== null && old !== _ordNum(b.hours) ? `<label class="dir-check ord-replace"><input type="checkbox"${b.replace ? ' checked' : ''} data-on-change="_ordBudgetSet('replace', this.checked)"> ${esc(t('ord.replace_budget', { h: _ordH(old) }))}</label>` : ''}`;
  const n = _ordRows.filter(_ordActive).length;
  $('ord-confirm').textContent = n ? t('ord.confirm_n', { n }) : t('ord.store');
}

async function orderConfirm(filesOnly) {
  if (!_ord || _ordBusy) return;
  _ordMsg('');
  if (filesOnly && $('ord-text').value.trim()) await _ordUpload(null, $('ord-text').value.trim());
  const customer = $('ord-customer').value.trim(), project = $('ord-project').value.trim();
  if (!customer || !project) { _ordMsg(t('ord.need_target')); $(customer ? 'ord-project' : 'ord-customer').focus(); return; }
  const rows = filesOnly ? [] : _ordRows.map(r => ({
    id: r.id, title: r.title, description: r.description, due_date: r.due_date || '',
    hours: r.action === 'note' ? 0 : _ordNum(r.hours),
    action: r.kind === 'offer' && !r.selected ? 'skip' : r.action,
  }));
  if (rows.some(r => !r.action)) { _ordMsg(t('ord.decide', { n: rows.filter(r => !r.action).length })); $('ord-rows').querySelector('select.is-open')?.focus(); return; }
  _ordBusy = true;
  $('ord-confirm').disabled = $('ord-store').disabled = true;
  const res = await api('POST', `/api/order-imports/${encodeURIComponent(_ord.id)}/confirm`, {
    customer, project, rows,
    ...(!filesOnly && _ordBudget?.on ? { set_budget: true, budget_hours: _ordBudget.hours, replace_budget: !!_ordBudget.replace } : {}),
  });
  _ordBusy = false;
  $('ord-confirm').disabled = $('ord-store').disabled = false;
  if (!apiOk(res)) { _ordMsg(apiErr(res)); return; }
  delete _ordKept[_ord.id];
  _ordDone(res);
  await Promise.all([loadAll(), loadBell()]);
}

function _ordDone(res) {
  _ordStep(4);
  const b = res.budget;
  $('ord-result').innerHTML = `<p><b>${esc(res.tasks ? t('ord.done_n', { n: res.tasks }) : t('ord.done_files'))}</b></p>
    <p>${esc([res.customer, res.project].filter(Boolean).join(' · '))}${b && b.budget !== null && b.budget !== undefined ? ` · ${esc(t('ord.done_budget', { budget: _ordH(b.budget), rest: _ordH(b.remaining) }))}` : ''}</p>
    <p class="field-hint">${esc(t(res.tasks ? 'ord.done_hint' : 'ord.done_files_hint'))}</p>`;
}

async function orderDiscard() {
  if (!_ord || !confirm(t('ord.discard_ask'))) return;
  const res = await api('DELETE', `/api/order-imports/${encodeURIComponent(_ord.id)}`);
  if (!apiOk(res)) { _ordMsg(apiErr(res)); return; }
  delete _ordKept[_ord.id];
  _ord = null; _ordRows = [];
  closeOrderImport();
}

function orderBack() {
  if (_ordRows.some(r => r._edited) && !confirm(t('ord.back_ask'))) return;
  delete _ordKept[_ord.id];
  _ordRows = []; _ordBudget = null;
  for (const f of _ord.files) _ordUses[f.id] ??= f.use;
  _ord.status = 'draft';
  _ordStep(1);
  _ordRenderFiles();
}

/* ── Dateien am Projekt (Stammdaten → Projekte) ─────────────────────────────── */

async function loadProjectFiles(pid) {
  const res = await api('GET', `/api/project-master/${encodeURIComponent(pid)}/files`);
  const box = $('pm-files');
  if (!box || box.dataset.pid !== pid) return;
  if (!apiOk(res)) { box.innerHTML = ''; return; }
  box.innerHTML = res.files.length ? `<ul class="ord-files">${res.files.map(f => `
    <li class="ord-file${f.parent_id ? ' is-child' : ''}">${icon(f.kind === 'eml' || f.kind === 'msg' ? 'mail' : 'fileText', 15)}
      <span class="ord-file-name"><a href="/api/project-files/${encodeURIComponent(f.id)}" download>${esc(f.name)}</a>
        <span class="field-hint">${esc([_ordSize(f.size), fmtDate(f.created_at.slice(0, 10)), f.created_by].filter(Boolean).join(' · '))}</span></span>
      ${currentUser.read_only ? '' : `<button type="button" class="btn-icon-sm" title="${esc(t('ord.delete_file'))}" aria-label="${esc(t('ord.delete_file'))}: ${esc(f.name)}" data-on-click="deleteProjectFile('${escJs(f.id)}', '${escJs(pid)}', '${escJs(f.name)}')">${icon('trash', 14)}</button>`}
    </li>`).join('')}</ul>` : `<p class="pm-empty">${esc(t('ord.no_files'))}</p>`;
}

async function deleteProjectFile(id, pid, name) {
  if (!confirm(t('ord.delete_file_ask', { name }))) return;
  const res = await api('DELETE', `/api/project-files/${encodeURIComponent(id)}`);
  if (!apiOk(res)) { showToast(apiErr(res)); return; }
  loadProjectFiles(pid);
}

/* ── Quelle im Aufgabendialog ───────────────────────────────────────────────── */

async function loadTaskSources(task) {
  const box = $('sources-section');
  box.style.display = 'none';
  if (task?.created_via !== 'angebot') return;
  const res = await api('GET', `/api/tasks/${encodeURIComponent(task.id)}/sources`);
  if (editing !== task.id || !apiOk(res) || !res.sources.length) return;
  $('sources-list').innerHTML = res.sources.map(s => {
    const place = [s.place.date ? fmtDate(s.place.date) : '', s.place.page ? t('ord.page', { n: s.place.page }) : '', s.place.sheet || ''].filter(Boolean).join(' · ');
    const name = s.file_id ? `<a href="/api/project-files/${encodeURIComponent(s.file_id)}" download>${esc(s.file_name)}</a>` : esc(s.file_name || '–');
    return `<li>${icon(s.place.mail ? 'mail' : 'fileText', 14)}<span>${name}${place ? ` <span class="field-hint">${esc(place)}</span>` : ''}
      ${s.quote ? `<blockquote>${esc(s.quote)}</blockquote>` : ''}</span></li>`;
  }).join('');
  box.style.display = '';
}

/* ── Verdrahtung ────────────────────────────────────────────────────────────── */

(function () {
  const drop = $('ord-drop'), input = $('ord-input');
  input.addEventListener('change', () => { const f = [...input.files]; input.value = ''; _ordUpload(f); });
  for (const ev of ['dragenter', 'dragover']) drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('is-over'); });
  for (const ev of ['dragleave', 'drop']) drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('is-over'); });
  drop.addEventListener('drop', e => _ordUpload([...(e.dataTransfer?.files || [])]));
  // Neben die Fläche fallen gelassen: sonst öffnet der Browser die Datei statt der App
  for (const ev of ['dragover', 'drop']) $('orders-backdrop').addEventListener(ev, e => e.preventDefault());
  attachCustomerSuggest('ord-customer', 'ord-customer-box', {
    names: () => customers.map(c => c.name), onPick: _ordLoadProjects, onInput: _ordLoadProjects });
  attachCustomerSuggest('ord-project', 'ord-project-box', {
    names: () => _ordProjects.filter(p => !p.done).map(p => p.name), onPick: _ordTargetChanged, onInput: _ordTargetChanged });
})();

/* Vorschau bearbeiten ohne Inline-Zuweisungen (Issue #3) */
function _ordRowOpen(i, open) { if (_ordRows[i]) _ordRows[i]._open = open; }
function _ordBudgetSet(field, value, rerender) {
  _ordBudget[field] = value;
  if (rerender) _ordRenderReview();
}
