/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Persönliche Kalender (calendars.py): Termine in „Meine Aufgaben → Kalender", Termin-Dialog
   (mit Aufgabe verknüpfen / als Aufgabe übernehmen) und Benutzereinstellungen → „Kalender
   verbinden". Termine sind nur Anzeige, nie ziehbar. */

const _calEvCache = {};          // rolle → { t, items, as_of, stale } | 'loading'
const _CAL_EV_TTL = 5 * 60000;
const _CAL_EV_MAX = 2;           // Termine je Tag in der Monatsansicht
let _calEvent = null;            // Termin im Dialog

function _calEvents(role) {
  if (!role || role === 'inbox') return { items: [] };
  const hit = _calEvCache[role];
  if (hit === 'loading') return { items: [] };
  if (!hit || Date.now() - hit.t > _CAL_EV_TTL) {
    _calEvCache[role] = 'loading';
    api('GET', `/api/calendar-events?role=${encodeURIComponent(role)}`).then(res => {
      _calEvCache[role] = { t: Date.now(), items: apiOk(res) && Array.isArray(res.items) ? res.items : [],
                            as_of: res.as_of || '', stale: !!res.stale };
      if (_mtVisible() && _mtSettings().mode === 'calendar') _renderMyTasks();
    });
    if (!hit) return { items: [] };
  }
  return hit;
}

/* Termine eines Tages; Ende ist exklusiv (ganztägig endet 00:00 des Folgetags). */
function _calEventsOn(iso, list) {
  return list.filter(e => e.start.slice(0, 10) <= iso && (e.end > iso + 'T00:00' || e.start.slice(0, 10) === iso));
}

function _calEvTime(e, iso) {
  if (e.all_day) return t('calev.all_day');
  const von = !iso || e.start.slice(0, 10) === iso ? e.start.slice(11) : '00:00';
  const bis = !iso || e.end.slice(0, 10) === iso ? e.end.slice(11) : '24:00';
  return `${von}–${bis}`;
}

function _calEvLabel(e) {
  return e.subject || t(e.private ? 'calev.private' : 'calev.busy');
}

function _calEventsHtml(iso, list, dense) {
  const evs = _calEventsOn(iso, list);
  if (!evs.length) return '';
  const max = dense ? _CAL_EV_MAX : evs.length;
  return evs.slice(0, max).map(e => {
    const zeit = _calEvTime(e, iso);
    const tip = [zeit, _calEvLabel(e), t('calev.st_' + e.status),
                 e.task_id ? t('calev.linked', { task: e.task_title }) : ''].filter(Boolean).join(' · ');
    const cls = `cal-ev cal-ev-${esc(e.status)}${e.task_id ? ' cal-ev-linked' : ''}`;
    const inner = `<em>${esc(dense && !e.all_day ? zeit.slice(0, 5) : zeit)}</em><span>${esc(_calEvLabel(e))}</span>`;
    return e.manage && !currentUser.read_only
      ? `<button type="button" class="${cls}" data-cal-ev="${esc(e.uid)}" title="${esc(tip)}" aria-label="${esc(tip)}">${inner}</button>`
      : `<div class="${cls}" title="${esc(tip)}">${inner}</div>`;
  }).join('') + (evs.length > max ? `<div class="cal-sched-more">${esc(t('calev.more', { n: evs.length - max }))}</div>` : '');
}

/* Liegt ab heute mehr Planung auf dem Tag, als er (nach Terminen und Abwesenheit) hergibt? */
function _calOverbooked(iso, emp, role, hours) {
  if (!hours || iso < _mtIsoToday() || !(_netCapWeek(emp) > 0)) return 0;
  const wt = ((new Date(iso + 'T00:00:00').getDay() + 6) % 7) + 1;
  const satz = _netCapWeek(emp) / _workDays(emp).length;
  const frei = !_workDays(emp).includes(wt) || _holidayDates(emp, holidays).has(iso);
  const abw = _absencesFor(role);
  const cap = frei ? 0 : Math.max(0, satz * (1 - _absenceFactor(iso, abw)) - _calendarLossSum(emp, abw, iso, iso));
  return hours > cap + 0.05 ? hours - cap : 0;
}

