/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Dialog „Budget prüfen und klären": offene Budgetklärungen (clarify.js) und überbuchte Zeiten.
   Einstieg über die Glocke (aibell.js _bellBudgetHtml, zählt dort mit) und die Projektseite.
   Aufbau nach DESIGN.md „Farbfläche + Inhalt": links die Fälle, rechts der gewählte Fall, die
   Entscheidung in der Fußzeile. Überbuchung: OK · Gewährleistung · Zeit aufteilen. */
let _reviews = [];
let _clarify = [];   // offene Budgetklärungen, die dieser Benutzer entscheiden darf
let _rvSel = '';     // gewählter Fall: 'c:<Aufgabe>' | 'r:<Zeiteintrag>'
let _rvShown = '';   // zuletzt gezeichneter Stand — der 60-s-Takt löscht so keine Eingaben

async function loadReviews() {
  const [res, cl] = await Promise.all([
    api('GET', '/api/reviews'),
    api('GET', '/api/budget-clarifications').catch(() => null),
  ]);
  if (!apiOk(res) || !Array.isArray(res?.reviews)) return;
  _reviews = res.reviews;
  _clarify = cl && apiOk(cl) && Array.isArray(cl.items) ? cl.items.filter(i => i.may_decide) : [];
  _bellBadge();
  if (!$('bell-menu').classList.contains('hidden')) _bellRender();
  if (!$('review-backdrop').classList.contains('hidden')) renderReviews();
}

/* Alle offenen Fälle in Anzeigereihenfolge */
function budgetCases() {
  return _clarify.map(i => ({ key: 'c:' + i.id, kind: 'clar', item: i, title: i.title, customer: i.customer, project: i.project, hours: i.open }))
    .concat(_reviews.map(r => ({ key: 'r:' + r.id, kind: 'review', item: r, title: r.task_title, customer: r.task_customer, project: r.task_project, hours: r.hours })));
}

function _rvCurrent() { return budgetCases().find(c => c.key === _rvSel) || null; }

function openReviews(key) {
  _rvSel = key || '';
  _rvShown = '';
  $('review-backdrop').classList.remove('hidden');
  renderReviews();
}

function closeReviews() { $('review-backdrop').classList.add('hidden'); }

function selectReview(key) {
  _rvSel = key;
  renderReviews();
  document.querySelector('#review-nav [aria-current="true"]')?.focus();   // die Liste wurde neu gezeichnet
}

function rvMsg(text) {
  const el = $('review-msg');
  el.hidden = !text;
  el.textContent = text || '';
}

