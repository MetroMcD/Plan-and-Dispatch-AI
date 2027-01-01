/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Datei-Import (CSV / Excel) mit Spalten-Zuordnung ────────────────────────
   Ablauf: Datei wählen → rohe Zellen-Matrix (_impGrid) → Schritt 1: Spalten-
   Zuordnung + Überschriften-Checkbox → Schritt 2: validierte Vorschau →
   Import. CSV wird clientseitig geparst, .xlsx serverseitig (/api/import/parse). */

let _impGrid  = [];   // rohe Zeilen (Array von Arrays)
let _impValid = [];   // validierte, importierbare Aufgaben-Objekte
let _impFileName = '';   // Dateiname — landet im Anlage-Protokoll (created_via)
let _impStep = 1;     // aktueller Dialog-Schritt: 1 Zuordnung · 2 Vorschau · 3 Kundenauflösung

/* Zentrale Schritt-/Button-Umschaltung — togglet Container UND Footer-Buttons. */
function _impShowStep(n) {
  _impStep = n;
  $('import-map-step')    .classList.toggle('hidden', n !== 1);
  $('import-prev-step')   .classList.toggle('hidden', n !== 2);
  $('import-resolve-step').classList.toggle('hidden', n !== 3);
  $('btn-imp-back')   .classList.toggle('hidden', n === 1);
  $('btn-imp-next')   .classList.toggle('hidden', n !== 1);
  $('btn-imp-resolve').classList.toggle('hidden', n !== 2);
  $('btn-do-import')  .classList.toggle('hidden', n !== 3);
}

/* Importierbare Zielfelder; guess = Muster für die automatische Zuordnung
   anhand der Überschriften */
// label = i18n-Schlüssel: übersetzt wird erst beim Anzeigen, beim Laden steht die Sprache noch nicht fest
const _IMP_FIELDS = [
  { key: 'title',           label: 'imp.field_title',       required: true,
    guess: /vorgang|titel|betreff|aufgabe|title|subject/i },
  { key: 'customer',        label: 'imp.field_customer',    guess: /kunde|customer|firma|mandant/i },
  { key: 'ticket_id',       label: 'imp.field_ticket',      guess: /ticket|vorgangsnr|belegnr|^nummer$|^nr\.?$|^number$/i },
  { key: 'project',         label: 'imp.field_project',     guess: /projekt|objekt|project/i },
  { key: 'description',     label: 'imp.field_description', guess: /beschreibung|description|notiz|bemerkung|text/i },
  { key: 'due_date',        label: 'imp.field_due',         guess: /frist|termin|due|fällig|datum/i,  type: 'date' },
  { key: 'priority',        label: 'imp.field_priority',    guess: /prio/i,                           type: 'priority' },
  { key: 'estimated_hours', label: 'imp.field_hours',       guess: /aufwand|stunden|hours|schätz/i,   type: 'number' },
];

const _IMP_PRIOS = ['Niedrig', 'Mittel', 'Hoch', 'Kritisch'];

function triggerImport() {
  $('csv-file-input').click();
}

$('csv-file-input').addEventListener('change', async e => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;

  if (/\.xlsx$/i.test(file.name)) {
    const fd = new FormData();
    fd.append('file', file);
    let data = {};
    try {
      const r = await fetch('/api/import/parse', { method: 'POST', body: fd });
      data = await r.json();
    } catch { /* data bleibt leer */ }
    if (data.error || !Array.isArray(data.rows)) {
      alert(data.error || t('imp.excel_read_error'));
      return;
    }
    _impGrid = data.rows;
    _openImportMapping(file.name);
  } else {
    const reader = new FileReader();
    reader.onload = ev => {
      let text;
      try {
        text = new TextDecoder('utf-8', { fatal: true }).decode(ev.target.result);
      } catch {
        text = new TextDecoder('windows-1252').decode(ev.target.result);
      }
      _impGrid = text.split(/\r?\n/).map(l => l.trimEnd()).filter(l => l.trim())
                     .map(splitCSVLine);
      _openImportMapping(file.name);
    };
    reader.readAsArrayBuffer(file);
  }
});

