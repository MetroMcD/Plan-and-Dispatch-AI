# Plan & Dispatch — Outlook Add-in Interface

*[Deutsche Fassung](OUTLOOK_API.md)*

**As of: Dispatcher v2.135 · Add-in v1.3.0** · Server contract for the Outlook add-in. The
requirements for the add-in itself are in `docs/OUTLOOK_ADDIN_REQUIREMENTS.md`.

## Goal

From within Outlook, **one task per case, not per email** is created:

1. An open email becomes a task with one click — directly in the signed-in employee's
   column or in the Inbox.
2. If the email belongs to an existing task (ticket number in the subject, same
   conversation thread), it is **attached there as a comment** instead of creating a new
   task. A completed task is reopened in the process.
3. The **customer** is recognized even for forwarded emails, sent emails and freemail
   senders — via original sender, recipients, customer number and customer name in the text.
4. Master data does **not change silently**: domain learning never affects your own
   company, suppliers or ambiguous domains; every change is logged in the customer master data.
5. When opened, the add-in shows what the Dispatcher already knows about the email and
   links the task on the board.
6. Security at the level of the web sign-in: tokens expire, a password change signs out
   the add-in devices, and visibility rights apply here as well.

| Endpoint | Purpose |
|---|---|
| `POST /api/outlook/login` | Exchange username + password for a personal token |
| `GET /api/outlook/me` | Identity + server state (connection test) |
| `POST /api/outlook/lookup` | **What does the Dispatcher know about this email?** (read-only) |
| `POST /api/outlook/email` | **Create a task from an email or attach it to a task** |
| `POST /api/outlook/logout` | Revoke the token |

All JSON, UTF-8. The base URL is the Dispatcher address, e.g.
`https://dispatcher.example.com`. Requests over **2 MB** are rejected with **413**.

---

## Prerequisites

1. **Admin area → Integrations → 4 · Outlook add-in → "Interface active"** —
   as long as the switch is off, `login`, `lookup` and `email` respond with **403**.
2. **Valid TLS certificate.** Outlook only loads add-ins over HTTPS and does not accept
   self-signed certificates. The `tls internal` from the `Caddyfile` is **not**
   sufficient — you need the public domain or a real certificate.
3. **User accounts** in the Dispatcher. For "task for me", the user must have an
   **employee** assigned under Admin → Users (`employee_role`); otherwise
   `email` responds with 400 and the task has to go to the Inbox.
4. **Declare your own domains** — via the employees' email addresses or the
   "Own domains" field in the admin area. Without them, forwarded emails cannot be
   distinguished from customer emails.

---

## Authentication

Deliberately **no session cookie**: the task pane runs as an embedded frame in
Outlook, where cookies with `SameSite=Lax` are not sent. Instead, the add-in exchanges
the credentials **once** for a token and sends it with every subsequent call:

```
Authorization: Bearer <token>
```

Properties of the token:

- tied to **exactly one user** — this determines the target column for `assign=me`
  and the visibility (teams/locations, foreign entries as on the web)
- **expires after 90 days without use** (401 with `"expired": true`); every use
  extends it
- is **invalidated** on a password change (including your own), a password reset by the
  admin, deletion of the user and revocation in the admin area
- **one device = one token**: if the same `device` signs in again, the new token
  replaces the old one. If the add-in sends a still-stored token as the
  `Authorization` header during login, that token is revoked as well
- the plaintext is delivered **only in the login response**; only a SHA-256 hash is stored

### `POST /api/outlook/login`

```jsonc
{ "username": "rmuenz", "password": "…", "device": "Outlook – Windows" }
```

`device` is freely selectable (max 100 characters) and appears in the device list in the
admin area; if it is missing, `Outlook` is used.

**201** →

```jsonc
{
  "token":           "A6fNu34ocFzQnnUWoGaqQe3pwoX-3TlIXWoII-CCoUU",
  "username":        "rmuenz",
  "employee_role":   "ma01",          // internal key of the board column
  "employee_name":   "René Münz",     // display name for the "Create task for me" button
  "has_employee":    true,            // false ⇒ grey out "Create task for me"
  "version":         "2.135",
  "token_idle_days": 90
}
```

