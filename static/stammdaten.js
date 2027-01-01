/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Kunden-Stammdaten: zweigeteilte Maske (seit v2.149) ────────────────────
   Muster „Farbfläche + Inhalt" (DESIGN.md), wie Aufgabendialog/Abwesenheit/
   Zeiterfassung: links die Kundenliste mit Volltextsuche (.mask-panel),
   rechts GENAU EIN Datensatz, dreigeteilt — Adressdaten / abweichende
   Adressen / Ansprechpartner (.mask-content). Löst die alte aufklappbare
   Kartenliste samt Sammel-„Speichern" ab (_renderCustRow); jeder Abschnitt
   speichert jetzt für sich: der Kopf über den Knopf im eigenen Fuß, Adressen/
   Ansprechpartner je Zeile sofort (wie zuvor dirSaveEntry). */

/* Farbwähler mit „keine Farbe"-Zustand, wie admin.js _colorPicker() — hier als
   Rundchip statt des rechteckigen Admin-Swatches (Konsistenz mit .prio-dot/
   .pv-legend-dot, s. DESIGN.md). data-set steuert, ob beim Speichern der
   Wert oder '' (= Farbe entfernen/erben) gesendet wird. */
function _custColorPicker(value, id) {
  const set = /^#[0-9a-fA-F]{6}$/.test(value || '');
  return `<span class="color-pick${set ? '' : ' unset'}">
    <input type="color" id="${id}" value="${set ? esc(value) : '#9e9e9e'}" data-set="${set ? 1 : 0}"
           title="${esc(t('stam.color'))}"
           data-on-input="colorPicked(this)">
    <button type="button" class="color-clear" title="${esc(t('stam.color_remove'))}"
            data-on-click="colorReset(this)">✕</button>
  </span>`;
}
function _custColorValue(input) {
  return input && input.dataset.set === '1' ? input.value : '';
}

function _custField(id, labelKey, value, flex) {
  return `<div class="form-group"${flex ? ` style="flex:${flex};"` : ''}>
    <label for="${id}">${esc(t(labelKey))}</label>
    <input type="text" id="${id}" value="${esc(value || '')}" autocomplete="off">
  </div>`;
}

/* ── Zustand der Maske ──────────────────────────────────────────────────────
   _cmSelectedId '' bedeutet: nichts gewählt ODER eine ungespeicherte Neuanlage
   (unterschieden über _cmCreating). _cmDirectory cached Adressen/Ansprech-
   partner des gewählten Kunden (von GET .../directory), damit Speichern/
   Löschen einzelner Zeilen nicht jedes Mal neu laden muss. */
let _cmSelectedId = '';
let _cmCreating   = false;
let _cmDirectory  = null;
let _cmHeadDirty  = false;

/* true = darf weiterschalten (nichts offen oder Verwerfen bestätigt) */
function _cmConfirmDiscard() {
  if (!_cmHeadDirty) return true;
  if (!confirm(t('stam.cust_unsaved_confirm'))) return false;
  _cmHeadDirty = false;
  return true;
}

function _cmMatches(c, q) {
  if (!q) return true;
  q = q.toLowerCase();
  return (c.name || '').toLowerCase().includes(q)
      || (c.customer_number || '').toLowerCase().includes(q)
      || (c.city || '').toLowerCase().includes(q)
      || (c.email_domains || '').toLowerCase().includes(q);
}

function _cmFilter() { _cmRenderList(); }

function _cmRenderList() {
  const q = ($('custm-search')?.value || '').trim();
  const list = customers.filter(c => _cmMatches(c, q))
    .slice().sort((a, b) => a.name.localeCompare(b.name, _locale()));
  const box = $('custm-list');
  box.innerHTML = list.length ? list.map(_cmListRowHtml).join('')
    : `<p class="custm-empty">${esc(t('stam.cust_list_empty'))}</p>`;
}

/* ── Standort-Freigabe ─────────────────────────────────────────────────────
   Leer = alle Standorte (Kunde) bzw. wie der Kunde (Adresse). Wer selbst begrenzt ist
   (currentUser.customer_locations), darf nur eigene Standorte an- und abwählen; der Server
   prüft dasselbe (routes._location_ids_body). `limit` = Standorte des Kunden bei Adressen. */
function _locIds(value) { return (value || '').split(',').filter(Boolean); }

let _fieldSeq = 0;   // eindeutige id je erzeugtem Feld, damit <label for> greift
function _locPickerHtml(value, allKey, isNew, limit) {
  if (!locations.length) return '';
  const own = currentUser.customer_locations || null;
  const isAddr = allKey === 'stam.loc_like_customer';
  const ids = new Set(isNew && own && !isAddr ? own : _locIds(value));
  const list = locations.filter(l => !limit || !limit.length || limit.includes(l.id) || ids.has(l.id));
  const locked = own && (!isNew || !isAddr);
  const fid = `loc-mode-${++_fieldSeq}`;
  return `<div class="form-group loc-pick">
    <label for="${fid}">${esc(t('stam.loc_label'))}</label>
      <select id="${fid}" class="loc-mode" data-on-change="_locModeChange(this)"${locked ? ' disabled' : ''}>
        <option value="">${esc(t(allKey))}</option>
        <option value="sel"${ids.size ? ' selected' : ''}>${esc(t('stam.loc_some'))}</option>
      </select>
    <div class="loc-list"${ids.size ? '' : ' hidden'}>${list.map(l =>
      `<label class="dir-check"><input type="checkbox" value="${esc(l.id)}"${ids.has(l.id) ? ' checked' : ''}${own && !own.includes(l.id) ? ' disabled' : ''}> ${esc(l.name)}</label>`).join('')}</div>
  </div>`;
}