function splitCSVLine(line) {
  const result = [];
  let cur = '', inQ = false;
  for (const ch of line) {
    if      (ch === '"') { inQ = !inQ; }
    else if (ch === ';' && !inQ) { result.push(cur); cur = ''; }
    else    { cur += ch; }
  }
  result.push(cur.trim());
  return result.map(c => c.trim());
}

/* ── Schritt 1: Spalten-Zuordnung ────────────────────────────────────────── */

function _impColCount() {
  return Math.max(0, ...(_impGrid.map(r => r.length)));
}

function _impColLetter(i) {
  let s = '';
  i++;
  while (i > 0) { i--; s = String.fromCharCode(65 + (i % 26)) + s; i = Math.floor(i / 26); }
  return s;
}

function _openImportMapping(fileName) {
  if (!_impGrid.length) { alert(t('imp.no_data')); return; }
  _impFileName = fileName;
  $('imp-file-info').textContent = t('imp.file_info', { name: fileName, rows: _impGrid.length, cols: _impColCount() });
  $('imp-has-header').checked = true;
  _impRenderMapping(true);   // true = Zuordnung automatisch raten
  _impRenderRawPreview();
  _impShowStep(1);
  $('import-backdrop').classList.remove('hidden');
}

function _impRenderMapping(autoGuess) {
  const cols      = _impColCount();
  const hasHeader = $('imp-has-header').checked;
  const headers   = hasHeader ? (_impGrid[0] || []) : [];
  const prev      = {};   // bisherige Auswahl beim Re-Render (Checkbox-Wechsel) behalten
  document.querySelectorAll('#import-mapping select').forEach(s => { prev[s.dataset.field] = s.value; });

  $('import-mapping').innerHTML = _IMP_FIELDS.map(f => {
    const opts = [`<option value="-1">${esc(t('imp.opt_skip'))}</option>`];
    for (let i = 0; i < cols; i++) {
      const head = headers[i] ? ` — ${esc(String(headers[i]).slice(0, 30))}` : '';
      opts.push(`<option value="${i}">${esc(t('imp.column', { col: _impColLetter(i) }))}${head}</option>`);
    }
    return `
      <label class="imp-map-row">
        <span class="imp-map-label">${esc(t(f.label))}${f.required ? ' *' : ''}</span>
        <select data-field="${f.key}">${opts.join('')}</select>
      </label>`;
  }).join('');

  document.querySelectorAll('#import-mapping select').forEach(sel => {
    const f = _IMP_FIELDS.find(x => x.key === sel.dataset.field);
    if (autoGuess && hasHeader) {
      const hit = headers.findIndex(h => h && f.guess.test(String(h)));
      sel.value = String(hit);
    } else if (prev[f.key] !== undefined) {
      sel.value = prev[f.key];
    }
    if (sel.selectedIndex < 0) sel.value = '-1';
  });
}

