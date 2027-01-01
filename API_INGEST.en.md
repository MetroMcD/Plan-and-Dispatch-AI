# Plan & Dispatch — Ingest API for ERP / Ticket System Integration

*[Deutsche Fassung](API_INGEST.md)*

**As of: Dispatcher v2.156** · Changes are documented in the change log
at the end.

This document describes the complete interface between an external
system (ERP/CRM, ticket system, middleware) and the Plan & Dispatch board.
It is written so that the sender side (e.g. a sync service on the
ERP VM) can be built **without knowledge of the Dispatcher source code**.
The runnable PowerShell skeletons from this document are also provided as separate
files in the `erp-sync/` folder (ready to copy onto the VM).

The interface has five endpoints:

| Endpoint | Direction | Purpose |
|---|---|---|
| `POST /api/ingest/tickets` | ERP → Dispatcher | Create tickets; with `mode=upsert` also update them |
| `GET /api/ingest/status` | Dispatcher → ERP | Report board status/assignee/next step back (polling) |
| `GET /api/ingest/time-entries` | Dispatcher → ERP | Export time tracking for service billing |
| `POST /api/ingest/customers` | ERP → Dispatcher | Create/reconcile the customer master including address and further addresses (since v2.142) |
| `POST /api/ingest/contacts` | ERP → Dispatcher | Create/reconcile contacts per customer (since v2.142) |

All five use the same `X-API-Key`. From the ERP side this is a pure **pull/push model**
— the Dispatcher never calls the ERP, so the ERP VM
needs no inbound endpoint and no inbound firewall rule.

**Additionally: MCP interface for AI agents.** Besides the ERP integration,
the Dispatcher provides an **MCP server** (`POST /mcp`) through which AI clients (e.g.
Claude Desktop/Code) can read and maintain the board. It uses an `X-API-Key` **with the usage "MCP"** — preferably a dedicated key: "MCP — read only" or "MCP — read & write". For compatibility reasons an ERP key also continues to work for MCP (full rights), but it should be replaced for that purpose.
If you only connect an ERP, you can skip this part — the documentation is further below in the
section "MCP interface (for AI agents)".

**Additionally: Outlook add-in.** For turning emails into tasks there is a
separate interface (`POST /api/outlook/email`, authenticated with a user token instead of
`X-API-Key`). It is completely independent of the ERP integration and documented in its own
file: **`OUTLOOK_API.en.md`**.

## Network, TLS & Prerequisites (VM setup)

- **Base URLs:** `http://<dispatcher-host>:5050` **and** `https://<dispatcher-host>:5443`.
  HTTPS is served by Caddy with a **self-signed** certificate (`tls internal`).
- **Recommendation inside the company network:** either use HTTP on port 5050, or import
  the Caddy root CA into the Windows certificate store on the VM
  (on the Dispatcher host: `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .`,
  then on the VM: `Import-Certificate -FilePath root.crt -CertStoreLocation Cert:\LocalMachine\Root`).
  Workarounds without a CA import: `curl -k`, PowerShell 7 `-SkipCertificateCheck`
  (PowerShell 5.1 does not have this parameter).
- **Firewall:** outbound from the ERP VM to the Dispatcher host, port 5050 or 5443.
  Nothing is needed inbound.
- **Encoding:** UTF-8, `Content-Type: application/json`. Non-ASCII characters (e.g. umlauts) in the body must be
  UTF-8 encoded (PowerShell 5.1 pitfall — see the example script below).
- **Auth:** HTTP header `X-API-Key: <key>` on every call. The key is created in the Dispatcher under
  *Admin area → Integrations → section "1 · API"* and is shown in plain text exactly
  **once**. Under "Usage" you choose the type: *ERP interface (push)* for the routes in this file, *MCP — read only* / *MCP — read & write* for `/mcp`. An MCP key does not work for the ERP routes; for compatibility reasons an ERP key also works for MCP (see above). Missing/wrong key → `401`.
- **Interface switches:** Each direction has its own on/off switch in the Dispatcher
  (*Admin area → Integrations → Interface switches*):

  | Switch | Effect | Default |
  |---|---|---|
  | **Creation** (`ingest_enabled`) | `POST /api/ingest/tickets` | **on** |
  | **Updates** (`ingest_updates_enabled`) | `mode=upsert` | off |
  | **Status return** (`ingest_status_enabled`) | `GET /api/ingest/status` | off |

  Disabled directions respond with `403` and a German error message — the
  ERP side should log `403` as "direction switched off" and **not** retry.
  The time-tracking export has no switch (always available as soon as an
  API key exists).

## Creating tickets — `POST /api/ingest/tickets`

Body: a single ticket object **or** a batch (max. **100** tickets per request):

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

- **Effect:** Every accepted ticket is created as a task.
  - Without `erp_username` (or without a match): column **"Inbox" (inbox)** → manual/AI distribution.
  - With an `erp_username` that is mapped to an employee: **directly into that employee's column**.
- **Idempotency:** Tickets are deduplicated via the normalized ticket number.
  Sending the same ticket repeatedly creates **no** duplicates — retries are safe.

### Fields per ticket