/* ── Termin-Dialog ───────────────────────────────────────────────────────── */
function openCalendarEvent(uid) {
  const role = _mtSettings().role;
  const e = (_calEvents(role).items || []).find(x => x.uid === uid);
  if (!e) return;
  _calEvent = { ...e, role };
  $('calev-title').textContent = _calEvLabel(e);
  $('calev-when').textContent = `${fmtDate(e.start.slice(0, 10))} · ${_calEvTime(e)} · ${t('calev.st_' + e.status)}`;
  $('calev-state').textContent = e.task_id ? t('calev.linked', { task: e.task_title })
    : e.own ? t('calev.own') : t('calev.hint');
  // Vorschlag: Aufgaben, deren Kunde im Betreff steht, zuerst — gewählt wird von Hand
  const betreff = (e.subject || '').toLowerCase();
  const open = tasks.filter(x => x.role === role && x.status !== 'Erledigt' && x.status !== 'Zurückgestellt')
    .sort((a, b) => (a.title || '').localeCompare(b.title || '', _locale()));
  const passt = x => (x.customer || '').length > 2 && betreff.includes(x.customer.toLowerCase());
  const opt = x => `<option value="${esc(x.id)}"${x.id === e.task_id ? ' selected' : ''}>${esc([x.ticket_id, x.title, x.customer].filter(Boolean).join(' · '))}</option>`;
  const vor = open.filter(passt), rest = open.filter(x => !passt(x));
  $('calev-task').innerHTML = `<option value="">${esc(t('calev.choose'))}</option>`
    + (vor.length ? `<optgroup label="${esc(t('calev.suggested'))}">${vor.map(opt).join('')}</optgroup>` : '')
    + rest.map(opt).join('');
  $('calev-series-row').style.display = e.series ? 'flex' : 'none';
  $('calev-series').checked = false;
  $('calev-unlink').style.display = e.task_id ? '' : 'none';
  $('calev-create').style.display = e.task_id ? 'none' : '';
  $('calev-msg').hidden = true;
  $('calev-backdrop').classList.remove('hidden');
}

function closeCalendarEvent() {
  $('calev-backdrop').classList.add('hidden');
  _calEvent = null;
}

function _calEvError(text) {
  $('calev-msg').textContent = text;
  $('calev-msg').hidden = false;
}

async function _calEvLink(taskId, series) {
  const e = _calEvent;
  const res = await api('POST', '/api/calendar-links', { role: e.role, uid: e.uid, series, task_id: taskId });
  if (!apiOk(res)) { _calEvError(apiErr(res)); return false; }
  if (employees[e.role]) employees[e.role].calendar_loss = res.calendar_loss;
  delete _calEvCache[e.role];
  closeCalendarEvent();
  _calSchedReset();
  await loadAll();      // eine verknüpfte Serie übernimmt Tage und Dauer des Kalenders
  return true;
}

function linkCalendarEvent() {
  const id = $('calev-task').value;
  if (!id) { _calEvError(t('calev.choose')); return; }
  _calEvLink(id, $('calev-series').checked);
}

function unlinkCalendarEvent() { _calEvLink('', false); }

/* Als Aufgabe übernehmen: Aufwand = Termindauer. Eine ganze Serie wird zur wiederkehrenden Aufgabe
   bis zum letzten abgerufenen Termin; nur bei täglichen Serien bleibt es bei der Summe. */
async function createTaskFromEvent() {
  const e = _calEvent, series = $('calev-series').checked;
  const heute = _mtIsoToday();
  const due = series ? e.series_last || e.start.slice(0, 10) : e.start.slice(0, 10);
  $('calev-create').disabled = true;
  const body = { title: _calEvLabel(e), role: e.role, due_date: due < heute ? heute : due,
                 estimated_hours: Math.min(1000, (series ? e.series_hours : e.hours) || 0) };
  if (series && e.series_freq && e.hours >= 0.25) {
    body.series = { freq: e.series_freq, weekday: (new Date(e.start).getDay() + 6) % 7 + 1, hours: e.hours,
                    start_date: e.start.slice(0, 10) < heute ? heute : e.start.slice(0, 10), end_mode: 'date', end_date: due };
  }
  const task = await api('POST', '/api/tasks', body);
  $('calev-create').disabled = false;
  if (!apiOk(task)) { _calEvError(apiErr(task)); return; }
  const ok = await _calEvLink(task.id, series);
  if (ok) openModal(task.id);
}

