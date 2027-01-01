/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Abwesenheit melden (Board) ──────────────────────────────────────────────
   Der Dialog #absence-backdrop, mit dem sich jeder Mitarbeiter selbst abwesend
   meldet — Admins für jeden. Die Routen gibt es seit v2.136 (routes.py
   /api/absences, Rechte über _may_edit_absence); bis hierher konnte sie aber nur
   der Admin-Bereich bedienen, Mitarbeiter ohne Adminrecht hatten keine Fläche.

   Rechts zeigt der Dialog, was die Abwesenheit bewirkt: verlorene Arbeitstage,
   verlorene Kapazität und die offenen Aufgaben dieser Person mit Frist im
   Zeitraum. Gerechnet wird mit DENSELBEN Zwillingen wie im Spaltenkopf
   (_absentDaySum / _netCapWeek / _workDays in core.js) — der Dialog nennt also
   genau den Betrag, um den die Pille im Spaltenkopf nach dem Speichern sinkt.
   Die betroffenen Aufgaben kommen rein clientseitig aus dem tasks-Global
   (_absAffected); sind welche betroffen, öffnet sich nach dem Speichern die
   Aktionsliste (absconflicts.js) mit einer Entscheidung je Aufgabe.

   Die Liste unten speist sich aus dem absences-Global, also dem Standardfenster
   des Boards (heute −7 … +120 Tage). Ältere Einträge pflegt der Admin-Bereich. */

let _absEditId = null;

/* Rollen, für die der angemeldete Benutzer melden darf — Spiegel von
   routes._may_edit_absence: Admin alle, sonst nur die eigene. */
function _absAllowedRoles() {
  if (currentUser.is_admin) {
    return Object.entries(employees || {})
      .filter(([role]) => role !== 'inbox')
      .sort((a, b) => (a[1].name || a[0]).localeCompare(b[1].name || b[0], _locale()))
      .map(([role]) => role);
  }
  const own = currentUser.employee_role || '';
  return own && employees[own] ? [own] : [];
}

function _absName(role) {
  return (employees[role] || {}).name || role;
}

/* ── Öffnen / Schließen ─────────────────────────────────────────────────── */
function openAbsence(opts) {
  const o = opts || {};
  const rollen = _absAllowedRoles();
  const sel = $('absd-role');
  sel.innerHTML = rollen.length
    ? rollen.map(r => `<option value="${esc(r)}">${esc(_absName(r))}</option>`).join('')
    : `<option value="">${esc(t('abs.no_employee_short'))}</option>`;
  // Nicht-Admins melden nur für sich — das Feld bleibt sichtbar (man soll sehen,
  // für wen man meldet), ist aber nicht änderbar.
  sel.disabled = !currentUser.is_admin || !rollen.length;

  $('absd-kind').innerHTML = (config.absence_kinds || ['urlaub', 'krank', 'fortbildung', 'sonstiges'])
    .map(k => `<option value="${esc(k)}">${esc(tAbsKind(k))}</option>`).join('');
  $('absd-start-half').innerHTML =
    `<option value="">${esc(t('abs.full_day'))}</option><option value="pm">${esc(t('abs.from_noon'))}</option>`;
  $('absd-end-half').innerHTML =
    `<option value="">${esc(t('abs.full_day'))}</option><option value="am">${esc(t('abs.until_noon'))}</option>`;

  // Eine fremde Abwesenheit, die man nicht ändern darf, öffnet nicht im
  // Bearbeiten-Modus — das Formular stünde sonst auf der eigenen Rolle.
  const vorhanden = o.id ? (absences || []).find(a => a.id === o.id && rollen.includes(a.role)) : null;
  if (vorhanden) {
    _absFill(vorhanden);
  } else {
    const wunsch = o.role && rollen.includes(o.role) ? o.role
                 : rollen.includes(currentUser.employee_role) ? currentUser.employee_role
                 : rollen[0] || '';
    sel.value = wunsch;
    _absResetForm(o.date);
  }
  _absHideMsg();
  $('absence-backdrop').classList.remove('hidden');
  _absRenderSide();
}

function closeAbsence() {
  $('absence-backdrop').classList.add('hidden');
  _absEditId = null;
}

/* Formular auf „neu" setzen — Rolle bleibt stehen, Datum ist heute bzw. der
   übergebene Tag (Kalender: Klick auf einen Tag). */
