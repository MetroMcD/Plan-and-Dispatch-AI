/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* ── Aktivitätsprotokoll in der Sprache des Benutzers ────────────────────────
   Der Server schreibt das Protokoll deutsch in die Datenbank (ein Eintrag, viele Leser).
   Übersetzt wird erst beim Anzeigen — so gilt es auch für alle alten Einträge.
   Eigene Texte (Titel, Namen, Begründungen) bleiben, wie sie sind.
   Neuer Protokolltext im Server ⇒ Regel hier; tests/test_activity_text.py meldet fehlende. */

const _ACT_FIELD = {
  'Status': 'Status', 'Zugewiesen an': 'Assigned to', 'Priorität': 'Priority', 'Fällig bis': 'Due by',
  'Warte auf Kunde': 'Waiting for customer', 'Wiedervorlage': 'Follow-up', 'Manuell planen': 'Plan manually',
  'Nachtrag': 'Change request', 'Aufwand': 'Effort', 'Meilenstein': 'Milestone', 'Aufgabentyp': 'Task type',
  'Titel': 'Title', 'Beschreibung': 'Description', 'Kunde': 'Customer', 'Projekt': 'Project',
};
const _ACT_FREQ = { 'wöchentlich': 'weekly', 'alle 2 Wochen': 'every 2 weeks', 'monatlich': 'monthly' };
const _ACT_DAY  = { montags: 'on Mondays', dienstags: 'on Tuesdays', mittwochs: 'on Wednesdays', donnerstags: 'on Thursdays',
                    freitags: 'on Fridays', samstags: 'on Saturdays', sonntags: 'on Sundays' };
const _ACT_ACTOR = { 'KI': 'AI', 'KI-Wächter': 'AI guard', 'Planung': 'Planning', 'KI-Agent': 'AI agent',
                     'ERP-Schnittstelle': 'ERP interface' };

const _actH = s => s.replace(/(\d),(\d)/g, '$1.$2');   // Stunden: 2,5 → 2.5

/* Zusatz in Klammern hinter „Feld → Wert" */
const _ACT_SUFFIX = [
  [/^nicht vor dem Vorgänger: (.*)$/s, m => `not before its predecessor: ${m[1]}`],
  [/^mit Vorgänger verschoben: (.*)$/s, m => `moved with its predecessor: ${m[1]}`],
  [/^vom Meilenstein übernommen$/, () => 'taken from the milestone'],
  [/^mit dem Go-Live verschoben$/, () => 'moved with the go-live'],
  [/^aus Go-Live abgeleitet$/, () => 'derived from the go-live'],
  [/^Projekt geplant$/, () => 'project planned'],
  [/^Projekt aktiv$/, () => 'project active'],
  [/^Projekt pausiert$/, () => 'project paused'],
  [/^Projekt abgeschlossen$/, () => 'project closed'],
];