Login uses the same protection as the web sign-in: **5 failed attempts** per
(user, client IP) lock that pair for **5 minutes**, and **20 failed attempts** from one
IP across any usernames lock the IP (429). The client IP comes from
`X-Forwarded-For`, but only if the request comes from an internal proxy (Caddy,
cloudflared) — otherwise the lockout could be bypassed with a forged header
or redirected onto other people's accounts. Every attempt ends up in the login history (Admin →
Users), recognizable by the user agent `Outlook-Add-in (<device>)`.

### `GET /api/outlook/me`

**200** → the same identity fields as above (without `token`), plus:

```jsonc
{ "enabled": true, "token_expires_at": "2026-12-29T10:12:00",
  "features": ["lookup", "attach", "task_url", "order_import"] }
```

`features` lists what the server can do — an add-in can use it to fall back gracefully
against older servers instead of running into a 404. `order_import` is only listed if the signed-in
user may use “Import order” (admin, planner or project owner).

### `POST /api/outlook/logout`

Revokes the token that was sent. **200** → `{"ok": true}`.

---

## Email fields (shared by `lookup` and `email`)

| Field | Required | Type | Description |
|---|---|---|---|
| `message_id` | **yes** (`email`) | String | Internet message ID of the email (`item.internetMessageId`). Duplicate key. Max. 512 characters. |
| `conversation_id` | no | String | Conversation ID (`item.conversationId`). Finds follow-up emails of the same case. |
| `subject` | no | String | Subject → task title. Empty ⇒ `(ohne Betreff)` (the server writes this German placeholder as the task title). |
| `body_text` | no | String | **Plain text** of the email → description or comment. |
| `from_addr` | no | String | Sender address. |
| `from_name` | no | String | Display name of the sender. |
| `to` | no | List | Recipients — strings or objects `{"name": "…", "address": "…"}` (the alias `email` instead of `address` is accepted). Max. 20 in the header block, further ones as "(+N more)". |
| `cc` | no | List | like `to`. |
| `received_at` | no | String | Time received as an ISO timestamp, preferably with a time offset. Written into the header block as `DD.MM.YYYY HH:MM` in local time; unreadable values are left as they are. |
| `client_version` | no | String | Version of the add-in (informational only). |

Type check: the text fields must be strings, `to`/`cc` lists of strings or
objects — otherwise **400**. Unknown additional fields are ignored.

### Field lengths (server-side truncation)

| Field | Max. length |
|---|---|
| `subject` | 300 |
| `body_text` (including header block) | 20000 — truncated with the note "[… gekürzt — vollständiger Text in Outlook]" (written by the server in German) |
| `from_addr`, `from_name`, `received_at` | 200 each |
| Recipient line (To/Cc) | 400 each |
| `message_id`, `conversation_id` | 512 each |

---

## `POST /api/outlook/lookup` — what does the Dispatcher already know?

Read-only, writes nothing. The add-in calls this endpoint when an email is opened.

**200** →

```jsonc
{
  "existing": {                       // exactly this email has already been taken over — otherwise null
    "task_id":   "997fd57e-…",
    "ticket_id": "SV-1042",
    "visible":   true,
    "title":     "Rechnungslauf bricht ab",
    "customer":  "Acme AG",
    "status":    "In Bearbeitung",
    "role":      "ma01",
    "role_name": "René Münz",
    "archived":  false,
    "task_url":  "https://dispatcher.example.com/?task=997fd57e-…",
    "kind":      "task"               // task = as a task, comment = attached as a comment
  },
  "related": {                        // task the email probably belongs to — otherwise null
    "…": "same fields as existing",
    "reason": "ticket"                // ticket = ticket number in subject/text, conversation = thread
  },
  "customer": {                       // customer that would be recognized on creation (without AI)
    "name": "Acme AG", "method": "domain", "source": "from", "domain": "acme-intern.de"
  }
}
```

