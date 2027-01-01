/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Wiederkehrende Aufgaben (series.py): Abschnitt „Wiederkehrend" im Aufgabendialog, Terminliste,
   Kennzeichen auf Karten. Termine, Fälligkeit und mitlaufendes Budget rechnet der Server. */

let _seriesSaved = null;       // Regel der geöffneten Aufgabe (null = keine Serie)
let _seriesReq = 0, _seriesTimer = 0;
let _seriesItems = [];

const _SERIES_FIELDS = { freq: 'sr-freq', weekday: 'sr-weekday', hours: 'sr-hours', start_date: 'sr-start',
  end_mode: 'sr-end-mode', end_date: 'sr-end-date', count: 'sr-count', on_absence: 'sr-absence', budget_mode: 'sr-budget' };

function _seriesDay(weekday, style) {
  return new Date(2024, 0, Number(weekday)).toLocaleDateString(_locale(), { weekday: style || 'long' });   // 1.1.2024 = Montag
}

/* „wöchentlich · Montag · 1 h" */
function seriesText(s) {
  return `${t('series.freq_' + s.freq)} · ${_seriesDay(s.weekday)} · ${fmtHours(s.hours)} h`;
}

function seriesBadgeHtml(task) {
  const s = task.series;
  if (!task.recurring || !s) return '';
  const tip = [seriesText(s), t('series.progress', { done: s.done, total: s.total }),
               s.next ? t('series.next', { date: fmtDate(s.next) }) : t('series.over'),
               s.unbooked ? t('series.unbooked', { n: s.unbooked }) : '',
               s.short ? t('series.short', { date: s.reach ? fmtDate(s.reach) : '—' }) : ''].filter(Boolean).join(' · ');
  return `<span class="est-badge series-badge${s.short ? ' over' : ''}" title="${esc(tip)}">${icon('repeat', 12)}${esc(t('series.progress', { done: s.done, total: s.total }))}</span>`;
}

/* Termine einer Serie stehen fest: Ziehen und „+1 Woche" gibt es für sie nicht. */
function seriesFixed(task) {
  if (!task || !task.recurring) return false;
  showToast(t('series.fixed'));
  return true;
}

/* ── Aufgabendialog ──────────────────────────────────────────────────────── */
function initSeries(task) {
  const heute = _isoDay(new Date());
  _seriesSaved = task && task.recurring && task.series ? task.series : null;
  _seriesItems = [];
  $('sr-weekday').innerHTML = [1, 2, 3, 4, 5, 6, 7].map(n => `<option value="${n}">${esc(_seriesDay(n))}</option>`).join('');
  const wt = (new Date().getDay() + 6) % 7 + 1;
  const s = _seriesSaved || { freq: 'weekly', weekday: wt > 5 ? 1 : wt, hours: 1, start_date: heute, end_mode: 'project',
                              end_date: '', count: 10, on_absence: 'skip', budget_mode: 'running' };
  for (const [key, id] of Object.entries(_SERIES_FIELDS)) $(id).value = s[key] || '';
  if (!s.count) $('sr-count').value = 10;
  $('modal-series').checked = !!_seriesSaved;
  $('series-section').style.display = task?.parent_task_id ? 'none' : '';
  $('sr-preview').textContent = '';
  $('sr-items').innerHTML = '';
  $('sr-items').style.display = 'none';
  _renderSeries();
  if (_seriesSaved) _loadSeries(task.id);
}

function _seriesOn() { return $('modal-series').checked; }

function seriesCollect() {
  if (!_seriesOn()) return _seriesSaved ? null : undefined;      // null = Serie beenden
  const out = {};
  for (const [key, id] of Object.entries(_SERIES_FIELDS)) out[key] = $(id).value;
  out.hours = parseFloat(out.hours) || 0;
  out.count = parseInt(out.count, 10) || 0;
  out.quota_hours = parseFloat($('modal-estimate').value) || 0;
  return out;
}

/* Felder ein-/ausblenden; was die Serie selbst führt, ist im Dialog gesperrt. */
function _renderSeries() {
  const on = _seriesOn(), running = on && $('sr-budget').value === 'running';
  $('sr-fields').style.display = on ? '' : 'none';
  $('sr-end-date-group').style.display = $('sr-end-mode').value === 'date' ? '' : 'none';
  $('sr-count-group').style.display = $('sr-end-mode').value === 'count' ? '' : 'none';
  $('modal-due').disabled = on;
  $('modal-estimate').readOnly = running;
  $('modal-remaining-group').style.display = !editing || on ? 'none' : '';
  if (editing) $('deps-section').style.display = on ? 'none' : '';
  _renderTaskExtras();
  if (!on) $('sr-preview').textContent = '';
}

