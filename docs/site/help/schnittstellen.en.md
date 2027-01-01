# Interfaces & data import

Ways for tasks to enter the app from outside — and how status/times flow back. Setup happens under **Admin → Integrations**; the full technical reference is in the admin tab **API Docs** (`API_INGEST.md`).

**Contents**
1. [ERP / ticket system ("ingest")](#1-erp--ticket-system-ingest)
2. [HubSpot (pull)](#2-hubspot-pull)
3. [Manual import (Excel / CSV)](#3-manual-import-excel--csv)
4. [Internal number range](#4-internal-number-range)
5. [Time tracking export for third-party systems](#5-time-tracking-export-for-third-party-systems)
6. [Outlook add-in (e-mail → task)](#6-outlook-add-in-e-mail--task)

---

<!-- help: integ.ingest -->
## 1. ERP / ticket system ("ingest")

A third-party system (e.g. an ERP or CRM) actively sends tickets to the app ("push").

![Screenshot: Admin — Integrations, API area](screenshots/admin-schnittstellen-api.en.png)

**Setup:**
1. Under **Integrations → 1 · API**, enable the desired **interface switches** (creation / updates / status return; closing behaviour).
2. Create an **API key** (**Create new key** → name → **Create key**). The token is shown **only once** — copy it immediately and store it in the third-party system.

**Sending:** the third-party system calls `POST /api/ingest/tickets` with header `X-API-Key: <token>`. Body: a single ticket object or `{"tickets":[…]}` (max. 100).

**Key fields** (excerpt — full list in `API_INGEST.en.md`):

| Field | Meaning |
|---|---|
| `ticket_id` | **Required.** Normalized to `#ID.000.000.000#`; duplicates are skipped. |
| `title` | **Required.** Task title. |
| `description`, `customer`, `project`, `priority`, `due_date`, `contact` | optional fields. |
| `customer_number` | Mapping onto the customer number; takes precedence over the name match. Unknown numbers create the customer automatically. |
| `erp_username` | Lands the ticket directly in this employee's column (matched against *CRM/ERP username*), otherwise in the **Inbox**. |
| `task_type`, `estimated_hours`, `next_step` | Planning fields — only on creation; the AI does not overwrite supplied values. |

**Behaviour:**
- **Dedupe/upsert:** same ticket number = no duplicate. With `mode=upsert` the third-party system updates known tickets (only with the *Updates* switch on).
- **Auto-classification:** optionally, new tickets are classified by AI after receipt (*Automatically classify tickets*, Admin → AI Settings).
- **Status return:** `GET /api/ingest/status` gives the third-party system the current board status per ticket (only with the *Status return* switch on).

**Customer master data & contacts (since v2.142):** via `POST /api/ingest/customers` (customer with address and `addresses`) and `POST /api/ingest/contacts` (contacts) the third-party system can also deliver master data — customers first, then contacts. Entries with an `external_id` are led by the source system and overwritten on every sync; manually maintained entries, notes, colour and mail domains are left untouched. Nothing is ever deleted through the interface. Requires the *Creation* switch; details in `API_INGEST.md`.

---

<!-- help: integ.hubspot -->
## 2. HubSpot (pull)

The app fetches tickets from HubSpot itself ("pull") — **without** a marketplace plugin, via a **private app**.

![Screenshot: Admin — Integrations, HubSpot](screenshots/admin-schnittstellen-hubspot.en.png)

**Setup:**
1. In HubSpot create a **private app** with the scopes `crm.objects.tickets.read`, `crm.objects.companies.read`, `crm.objects.owners.read`, `crm.objects.contacts.read`.
2. Enter the token (`pat-…`) under **Integrations → 2 · HubSpot**, choose an interval (min. 60 s), set *Automatic synchronisation active* and **Save**.
3. **Test connection** and **Sync now** once.

**Mapping:** subject → title, content → description, HubSpot priority → Low/Medium/High/Critical, linked company → customer, **owner email** → employee column (matched via email or *CRM/ERP username*; otherwise inbox). The first run imports only the last 24 hours.

### HubSpot: pulling changes to tickets

**Pulling changes (since v2.147, optional):** With the switch *Also pull changes to tickets already imported* the app also fetches changes to tickets that already exist here. Authority is split: **HubSpot leads** title, description, priority, company → customer and the closed status (depending on the *Closed in the source system* setting only flagged, or the task set to done). **The board leads** column, board status, next step, due date, effort and everything else — even a HubSpot owner change moves nothing. A board edit to a HubSpot-led field (e.g. the title) is therefore overwritten the next time HubSpot updates that ticket. Tickets that do not exist here are never created retroactively. Switching it on starts from now — nothing is overwritten retroactively. Every change appears in the task's activity log ("Update from source system: …").

### HubSpot: syncing companies and contacts

**Company/contact sync (since v2.153, own switch *Sync companies & contacts*):** independent of the ticket sync, the app fetches HubSpot **companies** and their linked **contacts** and maintains real customer/contact master data from them — under the same **field-ownership principle** as the ERP customer master-data push (section 1 "ERP / ticket system" → "Customer master data & contacts" above): companies/contacts with a HubSpot reference are updated on every sync, manually maintained entries are left untouched, **nothing is ever deleted**. Company fields (name, address, phone, website) → customer; contact fields (name, job title, email, phone) → contact, linked via its company. The first run deliberately fetches the **entire** company list (not just 24 hours) — a master-data sync should be complete. Own watermark: unlike the ticket update sync, it is **not cleared on switching off** — turning it back on continues the sync instead of starting over (pure master-data reads are never destructive). Can run together with or independently of the ticket sync.

See also **Customer master data source** (Admin → Integrations → "0 · Customer master data source", [Admin handbook](admin-handbuch.en.md#9-integrations)): sets whether ERP or HubSpot is authoritative for customer numbers/external references, and locks the corresponding field against manual entry in the master-data dialog.

---

<!-- help: integ.import -->
## 3. Manual import (Excel / CSV)

☰ → **Import tasks (Excel/CSV)**. For bulk creation from a file. The target is always the **Inbox** (then optional AI classification). Supports `.xlsx` and CSV (semicolon-separated).

![Screenshot: Import tasks (Excel/CSV)](screenshots/import-assistent.en.png)

The wizard has **three steps**:

1. **Column mapping** — checkbox *First row contains headers*; map each target field (*Case / Title* \*, *Customer*, *Ticket number*, *Project*, *Description*, *Deadline / Date*, *Priority*, *Effort*) to a file column. An auto-mapping guesses matching columns from the headers; a raw preview shows the first rows.
2. **Preview** — validates date, priority, effort and title requirement. Invalid rows are marked red, listed with a reason and skipped on import.
3. **Customer resolution** — for each customer from the file: map to an existing customer or **➕ Create new** (with optional number). Then **Assign customers & import**.

The server checks every row once more like a new task. Rows that do not fit are skipped and named with the reason after the import. At most **2000 rows** per import. New customers are only created by users who may maintain master data; otherwise the customer name is only stored as text on the task.

> A matching **CSV template** is available under Admin → Integrations → 3 · CSV template (the header columns match the auto-mapping).

---

<!-- help: integ.tickets -->
## 4. Internal number range

For operation **without** an external ticket system, the app assigns sequential ticket numbers itself. Setup under **Admin → Projects & tasks**, card "Ticket numbers — internal number range" (prefix, next number, digits). Details in the [Admin manual, tab 12](admin-handbuch.md#ticket-numbers--internal-number-range-card).

Internally created tasks (manual, app, Excel import) get a number; tasks from ERP/HubSpot bring their own and stay untouched.

---

<!-- help: integ.timeexport -->
## 5. Time tracking export for third-party systems

For billing, the app provides the recorded times:

- **In the app:** ☰ → **Time tracking export (Excel)** (administrators only) — period + employee filter, incl. customer/project/from–to/activity text and over-budget reason.
- **For third-party systems:** `GET /api/ingest/time-entries` (with `X-API-Key`) returns the times incl. ticket number/customer/`erp_username`. Subtask time is attributed to the parent ticket. Field docs in `API_INGEST.md`.

---

<!-- help: integ.outlook -->
## 6. Outlook add-in (e-mail → task)

From Outlook an open e-mail becomes a task — or, if it belongs to an existing task (ticket number in the subject, same mail thread), it is **attached there as a comment**. Goal: **one task per case, not per mail.**

- **Sign-in** with the Dispatcher credentials; valid until 90 days without use or the next password change.
- **Customer** from the sender domain — for forwards from the original sender, for sent mails from the recipient — or from customer number/customer name in the text.
- **Permissions:** the visibility rights of the signed-in user apply. An account with *Read only* cannot create a new task but can attach a mail to an existing one; the status of the task then stays unchanged.
- **Domain learning** when the customer is set by hand on the board, safeguarded (second identical assignment, ambiguous domains are blocked, history in the customer master data).
- **Import order:** the interface also accepts e-mails with their attachments for [Import order](user-handbuch.en.md#import-order-turn-e-mails-and-quotation-into-tasks). This needs an add-in version with that button; until then, drag the e-mail file into the dialog.
- Setup, deployment via the Microsoft 365 admin center, operation and troubleshooting: [Admin manual → Outlook add-in](admin-handbuch.md#4--outlook-add-in-e-mail--task); usage: [User manual → Outlook add-in](user-handbuch.md#9-outlook-add-in). Technical reference: `OUTLOOK_API.md`.

---

_Back to the [overview](index.md) · [Admin manual](admin-handbuch.md)_
