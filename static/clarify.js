/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Budgetklärung (ADR 0002, Issue #22) ───────────────────────────────────
   Offene Stunden einer Aufgabe = Prognose − Budget. Klären mit Umbuchung (aus dem
   unverteilten Projektbudget oder dem ungenutzten Budget einer anderen Aufgabe desselben
   Projekts), Nachtrag (Auftraggeber gibt frei) und Gewährleistung, auch kombiniert.
   Daten: GET /api/budget-clarifications; Entscheidung: POST /api/tasks/<id>/budget-clarification.
   Das Formular gibt es genau einmal, im Dialog „Budget prüfen und klären" (reviews.js);
   der Überblick der Projektseite (project.js) zeigt nur die Liste und öffnet ihn. */

function _clH(v) {
  return (parseFloat(v) || 0).toLocaleString(_locale(), { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + ' h';
}

/* Liste im Überblick der Projektseite */
function clarifyListHtml(items) {
  if (!items || !items.length) return '';
  const rows = items.map(it => {
    const known = tasks.some(x => x.id === it.id);
    const title = known
      ? `<button type="button" class="link-btn" data-on-click="openModal('${escJs(it.id)}')">${esc(it.title || '—')}</button>`
      : esc(it.title || '—');
    return `<tr><td>${title}${it.adhoc ? ` <span class="clar-tag">${esc(t('clar.adhoc'))}</span>` : ''}</td>
      <td class="time-num">${esc(_clH(it.budget))}</td><td class="time-num">${esc(_clH(it.forecast))}</td>
      <td class="time-num"><b>${esc(_clH(it.open))}</b></td>
      <td class="clar-act">${it.may_decide
        ? `<button type="button" class="btn-ghost-sm" data-on-click="openReviews('c:${escJs(it.id)}')">${esc(t('clar.submit'))}</button>` : ''}</td></tr>`;
  }).join('');
  return `<table class="pp-task-table clar-table"><thead><tr><th>${esc(t('pp.col_title'))}</th>
      <th class="time-num">${esc(t('clar.budget'))}</th><th class="time-num">${esc(t('clar.forecast'))}</th>
      <th class="time-num">${esc(t('clar.open'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    ${items.every(i => i.may_decide) ? '' : `<p class="field-hint">${esc(t('clar.no_right'))}</p>`}`;
}

/* Detail im Dialog: Kennzahlen und die drei Ausgänge. Stunden stehen in EINER Spalte. */
function clarifyDetailHtml(it) {
  const src = it.sources || {}, opt = [];
  if (it.project && src.project_rest > 0.005) {
    opt.push(`<option value="project">${esc(t('clar.from_project', { h: _clH(src.project_rest) }))}</option>`);
  }
  (src.tasks || []).forEach(s =>
    opt.push(`<option value="${esc(s.id)}">${esc(t('clar.from_task', { title: s.title, h: _clH(s.unused) }))}</option>`));
  const row = (id, label, mid, extra = '') => `<div class="clar-row">
      <div class="form-group"><label for="${mid.for || id}">${esc(label)}</label>${mid.html}</div>
      <div class="form-group clar-hours"><label for="${id}">${esc(t('clar.hours'))}</label>
        <input type="number" min="0" step="0.25" id="${id}" aria-label="${esc(label)}: ${esc(t('clar.hours'))}" data-on-input="clarifyPreview()"${extra}></div>
    </div>`;
  const hint = key => ({ html: `<span class="field-hint">${esc(key)}</span>` });
  return `<div class="bn-sums">
      <div><span>${esc(t('clar.budget'))}</span><b>${esc(_clH(it.budget))}</b></div>
      <div><span>${esc(t('clar.forecast'))}</span><b>${esc(_clH(it.forecast))}</b></div>
      <div class="is-over"><span>${esc(t('clar.open'))}</span><b>${esc(_clH(it.open))}</b></div>
    </div>
    <div class="clar-rows">
      ${opt.length ? row('clar-tr', t('clar.transfer'), { for: 'clar-src', html: `<select id="clar-src">${opt.join('')}</select>` }) : ''}
      ${row('clar-add', t('clar.addendum'), hint(t('clar.addendum_hint')))}
      ${row('clar-war', t('clar.warranty'), hint(t('clar.warranty_hint', { h: _clH(it.actual) })), ` max="${esc(it.actual)}"`)}
    </div>
    <p id="clar-rest" class="clar-rest" role="status"></p>`;
}

const _clarNum = id => ($(id) ? parseFloat(String($(id).value).replace(',', '.')) || 0 : 0);

/* Was nach den eingetragenen Stunden noch offen bliebe */
function clarifyPreview() {
  const it = _rvCurrent()?.item, out = $('clar-rest');
  if (!it || !out) return;
  const sum = _clarNum('clar-tr') + _clarNum('clar-add') + _clarNum('clar-war');
  const rest = Math.round((it.open - sum) * 100) / 100;
  out.classList.toggle('is-over', rest < -0.005);
  out.textContent = rest > 0.005 ? t('clar.rest', { h: _clH(rest) })
    : rest < -0.005 ? t('clar.too_much', { h: _clH(-rest) }) : t('clar.covered');
}

async function clarifySubmit(id) {
  const tr = _clarNum('clar-tr');
  const body = { transfers: [], addendum: _clarNum('clar-add'), warranty: _clarNum('clar-war') };
  if (tr > 0) body.transfers.push({ source: $('clar-src').value, hours: tr });
  if (!tr && !body.addendum && !body.warranty) { rvMsg(t('clar.need_hours')); return; }
  const res = await api('POST', `/api/tasks/${encodeURIComponent(id)}/budget-clarification`, body);
  if (!apiOk(res)) { rvMsg(apiErr(res)); return; }
  showToast(res.clarification && res.clarification.open > 0.005
    ? t('clar.partly', { h: _clH(res.clarification.open) }) : t('clar.done'), 'ok');
  await _rvAfterDecision();
  _pvClarifyRefresh();
}