function _absResetForm(dateIso) {
  _absEditId = null;
  const tag = (typeof dateIso === 'string' && dateIso) ? dateIso : _isoDay(new Date());
  $('absd-from').value = tag;
  $('absd-to').value   = tag;
  $('absd-start-half').value = '';
  $('absd-end-half').value   = '';
  $('absd-kind').value = 'urlaub';
  $('absd-note').value = '';
  _absSyncHalves();
  _absSetMode();
  _absHideMsg();
  _absRenderSide();
}

function _absFill(a) {
  _absEditId = a.id;
  if ([...$('absd-role').options].some(o => o.value === a.role)) $('absd-role').value = a.role;
  $('absd-from').value = a.start_date;
  $('absd-to').value   = a.end_date;
  $('absd-start-half').value = a.start_half || '';
  $('absd-end-half').value   = a.end_half || '';
  _absSyncHalves();
  $('absd-kind').value = a.kind || 'sonstiges';
  $('absd-note').value = a.note || '';
  _absSetMode();
}

function _absSetMode() {
  const edit = !!_absEditId;
  $('absd-title').textContent = t(edit ? 'abs.title_edit' : 'abs.title');
  $('absd-save').textContent  = t(edit ? 'abs.save_edit' : 'abs.save');
  $('absd-delete').classList.toggle('hidden', !edit);
  $('absd-new').classList.toggle('hidden', !edit);
  const kannSpeichern = !!$('absd-role').value;
  $('absd-save').disabled = !kannSpeichern;
}

/* Von nach Bis verschoben (oder umgekehrt): den anderen Rand mitziehen, damit
   nie ein Zeitraum „rückwärts" entsteht. */
function _absOnDates(which) {
  const von = $('absd-from'), bis = $('absd-to');
  if (which === 'from' && von.value && (!bis.value || bis.value < von.value)) bis.value = von.value;
  if (which === 'to' && bis.value && (!von.value || von.value > bis.value)) von.value = bis.value;
  _absSyncHalves();
  _absRenderImpact();
}

/* Bug-Fix: „ab mittags" (Von) + „bis mittags" (Bis) am SELBEN Tag ergeben
   rechnerisch einen ganzen Tag — der Server lehnt genau das ab
   (routes._clean_absence), die beiden Felder kannten sich bisher aber nicht
   und ließen die widersprüchliche Kombination klaglos eintippen. Jetzt
   gegenseitig ausschließend: an einem Einzeltag sperrt eine gewählte Hälfte
   die andere, bis man sie selbst wieder auf „ganzer Tag" zurücksetzt — die
   widersprüchliche Kombination ist damit über die UI gar nicht mehr erreichbar.
   `changed` sagt, welches Feld zuletzt angefasst wurde (gewinnt bei einem
   bereits bestehenden Konflikt, z.B. nach dem Verkürzen eines Zeitraums). */
function _absSyncHalves(changed) {
  const sh = $('absd-start-half'), eh = $('absd-end-half');
  const sameDay = $('absd-from').value && $('absd-from').value === $('absd-to').value;
  if (sameDay && sh.value === 'pm' && eh.value === 'am') {
    if (changed === 'end') sh.value = ''; else eh.value = '';
  }
  sh.disabled = sameDay && eh.value !== '';
  eh.disabled = sameDay && sh.value !== '';
}

function _absStartHalfChanged() { _absSyncHalves('start'); _absRenderImpact(); }
function _absEndHalfChanged()   { _absSyncHalves('end');   _absRenderImpact(); }

/* ── Entwurf aus dem Formular ───────────────────────────────────────────── */
function _absDraft() {
  const von = $('absd-from').value;
  return {
    role:       $('absd-role').value,
    start_date: von,
    end_date:   $('absd-to').value || von,
    start_half: $('absd-start-half').value,
    end_half:   $('absd-end-half').value,
    kind:       $('absd-kind').value,
    note:       $('absd-note').value.trim(),
  };
}

/* Spiegel von routes._clean_absence — der Server prüft trotzdem. */
function _absValidate(d) {
  if (!d.role) return t('abs.no_employee');
  if (!d.start_date || !d.end_date) return t('abs.need_dates');
  if (d.start_date > d.end_date) return t('abs.err_order');
  if (d.start_date === d.end_date && d.start_half === 'pm' && d.end_half === 'am') return t('abs.err_half');
  return '';
}

/* ── Rechte Seite: Auswirkung + bisherige Einträge ──────────────────────── */
function _absRenderSide() {
  _absSetMode();
  _absRenderImpact();
  _absRenderList();
}

