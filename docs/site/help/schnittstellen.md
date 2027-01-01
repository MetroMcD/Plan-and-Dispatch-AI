# Schnittstellen & Datenimport

Wege, wie Aufgaben von außen in die App gelangen — und wie Status/Zeiten zurückfließen. Die Einrichtung erfolgt unter **Admin → Schnittstellen**; die vollständige technische Referenz steht im Admin-Tab **API-Doku** (`API_INGEST.md`).

**Inhalt**
1. [ERP / Ticketsystem („Ingest")](#1-erp--ticketsystem-ingest)
2. [HubSpot (Pull)](#2-hubspot-pull)
3. [Manueller Import (Excel / CSV)](#3-manueller-import-excel--csv)
4. [Interner Nummernkreis](#4-interner-nummernkreis)
5. [Zeiterfassungs-Export für Drittsysteme](#5-zeiterfassungs-export-für-drittsysteme)
6. [Outlook-Add-in (E-Mail → Aufgabe)](#6-outlook-add-in-e-mail--aufgabe)

---

<!-- help: integ.ingest -->
## 1. ERP / Ticketsystem („Ingest")

Ein Fremdsystem (z. B. ein ERP oder CRM) sendet Tickets aktiv an die App („Push").

![Screenshot: Admin — Schnittstellen, API-Bereich](screenshots/admin-schnittstellen-api.png)

**Einrichtung:**
1. Unter **Schnittstellen → 1 · API** die gewünschten **Schnittstellen-Schalter** aktivieren (Neuanlage / Updates / Statusrückgabe; Verhalten beim Schließen).
2. Einen **API-Schlüssel** erstellen (**Neuen Schlüssel erstellen** → Bezeichnung → **Schlüssel erstellen**). Der Token wird **nur einmal** angezeigt — sofort kopieren und im Fremdsystem hinterlegen.

**Senden:** Das Fremdsystem ruft `POST /api/ingest/tickets` mit dem Header `X-API-Key: <Token>` auf. Body: ein Ticket-Objekt oder `{"tickets":[…]}` (max. 100).

**Wichtige Felder** (Auszug — vollständig in `API_INGEST.md`):

| Feld | Bedeutung |
|---|---|
| `ticket_id` | **Pflicht.** Wird auf `#ID.000.000.000#` normalisiert; Duplikate werden übersprungen. |
| `title` | **Pflicht.** Aufgabentitel. |
| `description`, `customer`, `project`, `priority`, `due_date`, `contact` | optionale Felder. |
| `customer_number` | Mapping auf die Kundennummer; hat Vorrang vor dem Namensabgleich. Unbekannte Nummern legen den Kunden automatisch an. |
| `erp_username` | Landet das Ticket direkt in der Spalte dieses Mitarbeiters (Abgleich gegen *CRM/ERP-Benutzername*), sonst in den **Eingang**. |
| `task_type`, `estimated_hours`, `next_step` | Planungsfelder — nur bei Neuanlage; die KI überschreibt gelieferte Werte nicht. |

**Verhalten:**
- **Dedupe/Upsert:** Gleiche Nummer = kein Duplikat. Mit `mode=upsert` aktualisiert das Fremdsystem bekannte Tickets (nur mit aktivem *Updates*-Schalter).
- **Auto-Klassifizierung:** Optional werden neue Tickets nach dem Empfang per KI eingeordnet (*Tickets automatisch klassifizieren*, Admin → KI-Einstellungen).
- **Statusrückgabe:** `GET /api/ingest/status` liefert dem Fremdsystem den aktuellen Board-Status je Ticket (nur mit aktivem *Statusrückgabe*-Schalter).

**Kundenstamm & Ansprechpartner (ab v2.142):** Über `POST /api/ingest/customers` (Kunde mit Anschrift und `addresses`) und `POST /api/ingest/contacts` (Ansprechpartner) kann das Fremdsystem auch Stammdaten liefern — erst Kunden, dann Ansprechpartner. Einträge mit `external_id` sind im Quellsystem führend und werden bei jedem Abgleich überschrieben; von Hand gepflegte Einträge, Notizen, Farbe und Mail-Domains bleiben unberührt. Gelöscht wird über die Schnittstelle nie. Voraussetzung ist der Schalter *Neuanlage*; Details in `API_INGEST.md`.

---

<!-- help: integ.hubspot -->
## 2. HubSpot (Pull)

Die App holt Tickets selbst aus HubSpot ab („Pull") — **ohne** Marketplace-Plugin, über eine **Private App**.

![Screenshot: Admin — Schnittstellen, HubSpot](screenshots/admin-schnittstellen-hubspot.png)

**Einrichtung:**
1. In HubSpot eine **Private App** mit den Scopes `crm.objects.tickets.read`, `crm.objects.companies.read`, `crm.objects.owners.read`, `crm.objects.contacts.read` anlegen.
2. Den Token (`pat-…`) unter **Schnittstellen → 2 · HubSpot** eintragen, Intervall wählen (min. 60 s), *Automatische Synchronisation aktiv* setzen und **Speichern**.
3. **Verbindung testen** und einmal **Jetzt synchronisieren**.

**Mapping:** Betreff → Titel, Inhalt → Beschreibung, HubSpot-Priorität → Niedrig/Mittel/Hoch/Kritisch, verknüpfte Firma → Kunde, **Projektleiter-E-Mail** → Mitarbeiterspalte (Abgleich über E-Mail bzw. *CRM/ERP-Benutzername*; sonst Eingang). Der Erstlauf importiert nur die letzten 24 Stunden.

### HubSpot: Änderungen an Tickets nachziehen

**Änderungen nachziehen (ab v2.147, optional):** Mit dem Schalter *Änderungen an bereits importierten Tickets mit nachziehen* holt die App auch Änderungen an Tickets ab, die hier schon existieren. Die Hoheit ist geteilt: **HubSpot führt** Titel, Beschreibung, Priorität, Firma → Kunde und den Geschlossen-Status (je nach Einstellung *Im Quellsystem geschlossen* nur markiert oder Aufgabe erledigt). **Das Board führt** Spalte, Board-Status, nächster Schritt, Frist, Aufwand und alles weitere — auch ein HubSpot-Ownerwechsel verschiebt nichts. Eine Änderung im Board an einem HubSpot-geführten Feld (z. B. der Titel) wird deshalb beim nächsten HubSpot-Update des Tickets überschrieben. Tickets, die hier nicht existieren, werden nie nachträglich angelegt. Beim Einschalten beginnt der Abgleich ab jetzt — nichts wird rückwirkend überschrieben. Jede Änderung steht im Aktivitätsprotokoll der Aufgabe („Update aus Quellsystem: …").

### HubSpot: Firmen und Ansprechpartner synchronisieren

**Firmen-/Kontakt-Synchronisation (ab v2.153, eigener Schalter *Firmen & Ansprechpartner synchronisieren*):** unabhängig vom Ticket-Sync holt die App HubSpot-**Companies** und ihre verknüpften **Contacts** und pflegt daraus echte Kunden-/Ansprechpartner-Stammdaten — nach demselben **Feld-Hoheit-Prinzip** wie der ERP-Kundenstamm-Push (Abschnitt 1 „ERP / Ticketsystem" → „Kundenstamm & Ansprechpartner" oben): Firmen/Kontakte mit HubSpot-Referenz werden bei jeder Synchronisation aktualisiert, manuell gepflegte Einträge bleiben unberührt, **nichts wird gelöscht**. Company-Felder (Name, Anschrift, Telefon, Website) → Kunde; Contact-Felder (Name, Position, E-Mail, Telefon) → Ansprechpartner, verknüpft über die zugehörige Firma. Der Erstlauf holt bewusst den **vollen** Firmenbestand (nicht nur 24 Stunden) — ein Kundenstamm-Abgleich soll vollständig sein. Eigenes Wasserzeichen: anders als beim Ticket-Update-Sync wird es beim **Ausschalten nicht geleert** — ein erneutes Einschalten setzt den Abgleich fort, statt wieder von vorn zu beginnen (reines Stammdaten-Lesen ist nie destruktiv). Kann zusammen mit oder unabhängig vom Ticket-Sync aktiv sein.

Siehe auch **Stammdaten-Führung** (Admin → Schnittstellen → „0 · Stammdaten-Führung", [Admin-Handbuch](admin-handbuch.md#9-schnittstellen)): legt fest, ob ERP oder HubSpot für Kundennummern/externe Referenzen maßgeblich ist, und sperrt das entsprechende Feld in der Stammdaten-Maske für die manuelle Eingabe.

---

<!-- help: integ.import -->
## 3. Manueller Import (Excel / CSV)

☰ → **Aufgaben importieren (Excel/CSV)**. Für Massenanlagen aus einer Datei. Ziel ist immer der **Eingang** (danach optional KI-Vorschlag). Unterstützt `.xlsx` und CSV (Semikolon-getrennt).

![Screenshot: Aufgaben importieren (Excel/CSV)](screenshots/import-assistent.png)

Der Assistent hat **drei Schritte**:

1. **Spalten-Zuordnung** — Checkbox *Erste Zeile enthält Überschriften*; jedes Zielfeld (*Vorgang/Titel* \*, *Kunde*, *Nummer*, *Projekt*, *Beschreibung*, *Frist/Termin*, *Priorität*, *Aufwand*) einer Datei-Spalte zuordnen. Eine Auto-Zuordnung errät passende Spalten anhand der Überschriften; eine Roh-Vorschau zeigt die ersten Zeilen.
2. **Vorschau** — validiert Datum, Priorität, Aufwand und Titel-Pflicht. Fehlerhafte Zeilen werden rot markiert, mit Grund gelistet und beim Import übersprungen.
3. **Kundenauflösung** — für jeden Kunden aus der Datei: bestehendem Kunden zuordnen oder **➕ Neu anlegen** (mit optionaler Nummer). Dann **Kunden zuordnen & importieren**.

Der Server prüft jede Zeile noch einmal wie eine neue Aufgabe. Was nicht passt, wird übersprungen und nach dem Import mit Grund genannt. Höchstens **2000 Zeilen** je Import. Neue Kunden legt nur an, wer Stammdaten pflegen darf; sonst steht der Kundenname nur als Text an der Aufgabe.

> Eine passende **CSV-Vorlage** gibt es unter Admin → Schnittstellen → 3 · CSV-Vorlage (Spaltenüberschriften matchen die Auto-Zuordnung).

---

<!-- help: integ.tickets -->
## 4. Interner Nummernkreis

Für den Betrieb **ohne** externes Ticketsystem vergibt die App fortlaufende Nummern selbst. Einrichtung unter **Admin → Projekte & Aufgaben**, Karte „Nummern — interner Nummernkreis“ (Präfix, nächste Nummer, Stellen). Details siehe [Admin-Handbuch, Tab 12](admin-handbuch.md#karte-nummern--interner-nummernkreis).

Intern erzeugte Aufgaben (manuell, App, Excel-Import) erhalten eine Nummer; Aufgaben aus ERP/HubSpot bringen ihre eigene mit und bleiben unberührt.

---

<!-- help: integ.timeexport -->
## 5. Zeiterfassungs-Export für Drittsysteme

Für die Abrechnung stellt die App die erfassten Zeiten bereit:

- **In der App:** ☰ → **Zeiterfassungs-Export (Excel)** (nur Administratoren) — Zeitraum + Mitarbeiter-Filter, inkl. Kunde/Projekt/Von–Bis/Leistungstext und Über-Budget-Begründung.
- **Für Drittsysteme:** `GET /api/ingest/time-entries` (mit `X-API-Key`) liefert die Zeiten inkl. Nummer/Kunde/`erp_username`. Zeiten von Unteraufgaben werden dem Eltern-Ticket zugerechnet. Feld-Doku in `API_INGEST.md`.

---

<!-- help: integ.outlook -->
## 6. Outlook-Add-in (E-Mail → Aufgabe)

Aus Outlook heraus wird eine geöffnete E-Mail zur Aufgabe — oder, wenn sie zu einer bestehenden Aufgabe gehört (Nummer im Betreff, gleicher Mail-Verlauf), dort als **Kommentar angehängt**. Ziel: **eine Aufgabe je Vorgang, nicht je Mail.**

- **Anmeldung** mit den Dispatcher-Zugangsdaten; gilt bis 90 Tage ohne Nutzung bzw. bis zum nächsten Passwortwechsel.
- **Kunde** aus der Absender-Domain — bei Weiterleitungen aus dem Originalabsender, bei gesendeten Mails aus dem Empfänger — oder aus Kundennummer/Kundenname im Text.
- **Rechte:** Es gelten die Sichtbarkeits-Rechte des angemeldeten Benutzers. Ein Konto mit *Nur lesen* kann keine neue Aufgabe anlegen, eine Mail aber an eine bestehende Aufgabe anhängen; der Status der Aufgabe bleibt dabei unverändert.
- **Domain-Lernen** beim manuellen Setzen des Kunden im Board, abgesichert (zweite gleiche Zuordnung, mehrdeutige Domains werden gesperrt, Verlauf im Kundenstamm).
- **Auftrag einlesen:** Die Schnittstelle nimmt auch E-Mails samt Anlagen für [Auftrag einlesen](user-handbuch.md#auftrag-einlesen-e-mails-und-angebot-in-aufgaben-übernehmen) an. Das Add-in braucht dafür eine Version mit diesem Knopf; bis dahin ziehst du die E-Mail-Datei in den Dialog.
- Einrichtung, Verteilung über das Microsoft 365 Admin Center, Betrieb und Fehlerbehebung: [Admin-Handbuch → Outlook-Add-in](admin-handbuch.md#4--outlook-add-in-e-mail--aufgabe); Bedienung: [Benutzer-Handbuch → Outlook-Add-in](user-handbuch.md#9-outlook-add-in). Technische Referenz: `OUTLOOK_API.md`.

---

_Zurück zur [Übersicht](index.md) · [Admin-Handbuch](admin-handbuch.md)_