function _impRenderRawPreview() {
  const cols = _impColCount();
  const head = Array.from({ length: cols }, (_, i) => `<th>${_impColLetter(i)}</th>`).join('');
  const body = _impGrid.slice(0, 6).map(r =>
    `<tr>${Array.from({ length: cols }, (_, i) =>
      `<td title="${esc(r[i] ?? '')}">${esc(String(r[i] ?? '').slice(0, 40)) || '–'}</td>`).join('')}</tr>`
  ).join('');
  $('import-raw-table').innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`;
}

$('imp-has-header').addEventListener('change', () => _impRenderMapping(true));

/* ── Validierung ─────────────────────────────────────────────────────────── */

function _impParseDate(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return '';
  let y, m, d;
  let match;
  if ((match = s.match(/^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})$/))) {
    d = +match[1]; m = +match[2]; y = +match[3] < 100 ? 2000 + +match[3] : +match[3];
  } else if ((match = s.match(/^(\d{4})-(\d{2})-(\d{2})$/))) {
    y = +match[1]; m = +match[2]; d = +match[3];
  } else {
    return null;   // nicht als Datum lesbar
  }
  // Plausibilität (verhindert 31.02. usw.)
  const dt = new Date(y, m - 1, d);
  if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return null;
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function _impParsePriority(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return '';
  const hit = _IMP_PRIOS.find(p => p.toLowerCase() === s.toLowerCase());
  if (hit) return hit;
  const map = { low: 'Niedrig', medium: 'Mittel', normal: 'Mittel', high: 'Hoch',
                urgent: 'Kritisch', critical: 'Kritisch' };
  return map[s.toLowerCase()] ?? null;
}

function _impParseHours(raw) {
  const s = String(raw ?? '').trim().replace(',', '.').replace(/\s*h$/i, '');
  if (!s) return '';
  // streng: der ganze String muss die Zahl sein (parseFloat("3 Tage") wäre sonst 3)
  if (!/^\d+(\.\d+)?$/.test(s)) return null;
  const n = parseFloat(s);
  if (!isFinite(n) || n < 0 || n > 2000) return null;
  return n;
}

function impPreview() {
  const mapping = {};
  document.querySelectorAll('#import-mapping select').forEach(s => {
    mapping[s.dataset.field] = parseInt(s.value, 10);
  });
  if (mapping.title < 0) { alert(t('imp.assign_title_required')); return; }

  const hasHeader = $('imp-has-header').checked;
  const dataRows  = hasHeader ? _impGrid.slice(1) : _impGrid;
  _impValid = [];
  const rendered = [];

  dataRows.forEach((row, i) => {
    const cell = k => mapping[k] >= 0 ? String(row[mapping[k]] ?? '').trim() : '';
    const errors = [];
    const t = {
      title:       cell('title'),
      customer:    cell('customer'),
      ticket_id:   cell('ticket_id') ? normalizeTicketId(cell('ticket_id')) : '',
      project:     cell('project'),
      description: cell('description'),
      role: 'inbox', status: 'Neu', priority: 'Mittel',
    };
    if (!t.title) errors.push(window.t('imp.err_title_missing'));

    const due = _impParseDate(cell('due_date'));
    if (due === null) errors.push(window.t('imp.err_bad_date', { value: cell('due_date') }));
    else t.due_date = due;

    const prio = _impParsePriority(cell('priority'));
    if (prio === null) errors.push(window.t('imp.err_bad_priority', { value: cell('priority') }));
    else if (prio) t.priority = prio;

    const hours = _impParseHours(cell('estimated_hours'));
    if (hours === null) errors.push(window.t('imp.err_bad_hours', { value: cell('estimated_hours') }));
    else if (hours !== '') t.estimated_hours = hours;

    if (!errors.length) _impValid.push(t);
    rendered.push({ n: i + 1 + (hasHeader ? 1 : 0), t, errors });
  });

  const nOk = _impValid.length, nErr = rendered.length - nOk;
  $('import-summary').innerHTML =
    `<b>${nOk}</b> ${t('imp.ready_count', { n: nOk })}` +
    (nErr ? ` — <span class="imp-err-txt">${nErr} ${t('imp.errored_rows', { n: nErr })}</span>` : '');

  $('import-table').innerHTML = `
    <thead><tr>
      <th>${esc(t('imp.col_row'))}</th><th>${esc(t('imp.col_status'))}</th><th>${esc(t('imp.col_subject'))}</th><th>${esc(t('imp.col_customer'))}</th><th>${esc(t('imp.col_ticket'))}</th>
      <th>${esc(t('imp.col_project'))}</th><th>${esc(t('imp.col_due'))}</th><th>${esc(t('imp.col_prio'))}</th><th>${esc(t('imp.col_hours'))}</th>
    </tr></thead>
    <tbody>${rendered.map(r => `
      <tr class="${r.errors.length ? 'imp-err' : ''}">
        <td>${r.n}</td>
        <td title="${esc(r.errors.join(' · '))}">${r.errors.length ? '⚠ ' + esc(r.errors.join(' · ')) : '✓'}</td>
        <td title="${esc(r.t.title)}">${esc(r.t.title) || '–'}</td>
        <td title="${esc(r.t.customer)}">${esc(r.t.customer) || '–'}</td>
        <td>${esc(r.t.ticket_id) || '–'}</td>
        <td title="${esc(r.t.project)}">${esc(r.t.project) || '–'}</td>
        <td>${r.t.due_date ? fmtDate(r.t.due_date) : '–'}</td>
        <td>${esc(r.t.priority)}</td>
        <td>${r.t.estimated_hours ? fmtEstimate(r.t.estimated_hours) : '–'}</td>
      </tr>`).join('')}
    </tbody>`;

  _impShowStep(2);
  $('btn-imp-resolve').disabled = nOk === 0;
}

function impBack() {
  _impShowStep(_impStep === 3 ? 2 : 1);
}

function closeImport() {
  $('import-backdrop').classList.add('hidden');
  _impGrid = [];
  _impValid = [];
  _impFileName = '';
  _impStep = 1;
}

/* ── Schritt 3: Kundenauflösung ──────────────────────────────────────────── */

/* lower(name) → Stammkunden-Objekt aus dem globalen customers-Array */
function _impCustMap() {
  const m = {};
  (customers || []).forEach(c => { if (c && c.name) m[c.name.toLowerCase()] = c; });
  return m;
}

/* Aus der Vorschau kommend: alle Datei-Kunden zur Bestätigung/Auflösung zeigen.
   Ohne Kundennamen gibt es nichts aufzulösen → direkt importieren. */
function impResolveCustomers() {
  const rawNames = [...new Set(_impValid.map(x => (x.customer || '').trim()).filter(Boolean))]
                     .sort((a, b) => a.localeCompare(b, 'de'));
  if (!rawNames.length) { doImport(); return; }
  _impRenderResolve(rawNames);
  const dbtn = $('btn-do-import');   // Spinner-Text eines Vorlaufs zurücksetzen
  dbtn.disabled = false;
  dbtn.textContent = t('imp.resolve_import_btn');
  _impShowStep(3);
}

function _impRenderResolve(rawNames) {
  const cmap = _impCustMap();
  let nUnknown = 0;

  const custOpts = (customers || []).slice()
    .sort((a, b) => a.name.localeCompare(b.name, 'de'))
    .map(c => `<option value="cust:${esc(c.id)}">${esc(c.name)}${c.customer_number ? ' [' + esc(c.customer_number) + ']' : ''}</option>`)
    .join('');

  const rows = rawNames.map(raw => {
    const matched = cmap[raw.toLowerCase()];
    if (!matched) nUnknown++;
    const badge = matched
      ? `<span class="imp-res-badge matched">${esc(t('imp.res_matched'))}</span>`
      : `<span class="imp-res-badge unknown">${esc(t('imp.res_unknown'))}</span>`;
    return `
      <tr data-raw="${esc(raw)}">
        <td title="${esc(raw)}">${esc(raw) || '–'}</td>
        <td>${badge}</td>
        <td>
          <select class="imp-res-select" data-on-change="_impResSelChange(this)">
            <option value="__new__">${esc(t('imp.opt_new_customer'))}</option>
            ${custOpts}
          </select>
        </td>
        <td>
          <div class="imp-res-new${matched ? ' hidden' : ''}">
            <input class="imp-res-name" type="text" value="${esc(raw)}" placeholder="${esc(t('imp.new_name_ph'))}">
            <input class="imp-res-number" type="text" placeholder="${esc(t('imp.new_number_ph'))}">
          </div>
        </td>
      </tr>`;
  }).join('');

  $('import-resolve-summary').innerHTML =
    `${esc(t('imp.resolve_intro', { n: rawNames.length }))}` +
    (nUnknown ? ` — <span class="imp-err-txt">${esc(t('imp.resolve_unknown_count', { n: nUnknown }))}</span>` : '');

  $('import-resolve-table').innerHTML = `
    <thead><tr>
      <th>${esc(t('imp.col_file_customer'))}</th>
      <th>${esc(t('imp.col_status'))}</th>
      <th>${esc(t('imp.col_assignment'))}</th>
      <th>${esc(t('imp.col_new_record'))}</th>
    </tr></thead>
    <tbody>${rows}</tbody>`;

  // Select-Vorbelegung nach dem Einfügen setzen (gematcht → bestehender Kunde)
  document.querySelectorAll('#import-resolve-table tbody tr').forEach(tr => {
    const matched = cmap[tr.dataset.raw.toLowerCase()];
    tr.querySelector('.imp-res-select').value = matched ? 'cust:' + matched.id : '__new__';
  });
}

/* Neu-anlegen-Felder je Zeile ein-/ausblenden */
function _impResSelChange(sel) {
  const box = sel.closest('tr').querySelector('.imp-res-new');
  if (box) box.classList.toggle('hidden', sel.value !== '__new__');
}

/* Kunden auflösen (bestehende zuordnen / neue anlegen), Task-Namen umschreiben,
   dann den regulären Import ausführen. */
async function impFinishResolveAndImport() {
  const rows = [...document.querySelectorAll('#import-resolve-table tbody tr')];

  // Validierung: "Neu anlegen" braucht einen Namen
  let bad = false;
  rows.forEach(tr => {
    tr.classList.remove('imp-err');
    if (tr.querySelector('.imp-res-select').value === '__new__'
        && !tr.querySelector('.imp-res-name').value.trim()) {
      tr.classList.add('imp-err'); bad = true;
    }
  });
  if (bad) { alert(t('imp.err_new_name_required')); return; }

  const btn = $('btn-do-import');
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> ${esc(t('imp.resolving'))}`;

  const nameMap  = {};   // rawName → kanonischer Zielname
  const createdL = {};   // lower(neuerName) → kanonischer Name (Dedupe im Lauf)
  const cmap     = _impCustMap();

  for (const tr of rows) {
    const raw = tr.dataset.raw;
    const sel = tr.querySelector('.imp-res-select');
    if (sel.value.startsWith('cust:')) {
      const c = (customers || []).find(x => 'cust:' + x.id === sel.value);
      nameMap[raw] = c ? c.name : raw;
    } else {
      const name   = tr.querySelector('.imp-res-name').value.trim();
      const number = tr.querySelector('.imp-res-number').value.trim();
      const lower  = name.toLowerCase();
      if (createdL[lower]) { nameMap[raw] = createdL[lower]; continue; }   // schon in diesem Lauf angelegt
      const existing = cmap[lower];
      if (existing) { nameMap[raw] = createdL[lower] = existing.name; continue; }   // Duplikat-Guard
      const res = await api('POST', '/api/customers', { name, customer_number: number });
      const canonical = (res && res.name) ? res.name : name;
      nameMap[raw] = createdL[lower] = canonical;
      if (res && res.id) { customers.push(res); cmap[canonical.toLowerCase()] = res; }
    }
  }

  // Globale Kundenliste + Board-Filter aktualisieren, damit neue Kunden sofort auftauchen
  const fresh = await api('GET', '/api/customers');
  if (Array.isArray(fresh)) customers = fresh;
  if (typeof _refreshCustomerList === 'function') _refreshCustomerList();

  // Aufgaben auf die kanonischen Kundennamen umschreiben
  _impValid.forEach(x => {
    const raw = (x.customer || '').trim();
    if (raw && nameMap[raw]) x.customer = nameMap[raw];
  });

  await doImport();
}