| Field | Required | Type | Description |
|---|---|---|---|
| `ticket_id` | **yes** | String | Ticket number from the source system. Normalized server-side to the format `#ID.000.000.000#`: all non-digits are removed and the number is padded with leading zeros to 9 digits. **Numbers with more than 9 digits are preserved losslessly** and grouped into further groups of three (`1000000001` → `#ID.001.000.000.001#`) — up to v2.155 they were truncated to the last 9 digits, so different tickets collapsed into one. Leading zeros do not count (`0000000001` = `1`); more than 30 digits are reported as an error (`errors[]`). `"2079244"`, `"ID 2079244"` and `"#ID.002.079.244#"` are therefore identical. Dedupe key. **Exception:** If the value starts with a **letter** (e.g. `SV-1001`), it is kept unchanged (dedupe then uses the exact string) — this format is reserved for the Dispatcher's internal number range; the ERP side should keep sending purely numeric numbers. |
| `title` | **yes** | String | Short title of the task. |
| `description` | no | String | Long description / CRM text. Multiple lines allowed. |
| `customer` | no | String | Customer name. Matched case-insensitively against the customer master; unknown customers are **created automatically**. |
| `customer_number` | no | String | **Customer number from the ERP/CRM** (e.g. ERP customer number). Case-insensitive match against the "Cust. no." field in the Dispatcher's customer master (maintained under Board → Master data → Customers). On a match, **the customer number takes precedence** over the `customer` name match — typos or differing spellings in the name then do not matter. **Unknown numbers create the customer automatically**: with a `customer` name the customer is created with this number (or an existing name match is supplemented with the number — existing, differing numbers are never overwritten); without a name a placeholder "Customer &lt;number&gt;" is created. On the next ticket the customer can then be identified unambiguously by the key. |
| `project` | no | String | Project name (free text, not validated). |
| `priority` | no | String | One of the values `Niedrig`, `Mittel`, `Hoch`, `Kritisch` (low, medium, high, critical; exact spelling). Invalid/missing values → `Mittel`. |
| `due_date` | no | String | Due date in the format `YYYY-MM-DD` (ISO 8601). A time appended to the date is cut off. Other formats are **not accepted**: the ticket arrives without a due date (with `upsert` the previous due date stays), and the response lists it under `warnings`. |
| `contact` | no | String | Contact person at the customer; appended to the description as a line `Ansprechpartner: <value>` (the label is German; it means "contact"). |
| `task_type` | no | String | Task type (e.g. `Installation`, `Schulung` (training)). Case-insensitive match against the task types maintained in the Dispatcher (Board → Master data → Task types); unknown values are **ignored** (field stays empty, no error). Evaluated only on **creation** — afterwards the board leads. |
| `estimated_hours` | no | Number | Effort estimate in hours (8 h = 1 person-day), 0 to 1000, taken over unchanged (rounded to hundredths); `0`, negative, unreadable or larger values ⇒ no estimate, the ticket is still created. Evaluated only on **creation**. A supplied estimate is **not** overwritten by the AI classification. |
| `next_step` | no | String | Next step (short text, max. 50 characters — excess length is truncated). Evaluated only on **creation** — afterwards the board leads (see field ownership). |
| `erp_username` | no | String | **User name of the planned assignee in the CRM/ERP** (e.g. ERP login). Case-insensitive match against the "CRM/ERP user name" field in the Dispatcher's employee master (maintained under *Admin area → Employees*). On a match the task goes directly into that employee's column, otherwise into the Inbox. The result of the match is in the response under `assignments`. |
| `source_status` | no | String | `"open"` or `"closed"`. `closed` marks the task as "closed in the source system" (badge + activity entry; depending on the Dispatcher setting *"Behavior for closed source tickets"* additionally status → `Erledigt` (done)). `open` removes the marker again. Evaluated on creation **and** with `mode=upsert`; omitting the field = no change. |
| `mode` | no | String | `"upsert"` enables update semantics for the whole request (see below). Alternatively as the query parameter `?mode=upsert`. Any other value → `400`. |

Unknown additional fields are ignored (no error).

### Field lengths (server-side truncation)

Over-long values cause **no error**; they are silently truncated:

| Field | Max. length |
|---|---|
| `title` | 300 characters |
| `description` | 20,000 characters |
| `contact`, `project` | 200 characters |
| `next_step` | 50 characters |

### Response

**`201 Created`** — at least one ticket was created. **`200 OK`** — the request
was valid, but nothing was created (e.g. all duplicates or only updates). Identical structure:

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

| Field | Meaning |
|---|---|
| `created` | Number of newly created tasks. |
| `ids` | Internal task IDs (UUIDs) in creation order. |
| `duplicates` | Normalized ticket numbers that already existed — **skipped, no update** (without `mode=upsert`). Duplicates within the same batch also end up here. |
| `updated` | Filled only with `mode=upsert`: all already known ticket numbers of the batch (regardless of whether anything actually changed — repeats are safe). Always `[]` without upsert. |
| `errors` | Per faulty ticket: `index` (0-based position in the batch) + German error message (`ticket_id fehlt` (missing), `ticket_id ungültig (mehr als 30 Ziffern)` (invalid, more than 30 digits), `title fehlt`, `Ticket muss ein JSON-Objekt sein` (ticket must be a JSON object)). Errors of individual tickets do **not** abort the batch. |
| `warnings` | Tickets that were created/updated but with one field not accepted: `index`, `ticket_id`, `field` (currently only `due_date`), `warning` (German text). Otherwise `[]`. |
| `assignments` | Only for **newly created** tickets that were sent with `erp_username`: result of the employee match. `matched: false` ⇒ the task is in the Inbox (`role: "inbox"`). |

### Error responses (all endpoints)

The `error` texts are returned in German by the server; the English meaning is given in parentheses.

| Status | Body (`error`) | Cause |
|---|---|---|
| `400` | `Ungültiges oder fehlendes JSON` (invalid or missing JSON) | Body is not parseable JSON. |
| `400` | `"tickets" muss eine Liste sein` (`"tickets"` must be a list) | `tickets` is not an array. |
| `400` | `Maximal 100 Tickets pro Request` (max. 100 tickets per request) | Batch limit exceeded — split the batch. |
| `400` | `Unbekannter mode: <wert>` (unknown mode: <value>) | `mode` is set but is not `upsert`. |
| `401` | `Ungültiger API-Key` (invalid API key) | Header missing, key wrong or revoked. **Do not retry** — check the key. |
| `403` | `Push-Schnittstelle ist deaktiviert (Admin-Bereich → Schnittstellen)` (push interface is disabled) | "Creation" switch off. |
| `403` | `Updates (upsert) sind deaktiviert (Admin-Bereich → Schnittstellen)` (updates are disabled) | `mode=upsert` with the update switch off. |
| `403` | `Statusrückgabe ist deaktiviert (Admin-Bereich → Schnittstellen)` (status return is disabled) | `GET /status` with the switch off. |

### Behavior in the Dispatcher (relevant for designing the sender side)

- **Dedupe = no update (default mode):** If a ticket changes in the source system
  afterwards, the change is **not** applied without `mode=upsert` — the ticket
  counts as a duplicate.
- **Status/column:** New tasks always start with status `Neu` (new); the column depends on the
  `erp_username` match (see above).
- **AI classification:** Optional (Dispatcher setting *"Classify tickets automatically"*).
  Runs in the background **after** the HTTP response — the caller
  never waits for the LLM. The AI sets priority/tags/structured description/milestone,
  but does **not** change the column.
- **Timeouts/retry:** The endpoint responds without LLM involvement, typically < 1 s.
  Recommended client timeout: 30 s. On network errors or HTTP ≥ 500 simply resend
  (idempotent). Never retry `4xx`.