function _locModeChange(sel) {
  sel.closest('.loc-pick').querySelector('.loc-list').hidden = sel.value !== 'sel';
}

/* undefined = Feld nicht da · null = „bestimmte“ ohne Auswahl · sonst Liste */
function _locRead(root) {
  const box = root.querySelector('.loc-pick');
  if (!box) return undefined;
  if (box.querySelector('.loc-mode').value !== 'sel') return [];
  const ids = [...box.querySelectorAll('input:checked')].map(x => x.value);
  return ids.length ? ids : null;
}

function _locBadge(value) {
  const names = _locIds(value).map(id => locations.find(l => l.id === id)?.name).filter(Boolean);
  if (!names.length) return '';
  return `<span class="pm-row-state" title="${esc(names.join(', '))}">${esc(names.length === 1 ? names[0] : t('stam.loc_n', { n: names.length }))}</span>`;
}

function _cmListRowHtml(c) {
  const dotStyle = c.color ? ` style="background:${esc(c.color)};"` : '';
  return `<button type="button" class="custm-row${c.id === _cmSelectedId ? ' selected' : ''}"
            role="option" aria-selected="${c.id === _cmSelectedId}" data-on-click="_cmSelect('${escJs(c.id)}')">
    <span class="custm-dot"${dotStyle}></span>
    <span class="custm-row-name">${esc(c.name)}</span>
    ${c.kind === 'internal' ? `<span class="pm-row-state">${esc(t('stam.cust_kind_internal_short'))}</span>` : ''}
    ${_locBadge(c.location_ids)}
    ${c.customer_number ? `<span class="custm-row-number">${esc(c.customer_number)}</span>` : ''}
  </button>`;
}

async function _cmSelect(id) {
  if (id === _cmSelectedId) return;
  if (!_cmConfirmDiscard()) return;
  _cmSelectedId = id;
  _cmCreating = false;
  _cmDirectory = null;
  _cmRenderList();
  const cust = customers.find(c => c.id === id);
  if (!cust) return;
  _cmRenderDetail(cust);
  const data = await api('GET', `/api/customers/${id}/directory`);
  if (_cmSelectedId !== id) return;   // inzwischen umgeschaltet
  if (!apiOk(data)) { reportFail(data, 'stam.dir_load_failed'); return; }
  _cmDirectory = data;
  _cmRenderDirectory();
}

function _cmNew() {
  if (!_cmConfirmDiscard()) return;
  _cmSelectedId = '';
  _cmCreating = true;
  _cmDirectory = null;
  _cmRenderList();
  _cmRenderDetail({});
}

function _cmRenderDetail(c) {
  _stamHideMsg();
  $('stam-body').innerHTML = _cmHeadHtml(c);
  _cmHeadDirty = false;
  $('custm-head')?.addEventListener('input', () => { _cmHeadDirty = true; });
}

/* Führendes System für Kundenstammdaten (customer_master_system, aus /api/config):
   ist ein externes System gesetzt, sperrt routes.py customer_number/external_id auf
   der manuellen UI — hier nur das Spiegelbild davon (gesperrtes Feld + einmalige
   Bestätigungs-Checkbox bei Neuanlage), die eigentliche Durchsetzung bleibt serverseitig. */
function _mdSystem() { return config.customer_master_system || 'none'; }
function _mdSystemLabel(sys) {
  sys = sys || _mdSystem();
  if (sys === 'erp') return t('adm.md.system_erp');
  if (sys === 'hubspot') return t('adm.md.system_hubspot');
  return sys || '';
}
function _mdErrorMsg(res) {
  const sys = _mdSystemLabel(res.master_system);
  if (res.code === 'confirm_internal_required') return t('stam.confirm_internal_required_toast', { system: sys });
  if (res.code === 'external_ref_locked') return t('stam.external_ref_locked_toast', { system: sys });
  if (['customer_hidden', 'location_denied', 'bad_location'].includes(res.code)) return t('stam.err_' + res.code);
  if (res.code === 'address_locations') return t('stam.err_address_locations', { names: res.names });
  return apiErr(res);
}
/* Nur für NEUE Datensätze (hasId=false) und nur, solange ein führendes System
   gesetzt ist — einmalige Bestätigung bei der Neuanlage, keine Nachfrage mehr bei
   jeder späteren Bearbeitung desselben internen Datensatzes. */
function _dirConfirmInternal(hasId) {
  const sys = _mdSystem();
  if (hasId || sys === 'none') return '';
  return `<label class="dir-check"><input type="checkbox" data-f="confirm_internal"> ${esc(t('stam.confirm_internal_label', { system: _mdSystemLabel(sys) }))}</label>`;
}

