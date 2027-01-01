# MCP-Schnittstelle — Plan and Dispatch AI

Die App stellt ihre Board-/Aufgaben-Funktionen als **MCP-Server** (Model Context
Protocol) bereit. AI-Clients wie **Claude Desktop / Claude Code** oder ein
AI-Agent können darüber das Board **lesen und pflegen** — Aufgaben suchen,
anlegen, aktualisieren und kommentieren sowie Stammdaten (Mitarbeiter/Kunden/
Projekte/Aufgabentypen) abfragen.

- **Transport:** Streamable HTTP, JSON-RPC 2.0, stateless (kein SSE-Stream nötig).
- **Endpoint:** `POST /mcp`
- **Authentifizierung:** Header `X-API-Key`. Im Admin-Bereich → Schnittstellen →
  „Neuen Schlüssel erstellen" wählt man die **Verwendung**:
  - **MCP — nur lesen** (`mcp-read`): Lese-Tools (`list_tasks`, `get_task`, `list_columns`,
    `list_customers`, `list_projects`, `list_task_types`, `get_config`). Schreibende Tools
    fehlen in `tools/list` und werden bei Aufruf mit `-32003` abgewiesen.
  - **MCP — lesen & schreiben** (`mcp-write`): alle Tools.
  - **ERP-Schnittstelle (Push)** (`ingest`): nur für die Ingest-Routen gedacht. Bestehende
    Schlüssel dieser Art behalten aus Kompatibilitätsgründen **volle MCP-Rechte** — für neue
    MCP-Clients bitte einen eigenen `mcp-read`- oder `mcp-write`-Schlüssel anlegen und den
    alten Schlüssel anschließend widerrufen.
  Der Schlüssel wird nur einmal im Klartext angezeigt. Er gehört keinem Benutzer und liest
  Kunden und Aufgaben **aller Standorte** (das Recht „Kunden sehen“ gilt hier nicht).

Kein zusätzliches Paket nötig — der Server ist dependency-frei direkt in Flask
implementiert (`mcp.py`, Blueprint neben Ingest/HubSpot).

## Anbindung an Claude Code

```bash
claude mcp add --transport http dispatcher \
  https://<host>:5443/mcp \
  --header "X-API-Key: <dein-schlüssel>"
```

Danach `claude mcp list` bzw. `/mcp` im Client zeigt die Verbindung, und die
Tools stehen zur Verfügung. Für Clients mit JSON-Konfiguration (z. B. Claude
Desktop) analog ein HTTP-MCP-Server-Eintrag mit URL und dem `X-API-Key`-Header.

> **TLS-Hinweis:** Läuft die App hinter dem mitgelieferten Caddy mit
> selbstsigniertem Zertifikat (`tls internal`), müssen Clients die Root-CA
> vertrauen (oder es wird die öffentliche Domain / ein echtes Zertifikat
> genutzt).

## Tools

| Tool | Zweck | Parameter |
|---|---|---|
| `list_tasks` | Aufgaben auflisten (kompakte Projektion) | `status?`, `assignee?` (Rollen-Key), `customer?`, `project?`, `query?`, `include_archived?`, `limit?` (Default 50, max 200) |
| `get_task` | Eine Aufgabe mit allen Feldern + Kommentaren + Verkettung (`predecessors`, `successors`, `blocked` = es gibt offene Vorgänger; nur lesend) | `task_id?` **oder** `ticket_id?` |
| `list_columns` | Board-Spalten (Rollen-Key + Anzeigename) | — |
| `list_customers` | Kundenstamm inkl. Anschrift, Kontaktdaten und Hauptansprechpartner (`primary_contact`) | — |
| `list_projects` | Projekte eines Kunden | `customer` (Pflicht) |
| `list_task_types` | Gepflegte Aufgabentypen | — |
| `get_config` | Gültige Enum-Werte (Status/Priorität/Rollen/Leistungsarten) + Version | — |
| `create_task` | Neue Aufgabe anlegen (Eingang, sofern kein `assignee`) | `title` (Pflicht), `description?`, `customer?`, `project?`, `ticket_id?`, `priority?`, `due_date?` (JJJJ-MM-TT), `assignee?` (Rollen-Key), `next_step?`, `estimated_hours?`, `change_request?` = Neuanforderung; braucht `project` und `estimated_hours` (Unteraufgaben nutzen das Budget der Hauptaufgabe) |
| `update_task` | Felder einer Aufgabe ändern. Ein `due_date` vor dem Ende eines offenen Vorgängers wird mit dem frühesten Termin abgelehnt; Nachfolger rücken automatisch mit (`moved_successors`). | `task_id` (Pflicht) + `status?`, `assignee?`, `priority?`, `due_date?`, `next_step?`, `waiting_for_customer?`, `followup_date?`, `estimated_hours?`, `change_request?` (nur setzen; entfernen geht nur in der App) |
| `add_comment` | Kommentar hinterlegen | `task_id` (Pflicht), `text` (Pflicht) |
| `list_time_entries` | Zeiteinträge abfragen, inkl. Stundensumme | `task_id?` (inkl. Unteraufgaben), `customer?`, `project?`, `assignee?`, `from?`/`to?` (JJJJ-MM-TT, Buchungstag), `limit?` (Default 100, max 500) |
| `book_time` | Zeit buchen (gleiche Regeln wie die App: Viertelstunden-Rundung, Budgetprüfung) | `task_id`, `employee` (Rollen-Key) (Pflicht); `hours` **oder** `start_time`+`end_time`, `entry_date?` (Default heute), `activity_type?` (eine der gepflegten Leistungsarten, Default: die erste der Liste), `text?`, `over_budget_reason?` |
| `get_soll_ist` | Soll/Ist-Vergleich eines Projekts (Gesamt, je Phase, je Aufgabe), optional auf einen Zeitraum begrenzt | `customer` (Pflicht), `project?`, `from?`, `to?` |
| `get_workload` | Auslastung: offene Aufgaben/Stunden und Überfällige je Mitarbeiter vs. Wochenstunden | — |
| `list_absences` | Abwesenheiten: Person und Zeitraum, ohne Art und Notiz (Default heute bis +60 Tage) | `assignee?`, `from?`, `to?` |
| `get_project_plan` | Phasen (Meilensteine) und Aufgaben eines Projekts | `customer` (Pflicht), `project?` |
| `get_task_activity` | Aktivitätsprotokoll einer Aufgabe | `task_id` (Pflicht), `limit?` |
| `list_open_reviews` | Offene Überbuchungs-Freigaben (nur lesen) | — |
| `archive_task` | Erledigte Aufgabe archivieren | `task_id` (Pflicht) |