- **Concurrent pushes:** Checking for a known ticket number and creating the task are atomic —
  two concurrent requests with the same number (a retry, a parallel
  HubSpot sync) create exactly **one** task; the second reports `duplicates`
  (with `mode=upsert`: `updated`). Since v2.202 the database itself enforces this as well
  (unique ticket number per task from an external system), not only the server process.
- **Order:** Within a batch, tickets are processed in array order.

## Regular status exchange

### Principle: field ownership instead of conflict resolution

Every field has exactly **one leading system** — so there are no sync loops:

| Leading system | Fields |
|---|---|
| **Source system (ERP/CRM)** | Title, description, customer, priority, project, due date, contact, source status (open/closed) |
| **Dispatcher (board)** | Column/assignee, board status (`Neu`/`In Bearbeitung`/`Erledigt`/`Zurückgestellt` — new/in progress/done/deferred), next step, structured description, tags, milestone, effort estimate, task type |

For `task_type`, `estimated_hours` and `next_step` the ERP side may send
starting values on **creation** (see the field table) — from then on the board leads;
with `mode=upsert` these fields are ignored.

The ERP side therefore only writes source-system fields **to** the Dispatcher and only reads
board fields **back** — never the other way round.

### Direction A — ERP → Dispatcher (updates via `mode=upsert`)

`POST /api/ingest/tickets` with the body field `"mode": "upsert"` (or `?mode=upsert`):
known ticket numbers are then no longer skipped but updated in the
source-system-led fields.

- **Only the fields that are sent are updated** — a ticket without a `due_date` field
  leaves the due date untouched. A field with an empty value `""` **deletes** the value
  (applies to `due_date`, `project`, `description`). To leave a field alone, omit
  the field entirely.
- `priority` is applied on updates only if the value is valid; invalid
  values are ignored (no fallback to `Mittel` as on creation).
- Board-led fields (column, status, next step, …) always remain untouched.
- All changes appear in the task's activity log
  ("Update from source system: title, due date" — the entry text is German in the app).
- An `erp_username` in an update is **ignored** — the column assignment applies only on
  creation (afterwards the board leads).

### Direction B — Dispatcher → ERP (fetching status)

`GET /api/ingest/status?cursor=<cursor>` (same `X-API-Key`) returns all
tickets known via the interface (= tasks with a ticket number) that have changed since the
cursor. The first call comes without a parameter or with
`since=<ISO-8601 timestamp>`:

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

- **Pagination (since v2.156):** The order is stably `(updated_at, id)`.
  `has_more: true` = another page follows; `next_cursor` (format
  `<updated_at>|<id>`, treat as an opaque string) continues after it — completely
  and without double delivery even if more than 500 tickets carry the same
  `updated_at`. With no hits, `next_cursor` stays equal to the cursor that was passed in
  (or `null` if none was passed) — then keep the previous cursor.
  Optional `limit` (1–500, default 500).
- `since` is optional (legacy contract, `updated_at > since`); `cursor` takes precedence. With neither,
  all tickets with a ticket number are returned. **`since` alone is not tie-safe when
  paging onwards** — for multi-page fetches always use `cursor`/`next_cursor`.
- **Main tasks only:** Subtasks (created on the board under a main task)
  **never** appear in the status return — they carry no ticket number of their own;
  their recorded time runs in the time-tracking export under the parent ticket (see below).
- **Foreign ticket numbers possible:** If the Dispatcher additionally uses its internal
  number range (e.g. `SV-1001` for manually created tasks), these
  tickets also appear in the status return. The ERP side must **skip** numbers that do not match its own
  format (see the guard in the example script) — otherwise
  `SV-1001` would wrongly be interpreted as ERP case `1001` after digit extraction.
- **Max. 500 entries per call**, ascending by `(updated_at, id)`. As long as
  `has_more` is true, keep paging with `next_cursor`.
- After successful processing, **persist the `next_cursor` of the last page** and send it as
  `cursor` on the next run (idempotent — fetching twice does no harm).
  `server_time` is generated **before** the query; if you keep working with `since=<server_time>`,
  you likewise lose no change that arrived during the fetch.
- `assigned_to` is `null` as long as the ticket is in the Inbox. `board_status` is
  one of `Neu`, `In Bearbeitung`, `Erledigt`, `Zurückgestellt` (new, in progress, done, deferred); `done` is the
  convenient boolean variant of "Erledigt".
- Since v2.68 additionally per ticket: `priority` (`Niedrig`/`Mittel`/`Hoch`/`Kritisch`),
  `due_date` (`YYYY-MM-DD` or `""`), `task_type` (task type or `""`) and
  `estimated_hours` (effort estimate in hours, `0` = none). Simply ignore unknown fields
  — the response is only extended **additively**.
- Timestamps are **local server time without a time zone suffix** (`YYYY-MM-DDTHH:MM:SS`,
  seconds possibly with fractional digits). Always use the Dispatcher's `server_time`
  (not your own VM clock) or the cursor as the timestamp — then clock
  differences do not matter.

**Pull instead of webhook**, because this way the ERP needs no inbound endpoint and sets the pace
itself; a push webhook (Dispatcher → configurable URL with secret) is planned as an
optional expansion stage for real time.

### Recommended cadence

1. Every 5 minutes: the ERP sends new/changed tickets (`mode=upsert`).
2. Every 5 minutes: the ERP fetches `GET /api/ingest/status?since=…` and writes
   board status/assignee/next step back into its ticket fields.
3. Daily/monthly: fetch time tracking for billing (see below).

## Reading time tracking — `GET /api/ingest/time-entries`

Returns all time entries recorded in the Dispatcher — e.g. for service billing
in the ERP. No separate switch; same `X-API-Key`.

Query parameters (all optional):

| Parameter | Meaning |
|---|---|
| `since` | only entries with `entry_date >= since` (format `YYYY-MM-DD`) |
| `until` | only entries with `entry_date <= until` |
| `employee` | only entries of one employee (role key, e.g. `ma01`) |
| `limit` | entries per page, 1–5000 (default 5000) |
| `cursor` | continuation after the last delivered page (`next_cursor` of the previous response) |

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