function _cmHeadHtml(c) {
  const inUse = !!c.in_use;
  const mdLocked = _mdSystem() !== 'none';
  const numAttrs = mdLocked
    ? `readonly title="${esc(t('stam.cust_number_locked_title', { system: _mdSystemLabel() }))}"`
    : `title="${esc(t('stam.cust_number_title'))}"`;
  return `
    <div class="custm-section-hdr">${esc(t('stam.cust_section_address'))}</div>
    <div id="custm-head">
      <div class="stam-card-head">
        ${_custColorPicker(c.color, 'cm-f-color')}
        <input type="text" id="cm-f-name" class="stam-card-title" value="${esc(c.name || '')}" aria-label="${esc(t('stam.company_name'))}" placeholder="${esc(t('stam.company_name'))}" autocomplete="off">
      </div>
      <p class="field-hint">${esc(t('stam.customers_hint'))}</p>
      <div class="stam-card-row">
        <div class="form-group" style="flex:0.8;">
          <label for="cm-f-kind">${esc(t('stam.cust_kind'))}</label>
          <select id="cm-f-kind" title="${esc(t('stam.cust_kind_hint'))}">
            <option value="external"${c.kind !== 'internal' ? ' selected' : ''}>${esc(t('stam.cust_kind_external'))}</option>
            <option value="internal"${c.kind === 'internal' ? ' selected' : ''}>${esc(t('stam.cust_kind_internal'))}</option>
          </select>
        </div>
        <div class="form-group">
          <label for="cm-f-customer_number">${esc(t('stam.cust_number'))}</label>
          <input type="text" id="cm-f-customer_number" value="${esc(c.customer_number || '')}" ${numAttrs} autocomplete="off">
        </div>
        <div class="form-group" style="flex:1.4;">
          <label for="cm-f-email_domains">${esc(t('stam.cust_domains'))}</label>
          <input type="text" id="cm-f-email_domains" value="${esc(c.email_domains || '')}" title="${esc(t('stam.cust_domains_title'))}" autocomplete="off">
          ${c.id ? `<button type="button" class="btn-ghost-sm cust-domain-log-btn" data-on-click="toggleCustDomainLog(this)">${esc(t('stam.cust_domain_log'))}</button>` : ''}
        </div>
      </div>
      ${!c.id && mdLocked ? `<label class="dir-check" id="cm-f-confirm-internal-wrap"><input type="checkbox" id="cm-f-confirm-internal"> ${esc(t('stam.confirm_internal_label', { system: _mdSystemLabel() }))}</label>` : ''}
      <div class="cust-domain-log hidden"></div>
      <div data-help="stammdaten.locations">${_locPickerHtml(c.location_ids, 'stam.loc_all', !c.id)}</div>
      <div class="stam-card-row">
        ${_custField('cm-f-street', 'stam.cust_street', c.street, 2)}
        ${_custField('cm-f-address2', 'stam.cust_address2', c.address2, 1.4)}
      </div>
      <div class="stam-card-row">
        ${_custField('cm-f-zip', 'stam.cust_zip', c.zip, 0.6)}
        ${_custField('cm-f-city', 'stam.cust_city', c.city, 1.2)}
        ${_custField('cm-f-state', 'stam.cust_state', c.state, 1)}
        ${_custField('cm-f-country', 'stam.cust_country', c.country, 0.8)}
      </div>
      <div class="stam-card-row">
        ${_custField('cm-f-phone', 'stam.cust_phone', c.phone)}
        ${_custField('cm-f-email', 'stam.cust_email', c.email)}
        ${_custField('cm-f-website', 'stam.cust_website', c.website)}
      </div>
      <div class="custm-head-foot">
        ${c.id && !inUse ? `<button type="button" class="btn btn-delete" data-on-click="_cmDeleteHead()">${esc(t('stam.cust_delete'))}</button>` : ''}
        <span id="custm-usage-hint" class="field-hint${inUse ? ' blocked' : ''}">${inUse ? esc(t('stam.cust_in_use')) : ''}</span>
        <span class="dir-spacer"></span>
        <button type="button" class="btn btn-save" data-on-click="_cmSaveHead()">${esc(t('common.save'))}</button>
      </div>
    </div>
    <div id="cm-directory"></div>`;
}

function _cmCollectHead() {
  const val = id => (document.getElementById(id)?.value || '').trim();
  const out = {
    name: val('cm-f-name'),
    color: _custColorValue(document.getElementById('cm-f-color')),
    customer_number: val('cm-f-customer_number'),
    kind: val('cm-f-kind') || 'external',
    email_domains: val('cm-f-email_domains'),
    street: val('cm-f-street'), address2: val('cm-f-address2'),
    zip: val('cm-f-zip'), city: val('cm-f-city'), state: val('cm-f-state'), country: val('cm-f-country'),
    phone: val('cm-f-phone'), email: val('cm-f-email'), website: val('cm-f-website'),
  };
  const locs = _locRead(document.getElementById('custm-head'));
  if (locs !== undefined) out.location_ids = locs;
  const confirmEl = document.getElementById('cm-f-confirm-internal');
  if (confirmEl) out.confirm_internal = confirmEl.checked;
  return out;
}