function _revHM(m) { return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'); }
function _revMin(hhmm) { const [h, m] = String(hhmm).split(':').map(Number); return h * 60 + m; }
function _revWarranty(r) { return r.activity_type === (config.activity_type_warranty || 'Gewährleistung'); }

function renderReviews() {
  const cases = budgetCases();
  if (!cases.some(c => c.key === _rvSel)) _rvSel = cases.length ? cases[0].key : '';
  const cur = _rvCurrent();
  const state = JSON.stringify([_rvSel, cases]);
  if (state === _rvShown) return;
  const same = _rvShown && JSON.stringify(JSON.parse(_rvShown)[1].find(c => c.key === _rvSel)) === JSON.stringify(cur)
    && JSON.parse(_rvShown)[0] === _rvSel;
  _rvShown = state;

  const group = (kind, label) => {
    const list = cases.filter(c => c.kind === kind);
    return list.length ? `<div class="rv-group">${esc(label)}</div>${list.map(c => `
      <button type="button" class="mask-nav-item rv-case" data-on-click="selectReview('${escJs(c.key)}')"${c.key === _rvSel ? ' aria-current="true"' : ''}>
        <span class="rv-case-body"><span class="rv-case-title">${esc(c.title || t('bell.untitled'))}</span>
          <span class="rv-case-sub">${esc([c.customer, c.project].filter(Boolean).join(' · ') || t('bell.no_customer'))}</span></span>
        <span class="rv-case-h">${esc(_clH(c.hours))}</span></button>`).join('')}` : '';
  };
  $('review-nav').innerHTML = group('clar', t('clar.title')) + group('review', t('review.title'));
  $('review-panel').style.display = cases.length ? '' : 'none';
  if (same) return;   // gleicher Fall, gleicher Stand: Eingaben stehen lassen

  rvMsg('');
  $('review-modal').dataset.help = cur && cur.kind === 'clar' ? 'budget.clarification' : 'review.overbooking';
  const close = `<button type="button" class="btn btn-cancel" data-on-click="closeReviews()">${esc(t('common.close'))}</button>`;
  if (!cur) {
    $('review-body').innerHTML = `<p class="rv-empty">${esc(t('review.empty'))}</p>`;
    $('review-foot').innerHTML = `<div class="spacer"></div>${close}`;
    return;
  }
  const it = cur.item, id = escJs(it.id), clar = cur.kind === 'clar', taskId = clar ? it.id : it.task_id;
  const sub = [cur.customer, cur.project, clar ? it.ticket_id : it.task_ticket].filter(Boolean).join(' · ');
  $('review-body').innerHTML = `<div class="bn-head"><b>${esc(cur.title || t('bell.untitled'))}</b>${
      clar && it.adhoc ? ` <span class="clar-tag">${esc(t('clar.adhoc'))}</span>` : ''}
      <div class="bn-sub">${esc(sub)}</div></div>` + (clar ? clarifyDetailHtml(it) : _reviewDetailHtml(it));
  const open = `<button type="button" class="btn btn-ghost" data-on-click="_rvOpenTask('${escJs(taskId)}')">${esc(t('bell.budget_open_task'))}</button>`;
  $('review-foot').innerHTML = clar
    ? `${open}<div class="spacer"></div>${close}
       <button type="button" class="btn btn-save" data-on-click="clarifySubmit('${id}')">${esc(t('clar.submit'))}</button>`
    : `${open}${_revWarranty(it) ? '' : `<button type="button" class="btn btn-ghost" data-on-click="reviewDecide('${id}','warranty')">${esc(t('review.warranty'))}</button>`}
       <div class="spacer"></div>${close}
       <button type="button" class="btn btn-save" data-on-click="reviewDecide('${id}','ok')">${esc(t('review.ok'))}</button>`;
  if (clar) clarifyPreview();
}

function _reviewDetailHtml(r) {
  const fact = (label, val) => `<dt>${esc(label)}</dt><dd>${esc(val || '–')}</dd>`;
  return `<dl class="rv-facts">
      ${fact(t('bell.budget_col_who'), r.who)}
      ${fact(t('bell.budget_col_date'), `${fmtDate(r.entry_date)}, ${r.start_time}–${r.end_time} (${_clH(r.hours)})`)}
      ${fact(t('bell.budget_col_type'), _revWarranty(r) ? t('review.type_warranty') : t('review.type_standard'))}
      ${fact(t('review.booking_text'), r.text)}
      ${fact(t('review.reason'), r.over_budget_reason)}
      ${r.review_ai_comment ? fact(t('review.ai'), r.review_ai_comment) : ''}
    </dl>
    ${_revWarranty(r) ? '' : `<div class="rv-split">
      <div class="form-group clar-hours"><label for="rv-w">${esc(t('review.warranty_hours'))}</label>
        <input type="number" min="0" step="0.25" id="rv-w" data-on-input="reviewPreview()"></div>
      <button type="button" class="btn btn-ghost" data-on-click="reviewDecide('${escJs(r.id)}','split')">${esc(t('review.split'))}</button>
      <span class="field-hint" id="rv-preview" role="status"></span>
    </div>`}`;
}

function _rvOpenTask(id) { closeReviews(); openModal(id); }

function reviewPreview() {
  const r = _rvCurrent()?.item, out = $('rv-preview');
  if (!r || !out) return;
  const w = Math.floor((parseFloat($('rv-w').value.replace(',', '.')) || 0) * 4 + 0.5) / 4;
  const total = Number(r.hours);
  if (!(w > 0 && w < total)) { out.textContent = ''; return; }
  const h1 = Math.round((total - w) * 100) / 100;
  const s = _revMin(r.start_time), mid = s + Math.round(h1 * 60);
  out.textContent = `${t('review.billable')}: ${_clH(h1)} (${r.start_time}–${_revHM(mid)}) · ` +
                    `${t('review.type_warranty')}: ${_clH(w)} (${_revHM(mid)}–${r.end_time})`;
}

async function reviewDecide(id, action) {
  const body = { action };
  if (action === 'split') {
    body.warranty_hours = $('rv-w').value;
    if (!String(body.warranty_hours).trim()) { rvMsg(t('review.need_hours')); return; }
  }
  const res = await api('POST', `/api/time-entries/${encodeURIComponent(id)}/review`, body);
  if (!apiOk(res)) { rvMsg(apiErr(res)); return; }
  showToast(t('review.done'), 'ok');
  await _rvAfterDecision();
}

/* Entschieden: nächster Fall; ist keiner mehr offen, schließt der Dialog. */
async function _rvAfterDecision() {
  _rvShown = '';
  await loadReviews();
  if (!budgetCases().length) closeReviews();
}