- `activity_type` is one of the maintained activity types (Admin → System; default: `Abrechenbar` (billable), `Gewährleistung` (warranty), `Hotline`).
- `hours` is always rounded to the 15-minute grid (steps of 0.25).
- Pure duration entries (without real clock times) have `start_time = "00:00"`.
- `username` = the recorder's Dispatcher account; `employee_role`/`employee_name` = to whom
  the work is attributed; `erp_username` for mapping to the ERP user.
- `over_budget_reason` = mandatory justification when the entry exceeded the task's time budget
  (estimated effort) by more than the threshold configured in the Admin area;
  empty when there was no overrun.
- **`subtask_title` (new since v2.65 — subtasks):** Tasks can have
  subtasks on the board. Their time entries are **attributed to the parent ticket**
  for billing: `ticket_id`, `task_title`, `customer` and `project`
  then carry the values of the **main task**, and `subtask_title` contains the title
  of the subtask as context (empty for time booked directly on the main task).
  Nothing changes for the ERP side in the reconciliation — all hours run under the
  known ticket number; `subtask_title` can optionally be copied into the service
  text.
- `ticket_id`/`task_title`/`customer`/`project` can be empty if the task was
  created manually (without a ticket number).
- **Pagination (since v2.156):** At most `limit` (default/maximum 5000) entries per
  response, stably descending by `(entry_date, created_at, id)`. `total` is the total number
  for the filter, `count` the number on the page. **A truncated response is flagged:**
  `has_more`/`truncated` = `true` and `next_cursor` (opaque string) for the next page —
  repeat until `has_more` is false, then check `Σ count == total`
  (the example script does this). Before v2.156, results beyond 5000 hits were cut off
  without any notice. For billing, keep fetching month by month via `since`/`until`.
- **Important for billing:** There is no "exported" flag in the Dispatcher, and
  entries can be changed/deleted afterwards. The ERP side should keep the
  field `id` (stable UUID) as the key and fetch one
  closed period (previous month) per billing run; fetching the same period again
  returns the current state and can be reconciled via the `id`.

## Customer master & contacts — `POST /api/ingest/customers` and `/contacts`

Since v2.142 the ERP side can write customers (including address and further addresses) and
contacts into the Dispatcher. Both endpoints need the same
`X-API-Key` and the **Creation** switch (`ingest_enabled`) — if it is off, you get
HTTP 403. Body: an object or `{"customers":[…]}` / `{"contacts":[…]}` (max. 100).

**Order:** first `/customers`, then `/contacts` — a contact refers via
`customer_number` to an already known customer.

### Field ownership

- Everything that arrives via the interface **with `external_id`** (addresses, contacts)
  is **led by the source system** and is overwritten on every push.
- Entries that were created **by hand** in the Dispatcher (without `external_id`), notes,
  the customer color and `email_domains` are **never** touched by the interface.
- **Nothing is deleted** via the interface. An entry removed in the source system
  stays in the Dispatcher (delete it by hand there or set it inactive: `active = 0`).
- Unchanged entries are not rewritten and do not count as `updated`.

### Customers — fields

| Field | Required | Meaning |
|---|---|---|
| `customer_number` | yes, if `external_id` is missing | Key. Known number = update, otherwise creation. |
| `external_id` | yes, if `customer_number` is missing | Alternative, cross-system key (e.g. for a CRM without its own customer number) — globally unique. `customer_number` and `external_id` are not mutually exclusive, but one of the two must be set. |
| `external_source` | no | Free-text label of the sending system (e.g. `erp`, `crm`), for documentation purposes only — does not affect the matching. |
| `name` | on creation | Customer name. If the name already belongs to a customer **without** a customer number/external ID, the missing reference is added there; if it belongs to a customer with a different reference → error. |
| `street` | no | Street and house number. |
| `address2` | no | Address line 2 (e.g. "c/o Company XY", building/suite, P.O. box). |
| `zip`, `city` | no | Postal code, city (for GB/US the postcode/ZIP). |
| `state` | no | State/region/county/US state — usually empty for DE/AT/CH, the county for GB, the state for US (abbreviation such as `NY` or spelled out). |
| `country` | no | Country as free text (name or ISO code, e.g. "Deutschland" or "DE") — stored unchanged. |
| `phone`, `email`, `website` | no | General contact details of the customer. |
| `addresses` | no | List of further addresses (max. 50), see below. If the field is missing, the addresses remain untouched. |

Fields that are not sent remain unchanged; an empty string clears the field.

**International examples** (address fields only):

```json
{ "street": "Hauptstraße 12", "zip": "10115", "city": "Berlin", "country": "Deutschland" }
{ "street": "10 Downing Street", "city": "London", "state": "Greater London", "zip": "SW1A 2AA", "country": "GB" }
{ "street": "350 Fifth Avenue", "address2": "Suite 7500", "city": "New York", "state": "NY", "zip": "10118", "country": "US" }
```

### Addresses (`addresses[]`) — fields

| Field | Required | Meaning |
|---|---|---|
| `external_id` | yes | Key of the address **per customer** (e.g. the ERP address number). |
| `label` | no | Label (e.g. "Delivery address"). |
| `street`, `address2`, `zip`, `city`, `state`, `country` | no | Address, same meaning as for the customer above. |
| `is_primary` | no | `1` = main address. There is exactly one per customer; a new main entry replaces the previous one. |

### Contacts — fields

| Field | Required | Meaning |
|---|---|---|
| `external_id` | yes | Global key of the contact (e.g. the ERP person number). |
| `customer_number` | on creation, if `customer_external_id` is missing | Associated customer via its customer number (must be known). If it differs for a known contact, the contact is moved to the new customer (address and main flag are reset in the process). |
| `customer_external_id` | on creation, if `customer_number` is missing | Associated customer via its `external_id` — an alternative to `customer_number` when the customer itself has no customer number. |
| `salutation` | no | Salutation. The Dispatcher shows a dropdown on the board with the keys `mr` (Mr), `ms` (Ms) and `diverse` (Mx), translated to the UI language. The interface **does not validate the value** — free text such as "Herr" or "Dr." is stored unchanged and shown in the dropdown as an additional special entry. If you want to use the board display, send one of the three keys directly. |
| `title` | no | Title (e.g. "Dr."). |
| `first_name`, `last_name` | one of the two on creation | Name. |
| `role_text` | no | Function/department. |
| `email`, `phone`, `mobile` | no | Contact details. |
| `is_primary` | no | `1` = main contact of the customer (exactly one per customer). |
| `active` | no | `0` = inactive (e.g. left the company), default `1`. |
| `address_external_id` | no | Reference to an address **of the same customer** (its `external_id`); an empty string clears the assignment. Unknown ID → error for this entry. |

