# AI features — how tasks are distributed and where the foundations live

This chapter explains **how** the AI classifies, estimates and distributes tasks to employees — and above all **where** the foundations for it are maintained. Almost everything is adjustable at runtime (no deployment needed).

**Contents**
1. [Turning the AI on or off (provider)](#1-turning-the-ai-on-or-off-provider)
2. [How a task gets distributed (dispatch)](#2-how-a-task-gets-distributed-dispatch)
3. [Where the foundations live — overview](#3-where-the-foundations-live--overview)
4. [Effort estimation](#4-effort-estimation)
5. [Milestone automation](#5-milestone-automation)
6. [More AI helpers](#6-more-ai-helpers)
7. [The four AI triggers compared](#7-the-four-ai-triggers-compared)
8. [Data protection & security](#8-data-protection--security)

---

<!-- help: ai.provider -->
## 1. Turning the AI on or off (provider)

Maintained under **Admin → AI Settings**. Three modes:

- **OpenAI-compatible** — local or cloud servers that speak the OpenAI API (LM Studio, Ollama, vLLM, Azure, OpenAI …).
- **Anthropic (Claude)** — directly against the Anthropic API.
- **Disabled** — a **keyword fallback** runs: simple keyword logic classifies without an external server. The app stays fully usable, just without "real" AI.

If the AI server is ever unreachable, the keyword fallback kicks in automatically (the AI box in the dialog then shows "Fallback active").

---

<!-- help: ai.dispatch -->
## 2. How a task gets distributed (dispatch)

When the AI assigns a task to an employee, several stages run:

1. **Pre-filter by skill tags.** From all employees, the best matches are pre-selected. The match uses the **skill tags** (matches count strongly) and words from the **Profile/skills** free text (count lightly) against the task text. Only the **top 10** go on — this keeps things fast and cheap even with ~30 employees.
2. **The AI prioritizes.** The AI receives this shortlist together with each candidate's workload, team and location and picks a top and a second choice according to the **assignment guideline** (`dispatch_guide`). Priority order: 1. professional fit, 2. lowest workload on a tie, 3. ticket priority, 4. fairness/load balancing, 5. team/location.
3. **Hard capacity check.** Afterwards the app checks free capacity **deadline-aware** (the calculation, not the AI): net capacity = **weekly hours − buffer %**, projected onto the weeks up to the due date (or up to the end of the planning period). A role's load = the sum of estimated hours of its open tasks in the window + the new effort.
   - Top choice full → the **second choice** gets it.
   - Both full → the task stays in the **Inbox** and is marked **📌 Plan manually** (blue card).
   - Employees **without** maintained weekly hours never block (treated as "always free").

> **In short:** skill tags pre-filter, the AI prioritizes, the calculation prevents over-booking.

---

<!-- help: ai.foundations -->
## 3. Where the foundations live — overview

This table answers "Where do I set this?".

| Foundation | Controls … | Maintained under |
|---|---|---|
| **Profile / skills** (free text) | professional fit in dispatch | Admin → Employees |
| **Skill tags** (keywords) | pre-filter of the shortlist | Admin → Employees |
| **Weekly hours** / **Buffer %** | net capacity for workload & capacity check | Admin → Employees |
| **Team / Location** | weighting & visibility | Admin → Employees (created in Teams & Locations) |
| **Planning period** (`dispatch_default_days`) | how far ahead capacity check and column header look; minimum window for tasks with a deadline | Admin → Budget & time |
| **Assignment guideline** (`dispatch_guide`) | how the AI weights employees | Admin → AI Skills |
| **Classification prompt** (`classify_prompt`) | base rules of classification | Admin → AI Skills |
| **Reference table for estimation** (`estimate_guide`) | anchors for effort estimation | Admin → AI Skills |
| **Milestone template** + **AI keywords** | milestone assignment | Admin → Projects & tasks (or per project in Master data) |
| **Task types** | possible types during assignment | Board → Master data → Task types |
| **Intake prompt** (`intake_prompt`) | what is read out of a pasted text | Admin → AI Skills (background prompts) |
| **Switches** (effort estimation, milestone automation, title spell check, staff AI planning, auto-classify, auto-dispatch fields) | what the AI does automatically | Admin → AI Settings |

---

<!-- help: ai.estimate -->
## 4. Effort estimation

When *Effort estimation* is active, the AI estimates the effort during classification — rounded to fixed steps: **0.5 / 1 / 2 / 4 / 8 / 16 / 24 / 40 / 56 / 80 hours** (8 h = 1 person-day).

- The calibration is steered by the **Reference table for estimation** (`estimate_guide`, Admin → AI Skills). Keep adding your own anchor examples there (format "hours — example", one anchor per line).
- A **manually set effort is never overwritten**.
- An empty field means "no estimate" — there is no automatic fallback value.

---

<!-- help: ai.milestone -->
## 5. Milestone automation

When *Milestone automation* is active, the AI assigns new tasks to the matching project milestone in the background — provided the customer + project have milestones.

**To make this always work**, whenever a new project first appears a project master record is created automatically ("materialized") together with the **milestone template** — no matter whether the task originates manually, via import, via ERP or via HubSpot. So the template always comes along. The assignment uses each milestone's name, description and **AI keywords** and is recorded in the activity log as "AI — Milestone → …".

> The switch only controls the **AI assignment**. **Creating** the milestones from the template happens independently.

---

<!-- help: ai.helpers -->
## 6. More AI helpers

| Feature | Switch / prompt | What happens |
|---|---|---|
| **Task from free text** | *Prompt "Task from free text (intake)"* | For a **new** task, **Create task** (or in the background **Create task & close**) reads ticket number, title, customer, project and deadline out of the pasted text and classifies straight on. Ticket number and customer are looked for without the AI first (format detection resp. a literal match in the master data); the customer always comes from the master data and cannot be invented. Only empty fields are filled. |
| **Title spell check** | `title_spellcheck` / *Prompt "AI save"* | Titles of new tasks are corrected in the background for spelling only — no rewording, no additions. Only on an actual change; recorded. |
| **Time tracking text** | *Prompt for time tracking texts* | "🤖 Save with AI text" polishes the activity text in the background. Empty prompt = disabled. |
| **Next-step suggestion** | *Prompt "Next step"* | Suggests the next step (also after "✓ Done"). |
| **Import order** | *Prompt "Import order: quotation"* and *Prompt "Import order: agreements"* | Reads the positions from the quotation and the agreements from the e-mails. The app checks every excerpt, every number of hours and every date against the original text; anything unverified is marked and not preselected. See [User manual → Import order](user-handbuch.en.md#import-order-turn-e-mails-and-quotation-into-tasks). |
| **AI weekly briefing** | *Weekly briefing prompt* | Turns the deterministic weekly data (overdue, critical, capacity …) into a briefing. Falls back to the raw data if the AI fails. On-hold tasks do **not** count as active. |
| **Help assistant** | AI provider (no prompt of its own) | The help assistant (speech-bubble button, bottom left) answers questions about the current screen **only from the manuals** (the best-matching sections go to the AI as context; sources are linked). Without a reachable AI it shows the matching sections as search results. The system prompt is built in and not editable. |
| **"Inbox distribution" agent** | Admin → *AI Agent* | Distributes new inbox tasks automatically at an interval — only clear-cut ones that fit completely; everything else is set to "Plan manually". Details: [Admin manual → AI Agent](admin-handbuch.md#8a-ai-agent). |

---

<!-- help: ai.dispatch.preview -->
## 7. The four AI triggers compared

There are four ways to put the AI to work — they differ in scope and staff assignment:

| Trigger | Where | What it fills | Assigns an employee? |
|---|---|---|---|
| **Create task** | in the task dialog, **new tasks only** | first ticket number, title, customer, project, deadline out of the pasted text — then everything the AI suggestion fills too | yes (like the AI suggestion) — fills empty fields only |
| **Create task & close** | in the task dialog, **new tasks only** | the same as *Create task*, but in the background: the dialog closes at once, the result appears under the bell | yes (like the AI suggestion) — fills empty fields only |
| **AI suggestion & structure** | in the task dialog | role, priority, tags, structured description, possibly milestone/type/step/effort | yes (follows the global switch) — fills empty fields only |
| **↯ Auto-dispatch** | header | analyses **all** tasks in the **Inbox** (priority + due date, in blocks) and has the assignment confirmed before writing; field set steerable via *"Fields filled by auto-dispatch"* | yes, if staff AI planning is on |

Two more paths use the same distribution without a confirmation dialog: **↯ Auto-dispatch** in the multi-selection (only the selected tasks, see [Bulk actions](user-handbuch.md#bulk-actions-multi-select)) and the **"Inbox distribution" agent** (see [More AI helpers](#6-more-ai-helpers)).

**"With / without staff planning":** when *Staff AI planning* (`dispatch_assign_employee`) is active, the auto-dispatch button asks before the run: **With staff planning** (also assigns employees) or **Without — fill only** (tasks stay in the inbox for manual assignment). If the switch is off, the AI assigns no employees anywhere.

**Planning in the background (since 2.128):** After you choose, the dialog closes right away and the AI keeps planning on the server — you can keep working, reload the page or close the tab. The **bell** at the top right shows the progress ("3 of 7 analysed"); once planning is done it shows **"Plan for 7 tasks ready — review & confirm"** and the counter lights up. A click opens the confirmation dialog and the counter goes down. **Close** keeps the result under the bell, **Discard plan** leaves the tasks unassigned in the inbox (fields already filled are kept). Without staff planning the bell just reports "Fields filled for 7 tasks". The checkbox *"Also include tasks marked 'plan manually'"* now sits in the choice dialog. While a plan is running, the auto-dispatch button carries a blue dot and takes you straight to it.

**Confirmation dialog — columns and selection:** Ticket · Task · Customer · Due · Priority · Effort · **Employee** (one selection field per row) · **Capacity** (free hours of the employee in the planning period; red if the suggestion would exceed them; “no capacity data” if no weekly hours are maintained). The AI suggestion is preselected. If the AI returned no result for a row, the row shows the **Retry** button for that one task. If the plan is older than 24 hours, the dialog notes it, because the capacity may have changed in the meantime.

**The two inbox options in the selection field:**
- **Inbox — suggest again** — the task stays unchanged in the inbox and is proposed again by the next auto-dispatch. Preselected when the AI did not propose a clear employee.
- **Inbox — plan manually** — the task stays in the inbox and gets the **📌 Plan manually** marker (blue card); the *Capacity* column then shows *📌 plan manually*. Preselected when the capacity check could place neither the top nor the second choice, or the task was already marked that way.

**After confirming:** **Confirm assignments** writes only rows whose task is still unplanned in the inbox. The app reports *"{n} assigned, {n} marked “plan manually”"*. If a task has changed since planning, it is not overwritten; the message *"{n} rows skipped — they changed in the meantime."* names up to five of them with the reason:

| Reason | Meaning |
|---|---|
| *already assigned to …* | someone has given the task to an employee in the meantime |
| *completed in the meantime* | status is *Done* |
| *archived* | the task was archived |
| *marked “plan manually”* | someone has marked it *Plan manually* in the meantime |
| *no longer exists* | the task was deleted |

If the effort of an assigned task did not fully fit into the planning period, a further message points this out.

---

<!-- help: ai.privacy -->
## 8. Data protection & security

- The AI receives the **ticket data** (title, description, customer) and the employee shortlist with workload. Passwords, time entries etc. do not go into the prompts.
- **Import order** sends the text of the files marked as *Commissioned quotation* or *Agreements* to the AI service, including prices and names. *Store only* does not leave the app.
- Third-party texts (from ERP/HubSpot/import) are **wrapped and limited** before processing, to prevent hidden "instructions" in them from steering the AI (prompt-injection containment). Likewise the AI responses are checked and limited before saving.
- With provider *Disabled*, **no** ticket content leaves the app — only the local keyword logic runs.
- **Call limit:** every AI call costs tokens. Each user may therefore make at most **30 calls per minute** per function — counted separately for *AI suggestion & structure*, *Create task*, *Create task & close*, the next-step suggestion, the AI text correction, the milestone assignment across several tasks and the AI weekly briefing. Beyond that the app briefly rejects further calls with a message asking you to wait a moment. The help assistant has its own limit (10 answers per minute).
- **Help assistant:** only the **question**, if applicable the previous question/answer (follow-up), the identifier of the current screen and the matching **manual excerpts** go to the AI — **no** task, customer or time data. Questions are logged in **this** installation (database, help questions table; at most the last 1000) so the admin can see documentation gaps and answers reported as unclear (Admin → AI Settings, where they can also be cleared). Nothing is sent to the vendor automatically. Only if the admin allows it **and** a user chooses *Report answer as unclear* does that user's own e-mail program open with a blacked-out draft (question, answer, manual sections; names, e-mail addresses, phone and ticket numbers blacked out) — it is only sent when the user sends it, with their sender address.

### AI guard: protection against slipped-in instructions
On top of the wrapping, the **AI guard** checks every text — typed by hand or from ERP, HubSpot, Outlook and Excel import — **before** it goes to the AI. If a text looks like an attempt to give the AI instructions (prompt injection, e.g. “ignore all previous instructions”), the AI does not process it: you see the message *“AI guard: … please rephrase the text”*, and your fields stay unchanged. Ordinary wording such as “please disregard my earlier email” does not raise an alarm. Settings and list of hits: [Admin manual → AI guard](admin-handbuch.md#ai-guard--prompt-injection-check-card).

---

_Next: [Interfaces](schnittstellen.md) · [Admin manual](admin-handbuch.md) · back to the [overview](index.md)_