**Visibility:** if a task that was found lies outside the signed-in user's visibility,
only `ticket_id` and `"visible": false` are returned (`task_id` empty) — the user learns
*that* the task exists, but not what is in it.

**Ticket number:** the search looks first in the subject, then in the first 4000 characters
of the text (quoted threads often contain foreign numbers). Recognized are the canonical
format `#ID.000.000.000#`, labeled numbers ("Ticket 4711") and — if the internal
number range with a prefix is active — numbers from that range (`SV-1042`). Subtasks do not count.

---

## `POST /api/outlook/email` — create or attach

In addition to the email fields:

| Field | Type | Description |
|---|---|---|
| `assign` | String | `me` = column of the signed-in employee, `inbox` = Inbox. Default `inbox`. |
| `attach_to` | String | Task ID. **If set ⇒ the email is attached to that task as a comment**, `assign` is ignored. |

Without `attach_to`, the endpoint behaves as in v2.109 (older add-ins remain
compatible).

### New task — what is created on the board

- **Title** = subject, **cleaned** of reply/forward prefixes (`AW:`, `WG:`,
  `RE:`, `FW:`, `Fwd:`, `TR:`, `SV:`, `VS:` …, also repeated) and markers such as
  `[EXTERN]`/`[EXTERNAL]`.
- **Description** = header block + plain text + contact line:

  ```
  [E-Mail aus Outlook]
  Von: Martin Müller <m.mueller@acme-intern.de>
  An: Support <support@meinefirma.de>
  Datum: 11.08.2026 09:14

  Guten Tag,
  seit heute bricht der Rechnungslauf ab.

  Ansprechpartner: Martin Müller <m.mueller@acme-intern.de>
  ```

- **Status** `Neu`, **priority** `Mittel`, **origin** `created_via = outlook`,
  `created_by` = username.
- **Ticket number** only if the internal number range is active (Admin → System).
- **Activity log**: "Task created (Outlook: <sender>)", with `assign=me`
  "Assigned to → <employee>", with a recognized customer "Customer from <method> → <customer>".
- **No** title spell-check — subject lines are third-party text (same line as the
  ERP and HubSpot integrations).
- If "Classify with AI immediately" is on, classification runs **after** the
  AI fallback of the customer detection — so it already sees the customer.

### Attaching to an existing task (`attach_to`)

- Comment with the header block `[E-Mail aus Outlook angehängt]`, subject, From/To/Cc/Date and
  plain text; author = signed-in user. Activity "Email attached (Outlook: …)".
- A **completed** task goes back to `In Bearbeitung`, an **archived** one back
  onto the board — both are logged. A new email means: the customer has
  gotten in touch again. **Exception:** for an account with *Read only*, status and archive
  stay unchanged (`reopened`/`unarchived` = `false`).
- The email is stored with `kind = comment` as its origin; attaching the same email
  a second time returns a duplicate.
- Task does not exist or is not visible → **404**.

### Customer detection

**Which address counts:**

1. the **sender**, if external;
2. for an internal sender (forward), the **original sender** from the first
   "Von:/From:" header in the text with an external address;
3. otherwise the first external address in **To/Cc** (the email was sent by the user).

Internal are the domains of the employee addresses and the "Own domains" list.

**Stages** (the first one with a match wins):

| `match_method` | Method |
|---|---|
| `ticket` | The email belongs to an existing task → its customer |
| `domain` | Maintained domain on the customer (master data → Customers), subdomains match too |
| `number` | Labeled customer number in the subject/text ("Kd.-Nr. 10042", "Kundennummer: …") |
| `text` | Customer name appears in subject, sender name or text — only with exactly one match. For names of at least two words the legal form (GmbH, AG …) may be missing; a different legal form does not count |
| `heuristic` | Name similarity between domain and customer name, only with an unambiguous match |
| `ai` | AI fallback in the background (response comes first; `customer_pending: true`) |
| `none` | no match — assignment on the board |