Text fields are truncated to 200 characters.

### Response

```json
{ "created": 1, "updated": 2, "ids": ["…"], "addresses": {"created": 1, "updated": 0}, "errors": [] }
```

`addresses` exists only for `/customers`. HTTP 201 if at least one entry was newly
created, otherwise 200. Faulty entries appear in `errors` as
`{"index": n, "error": "…"}`; valid entries of the same call are
still written (not all-or-nothing). HTTP 400 applies only to invalid JSON, a
non-list or more than 100 entries.

## Implementation on the ERP VM (Windows)

Recommended architecture: **a PowerShell script, run every
5 minutes by Windows Task Scheduler**, plus a small state file (JSON) for the `since` timestamps.
No service, no middleware needed. The ERP database is **only read**;
feedback (direction B) is written exclusively to dedicated custom
fields/tables (e.g. user fields or a custom supplementary table), never into
ERP system tables.

### Field mapping ERP → API (template)

Which ERP table contains the tickets/cases depends on the installation
(CRM, task center, custom supplementary table). Record the mapping therefore
as a project table, e.g.:

| API field | ERP source (example — adapt!) |
|---|---|
| `ticket_id` | Case/ticket number (unique, numeric; > 9 digits are preserved losslessly) |
| `title` | Subject/short text |
| `description` | Long text/memo |
| `customer_number` | `KHKAdressen` customer number (recommended — more unambiguous than the name) |
| `customer` | Customer name (fallback/name for initial creation) |
| `project` | Project name/number as text |
| `priority` | Mapping of your own priority values → `Niedrig`/`Mittel`/`Hoch`/`Kritisch` |
| `due_date` | Due date, formatted as `yyyy-MM-dd` |
| `contact` | Contact |
| `erp_username` | ERP user of the planned assignee |
| `source_status` | `closed` if the case is done/closed in the ERP, otherwise `open` |

### Example script (PowerShell 5.1, runnable skeleton)

Only the SQL queries (marked with `-- TODO`) and the status mapping `$StatusMap` need to be adapted to the project. Values reach the queries only as **SQL parameters** (`Invoke-ErpSql`), never as text — so a status or assignee name like `'; DROP TABLE x; --` cannot change the query.

```powershell
# ── ErpDispatchSync.ps1 — every 5 minutes via Task Scheduler ─────────────────
$Base      = 'http://dispatcher-host:5050'          # or https://…:5443 (import the CA)
$ApiKey    = Get-Content 'C:\ErpSync\apikey.txt'   # don't put the key in the script
$Headers   = @{ 'X-API-Key' = $ApiKey }
$StateFile = 'C:\ErpSync\state.json'
$Sql       = @{ ServerInstance = 'ERPSQL\ERP'; Database = 'ErpDB' }

# UTF-8-safe POST (PowerShell 5.1 would otherwise send ConvertTo-Json as Latin-1)
function Invoke-DispatcherPost($Uri, $Object) {
    $json = $Object | ConvertTo-Json -Depth 5 -Compress
    Invoke-RestMethod -Method Post -Uri $Uri -Headers $Headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 30
}

# Always use SQL parameters — never put values into the query text (protects
# against SQL injection: a value like  '; DROP TABLE x; --  stays plain text).
# Windows login of the task account; server/database as in $Sql.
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

# Board status → value in the ERP. ONLY what is listed here is written back; an
# unknown status is logged and skipped. TODO: your own target values.
$StatusMap = @{
    'Neu'            = 'Neu'
    'In Bearbeitung' = 'In Bearbeitung'
    'Erledigt'       = 'Erledigt'
    'Zurückgestellt' = 'Zurückgestellt'
}

$state = if (Test-Path $StateFile) { Get-Content $StateFile -Raw | ConvertFrom-Json }
         else { [pscustomobject]@{ lastPush = '2000-01-01T00:00:00'; lastStatus = ''; lastCursor = '' } }
# State file from an older version: add lastCursor
if (-not ($state.PSObject.Properties.Name -contains 'lastCursor')) {
    $state | Add-Member -NotePropertyName lastCursor -NotePropertyValue ''
}

# ── Direction A: push new/changed cases from the ERP (upsert) ────────────────────
$query = @"
  -- TODO: project-specific ticket/case source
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
            priority        = switch ("$($_.Prioritaet)") {   # TODO: your own mapping
                                '1' { 'Kritisch' } '2' { 'Hoch' } '4' { 'Niedrig' } default { 'Mittel' } }
            due_date        = if ($_.Termin) { ([datetime]$_.Termin).ToString('yyyy-MM-dd') } else { '' }
            contact         = "$($_.Ansprechpartner)"
            erp_username    = "$($_.Bearbeiter)"
            source_status   = if ($_.Erledigt) { 'closed' } else { 'open' }
        }
    })
    # Batches of 100
    for ($i = 0; $i -lt $tickets.Count; $i += 100) {
        $batch = $tickets[$i..([Math]::Min($i + 99, $tickets.Count - 1))]
        $resp  = Invoke-DispatcherPost "$Base/api/ingest/tickets" @{ mode = 'upsert'; tickets = $batch }
        Write-Host "Push: $($resp.created) new, $($resp.updated.Count) updated, $($resp.errors.Count) errors"
        $resp.errors | ForEach-Object { Write-Warning "Ticket index $($_.index): $($_.error)" }
        $resp.assignments | Where-Object { -not $_.matched } | ForEach-Object {
            Write-Warning "No employee for erp_username '$($_.erp_username)' ($($_.ticket_id)) — task is in the Inbox" }
    }
    $state.lastPush = ($rows | Measure-Object GeaendertAm -Maximum).Maximum.ToString('yyyy-MM-ddTHH:mm:ss')
}

# ── Direction B: fetch board status and write it back to the ERP ─────────────────
do {
    # Cursor (stable, even with many changes sharing an identical timestamp); on the
    # very first run without a cursor the query starts with `since` or from the beginning.
    $uri  = "$Base/api/ingest/status" + $(
        if     ($state.lastCursor) { "?cursor=$([uri]::EscapeDataString($state.lastCursor))" }
        elseif ($state.lastStatus) { "?since=$([uri]::EscapeDataString($state.lastStatus))" })
    $resp = Invoke-RestMethod -Uri $uri -Headers $Headers -TimeoutSec 30
    foreach ($c in $resp.changes) {
        # Guard: write back ERP tickets only — tickets from the Dispatcher's internal
        # number range (e.g. SV-1001) are not ERP cases
        if ($c.ticket_id -notmatch '^#ID\.') { continue }
        $nr = ($c.ticket_id -replace '\D', '').TrimStart('0')   # #ID.002.079.245# → 2079245
        $status = $StatusMap["$($c.board_status)"]
        if (-not $status) {
            Write-Warning "Unknown board status '$($c.board_status)' for $($c.ticket_id) — skipped"
            continue
        }
        $bearbeiter = if ($c.assigned_to) { "$($c.assigned_to.erp_username)" } else { '' }
        $update = @"
          -- TODO: target fields in the ERP (user fields/supplementary table, no system tables!)
          UPDATE dbo.MeineTicketQuelle
          SET    BoardStatus     = @status,
                 BoardBearbeiter = @bearbeiter,
                 BoardNextStep   = LEFT(@next, 200)
          WHERE  TicketNr = @nr
"@
        [void](Invoke-ErpSql $update @{ status = $status; bearbeiter = $bearbeiter;
                                         next = "$($c.next_step)"; nr = "$nr" } -NonQuery)
    }
    # Take over the cursor only after the page has been processed successfully
    if ($resp.next_cursor) { $state.lastCursor = $resp.next_cursor }
} while ($resp.has_more)   # keep paging until everything has been fetched

$state | ConvertTo-Json | Set-Content $StateFile -Encoding UTF8
```

