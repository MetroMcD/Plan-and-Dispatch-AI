# Glossary

Terms explained briefly. In more detail in the [User manual](user-handbuch.md), [Admin manual](admin-handbuch.md) and [AI features](ki-funktionen.md).

## Board & tasks

- **Board** — the home page: tasks as cards in columns per employee.
- **Role / employee / column** — the same thing: each board column belongs to an employee (a "role"). Created under Admin → Employees.
- **Help assistant** — the round speech-bubble button at the bottom left (account menu → *Help*); answers questions about the current screen from the manual (details: [User manual](user-handbuch.md#help-assistant-round-button-bottom-left)).
- **How it works** — the guide in pictures (account menu → *How it works*): [quick tour](guide.html#rundblick), how a project runs in 14 steps, and setup for admins.
- **Keyboard shortcuts & legend** (formerly *quick help*) — account menu → *Keyboard shortcuts & legend*: shortcuts, card markers and colour logic at a glance; leads on to the help assistant, manual and guide. Account menu → *Help* opens the help assistant.
- **External copy** — a second storage location (WebDAV, S3 or SFTP) to which every new backup is copied automatically, optionally AES-256 encrypted (see [Admin manual](admin-handbuch.md#2--copy-to-an-external-storage)).
- **Maintenance mode** — brief state during a restore: new requests are turned away, background jobs pause (details: [Admin manual → Backup](admin-handbuch.md#1--backups)).
- **Inbox** — the fixed column for new, not-yet-assigned tasks. Target of the ERP/HubSpot interface and the import.
- **Task** — the unit of work assigned to an employee and completed (number, title, client etc.). A **ticket**, in contrast, is the case in an external system (e.g. ERP, HubSpot) a task can come from.
- **Subtask** — a sub-item with its own owner, status and budget. Appears as its own card ("↳ parent task" reference).
- **Dependency / predecessor / successor** — link between two tasks (finish→start): the successor is ready to start as soon as all predecessors are done. Tasks with open predecessors show the pill "waits for n". The successor is never planned before its predecessor, and on the same day only if both fit into the working day.
- **Visibility level** — what a user sees on the board: own tasks only, own team, own team + selected teams, or everyone. Set on the team, can be overridden per user.
- **Assignment rights** — what a member may do with tasks: take from the inbox, take from colleagues, hand over to colleagues (each within the own team and across teams). Moving between two other people is reserved for planners.
- **Portfolio** — company-wide management view with key figures, critical topics and project traffic lights; own extra right *Portfolio overview*.
- **Participants** — people assigned to a task as chips (master data).
- **Task type** — freely definable category of a task (at most 20 characters), maintained under ☰ → Master data → Task types (see [User manual](user-handbuch.md#task-types-and-participants)).
- **Structured task** — the task text prepared by the AI (or by hand) in the task dialog; it goes into the email draft (see [User manual](user-handbuch.md#new-task-and-ai-buttons)).
- **Archive** — storage for completed tasks: ☰ → Archive archives done tasks older than 4 weeks; they disappear from the board, stay reportable and can be restored (see [User manual](user-handbuch.md#archive)). Only done tasks can be archived; the done tasks of a completed project are archived automatically eight weeks after the project was completed.
- **Multi-select** — tick several cards via their checkbox; the bar at the bottom offers set status, set project, auto-dispatch and delete for all selected (see [Bulk actions](user-handbuch.md#bulk-actions-multi-select)).
- **Column group** — board columns grouped by team or location under a bar that collapses into a narrow tab like grouping in Excel (see [Column groups](user-handbuch.md#column-groups)).
- **Compact view** — ☰ → *Compact view*: denser cards with only ticket number, title, customer and due date; *Normal view* switches back (see [Tools menu](user-handbuch.md#3--tools-and-account)).
- **Command palette** — `Ctrl/Cmd + K` or ☰ → *Search commands*: search field to open views, menu items and tasks from the keyboard (see [Command palette](user-handbuch.md#command-palette)).
- **Profile picture** — your own photo in the user settings; replaces the initials in the account button and is shown to colleagues only once you allow it (see [User settings](user-handbuch.md#user-settings-dialog)).

## Status (tasks)

- **New** — freshly created / not started.
- **In progress** — currently being worked on.
- **Done** — completed (title struck through).
- **On hold** — paused. Does **not** count as active (not in overdue/critical/capacity).

## Priority

**🟢 Low · 🟡 Medium · 🔴 High · 🚨 Critical.** Default for new tasks: *Medium*.

## Dates & reminders

- **Due date / Due by** — the deadline. Overdue deadlines are shown in red.
- **Follow-up** — reminder date to chase up. From that day the task appears in the follow-up bar (🔔).
- **Waiting for feedback** — marker for a task that cannot continue until someone else answers: the client, a colleague or a supplier (red card). Does not count as active.
- **Plan manually (📌)** — auto-dispatch found no free capacity; the task stays in the inbox for manual assignment (blue card).

## Projects & milestones

- **Project** — bundling of tasks under a customer.
- **Milestone** — an interim goal of a project with a date, to which tasks are assigned (name, due date, description, AI keywords).
- **Project template** — sets which milestones a new project starts with: *IT rollout* (twelve phases, PRINCE2-style), *General* (three neutral milestones) or *Empty*. Projects created automatically get the default (Admin → Projects & tasks).
- **AI keywords** — keywords per milestone the AI uses to assign tasks to the right milestone.
- **Requested date / planned target date** — the customer's preferred date and the committed production start of a project. Derived deadlines are based on the planned target date, otherwise on the requested date (details: [user manual](user-handbuch.en.md#target-date-risk-and-progress)).
- **Weeks before target date** — distance of a milestone to the target date; its date is derived from it (0 = target date week, negative = after).
- **Target date risk** — assessment of an open task by its forecast (deadline or last scheduled day): target date, milestone or requested date at risk, not assessable, or on track.
- **Baseline** — frozen state of the first planned target date including the milestone dates; later shifts appear as a **deviation** in working days (*"+15 WD vs. baseline"*). Reset via the target date dialog.
- **Project lead** — the responsible person entered on the project (Master data → Projects); receives budget notices and target date notices at the bell and decides on open overbookings (see [User manual](user-handbuch.md#review-overbookings-project-lead)).
- **Recurring task** — one task with fixed appointments (e.g. a regular meeting) instead of a card per appointment. Its budget follows the number of appointments or is a fixed quota. See [Recurring tasks](user-handbuch.en.md#recurring-tasks-regular-meeting-series).
- **Remaining effort** — hours a task probably still needs: effort − actual, correctable by the assignee; 0 when done. Capacity, workload and day planning use the remaining effort.
- **Forecast** — expected total hours: actual + remaining effort. Project page and portfolio compare it with the budget.
- **Budget clarification** — hours by which a task's forecast exceeds its budget. Settled by transfer, change request or warranty, also combined.
- **Transfer** — budget moves from the undistributed project budget or from the unused budget (budget − forecast) of another task in the same project.
- **Ad-hoc task** — bookable right away without a budget release (e.g. support); tasks from tickets are ad hoc automatically.
- **Progress (actual/plan)** — actual = actual hours ÷ forecast (done tasks count fully), plan = what should be done today according to the day schedule and deadlines.

## Effort, capacity & workload

- **Effort (estimate)** — estimated hours per task, in fixed steps (0.5 h to 80 h). **8 h = 1 person-day.**
- **Weekly hours** — available working hours per week for an employee.
- **Buffer %** — share for administration/other, subtracted before the calculation.
- **Net capacity** — weekly hours − buffer. Basis for workload and auto-dispatch.
- **Working days** — on which weekdays an employee’s weekly hours fall (maintained in Admin → Employees). Nothing maintained means Mon–Fri. They decide which days an absence costs, not how high capacity is overall.
- **Absence** — a period in which an employee is unavailable (holiday, sick, training, other). Lowers net capacity by the affected **working days** — identically everywhere: column header, workload, “My tasks”, briefing, auto-dispatch. Moves **no** due dates.
- **Public holiday** — a whole day off maintained by the admin (Admin → Absence, per location or for all). Lowers capacity like an absence day but is not counted twice inside an absence; tinted and labelled in the calendar.
- **Action list** — list of tasks falling due during an absence, with one decision per task: ignore, move or reassign. Opens after saving an absence when tasks are affected.
- **Team band** — slim row above a calendar week in “My tasks” → Calendar: which colleagues are away on which working day (initials, name and type in the tooltip). Only shown when someone is away that week.
- **Half day** — an absence starting at midday or ending at midday; the affected edge day counts 0.5 instead of 1. A single day is either half or whole.
- **Workload / utilization** — ratio of estimated hours to net capacity. In the **workload view** the cell fills from the bottom up to the utilisation (yellow → green → orange) and red marks only overbooking (above 100 %). The **board column header** shows the same calculation as a figure ("14 / 64 h") with the same rule — being under-booked is not a finding while working.

## Dispatch (distribution)

- **AI suggestion** — the AI suggests employee, priority, effort and more for a task (formerly "dispatch" or "classification").
- **Auto-dispatch** — analyses **all** distributable inbox tasks (sorted by priority and due date, in blocks with progress) and shows the assignment in a confirmation dialog before writing. The older variant without a prompt (max. 8 per run) still serves the app.
- **Skill tags** — comma-separated keywords per employee; pre-filter for the dispatch shortlist.
- **AI guard** — checks every text before an AI call for slipped-in instructions (prompt injection) and blocks it on a hit; set up under Admin → AI Settings (see [Admin manual](admin-handbuch.md#ai-guard--prompt-injection-check-card)).
- **AI agent** — background agent "Inbox distribution": distributes new inbox tasks automatically at an interval, only clear-cut ones that fit completely; set up under Admin → AI Agent (see [AI features](ki-funktionen.md#6-more-ai-helpers), [Admin manual](admin-handbuch.md#8a-ai-agent)).
- **Shortlist** — the top-10 candidates that go into the AI prompt.
- **role_alt (second choice)** — fallback employee if the top choice is at capacity.

## Time tracking & budget

- **Activity type** — e.g. Billable / Warranty / Hotline.
- **Budget** — a task's estimated effort. If it is exceeded (above the threshold), a **reason** is required when booking.
- **Free to allocate** — in the task dialog's budget line: `Budget − time booked directly on the main task − budget allocated to subtasks`. How much budget is neither consumed directly nor reserved by subtasks.
- **Budget check** — check when booking time: if the total time exceeds the budget beyond the tolerance set by the admin, a reason is required (see [Time tracking](user-handbuch.md#6-time-tracking), setting: [Admin manual](admin-handbuch.md#budget-rules-card)).
- **Budget release** — approval of a task's estimated hours by a planner, an admin or the project lead; without it, time tracking may be blocked, depending on the setting (see [Releasing the budget](user-handbuch.en.md#releasing-the-budget)).
- **Project budget** — released hours of a project from which fitting new tasks are released automatically.
- **Import order** — transfers an e-mail thread and a quotation into a project as a checked task list (see [Import order](user-handbuch.en.md#import-order-turn-e-mails-and-quotation-into-tasks)).
- **Change request** — marker for a task that was not part of the original project scope and not priced in (see [Marking a change request](user-handbuch.en.md#marking-a-change-request)).
- **Target / Actual** — Target = estimated effort, Actual = tracked time. The target/actual comparison shows the difference per project/milestone/task.

## Roles & permissions

- **User (login)** — a login account. Not the same as an "employee" (board column).
- **Administrator** — may set things up, create employees, delete tasks, export times.
- **Employee link** — connects a login to a role (basis for "My tasks").
- **Visibility** — which columns and tasks a user sees on the board; governed by the **visibility level** (own tasks only, own team, own team + selected teams, everyone — team default, can be overridden per user). The inbox is always visible; only Portfolio deliberately shows the whole company (see [Admin manual](admin-handbuch.md#team-rights)).
- **Team rights** — setting per team (Admin → Teams & Locations → *Rights…*): visibility level and assignment rights for all users whose employee belongs to the team; can be overridden per user (see [Admin manual](admin-handbuch.md#team-rights)).
- **Planner** — extra right *Planner*: AI/auto-dispatch, planner notices, planning and absences for others, all overbooking approvals; only planners (and admins) may move tasks between two other people (see [Admin manual](admin-handbuch.md#visibility-and-rights)).

## Interfaces

- **Ingest** — the push interface for ERP/ticket systems (e.g. an inventory management system).
- **HubSpot (pull)** — the app fetches tickets from HubSpot itself.
- **Upsert** — creating **or** updating a known ticket.
- **API key** — access key (header `X-API-Key`) for the ERP push interface or for access by AI agents; the admin creates it under Admin → Integrations, and it is shown in plain text only once (see [Admin manual](admin-handbuch.md#1--api--erp--ticket-system-push)).
- **Internal number range** — automatic ticket numbering for operation without an external system.
- **Outlook add-in** — turns an e-mail in Outlook into a task or attaches it to an existing one as a comment.
- **Follow-up mail** — a mail belonging to an existing task (ticket number in the subject or same mail thread); the add-in offers "Attach as comment".
- **Contact** — a person at the customer (Master data → Customers → Addresses & contacts). A record of its own with position, contact details and an optional address; one per customer can be the primary contact; a project and a single task can have their own (order in the email draft: task → project → primary contact).
- **ERP badge** — marker on addresses and contacts that a source system delivers through the interface (external ID).
- **Learning a domain** — the Dispatcher assigns a mail domain to a customer once it has been assigned to that customer by hand twice. Traceable in the customer's **domain history**.
- **Ambiguous domain** — a domain behind which several customers stand (IT service provider, corporate group); neither matched nor learned.
- **Customer master data source** — admin setting for which system (ERP or HubSpot) is authoritative for customer numbers/external references. Locked against manual entry once a system is set; purely internal new records remain possible with a one-time confirmation.

## Notifications & calendar

- **Bell / Notifications** — icon in the header: shows auto-dispatch plans, tasks created in the background via free text, and notifications about tasks assigned to your own role by someone else.
- **Calendar subscription** — a subscription address (iCalendar) for Outlook/Google/Apple Calendar that enters your own tasks with a due date as events; the calendar app fetches it on its own (one-way, no feedback loop).
- **Status mail** — ☰ → *Status mail to staff*: overview of open tasks per employee with a prepared email per person, plus overdue mails (see [Bulk email](user-handbuch.md#bulk-email)).
- **AI weekly briefing** — ☰ → *AI weekly briefing*, on demand or automatically at the start of the day: AI text on the week (overdue, critical, due items, capacity, recommendations), can be narrowed to one person; without AI the raw data appears (see [User manual](user-handbuch.md#ai-weekly-briefing)).
- **Accent color** — admin setting (Appearance) that colors every filled primary button app-wide; separate from the company color of the header bar. The text color is computed automatically for readability in both light and dark mode.

---

_Back to the [overview](index.md)_
