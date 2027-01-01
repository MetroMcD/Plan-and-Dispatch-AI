# MCP Interface — Plan and Dispatch AI

*[Deutsche Fassung](MCP.md)*

The app exposes its board and task functions as an **MCP server** (Model Context
Protocol). AI clients such as **Claude Desktop / Claude Code**, or an AI
agent, can use it to **read and maintain** the board: search, create,
update and comment on tasks, and query master data (employees/customers/
projects/task types).

- **Transport:** Streamable HTTP, JSON-RPC 2.0, stateless (no SSE stream required).
- **Endpoint:** `POST /mcp`
- **Authentication:** `X-API-Key` header. In the admin area → Integrations →
  "Create new key" you choose the **use**:
  - **MCP — read only** (`mcp-read`): read tools (`list_tasks`, `get_task`, `list_columns`,
    `list_customers`, `list_projects`, `list_task_types`, `get_config`). Write tools
    are missing from `tools/list` and are rejected with `-32003` when called.
  - **MCP — read & write** (`mcp-write`): all tools.
  - **ERP interface (push)** (`ingest`): intended only for the ingest routes. Existing
    keys of this type keep **full MCP permissions** for compatibility reasons. For new
    MCP clients, please create a dedicated `mcp-read` or `mcp-write` key and then revoke
    the old key.
  The key is shown in plain text only once. It belongs to no user and reads customers and tasks
  of **all locations** (the *See customers* right does not apply here).

No additional package is needed. The server is implemented directly in Flask
without dependencies (`mcp.py`, a blueprint alongside Ingest/HubSpot).

## Connecting to Claude Code

```bash
claude mcp add --transport http dispatcher \
  https://<host>:5443/mcp \
  --header "X-API-Key: <your-key>"
```

Afterwards, `claude mcp list` or `/mcp` in the client shows the connection, and the
tools are available. For clients with JSON configuration (e.g. Claude
Desktop), add an equivalent HTTP MCP server entry with the URL and the `X-API-Key` header.

> **TLS note:** If the app runs behind the bundled Caddy with a
> self-signed certificate (`tls internal`), clients must trust the root CA
> (or use the public domain / a real certificate;
> a known limitation).

## Tools

| Tool | Purpose | Parameters |
|---|---|---|
| `list_tasks` | List tasks (compact projection) | `status?`, `assignee?` (role key), `customer?`, `project?`, `query?`, `include_archived?`, `limit?` (default 50, max 200) |
| `get_task` | One task with all fields + comments + chaining (`predecessors`, `successors`, `blocked` = open predecessors exist; read-only) | `task_id?` **or** `ticket_id?` |
| `list_columns` | Board columns (role key + display name) | — |
| `list_customers` | Customer master data including address, contact details and primary contact (`primary_contact`) | — |
| `list_projects` | Projects of a customer | `customer` (required) |
| `list_task_types` | Maintained task types | — |
| `get_config` | Valid enum values (status/priority/roles/service types) + version | — |
| `create_task` | Create a new task (Inbox, unless an `assignee` is given) | `title` (required), `description?`, `customer?`, `project?`, `ticket_id?`, `priority?`, `due_date?` (YYYY-MM-DD), `assignee?` (role key), `next_step?`, `estimated_hours?`, `change_request?` = change request; requires `project` and `estimated_hours` (subtasks use the budget of the main task) |
| `update_task` | Change fields of a task. A `due_date` before the end of an open predecessor is rejected with the earliest date; successors move along automatically (`moved_successors`). | `task_id` (required) + `status?`, `assignee?`, `priority?`, `due_date?`, `next_step?`, `waiting_for_customer?`, `followup_date?`, `estimated_hours?`, `change_request?` (set only; it can only be removed in the app) |
| `add_comment` | Add a comment | `task_id` (required), `text` (required) |
| `list_time_entries` | Query time entries incl. hour total | `task_id?` (incl. subtasks), `customer?`, `project?`, `assignee?`, `from?`/`to?` (YYYY-MM-DD, booking day), `limit?` (default 100, max 500) |
| `book_time` | Book time (same rules as the app: quarter-hour rounding, budget check) | `task_id`, `employee` (role key) (required); `hours` **or** `start_time`+`end_time`, `entry_date?` (default today), `activity_type?` (one of the maintained activity types, default: the first in the list), `text?`, `over_budget_reason?` |
| `get_soll_ist` | Target/actual comparison of a project (total, per phase, per task), optionally limited to a period | `customer` (required), `project?`, `from?`, `to?` |
| `get_workload` | Workload: open tasks/hours and overdue tasks per employee vs. weekly hours | — |
| `list_absences` | Absences: person and period, without type and note (default today to +60 days) | `assignee?`, `from?`, `to?` |
| `get_project_plan` | Phases (milestones) and tasks of a project | `customer` (required), `project?` |
| `get_task_activity` | Activity log of a task | `task_id` (required), `limit?` |
| `list_open_reviews` | Open overbooking approvals (read-only) | — |
| `archive_task` | Archive a completed task | `task_id` (required) |