async function _cmSaveHead() {
  const body = _cmCollectHead();
  if (!body.name) { _stamShowMsg(t('stam.cust_name_required')); return; }
  if (body.location_ids === null) { _stamShowMsg(t('stam.loc_pick_one')); return; }
  const isNew = !_cmSelectedId;
  const res = await api(isNew ? 'POST' : 'PUT', isNew ? '/api/customers' : `/api/customers/${_cmSelectedId}`, body);
  if (!apiOk(res)) { _stamShowMsg(_mdErrorMsg(res)); return; }
  _stamHideMsg();
  _cmHeadDirty = false;
  _cmCreating = false;
  const idx = customers.findIndex(x => x.id === res.id);
  if (idx >= 0) customers[idx] = res; else customers.push(res);
  _cmSelectedId = res.id;
  if (!_cmDirectory) _cmDirectory = { addresses: [], contacts: [] };
  _cmRenderList();
  _cmRenderDetail(res);
  _cmRenderDirectory();
  _refreshCustomerList();
  _refreshCustomerFilter();
  renderBoard();
  showToast(t('stam.dir_saved'), 'ok');
}

async function _cmDeleteHead() {
  if (!_cmSelectedId) return;
  const cust = customers.find(c => c.id === _cmSelectedId);
  if (!cust) return;
  if (!confirm(t('stam.cust_delete_confirm', { name: cust.name }))) return;
  const res = await api('DELETE', `/api/customers/${_cmSelectedId}`);
  if (!apiOk(res)) {
    if (res.__res.status === 409 && res.usage) _stamShowMsg(t('stam.cust_delete_blocked', res.usage));
    else if (res.code === 'hidden_addresses') _stamShowMsg(t('stam.err_hidden_addresses'));
    else reportFail(res, 'stam.dir_save_failed');
    return;
  }
  customers = customers.filter(c => c.id !== _cmSelectedId);
  _cmSelectedId = '';
  _cmDirectory = null;
  _cmRenderList();
  $('stam-body').innerHTML = `<p class="custm-empty">${esc(t('stam.cust_empty_hint'))}</p>`;
  _refreshCustomerList();
  _refreshCustomerFilter();
  renderBoard();
}

function _stamShowMsg(text) {
  const el = $('stam-msg');
  if (!el) return;
  el.textContent = text;
  el.hidden = false;
}
function _stamHideMsg() {
  const el = $('stam-msg');
  if (el) { el.hidden = true; el.textContent = ''; }
}

/* Verlauf der Domain-Zuordnungen (Outlook-Lernen + manuelle Pflege) des
   gewählten Kunden — macht sichtbar, warum eine Domain hängt oder verschwunden ist. */
async function toggleCustDomainLog(btn) {
  const box = btn.closest('#custm-head').querySelector('.cust-domain-log');
  if (!box.classList.contains('hidden')) { box.classList.add('hidden'); return; }
  const rows = await api('GET', `/api/customers/${_cmSelectedId}/domain-events`);
  box.innerHTML = Array.isArray(rows) && rows.length
    ? rows.map(e => `<div>${esc((e.created_at || '').slice(0, 16).replace('T', ' '))} · <b>${esc(e.domain)}</b> · ${esc(t('stam.dom_ev.' + e.action))}${e.note ? ' (' + esc(e.note) + ')' : ''}${e.username ? ' · ' + esc(e.username) : ''}</div>`).join('')
    : `<div>${esc(t('stam.cust_domain_log_empty'))}</div>`;
  box.classList.remove('hidden');
}

/* ── Abweichende Adressen & Ansprechpartner (je Eintrag eigener Speichern-
   Knopf) ─────────────────────────────────────────────────────────────────
   „Karte pro Datensatz" (DESIGN.md) wie jede andere Stammdaten-Liste — nicht
   als Tabelle: editierbare Zeilen mit randlosen Spaltenköpfen fluchten über
   verschieden breite Inputs/Selects nicht zuverlässig (ein erster Anlauf mit
   gemeinsamem grid-template-columns brach genau daran). Eine Karte macht jedes
   Feld stattdessen über sein eigenes Label erkennbar — dieselbe Eingabeart wie
   im Adressdaten-Kopf darüber. Gespeichert wird je Karte sofort (GET
   .../directory beim Anklicken des Kunden, PUT/POST/DELETE bei Eingabe), nicht
   mit dem Kopf zusammen. */

/* Anrede als Dropdown (Schlüssel mr/ms/diverse, Anzeige nach UI-Sprache) statt
   Freitext — Altwerte aus dem ERP-Push (z.B. „Herr", „Dr.") bleiben gültig und
   erscheinen als zusätzlicher Sondereintrag, damit nichts verloren geht. */
const _SALUTATION_KEYS = ['mr', 'ms', 'diverse'];
function _salutationOptionsHtml(value) {
  const v = value || '';
  let opts = `<option value="">${esc(t('stam.sal_none'))}</option>` +
    _SALUTATION_KEYS.map(k => `<option value="${k}"${v === k ? ' selected' : ''}>${esc(t('stam.sal_' + k))}</option>`).join('');
  if (v && !_SALUTATION_KEYS.includes(v)) opts += `<option value="${esc(v)}" selected>${esc(v)}</option>`;
  return opts;
}