function _absRenderImpact() {
  const box = $('absd-impact');
  const d = _absDraft();
  if (!d.role) {
    box.innerHTML = `<p class="abs-hint">${esc(t('abs.no_employee'))}</p>`;
    return;
  }
  const fehler = _absValidate(d);
  if (fehler) { box.innerHTML = `<p class="abs-hint">${esc(fehler)}</p>`; return; }

  const emp   = employees[d.role] || {};
  const tage  = _absenceDelta(emp, [d], d.start_date, d.end_date);
  const woche = _netCapWeek(emp);
  const verlust = woche > 0 ? woche / _workDays(emp).length * tage : 0;

  let kopf = esc(t('abs.impact_days', { n: tage, d: fmtHours(tage) }));
  if (verlust > 0) kopf += ' · ' + esc(t('abs.impact_hours', { h: fmtHours(verlust) }));
  let hinweis = '';
  if (tage === 0) hinweis = `<p class="abs-hint">${esc(t('abs.impact_none'))}</p>`;
  else if (woche <= 0) hinweis = `<p class="abs-hint">${esc(t('abs.impact_nocap'))}</p>`;

  // Überschneidung mit einem bestehenden Eintrag: kein Fehler (der Server deckelt
  // je Tag auf 1,0), aber meist ein Versehen — deshalb benannt.
  const ueber = _absencesFor(d.role).filter(a => a.id !== _absEditId
    && a.start_date <= d.end_date && d.start_date <= a.end_date);
  const ueberHtml = ueber.length
    ? `<p class="abs-warn">${icon('warning', 14)}${esc(t('abs.overlap', { range: _absRange(ueber[0]) }))}</p>` : '';

  // Offene Aufgaben dieser Person mit Frist im Zeitraum. Zurückgestellte zählen
  // auch in der Kapazität nicht — hier also ebenso nicht.
  const betroffen = _absAffected(d).sort((a, b) => a.due_date.localeCompare(b.due_date));
  const liste = betroffen.length
    ? `<ul class="abs-tasks">${betroffen.map(x => `<li>
        <button type="button" class="abs-task" data-on-click="_absOpenTask('${esc(x.id)}')">
          <span class="abs-task-due">${esc(fmtDate(x.due_date))}</span>
          <span class="abs-task-title">${x.ticket_id ? `<span class="abs-task-ticket">${esc(x.ticket_id)}</span> ` : ''}${esc(x.title || '')}</span>
          ${x.customer ? `<span class="abs-task-cust">${esc(x.customer)}</span>` : ''}
        </button></li>`).join('')}</ul>`
    : `<p class="abs-hint">${esc(t('abs.tasks_none'))}</p>`;

  box.innerHTML = `<div class="abs-impact-head">${kopf}</div>${hinweis}${ueberHtml}
    <div class="abs-sub">${esc(t('abs.tasks_title', { n: betroffen.length }))}</div>${liste}`;
}

function _absRange(a) {
  const von = fmtDate(a.start_date) + (a.start_half === 'pm' ? ' ' + t('abs.pm_short') : '');
  const bis = fmtDate(a.end_date) + (a.end_half === 'am' ? ' ' + t('abs.am_short') : '');
  return a.start_date === a.end_date && !a.start_half && !a.end_half ? von
       : a.start_date === a.end_date ? fmtDate(a.start_date) + ' ' + (a.start_half ? t('abs.pm_short') : t('abs.am_short'))
       : `${von} – ${bis}`;
}