Time tracking for billing (a separate job, e.g. monthly):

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
if ($alle.Count -ne $resp.total) { Write-Warning "Incomplete: $($alle.Count) of $($resp.total) entries!" }
$alle | Export-Csv 'C:\ErpSync\zeiten.csv' -NoTypeInformation -Encoding UTF8
# Import into service recording afterwards by matching on id (UUID = unique key)
```

### Task Scheduler

```powershell
Register-ScheduledTask -TaskName 'ErpDispatchSync' `
  -Action  (New-ScheduledTaskAction -Execute 'powershell.exe' `
             -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\ErpSync\ErpDispatchSync.ps1') `
  -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date) `
             -RepetitionInterval (New-TimeSpan -Minutes 5)) `
  -User 'SYSTEM'
```

## Test plan (acceptance on the VM, without ERP code)

Keep to the order; everything via curl or `Invoke-RestMethod` from the VM.
Preparation: API key created, the switches **Creation + Updates + Status return**
enabled under *Admin → Integrations*, and the
"CRM/ERP user name" maintained for one test employee.

| # | Test | Expected |
|---|---|---|
| 1 | `GET /api/ingest/status` without a key | `401 Ungültiger API-Key` (invalid API key) |
| 2 | Post a single ticket (`ticket_id` + `title`) | `201`, `created: 1`; task appears in the board Inbox |
| 3 | Post the same ticket again | `200`, `created: 0`, ticket number in `duplicates` |
| 4 | Post a ticket with a valid `erp_username` | `201`; `assignments[0].matched: true`; task directly in the employee's column |
| 5 | Ticket with an unknown `erp_username` | `201`; `matched: false`, `role: "inbox"` |
| 6 | Ticket with a new `customer_number` + `customer` | Customer is created automatically in the customer master (with number) |
| 7 | Known ticket with `mode=upsert` + changed `title`/`due_date` | `200`, ticket number in `updated`; change + activity entry on the board |
| 8 | Upsert with `source_status: "closed"` | Badge "✔ Quellsystem geschlossen" (closed in source system) (or status `Erledigt`, depending on the setting) |
| 9 | `GET /status?since=<yesterday>` | Test tickets appear with `board_status`/`assigned_to`; move a task on the board → the next fetch returns it again |
| 10 | Record a time entry on the board, then `GET /time-entries?since=<today>` | Entry with `ticket_id`, `erp_username`, `hours` in 0.25 steps |
| 11 | Disable the "Updates" switch, upsert again | `403` with a German message |
| 12 | Batch with 1 valid + 1 faulty ticket (without `title`) | `201`, `created: 1`, one entry in `errors`, the batch runs through |

## Checklist for the ERP side

1. Create an API key in the Dispatcher (*Admin → Integrations*) and store it securely on the VM
   (file with NTFS permissions or Credential Manager — not in the script,
   not in the repo).
2. Enable the interface switches: **Creation** (default on) and, as needed,
   **Updates** + **Status return** (default off).
3. In the Dispatcher under *Admin → Employees*, enter each employee's ERP login in
   the **"CRM/ERP user name"** field — otherwise neither direct assignment
   nor the `erp_username` mapping in the time-tracking export will work.
4. Customer master: maintain customer numbers in the Dispatcher (Board → Master data → Customers)
   **or** rely on automatic creation via `customer_number`.
5. Implement the field mapping according to the template above; pass `ticket_id` through unchanged
   (the Dispatcher handles normalization), `due_date` strictly as `yyyy-MM-dd`.
6. Always evaluate the response: log `errors`, report `assignments[].matched == false`
   (hint at missing CRM/ERP user names in the employee master).
7. Retry strategy: on HTTP ≥ 500 or a network error, resend (dedupe/upsert
   make this safe); on `401`/`403`/`400` do **not** retry, just log.
8. **Always persist `since` timestamps from the response's `server_time`**, never from
   the VM clock.
9. Run through the test plan (above) completely once before switching the sync to the real
   ticket source.

## MCP interface (for AI agents)

Besides the ERP integration, the Dispatcher provides its board/task functions
as an **MCP server** (Model Context Protocol). AI clients such as **Claude Desktop /
Claude Code** or an AI agent can use it to **read and maintain** the board —
search, create, update and comment on tasks, and query master data
(employees/customers/projects/task types). This interface is independent of the
ERP integration; if you only integrate an ERP, you do not need it.

- **Transport:** Streamable HTTP, JSON-RPC 2.0, stateless (no SSE stream needed).
- **Endpoint:** `POST /mcp` (on the same host as the app, **not** under `/api/`).
- **Auth:** header `X-API-Key` — **the same key as the ingest endpoints**
  (*Admin area → Integrations → section "1 · API"*). Missing/wrong
  key → `401`.
- No separate interface switch — available as soon as an API key exists.

### Connecting to Claude Code

```bash
claude mcp add --transport http dispatcher \
  https://<dispatcher-host>:5443/mcp \
  --header "X-API-Key: <key>"
