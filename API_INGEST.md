# Plan & Dispatch — Ingest-API für ERP-/Ticketsystem-Anbindung

**Stand: Dispatcher v2.156** · Änderungen sind im Änderungsprotokoll
am Ende dokumentiert.

Diese Dokumentation beschreibt die komplette Schnittstelle zwischen einem externen
System (ERP/CRM, Ticketsystem, Middleware) und dem Plan-&-Dispatch-Board.
Sie ist so geschrieben, dass die Absender-Seite (z.B. ein Sync-Dienst auf der
ERP-VM) **ohne Kenntnis des Dispatcher-Quellcodes** gebaut werden kann.
Die lauffähigen PowerShell-Gerüste aus dieser Doku liegen zusätzlich als eigene
Dateien im Ordner `erp-sync/` (zum direkten Kopieren auf die VM).

Die Schnittstelle hat fünf Endpunkte:

| Endpunkt | Richtung | Zweck |
|---|---|---|
| `POST /api/ingest/tickets` | ERP → Dispatcher | Tickets anlegen; mit `mode=upsert` auch aktualisieren |
| `GET /api/ingest/status` | Dispatcher → ERP | Board-Status/Bearbeiter/Nächster Schritt zurückmelden (Polling) |
| `GET /api/ingest/time-entries` | Dispatcher → ERP | Zeiterfassung für die Leistungsabrechnung exportieren |
| `POST /api/ingest/customers` | ERP → Dispatcher | Kundenstamm inkl. Anschrift und weiteren Adressen anlegen/abgleichen (seit v2.142) |
| `POST /api/ingest/contacts` | ERP → Dispatcher | Ansprechpartner je Kunde anlegen/abgleichen (seit v2.142) |

Alle fünf nutzen denselben `X-API-Key`. Es ist ein reines **Pull/Push-Modell aus
Sicht der ERP-Seite** — der Dispatcher ruft niemals beim ERP an, die ERP-VM braucht
also keinen eingehenden Endpunkt und keine eingehende Firewall-Freigabe.

**Zusätzlich: MCP-Schnittstelle für AI-Agenten.** Neben der ERP-Anbindung stellt
der Dispatcher einen **MCP-Server** (`POST /mcp`) bereit, über den AI-Clients (z.B.
Claude Desktop/Code) das Board lesen und pflegen. Er nutzt einen `X-API-Key` **mit der Verwendung „MCP“** — am besten einen eigenen Schlüssel: „MCP — nur lesen“ oder „MCP — lesen & schreiben“. Ein ERP-Schlüssel funktioniert aus Kompatibilitätsgründen weiter auch für MCP (volle Rechte), sollte dafür aber ersetzt werden.
Wer nur ein ERP anbindet, kann diesen Teil überspringen — die Doku steht weiter unten im
Abschnitt „MCP-Schnittstelle (für AI-Agenten)".

**Zusätzlich: Outlook-Add-in.** Für die Übernahme von E-Mails als Aufgaben gibt es eine
eigene Schnittstelle (`POST /api/outlook/email` und Anmeldung per Benutzer-Token statt
`X-API-Key`). Sie ist von der ERP-Anbindung vollständig unabhängig und in einer eigenen
Datei dokumentiert: **`OUTLOOK_API.md`**.

## Netzwerk, TLS & Voraussetzungen (VM-Setup)

- **Basis-URLs:** `http://<dispatcher-host>:5050` **und** `https://<dispatcher-host>:5443`.
  HTTPS läuft über Caddy mit **selbstsigniertem** Zertifikat (`tls internal`).
- **Empfehlung im Firmennetz:** entweder HTTP auf Port 5050 verwenden, oder die
  Caddy-Root-CA auf der VM in den Windows-Zertifikatspeicher importieren
  (auf dem Dispatcher-Host: `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .`,
  dann auf der VM: `Import-Certificate -FilePath root.crt -CertStoreLocation Cert:\LocalMachine\Root`).
  Workarounds ohne CA-Import: `curl -k`, PowerShell 7 `-SkipCertificateCheck`
  (PowerShell 5.1 kennt den Parameter nicht).
- **Firewall:** ausgehend von der ERP-VM zum Dispatcher-Host, Port 5050 bzw. 5443.
  Eingehend ist nichts nötig.
- **Encoding:** UTF-8, `Content-Type: application/json`. Umlaute im Body müssen
  UTF-8-kodiert sein (PowerShell-5.1-Fallstrick — siehe Beispielskript unten).
- **Auth:** HTTP-Header `X-API-Key: <schlüssel>` bei jedem Aufruf. Der Schlüssel wird
  im Dispatcher unter *Admin-Bereich → Schnittstellen → Bereich „1 · API"* erstellt und
  genau **einmal** im Klartext angezeigt. Bei „Verwendung“ wählt man die Art: *ERP-Schnittstelle (Push)* für die Routen dieser Datei, *MCP — nur lesen* / *MCP — lesen & schreiben* für `/mcp`. Ein MCP-Schlüssel funktioniert nicht für die ERP-Routen; ein ERP-Schlüssel funktioniert aus Kompatibilitätsgründen auch für MCP (s. o.). Fehlender/falscher Schlüssel → `401`.
- **Schnittstellen-Schalter:** Jede Richtung hat im Dispatcher einen eigenen
  Ein/Aus-Schalter (*Admin-Bereich → Schnittstellen → Schnittstellen-Schalter*):

  | Schalter | Wirkung | Default |
  |---|---|---|
  | **Neuanlage** (`ingest_enabled`) | `POST /api/ingest/tickets` | **an** |
  | **Updates** (`ingest_updates_enabled`) | `mode=upsert` | aus |
  | **Statusrückgabe** (`ingest_status_enabled`) | `GET /api/ingest/status` | aus |

  Deaktivierte Richtungen antworten mit `403` und deutscher Fehlermeldung — die
  ERP-Seite sollte `403` als „Richtung abgeschaltet" loggen und **nicht** retryen.
  Der Zeiterfassungs-Export hat keinen Schalter (immer verfügbar, sobald ein
  API-Key existiert).

## Tickets anlegen — `POST /api/ingest/tickets`

Body: einzelnes Ticket-Objekt **oder** Batch (max. **100** Tickets pro Request):

```json
{ "ticket_id": "2079244", "title": "Update 9.0.11 einspielen" }
```

```json
{
  "tickets": [
    { "ticket_id": "2079244", "title": "Update 9.0.11 einspielen", "customer": "Musterfirma GmbH" },
    { "ticket_id": "#ID.002.079.245#", "title": "Crystal-Reports-Beleg anpassen", "erp_username": "mmeier" }
  ]
}
```

- **Wirkung:** Jedes akzeptierte Ticket wird als Aufgabe angelegt.
  - Ohne `erp_username` (oder ohne Treffer): Spalte **„Eingang" (inbox)** → manuelle/AI-Verteilung.
  - Mit `erp_username`, der einem Mitarbeiter zugeordnet ist: **direkt in dessen Spalte**.
- **Idempotenz:** Tickets werden über die normalisierte Ticketnummer dedupliziert.
  Wiederholtes Senden desselben Tickets erzeugt **keine** Duplikate — Retries sind sicher.

### Felder pro Ticket