const _ACT_RULES = [
  // Anlage
  [/^Aufgabe erstellt$/, () => 'Task created'],
  [/^Unteraufgabe erstellt$/, () => 'Subtask created'],
  [/^Aufgabe erstellt \(Excel-Import(.*)\)$/s, m => `Task created (Excel import${m[1]})`],
  [/^Aufgabe erstellt \(AI aus Text\)$/, () => 'Task created (AI from text)'],
  [/^Aufgabe erstellt \(Outlook: (.*)\)$/s, m => `Task created (Outlook: ${_actUnknown(m[1])})`],
  [/^Aufgabe erstellt \((.*)\)$/s, m => `Task created (${m[1]})`],
  [/^aus Auftrag eingelesen(.*)$/s, m => `Read from order${m[1]}`],
  [/^Aufgabe archiviert(.*)$/s, m => `Task archived${m[1]}`],
  [/^Aus dem Archiv wiederhergestellt$/, () => 'Restored from the archive'],
  // Budget und Zeiten
  [/^Budget automatisch freigegeben: (.*) aus dem Projektbudget$/, m => `Budget released automatically: ${_actH(m[1])} from the project budget`],
  [/^Budgetfreigabe entfallen: Projekt gewechselt$/, () => 'Budget release dropped: project changed'],
  [/^Budgetfreigabe entfallen: (.*) übersteigen das restliche Projektbudget$/, m => `Budget release dropped: ${_actH(m[1])} exceed the remaining project budget`],
  [/^Budgetfreigabe zurückgenommen$/, () => 'Budget release withdrawn'],
  [/^Budgeterweiterung automatisch freigegeben: (.*) aus dem Projektbudget$/, m => `Budget extension released automatically: ${_actH(m[1])} from the project budget`],
  [/^Budgeterweiterung angefordert: (.*) \(freigegeben sind (.*)\)$/, m => `Budget extension requested: ${_actH(m[1])} (${_actH(m[2])} released)`],
  [/^Budgeterweiterung freigegeben: (.*) \(gesamt (.*)\)$/, m => `Budget extension released: ${_actH(m[1])} (total ${_actH(m[2])})`],
  [/^Budget freigegeben \(ohne Stundenangabe\)$/, () => 'Budget released (no hours given)'],
  [/^Budget freigegeben: (.*)$/, m => `Budget released: ${_actH(m[1])}`],
  [/^Budgetklärung: (.*) aus dem Projektbudget umgebucht$/, m => `Budget clarification: ${_actH(m[1])} moved from the project budget`],
  [/^Budgetklärung: (.*?) umgebucht an (.*)$/s, m => `Budget clarification: ${_actH(m[1])} moved to ${m[2]}`],
  [/^Budgetklärung: (.*?) umgebucht von (.*)$/s, m => `Budget clarification: ${_actH(m[1])} moved from ${m[2]}`],
  [/^Budgetklärung: Nachtrag über (.*) freigegeben$/, m => `Budget clarification: change request for ${_actH(m[1])} released`],
  [/^Budgetklärung: (.*) als Gewährleistung gebucht$/, m => `Budget clarification: ${_actH(m[1])} booked as warranty`],
  [/^Budget überschritten \((.*?) von (.*?)\) — Begründung: (.*)$/s, m => `Budget exceeded (${_actH(m[1])} of ${_actH(m[2])}) — reason: ${m[3]}`],
  [/^Zeit erfasst: (\S+) h (.*)$/s, m => `Time recorded: ${_actH(m[1])} h ${tActivity(m[2])}`],
  [/^Zeiterfassung gelöscht: (\S+) h (.*)$/s, m => `Time entry deleted: ${_actH(m[1])} h ${tActivity(m[2])}`],
  [/^Überbuchung freigegeben: (.*)$/, m => `Overbooking approved: ${_actH(m[1])}`],
  [/^Überbuchung auf Gewährleistung gesetzt: (.*)$/, m => `Overbooking set to warranty: ${_actH(m[1])}`],
  [/^Überbuchung aufgeteilt: (\S+) h (.*) \+ (\S+) h Gewährleistung$/, m => `Overbooking split: ${_actH(m[1])} h ${tActivity(m[2])} + ${_actH(m[3])} h warranty`],
  // Verkettung, Abwesenheit
  [/^Vorgänger hinzugefügt: (.*)$/s, m => `Predecessor added: ${m[1]}`],
  [/^Nachfolger hinzugefügt: (.*)$/s, m => `Successor added: ${m[1]}`],
  [/^Verkettung entfernt: (.*)$/s, m => `Dependency removed: ${m[1]}`],
  [/^Abwesenheit geklärt: verschoben$/, () => 'Absence resolved: moved'],
  [/^Abwesenheit geklärt: übergeben$/, () => 'Absence resolved: handed over'],
  // KI, Agent, Planung
  [/^Mögliche Prompt-Injection erkannt — (?:AI|KI)-Verarbeitung blockiert$/, () => 'Possible prompt injection detected — AI processing blocked'],
  [/^Titel korrigiert \(Rechtschreibung\): (.*)$/s, m => `Title corrected (spelling): ${m[1]}`],
  [/^Felder per Analyse befüllt \(noch nicht zugewiesen\)$/, () => 'Fields filled in by analysis (not assigned yet)'],
  [/^Vorschlag: (.*)$/s, m => `Proposal: ${_actRule(m[1])}`],
  [/^Automatisch zugewiesen: (.*)$/s, m => `Assigned automatically: ${_actRule(m[1])}`],
  [/^Manuell zu planen: Verarbeitung (.*?)× fehlgeschlagen \((.*)\)$/s, m => `To be planned manually: processing failed ${m[1]}× (${_actRule(m[2])})`],
  [/^Manuell zu planen: (.*)$/s, m => `To be planned manually: ${_actRule(m[1])}`],
  [/^Konfidenz (.*) unter Schwelle (.*)$/, m => `confidence ${m[1]} below threshold ${m[2]}`],
  [/^Konfidenz (.*)$/, m => `confidence ${m[1]}`],
  [/^Aufgabe oder Zielperson unklar bzw\. Ausnahme$/, () => 'task or person unclear, or an exception'],
  [/^(?:AI|KI): Aufgabe oder Zielperson unklar bzw\. Ausnahme → manuell planen$/, () => 'AI: task or person unclear, or an exception → plan manually'],
  [/^keine passende Person oder Kapazität$/, () => 'no matching person or capacity'],
  [/^Kapazität reicht nicht$/, () => 'not enough capacity'],
  [/^Verarbeitung fehlgeschlagen$/, () => 'processing failed'],
  [/^Niemand verfügbar$/, () => 'nobody available'],
  [/^(?:AI|KI)-Rolle (.*) unbekannt → zweite Wahl (.*)$/s, m => `AI role ${m[1]} unknown → second choice ${m[2]}`],
  [/^(?:AI|KI)-Rolle (.*) unbekannt → manuell planen$/s, m => `AI role ${m[1]} unknown → plan manually`],
  [/^Top-Treffer (.*) ist (bis \S+|im Planungszeitraum \(.*? Tage\)) ausgelastet → zweite Wahl (.*)$/s, m => `Best match ${m[1]} is fully booked ${_actWithin(m[2])} → second choice ${m[3]}`],
  [/^(.*) (bis \S+|im Planungszeitraum \(.*? Tage\)) ausgelastet → manuell planen$/s, m => `${m[1].replace(' und ', ' and ')} fully booked ${_actWithin(m[2])} → plan manually`],
  [/^(.*) ist ausgelastet → bleibt beim bisherigen Zuständigen$/s, m => `${m[1]} is fully booked → stays with the current person`],
  [/^Beginnt erst am (.*), weil vorher Vorgänger fertig werden müssen$/, m => `Starts only on ${m[1]} because predecessors have to be finished first`],
  [/^Beginnt laut Planung erst am (.*) — das Zielfenster von (.*) Werktag\(en\) für (.*)-Aufgaben reicht nicht \(zu viele dringende Aufgaben bei (.*)\)$/s,
    m => `According to the plan starts only on ${m[1]} — the target window of ${m[2]} working day(s) for ${tPrio(m[3])} tasks is not enough (too many urgent tasks for ${m[4]})`],
  // Schnittstellen
  [/^Im Quellsystem geschlossen$/, () => 'Closed in the source system'],
  [/^Im Quellsystem wieder geöffnet$/, () => 'Reopened in the source system'],
  [/^Update aus Quellsystem: (.*)$/, m => `Update from the source system: ${m[1].split(', ').map(f => _ACT_FIELD[f] || f).join(', ')}`],
  [/^E-Mail angehängt \(Outlook: (.*)\)$/s, m => `E-mail attached (Outlook: ${_actUnknown(m[1])})`],
  [/^Neue E-Mail — Aufgabe (.*)$/, m => `New e-mail — task ${m[1].replace('aus dem Archiv geholt', 'taken out of the archive').replace('wieder geöffnet', 'reopened').replace(' und ', ' and ')}`],
  [/^(?:AI|KI)-Kundenzuordnung fehlgeschlagen — bitte Kunde von Hand setzen$/, () => 'AI customer matching failed — please set the customer by hand'],
  [/^(?:AI|KI) — Kunde aus Absenderdomain: (.*)$/s, m => `AI — customer from sender domain: ${m[1]}`],
  [/^Kunde aus (.*?) → (.*)$/s, m => `Customer from ${m[1]
    .replace(/^Absenderdomain/, 'sender domain').replace('Kundennummer im Text', 'customer number in the text')
    .replace('Kundenname im Text', 'customer name in the text').replace('Ticketbezug', 'ticket reference')
    .replace('(Namensabgleich)', '(name matching)').replace('(Originalabsender der Weiterleitung)', '(original sender of the forwarded mail)')
    .replace('(Empfänger der gesendeten Mail)', '(recipient of the sent mail)')} → ${m[2]}`],
  [/^Absenderdomain (\S+) gehört zu mehreren Kunden — .*$/, m => `Sender domain ${m[1]} belongs to several customers — marked as ambiguous, no longer assigned automatically`],
  [/^Absenderdomain (\S+) für (.*) vorgemerkt — .*$/s, m => `Sender domain ${m[1]} noted for ${m[2]} — learned with the next identical assignment`],
  [/^Absenderdomain (\S+) von (.*) zu (.*) umgehängt$/s, m => `Sender domain ${m[1]} moved from ${m[2]} to ${m[3]}`],
  [/^Absenderdomain (\S+) dem Kunden (.*) zugeordnet$/s, m => `Sender domain ${m[1]} assigned to customer ${m[2]}`],
  // Serien
  [/^Wiederkehrend → nein$/, () => 'Recurring → no'],
  [/^Wiederkehrend → (wöchentlich|alle 2 Wochen|monatlich) (\S+), (.*?) je Termin, (.*), (Budget läuft mit|festes Kontingent)$/, m =>
    `Recurring → ${_ACT_FREQ[m[1]]} ${_ACT_DAY[m[2]] || m[2]}, ${_actH(m[3])} per date, ${m[4]
      .replace('bis Projektende', 'until project end').replace(/^bis /, 'until ').replace(/ Termine$/, ' dates')}, ${
      m[5] === 'festes Kontingent' ? 'fixed quota' : 'running budget'}`],
  [/^Serie läuft bis (.*) \(bisher (.*)\), angepasst an das Projektende$/, m => `Series runs until ${m[1]} (previously ${m[2]}), adjusted to the project end`],
  [/^Termin (\d{4}-\d{2}-\d{2}.*)$/, m => `Date ${_actH(m[1]).replace('entfällt', 'cancelled').replace('findet statt', 'takes place')}`],
];