function seriesChanged() {
  if (_seriesOn() && !editing && $('modal-role').value === 'inbox') _seriesOwner();
  _renderSeries();
  clearTimeout(_seriesTimer);
  if (_seriesOn()) _seriesTimer = setTimeout(_previewSeries, 250);
}

/* Zuständig ist in der Regel die Projektleitung. */
async function _seriesOwner() {
  const cust = customers.find(c => c.name === $('modal-customer').value.trim());
  const name = $('modal-project').value;
  if (!cust || !name) return;
  const list = await api('GET', `/api/project-master?customer_id=${encodeURIComponent(cust.id)}`);
  const owner = apiOk(list) ? (list.find(p => p.name === name) || {}).owner_role : '';
  if (!owner || !_seriesOn() || $('modal-role').value !== 'inbox' || !$('modal-role').querySelector(`option[value="${CSS.escape(owner)}"]`)) return;
  $('modal-role').value = owner;
  _updateModalTeam();
  seriesChanged();
}

async function _previewSeries() {
  const req = ++_seriesReq;
  const rule = seriesCollect();
  if (!rule) return;
  const quota = rule.budget_mode === 'quota';
  if (quota && !rule.quota_hours) rule.budget_mode = 'running';      // Umfang schon vor der Stundeneingabe zeigen
  // Bestehende Serie: die Vorschau nennt, was ab heute noch kommt
  if (_seriesSaved && rule.end_mode === 'count') rule.count = Math.max(1, rule.count - _seriesItems.filter(i => i.past).length);
  const res = await api('POST', '/api/series/preview', { series: rule, role: $('modal-role').value,
    customer: $('modal-customer').value.trim(), project: $('modal-project').value });
  if (req !== _seriesReq || !_seriesOn()) return;
  const el = $('sr-preview');
  el.classList.toggle('over', !apiOk(res));
  if (!apiOk(res)) { el.textContent = apiErr(res); return; }
  const parts = [t(_seriesSaved ? 'series.preview_rest' : 'series.preview',
                   { n: res.count, last: fmtDate(res.last), h: fmtHours(res.hours) })];
  if (res.dropped) parts.push(t('series.preview_dropped', { n: res.dropped }));
  if (quota && rule.budget_mode === 'quota') parts.push(res.short ? t('series.short', { date: res.reach ? fmtDate(res.reach) : '—' }) : t('series.enough'));
  else if (!quota && !_seriesSaved && res.project_rest !== null) {
    parts.push(t(res.hours <= res.project_rest ? 'series.fits' : 'series.exceeds', { h: fmtHours(Math.max(0, res.project_rest)) }));
  }
  el.textContent = parts.join(' ');
  if (!quota && !_seriesSaved) { $('modal-estimate').value = res.hours; updateBudgetInfo(); }
}

/* ── Terminliste ─────────────────────────────────────────────────────────── */
async function _loadSeries(taskId) {
  const res = await api('GET', `/api/tasks/${taskId}/series`);
  if (editing !== taskId) return;
  if (!apiOk(res)) { $('sr-preview').textContent = apiErr(res); return; }
  _showSeriesItems(res);
}