| Feld | Pflicht | Typ | Beschreibung |
|---|---|---|---|
| `ticket_id` | **ja** | String | Ticketnummer aus dem Quellsystem. Wird serverseitig auf das Format `#ID.000.000.000#` normalisiert: alle Nicht-Ziffern werden entfernt, auf 9 Stellen mit führenden Nullen aufgefüllt. **Nummern mit mehr als 9 Stellen bleiben verlustfrei erhalten** und werden in weitere Dreiergruppen gesetzt (`1000000001` → `#ID.001.000.000.001#`) — bis v2.155 wurden sie auf die letzten 9 Stellen gekürzt, sodass verschiedene Tickets zusammenfielen. Führende Nullen zählen nicht (`0000000001` = `1`); mehr als 30 Ziffern werden als Fehler gemeldet (`errors[]`). `"2079244"`, `"ID 2079244"` und `"#ID.002.079.244#"` sind also identisch. Dedupe-Schlüssel. **Ausnahme:** Beginnt der Wert mit einem **Buchstaben** (z.B. `SV-1001`), bleibt er unverändert erhalten (Dedupe dann über den exakten String) — dieses Format ist für den internen Nummernkreis des Dispatchers reserviert; die ERP-Seite sollte weiterhin rein numerische Nummern senden. |
| `title` | **ja** | String | Kurztitel der Aufgabe. |
| `description` | nein | String | Lange Beschreibung / CRM-Text. Mehrzeilig erlaubt. |
| `customer` | nein | String | Kundenname. Wird case-insensitiv gegen den Kundenstamm abgeglichen; unbekannte Kunden werden **automatisch angelegt**. |
| `customer_number` | nein | String | **Kundennummer aus dem ERP/CRM**. Case-insensitiver Abgleich gegen das Feld „Kd.-Nr." im Kundenstamm des Dispatchers (Pflege: Board → Stammdaten → Kunden). Bei Treffer **hat die Kundennummer Vorrang** vor dem `customer`-Namensabgleich — Tippfehler oder abweichende Schreibweisen im Namen spielen dann keine Rolle. **Unbekannte Nummern legen den Kunden automatisch an**: mit `customer`-Namen entsteht der Kunde mit dieser Nummer (bzw. ein bestehender Namens-Treffer wird um die Nummer ergänzt — vorhandene, abweichende Nummern werden nie überschrieben); ohne Namen entsteht ein Platzhalter „Kunde &lt;Nummer&gt;". Beim nächsten Ticket ist der Kunde damit eindeutig über den Schlüssel identifizierbar. |
| `project` | nein | String | Projektname (Freitext, wird nicht validiert). |
| `priority` | nein | String | Einer der Werte `Niedrig`, `Mittel`, `Hoch`, `Kritisch` (exakte Schreibweise). Ungültige/fehlende Werte → `Mittel`. |
| `due_date` | nein | String | Fälligkeitsdatum im Format `YYYY-MM-DD` (ISO 8601). Eine angehängte Uhrzeit wird abgeschnitten. Andere Formate werden **nicht übernommen**: das Ticket kommt ohne Frist an (bei `upsert` bleibt die bisherige Frist), und die Antwort nennt es unter `warnings`. |
| `contact` | nein | String | Ansprechpartner beim Kunden; wird als Zeile `Ansprechpartner: <wert>` an die Beschreibung angehängt. |
| `task_type` | nein | String | Aufgabentyp (z.B. `Installation`, `Schulung`). Case-insensitiver Abgleich gegen die im Dispatcher gepflegten Aufgabentypen (Board → Stammdaten → Aufgabentypen); unbekannte Werte werden **ignoriert** (Feld bleibt leer, kein Fehler). Nur bei **Neuanlage** ausgewertet — danach führt das Board. |
| `estimated_hours` | nein | Zahl | Aufwandsschätzung in Stunden (8 h = 1 Personentag), 0 bis 1000, wird unverändert übernommen (auf Hundertstel gerundet); `0`, negative, unlesbare oder größere Werte ⇒ keine Schätzung, das Ticket wird trotzdem angelegt. Nur bei **Neuanlage** ausgewertet. Eine mitgelieferte Schätzung wird von der AI-Klassifizierung **nicht** überschrieben. |
| `next_step` | nein | String | Nächster Schritt (Kurztext, max. 50 Zeichen — Überlänge wird gekappt). Nur bei **Neuanlage** ausgewertet — danach führt das Board (siehe Feld-Hoheit). |
| `erp_username` | nein | String | **Benutzername des geplanten Bearbeiters im CRM/ERP**. Case-insensitiver Abgleich gegen das Feld „CRM/ERP-Benutzername" im Mitarbeiterstamm des Dispatchers (Pflege: *Admin-Bereich → Mitarbeiter*). Bei Treffer landet die Aufgabe direkt in der Spalte dieses Mitarbeiters, sonst im Eingang. Das Ergebnis des Abgleichs steht in der Response unter `assignments`. |
| `source_status` | nein | String | `"open"` oder `"closed"`. `closed` markiert die Aufgabe als „im Quellsystem geschlossen" (Badge + Aktivitätseintrag; je nach Dispatcher-Einstellung *„Verhalten bei geschlossenen Quelltickets"* zusätzlich Status → Erledigt). `open` hebt die Markierung wieder auf. Wird bei Neuanlage **und** bei `mode=upsert` ausgewertet; Feld weglassen = keine Änderung. |
| `mode` | nein | String | `"upsert"` aktiviert Update-Semantik für den ganzen Request (siehe unten). Alternativ als Query-Parameter `?mode=upsert`. Jeder andere Wert → `400`. |

Unbekannte zusätzliche Felder werden ignoriert (kein Fehler).

### Feld-Längen (serverseitige Kappung)

Überlange Werte erzeugen **keinen Fehler**, sondern werden stillschweigend gekürzt:

| Feld | Max. Länge |
|---|---|
| `title` | 300 Zeichen |
| `description` | 20 000 Zeichen |
| `contact`, `project` | 200 Zeichen |
| `next_step` | 50 Zeichen |

### Response

**`201 Created`** — mindestens ein Ticket wurde angelegt. **`200 OK`** — Request
gültig, aber nichts angelegt (z.B. alles Duplikate oder nur Updates). Struktur identisch:

```json
{
  "created": 2,
  "ids": ["6338ec08-…", "eca40238-…"],
  "duplicates": ["#ID.002.079.246#"],
  "updated": [],
  "errors": [ { "index": 3, "error": "title fehlt" } ],
  "warnings": [],
  "assignments": [
    { "ticket_id": "#ID.002.079.245#", "erp_username": "mmeier", "matched": true,  "role": "ma02" },
    { "ticket_id": "#ID.002.079.247#", "erp_username": "xyz",    "matched": false, "role": "inbox" }
  ]
}
```

| Feld | Bedeutung |
|---|---|
| `created` | Anzahl neu angelegter Aufgaben. |
| `ids` | Interne Aufgaben-IDs (UUIDs) in Reihenfolge der Anlage. |
| `duplicates` | Normalisierte Ticketnummern, die bereits existierten — **übersprungen, kein Update** (ohne `mode=upsert`). Auch Dubletten innerhalb desselben Batches landen hier. |
| `updated` | Nur bei `mode=upsert` gefüllt: alle bereits bekannten Ticketnummern des Batches (unabhängig davon, ob sich tatsächlich etwas geändert hat — Wiederholungen sind sicher). Ohne upsert immer `[]`. |
| `errors` | Pro fehlerhaftem Ticket: `index` (0-basierte Position im Batch) + deutsche Fehlermeldung (`ticket_id fehlt`, `ticket_id ungültig (mehr als 30 Ziffern)`, `title fehlt`, `Ticket muss ein JSON-Objekt sein`). Fehler einzelner Tickets brechen den Batch **nicht** ab. |
| `warnings` | Tickets, die angelegt/aktualisiert wurden, bei denen aber ein Feld nicht übernommen wurde: `index`, `ticket_id`, `field` (derzeit nur `due_date`), `warning` (Text). Sonst `[]`. |
| `assignments` | Nur für **neu angelegte** Tickets, die mit `erp_username` gesendet wurden: Ergebnis des Mitarbeiter-Abgleichs. `matched: false` ⇒ Aufgabe liegt im Eingang (`role: "inbox"`). |

### Fehler-Responses (alle Endpunkte)

| Status | Body (`error`) | Ursache |
|---|---|---|
| `400` | `Ungültiges oder fehlendes JSON` | Body ist kein parsebares JSON. |
| `400` | `"tickets" muss eine Liste sein` | `tickets` ist kein Array. |
| `400` | `Maximal 100 Tickets pro Request` | Batch-Limit überschritten — Batch aufteilen. |
| `400` | `Unbekannter mode: <wert>` | `mode` ist gesetzt, aber nicht `upsert`. |
| `401` | `Ungültiger API-Key` | Header fehlt, Schlüssel falsch oder widerrufen. **Nicht retryen** — Key prüfen. |
| `403` | `Push-Schnittstelle ist deaktiviert (Admin-Bereich → Schnittstellen)` | Schalter „Neuanlage" aus. |
| `403` | `Updates (upsert) sind deaktiviert (Admin-Bereich → Schnittstellen)` | `mode=upsert` bei ausgeschaltetem Update-Schalter. |
| `403` | `Statusrückgabe ist deaktiviert (Admin-Bereich → Schnittstellen)` | `GET /status` bei ausgeschaltetem Schalter. |

### Verhalten im Dispatcher (für das Design der Absender-Seite relevant)

- **Dedupe = kein Update (Standardmodus):** Ändert sich ein Ticket im Quellsystem
  nachträglich, wird die Änderung ohne `mode=upsert` **nicht** übernommen — das Ticket
  gilt als Duplikat.
- **Status/Spalte:** Neue Aufgaben starten immer mit Status `Neu`; Spalte je nach
  `erp_username`-Abgleich (siehe oben).