function _absRenderList() {
  const box = $('absd-list');
  const role = $('absd-role').value;
  if (!role) { box.innerHTML = ''; return; }
  const heute = _isoDay(new Date());
  const eintraege = _absencesFor(role).filter(a => a.end_date >= heute)
    .sort((a, b) => a.start_date.localeCompare(b.start_date));
  const emp = employees[role] || {};
  const zeilen = eintraege.length
    ? eintraege.map(a => {
        const tage = _absenceDelta(emp, [a], a.start_date, a.end_date);
        const aktiv = a.id === _absEditId ? ' is-editing' : '';
        return `<li class="abs-row${aktiv}">
          <span class="abs-row-range">${esc(_absRange(a))}</span>
          <span class="abs-row-kind">${esc(tAbsKind(a.kind))}</span>
          <span class="abs-row-days">${esc(t('abs.days_short', { d: fmtHours(tage) }))}</span>
          ${a.note ? `<span class="abs-row-note" title="${esc(a.note)}">${esc(a.note)}</span>` : '<span class="abs-row-note"></span>'}
          ${(() => { const n = _absAffected(a).length; return n
            ? `<button type="button" class="abs-row-tasks" data-on-click="_absResolve('${esc(a.id)}')"
                 title="${esc(t('abs.resolve_tt'))}">${esc(t('abs.resolve', { n }))}</button>` : '<span></span>'; })()}
          <button type="button" class="abs-row-btn" data-on-click="_absEdit('${esc(a.id)}')"
            aria-label="${esc(t('abs.edit_al', { range: _absRange(a) }))}" title="${esc(t('abs.edit'))}">${icon('pencil', 14)}</button>
        </li>`;
      }).join('')
    : `<li class="abs-hint">${esc(t('abs.list_none'))}</li>`;
  box.innerHTML = `<div class="abs-sub">${esc(t('abs.list_title', { name: _absName(role) }))}</div>
    <ul class="abs-rows">${zeilen}</ul>`;
}

function _absEdit(id) {
  const a = (absences || []).find(x => x.id === id);
  if (!a) return;
  _absFill(a);
  _absHideMsg();
  _absRenderSide();
  $('absd-from').focus();
}

function _absResolve(id) {
  closeAbsence();
  openAbsConflicts(id, { quiet: false });
}

function _absOpenTask(id) {
  closeAbsence();
  openModal(id);
}

/* ── Schreiben ──────────────────────────────────────────────────────────── */
async function saveAbsenceBoard() {
  const d = _absDraft();
  const fehler = _absValidate(d);
  if (fehler) { _absShowMsg(fehler); return; }
  const btn = $('absd-save');
  btn.disabled = true;
  const res = _absEditId
    ? await api('PUT', `/api/absences/${encodeURIComponent(_absEditId)}`, d)
    : await api('POST', '/api/absences', d);
  btn.disabled = false;
  if (!apiOk(res)) { _absShowMsg(t('abs.err_save', { msg: apiErr(res) })); return; }
  const tage = _absenceDelta(employees[d.role] || {}, [d], d.start_date, d.end_date);
  const savedId = res.id || _absEditId;
  closeAbsence();
  showToast(t('abs.saved', { n: tage, name: _absName(d.role), d: fmtHours(tage) }), 'ok');
  // Kapazität in Spaltenkopf, Auslastung und „Meine Aufgaben" zieht mit dem
  // nächsten loadAll() nach — absences wandert dort mit.
  await loadAll();
  // Fallen Aufgaben in den Zeitraum, geht es direkt mit der Aktionsliste weiter.
  // Ohne Treffer bleibt es still (quiet) — der Toast oben genügt.
  if (savedId && _absAffected(d).length) openAbsConflicts(savedId, { quiet: true });
}

/* Offene, nicht zurückgestellte Aufgaben der Person mit Frist im Zeitraum —
   clientseitiger Spiegel von routes._absence_conflict_rows (dort zusätzlich die
   Prüfung, dass die Abwesenheit an genau diesem Tag greift; hier über
   _absenceFactor ebenso). */
function _absAffected(a) {
  return (tasks || []).filter(x => x.role === a.role && !x.archived
    && x.status !== 'Erledigt' && x.status !== 'Zurückgestellt'
    && x.due_date && x.due_date >= a.start_date && x.due_date <= a.end_date
    && _absenceFactor(x.due_date, [a]) > 0);
}

async function deleteAbsenceBoard() {
  if (!_absEditId) return;
  const a = (absences || []).find(x => x.id === _absEditId);
  if (!confirm(t('abs.del_confirm', { range: a ? _absRange(a) : '' }))) return;
  const res = await api('DELETE', `/api/absences/${encodeURIComponent(_absEditId)}`);
  if (!apiOk(res)) { _absShowMsg(t('abs.err_delete', { msg: apiErr(res) })); return; }
  showToast(t('abs.deleted'), 'ok');
  await loadAll();
  _absResetForm();
}

function _absShowMsg(text) {
  const el = $('absd-msg');
  el.textContent = text;
  el.hidden = false;
}

function _absHideMsg() {
  const el = $('absd-msg');
  if (el) { el.hidden = true; el.textContent = ''; }
}

/* Abwesenheit für eine bestimmte Person melden (Issue #3: statt Objekt-Literal im Handler) */
function openAbsenceForRole(role) {
  return openAbsence({ role });
}