function _dirField(key, labelKey, value, flex) {
  const fid = `dir-f-${++_fieldSeq}`;
  const control = key === 'salutation'
    ? `<select id="${fid}" data-f="salutation">${_salutationOptionsHtml(value)}</select>`
    : `<input type="text" id="${fid}" data-f="${key}" value="${esc(value || '')}" autocomplete="off">`;
  return `<div class="form-group" style="flex:${flex};">
    <label for="${fid}">${esc(t(labelKey))}</label>
    ${control}
  </div>`;
}
function _dirCheck(key, labelKey, on) {
  return `<label class="dir-check"><input type="checkbox" data-f="${key}"${on ? ' checked' : ''}> ${esc(t(labelKey))}</label>`;
}
function _dirAddrOptions(addresses, selected) {
  return `<option value="">${esc(t('stam.ct_address_none'))}</option>` + addresses.map(a =>
    `<option value="${esc(a.id)}"${a.id === selected ? ' selected' : ''}>${esc(_dirAddrTitle(a))}</option>`).join('');
}
function _dirAddrTitle(a) {
  return [a.label, a.street, a.city].filter(Boolean).join(', ') || t('stam.dir_unnamed');
}
function _dirErpPill(externalId) {
  return externalId
    ? `<span class="dir-erp" title="${esc(t('stam.dir_erp_title', { id: externalId }))}">${esc(t('stam.dir_erp'))}</span>` : '';
}
function _dirDeleteBtn(labelKey) {
  return `<button type="button" class="emp-del-btn" data-on-click="_cmDeleteEntry(this)" title="${esc(t(labelKey))}">✕</button>`;
}

function _cmAddressRowHtml(a) {
  const id = a.id || '__new__';
  return `<div class="stam-card dir-entry" data-kind="address" data-id="${esc(id)}">
    <div class="stam-card-head">
      <input type="text" class="stam-card-title" data-f="label" value="${esc(a.label || '')}" aria-label="${esc(t('stam.addr_label'))}" placeholder="${esc(t('stam.addr_label'))}" autocomplete="off">
      ${_dirErpPill(a.external_id)}
      ${_dirDeleteBtn('stam.dir_delete')}
    </div>
    <div class="stam-card-row">
      ${_dirField('street', 'stam.cust_street', a.street, 2)}
      ${_dirField('address2', 'stam.cust_address2', a.address2, 1.4)}
    </div>
    <div class="stam-card-row">
      ${_dirField('zip', 'stam.cust_zip', a.zip, 0.6)}
      ${_dirField('city', 'stam.cust_city', a.city, 1.2)}
      ${_dirField('state', 'stam.cust_state', a.state, 1)}
      ${_dirField('country', 'stam.cust_country', a.country, 0.8)}
    </div>
    ${_locPickerHtml(a.location_ids, 'stam.loc_like_customer', !a.id, _locIds(customers.find(c => c.id === _cmSelectedId)?.location_ids))}
    <div class="dir-entry-foot">
      ${_dirCheck('is_primary', 'stam.dir_primary', a.is_primary)}
      ${_dirConfirmInternal(!!a.id)}
      <span class="dir-spacer"></span>
      <button type="button" class="btn-ghost-sm" data-on-click="_cmSaveEntry(this)">${esc(t('stam.dir_save'))}</button>
    </div>
  </div>`;
}

function _cmContactRowHtml(c, addresses) {
  const id = c.id || '__new__';
  const fid = `dir-f-${++_fieldSeq}`;
  return `<div class="stam-card dir-entry${c.id && !c.active ? ' dir-inactive' : ''}" data-kind="contact" data-id="${esc(id)}">
    <div class="stam-card-head">
      <input type="text" class="stam-card-title" data-f="first_name" value="${esc(c.first_name || '')}" aria-label="${esc(t('stam.ct_first'))}" placeholder="${esc(t('stam.ct_first'))}" autocomplete="off" style="flex:1;">
      <input type="text" class="stam-card-title" data-f="last_name" value="${esc(c.last_name || '')}" aria-label="${esc(t('stam.ct_last'))}" placeholder="${esc(t('stam.ct_last'))}" autocomplete="off" style="flex:1.2;">
      ${_dirErpPill(c.external_id)}
      ${_dirDeleteBtn('stam.dir_delete')}
    </div>
    <div class="stam-card-row">
      ${_dirField('salutation', 'stam.ct_salutation', c.salutation, 0.8)}
      ${_dirField('title', 'stam.ct_title', c.title, 0.8)}
      ${_dirField('role_text', 'stam.ct_role', c.role_text, 1.4)}
    </div>
    <div class="stam-card-row">
      ${_dirField('email', 'stam.cust_email', c.email, 1.6)}
      ${_dirField('phone', 'stam.cust_phone', c.phone, 1)}
      ${_dirField('mobile', 'stam.ct_mobile', c.mobile, 1)}
    </div>
    <div class="stam-card-row">
      <div class="form-group" style="flex:1.4;">
        <label for="${fid}a">${esc(t('stam.ct_address'))}</label>
        <select id="${fid}a" data-f="address_id" class="dir-addr-sel">${_dirAddrOptions(addresses, c.address_id)}</select>
      </div>
      <div class="form-group" style="flex:2;">
        <label for="${fid}n">${esc(t('stam.ct_notes'))}</label>
        <input type="text" id="${fid}n" data-f="notes" value="${esc(c.notes || '')}" autocomplete="off">
      </div>
    </div>
    <div class="dir-entry-foot">
      ${_dirCheck('is_primary', 'stam.dir_primary', c.is_primary)}
      ${_dirCheck('active', 'stam.dir_active', c.id ? c.active : 1)}
      ${_dirConfirmInternal(!!c.id)}
      <span class="dir-spacer"></span>
      <button type="button" class="btn-ghost-sm" data-on-click="_cmSaveEntry(this)">${esc(t('stam.dir_save'))}</button>
    </div>
  </div>`;
}