```

For clients with JSON configuration (e.g. Claude Desktop), set up an HTTP MCP server
analogously with the URL and the `X-API-Key` header. With a self-signed Caddy certificate
the same TLS notes as above apply (import the root CA or use HTTP on 5050).

### Tools

| Tool | Purpose | Parameters |
|---|---|---|
| `list_tasks` | List tasks (compact projection) | `status?`, `assignee?` (role key), `customer?`, `project?`, `query?`, `include_archived?`, `limit?` (default 50, max 200) |
| `get_task` | One task with all fields + comments | `task_id?` **or** `ticket_id?` |
| `list_columns` | Board columns (role key + display name) | — |
| `list_customers` | Customer master | — |
| `list_projects` | Projects of a customer | `customer` (required) |
| `list_task_types` | Maintained task types | — |
| `get_config` | Valid enum values (status/priority/roles/activity types) + version | — |
| `create_task` | Create a new task (Inbox unless an `assignee` is given) | `title` (required), `description?`, `customer?`, `project?`, `ticket_id?`, `priority?`, `due_date?` (YYYY-MM-DD), `assignee?` (role key), `next_step?`, `estimated_hours?` |
| `update_task` | Change fields of a task | `task_id` (required) + `status?`, `assignee?`, `priority?`, `due_date?`, `next_step?`, `waiting_for_customer?`, `followup_date?`, `estimated_hours?` |
| `add_comment` | Add a comment | `task_id` (required), `text` (required) |

**Notes**

- Valid values for `status`, `priority`, `assignee` (role key) and the
  activity types are provided by `get_config` and `list_columns` — fetch them before
  writing. Invalid enum values are **rejected** (JSON-RPC error `-32602`),
  not silently discarded.
- `create_task` sets `created_via = "mcp"` and `created_by = "MCP (<key name>)"`.
  Without an `assignee` the task lands in the Inbox; `estimated_hours` (0–1000) is taken
  over unchanged, invalid values are rejected.
- Changes made via `update_task` end up in the task's **activity log**.
- Deliberately **not** exposed: deletion, user/admin/AI settings and
  writing time entries.

### Protocol details

- `initialize` → `serverInfo { name: "Plan and Dispatch AI", version }` +
  `capabilities.tools`. The `protocolVersion` requested by the client is echoed back
  if supported (`2025-06-18`, `2025-03-26`, `2024-11-05`), otherwise the server default
  `2025-06-18`.
- `notifications/*` (e.g. `notifications/initialized`) → **HTTP 202** without a body.
- `ping` → empty `result`. `tools/list` returns all tools including `inputSchema`.
- `tools/call` → `{ content: [{ type: "text", text: <JSON> }], isError: false }` —
  the result payload is in the `text` field as a JSON string.
- **Batch** (JSON array of several messages) is supported; notifications within it
  produce no response. `GET /mcp` → `405`.
- Error codes: `-32700` parse, `-32600` invalid request, `-32601` unknown method,
  `-32602` invalid parameters/tool, `-32603` internal. Missing key → HTTP `401`.

### curl examples

```bash
KEY="your-key"
URL="https://<dispatcher-host>:5443/mcp"      # add -k if the certificate is self-signed

# initialize
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'

# tools/list
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# tools/call — create a task
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call",
       "params":{"name":"create_task","arguments":{"title":"Neue Aufgabe","priority":"Hoch"}}}'
```

## Expansion stages (deliberately not implemented yet)

- **Push webhook** Dispatcher → ERP (real time instead of 5-minute polling).
- **Comment sync** (board comments ↔ ERP notes).
- **Time-tracking confirmation** ("billed" flag on the time entry).

## Change log for the ERP side

### v2.236 (December 2026) — compared to v2.221

| Change | Impact on the ERP side |
|---|---|
| Example script renamed to `ErpDispatchSync.ps1`, folder `erp-sync/`, function `Invoke-ErpSql`. | None. Anyone using the old script can keep it unchanged. |

### v2.221 (December 2026) — compared to v2.220

| Change | Effect on the ERP side |
|---|---|
| **`due_date` is checked.** A value that is not a date `YYYY-MM-DD` is no longer stored. New response field `warnings`. | Nothing to change if you send `YYYY-MM-DD`. Also log `warnings`. |

### v2.202 (December 2026) — compared to v2.201

| Change | Impact on the ERP side |
|---|---|
| The database enforces a **unique ticket number** per non-archived task from an external system (push API, HubSpot). Concurrent pushes of the same number create exactly one task, even with several server processes. | None. Responses as before (`created`, `duplicates`, with upsert `updated`). |

### v2.201 (December 2026) — compared to v2.200

| Change | Impact on the ERP side |
|---|---|
| The **example script** (`ErpDispatchSync.ps1`, section above) no longer puts values into SQL text: reading and writing back run through `Invoke-ErpSql` with **SQL parameters** (`System.Data.SqlClient`). Board statuses are written back only via the fixed mapping `$StatusMap`; an unknown status is logged and skipped. | If you adopted the example, switch directions A and B to this pattern (`Invoke-Sqlcmd` with inserted values allows SQL injection) and adapt `$StatusMap` to your own target values. The API itself is unchanged. |

### v2.195 (December 2026) — compared to v2.194

| Change | Impact on the ERP side |
|---|---|
| New task columns **`adhoc`**, **`budget_moved_hours`** and **`budget_moved_project_hours`** (budget clarification). Not writable via ingest. Tasks created via ingest are ad-hoc tasks automatically: time can be booked right away, even without a budget release. | No change needed. |

### v2.194 (December 2026) — compared to v2.193

| Change | Impact on the ERP side |
|---|---|
| New task column **`remaining_hours`** (remaining effort, maintained by the assignee in the app). Not writable via ingest. | No change needed. |

### v2.192 (December 2026) — compared to v2.191

| Change | Impact on the ERP side |
|---|---|
| **Activity types are maintainable** (Admin → System). `activity_type` in `GET /time-entries` can carry further or renamed values besides `Abrechenbar`, `Gewährleistung` and `Hotline`. | Only if activity types are renamed or added: adjust the mapping in the export. With the defaults nothing changes. |

### v2.187 (December 2026) — compared to v2.186

| Change | Impact on the ERP side |
|---|---|
| **`estimated_hours` is no longer rounded.** Previously the Dispatcher rounded supplied estimates to fixed steps (0.5 to 80 h); 150 h became 80 h and 12 h became 8 h. Now every value from 0 to 1000 h is taken over. Larger, negative or unreadable values still mean "no estimate". | No adjustment needed. Supplied estimates now arrive exactly as the ERP sends them. |

### v2.186 (December 2026) — compared to v2.185

| Change | Impact on the ERP side |
|---|---|
| **Linked tasks.** If a `due_date` in `upsert` mode lies before the end of an open predecessor, the Dispatcher stores the earliest allowed date and logs it. The import does not fail. | No adjustment needed. For such tickets, `GET /status` can return a later due date than the one sent. |
| **Change requests.** Tasks can be marked as a change request in the Dispatcher. The marker can be neither set nor read through the interface. An empty `project` is ignored for marked tasks because they need a project. | No adjustment needed. |
| **Budget release.** Imported tasks are not released at first, unless their `estimated_hours` fit completely into a project budget set in the Dispatcher. The release can be neither set nor read through the interface. | No adjustment needed. Without a release, no time can be tracked in the Dispatcher by default. |

### v2.156 (October 2026) — compared to v2.149

| Change | Impact on the ERP side |
|---|---|
| **`GET /status`: stable cursor** (`cursor`, `limit`, response fields `has_more` and `next_cursor`), order `(updated_at, id)`. Previously, tickets were lost when paging if more than 500 carried the same `updated_at`. `server_time` is now generated before the query. | Example script updated (`lastCursor` in `state.json`, loop over `has_more`). Old scripts keep working but do not page tie-safely — please migrate. New fields are additive. |
| **`GET /time-entries`: pagination instead of silent truncation** (`limit`, `cursor`; response fields `total`, `has_more`, `truncated`, `next_cursor`). Order is now unambiguously `(entry_date, created_at, id)` descending. | With fewer than 5000 hits nothing changes. With more: watch `has_more` and keep paging; `Export-DispatcherZeiten.ps1` additionally checks `Σ count == total`. |
| **Ticket numbers with more than 9 digits are preserved losslessly** (`#ID.001.000.000.001#`, previously truncated to the last 9 digits → collisions). More than 30 digits → entry in `errors[]`. Numbers up to 9 digits unchanged. | Anyone sending numbers with 10 or more digits gets the longer format back for new tickets (`GET /status`). The guard `-notmatch '^#ID\.'` and the digit extraction in the example script work unchanged. Tickets already created with a truncated number are not renamed automatically. |
| **Concurrent pushes of the same number** create exactly one task (check + create are atomic). | No adjustment needed. |

### v2.149 (October 2026) — compared to v2.142

| Change | Impact on the ERP side |
|---|---|
| **New fields `address2` and `state`** on customer (`CUSTOMER_FIELDS`) and address (`ADDRESS_FIELDS`) — address line 2 and state/region/county/US state, for international addresses (see the examples in the section "Customer master & contacts"). | Optional. Not sent = stays empty, existing records/assignments are untouched. |
| **Salutation keys** `mr`/`ms`/`diverse` are shown on the board as a dropdown with translated display. | Not mandatory — existing free text in `salutation` remains valid and is stored unchanged; new integrations can optionally send the three keys directly. |

### v2.142 (October 2026) — compared to v2.107

| Change | Impact on the ERP side |
|---|---|
| **New endpoints `POST /api/ingest/customers` and `POST /api/ingest/contacts`** for the customer master (address, further addresses) and contacts. | Optional. If you only send tickets, nothing needs to change. If you maintain master data: send customers first, then contacts; for fields and ownership rules see the section "Customer master & contacts". |

### v2.107 (August 2026) — compared to v2.97

| Change | Impact on the ERP side |
|---|---|
| **New Outlook add-in interface** (`/api/outlook/*`) for turning emails into tasks. Its own authentication via personal user tokens, not via `X-API-Key`. Documented in `OUTLOOK_API.en.md`. | None — does not affect the ERP integration. Tasks created from Outlook carry `created_via = "outlook"` and appear in `GET /api/ingest/status` as usual, provided they have a ticket number. |
| **New customer column `email_domains`** (mail domains per customer, maintained in the master data). | None — the push API does not know the field; customer assignment via `customer_number`/`customer` is unchanged. |

### v2.97 (July 2026) — compared to v2.68

| Change | Impact on the ERP side |
|---|---|
| **New MCP interface** (`POST /mcp`) for AI agents (Claude Desktop/Code) — its own section "MCP interface (for AI agents)". Uses the same `X-API-Key`. | None — does not affect the ERP integration. Optional: the same API key also works for MCP. |

### v2.68 (July 2026) — compared to v2.67

| Change | Impact on the ERP side |
|---|---|
| **New optional push fields** `task_type`, `estimated_hours`, `next_step` (evaluated on creation only, see the field table). | Optional — existing senders work unchanged. Anyone who supplies the fields saves manual maintenance on the board. |
| **`GET /status` extended** with `priority`, `due_date`, `task_type`, `estimated_hours` (additive). | No adjustment needed — ignore unknown response fields. Optionally write them back into ERP fields. |

### v2.67 (July 2026) — compared to v2.62

| Change | Impact on the ERP side |
|---|---|
| **Subtasks** on the board (v2.65): time entries on subtasks run in the export under the **parent ticket**; new field **`subtask_title`** in `GET /time-entries`. | No adjustment needed — hours keep arriving under the known ticket number. Optionally copy `subtask_title` into the service text. Subtasks never appear in `GET /status`. |
| **Internal ticket number range** (v2.64): the Dispatcher can give internally created tasks their own numbers (optionally with a letter prefix, e.g. `SV-1001`). Such numbers are **not** touched during normalization. | `GET /status` can return tickets with a foreign number format → skip them when writing back (**new guard in the example script**: `if ($c.ticket_id -notmatch '^#ID\.') { continue }`). Push from the ERP is unchanged (numeric numbers). |
| **Admin area restructured** (v2.67): the "API keys" tab has been merged into the **"Integrations"** tab (section "1 · API"). | Docs/403 texts only: error messages now read `… (Admin-Bereich → Schnittstellen)`. No difference in behavior. |
| PowerShell skeletons additionally as files in `erp-sync/`. | When updating on the VM: do **not** overwrite your own `-- TODO` SQL adaptations — only add the status guard. |