**Hinweise**

- Gültige Werte für `status`, `priority`, `assignee` (Rollen-Key) und die
  Leistungsarten liefert `get_config` bzw. `list_columns` — vor dem Schreiben
  abrufen. Ungültige Enum-Werte werden **abgewiesen** (JSON-RPC-Fehler `-32602`),
  nicht still verworfen.
- `create_task` setzt `created_via = "mcp"` und `created_by = "MCP (<Schlüsselname>)"`.
  Ohne `assignee` landet die Aufgabe im Eingang. `estimated_hours` (0–1000) wird
  unverändert übernommen, ungültige Werte werden abgewiesen.
- Änderungen über `update_task` landen im **Aktivitätsprotokoll** der Aufgabe
  (Status/Zuständig/Priorität/Frist/Wiedervorlage/Aufwand).
- **`book_time`:** Gibt es ein Zeitbudget und wird die Schwelle überschritten, lehnt das
  Tool ohne `over_budget_reason` ab (Fehlertext nennt den Budgetstand) — mit Begründung
  wird gebucht, die Überbuchung läuft wie in der App durch AI-Prüfung und Projekt-Owner
  (Hinweis an der Glocke, Freigabe im Dialog). Der Eintrag gehört dem Schlüssel
  (`MCP (<Schlüsselname>)`), nicht einem Benutzer. Die Freigabe selbst wird **nicht** per
  MCP entschieden.
- **Budgetfreigabe:** Ist das Budget einer Aufgabe nicht freigegeben, lehnt `book_time` in der
  Standardeinstellung ab („Das Budget dieser Aufgabe ist noch nicht freigegeben“). Freigeben
  ist per MCP nicht möglich. `create_task`/`update_task` folgen denselben Regeln wie die App:
  Passt der Aufwand ins Projektbudget, wird er automatisch freigegeben.
- **Ad-hoc-Aufgaben und Aufgaben ohne Projekt** sind immer buchbar (Budgetklärung, v2.195).
- **Gesperrter Monat:** Liegt `entry_date` in einem vom Admin gesperrten Monat, lehnt `book_time` ab
  („Der Monat MM/JJJJ ist für die Zeiterfassung gesperrt …“, v2.196).
- Bewusst **nicht** exponiert: Löschen, Benutzer-/Admin-/AI-Einstellungen, das Ändern
  oder Löschen bestehender Zeiteinträge und die Freigabe von Überbuchungen.

## Protokoll-Details

- `initialize` → `serverInfo { name: "Plan and Dispatch AI", version }`,
  `capabilities.tools`. Die vom Client angeforderte `protocolVersion` wird
  gespiegelt, wenn unterstützt (`2025-06-18`, `2025-03-26`, `2024-11-05`),
  sonst der Server-Default `2025-06-18`.
- `notifications/*` (z. B. `notifications/initialized`) werden mit **HTTP 202**
  ohne Body quittiert (Notifications erhalten keine JSON-RPC-Antwort).
- `ping` → leeres `result`.
- `tools/list` liefert alle Tools inkl. `inputSchema`.
- `tools/call` liefert `{ content: [{ type: "text", text: <JSON> }], isError: false }`;
  der Ergebnis-Payload steht als JSON-String im `text`-Feld.
- **Batch:** ein JSON-Array mehrerer Nachrichten wird unterstützt; Notifications
  darin erzeugen keine Antwort.
- `GET /mcp` → HTTP 405 (kein Server-initiierter SSE-Stream).
- Fehlercodes: `-32700` Parse-Fehler, `-32600` ungültige Anfrage,
  `-32601` unbekannte Methode, `-32602` ungültige Parameter/Tool,
  `-32603` interner Fehler, `-32003` Schreibversuch mit Lese-Schlüssel. Fehlender/falscher `X-API-Key` → **HTTP 401**.

## curl-Beispiele

```bash
KEY="dein-schlüssel"
URL="https://<host>:5443/mcp"          # ggf. -k bei selbstsigniertem Zertifikat

# initialize
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -H 'Accept: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'

# tools/list
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# tools/call — Aufgaben suchen
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call",
       "params":{"name":"list_tasks","arguments":{"status":"Neu","limit":20}}}'

# tools/call — Aufgabe anlegen
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call",
       "params":{"name":"create_task","arguments":{"title":"Neue Aufgabe","priority":"Hoch"}}}'
```
