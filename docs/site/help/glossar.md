# Glossar

Kurz erklärte Begriffe. Ausführlicher stehen sie im [Benutzer-Handbuch](user-handbuch.md), [Admin-Handbuch](admin-handbuch.md) und den [KI-Funktionen](ki-funktionen.md).

## Board & Aufgaben

- **Board** — die Startseite: Aufgaben als Kacheln in Spalten je Mitarbeiter.
- **Rolle / Mitarbeiter / Spalte** — dasselbe: jede Board-Spalte gehört einem Mitarbeiter (einer „Rolle"). Angelegt unter Admin → Mitarbeiter.
- **Hilfe-Assistent** — der runde Knopf mit der Sprechblase unten links (Konto-Menü → *Hilfe*); beantwortet Fragen zur aktuellen Ansicht aus dem Handbuch (Details: [Benutzer-Handbuch](user-handbuch.md#hilfe-assistent-runder-knopf-unten-links)).
- **So funktioniert’s** — die Anleitung in Bildern (Konto-Menü → *So funktioniert’s*): [Rundblick](guide.html#rundblick), Ablauf eines Projekts in 14 Schritten und Einrichtung für Admins.
- **Tastenkürzel & Legende** (früher *Kurz-Hilfe*) — Konto-Menü → *Tastenkürzel & Legende*: Tastenkürzel, Kachel-Kennzeichen und Farblogik auf einen Blick; führt weiter zu Hilfe-Assistent, Handbuch und Anleitung. Konto-Menü → *Hilfe* öffnet den Hilfe-Assistenten.
- **Externe Kopie** — zweiter Speicherort (WebDAV, S3 oder SFTP), an den jede neue Sicherung automatisch kopiert wird, auf Wunsch AES-256-verschlüsselt (siehe [Admin-Handbuch](admin-handbuch.md#2--kopie-an-einen-externen-speicher)).
- **Wartungsmodus** — kurzer Zustand während einer Rücksicherung: neue Anfragen werden abgewiesen, Hintergrundaufgaben pausieren (Details: [Admin-Handbuch → Datensicherung](admin-handbuch.md#1--sicherungen)).
- **Eingang** — die feste Spalte für neue, noch nicht zugewiesene Aufgaben. Ziel der ERP-/HubSpot-Schnittstelle und des Imports.
- **Aufgabe** — die Arbeitseinheit, die einem Mitarbeiter zugeordnet und erledigt wird (Nummer, Titel, Auftraggeber usw.). Ein **Ticket** ist dagegen der Vorgang in einem Fremdsystem (z. B. ERP, HubSpot), aus dem eine Aufgabe entstehen kann.
- **Unteraufgabe** — Teilaufgabe mit eigener Zuständigkeit, Status und Budget. Erscheint als eigene Kachel (Verweis „↳ Hauptaufgabe").
- **Verkettung / Vorgänger / Nachfolger** — Verknüpfung zweier Aufgaben (Ende→Start): die Nachfolgerin ist startbereit, sobald alle Vorgänger erledigt sind. Aufgaben mit offenen Vorgängern zeigen die Pille „wartet auf n". Der Nachfolger wird nie vor seinem Vorgänger geplant; am selben Tag nur, wenn beide in den Arbeitstag passen.
- **Sichtbarkeitsstufe** — was ein Benutzer auf dem Board sieht: nur eigene Aufgaben, eigenes Team, eigenes Team + ausgewählte Teams oder alle. Am Team festgelegt, am Benutzer abweichend einstellbar.
- **Zuweisungsrechte** — was ein Mitglied mit Aufgaben tun darf: aus dem Eingang nehmen, von Kollegen nehmen, an Kollegen abgeben (je im eigenen Team und teamübergreifend). Zwischen zwei anderen umhängen dürfen nur Planer.
- **Portfolio** — unternehmensweite Management-Ansicht mit Kennzahlen, kritischen Themen und Projektampeln; eigenes Zusatzrecht *Portfolio-Übersicht*.
- **Beteiligte** — Personen, die einer Aufgabe als Chips zugeordnet werden (Stammdaten).
- **Aufgabentyp** — frei definierbare Kategorie einer Aufgabe (höchstens 20 Zeichen), gepflegt unter ☰ → Stammdaten → Aufgabentypen (siehe [Benutzer-Handbuch](user-handbuch.md#aufgabentypen-und-beteiligte)).
- **Strukturierte Aufgabe** — der von der KI (oder von Hand) aufbereitete Aufgabentext im Aufgaben-Dialog; er fließt in den E-Mail-Entwurf (siehe [Benutzer-Handbuch](user-handbuch.md#neue-aufgabe-und-ki-knöpfe)).
- **Archiv** — Ablage für erledigte Aufgaben: ☰ → Archiv archiviert Erledigte, die älter als 4 Wochen sind; sie verschwinden vom Board, bleiben auswertbar und lassen sich wiederherstellen (siehe [Benutzer-Handbuch](user-handbuch.md#archiv)). Archiviert wird nur Erledigtes; die erledigten Aufgaben eines abgeschlossenen Projekts wandern 8 Wochen nach dessen Abschluss automatisch hinein.
- **Mehrfachauswahl** — mehrere Kacheln per Checkbox markieren; die Leiste unten bietet Status setzen, Projekt setzen, Auto-Verteilung und Löschen für alle markierten (siehe [Bulk-Aktionen](user-handbuch.md#bulk-aktionen-mehrfachauswahl)).
- **Spaltengruppe** — Board-Spalten gruppenweise nach Team oder Standort unter einer Leiste, die sich wie in Excel zu einem schmalen Register zuklappen lässt (siehe [Spaltengruppen](user-handbuch.md#spaltengruppen)).
- **Kompakte Ansicht** — ☰ → *Kompakte Ansicht*: dichtere Kacheln mit nur Nummer, Titel, Kunde und Frist; *Normale Ansicht* schaltet zurück (siehe [Werkzeugmenü](user-handbuch.md#3--werkzeuge-und-konto)).
- **Befehlspalette** — `Strg/Cmd + K` oder ☰ → *Befehl suchen*: Suchfeld, über das sich Ansichten, Menüpunkte und Aufgaben per Tastatur aufrufen lassen (siehe [Befehlspalette](user-handbuch.md#befehlspalette)).
- **Profilbild** — eigenes Foto in den Benutzereinstellungen; ersetzt die Initialen im Konto-Knopf und erscheint erst mit Freigabe auch für Kollegen (siehe [Benutzereinstellungen](user-handbuch.md#benutzereinstellungen-dialog)).

## Status (Aufgaben)

- **Neu** — frisch angelegt / noch nicht begonnen.
- **In Bearbeitung** — wird gerade bearbeitet.
- **Erledigt** — abgeschlossen (Titel durchgestrichen).
- **Zurückgestellt** — pausiert. Zählt **nicht** als aktiv (nicht in Überfällig/Kritisch/Kapazität).

## Priorität

**🟢 Niedrig · 🟡 Mittel · 🔴 Hoch · 🚨 Kritisch.** Standard bei neuen Aufgaben: *Mittel*.

## Termine & Erinnerungen

- **Frist / Fällig bis** — Fälligkeitsdatum. Überfällige Fristen werden rot dargestellt.
- **Wiedervorlage** — Erinnerungsdatum zum Nachhaken. Ab diesem Tag erscheint die Aufgabe in der Wiedervorlage-Leiste (🔔).
- **Wartet auf Rückmeldung** — Kennzeichen einer Aufgabe, die nicht weitergeht, bis jemand anderes antwortet: der Auftraggeber, ein Kollege oder ein Lieferant (rote Kachel). Zählt nicht als aktiv.
- **Manuell planen (📌)** — die Auto-Verteilung fand keine freie Kapazität; die Aufgabe bleibt zur manuellen Zuordnung im Eingang (blaue Kachel).

## Projekte & Meilensteine

- **Projekt** — Bündelung von Aufgaben unter einem Kunden.
- **Meilenstein** — Zwischenziel eines Projekts mit Termin, dem Aufgaben zugeordnet werden (Name, Fälligkeit, Beschreibung, KI-Stichwörter).
- **Projektvorlage** — legt fest, mit welchen Meilensteinen ein neues Projekt startet: *IT-Einführung* (zwölf Phasen, PRINCE2-angelehnt), *Allgemein* (drei neutrale Meilensteine) oder *Leer*. Automatisch entstehende Projekte bekommen den Standard (Admin → Projekte & Aufgaben).
- **KI-Stichwörter** — Schlagwörter je Meilenstein, mit denen die KI Aufgaben dem richtigen Meilenstein zuordnet.
- **Wunschtermin / Zieltermin geplant** — Wunschtermin des Auftraggebers bzw. verbindlicher Termin, zu dem das Projekt sein Ergebnis liefern soll (bei IT-Einführungen der Go-Live). Bezugstermin für abgeleitete Fristen ist der geplante Zieltermin, sonst der Wunschtermin (Details: [Benutzer-Handbuch](user-handbuch.md#zieltermin-risiko-und-fortschritt)).
- **Wochen vor Zieltermin** — Abstand eines Meilensteins zum Zieltermin; daraus wird sein Termin abgeleitet (0 = Woche des Zieltermins, negativ = danach).
- **Zieltermin-Risiko** — Bewertung einer offenen Aufgabe anhand ihrer Prognose (Frist bzw. letzter verplanter Tag): Zieltermin, Meilenstein oder Wunschtermin gefährdet, nicht bewertbar oder im Plan.
- **Basisplan** — eingefrorener Stand des ersten geplanten Zieltermins samt Meilensteinterminen; spätere Verschiebungen erscheinen als **Abweichung** in Arbeitstagen (*„+15 AT ggü. Basisplan"*). Neu setzen über den Zieltermin-Dialog.
- **Projektleiter** — die am Projekt eingetragene verantwortliche Person (Stammdaten → Projekte); sie erhält Budget-Meldungen und Zieltermin-Hinweise an der Glocke und entscheidet über offene Überbuchungen (siehe [Benutzer-Handbuch](user-handbuch.md#überbuchungen-prüfen-projektleiter)).
- **Wiederkehrende Aufgabe** — eine Aufgabe mit festen Terminen (z. B. Jour fixe) statt einer Karte je Termin. Ihr Budget läuft mit der Zahl der Termine mit oder ist ein festes Kontingent. Siehe [Wiederkehrende Aufgaben](user-handbuch.md#wiederkehrende-aufgaben-jour-fixe-serie).
- **Restaufwand** — Stunden, die eine Aufgabe voraussichtlich noch braucht: Aufwand − Ist, vom Bearbeiter korrigierbar; bei Erledigt 0. Kapazität, Auslastung und Tagesplanung rechnen mit dem Restaufwand.
- **Prognose** — voraussichtliche Gesamtstunden: Ist + Restaufwand. Projektseite und Portfolio vergleichen sie mit dem Budget.
- **Budgetklärung** — Stunden, um die die Prognose einer Aufgabe ihr Budget übersteigt. Geklärt per Umbuchung, Nachtrag oder Gewährleistung, auch kombiniert.
- **Umbuchung** — Budget wandert aus dem unverteilten Projektbudget oder dem ungenutzten Budget (Budget − Prognose) einer anderen Aufgabe desselben Projekts.
- **Ad-hoc-Aufgabe** — sofort buchbar ohne Budgetfreigabe (z. B. Support); Aufgaben aus Tickets sind es automatisch.
- **Fortschritt (Ist/Plan)** — Ist = Ist-Stunden ÷ Prognose (erledigte Aufgaben zählen voll), Plan = was laut Tagesplanung und Fristen heute fertig sein sollte.

## Aufwand, Kapazität & Auslastung

- **Aufwand (Schätzung)** — geschätzte Stunden je Aufgabe, in festen Stufen (0,5 h bis 80 h). **8 h = 1 Personentag.**
- **Wochenstunden** — verfügbare Arbeitsstunden/Woche eines Mitarbeiters.
- **Puffer %** — Anteil für Administration/Sonstiges, der vor der Berechnung abgezogen wird.
- **Netto-Kapazität** — Wochenstunden − Puffer. Basis für Auslastung und Auto-Verteilung.
- **Arbeitstage** — an welchen Wochentagen die Wochenstunden eines Mitarbeiters anfallen (Pflege: Admin → Mitarbeiter). Nichts gepflegt bedeutet Mo–Fr. Sie entscheiden, welche Tage eine Abwesenheit kostet, nicht wie hoch die Kapazität insgesamt ist.
- **Abwesenheit** — Zeitraum, in dem ein Mitarbeiter nicht verfügbar ist (Urlaub, Krank, Fortbildung, Sonstiges). Senkt die Netto-Kapazität um die betroffenen **Arbeitstage** — überall gleich: Spaltenkopf, Auslastung, „Meine Aufgaben", Briefing, Auto-Verteilung. Verschiebt **keine** Termine.
- **Feiertag** — ganzer freier Tag, vom Admin gepflegt (Admin → Abwesenheit, je Standort oder für alle). Senkt die Kapazität wie ein Abwesenheitstag, zählt aber innerhalb einer Abwesenheit nicht doppelt; im Kalender getönt und beschriftet.
- **Aktionsliste** — Liste der Aufgaben, die während einer Abwesenheit fällig sind, mit einer Entscheidung je Aufgabe: ignorieren, verschieben oder umverteilen. Öffnet sich nach dem Speichern einer Abwesenheit, wenn Aufgaben betroffen sind.
- **Team-Band** — schmale Zeile über einer Kalenderwoche in „Meine Aufgaben" → Kalender: wer aus dem Kollegium an welchem Arbeitstag fehlt (Initialen, Name und Art im Tooltip). Erscheint nur, wenn in der Woche jemand fehlt.
- **Halber Tag** — eine Abwesenheit, die mittags beginnt oder mittags endet; der betroffene Randtag zählt 0,5 statt 1. Ein einzelner Tag ist entweder halb oder ganz.
- **Auslastung** — Verhältnis geschätzter Stunden zur Netto-Kapazität. In der **Auslastungssicht** füllt sich die Zelle von unten bis zur Auslastung (gelb → grün → orange), rot markiert nur die Überbuchung (> 100 %). Der **Board-Spaltenkopf** zeigt dieselbe Rechnung als Zahl („14 / 64 h") mit derselben Regel — Unterauslastung ist beim Arbeiten kein Befund.

## Dispatch (Verteilung)

- **KI-Vorschlag** — die KI schlägt für eine Aufgabe Mitarbeiter, Priorität, Aufwand und mehr vor (früher „Dispatch“ oder „Klassifizierung“).
- **Auto-Verteilung** — analysiert **alle** verteilbaren Eingangs-Aufgaben (nach Priorität und Frist sortiert, blockweise mit Fortschritt) und zeigt die Zuordnung vor dem Schreiben in einer Bestätigungsmaske. Die ältere Fassung ohne Rückfrage (max. 8 pro Lauf) bedient weiterhin die App.
- **Skill-Tags** — komma-getrennte Stichwörter je Mitarbeiter; Vorfilter für die Dispatch-Shortlist.
- **KI-Wächter** — prüft jeden Text vor dem KI-Aufruf auf untergeschobene Anweisungen (Prompt-Injection) und blockiert ihn bei einem Treffer; eingestellt unter Admin → KI-Einstellungen (siehe [Admin-Handbuch](admin-handbuch.md#karte-ki-wächter--prompt-injection-prüfung)).
- **Verteil-Agent** — Hintergrund-Agent „Eingangs-Verteilung“: verteilt neue Aufgaben im Eingang im Intervall automatisch, nur eindeutige und vollständig platzierbare; eingerichtet unter Admin → KI-Agenten.
- **Shortlist** — die Top-10-Kandidaten, die in den KI-Prompt gehen.
- **role_alt (Zweit-Treffer)** — Ausweichmitarbeiter, falls der Top-Treffer ausgelastet ist.

## Zeiterfassung & Budget

- **Leistungsart** — z. B. Abrechenbar / Gewährleistung / Hotline.
- **Budget** — der geschätzte Aufwand einer Aufgabe. Wird er (über den Schwellwert) überschritten, ist beim Buchen eine **Begründung** Pflicht.
- **Frei zur Verteilung** — in der Budgetzeile des Aufgabendialogs: `Budget − direkt auf der Hauptaufgabe gebuchte Zeit − an Unteraufgaben verteiltes Budget`. Wie viel Budget noch weder direkt verbraucht noch an Unteraufgaben reserviert ist.
- **Budgetprüfung** — Prüfung beim Zeitbuchen: übersteigt die Summe der Zeiten das Budget über die vom Admin eingestellte Toleranz, ist eine Begründung Pflicht (siehe [Zeiterfassung](user-handbuch.md#6-zeiterfassung), Einstellung: [Admin-Handbuch](admin-handbuch.md#karte-budgetregeln)).
- **Budgetfreigabe** — Genehmigung der geschätzten Stunden einer Aufgabe durch Planer, Admin oder Projektleiter; ohne sie ist die Zeiterfassung je nach Einstellung gesperrt (siehe [Budget freigeben](user-handbuch.md#budget-freigeben)).
- **Projektbudget** — freigegebene Stunden eines Projekts, aus denen passende neue Aufgaben automatisch freigegeben werden.
- **Auftrag einlesen** — übernimmt E-Mail-Verlauf und Angebot als geprüfte Aufgabenliste in ein Projekt (siehe [Auftrag einlesen](user-handbuch.md#auftrag-einlesen-e-mails-und-angebot-in-aufgaben-übernehmen)).
- **Nachtrag** — Kennzeichen für eine Aufgabe, die nicht im ursprünglichen Projektumfang enthalten und nicht eingepreist war (siehe [Nachtrag kennzeichnen](user-handbuch.md#nachtrag-kennzeichnen)).
- **Soll / Ist** — Soll = geschätzter Aufwand, Ist = erfasste Zeit. Der Soll/Ist-Vergleich zeigt die Differenz je Projekt/Meilenstein/Aufgabe.

## Rollen & Rechte

- **Benutzer (Login)** — ein Anmeldekonto. Nicht identisch mit „Mitarbeiter" (Board-Spalte).
- **Administrator** — darf einrichten, Mitarbeiter anlegen, Aufgaben löschen, Zeiten exportieren.
- **Mitarbeiter-Verknüpfung** — verbindet ein Login mit einer Rolle (Grundlage für „Meine Aufgaben").
- **Sichtbarkeit** — welche Spalten und Aufgaben ein Benutzer auf dem Board sieht; geregelt über die **Sichtbarkeitsstufe** (nur eigene Aufgaben, eigenes Team, eigenes Team + ausgewählte Teams, alle — Team-Standard, am Benutzer abweichend). Der Eingang ist immer sichtbar; nur Portfolio zeigt bewusst unternehmensweit (siehe [Admin-Handbuch](admin-handbuch.md#team-rechte)).
- **Team-Rechte** — Einstellung je Team (Admin → Teams & Standorte → *Rechte…*): Sichtbarkeitsstufe und Zuweisungsrechte für alle Benutzer, deren Mitarbeiter im Team ist; am Benutzer abweichend einstellbar (siehe [Admin-Handbuch](admin-handbuch.md#team-rechte)).
- **Planer** — Zusatzrecht *Planer*: KI-Vorschlag, Auto-Verteilung, Planer-Hinweise, Planung und Abwesenheiten für andere, alle Überbuchungs-Freigaben; nur Planer (und Admins) dürfen Aufgaben zwischen zwei anderen Personen umhängen (siehe [Admin-Handbuch](admin-handbuch.md#sichtbarkeit-und-rechte)).

## Schnittstellen

- **Ingest** — die Push-Schnittstelle für ERP/Ticketsysteme (z. B. eine Warenwirtschaft).
- **HubSpot (Pull)** — die App holt Tickets selbst aus HubSpot ab.
- **Upsert** — Anlegen **oder** Aktualisieren eines bekannten Tickets.
- **API-Schlüssel** — Zugangsschlüssel (Header `X-API-Key`) für die ERP-Push-Schnittstelle oder den Zugriff von KI-Agenten; der Admin erzeugt ihn unter Admin → Schnittstellen, er wird nur einmal im Klartext angezeigt (siehe [Admin-Handbuch](admin-handbuch.md#1--api--erp--ticketsystem-push)).
- **Interner Nummernkreis** — automatische Nummern-Vergabe für den Betrieb ohne externes System.
- **Outlook-Add-in** — macht aus einer E-Mail in Outlook eine Aufgabe oder hängt sie als Kommentar an eine bestehende an.
- **Folgemail** — eine Mail zu einer bestehenden Aufgabe (Nummer im Betreff oder gleicher Mail-Verlauf); das Add-in bietet „Als Kommentar anhängen" an.
- **Ansprechpartner** — Person beim Kunden (Stammdaten → Kunden → Adressen & Ansprechpartner). Eigener Datensatz mit Funktion, Kontaktdaten und optionaler Adresse; je Kunde kann einer als Haupt-Ansprechpartner gelten; ein Projekt und eine einzelne Aufgabe können einen eigenen haben (Reihenfolge im Mail-Entwurf: Aufgabe → Projekt → Hauptansprechpartner).
- **ERP-Kennzeichen** — Marke an Adressen und Ansprechpartnern, die ein Quellsystem über die Schnittstelle liefert (externe ID).
- **Domain lernen** — der Dispatcher ordnet eine Mail-Domain einem Kunden zu, sobald sie zweimal von Hand diesem Kunden zugeordnet wurde. Nachvollziehbar im **Domain-Verlauf** des Kunden.
- **Mehrdeutige Domain** — Domain, hinter der mehrere Kunden stehen (Systemhaus, Konzern); wird weder zugeordnet noch gelernt.
- **Stammdaten-Führung** — Admin-Einstellung, welches System (ERP oder HubSpot) für Kundennummern/externe Referenzen maßgeblich ist. Gesperrt für manuelle Eingabe, sobald ein System gesetzt ist; rein interne Neuanlagen bleiben mit einmaliger Bestätigung möglich.

## Meldungen & Kalender

- **Glocke / Meldungen** — Symbol im Kopfbereich: zeigt Planungen der Auto-Verteilung, im Hintergrund per Freitext angelegte Aufgaben und Meldungen über fremd zugewiesene Aufgaben der eigenen Zuständigkeit.
- **Kalender-Abo** — Abo-Adresse (iCalendar) für Outlook/Google/Apple Kalender, die die eigenen Aufgaben mit Frist als Termine einträgt; der Kalender ruft sie selbstständig ab (einseitig, keine Rückrichtung).
- **Status-Mail** — ☰ → *Status-Mail an Mitarbeiter*: Übersicht offener Aufgaben je Mitarbeiter mit vorbereiteter E-Mail pro Person, dazu Überfälligkeitsmails (siehe [Sammel-E-Mail](user-handbuch.md#sammel-e-mail)).
- **KI-Wochenbriefing** — ☰ → *KI-Wochenbriefing*, auf Abruf oder automatisch zum Tagesbeginn: KI-Text zur Wochenlage (Überfällige, Kritische, Fälliges, Kapazität, Empfehlungen), auf eine Person einschränkbar; ohne KI erscheinen die Rohdaten (siehe [Benutzer-Handbuch](user-handbuch.md#ki-wochenbriefing)).
- **Akzentfarbe** — Admin-Einstellung (Erscheinungsbild), die alle gefüllten Primär-Buttons app-weit einfärbt; getrennt von der Company-Farbe des Kopfbalkens. Die Schriftfarbe wird automatisch für Lesbarkeit in Hell- und Dunkelmodus berechnet.

---

_Zurück zur [Übersicht](index.md)_