function _cmRenderDirectory() {
  const box = $('cm-directory');
  if (!box || !_cmDirectory) return;
  const addresses = _cmDirectory.addresses || [];
  box.innerHTML = `
    <div class="dir-head custm-section-hdr">
      <span>${esc(t('stam.dir_addresses'))}</span>
      <button type="button" class="btn-ghost-sm" data-on-click="_cmAddEntry('address')">${icon('plus', 12)}${esc(t('stam.dir_add_address'))}</button>
    </div>
    <div class="dir-list dir-list-address">${addresses.map(_cmAddressRowHtml).join('')}</div>
    <div class="dir-head custm-section-hdr">
      <span>${esc(t('stam.dir_contacts'))}</span>
      <button type="button" class="btn-ghost-sm" data-on-click="_cmAddEntry('contact')">${icon('plus', 12)}${esc(t('stam.dir_add_contact'))}</button>
    </div>
    <div class="dir-list dir-list-contact">${(_cmDirectory.contacts || []).map(c => _cmContactRowHtml(c, addresses)).join('')}</div>`;
}

function _cmAddEntry(kind) {
  const list = document.querySelector('#cm-directory .dir-list-' + kind);
  if (!list) return;
  const div = document.createElement('div');
  div.innerHTML = kind === 'address' ? _cmAddressRowHtml({}) : _cmContactRowHtml({}, (_cmDirectory && _cmDirectory.addresses) || []);
  const el = div.firstElementChild;
  list.appendChild(el);
  el.querySelector('input[type="text"]')?.focus();
}

function _dirCollect(entry) {
  const out = {};
  entry.querySelectorAll('[data-f]').forEach(el => {
    out[el.dataset.f] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value.trim();
  });
  return out;
}

function _cmRefreshAddrSelects() {
  document.querySelectorAll('#cm-directory .dir-addr-sel').forEach(sel => {
    const cur = sel.value;
    sel.innerHTML = _dirAddrOptions((_cmDirectory && _cmDirectory.addresses) || [], cur);
  });
}

async function _cmSaveEntry(btn) {
  const entry = btn.closest('.dir-entry');
  const kind = entry.dataset.kind;
  const body = _dirCollect(entry);
  if (kind === 'contact' && !(body.last_name || body.first_name || body.email)) {
    showToast(t('stam.dir_need_name'));
    return;
  }
  const locs = _locRead(entry);
  if (locs === null) { showToast(t('stam.loc_pick_one')); return; }
  if (locs !== undefined) body.location_ids = locs;
  const isNew = entry.dataset.id === '__new__';
  const url = kind === 'address'
    ? (isNew ? `/api/customers/${_cmSelectedId}/addresses` : `/api/customer-addresses/${entry.dataset.id}`)
    : (isNew ? `/api/customers/${_cmSelectedId}/contacts` : `/api/contacts/${entry.dataset.id}`);
  const res = await api(isNew ? 'POST' : 'PUT', url, body);
  if (!apiOk(res)) {
    showToast(res.code ? _mdErrorMsg(res) : t('stam.dir_save_failed', { msg: apiErr(res) }));
    return;
  }
  entry.dataset.id = res.id;
  // Bestätigungs-Checkbox war nur für die Neuanlage da — nach dem ersten
  // erfolgreichen Speichern ist der Eintrag kein neuer Datensatz mehr.
  if (isNew) entry.querySelector('[data-f="confirm_internal"]')?.closest('.dir-check')?.remove();
  entry.classList.toggle('dir-inactive', kind === 'contact' && !res.active);
  if (res.is_primary) {
    document.querySelectorAll(`#cm-directory .dir-entry[data-kind="${kind}"]`).forEach(e => {
      if (e !== entry) { const c = e.querySelector('[data-f="is_primary"]'); if (c) c.checked = false; }
    });
  }
  if (!_cmDirectory) _cmDirectory = { addresses: [], contacts: [] };
  if (kind === 'address') {
    _cmDirectory.addresses = (_cmDirectory.addresses || []).filter(a => a.id !== res.id);
    _cmDirectory.addresses.push(res);
    _cmRefreshAddrSelects();
  } else {
    _cmDirectory.contacts = (_cmDirectory.contacts || []).filter(c => c.id !== res.id);
    _cmDirectory.contacts.push(res);
  }
  showToast(t('stam.dir_saved'), 'ok');
}