/* ── Import ausführen ────────────────────────────────────────────────────── */

async function doImport() {
  const btn = $('btn-do-import');
  const n   = _impValid.length;
  btn.disabled  = true;
  btn.innerHTML = `<span class="spinner"></span> ${esc(t('imp.classifying'))}`;
  $('import-summary').innerHTML =
    `<div class="import-loading"><span class="spinner"></span>` +
    `${esc(t('imp.importing', { n }))}</div>`;
  const r = await api('POST', '/api/import', { tasks: _impValid, filename: _impFileName });
  if (!apiOk(r)) {   // nichts importiert: Dialog offen lassen, damit nichts verloren geht
    btn.disabled = false;
    btn.textContent = t('imp.resolve_import_btn');
    $('import-summary').textContent = '';
    alert(apiErr(r));
    return;
  }
  closeImport();
  await loadAll();
  if (r.skipped && r.skipped.length) {
    alert(t('imp.skipped_head', { n: r.skipped.length }) + '\n\n'
      + r.skipped.slice(0, 10).map(x => `• ${x.title || t('imp.skipped_row', { n: x.row })}: ${x.error}`).join('\n')
      + (r.skipped.length > 10 ? '\n…' : ''));
  }
  if (r.classify_errors && r.classify_errors.length) {
    alert(
      t('imp.classify_failed_head', { n: r.imported }) + '\n\n' +
      r.classify_errors.join('\n') +
      '\n\n' + t('imp.classify_failed_tail')
    );
  }
}
