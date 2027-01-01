/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Go-Live festlegen (Dialog #golive-backdrop) ─────────────────────────────
   Gemeinsam für Stammdaten → Projekte und die Projektplan-Kopfleiste.

   Ablauf: Termine ändern → POST …/golive/preview (schreibt nichts) zeigt, welche
   Meilenstein- und Aufgabentermine mitziehen und was danach hinter dem Go-Live
   läge → „Übernehmen" schickt genau die angehakten Zeilen an …/golive/apply.
   Der Server schreibt jede Frist per bedingtem UPDATE; was sich seit der Vorschau
   geändert hat, kommt als Konflikt zurück statt überschrieben zu werden.

   Zeilenarten (vom Server, db.golive_plan):
     derived — Termin folgt dem Go-Live (Meilenstein = Go-Live − Abstand, Aufgabe =
               Meilensteintermin), vorbelegt;
     shifted — von Hand gesetzter Termin, um denselben Abstand verschoben wie der
               Go-Live (Option „relativ verschieben"), vorbelegt;
     manual  — von Hand gesetzter Meilenstein, Angebot des berechneten Termins, nicht
               vorbelegt.
   Termine in der Vergangenheit (`past`) sind nie vorbelegt. Wer einen Meilenstein
   ab- oder anhakt, bekommt eine neue Vorschau — die Aufgaben folgen dem tatsächlich
   gewählten Meilensteintermin. */

let _gl = null;        // { pid, onDone, orig, plan, msSel:Set|null, taskSel:Set, opts }
let _glRun = 0;        // Laufzähler: verwirft Antworten nach Schließen/neuer Vorschau

function openGoLive(project, opts) {
  if (!project || !project.id) return;
  _gl = { pid: project.id, onDone: (opts || {}).onDone || null, plan: null,
          orig: { go_live: project.go_live || '', go_live_wish: project.go_live_wish || '' },
          msSel: null, taskSel: new Set(), touchedTasks: false,
          opts: { shift: true, reschedule: true, mail: false } };
  $('gl-who').textContent = [opts?.customer, project.name].filter(Boolean).join(' · ');
  $('gl-wish').value = project.go_live_wish || '';
  $('gl-live').value = project.go_live || '';
  _glMsg('');
  $('gl-summary').innerHTML = '';
  $('gl-options').innerHTML = '';
  $('gl-rebaseline').classList.add('hidden');
  $('gl-preview').innerHTML = `<p class="pv-empty">${esc(t('common.loading'))}</p>`;
  $('golive-backdrop').classList.remove('hidden');
  _glPreview();
}

function closeGoLive() {
  $('golive-backdrop').classList.add('hidden');
  _glRun++;
  _gl = null;
}

function _glMsg(text) {
  const el = $('gl-msg');
  el.textContent = text || '';
  el.hidden = !text;
}

function _glBody() {
  const body = { go_live_wish: $('gl-wish').value || '', go_live: $('gl-live').value || '',
                 shift_manual: _gl.opts.shift };
  if (_gl.msSel) body.milestone_ids = [..._gl.msSel];
  return body;
}

async function _glPreview() {
  if (!_gl) return;
  const run = ++_glRun;
  $('gl-confirm').disabled = true;
  const res = await api('POST', `/api/project-master/${encodeURIComponent(_gl.pid)}/golive/preview`, _glBody());
  if (run !== _glRun || !_gl) return;
  if (!apiOk(res)) { _glMsg(apiErr(res)); return; }
  _glMsg('');
  _gl.plan = res;
  if (!_gl.msSel) _gl.msSel = new Set(res.milestones.filter(m => m.suggest).map(m => m.id));
  // Aufgaben: Vorbelegung des Servers — außer der Benutzer hat schon einzeln gewählt
  const ids = new Set(res.tasks.map(r => r.id));
  if (!_gl.touchedTasks) _gl.taskSel = new Set(res.tasks.filter(r => r.suggest).map(r => r.id));
  else _gl.taskSel = new Set([..._gl.taskSel].filter(id => ids.has(id)));
  _glRender();
  $('gl-confirm').disabled = false;
}

/* Neuer Termin = neue Vorbelegung. Die Auswahl gilt nur für die Vorschau, zu der sie
   gehört — sonst hinge an einer ersten, leeren Vorschau (Termin unverändert) eine
   leere Meilenstein-Auswahl, die nach dem Verschieben alles abgewählt ließe. */
function _glDatesChanged() {
  if (!_gl) return;
  _gl.msSel = null;
  _gl.touchedTasks = false;
  _glPreview();
}

function _glSetOpt(key, on) {
  if (!_gl) return;
  _gl.opts[key] = on;
  if (key === 'shift') _glDatesChanged();   // ändert die Zeilen selbst → neue Vorbelegung
}

function _glToggleMs(id, on) {
  if (!_gl) return;
  on ? _gl.msSel.add(id) : _gl.msSel.delete(id);
  _glPreview();
}

function _glToggleTask(id, on) {
  if (!_gl) return;
  _gl.touchedTasks = true;
  on ? _gl.taskSel.add(id) : _gl.taskSel.delete(id);
}

function _glDateCell(oldIso, newIso) {
  return `<span class="gl-old">${oldIso ? esc(fmtDate(oldIso)) : '—'}</span>
          <span class="gl-arrow" aria-hidden="true">→</span>
          <b>${esc(fmtDate(newIso))}</b>`;
}

function _glOffsetText(n) {
  if (n === null || n === undefined) return '—';
  if (!n) return t('golive.offset_zero');
  return n > 0 ? t('golive.offset_val', { n }) : t('golive.offset_after', { n: -n });
}

// Kennzeichen je Zeile: wie kommt der neue Termin zustande, liegt er in der Vergangenheit?
function _glTags(r) {
  const tags = [];
  if (r.kind === 'shifted') tags.push(`<span class="gl-tag gl-tag-shift">${esc(t('golive.kind_shifted'))}</span>`);
  if (r.kind === 'manual') tags.push(`<span class="gl-tag">${esc(t('golive.manual'))}</span>`);
  if (r.past) tags.push(`<span class="gl-tag gl-tag-past">${esc(t('golive.past'))}</span>`);
  return tags.length ? ' ' + tags.join(' ') : '';
}

/* Arbeitstage (Mo–Fr) von a (exklusiv) bis b (inklusiv), negativ wenn b vor a —
   ZWILLING: routes._workdays_between (dieselbe Einheit wie Chip und Stammdaten). */
function _glWorkdays(aIso, bIso) {
  let a = new Date(aIso + 'T00:00:00'), b = new Date(bIso + 'T00:00:00'), sign = 1;
  if (b < a) { [a, b] = [b, a]; sign = -1; }
  let n = 0;
  while (a < b) { a.setDate(a.getDate() + 1); if (a.getDay() !== 0 && a.getDay() !== 6) n++; }
  return sign * n;
}

function _glSlip(baseIso, curIso) {
  if (!baseIso || !curIso || baseIso === curIso) return '';
  const days = _glWorkdays(baseIso, curIso);
  if (!days) return '';
  return `<span class="gl-slip${days > 0 ? ' gl-slip-late' : ''}">${days > 0 ? '+' : '−'}${Math.abs(days)} ${esc(t('golive.days_short'))}</span>`;
}

/* Optionen auf der Fläche — Checkbox-Zeilen, der Hinweis in normaler Schreibung
   (die Fläche setzt Labels in Versalien; ein ganzer Satz darin wäre unlesbar). */
function _glRenderOptions() {
  const p = _gl.plan;
  const liveNow = $('gl-live').value || '';
  const liveChanged = liveNow !== _gl.orig.go_live && !!liveNow;
  const opt = (key, label, hint) => `<label class="gl-opt">
      <input type="checkbox"${_gl.opts[key] ? ' checked' : ''} data-on-change="_glSetOpt('${key}', this.checked)">
      <span><span class="gl-opt-label">${esc(label)}</span>${hint ? `<span class="field-hint">${esc(hint)}</span>` : ''}</span></label>`;
  let html = '';
  if (p.delta_days) {
    html += opt('shift', t('golive.opt_shift', { n: (p.delta_days > 0 ? '+' : '−') + Math.abs(p.delta_days) }),
                t('golive.opt_shift_hint'));
  }
  html += opt('reschedule', t('golive.opt_reschedule'), t('golive.opt_reschedule_hint'));
  if (liveChanged && p.has_contact) html += opt('mail', t('golive.opt_mail'), t('golive.opt_mail_hint'));
  $('gl-options').innerHTML = html;
  // „Basisplan neu setzen" ist eine Seitenaktion → Fußzeile links (DESIGN.md Aktions-Platzierung)
  $('gl-rebaseline').classList.toggle('hidden', !(p.baseline || {}).go_live);
}

/* Lage auf der Fläche: Statusmarke (nur bei Handlungsbedarf), Prognose, Puffer,
   Basisplan — gestapelte Zeilen statt einer Punkt-Kette. */
function _glRenderSummary() {
  const p = _gl.plan;
  const s = p.summary || {};
  const b = p.baseline || {};
  const rows = [];
  if (!p.ref) {
    rows.push(`<p class="field-hint">${esc(t('golive.no_ref'))}</p>`);
  } else {
    const mark = statusMarkHtml(s.status, true);
    if (mark) rows.push(`<div class="gl-sum-status">${mark}</div>`);
    if (s.forecast_end) rows.push(`<div class="gl-sum-row"><span>${esc(t('golive.sum_forecast'))}</span><b>${esc(fmtDate(s.forecast_end))}</b></div>`);
    if (s.buffer_days !== null && s.buffer_days !== undefined) {
      rows.push(`<div class="gl-sum-row"><span>${esc(t('golive.sum_buffer'))}</span><b class="${s.buffer_days < 0 ? 'gl-neg' : ''}">${
        esc((s.buffer_days < 0 ? '−' : '') + t('golive.workdays', { n: Math.abs(s.buffer_days) }))}</b></div>`);
    }
  }
  if (b.go_live) {
    rows.push(`<div class="gl-sum-row"><span>${esc(t('golive.col_baseline'))}</span><b>${esc(fmtDate(b.go_live))}</b></div>`
      + `<p class="field-hint">${esc(t('golive.baseline_since', { since: fmtDate((b.set_at || '').slice(0, 10)) }))}</p>`);
  } else if (!_gl.orig.go_live) {
    rows.push(`<p class="field-hint">${esc(t('golive.baseline_first'))}</p>`);
  }
  $('gl-summary').innerHTML = rows.join('');
}

function _glRender() {
  const p = _gl.plan;
  _glRenderSummary();
  _glRenderOptions();

  let html = '';
  if (p.late && p.late.length) {
    html += `<div class="gl-late">${icon('warning', 14)}<div><b>${esc(t('golive.late_head', { n: p.late.length }))}</b>
      <ul>${p.late.slice(0, 8).map(r => `<li>${esc([r.ticket_id, r.title].filter(Boolean).join(' · '))}
        — ${esc(t('golive.forecast', { date: fmtDate(r.forecast) }))}</li>`).join('')}</ul></div></div>`;
  }
  const hasBase = p.milestones.some(m => m.baseline_due);
  if (p.milestones.length) {
    html += `<div class="import-table-wrap gl-table-wrap"><table class="import-table gl-table"><thead><tr>
      <th class="gl-chk"></th><th>${esc(t('golive.col_milestone'))}</th>
      <th>${esc(t('golive.col_offset'))}</th>${hasBase ? `<th>${esc(t('golive.col_baseline'))}</th>` : ''}
      <th>${esc(t('golive.col_date'))}</th></tr></thead><tbody>
      ${p.milestones.map(m => `<tr class="${m.kind === 'manual' ? 'gl-manual' : ''}${m.past ? ' gl-past' : ''}">
        <td class="gl-chk"><input type="checkbox" aria-label="${esc(m.name)}"${_gl.msSel.has(m.id) ? ' checked' : ''}
            data-on-change="_glToggleMs('${escJs(m.id)}', this.checked)"></td>
        <td>${esc(m.name)}${_glTags(m)}</td>
        <td>${esc(_glOffsetText(m.offset_weeks))}</td>
        ${hasBase ? `<td>${m.baseline_due ? esc(fmtDate(m.baseline_due)) + ' ' + _glSlip(m.baseline_due, m.new) : '—'}</td>` : ''}
        <td>${_glDateCell(m.old, m.new)}</td></tr>`).join('')}
      </tbody></table></div>`;
  }
  if (p.tasks.length) {
    html += `<div class="import-table-wrap gl-table-wrap"><table class="import-table gl-table"><thead><tr>
      <th class="gl-chk"></th><th>${esc(t('golive.col_task'))}</th><th>${esc(t('golive.col_date'))}</th></tr></thead><tbody>
      ${p.tasks.map(r => `<tr class="${r.past ? 'gl-past' : ''}">
        <td class="gl-chk"><input type="checkbox" aria-label="${esc(r.title)}"${_gl.taskSel.has(r.id) ? ' checked' : ''}
            data-on-change="_glToggleTask('${escJs(r.id)}', this.checked)"></td>
        <td>${r.ticket_id ? `<span class="gl-ticket">${esc(r.ticket_id)}</span> ` : ''}${r.subtask ? '↳ ' : ''}${esc(r.title)}${_glTags(r)}</td>
        <td>${_glDateCell(r.old, r.new)}</td></tr>`).join('')}
      </tbody></table></div>`;
  }
  if (!p.milestones.length && !p.tasks.length) {
    html += `<p class="pv-empty">${esc(t(p.ref ? 'golive.nothing' : 'golive.nothing_no_ref'))}</p>`;
  }
  if (p.hidden_tasks) html += `<p class="hint">${esc(t('golive.hidden', { n: p.hidden_tasks }))}</p>`;
  $('gl-preview').innerHTML = html;
}

async function glRebaseline() {
  if (!_gl || !confirm(t('golive.rebaseline_confirm'))) return;
  const res = await api('POST', `/api/project-master/${encodeURIComponent(_gl.pid)}/baseline`);
  if (!apiOk(res)) { _glMsg(apiErr(res)); return; }
  showToast(t('golive.rebaseline_done'), 'ok');
  _glPreview();
}

async function glConfirm() {
  if (!_gl || !_gl.plan) return;
  const btn = $('gl-confirm');
  btn.disabled = true;
  const body = { ..._glBody(), milestone_ids: [..._gl.msSel], task_ids: [..._gl.taskSel],
                 reschedule: _gl.opts.reschedule, mail_customer: _gl.opts.mail };
  const res = await api('POST', `/api/project-master/${encodeURIComponent(_gl.pid)}/golive/apply`, body);
  btn.disabled = false;
  if (!apiOk(res)) { _glMsg(apiErr(res)); return; }
  const onDone = _gl.onDone;
  closeGoLive();
  const n = (res.milestones_updated || 0) + (res.tasks_updated || 0);
  showToast(t('golive.saved', { ms: res.milestones_updated || 0, tasks: res.tasks_updated || 0 }), 'ok');
  if (res.baseline_set) showToast(t('golive.baseline_frozen'), 'ok');
  if (res.conflicts && res.conflicts.length) showToast(t('golive.conflicts', { n: res.conflicts.length }));
  // Kunden-Mail: wie überall im Board über den lokalen Mail-Client (kein SMTP)
  if (res.mail && res.mail.to) {
    window.location.href = `mailto:${encodeURIComponent(res.mail.to)}?subject=${encodeURIComponent(res.mail.subject)}`
      + `&body=${encodeURIComponent(res.mail.body)}`;
  }
  if (onDone) await onDone(res.project, n);
  if (n || (res.rescheduled_roles || []).length) loadAll();
}