async function _cmDeleteEntry(btn) {
  const entry = btn.closest('.dir-entry');
  const kind = entry.dataset.kind;
  if (entry.dataset.id === '__new__') { entry.remove(); return; }
  if (!confirm(t(kind === 'address' ? 'stam.dir_del_address' : 'stam.dir_del_contact'))) return;
  const res = await api('DELETE', kind === 'address'
    ? `/api/customer-addresses/${entry.dataset.id}` : `/api/contacts/${entry.dataset.id}`);
  if (!reportFail(res, 'stam.dir_save_failed')) return;
  if (_cmDirectory) {
    if (kind === 'address') {
      _cmDirectory.addresses = (_cmDirectory.addresses || []).filter(a => a.id !== entry.dataset.id);
      _cmRefreshAddrSelects();
    } else {
      _cmDirectory.contacts = (_cmDirectory.contacts || []).filter(c => c.id !== entry.dataset.id);
    }
  }
  entry.remove();
}

/* ── Stammdaten Modal: EIN Dialog für alle vier Bereiche (seit v2.151) ──────
   Vorher lebten Kunden in einem eigenen 1040-px-Dialog, die übrigen drei
   Reiter hier mit wechselnder Breite (680/840 px) und formlos mitwachsender
   Höhe — ein Reiterwechsel ließ die Maske sichtbar springen. Jetzt teilen
   sich alle vier dieselbe feste Hülle (`.modal--stam`, style.css);
   `_renderStamTab()` ist die einzige Stelle, die sowohl die linke Übersicht
   (`#stam-panel-body`, grau) als auch die rechten Eigenschaften (`#stam-body`)
   für den aktiven Reiter aufbaut. Aufgabentypen/Beteiligte haben nichts
   Sinnvolles für eine linke Übersicht (ein Feld je Datensatz) — die Fläche
   bleibt dort bewusst leer, statt eine Liste ohne Aussagewert zu erzwingen. */
let _currentStamTab = 'customers';
let _participantsToDelete = new Set();  // ids to DELETE on save
let _participantsData     = [];         // [{id, name}] — geladen beim Tab-Öffnen

async function openStammdaten(tab) {
  _currentStamTab = tab || 'customers';
  _taskTypesToDelete    = new Set();
  _participantsToDelete = new Set();
  _resetProjectsMaster();
  customers = await api('GET', '/api/customers');   // Kunden- UND Projekte-Reiter brauchen die Liste
  await _renderStamTab();
  $('stammdaten-backdrop').classList.remove('hidden');
}

async function switchStamTab(tab) {
  if (_currentStamTab === 'customers' && !_cmConfirmDiscard()) return;
  _currentStamTab = tab;
  if (tab === 'customers') customers = await api('GET', '/api/customers');
  await _renderStamTab();
}

async function _renderStamTab() {
  document.querySelectorAll('#stammdaten-backdrop .stam-tab').forEach(btn =>
    btn.classList.toggle('active', btn.dataset.tab === _currentStamTab)
  );
  _stamHideMsg();
  $('stam-panel-body').innerHTML = '';
  $('stam-body').innerHTML = '';
  $('stam-hint').textContent = '';
  // Kunden speichern jede Karte für sich — der Sammel-„Speichern"-Knopf bliebe
  // dort funktionslos. „Schließen“ bleibt stehen und hält die Fußzeile gleich hoch.
  $('stam-save-btn').style.display = _currentStamTab === 'customers' ? 'none' : '';
  // Aufgabentypen/Beteiligte haben keine Übersichtsliste — ohne Inhalt keine graue Fläche
  $('stam-panel').hidden = _currentStamTab === 'task-types' || _currentStamTab === 'participants';

  if (_currentStamTab === 'customers') {
    _cmSelectedId = '';
    _cmCreating = false;
    _cmDirectory = null;
    _cmHeadDirty = false;
    $('stam-panel-body').innerHTML = `
      <div class="form-group">
        <label for="custm-search" data-i18n="stam.cust_search">Suche</label>
        <input id="custm-search" type="text" data-on-input="_cmFilter()" data-i18n-ph="stam.cust_search_ph" placeholder="Name, Kd.-Nr., Ort …" autocomplete="off">
      </div>
      <button type="button" class="btn-add-emp" data-on-click="_cmNew()" data-i18n="stam.cust_new">+ Neuer Kunde</button>
      <div id="custm-list" class="custm-list" role="listbox" aria-label="${esc(t('stam.customers'))}"></div>
    `;
    applyI18n($('stam-panel-body'));
    _cmRenderList();
    $('stam-body').innerHTML = `<p class="custm-empty">${esc(t('stam.cust_empty_hint'))}</p>`;
  } else if (_currentStamTab === 'task-types') {
    $('stam-body').innerHTML = `
      <div id="task-type-rows" class="stam-card-list">${taskTypes.map(tt => _renderTaskTypeRow(tt.id, tt.name)).join('')}</div>
      <button class="btn-add-emp" style="margin-top:8px" data-on-click="addTaskTypeRow()">${icon('plus', 14)}${esc(t('stam.add_task_type'))}</button>
    `;
    $('stam-hint').textContent = t('stam.task_types_hint');
  } else if (_currentStamTab === 'participants') {
    await _renderParticipantsTab();
    $('stam-hint').textContent = t('stam.participants_hint');
  } else if (_currentStamTab === 'projects') {
    await _renderProjectsTab();
  }
}