function _actUnknown(s) { return s === '(unbekannt)' ? '(unknown)' : s; }
function _actWithin(s) {
  return s.replace(/^bis /, 'until ').replace(/^im Planungszeitraum \((.*) Tage\)$/, 'in the planning period ($1 days)');
}

function _actRule(text) {
  for (const [re, fn] of _ACT_RULES) {
    const m = re.exec(text);
    if (m) return fn(m);
  }
  // „Feld → Wert (Zusatz)"
  const m = /^(.+?) → (.*)$/s.exec(text);
  if (!m || !_ACT_FIELD[m[1]]) return text;
  let wert = m[2], zusatz = '';
  const k = /^(.*?) \((.*)\)$/s.exec(wert);
  const s = k && _ACT_SUFFIX.map(([re, fn]) => { const x = re.exec(k[2]); return x && fn(x); }).find(Boolean);
  if (s) { wert = k[1]; zusatz = ` (${s})`; }
  if (m[1] === 'Status') wert = tStatus(wert);
  else if (m[1] === 'Priorität') wert = tPrio(wert);
  else if (m[1] === 'Aufwand') wert = _actH(wert);
  else if (m[1] === 'Zugewiesen an') wert = wert === 'Eingang' ? tRole('inbox') : wert;
  else if (['Warte auf Kunde', 'Manuell planen', 'Nachtrag'].includes(m[1])) wert = { ja: 'yes', nein: 'no' }[wert] || wert;
  return `${_ACT_FIELD[m[1]]} → ${wert}${zusatz}`;
}

function tAction(text) { return LANG === 'de' ? (text ?? '') : _actRule(String(text ?? '')); }
function tActor(name)  { return LANG === 'de' ? (name ?? '') : (_ACT_ACTOR[name] || name || ''); }