/* ── Benutzereinstellungen → Kalender verbinden ──────────────────────────── */
function _calKind(kind) { return t('calcon.kind_' + kind); }

function _calConnState(c) {
  const stand = c.last_ok_at ? t('calcon.as_of', { d: new Date(c.last_ok_at).toLocaleString(_locale(), { dateStyle: 'short', timeStyle: 'short' }) }) : t('calcon.never');
  return c.last_error ? `${stand} · ${c.last_error}` : stand;
}

async function renderCalendarSettings() {
  const box = $('us-calcon');
  const s = await api('GET', '/api/me/calendar');
  if (!apiOk(s)) { box.innerHTML = `<p>${esc(apiErr(s))}</p>`; return; }
  const conns = s.connections.map(c => `<li><span><strong>${esc(_calKind(c.kind))}</strong> ${esc(c.account)}<br>${esc(_calConnState(c))}</span>
      ${c.kind === 'm365_app' ? `<span>${esc(t('calcon.by_admin'))}</span>`
        : `<button type="button" class="btn btn-cancel" data-on-click="disconnectCalendar(${Number(c.id)})">${esc(t('calcon.disconnect'))}</button>`}</li>`).join('');
  const none = !s.microsoft && !s.google && !conns;
  box.innerHTML = `<p>${esc(t(none ? (s.role ? 'calcon.off' : 'calcon.no_role') : 'calcon.intro'))}</p>
    ${conns ? `<ul class="us-conn-list">${conns}</ul>` : ''}
    ${s.microsoft ? `<p><button type="button" class="btn btn-save" data-on-click="connectMicrosoftCalendar()">${esc(t('calcon.ms'))}</button></p>` : ''}
    ${s.google ? `<div class="form-group"><label for="calcon-url">${esc(t('calcon.google_label'))}</label>
      <input id="calcon-url" type="password" autocomplete="off" spellcheck="false" placeholder="https://calendar.google.com/calendar/ical/…">
      <p class="hint">${esc(t('calcon.google_hint'))}</p></div>
      <button type="button" class="btn btn-save" id="calcon-google" data-on-click="connectGoogleCalendar()">${esc(t('calcon.google'))}</button>` : ''}
    <div id="calcon-error" role="alert" class="modal-msg" hidden></div>`;
}

function _calConError(text) {
  $('calcon-error').textContent = text;
  $('calcon-error').hidden = false;
}

async function connectMicrosoftCalendar() {
  const r = await api('POST', '/api/me/calendar/microsoft');
  if (!apiOk(r)) return _calConError(apiErr(r));
  window.location = r.url;
}

async function connectGoogleCalendar() {
  const btn = $('calcon-google');
  btn.disabled = true;
  const r = await api('POST', '/api/me/calendar/google', { url: $('calcon-url').value.trim() });
  btn.disabled = false;
  if (!apiOk(r)) return _calConError(apiErr(r));
  _calConnChanged();
}

async function disconnectCalendar(id) {
  if (!confirm(t('calcon.disconnect_confirm'))) return;
  const r = await api('DELETE', `/api/me/calendar/${id}`);
  if (!apiOk(r)) return _calConError(apiErr(r));
  _calConnChanged();
}

function _calConnChanged() {
  delete _calEvCache[currentUser.employee_role];
  renderCalendarSettings();
  loadAll();
}

/* Rückkehr von der Microsoft-Anmeldung: /?calendar=ok|error */
function _openDeepLinkCalendar() {
  const r = new URLSearchParams(location.search).get('calendar');
  if (!r) return;
  history.replaceState(null, '', location.pathname + location.hash);
  showToast(t(r === 'ok' ? 'calcon.ms_ok' : 'calcon.ms_error'), r === 'ok' ? 'ok' : undefined);
  openUserSettings(false);
  switchUserSettingsSec('calendar');
}