function closeStammdaten() {
  if (_currentStamTab === 'customers' && !_cmConfirmDiscard()) return;
  $('stammdaten-backdrop').classList.add('hidden');
}

async function saveStammdaten() {
  if (_currentStamTab === 'task-types')          await _saveTaskTypesData();
  else if (_currentStamTab === 'participants')   await _saveParticipantsData();
  else if (_currentStamTab === 'projects')       await saveProjectsMaster();
  else return;   // 'customers' speichert pro Karte selbst, kein Sammel-Save
  closeStammdaten();
}

/* ── Task Types ──────────────────────────────────────────────────────────── */
function _renderTaskTypeRow(id, name) {
  return `
    <div class="stam-card cust-row" data-id="${esc(id)}">
      <div class="stam-card-head">
        <input type="text" class="cust-name-input stam-card-title" value="${esc(name)}" maxlength="20" aria-label="${esc(t('stam.task_type'))}" placeholder="${esc(t('stam.task_type'))}" autocomplete="off">
        <button class="emp-del-btn" data-on-click="removeTaskTypeRow(this)" title="${esc(t('stam.remove'))}">✕</button>
      </div>
    </div>`;
}

function addTaskTypeRow() {
  const div = document.createElement('div');
  div.innerHTML = _renderTaskTypeRow('__new__', '');
  $('task-type-rows').appendChild(div.firstElementChild);
}

function removeTaskTypeRow(btn) {
  const row = btn.closest('.cust-row');
  if (row.dataset.id !== '__new__') _taskTypesToDelete.add(row.dataset.id);
  row.remove();
}

/* ── Beteiligte ──────────────────────────────────────────────────────────── */
function _renderParticipantRow(id, name) {
  return `
    <div class="stam-card cust-row" data-id="${esc(id)}">
      <div class="stam-card-head">
        <input type="text" class="cust-name-input stam-card-title" value="${esc(name)}" maxlength="40" aria-label="${esc(t('stam.participant'))}" placeholder="${esc(t('stam.participant'))}" autocomplete="off">
        <button class="emp-del-btn" data-on-click="removeParticipantRow(this)" title="${esc(t('stam.remove'))}">✕</button>
      </div>
    </div>`;
}

async function _renderParticipantsTab() {
  const body = $('stam-body');
  body.innerHTML = '<p class="field-hint">…</p>';
  _participantsData = await api('GET', '/api/participants').catch(() => []);
  if (_currentStamTab !== 'participants') return;   // Tab inzwischen gewechselt
  body.innerHTML = `
    <div id="participant-rows" class="stam-card-list">${_participantsData.map(p => _renderParticipantRow(p.id, p.name)).join('')}</div>
    <button class="btn-add-emp" style="margin-top:8px" data-on-click="addParticipantRow()">${icon('plus', 14)}${esc(t('stam.add_participant'))}</button>
  `;
}

function addParticipantRow() {
  const div = document.createElement('div');
  div.innerHTML = _renderParticipantRow('__new__', '');
  $('participant-rows').appendChild(div.firstElementChild);
}

function removeParticipantRow(btn) {
  const row = btn.closest('.cust-row');
  if (row.dataset.id !== '__new__') _participantsToDelete.add(row.dataset.id);
  row.remove();
}

async function _saveParticipantsData() {
  for (const id of _participantsToDelete) {
    await api('DELETE', `/api/participants/${id}`);
  }
  const rows = $('participant-rows')?.querySelectorAll('.cust-row') ?? [];
  const promises = [];
  for (const row of rows) {
    const id   = row.dataset.id;
    const name = row.querySelector('.cust-name-input').value.trim().slice(0, 40);
    if (!name) continue;
    if (id === '__new__') {
      promises.push(api('POST', '/api/participants', { name }));
    } else {
      const old = _participantsData.find(p => p.id === id);
      if (!old || old.name !== name) promises.push(api('PUT', `/api/participants/${id}`, { name }));
    }
  }
  await Promise.all(promises);
  // Chips im Aufgabendialog speisen sich aus config.participants → aktualisieren
  config.participants = (await api('GET', '/api/participants').catch(() => [])).map(p => p.name);
  await loadAll();   // Umbenennungen erscheinen auch auf den Kacheln
}

async function _saveTaskTypesData() {
  for (const id of _taskTypesToDelete) {
    await api('DELETE', `/api/task-types/${id}`);
  }
  const rows = $('task-type-rows').querySelectorAll('.cust-row');
  const promises = [];
  for (const row of rows) {
    const id   = row.dataset.id;
    const name = row.querySelector('.cust-name-input').value.trim().slice(0, 20);
    if (!name) continue;
    if (id === '__new__') {
      promises.push(api('POST', '/api/task-types', { name }));
    } else {
      promises.push(api('PUT', `/api/task-types/${id}`, { name }));
    }
  }
  await Promise.all(promises);
  taskTypes = await api('GET', '/api/task-types');
  _refreshTaskTypeSelect();
}