The domain stages (`domain`, `heuristic`, `ai`) do not apply to **blocked** domains
(freemail providers, suppliers, partners), **own** domains and **ambiguous** domains.
`number` and `text` still apply — so even Gmail customers get a customer assigned if
their customer number or company name appears in the email. The AI stage does not ask if,
with more than 60 customers, not a single candidate matches the domain (an alphabetical
random list would be worse than no answer). An AI error is noted on the task as the activity
"AI customer assignment failed".

### Domain learning

If someone sets the customer of an Outlook task by hand on the board, the Dispatcher learns the
domain of the **relevant** address (see above) — with safeguards:

- **Never** for blocked, own or ambiguous domains.
- The **first** assignment only pre-notes it (activity "… pre-noted"). It is **learned** only
  when a **second task** with the same domain is assigned to the same customer.
- If the domain belongs to a **third** customer, it stays there.
- If corrections within **90 days** point to **different** customers (from
  different tasks), the domain is blocked as **ambiguous** and removed from the previous
  customer — instead of jumping back and forth between customers (IT service provider, corporate group).
- Every step — pre-noted, learned, reassigned, removed, ambiguous, maintained
  by hand — appears in the customer's **domain history** (master data → Customers → "Domain history",
  `GET /api/customers/<id>/domain-events`).

### Duplicates

`message_id` is the key; checking and creating are atomic (even two
simultaneous clicks or two colleagues with the same email in CC result in exactly one
task). If the same email has already been taken over, the server responds with **200** and
`"duplicate": true` along with the existing task — filtered by visibility as with
`lookup`.

### Response

**201** (newly created):

```jsonc
{
  "duplicate":        false,
  "attached":         false,
  "task_id":          "997fd57e-618a-47a4-951c-aeb323650328",
  "ticket_id":        "",
  "title":            "Rechnungslauf bricht ab",
  "customer":         "Acme AG",           // empty = not (yet) recognized
  "customer_matched": true,
  "customer_pending": false,               // true = AI fallback still running
  "match_method":     "domain",
  "match_source":     "from",              // from | forwarded | recipient
  "role":             "ma01",
  "role_name":        "René Münz",
  "task_url":         "https://dispatcher.example.com/?task=997fd57e-…",
  "related":          null                 // as with lookup, if the email matches a task
}
```

**201** (attached, `attach_to`): `{"duplicate": false, "attached": true, "reopened":
true|false, "unarchived": true|false, …}` + the task fields as with `lookup`.

**200** (duplicate): `{"duplicate": true, "attached": <was a comment>, …}` + the
task fields as with `lookup`, plus `customer_matched`/`match_method`.

`task_url` is empty as long as no public address has been saved. The link opens
the task dialog on the board; without a sign-in it leads there via the sign-in page.

### Error responses

| Status | Body | Cause |
|---|---|---|
| 400 | `{"error":"Ungültiges oder fehlendes JSON"}` | Body is not a JSON object |
| 400 | `{"error":"<feld> muss ein Text sein"}` | Type error in a text field |
| 400 | `{"error":"<feld> muss eine Liste von Adressen sein"}` | `to`/`cc` not a list |
| 400 | `{"error":"attach_to muss eine Aufgaben-ID sein"}` | Type error |
| 400 | `{"error":"message_id fehlt"}` | Required field empty (`email`) |
| 400 | `{"error":"assign muss 'me' oder 'inbox' sein"}` | invalid value |
| 400 | `{"error":"Deinem Benutzer ist kein Mitarbeiter zugeordnet — …"}` | `assign=me` without `employee_role` |
| 400 | `{"error":"Der zugeordnete Mitarbeiter '…' existiert nicht mehr — …"}` | `employee_role` points to nothing |
| 401 | `{"error":"Nicht angemeldet — bitte im Add-in neu anmelden"}` | Token missing, invalid or revoked |
| 401 | `{"error":"Anmeldung abgelaufen — bitte im Add-in neu anmelden","expired":true}` | unused for 90 days |
| 401 | `{"error":"Benutzername oder Passwort falsch"}` | `login` only |
| 403 | `{"error":"Die Outlook-Schnittstelle ist deaktiviert …"}` | Switch in the admin area is off |
| 403 | `{"error":"Bitte zuerst im Browser anmelden und das Passwort ändern."}` | pending forced password change (`login` only) |
| 403 | `{"error":"Ihr Konto hat nur Leserechte","code":"read_only"}` | User with the *read only* flag (Admin → Users) creates a new task (`email` without `attach_to`; attaching remains allowed, since v2.162) |
| 404 | `{"error":"Aufgabe nicht gefunden"}` | `attach_to` unknown or not visible |
| 409 | `{"error":"Die E-Mail wird gerade schon übernommen"}` | rare race condition, retry |
| 413 | `{"error":"Die E-Mail ist zu groß (max. 2 MB)"}` | Request over 2 MB |
| 429 | `{"error":"Zu viele Fehlversuche — bitte N Sekunden warten"}` | Login lockout |