- **AI-Klassifizierung:** Optional (Dispatcher-Einstellung *„Tickets automatisch
  klassifizieren"*). Läuft **nach** der HTTP-Response im Hintergrund — der Aufrufer wartet
  nie auf das LLM. Die AI setzt Priorität/Tags/strukturierte Beschreibung/Meilenstein,
  ändert aber **nicht** die Spalte.
- **Timeouts/Retry:** Der Endpunkt antwortet ohne LLM-Beteiligung, typisch < 1 s.
  Empfohlenes Client-Timeout: 30 s. Bei Netzwerkfehlern oder HTTP ≥ 500 einfach erneut
  senden (idempotent). `4xx` nie retryen.
- **Gleichzeitige Pushs:** Prüfen auf bekannte Ticketnummer und Anlegen sind unteilbar —
  zwei gleichzeitige Requests mit derselben Nummer (Wiederholung, parallel laufender
  HubSpot-Abgleich) legen genau **eine** Aufgabe an, der zweite meldet `duplicates`
  (mit `mode=upsert`: `updated`). Seit v2.202 sichert das auch die Datenbank selbst ab
  (eindeutige Ticketnummer je Aufgabe aus einem Fremdsystem), nicht nur der Serverprozess.
- **Reihenfolge:** Innerhalb eines Batches werden Tickets in Array-Reihenfolge verarbeitet.

## Regelmäßiger Statusaustausch

### Prinzip: Feld-Hoheit statt Konfliktauflösung

Jedes Feld hat genau **ein führendes System** — dadurch gibt es keine Sync-Schleifen:

| Führendes System | Felder |
|---|---|
| **Quellsystem (ERP/CRM)** | Titel, Beschreibung, Kunde, Priorität, Projekt, Termin, Ansprechpartner, Quellstatus (offen/geschlossen) |
| **Dispatcher (Board)** | Spalte/Bearbeiter, Board-Status (Neu/In Bearbeitung/Erledigt/Zurückgestellt), Nächster Schritt, strukturierte Beschreibung, Tags, Meilenstein, Aufwandsschätzung, Aufgabentyp |

Für `task_type`, `estimated_hours` und `next_step` darf die ERP-Seite bei der
**Neuanlage** Startwerte mitschicken (siehe Feldtabelle) — ab dann führt das Board;
bei `mode=upsert` werden diese Felder ignoriert.

Die ERP-Seite schreibt also nur Quellsystem-Felder **hin** und liest nur
Board-Felder **zurück** — niemals umgekehrt.

### Richtung A — ERP → Dispatcher (Updates per `mode=upsert`)

`POST /api/ingest/tickets` mit Body-Feld `"mode": "upsert"` (oder `?mode=upsert`):
bekannte Ticketnummern werden dann nicht mehr übersprungen, sondern in den
Quellsystem-geführten Feldern aktualisiert.

- **Nur mitgesendete Felder werden aktualisiert** — ein Ticket ohne `due_date`-Feld
  lässt den Termin unangetastet. Feld mit leerem Wert `""` **löscht** den Wert
  (gilt für `due_date`, `project`, `description`). Für „Feld nicht anfassen" das
  Feld also komplett weglassen.
- `priority` wird bei Updates nur übernommen, wenn der Wert gültig ist; ungültige
  Werte werden ignoriert (kein Rückfall auf `Mittel` wie bei der Neuanlage).
- Board-geführte Felder (Spalte, Status, nächster Schritt, …) bleiben immer unangetastet.
- Alle Änderungen erscheinen im Aktivitätsprotokoll der Aufgabe
  („Update aus Quellsystem: Titel, Fällig bis").
- Ein `erp_username` im Update wird **ignoriert** — die Spaltenzuordnung gilt nur
  bei Neuanlage (danach führt das Board).

### Richtung B — Dispatcher → ERP (Status abholen)

`GET /api/ingest/status?cursor=<Cursor>` (gleicher `X-API-Key`) liefert alle
per Schnittstelle bekannten Tickets (= Aufgaben mit Ticketnummer), die sich seit dem
Cursor geändert haben. Der erste Abruf kommt ohne Parameter bzw. mit
`since=<ISO-8601-Timestamp>`:

```json
{
  "changes": [
    {
      "ticket_id":    "#ID.002.079.245#",
      "board_status": "In Bearbeitung",
      "assigned_to":  { "name": "Meik", "erp_username": "mmeier" },
      "next_step":    "Rückfrage Bankdaten an Frau Schulze",
      "done":         false,
      "updated_at":   "2026-07-05T14:32:10",
      "priority":        "Hoch",
      "due_date":        "2026-07-24",
      "task_type":       "Installation",
      "estimated_hours": 8
    }
  ],
  "has_more":    false,
  "next_cursor": "2026-07-05T14:32:10.123456|3f6c…",
  "server_time": "2026-07-05T14:40:00"
}
```

- **Seitennavigation (ab v2.156):** Die Reihenfolge ist stabil `(updated_at, id)`.
  `has_more: true` = es folgt noch eine Seite; `next_cursor` (Format
  `<updated_at>|<id>`, als opaker String behandeln) setzt dahinter fort — auch dann
  vollständig und ohne Doppellieferung, wenn mehr als 500 Tickets denselben
  `updated_at` tragen. Ohne Treffer bleibt `next_cursor` gleich dem übergebenen Cursor
  (bzw. `null`, wenn keiner übergeben wurde) — dann den bisherigen Cursor behalten.
  Optional `limit` (1–500, Standard 500).
- `since` optional (Altvertrag, `updated_at > since`); `cursor` hat Vorrang. Ohne beides
  kommen alle Tickets mit Ticketnummer. **`since` allein ist beim Weiterblättern nicht
  tie-sicher** — für mehrseitige Abrufe immer `cursor`/`next_cursor` verwenden.
- **Nur Hauptaufgaben:** Unteraufgaben (im Board unter einer Hauptaufgabe angelegt)
  tauchen in der Statusrückgabe **nie** auf — sie tragen keine eigene Ticketnummer;
  ihre erfasste Zeit läuft im Zeiterfassungs-Export unter dem Eltern-Ticket (s.u.).
- **Fremde Ticketnummern möglich:** Nutzt der Dispatcher zusätzlich seinen internen
  Nummernkreis (z.B. `SV-1001` für manuell angelegte Aufgaben), erscheinen auch diese
  Tickets in der Statusrückgabe. Die ERP-Seite muss Nummern, die nicht dem eigenen
  Format entsprechen, **überspringen** (siehe Guard im Beispielskript) — sonst würde
  `SV-1001` nach Ziffern-Extraktion fälschlich als ERP-Vorgang `1001` interpretiert.
- **Max. 500 Einträge pro Abruf**, aufsteigend nach `(updated_at, id)`. Solange
  `has_more` wahr ist, mit `next_cursor` weiterblättern.
- Nach erfolgreichem Verarbeiten **`next_cursor` der letzten Seite persistieren** und beim
  nächsten Lauf als `cursor` senden (idempotent — doppelt abholen schadet nicht).
  `server_time` wird **vor** der Abfrage gebildet; wer weiter mit `since=<server_time>`
  arbeitet, verliert damit ebenfalls keine Änderung, die während des Abrufs eintraf.
- `assigned_to` ist `null`, solange das Ticket im Eingang liegt. `board_status` ist
  einer von `Neu`, `In Bearbeitung`, `Erledigt`, `Zurückgestellt`; `done` ist die
  bequeme Bool-Variante von „Erledigt".
- Seit v2.68 zusätzlich je Ticket: `priority` (`Niedrig`/`Mittel`/`Hoch`/`Kritisch`),
  `due_date` (`YYYY-MM-DD` oder `""`), `task_type` (Aufgabentyp oder `""`) und
  `estimated_hours` (Aufwandsschätzung in Stunden, `0` = keine). Unbekannte Felder
  einfach ignorieren — die Response wird nur **additiv** erweitert.
- Zeitstempel sind **lokale Serverzeit ohne Zeitzonen-Suffix** (`YYYY-MM-DDTHH:MM:SS`,
  Sekunden ggf. mit Nachkommastellen). Als Zeitstempel immer `server_time` des
  Dispatchers (nicht die eigene VM-Uhr) bzw. den Cursor verwenden — dann spielen Uhrzeitdifferenzen
  keine Rolle.

**Pull statt Webhook**, weil das ERP so keinen eingehenden Endpunkt braucht und den Takt
selbst bestimmt; ein Push-Webhook (Dispatcher → konfigurierbare URL mit Secret) ist als
optionale Ausbaustufe für Echtzeit vorgesehen.

### Empfohlener Takt

1. Alle 5 Minuten: Das ERP sendet neue/geänderte Tickets (`mode=upsert`).
2. Alle 5 Minuten: Das ERP holt `GET /api/ingest/status?since=…` ab und schreibt
   Board-Status/Bearbeiter/Nächster Schritt in seine Ticketfelder zurück.
3. Täglich/monatlich: Zeiterfassung für die Abrechnung abholen (siehe unten).

## Zeiterfassung auslesen — `GET /api/ingest/time-entries`

Liefert alle im Dispatcher erfassten Zeiteinträge — z. B. für die Leistungsabrechnung
im ERP. Kein eigener Schalter; gleicher `X-API-Key`.

Query-Parameter (alle optional):

| Parameter | Bedeutung |
|---|---|
| `since` | nur Einträge mit `entry_date >= since` (Format `JJJJ-MM-TT`) |
| `until` | nur Einträge mit `entry_date <= until` |
| `employee` | nur Einträge eines Mitarbeiters (Rollen-Key, z. B. `ma01`) |
| `limit` | Einträge je Seite, 1–5000 (Standard 5000) |
| `cursor` | Fortsetzung hinter der letzten gelieferten Seite (`next_cursor` der Vorantwort) |

```bash
curl -H "X-API-Key: $KEY" \
  "http://dispatcher:5050/api/ingest/time-entries?since=2026-07-01&until=2026-07-31"
```

Response:

```json
{
  "entries": [
    {
      "id": "…", "task_id": "…",
      "ticket_id": "#ID.002.025.382#", "task_title": "MDE Einrichtung",
      "customer": "Musterunternehmen GmbH", "project": "ERP-Upgrade",
      "employee_role": "ma01", "employee_name": "Micha", "erp_username": "micha.k",
      "entry_date": "2026-07-09", "start_time": "09:00", "end_time": "11:30",
      "hours": 2.5, "activity_type": "Abrechenbar",
      "text": "Anpassung des Belegdrucks …", "username": "RMuenz",
      "over_budget_reason": "",
      "subtask_title": "",
      "created_at": "2026-07-09T10:31:00"
    }
  ],
  "count": 1,
  "total": 1,
  "has_more": false,
  "truncated": false,
  "next_cursor": null,
  "server_time": "2026-07-09T12:00:00"
}
```

- `activity_type` ist eine der gepflegten Leistungsarten (Admin → System; Vorgabe: `Abrechenbar`, `Gewährleistung`, `Hotline`).
- `hours` ist immer auf das 15-Minuten-Raster gerundet (0.25er-Schritte).
- Reine Dauer-Erfassungen (ohne echte Uhrzeiten) haben `start_time = "00:00"`.
- `username` = Dispatcher-Konto des Erfassers; `employee_role`/`employee_name` = wem
  die Leistung zugeordnet ist; `erp_username` für das Mapping auf den ERP-Benutzer.
- `over_budget_reason` = Pflicht-Begründung, wenn der Eintrag das Zeitbudget der
  Aufgabe (geschätzter Aufwand) über die im Admin-Bereich konfigurierte Schwelle
  hinaus überschritten hat; leer, wenn keine Überschreitung vorlag.
- **`subtask_title` (neu ab v2.65 — Unteraufgaben):** Aufgaben können im Board
  Unteraufgaben haben. Deren Zeiteinträge werden für die Abrechnung **dem
  Eltern-Ticket zugerechnet**: `ticket_id`, `task_title`, `customer` und `project`
  tragen dann die Werte der **Hauptaufgabe**, und `subtask_title` enthält den Titel
  der Unteraufgabe als Kontext (leer bei Zeiten direkt auf der Hauptaufgabe).
  Für die ERP-Seite ändert sich nichts am Abgleich — alle Stunden laufen unter der
  bekannten Ticketnummer; `subtask_title` kann optional in den Leistungstext
  übernommen werden.
- `ticket_id`/`task_title`/`customer`/`project` können leer sein, wenn die Aufgabe
  manuell (ohne Ticketnummer) angelegt wurde.
- **Paginierung (ab v2.156):** Höchstens `limit` (Standard/Maximum 5000) Einträge je
  Antwort, stabil absteigend nach `(entry_date, created_at, id)`. `total` ist die Gesamtzahl
  zum Filter, `count` die der Seite. **Eine gekürzte Antwort ist gekennzeichnet:**
  `has_more`/`truncated` = `true` und `next_cursor` (opaker String) für die nächste Seite —
  so lange wiederholen, bis `has_more` falsch ist, und danach `Σ count == total` prüfen
  (Beispielskript macht das). Vor v2.156 wurde bei mehr als 5000 Treffern ohne Hinweis
  abgeschnitten. Für die Abrechnung weiterhin monatsweise per `since`/`until` abholen.
- **Wichtig für die Abrechnung:** Es gibt kein „exportiert"-Flag im Dispatcher, und
  Einträge können nachträglich geändert/gelöscht werden. Die ERP-Seite sollte die
  Feld `id` (stabile UUID) als Schlüssel führen und pro Abrechnungslauf einen
  abgeschlossenen Zeitraum (Vormonat) abholen; erneutes Abholen desselben Zeitraums
  liefert den aktuellen Stand und lässt sich über die `id` abgleichen.

## Kundenstamm & Ansprechpartner — `POST /api/ingest/customers` und `/contacts`

Seit v2.142 kann die ERP-Seite Kunden (inkl. Anschrift und weiteren Adressen) und
Ansprechpartner in den Dispatcher schreiben. Beide Endpunkte brauchen denselben
`X-API-Key` und den Schalter **Neuanlage** (`ingest_enabled`) — ist er aus, kommt
HTTP 403. Body: ein Objekt oder `{"customers":[…]}` bzw. `{"contacts":[…]}` (max. 100).

**Reihenfolge:** erst `/customers`, dann `/contacts` — ein Ansprechpartner verweist über
`customer_number` auf einen bereits bekannten Kunden.

### Feld-Hoheit

- Alles, was **mit `external_id`** über die Schnittstelle kommt (Adressen, Ansprechpartner),
  ist **führend im Quellsystem** und wird bei jedem Push überschrieben.
- Einträge, die im Dispatcher **von Hand** angelegt wurden (ohne `external_id`), Notizen,
  die Kundenfarbe und `email_domains` berührt die Schnittstelle **nie**.
- Über die Schnittstelle wird **nichts gelöscht**. Ein im Quellsystem entfernter Eintrag
  bleibt im Dispatcher stehen (dort von Hand löschen oder auf inaktiv setzen: `active = 0`).
- Unveränderte Einträge werden nicht neu geschrieben und zählen nicht als `updated`.

### Kunden — Felder

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `customer_number` | ja, falls `external_id` fehlt | Schlüssel. Bekannte Nummer = Aktualisierung, sonst Neuanlage. |
| `external_id` | ja, falls `customer_number` fehlt | Alternativer, systemübergreifender Schlüssel (z.B. für ein CRM ohne eigene Kundennummer) — global eindeutig. `customer_number` und `external_id` schließen sich nicht aus, einer der beiden muss aber gesetzt sein. |
| `external_source` | nein | Freitext-Kennzeichen des sendenden Systems (z.B. `erp`, `crm`), nur zu Dokumentationszwecken — beeinflusst den Abgleich nicht. |
| `name` | bei Neuanlage | Kundenname. Gehört der Name schon einem Kunden **ohne** Kundennummer/externe ID, wird die fehlende Referenz dort ergänzt; gehört er einem Kunden mit anderer Referenz → Fehler. |
| `street` | nein | Straße und Hausnummer. |
| `address2` | nein | Adresszusatz (z.B. „c/o Firma XY", Gebäude/Suite, Postfach). |
| `zip`, `city` | nein | Postleitzahl, Ort (bei GB/US der Postcode/ZIP). |
| `state` | nein | Bundesland/Region/County/US-State — bei DE/AT/CH i.d.R. leer, bei GB die Grafschaft, bei US der Bundesstaat (Kürzel wie `NY` oder ausgeschrieben). |
| `country` | nein | Land als Freitext (Name oder ISO-Code, z.B. „Deutschland" oder „DE") — wird unverändert übernommen. |
| `phone`, `email`, `website` | nein | Allgemeine Kontaktdaten des Kunden. |
| `addresses` | nein | Liste weiterer Adressen (max. 50), siehe unten. Fehlt das Feld, bleiben die Adressen unberührt. |

Nicht gesendete Felder bleiben unverändert; ein leerer String leert das Feld.

**Beispiele international** (nur die Anschriftsfelder):

```json
{ "street": "Hauptstraße 12", "zip": "10115", "city": "Berlin", "country": "Deutschland" }
{ "street": "10 Downing Street", "city": "London", "state": "Greater London", "zip": "SW1A 2AA", "country": "GB" }
{ "street": "350 Fifth Avenue", "address2": "Suite 7500", "city": "New York", "state": "NY", "zip": "10118", "country": "US" }
```

### Adressen (`addresses[]`) — Felder

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `external_id` | ja | Schlüssel der Adresse **je Kunde** (z.B. die ERP-Adressnummer). |
| `label` | nein | Bezeichnung (z.B. „Lieferadresse"). |
| `street`, `address2`, `zip`, `city`, `state`, `country` | nein | Anschrift, gleiche Bedeutung wie beim Kunden oben. |
| `is_primary` | nein | `1` = Hauptadresse. Je Kunde gibt es genau eine; ein neuer Haupteintrag löst den bisherigen ab. |

### Ansprechpartner — Felder

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `external_id` | ja | Globaler Schlüssel des Ansprechpartners (z.B. ERP-Personennummer). |
| `customer_number` | bei Neuanlage, falls `customer_external_id` fehlt | Zugehöriger Kunde über dessen Kundennummer (muss bekannt sein). Weicht sie bei einem bekannten Ansprechpartner ab, wird er zum neuen Kunden umgehängt (Adresse und Hauptkennzeichen werden dabei zurückgesetzt). |
| `customer_external_id` | bei Neuanlage, falls `customer_number` fehlt | Zugehöriger Kunde über dessen `external_id` — Alternative zu `customer_number`, wenn der Kunde selbst keine Kundennummer trägt. |
| `salutation` | nein | Anrede. Der Dispatcher zeigt im Board ein Dropdown mit den Schlüsseln `mr` (Herr/Mr), `ms` (Frau/Ms) und `diverse` (Divers/Mx) an, übersetzt nach UI-Sprache. Die Schnittstelle **validiert den Wert nicht** — ein Freitext wie „Herr" oder „Dr." wird unverändert gespeichert und im Dropdown als zusätzlicher Sondereintrag angezeigt. Wer die Board-Anzeige nutzen will, sendet direkt einen der drei Schlüssel. |
| `title` | nein | Titel (z.B. „Dr."). |
| `first_name`, `last_name` | eines von beiden bei Neuanlage | Name. |
| `role_text` | nein | Funktion/Abteilung. |
| `email`, `phone`, `mobile` | nein | Kontaktdaten. |
| `is_primary` | nein | `1` = Hauptansprechpartner des Kunden (je Kunde genau einer). |
| `active` | nein | `0` = inaktiv (z.B. ausgeschieden), Standard `1`. |
| `address_external_id` | nein | Verweis auf eine Adresse **desselben Kunden** (deren `external_id`); leerer String löst die Zuordnung. Unbekannte ID → Fehler für diesen Eintrag. |

Textfelder werden auf 200 Zeichen gekappt.

### Response

```json
{ "created": 1, "updated": 2, "ids": ["…"], "addresses": {"created": 1, "updated": 0}, "errors": [] }
```

`addresses` gibt es nur bei `/customers`. HTTP 201, wenn mindestens ein Eintrag neu
angelegt wurde, sonst 200. Fehlerhafte Einträge stehen in `errors` als
`{"index": n, "error": "…"}`; gültige Einträge desselben Aufrufs sind trotzdem
geschrieben (kein Alles-oder-nichts). HTTP 400 gilt nur für ungültiges JSON, eine
Nicht-Liste oder mehr als 100 Einträge.

## Umsetzung auf der ERP-VM (Windows)

Empfohlene Architektur: **ein PowerShell-Skript, per Windows-Aufgabenplanung alle
5 Minuten**, dazu eine kleine Zustandsdatei (JSON) für die `since`-Zeitstempel.
Kein Dienst, keine Middleware nötig. Die ERP-Datenbank wird **nur gelesen**;
Rückmeldungen (Richtung B) schreiben ausschließlich in dafür vorgesehene eigene
Felder/Tabellen (z. B. Userfelder oder eine eigene Zusatztabelle), nie in
ERP-Systemtabellen.

### Feld-Mapping ERP → API (Vorlage)

Welche ERP-Tabelle die Tickets/Vorgänge enthält, ist installationsabhängig
(CRM, Aufgaben-Center, eigene Zusatztabelle). Das Mapping deshalb als
Projekttabelle festhalten, z. B.:

| API-Feld | ERP-Quelle (Beispiel — anpassen!) |
|---|---|
| `ticket_id` | Vorgangs-/Ticketnummer (eindeutig, numerisch; > 9 Stellen bleiben verlustfrei erhalten) |
| `title` | Betreff/Kurztext |
| `description` | Langtext/Memo |
| `customer_number` | `KHKAdressen`-Kundennummer (empfohlen — eindeutiger als der Name) |
| `customer` | Kundenname (Fallback/Erstanlage-Name) |
| `project` | Projektname/-nummer als Text |
| `priority` | Mapping eigener Prioritätswerte → `Niedrig`/`Mittel`/`Hoch`/`Kritisch` |
| `due_date` | Termin, formatiert als `yyyy-MM-dd` |
| `contact` | Ansprechpartner |
| `erp_username` | ERP-Benutzer des geplanten Bearbeiters |
| `source_status` | `closed` wenn Vorgang im ERP erledigt/geschlossen, sonst `open` |

### Beispielskript (PowerShell 5.1, lauffähiges Gerüst)

Nur die SQL-Abfragen (mit `-- TODO` markiert) und die Status-Zuordnung `$StatusMap` sind projektspezifisch anzupassen. Werte gelangen nur als **SQL-Parameter** in die Abfragen (`Invoke-ErpSql`), nie als Text — so kann ein Status oder Bearbeitername wie `'; DROP TABLE x; --` die Abfrage nicht verändern.

```powershell
# ── ErpDispatchSync.ps1 — alle 5 Minuten per Aufgabenplanung ─────────────────
$Base      = 'http://dispatcher-host:5050'          # oder https://…:5443 (CA importieren)
$ApiKey    = Get-Content 'C:\ErpSync\apikey.txt'   # Key nicht ins Skript schreiben
$Headers   = @{ 'X-API-Key' = $ApiKey }
$StateFile = 'C:\ErpSync\state.json'
$Sql       = @{ ServerInstance = 'ERPSQL\ERP'; Database = 'ErpDB' }

# UTF-8-sicherer POST (PowerShell 5.1 sendet ConvertTo-Json sonst als Latin-1)
function Invoke-DispatcherPost($Uri, $Object) {
    $json = $Object | ConvertTo-Json -Depth 5 -Compress
    Invoke-RestMethod -Method Post -Uri $Uri -Headers $Headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 30
}

# SQL immer mit Parametern — nie Werte in den Abfragetext einsetzen (Schutz vor
# SQL-Injection: ein Wert wie  '; DROP TABLE x; --  bleibt reiner Text).
# Windows-Anmeldung des Aufgabenkontos; Server/Datenbank wie in $Sql.
function Invoke-ErpSql([string]$Query, [hashtable]$Params = @{}, [switch]$NonQuery) {
    $cs   = "Server=$($Sql.ServerInstance);Database=$($Sql.Database);Integrated Security=SSPI"
    $conn = New-Object System.Data.SqlClient.SqlConnection $cs
    try {
        $conn.Open()
        $cmd = $conn.CreateCommand()
        $cmd.CommandText = $Query
        foreach ($k in $Params.Keys) {
            $v = $Params[$k]
            if ($null -eq $v) { $v = [DBNull]::Value }
            [void]$cmd.Parameters.AddWithValue("@$k", $v)
        }
        if ($NonQuery) { return $cmd.ExecuteNonQuery() }
        $tbl = New-Object System.Data.DataTable
        $tbl.Load($cmd.ExecuteReader())
        return ,$tbl
    } finally { $conn.Dispose() }
}

# Board-Status → Wert im ERP. Zurückgeschrieben wird NUR, was hier steht; ein
# unbekannter Status wird protokolliert und übersprungen. TODO: eigene Zielwerte.
$StatusMap = @{
    'Neu'            = 'Neu'
    'In Bearbeitung' = 'In Bearbeitung'
    'Erledigt'       = 'Erledigt'
    'Zurückgestellt' = 'Zurückgestellt'
}

$state = if (Test-Path $StateFile) { Get-Content $StateFile -Raw | ConvertFrom-Json }
         else { [pscustomobject]@{ lastPush = '2000-01-01T00:00:00'; lastStatus = ''; lastCursor = '' } }
# Zustandsdatei einer älteren Fassung: lastCursor nachrüsten
if (-not ($state.PSObject.Properties.Name -contains 'lastCursor')) {
    $state | Add-Member -NotePropertyName lastCursor -NotePropertyValue ''
}

# ── Richtung A: neue/geänderte Vorgänge aus dem ERP pushen (upsert) ──────────────
$query = @"
  -- TODO: projektspezifische Ticket-/Vorgangsquelle
  SELECT TicketNr, Betreff, Langtext, KundenNr, KundenName, Projekt,
         Prioritaet, Termin, Ansprechpartner, Bearbeiter, Erledigt, GeaendertAm
  FROM   dbo.MeineTicketQuelle
  WHERE  GeaendertAm > @since
"@
$rows = @((Invoke-ErpSql $query @{ since = [datetime]$state.lastPush }).Rows)

if ($rows) {
    $tickets = @($rows | ForEach-Object {
        @{
            ticket_id       = "$($_.TicketNr)"
            title           = $_.Betreff
            description     = "$($_.Langtext)"
            customer_number = "$($_.KundenNr)"
            customer        = "$($_.KundenName)"
            project         = "$($_.Projekt)"
            priority        = switch ("$($_.Prioritaet)") {   # TODO: eigenes Mapping
                                '1' { 'Kritisch' } '2' { 'Hoch' } '4' { 'Niedrig' } default { 'Mittel' } }
            due_date        = if ($_.Termin) { ([datetime]$_.Termin).ToString('yyyy-MM-dd') } else { '' }
            contact         = "$($_.Ansprechpartner)"
            erp_username    = "$($_.Bearbeiter)"
            source_status   = if ($_.Erledigt) { 'closed' } else { 'open' }
        }
    })
    # Batches à 100
    for ($i = 0; $i -lt $tickets.Count; $i += 100) {
        $batch = $tickets[$i..([Math]::Min($i + 99, $tickets.Count - 1))]
        $resp  = Invoke-DispatcherPost "$Base/api/ingest/tickets" @{ mode = 'upsert'; tickets = $batch }
        Write-Host "Push: $($resp.created) neu, $($resp.updated.Count) aktualisiert, $($resp.errors.Count) Fehler"
        $resp.errors | ForEach-Object { Write-Warning "Ticket-Index $($_.index): $($_.error)" }
        $resp.assignments | Where-Object { -not $_.matched } | ForEach-Object {
            Write-Warning "Kein Mitarbeiter für erp_username '$($_.erp_username)' ($($_.ticket_id)) — liegt im Eingang" }
    }
    $state.lastPush = ($rows | Measure-Object GeaendertAm -Maximum).Maximum.ToString('yyyy-MM-ddTHH:mm:ss')
}

# ── Richtung B: Board-Status abholen und ins ERP zurückschreiben ────────────
do {
    # Cursor (stabil, auch bei vielen Änderungen mit identischem Zeitstempel); beim
    # allerersten Lauf ohne Cursor startet die Abfrage mit `since` bzw. von vorn.
    $uri  = "$Base/api/ingest/status" + $(
        if     ($state.lastCursor) { "?cursor=$([uri]::EscapeDataString($state.lastCursor))" }
        elseif ($state.lastStatus) { "?since=$([uri]::EscapeDataString($state.lastStatus))" })
    $resp = Invoke-RestMethod -Uri $uri -Headers $Headers -TimeoutSec 30
    foreach ($c in $resp.changes) {
        # Guard: nur ERP-Tickets zurückschreiben — Tickets aus dem internen
        # Nummernkreis des Dispatchers (z.B. SV-1001) sind keine ERP-Vorgänge
        if ($c.ticket_id -notmatch '^#ID\.') { continue }
        $nr = ($c.ticket_id -replace '\D', '').TrimStart('0')   # #ID.002.079.245# → 2079245
        $status = $StatusMap["$($c.board_status)"]
        if (-not $status) {
            Write-Warning "Unbekannter Board-Status '$($c.board_status)' bei $($c.ticket_id) — übersprungen"
            continue
        }
        $bearbeiter = if ($c.assigned_to) { "$($c.assigned_to.erp_username)" } else { '' }
        $update = @"
          -- TODO: Zielfelder im ERP (Userfelder/Zusatztabelle, keine Systemtabellen!)
          UPDATE dbo.MeineTicketQuelle
          SET    BoardStatus     = @status,
                 BoardBearbeiter = @bearbeiter,
                 BoardNextStep   = LEFT(@next, 200)
          WHERE  TicketNr = @nr
"@
        [void](Invoke-ErpSql $update @{ status = $status; bearbeiter = $bearbeiter;
                                         next = "$($c.next_step)"; nr = "$nr" } -NonQuery)
    }
    # Cursor erst nach erfolgreichem Verarbeiten der Seite übernehmen
    if ($resp.next_cursor) { $state.lastCursor = $resp.next_cursor }
} while ($resp.has_more)   # weiterblättern, bis alles abgeholt ist

$state | ConvertTo-Json | Set-Content $StateFile -Encoding UTF8
```

Zeiterfassung für die Abrechnung (separater, z. B. monatlicher Job):

```powershell
$von  = (Get-Date).AddMonths(-1).ToString('yyyy-MM-01')
$bis  = (Get-Date -Day 1).AddDays(-1).ToString('yyyy-MM-dd')
$alle   = @()
$cursor = ''
do {
    $uri  = "$Base/api/ingest/time-entries?since=$von&until=$bis" +
            $(if ($cursor) { "&cursor=$([uri]::EscapeDataString($cursor))" })
    $resp = Invoke-RestMethod -Headers $Headers -TimeoutSec 60 -Uri $uri
    $alle += $resp.entries
    $cursor = $resp.next_cursor
} while ($resp.has_more)
if ($alle.Count -ne $resp.total) { Write-Warning "Unvollständig: $($alle.Count) von $($resp.total) Einträgen!" }
$alle | Export-Csv 'C:\ErpSync\zeiten.csv' -NoTypeInformation -Encoding UTF8
# Import in die Leistungserfassung dann per id-Abgleich (UUID = eindeutiger Schlüssel)
```

### Aufgabenplanung

```powershell
Register-ScheduledTask -TaskName 'ErpDispatchSync' `
  -Action  (New-ScheduledTaskAction -Execute 'powershell.exe' `
             -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\ErpSync\ErpDispatchSync.ps1') `
  -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date) `
             -RepetitionInterval (New-TimeSpan -Minutes 5)) `
  -User 'SYSTEM'
```

## Testplan (Abnahme auf der VM, ohne ERP-Code)

Reihenfolge einhalten; alles per curl oder `Invoke-RestMethod` von der VM aus.
Vorbereitung: API-Key erstellt, unter *Admin → Schnittstellen* die Schalter
**Neuanlage + Updates + Statusrückgabe** aktiviert, für einen Testmitarbeiter der
„CRM/ERP-Benutzername" gepflegt.

| # | Test | Erwartung |
|---|---|---|
| 1 | `GET /api/ingest/status` ohne Key | `401 Ungültiger API-Key` |
| 2 | Einzelticket posten (`ticket_id` + `title`) | `201`, `created: 1`; Aufgabe erscheint im Board-Eingang |
| 3 | Dasselbe Ticket erneut posten | `200`, `created: 0`, Ticketnummer in `duplicates` |
| 4 | Ticket mit gültigem `erp_username` posten | `201`; `assignments[0].matched: true`; Aufgabe direkt in der Mitarbeiter-Spalte |
| 5 | Ticket mit unbekanntem `erp_username` | `201`; `matched: false`, `role: "inbox"` |
| 6 | Ticket mit neuer `customer_number` + `customer` | Kunde entsteht automatisch im Kundenstamm (mit Nummer) |
| 7 | Bekanntes Ticket mit `mode=upsert` + geändertem `title`/`due_date` | `200`, Ticketnummer in `updated`; Änderung + Aktivitätseintrag im Board |
| 8 | Upsert mit `source_status: "closed"` | Badge „✔ Quellsystem geschlossen" (bzw. Status Erledigt, je nach Einstellung) |
| 9 | `GET /status?since=<gestern>` | Testtickets erscheinen mit `board_status`/`assigned_to`; Aufgabe im Board verschieben → nächster Abruf liefert sie erneut |
| 10 | Zeiteintrag im Board erfassen, dann `GET /time-entries?since=<heute>` | Eintrag mit `ticket_id`, `erp_username`, `hours` im 0,25er-Raster |
| 11 | Schalter „Updates" deaktivieren, upsert erneut | `403` mit deutscher Meldung |
| 12 | Batch mit 1 gültigen + 1 fehlerhaften Ticket (ohne `title`) | `201`, `created: 1`, ein Eintrag in `errors`, Batch läuft durch |

## Checkliste für die ERP-Seite

1. API-Key im Dispatcher erstellen (*Admin → Schnittstellen*) und sicher auf der VM
   hinterlegen (Datei mit NTFS-Rechten oder Credential Manager — nicht ins Skript,
   nicht ins Repo).
2. Schnittstellen-Schalter aktivieren: **Neuanlage** (Default an) und je nach Bedarf
   **Updates** + **Statusrückgabe** (Default aus).
3. Im Dispatcher unter *Admin → Mitarbeiter* für jeden Mitarbeiter den ERP-Login in
   das Feld **„CRM/ERP-Benutzername"** eintragen — sonst greifen weder Direktzuordnung
   noch das `erp_username`-Mapping im Zeiterfassungs-Export.
4. Kundenstamm: Kundennummern im Dispatcher pflegen (Board → Stammdaten → Kunden)
   **oder** auf die automatische Anlage per `customer_number` setzen.
5. Feld-Mapping gemäß Vorlage oben implementieren; `ticket_id` unverändert durchreichen
   (Normalisierung übernimmt der Dispatcher), `due_date` strikt als `yyyy-MM-dd`.
6. Response immer auswerten: `errors` loggen, `assignments[].matched == false` melden
   (Hinweis auf fehlende CRM/ERP-Benutzernamen im Mitarbeiterstamm).
7. Retry-Strategie: bei HTTP ≥ 500 oder Netzwerkfehler erneut senden (Dedupe/Upsert
   machen das sicher); bei `401`/`403`/`400` **nicht** retryen, sondern loggen.
8. `since`-Zeitstempel **immer aus `server_time` der Response** persistieren, nie aus
   der VM-Uhr.
9. Testplan (oben) einmal komplett durchspielen, bevor der Sync auf die echte
   Ticketquelle geschaltet wird.

## MCP-Schnittstelle (für AI-Agenten)

Neben der ERP-Anbindung stellt der Dispatcher seine Board-/Aufgaben-Funktionen
als **MCP-Server** (Model Context Protocol) bereit. AI-Clients wie **Claude Desktop /
Claude Code** oder ein AI-Agent können darüber das Board **lesen und pflegen** —
Aufgaben suchen, anlegen, aktualisieren und kommentieren sowie Stammdaten
(Mitarbeiter/Kunden/Projekte/Aufgabentypen) abfragen. Diese Schnittstelle ist von der
ERP-Anbindung unabhängig; wer nur ein ERP integriert, braucht sie nicht.

- **Transport:** Streamable HTTP, JSON-RPC 2.0, stateless (kein SSE-Stream nötig).
- **Endpunkt:** `POST /mcp` (auf demselben Host wie die App, **nicht** unter `/api/`).
- **Auth:** Header `X-API-Key` — **derselbe Schlüssel wie die Ingest-Endpunkte**
  (*Admin-Bereich → Schnittstellen → Bereich „1 · API"*). Fehlender/falscher
  Schlüssel → `401`.
- Kein eigener Schnittstellen-Schalter — verfügbar, sobald ein API-Key existiert.

### Anbindung an Claude Code

```bash
claude mcp add --transport http dispatcher \
  https://<dispatcher-host>:5443/mcp \
  --header "X-API-Key: <schlüssel>"
```

Für Clients mit JSON-Konfiguration (z.B. Claude Desktop) analog ein HTTP-MCP-Server
mit URL und dem `X-API-Key`-Header. Bei selbstsigniertem Caddy-Zertifikat gelten
dieselben TLS-Hinweise wie oben (Root-CA importieren oder HTTP auf 5050 nutzen).

### Tools

| Tool | Zweck | Parameter |
|---|---|---|
| `list_tasks` | Aufgaben auflisten (kompakte Projektion) | `status?`, `assignee?` (Rollen-Key), `customer?`, `project?`, `query?`, `include_archived?`, `limit?` (Default 50, max 200) |
| `get_task` | Eine Aufgabe mit allen Feldern + Kommentaren | `task_id?` **oder** `ticket_id?` |
| `list_columns` | Board-Spalten (Rollen-Key + Anzeigename) | — |
| `list_customers` | Kundenstamm | — |
| `list_projects` | Projekte eines Kunden | `customer` (Pflicht) |
| `list_task_types` | Gepflegte Aufgabentypen | — |
| `get_config` | Gültige Enum-Werte (Status/Priorität/Rollen/Leistungsarten) + Version | — |
| `create_task` | Neue Aufgabe anlegen (Eingang, sofern kein `assignee`) | `title` (Pflicht), `description?`, `customer?`, `project?`, `ticket_id?`, `priority?`, `due_date?` (JJJJ-MM-TT), `assignee?` (Rollen-Key), `next_step?`, `estimated_hours?` |
| `update_task` | Felder einer Aufgabe ändern | `task_id` (Pflicht) + `status?`, `assignee?`, `priority?`, `due_date?`, `next_step?`, `waiting_for_customer?`, `followup_date?`, `estimated_hours?` |
| `add_comment` | Kommentar hinterlegen | `task_id` (Pflicht), `text` (Pflicht) |

**Hinweise**

- Gültige Werte für `status`, `priority`, `assignee` (Rollen-Key) und die
  Leistungsarten liefert `get_config` bzw. `list_columns` — vor dem Schreiben
  abrufen. Ungültige Enum-Werte werden **abgewiesen** (JSON-RPC-Fehler `-32602`),
  nicht still verworfen.
- `create_task` setzt `created_via = "mcp"` und `created_by = "MCP (<Schlüsselname>)"`.
  Ohne `assignee` landet die Aufgabe im Eingang; `estimated_hours` (0–1000) wird
  unverändert übernommen, ungültige Werte werden abgewiesen.
- Änderungen über `update_task` landen im **Aktivitätsprotokoll** der Aufgabe.
- Bewusst **nicht** exponiert: Löschen, Benutzer-/Admin-/AI-Einstellungen und das
  Schreiben von Zeiteinträgen.

### Protokoll-Details

- `initialize` → `serverInfo { name: "Plan and Dispatch AI", version }` +
  `capabilities.tools`. Die vom Client angeforderte `protocolVersion` wird gespiegelt,
  wenn unterstützt (`2025-06-18`, `2025-03-26`, `2024-11-05`), sonst der Server-Default
  `2025-06-18`.
- `notifications/*` (z.B. `notifications/initialized`) → **HTTP 202** ohne Body.
- `ping` → leeres `result`. `tools/list` liefert alle Tools inkl. `inputSchema`.
- `tools/call` → `{ content: [{ type: "text", text: <JSON> }], isError: false }` —
  der Ergebnis-Payload steht als JSON-String im `text`-Feld.
- **Batch** (JSON-Array mehrerer Nachrichten) wird unterstützt; Notifications darin
  erzeugen keine Antwort. `GET /mcp` → `405`.
- Fehlercodes: `-32700` Parse, `-32600` ungültige Anfrage, `-32601` unbekannte Methode,
  `-32602` ungültige Parameter/Tool, `-32603` intern. Fehlender Key → HTTP `401`.

### curl-Beispiele

```bash
KEY="dein-schlüssel"
URL="https://<dispatcher-host>:5443/mcp"      # ggf. -k bei selbstsigniertem Zertifikat

# initialize
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'

# tools/list
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# tools/call — Aufgabe anlegen
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call",
       "params":{"name":"create_task","arguments":{"title":"Neue Aufgabe","priority":"Hoch"}}}'
```

## Ausbaustufen (bewusst noch nicht umgesetzt)

- **Push-Webhook** Dispatcher → ERP (Echtzeit statt 5-Minuten-Polling).
- **Kommentar-Sync** (Board-Kommentare ↔ ERP-Notizen).
- **Zeiterfassungs-Rückbestätigung** („abgerechnet"-Flag am Zeiteintrag).

## Änderungsprotokoll für die ERP-Seite

### v2.236 (Dezember 2026) — gegenüber v2.221

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| Beispielskript umbenannt in `ErpDispatchSync.ps1`, Ordner `erp-sync/`, Funktion `Invoke-ErpSql`. | Keine. Wer das alte Skript nutzt, kann es unverändert weiterverwenden. |

### v2.221 (Dezember 2026) — gegenüber v2.220

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **`due_date` wird geprüft.** Ein Wert, der kein Datum `YYYY-MM-DD` ist, wird nicht mehr gespeichert. Neues Antwortfeld `warnings`. | Wer `YYYY-MM-DD` sendet, muss nichts ändern. `warnings` zusätzlich protokollieren. |

### v2.202 (Dezember 2026) — gegenüber v2.201

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| Die Datenbank erzwingt eine **eindeutige Ticketnummer** je nicht archivierter Aufgabe aus einem Fremdsystem (Push-API, HubSpot). Gleichzeitige Pushs derselben Nummer legen auch bei mehreren Serverprozessen genau eine Aufgabe an. | Keine. Antworten wie bisher (`created`, `duplicates`, mit Upsert `updated`). |

### v2.201 (Dezember 2026) — gegenüber v2.200

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| Das **Beispielskript** (`ErpDispatchSync.ps1`, Abschnitt oben) setzt keine Werte mehr in SQL-Text ein: Lesen und Zurückschreiben laufen über `Invoke-ErpSql` mit **SQL-Parametern** (`System.Data.SqlClient`). Board-Status werden nur über die feste Zuordnung `$StatusMap` zurückgeschrieben; ein unbekannter Status wird protokolliert und übersprungen. | Wer das Beispiel übernommen hat, sollte Richtung A und B auf dieses Muster umstellen (`Invoke-Sqlcmd` mit eingesetzten Werten erlaubt SQL-Injection) und `$StatusMap` auf die eigenen Zielwerte anpassen. Die API selbst ist unverändert. |

### v2.195 (Dezember 2026) — gegenüber v2.194

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| Neue Aufgabenspalten **`adhoc`**, **`budget_moved_hours`** und **`budget_moved_project_hours`** (Budgetklärung). Über Ingest nicht schreibbar. Per Ingest angelegte Aufgaben sind automatisch Ad-hoc-Aufgaben: Zeit ist sofort buchbar, auch ohne Budgetfreigabe. | Keine Anpassung nötig. |

### v2.194 (Dezember 2026) — gegenüber v2.193

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| Neue Aufgabenspalte **`remaining_hours`** (Restaufwand, pflegt der Bearbeiter in der App). Über Ingest nicht schreibbar. | Keine Anpassung nötig. |

### v2.192 (Dezember 2026) — gegenüber v2.191

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Leistungsarten sind pflegbar** (Admin → System). `activity_type` in `GET /time-entries` kann neben `Abrechenbar`, `Gewährleistung` und `Hotline` weitere oder umbenannte Werte tragen. | Nur wenn Leistungsarten umbenannt oder ergänzt werden: die Zuordnung im Export nachziehen. Mit der Vorgabe ändert sich nichts. |

### v2.187 (Dezember 2026) — gegenüber v2.186

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **`estimated_hours` wird nicht mehr gerundet.** Bisher rundete der Dispatcher gelieferte Aufwände auf feste Stufen (0,5 bis 80 h); aus 150 h wurden 80 h, aus 12 h wurden 8 h. Jetzt wird jeder Wert von 0 bis 1000 h übernommen. Größere, negative oder unlesbare Werte ergeben weiterhin „keine Schätzung“. | Keine Anpassung nötig. Gelieferte Aufwände kommen jetzt genau so an, wie das ERP sie sendet. |

### v2.186 (Dezember 2026) — gegenüber v2.185

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Verkettete Aufgaben.** Liegt ein `due_date` im Modus `upsert` vor dem Ende eines offenen Vorgängers, speichert der Dispatcher den frühesten zulässigen Termin und protokolliert ihn. Der Import schlägt nicht fehl. | Keine Anpassung nötig. `GET /status` kann für solche Tickets eine spätere Frist liefern als gesendet. |
| **Neuanforderungen.** Aufgaben können im Dispatcher als Neuanforderung gekennzeichnet werden. Das Kennzeichen ist über die Schnittstelle weder setzbar noch lesbar. Ein leeres `project` wird bei gekennzeichneten Aufgaben ignoriert, weil sie ein Projekt brauchen. | Keine Anpassung nötig. |
| **Budgetfreigabe.** Importierte Aufgaben sind zunächst nicht freigegeben, außer ihr `estimated_hours` passt vollständig in ein im Dispatcher hinterlegtes Projektbudget. Die Freigabe ist über die Schnittstelle weder setzbar noch lesbar. | Keine Anpassung nötig. Ohne Freigabe lassen sich in der Standardeinstellung im Dispatcher keine Zeiten erfassen. |

### v2.156 (Oktober 2026) — gegenüber v2.149

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **`GET /status`: stabiler Cursor** (`cursor`, `limit`, Antwortfelder `has_more` und `next_cursor`), Reihenfolge `(updated_at, id)`. Vorher gingen beim Blättern Tickets verloren, wenn mehr als 500 denselben `updated_at` trugen. `server_time` wird jetzt vor der Abfrage gebildet. | Beispielskript umgestellt (`lastCursor` in `state.json`, Schleife über `has_more`). Alte Skripte laufen weiter, blättern aber nicht tie-sicher — bitte umstellen. Neue Felder sind additiv. |
| **`GET /time-entries`: Paginierung statt stillem Abschneiden** (`limit`, `cursor`; Antwortfelder `total`, `has_more`, `truncated`, `next_cursor`). Reihenfolge jetzt eindeutig `(entry_date, created_at, id)` absteigend. | Bei weniger als 5000 Treffern ändert sich nichts. Bei mehr: `has_more` beachten und weiterblättern; `Export-DispatcherZeiten.ps1` prüft zusätzlich `Σ count == total`. |
| **Ticketnummern mit mehr als 9 Ziffern bleiben verlustfrei** (`#ID.001.000.000.001#`, vorher auf die letzten 9 Stellen gekürzt → Kollisionen). Mehr als 30 Ziffern → Eintrag in `errors[]`. Nummern bis 9 Stellen unverändert. | Wer ≥ 10-stellige Nummern sendet, bekommt für neue Tickets das längere Format zurück (`GET /status`). Der Guard `-notmatch '^#ID\.'` und die Ziffern-Extraktion im Beispielskript funktionieren unverändert. Bereits mit gekürzter Nummer angelegte Tickets werden nicht automatisch umbenannt. |
| **Gleichzeitige Pushs derselben Nummer** legen genau eine Aufgabe an (Prüfen+Anlegen unteilbar). | Keine Anpassung nötig. |

### v2.149 (Oktober 2026) — gegenüber v2.142

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Neue Felder `address2` und `state`** bei Kunde (`CUSTOMER_FIELDS`) und Adresse (`ADDRESS_FIELDS`) — Adresszusatz bzw. Bundesland/Region/County/US-State, für internationale Anschriften (siehe Beispiele im Abschnitt „Kundenstamm & Ansprechpartner"). | Optional. Nicht gesendet = bleibt leer, bestehende Käufe/Zuordnungen sind unberührt. |
| **Anrede-Schlüssel** `mr`/`ms`/`diverse` werden im Board als Dropdown mit übersetzter Anzeige dargestellt. | Keine Pflicht — bestehender Freitext in `salutation` bleibt gültig und wird unverändert gespeichert; neue Integrationen können optional direkt die drei Schlüssel senden. |

### v2.142 (Oktober 2026) — gegenüber v2.107

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Neue Endpunkte `POST /api/ingest/customers` und `POST /api/ingest/contacts`** für Kundenstamm (Anschrift, weitere Adressen) und Ansprechpartner. | Optional. Wer nur Tickets sendet, muss nichts ändern. Wer Stammdaten pflegt: erst Kunden, dann Ansprechpartner senden; Felder und Hoheitsregeln siehe Abschnitt „Kundenstamm & Ansprechpartner". |

### v2.107 (August 2026) — gegenüber v2.97

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Neue Outlook-Add-in-Schnittstelle** (`/api/outlook/*`) für die Übernahme von E-Mails als Aufgaben. Eigene Authentifizierung über persönliche Benutzer-Tokens, nicht über `X-API-Key`. Dokumentiert in `OUTLOOK_API.md`. | Keine — betrifft die ERP-Anbindung nicht. Aus Outlook entstandene Aufgaben tragen `created_via = "outlook"` und erscheinen ganz normal in `GET /api/ingest/status`, sofern sie eine Ticketnummer haben. |
| **Neue Kundenspalte `email_domains`** (Mail-Domains je Kunde, Pflege in den Stammdaten). | Keine — die Push-API kennt das Feld nicht; die Kundenzuordnung über `customer_number`/`customer` ist unverändert. |

### v2.97 (Juli 2026) — gegenüber v2.68

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Neue MCP-Schnittstelle** (`POST /mcp`) für AI-Agenten (Claude Desktop/Code) — eigener Abschnitt „MCP-Schnittstelle (für AI-Agenten)". Nutzt denselben `X-API-Key`. | Keine — betrifft die ERP-Anbindung nicht. Optional: derselbe API-Key funktioniert auch für MCP. |

### v2.68 (Juli 2026) — gegenüber v2.67

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Neue optionale Push-Felder** `task_type`, `estimated_hours`, `next_step` (nur bei Neuanlage ausgewertet, siehe Feldtabelle). | Optional — bestehende Sender funktionieren unverändert. Wer die Felder liefert, spart die manuelle Pflege im Board. |
| **`GET /status` erweitert** um `priority`, `due_date`, `task_type`, `estimated_hours` (additiv). | Keine Anpassung nötig — unbekannte Response-Felder ignorieren. Optional in ERP-Felder zurückschreiben. |

### v2.67 (Juli 2026) — gegenüber v2.62

| Änderung | Auswirkung auf die ERP-Seite |
|---|---|
| **Unteraufgaben** im Board (v2.65): Zeiteinträge auf Unteraufgaben laufen im Export unter dem **Eltern-Ticket**; neues Feld **`subtask_title`** in `GET /time-entries`. | Keine Anpassung nötig — Stunden kommen weiter unter der bekannten Ticketnummer. `subtask_title` optional in den Leistungstext übernehmen. Unteraufgaben erscheinen nie in `GET /status`. |
| **Interner Ticket-Nummernkreis** (v2.64): Dispatcher kann intern angelegte Aufgaben mit eigenen Nummern versehen (optional mit Buchstaben-Präfix, z.B. `SV-1001`). Solche Nummern werden bei der Normalisierung **nicht** angefasst. | `GET /status` kann Tickets mit fremdem Nummernformat liefern → im Rückschreiben überspringen (**neuer Guard im Beispielskript**: `if ($c.ticket_id -notmatch '^#ID\.') { continue }`). Push aus dem ERP ist unverändert (numerische Nummern). |
| **Admin-Bereich umgebaut** (v2.67): Tab „API-Schlüssel" ist im Tab **„Schnittstellen"** aufgegangen (Bereich „1 · API"). | Nur Doku/403-Texte: Fehlermeldungen lauten jetzt `… (Admin-Bereich → Schnittstellen)`. Kein Verhaltensunterschied. |
| PowerShell-Gerüste zusätzlich als Dateien in `erp-sync/`. | Beim Update auf der VM: eigene `-- TODO`-SQL-Anpassungen **nicht** überschreiben — nur den Status-Guard nachziehen. |