**Notes**

- Valid values for `status`, `priority`, `assignee` (role key) and the
  service types are returned by `get_config` and `list_columns`, so fetch them
  before writing. Invalid enum values are **rejected** (JSON-RPC error `-32602`),
  not silently discarded.
- `create_task` sets `created_via = "mcp"` and `created_by = "MCP (<key name>)"`.
  Without an `assignee`, the task lands in the Inbox. `estimated_hours` (0–1000) is taken
  over unchanged, invalid values are rejected.
- Changes made through `update_task` are recorded in the task's **activity log**
  (status/assignee/priority/due date/follow-up/effort).
- **`book_time`:** if the task has a time budget and the threshold is exceeded, the tool
  rejects the booking without `over_budget_reason` (the error states the budget status). With a
  reason the time is booked and reviewed by AI and the project owner as in the app. The entry
  belongs to the key (`MCP (<key name>)`), not to a user.
- **Budget release:** if the budget of a task has not been released, `book_time` rejects the
  booking by default (the server message is German: `Das Budget dieser Aufgabe ist noch nicht
  freigegeben`). Budgets cannot be released via MCP. `create_task`/`update_task` follow the same
  rules as the app: effort that fits into the project budget is released automatically.
- **Ad-hoc tasks and tasks without a project** are always bookable (budget clarification, v2.195).
- **Locked month:** if `entry_date` falls in a month locked by the admin, `book_time` rejects the
  booking (the server message is German: `Der Monat MM/JJJJ ist für die Zeiterfassung gesperrt …`, v2.196).
- Deliberately **not** exposed: deleting, user/admin/AI settings, changing or deleting
  existing time entries, and approving overbookings.

## Protocol details

- `initialize` → `serverInfo { name: "Plan and Dispatch AI", version }`,
  `capabilities.tools`. The `protocolVersion` requested by the client is
  echoed back if supported (`2025-06-18`, `2025-03-26`, `2024-11-05`),
  otherwise the server default `2025-06-18` is used.
- `notifications/*` (e.g. `notifications/initialized`) are acknowledged with **HTTP 202**
  and no body (notifications receive no JSON-RPC response).
- `ping` → empty `result`.
- `tools/list` returns all tools including `inputSchema`.
- `tools/call` returns `{ content: [{ type: "text", text: <JSON> }], isError: false }`;
  the result payload is a JSON string in the `text` field.
- **Batch:** a JSON array of multiple messages is supported; notifications
  within it produce no response.
- `GET /mcp` → HTTP 405 (no server-initiated SSE stream).
- Error codes: `-32700` parse error, `-32600` invalid request,
  `-32601` unknown method, `-32602` invalid parameters/tool,
  `-32603` internal error, `-32003` write attempt with a read key. Missing or wrong `X-API-Key` → **HTTP 401**.

## curl examples

```bash
KEY="your-key"
URL="https://<host>:5443/mcp"          # add -k for a self-signed certificate if needed

# initialize
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -H 'Accept: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'

# tools/list
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# tools/call — search tasks
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call",
       "params":{"name":"list_tasks","arguments":{"status":"Neu","limit":20}}}'

# tools/call — create a task
curl -s "$URL" -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call",
       "params":{"name":"create_task","arguments":{"title":"Neue Aufgabe","priority":"Hoch"}}}'
```