---

## `POST /api/outlook/order-import` — import order

Puts an email **with its attachments** into the user's open “Import order” draft. Further calls collect in
the same draft until it is analyzed or discarded in the browser (for at most 24 hours, then a new one
starts). No task is created; checking and confirming happens in the browser.

Body: the [email fields](#email-fields-shared-by-lookup-and-email) (none of them required), plus:

| Field | Type | Description |
|---|---|---|
| `attachments` | List | `{"name": "Angebot.pdf", "content_base64": "…"}`, at most 50. The type is detected from the content. |

Limits: 20 MB per file, 60 MB per draft. Sending the same file again does not store it twice.

```jsonc
{ "import_id": "…",
  "files": [ { "name": "Auftrag.eml", "size": 4096, "error": "" },
             { "name": "Scan.pdf", "size": 81234, "error": "no_text" } ],
  "problems": [ "Film.mp4: zu groß (höchstens 20 MB je Datei)." ],
  "url": "https://board.example.com/?order=…" }
```

`error` per file: `encrypted`, `no_text`, `unsupported`, `old_office`, `damaged`, `too_large`, `limit` or empty.
`url` opens the draft in the browser (empty as long as no public address is configured).
**403** without the permission, **400** for invalid Base64, **413** above the limit.

---

## Delivery of the add-in

The Dispatcher serves the task pane itself:

```
https://<host>/outlook-addin/taskpane.html
```

This way the add-in and API run on the **same origin** — no CORS. Since add-in v1.3.0 there
is therefore also no server field in the sign-in form any more: the server is always the
own origin. For this path, the server replaces the otherwise global
`X-Frame-Options: DENY` with `Content-Security-Policy: frame-ancestors` listing the
Microsoft hosts; without that, Outlook could not embed the task pane.

The files are in the `outlook-addin/` directory of the Dispatcher repo and come from
the standalone add-in repo (`tools/addin-holen.sh`).

### Supported Outlook variants

The installation file is an **XML manifest** ("add-in only manifest"). One file covers
**Outlook for Mac**, **Outlook on the web**, the **new Outlook for Windows** and **classic
Outlook for Windows** (Microsoft 365 subscription or perpetual version from 2021; Mailbox 1.8
is required). Mailbox: Microsoft 365 or Outlook.com. **Not** supported: perpetual versions
2016/2019, Exchange on-premises and the mobile apps (no mobile form factor in the manifest).

The unified manifest (JSON/ZIP) is deliberately no longer used: it runs neither in Outlook for
Mac nor with personal Microsoft accounts.

### Installation file — one XML file per installation

Microsoft requires an **absolute HTTPS address** for the task pane in the manifest. Every
installation has a different address, so there is one file per installation — generated in the
admin area:

1. Admin area → Integrations → **4 · Outlook add-in**
2. Enter the **public address** (empty ⇒ suggestion from the address bar, provided it is https)
3. **Download installation file (XML)** — also saves the address
4. For everyone: upload it in the **Microsoft 365 admin center → Settings → Integrated apps**
   and assign it to users/groups (up to 72 h). For individuals: add it yourself via
   `https://aka.ms/olksideload` ("Add from File")

Outlook loads the interface, texts and icons from the Dispatcher at runtime — **updates to the
task pane therefore arrive without redistribution**.

> As of December 2026: the manifest passes Microsoft's validation service. Deployment of the
> XML file through the admin center has not yet been tried in a real company environment.

**Package version:** build version of the add-in + revision of this installation, three-part as
required by the manifest schema: build `1.3.0` with revision 2 → `1.3.2`, build `1.3.1` with
revision 2 → `1.3.102`. The revision (`outlook_manifest_rev`) **increases automatically on
every address change** — the new file is thereby accepted as an update in the admin center.
If the placeholder `dispatcher.example.com` remains at an unknown place in the template,
the download aborts with a message instead of delivering a broken file.

`GET /outlook-addin/manifest.xml` delivers the same customized version; without a saved
address it returns **404**.

Admin endpoints (session auth, **admin-only**):

| Endpoint | Purpose |
|---|---|
| `GET\|PUT /api/admin/outlook-settings` | Switch, address, domain lists; GET additionally `addin_available`, `addin_version`, `manifest_version`, `employee_domains` |
| `GET /api/admin/outlook-addin-package` | XML manifest (400 without address, 404 without build) |
| `GET /api/admin/outlook-stats` | Takeovers of the last 30 days by kind (`kinds`) and assignment method (`methods`) |
| `GET /api/admin/client-tokens` | Device list including `expires_at` |
| `DELETE /api/admin/client-tokens/<id>` | revoke one device |
| `DELETE /api/admin/client-tokens/user/<user_id>` | revoke all devices of a user |

---

## curl examples

```bash
BASE=https://dispatcher.example.com

# 1 · Sign in
TOKEN=$(curl -s -X POST $BASE/api/outlook/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"rmuenz","password":"…","device":"Testgerät"}' | jq -r .token)

# 2 · What does the Dispatcher know about the email?
curl -s -X POST $BASE/api/outlook/lookup \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<def@acme-intern.de>","conversation_id":"AAQk…",
       "subject":"AW: Rechnungslauf bricht ab #ID.000.004.711#","from_addr":"m.mueller@acme-intern.de"}'

# 3a · New task (for me)
curl -s -X POST $BASE/api/outlook/email \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<abc@acme-intern.de>","conversation_id":"AAQk…",
       "subject":"Rechnungslauf bricht ab","body_text":"Guten Tag, …",
       "from_addr":"m.mueller@acme-intern.de","from_name":"Martin Müller","assign":"me"}'

# 3b · Attach to the task that was found
curl -s -X POST $BASE/api/outlook/email \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<def@acme-intern.de>","subject":"AW: Rechnungslauf bricht ab",
       "body_text":"Danke, läuft wieder.","from_addr":"m.mueller@acme-intern.de",
       "attach_to":"997fd57e-618a-47a4-951c-aeb323650328"}'

# 4 · Sign out
curl -s -X POST $BASE/api/outlook/logout -H "Authorization: Bearer $TOKEN"
```

---

## Deliberately not implemented

- **Attachments on individual tasks** (`email`) — attachments only exist via `order-import`, stored with the project.
- **Replying from the board** or jumping back to the original email.
- **Customer selection in the task pane** — corrections happen on the board.
- **Retroactive learning** of domains from old emails.
- **Sign-in via Microsoft (SSO/Entra)** — sign-in uses the
  Dispatcher credentials.
- **Deactivating an account** without deleting it — when someone leaves, delete the user or revoke
  all devices.

---

## Change log

### v2.239 (January 2027) — XML instead of ZIP

| Change | Effect |
|---|---|
| **`GET /api/admin/outlook-addin-package`** delivers an **XML manifest** instead of the ZIP. | Also runs in Outlook for Mac, with Outlook.com accounts and perpetual versions from 2021. |
| **New add-in ID.** | A separate add-in to Outlook: remove the old ZIP package; users sign in once more. |
| **`GET /outlook-addin/manifest.xml`** replaces `manifest.json` (now 404). | Same rules: 404 without a saved address. |
| **Method `text`** also detects the customer name without its legal form. | More matches, especially for emails from freemail providers and from your own company. |

### v2.221 (December 2026) — read only

| Change | Effect |
|---|---|
| **Attaching with *Read only*** no longer reopens completed and archived tasks. | `reopened` and `unarchived` are then `false`; the comment is still created. |

### v2.186 (December 2026) — import order

| Change | Effect |
|---|---|
| **New endpoint `POST /api/outlook/order-import`** — email with attachments for “Import order”. | Additive. The 2 MB size limit still applies to `lookup` and `email`. |
| **`features` in `/me`** contains `order_import` if the user has the permission. | Additive. |

### v2.135 (October 2026) — case instead of single email, safe customer detection

| Change | Impact |
|---|---|
| **New `POST /api/outlook/lookup`** — existing task, probably related task (ticket number/thread), recognized customer. | Additive. The add-in v1.3.0 uses it to show the status when an email is opened. |
| **New `attach_to`** in `POST /email` — attach the email as a comment, reopen a completed/archived task. | Additive; unchanged without the field. |
| **New `conversation_id`, `client_version`** as email fields; **`task_url`**, `attached`, `customer_pending`, `match_source`, `related`, `visible` in the responses. | Additive. |
| **Duplicate response filtered by visibility** — outside the user's own view only the ticket number. | Behavior change for users with restricted visibility. |
| **Check + create atomic** — no duplicate task/no 500 any more on simultaneous clicks. | Bug fix. |
| **Type check (400) and size limit 2 MB (413).** | Stricter: a `to` as a string used to be no error. |
| **Title cleaned** (`AW:/WG:/[EXTERN]` …), date in local time, truncation notice, "Assigned to" activity. | Visible on the board. |
| **Customer detection**: original sender for forwards, recipient for sent emails, customer number + customer name in the text, ticket reference; new methods `ticket`, `number`, `text`. | More matches. |
| **New settings** `outlook_internal_domains`, `outlook_ambiguous_domains`; block list extended with freemail providers and vendors/partners — added once on existing installations. A block list that has been emptied now stays empty. | Please check "Own domains". |
| **Domain learning safeguarded**: two-match rule, blocking of ambiguous domains, log (`domain_events`, domain history in the customer master data). | A single correction no longer changes master data. |
| **Token**: expiry after 90 days without use, revocation on your own password change and on signing in again with an old token; `token_expires_at`, `features` in `/me`. | Users sign in again after a long break. |
| **Login lockout on the real client IP** + IP-wide limit (20); runtime for unknown users equalized. | Outsiders can no longer lock out an account. Also applies to the web sign-in. |
| **Package version with revision** — increases automatically on an address change. | The admin center accepts the new package as an update. |
| Error text "Ihrem Benutzer …" → "Deinem Benutzer …". | The add-in translation knows both versions. |

### v2.109 (August 2026) — installation package from the admin area

| Change | Impact |
|---|---|
| **New setting `outlook_public_url`** (Admin → Integrations) — the public address of this installation. | Required for package and manifest. Cannot be derived: behind Caddy without `ProxyFix`, `request.host_url` points to the internal address. |
| **New endpoint `GET /api/admin/outlook-addin-package`** — ZIP with the manifest customized for this installation. | The way to get the installation package. |
| **`GET /outlook-addin/manifest.json`** now delivers the customized version instead of the template — 404 without a saved address. | Prevents the manifest from being delivered with `dispatcher.example.com`. |
| Add-in build (v1.2.0) is located in `outlook-addin/`, obtained via `tools/addin-holen.sh`. | The task pane is now really there — before, a placeholder was located there. |

### v2.107 (August 2026) — first version

| Change | Impact |
|---|---|
| New endpoints `POST /api/outlook/login\|email\|logout`, `GET /api/outlook/me` | New — does not affect the ERP integration (`API_INGEST.en.md`). |
| New customer column `email_domains` (master data → Customers) | Additive; `POST\|PUT /api/customers` accepts the field optionally. If it is missing from the body, the maintained domains remain unchanged. |
| New origin value `created_via = "outlook"` | Appears in Admin → Reports. `created_via` was never part of the push API anyway. |