function _showSeriesItems(res) {
  _seriesItems = res.items;
  const s = res.series;
  if (s) {
    $('sr-preview').classList.toggle('over', !!s.short);
    $('sr-preview').textContent = [t('series.progress', { done: s.done, total: s.total }) + '.',
      s.last ? t('series.until', { date: fmtDate(s.last) }) : '',
      s.unbooked ? t('series.unbooked', { n: s.unbooked }) + '.' : '',
      s.budget_mode === 'quota' ? (s.short ? t('series.short', { date: s.reach ? fmtDate(s.reach) : '—' }) : t('series.enough')) : ''].filter(Boolean).join(' ');
  }
  $('sr-items').style.display = res.items.length ? '' : 'none';
  const ro = currentUser.read_only, heute = _isoDay(new Date());
  $('sr-items').innerHTML = `<summary>${esc(t('series.dates'))}</summary><ul class="series-list">${res.items.map(i => {
    const tag = new Date(i.date + 'T00:00:00').toLocaleDateString(_locale(), { weekday: 'short' }) + ' ' + fmtDate(i.date);
    const off = i.state !== 'planned';
    const state = i.booked ? t('series.st_booked', { h: fmtHours(i.booked) })
      : off ? t(i.state === 'cancelled' ? 'series.st_cancelled' : 'series.st_' + i.reason)
      : i.past ? t('series.st_open')
      : i.date !== i.slot_date ? t('series.st_moved', { date: fmtDate(i.slot_date) }) : '';
    const id = escJs(i.id);
    const acts = ro ? '' : off
      ? (i.state === 'cancelled' ? `<button type="button" class="btn-ghost-sm" data-on-click="seriesSetState('${id}', 'planned')">${esc(t('series.restore'))}</button>` : '')
      : (i.date <= heute && !i.booked ? `<button type="button" class="btn-ghost-sm" data-on-click="seriesBook('${id}')">${esc(t('series.book'))}</button>` : '')
        + (i.booked ? '' : `<button type="button" class="btn-ghost-sm" data-on-click="seriesEdit('${id}')">${esc(t('series.edit'))}</button>
           <button type="button" class="btn-ghost-sm" data-on-click="seriesSetState('${id}', 'cancelled')">${esc(t('series.cancel'))}</button>`);
    return `<li class="${off ? 'is-off' : ''}" data-occ="${esc(i.id)}"><span class="series-day">${esc(tag)}</span><span>${esc(fmtHours(i.hours))} h</span><span class="series-state">${esc(state)}</span><span class="series-acts">${acts}</span></li>`;
  }).join('')}</ul>`;
}

function seriesEdit(id) {
  const i = _seriesItems.find(x => x.id === id);
  const li = document.querySelector(`#sr-items [data-occ="${CSS.escape(id)}"]`);
  if (!i || !li) return;
  li.innerHTML = `<input type="date" id="sr-occ-date" value="${esc(i.date)}" aria-label="${esc(t('series.date'))}">
    <input type="number" id="sr-occ-hours" min="0.25" max="24" step="0.25" value="${esc(i.hours)}" aria-label="${esc(t('series.hours'))}">
    <button type="button" class="btn-ghost-sm" data-on-click="seriesSaveEdit('${escJs(id)}')">${esc(t('series.apply'))}</button>`;
  $('sr-occ-date').focus();
}

function seriesSaveEdit(id) {
  _patchSeries(id, { date: $('sr-occ-date').value, hours: $('sr-occ-hours').value.replace(',', '.') });
}

function seriesSetState(id, state) { _patchSeries(id, { state }); }

async function _patchSeries(id, body) {
  const taskId = editing;
  const res = await api('PATCH', `/api/tasks/${taskId}/series/${id}`, body);
  if (!apiOk(res)) { _showModalMsg(apiErr(res)); return; }
  _hideModalMsg();
  await seriesReload();
  if (editing !== taskId) return;
  _showSeriesItems(res);
  const task = tasks.find(x => x.id === taskId);
  if (task) $('modal-due').value = task.due_date || '';
}

/* Board und Kalender nach einer Änderung an den Terminen auffrischen */
async function seriesReload() {
  _calSchedReset();
  await loadAll();
}

/* Zeit zu einem Termin erfassen: Tag und Dauer sind vorausgefüllt. */
function seriesBook(id) {
  const i = _seriesItems.find(x => x.id === id);
  if (i) bookAppointment(editing, i.date, i.hours);
}

function bookAppointment(taskId, date, hours) {
  openTimeTracking(taskId);
  const role = (tasks.find(x => x.id === taskId) || {}).role;
  if (!currentUser.employee_role && employees[role]) $('time-employee').value = role;
  $('time-date').value = date;
  $('time-hours').value = hours;
}

/* Klick auf einen Termin im Kalender: bis heute → Zeit erfassen, künftige → Aufgabe öffnen. */
function openSeriesDay(taskId, date, hours) {
  const task = tasks.find(x => x.id === taskId);
  if (!task || !task.recurring || currentUser.read_only || date > _isoDay(new Date())) return false;
  bookAppointment(taskId, date, hours);
  return true;
}

document.addEventListener('change', e => {
  if (e.target && ['modal-role', 'modal-project', 'modal-customer'].includes(e.target.id) && _seriesOn()) seriesChanged();
});
