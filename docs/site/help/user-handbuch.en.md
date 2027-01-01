# User manual

This guide explains the **board** and all features available to every signed-in user. For setup see the [Admin manual](admin-handbuch.md); for how the AI works see [AI features](ki-funktionen.md).

> The display language can be switched per user (account menu → *User settings*). This help follows the selected language. Terms are explained in the [Glossary](glossar.md).

**Contents**
1. [Sign-in & first start](#1-sign-in--first-start)
2. [Header / toolbar](#2-header--toolbar)
3. [☰ Tools and account](#3--tools-and-account)
4. [The task dialog (every field)](#4-the-task-dialog-every-field)
5. [Task cards: badges & icons](#5-task-cards-badges--icons)
6. [Time tracking](#6-time-tracking)
7. [Other views](#7-other-views)
8. [Maintaining master data](#8-maintaining-master-data)
9. [Outlook add-in](#9-outlook-add-in)

---

<!-- help: board.login -->
## 1. Sign-in & first start

![Screenshot: Login page](screenshots/login.en.png)

During first-time setup you choose the language. It applies to the interface and also to the AI templates (prompts). You also decide whether users may report unclear answers of the help assistant by email (default: no).

- **Sign in:** username + password.
- **Lock after failed attempts:** after **5** failed attempts the combination of username and device (more precisely: its IP address) is locked for **5 minutes**. In addition the app locks the **account itself** after **10** failed attempts for 5 minutes — from whichever device — and an IP address after 20 failed attempts across all usernames. While locked, sign-in reports how many seconds to wait. The counters expire after 5 quiet minutes; a successful sign-in resets them for that account.
- **Forgot your password:** enter your username or email address and click **Forgot your password?** If your account has an email address, you receive a link to set a new password (works once, for one hour, at most 3 per hour). Two factors stay active. If the button is missing or no email arrives, ask an administrator for a new invitation link by email (**Send invitation link**) or for a new start password under Admin → Users. A password you know can be changed yourself under account menu → *User settings* → *Change password*.
- **Invitation link:** if your account arrives by email, the link opens a page where you **Set password**. It works once, for 72 hours; after that you sign in normally.
- **Two factors:** if two-factor sign-in is active, sign-in asks for the **Code from your authenticator app** (no phone: a recovery code). With **Remember this device for 30 days** this browser is not asked again; after 30 days you sign in there afresh.
- **Change password (enforced):** if an administrator set your password, a dialog on first login requires you to choose your own. Only then can you use the board.
- **First-run dialogs:** on the very first start a language dialog (**🌐 Sprache / Language** → *Deutsch* / *English*) and a license notice, which the administrator acknowledges once, may appear. The permission to report unclear answers (see above) can be changed later under Admin → AI Settings.
- **Stay signed in:** the session stays valid for 30 days (cookie) unless you log out.

---

<!-- help: board.header -->
## 2. Header / toolbar

The header holds search, filters and the quick actions. Top left is the **"Plan and Dispatch AI"** logo — it is the home button: clicking the logo always takes you back to the board.

![Screenshot: Header / toolbar](screenshots/board-toolbar.en.png)

| Element | Label | Purpose |
|---|---|---|
| Logo (top left) | Tooltip *Home: back to the board* | Home button: one click takes you back to the board from anywhere — from every view and from the admin area too. |
| Search box | *Search…* | Full-text search over task titles. Active from 3 characters; filters the cards per column. |
| Filter (funnel) | Tooltip *Filters* | Opens the [filter dialog](#filter-dialog): status, team, sort order, project. If a filter differs from the default the icon is highlighted; the tooltip names the active filters. |
| Clear filters | Tooltip *Clear filters* | Resets search, customer search and all filters of the dialog to the default. |
| Customer search | *Search customer…* | Filters the board to one customer. Its own suggestion dropdown (substring, keyboard + Enter). |
| ＋ (round, left of “Board”) | Tooltip *New task* | Creates a new task (empty task dialog). |
| View switcher | active view labelled, others with tooltip | Switches between **Board**, [My tasks](#my-tasks), [Workload](#workload), [Project plan](#project-plan), [Target/actual comparison](#targetactual-comparison) and **Portfolio** (only with the *Portfolio overview* right). The active view is highlighted and labelled. It is also part of the address (e.g. `/#auslastung`): the back button and reloading keep the view, and such links can be shared. |
| Auto-dispatch | Tooltip *Auto-dispatch: distribute inbox* | Prepares tasks from the **Inbox** with AI and, if enabled, assigns them to employees. See [AI features](ki-funktionen.md#2-how-a-task-gets-distributed-dispatch). |
| 🔔 Bell | Tooltip *Notifications* | Collects notices about auto-dispatch plans, tasks created in the background, assignments, budget and target date. Details: [Bell (notifications)](#bell-notifications). |
| ☰ | Tooltip *Tools* | Opens the [tools menu](#3--tools-and-account). |
| Initials or profile picture (round) | Tooltip *Account* | Opens the [account menu](#account-menu): user settings, help (help assistant), keyboard shortcuts & legend, about this app, admin area (admins only), log out. |

<!-- help: board.bell -->
### Bell (notifications)

![Screenshot: Bell with notifications](screenshots/glocke.en.png)

The 🔔 bell in the header (tooltip *Notifications*) collects everything that happened for you in the background:

- **Auto-dispatch plans** are at the top: with progress while the AI works, then as "Plan ready — review & confirm". The counter lights up, a click opens the confirmation dialog, and only opening it resets the counter; the ✕ discards the plan (see [AI features](ki-funktionen.md#2-how-a-task-gets-distributed-dispatch)). If a run aborts, a red **Auto-dispatch aborted** row appears; a click opens the dialog with the note *"The run was aborted (…). Fields already filled are kept."*, the ✕ removes the entry from the list.
- **Tasks created in the background:** the last 20 tasks you had created via **Create task & close** (at most 7 days old, yours only). Each row shows the **task title, customer name and assignee**; one click opens the task for a quick correction. Red rows are failed runs: clicking one brings the original text back into a new task dialog, the ✕ discards the entry.
- **Assignments** (purple icon): someone or an automated run assigned a task to your own role — the bell never notifies you about your own actions.
- **AI agent** (if your admin has set it up): collective notice “N new tickets (AI agent)”; planners also see “N tasks are waiting for manual planning” (a click jumps to the inbox), and errors appear as a red row.
- **Weekly briefing ready:** your [weekly briefing](#ai-weekly-briefing) is done, a click opens it. If automatic briefings stay unopened for four weeks, the bell asks with **Yes** / **No** right on the message whether to switch to manual; this question has no ✕ and stays until you answer or open a briefing.
- **Clarify budget / Review overbooking** (orange, for project leads, planners and admins): open budget decisions, one line per case with hours, customer and project. From the sixth case on, one line sums up the rest. A click opens the *Review and settle budget* dialog at that case. These lines count in the badge **until they are decided** and therefore have no ✕.
- **Budget exceeded** (orange, for project leads): “X exceeded the budget on task Y”; a click shows target, actual, all time entries and the reason given (with “Open task”).
- **New comment:** someone commented on a task assigned to you or created by you (grouped per task, never your own comments).
- **Overbooking reviewed:** the project lead approved your overbooked time, moved it to warranty or split it. A click opens the task.
- **Target date and dependencies:** moves of the planned target date, a project traffic light turning red (see [Baseline and target date notifications](#baseline-and-target-date-notifications)) **Ready to start** when the last predecessor of a task is done, and **New due date** when your task moved back together with its predecessor.

These notices count as read once you open the bell. The badge counts only **finished** runs — while the AI is still working it stays off — and clears when you open it; that marker lives on your account, so it holds on every device.

**Review and settle budget (dialog):** All open cases are on the left, split into [budget clarification](#budget-clarification) and [overbookings](#review-overbookings-project-lead); the selected case is on the right. You decide in the footer; the dialog then shows the next case and closes when nothing is open any more.

<!-- help: board.filter -->
### Filter dialog

![Screenshot: Filter dialog](screenshots/filter-dialog.en.png)

The funnel in the header opens the **Filters** dialog:

| Field | Values | Effect |
|---|---|---|
| *Status* | *All statuses / Open / Done / On hold* | Shows/hides cards by status. **Open** (default) = **New** + **In progress**. |
| *Team* | *All teams* (+ per team) | Hides employee columns that don't belong to the team. Also affects **Workload** and **Bulk email** and is remembered for you. |
| *Sort* | *Manual / Priority / Due date / Customer / Newest first* | Order of the cards. Only with **Manual** can you reorder within a column by dragging (drag & drop). |
| *Project* | *Search project…* | Shows only tasks of this project. |
| *Change requests only* | on / off | Shows only tasks marked as a [change request](#marking-a-change-request). Also applies to the Excel export of the board. |

**Apply** takes over the selection, **Reset** restores the default (Open, all teams, Manual, no project, all tasks). Search and customer search stay directly in the header.

<!-- help: board.notices -->
### Notice bars below the header
- **New here? Quick tour in 3 minutes:** appears only for newly created accounts and opens the guide *How it works*. Once opened or closed with ✕ the line stays away; you still find the guide in the account menu.
- **🔄 Changes from colleagues — refresh board:** appears when someone else changed something (the board checks in the background every minute). Click reloads.
- **📧 {n} overdue tasks:** once a day, if the admin has enabled the reminder (Admin → Projects & tasks, off by default); click drafts status mails in the local mail client. The ✕ dismisses the reminder for today. Without the reminder: ☰ → **Status mail to staff** → **Create overdue mails**.
- **🔔 Follow-up due ({n}):** clickable chips for tasks with a due follow-up; click opens the task.

<!-- help: help.bot -->
### Help assistant (round button, bottom left)
Open the help assistant via the account menu (initials, top right) → **Help**, the round speech-bubble button at the bottom left (board, admin area, online help) or **Help assistant** in [keyboard shortcuts & legend](#keyboard-shortcuts--legend). It knows which screen you are on (open dialog, view or admin tab; the line "Screen: …" shows it) and answers **only from this manual** — including installation/update, the MCP connection and the interface references. If something is not in the manual it says so instead of guessing.

![Screenshot: Help assistant](screenshots/hilfe-assistent.en.png)

- **Opening topics:** the sources are listed below the answer. A click opens the whole section right inside the assistant; **← Back** returns to the answer, **Open in the manual ↗** jumps to the same place in the online help. Links in the section to other chapters can be opened the same way.
- **Manual (online help):** shows each chapter on its own page. The search field at the top (*Search all manuals*, key `/`) searches the text of all manuals; pick a result with `↑` / `↓` and open it with `Enter`. The overview lists every feature. Switching between DE and EN keeps you in the same section, and clicking a screenshot enlarges it. On the left is the table of contents; the chapter you are reading is highlighted. The page takes light/dark mode as well as the company and accent colour from the app.
- **All help topics:** the **Topics** button at the top of the assistant lists every topic, grouped by manual, with a filter field. Questions like "Which help topics are there?" or "topics about absence" also return the matching topics to click.
- **Topic of the screen:** a click on the line "Screen: …" opens the help topic of the screen you are on. Short questions like "What does this do?" also refer to this screen.
- **Search:** the assistant also finds parts of words and compound words and forgives small typos.
- **Help on a dialog:** every dialog has a question-mark icon in its header next to the ✕. It opens the section for exactly that dialog. **`F1`** does the same for the place you are working on — even from inside an input field. **`?`** (outside input fields) opens or closes the assistant.
- **Beside the dialog:** while a dialog is open, the assistant sits on the right at full height and the dialog moves aside — nothing is covered. The arrow icon in the assistant's header (*Larger reading view*) makes it wider, e.g. for tables. The line "Screen: …" follows you when you open a dialog or switch views.
- **Command palette:** `Ctrl/Cmd + K` also finds help topics (group *Help*); `Enter` opens the section in the assistant.
- **Pick up where you left off:** the assistant remembers what you read last (section, *Back*, size) — also after reloading or when switching between the board and the admin area, until you close the browser tab.
- **Topics for administrators** are listed at the end of the topic list under *For administrators* for users without admin rights.

- **Follow-ups:** the last question and answer are sent along, so "and how is that done in the admin area?" works. The history only lives while the page is open.
- **Permissions:** answers about the admin area are marked *admins only*; users without admin rights preferably get answers for their own work.
- **Report as unclear:** if an answer is unclear or wrong, **Report answer as unclear** reports it to the vendor — the button only appears if your admin allowed it. Your e-mail program opens a draft with question, answer and the manual sections used; customer and person names, e-mail addresses, phone and ticket numbers are blacked out. Nothing is sent until you send it yourself; at the top you can add what was unclear. Unanswered and reported questions are also listed for the admin under Admin → AI Settings; they stay in your installation.
- **Limit:** at most **10 AI answers per minute** per user — every question costs AI tokens. Beyond that the assistant shows the matching manual sections without AI plus the link to the online help.
- **Without AI** (disabled or unreachable) it also shows the matching sections.

`Esc` closes the window. Answers match the running version — the help is updated with every release.

---

<!-- help: board.menu -->
## 3. ☰ Tools and account

![Screenshot: Main menu](screenshots/board-menu.en.png)

The **☰ menu** (tooltip *Tools*) holds the board-related functions in four groups. Arrow keys move through the entries, `Esc` closes the menu.

| Group | Menu item | Purpose |
|---|---|---|
| Data | **Import tasks (Excel/CSV)** | Import tasks from Excel/CSV (3-step wizard, see [Import tasks (Excel/CSV)](#import-tasks-excelcsv)). |
| Data | **Board export (Excel)** | Export the current task list to Excel — respects the active filters. All Excel exports print A4 landscape, one page wide, with the company logo or company name in the header and page numbers in the footer. |
| Data | **Time tracking export (Excel)** | All time entries as Excel. *(Visible to administrators only.)* |
| Communication | **Status mail to staff** | Bulk email overview of open tasks per employee (see [Bulk email](#bulk-email)). |
| Communication | **AI weekly briefing** | Generates an AI briefing about the week (see [Weekly briefing](#ai-weekly-briefing)). |
| Manage | **Archive** | Archive / search / restore completed tasks (see [Archive](#archive)). |
| Manage | **Master data** | Customers, task types, participants, projects + milestones (see [chapter 8](#8-maintaining-master-data)). |
| Manage | **Report absence** | Record holiday, sickness, training — for yourself, as admin for anyone (see [Report absence](#report-absence)). |
| Display | **Compact view / Normal view** | Toggles denser cards (only ticket number, title, customer, due date) — handy with many columns. The menu label changes accordingly. |
| Display | **Group columns** | Arranges the columns **by team**, **by location** or not at all; the current choice is marked (see [Column groups](#column-groups)). Team and location are only shown if there are several of them. |
| Display | **Reset column layout** | Resets column widths and order (with and without grouping) to default and expands all groups. |
| Display | **Refresh board** | Reloads the board. |
| | **Search commands** | Opens the [command palette](#command-palette) (`Ctrl/Cmd + K`). |

### Account menu

![Screenshot: Account menu](screenshots/konto-menu.en.png)

The round button with your **initials** at the top right (tooltip *Account*) shows who is signed in and holds everything personal:

| Menu item | Purpose |
|---|---|
| **User settings** | Profile (picture), skills, language & appearance, calendar subscription, password (see [User settings dialog](#user-settings-dialog)). |
| **Help** | Opens the [help assistant](#help-assistant-round-button-bottom-left) — questions about the current screen, answered from this manual; it also lists every help topic and links to the manual. |
| **How it works** | Opens the guide in pictures in a new tab: a [quick tour](guide.html#rundblick) in three minutes, [how a project runs](guide.html#prozess) in 14 steps and a section for admins. |
| **Keyboard shortcuts & legend** | Opens [keyboard shortcuts & legend](#keyboard-shortcuts--legend): shortcuts, card markers and colour logic at a glance. |
| **About this app** | Version, website, creator, legal notice, license (AGPL-3.0), license notices (English and German), link to the source code and the list of third-party components with their licenses. |
| **Admin area** | Link to `/admin`. *(Administrators only.)* |
| **Log out** | Logs out. |

<!-- help: board.cmdk -->
### Command palette
`Ctrl + K` (Mac: `⌘ + K`) or ☰ → **Search commands** opens a search field above the board. From the keyboard you reach every **view**, the actions **New task** and **Auto-dispatch**, every entry of the tools and account menus, and **tasks**: type part of the title, the customer or the **ticket number** (digits are enough, e.g. `418207`). `↑`/`↓` selects, `Enter` runs, `Esc` closes. The palette only offers what you can reach via the buttons — if you lack a right, the entry is missing too. It does not open while a dialog is open.

![Screenshot: Command palette](screenshots/befehlspalette.en.png)

<!-- help: board.legend -->
### Keyboard shortcuts & legend
Account menu → **Keyboard shortcuts & legend** opens the dialog (formerly "quick help"). At the top, under *More help*, **Help assistant**, **Manual ↗** (this manual in a new tab) and **How it works ↗** lead on.

![Screenshot: Keyboard shortcuts & legend](screenshots/tastenkuerzel.en.png)

**Keyboard shortcuts**

| Key | Effect |
|---|---|
| `Esc` | Close dialog |
| `Ctrl/Cmd + Enter` | Save task in dialog |
| `Ctrl/Cmd + K` | Open the [command palette](#command-palette) |
| `Enter` in the card next-step field | Save · `Esc` = discard |
| Double-click the column resize edge | Reset column width |
| `Shift` + click on a group bar | Expand or collapse all groups |
| `F1` | Open help for the current screen or the open dialog |
| `?` (outside input fields) | Open or close the help assistant |
| `Alt` + `←` / `→` on a group bar | Move the group left or right |

**Card markers** (with the same icons as on the cards): red gradient with hourglass = *Waiting for feedback* · blue gradient with pin = *Plan manually* (auto-dispatch found no free capacity) · bell = follow-up (orange = due) · ≈ = estimated effort in hours (8 h = 1 person-day) · double check = *Source system closed* (ticket was closed in the ERP/CRM) · **NEW** = created within the last 24 h. All icons in detail: [chapter 5](#5-task-cards-badges--icons).

**Workload view colour logic:** *Number + fill* = the cell fills from the bottom up to the workload of the week (planned hours against net capacity, full cell = 100 %) · *yellow* up to ~50 % = low load · *green* ~50–80 % = well utilised · *orange* from ~80 % = tight · *red* = above 100 % — overbooked · *red without fill* = week is planned but nobody is there (absence).

<!-- help: board.settings -->
### User settings dialog
Account menu → **User settings**. On the left, the dialog has a grey panel with the menu — **Profile**, **Skills**, **Language & appearance**, **Calendar subscription**, **Connect calendar**, **Weekly briefing**, **Password**, **Two factors** —; on the right you only see the selected area. On narrow windows the menu becomes a horizontal bar. When a password change is forced (after an administrator set your password), the dialog shows only the Password area. The areas:
- **Profile** — at the top it shows which user you are **Signed in as** and, if your user is linked to an employee, **Linked to employee** (name and column key; otherwise *Not linked to an employee*). Below: *Choose picture* uploads a photo (JPEG/PNG; it is cropped to a square and scaled down automatically), *Remove* deletes it again. Your picture immediately replaces your initials in the account button at the top right and in the account menu — at first only you see it. Only with the checkbox **Also show my picture to colleagues** does it appear for others: in the header of your column (board and workload), in the task dialog next to *Assignee* and on your comments, and as a small picture on task cards (board, My tasks, Portfolio, project plan). You can withdraw this at any time; an administrator can remove a picture.
- **Skills** *(only with an assigned role)* — shows your skills profile as a list; the AI takes it into account when distributing tasks. **Add a new skill:** enter it comma-separated (e.g. *Power BI, Crystal Reports*) and confirm with *Add*; it is added to the profile right away, entries that already exist are skipped. You do not delete or change **existing entries** yourself — you **request** it: click a skill, then *Request change* (new wording) or *Request removal*. Alternatively describe the wish in your own words under **Describe a change** and send it with *Send request*; the AI compares it with your existing skills. Every request arrives as a notice in the administrators' bell; an administrator confirms the change or handles it manually. Under **My requests** you see the status (*Awaiting confirmation*, *Awaiting review*, *Applied*, *Done*, *Rejected*) and can *Withdraw* open requests (at most 5 open requests). You also get a bell notice once a decision is made. Only fields of expertise or products are accepted: text that looks like instructions to the AI, square/angle/curly brackets, and words such as *AI*, *prompt* or *instruction* are rejected with the message *“Diese Angabe ist als Fähigkeit nicht zulässig”* (shown in German by the server).
- **Language & appearance** — *Language*: switch the display language (reloads the board). *Appearance*: *☀️ Light*, *🌙 Dark*, *🖥️ System*.
- **Password** (*Change password*) — *Current password*, *New password (min. 10 characters)*, *Repeat new password*. The new password needs at least 10 characters and must not be too simple: obvious passwords (e.g. "password1234") and ones made of fewer than 4 different characters are rejected.
- **Calendar subscription** *(only with an assigned role)* — creates a subscription address for Outlook/Google/Apple Calendar that enters your own tasks with a due date as events (like [My tasks](#my-tasks), just without needing to log in). The calendar app fetches the address periodically on its own — one-way, changes made in the calendar don't affect the task. **Create calendar subscription** shows the address once to **Copy**/set up. While the subscription is active, **Regenerate** (sets a new address — the old one no longer works afterwards) and **Deactivate** (switches the address off) are shown there. A new password also switches the address off; create a new one here afterwards and enter it in your calendar.
- **Connect calendar** *(only with an assigned role)* — the other direction: shows your appointments from Microsoft 365 or Google in the app. Your administrator decides which ways are available. **Connect Microsoft 365** takes you to the Microsoft sign-in; for Google you enter the *secret address in iCal format* (Google Calendar → Settings → your calendar → *Integrate calendar*) and choose **Connect Google**. **Disconnect** deletes the access and the appointments. More under [Appointments in the calendar](#appointments-in-the-calendar).
- **Weekly briefing** — shows whether your briefing is created manually or automatically and lets you pick the weekdays (see [Have the weekly briefing created automatically](#have-the-weekly-briefing-created-automatically)).
- **To calendar** *(button in the task dialog)* — hands the open task over to your calendar program as an appointment: starts at 08:00, ends at the start plus the planned duration. With day-by-day planning, one appointment per planned day. Via .ics file (Outlook, Apple Calendar) or direct link for Google Calendar and Outlook on the web.

![Screenshot: User settings](screenshots/benutzereinstellungen.en.png)

### Set up two factors (authenticator app)
Optional, under account menu → **User settings** → **Two factors**:
1. Enter your current password and choose **Set up**.
2. Scan the QR code with Google Authenticator or a similar app (or type the key), enter the 6-digit code and **Activate**.
3. Keep the 10 **recovery codes** safe. Each works once; they are shown only now.

Activating signs out other sessions and the Outlook add-in. **App passwords:** the iOS app and the Outlook add-in do not ask for a code. Enter an app password there instead of your password: fill in *Device name*, then **Create app password**. **Revoke** locks a device out again. A new password for your account deletes all app passwords.

**Remembered devices** lists the browsers with *Remember this device for 30 days*. **Sign out** ends the session on exactly that device; it needs a code again afterwards. **New recovery codes** (with your password) replaces all previous codes.

**Turn off two factors** asks for your password. If the phone is gone and no recovery code is left, an administrator resets your two factors.

---

<!-- help: modal.task -->
## 4. The task dialog (every field)

The dialog opens via the round **＋** button (new task), a click on a card (existing task) or **+ Add task** in a column header. Title: **"New task"** or **"Edit task"**.

On the left a **set-apart grey field** carries responsibility, planning and the entry point: assigned to, status, priority, due and effort, followed by the expandable blocks **Budget**, **More details** and **Description and AI**. On a new task the description sits right at the top — that is where the path begins. It stays put while the right-hand side scrolls. The right-hand side holds the task itself — title, customer/project, milestone, task type, next step, notes, structured task, tags — and below it subtasks, dependencies, budget history and activity where they exist. You open **time tracking** at the top, in the header of the dialog. On a narrow window the colour field becomes a short band above the dialog.

The individual fields are described in the two following sections: [New task and AI buttons](#new-task-and-ai-buttons) and [Fields at a glance](#fields-at-a-glance).

<!-- help: modal.more -->
### Expanding and adding: details you rarely need
When you edit a task, the dialog first shows what you need all the time. The rest is one click away:

- **Budget** (left): the line states where the task stands, for example *“4.00 h recorded · 16.00 h left · released”*. Expanded, it holds the [budget line](#budget-line), the [remaining effort](#remaining-effort-and-forecast), the [budget release](#releasing-the-budget) and the checkbox [Ad-hoc task](#ad-hoc-task).
- **More details** (left): *Follow-up on*, *Recurring*, *Plan manually* and *Change request*. If one of them is set, the block is already open when the dialog opens.
- **Description and AI** (left): the original text, **AI suggestion & structure** and the reasoning of the AI. As long as there is no *Structured task*, the block is open.
- **Add** (bottom right): **Subtask**, **Change request**, **Dependencies** and **Participants**. These sections only appear once there is something in them or you open them here.
- **⋯** (top right): [Task history](#task-history), **To calendar** and **Delete task**.

For a **new** task all blocks are open after *Show all fields* or the AI run.

### New task and AI buttons
For a **new** task the dialog first shows only the text field, ticket number, title, customer, project and the assignment — the remaining fields appear on their own after the AI run, or via **⌄ Show all fields**.

| Field | Label | Meaning |
|---|---|---|
| Task text | *Description* (in the grey field) | **For a new task this field sits at the very top**: paste an e-mail, message or note into it — the AI reads the task from it. When editing an existing task the same field sits at the bottom of the grey field in the block *Description and AI*; the raw text stays visible and editable there. |
| Create task | **Create task** (new tasks only) | Reads ticket number, title, customer, project and deadline out of the pasted text and then classifies straight on (like the button below it). **Only empty fields are filled** — whatever you typed yourself stays. The AI box shows under "Recognized from the text" what was applied. A customer is only applied when it exists in the master data — otherwise the field stays empty. With the internal number range active, a ticket number from the text is **not** applied (the server assigns it); the AI box says so. |
| Create task & close | **Create task & close** (new tasks only) | The same, but without waiting: the dialog closes at once and the AI finishes creating the task in the background — including the assignment to an employee. The result appears under the **bell** in the header (see below). Anything you typed yourself is kept here as well. If the AI cannot be reached, **no** half task is created — the run shows up as a red entry under the bell, from which one click brings the text back. |
| AI suggestion | **AI suggestion & structure** | Starts the AI: determines role & priority, summarizes the description and, depending on settings, suggests milestone, task type, next step and effort. |
| AI box | *AI suggestion* | Shows the reasoning and badges (e.g. *confidence*, *≈ effort*). A note *"Fallback active"* means the AI server was unreachable and the keyword logic was used. |
| Structured task | *Structured task* | The processed task text. Goes into the email draft. Can also be filled/edited manually. |

How the AI buttons differ: [AI features → The four AI triggers](ki-funktionen.md#7-the-four-ai-triggers-compared).

### Fields at a glance

![Screenshot: Task dialog](screenshots/modal-aufgabe.en.png)

| Field | Label | Meaning |
|---|---|---|
| Ticket number | *Ticket no.* | The task's number (format `#ID.000.000.000#`). With the internal number range active, the field is read-only (*"assigned automatically"*). |
| Title | *Title \** | **Required.** Short description of the task. |
| Customer | *Customer* | Company name (suggestions from the master customers). Determines which projects/milestones are selectable. |
| Project | *Project* | Project assignment (filtered by customer). Default *"— no project —"*. |
| Milestone | *Milestone* | Only visible when the project has milestones. The option may show the due date. Default *"— no milestone —"*. |
| Task type | *Task type* | Category from the master data (default *"– none –"*). |
| Contact person | *Contact person* | Customer contact for exactly this task. The field appears as soon as the customer has active contacts in the master data; empty = project or primary contact. Shown in the action list's email draft for absences (task before project before primary contact). Changing the customer clears the selection. |
| Next step | *Next step* | What to do next (max. 50 characters). To change it, click into the field, overwrite it and save. The **✓ Done** button marks the step done, writes it as a note into the *Structured task* and fetches a new suggestion via AI. |
| Priority | *Priority* | 🟢 Low · 🟡 Medium (default) · 🔴 High · 🚨 Critical. |
| Status | *Status* | New · In progress · Done · On hold. |
| Assigned to | *Assigned to* | Employee/role (incl. *"Inbox (unassigned)"*). The team/location logo follows the choice. |
| Due date | *Due by* | Due date. A red note *"(n× postponed)"* shows earlier date shifts. |
| Follow-up | *Follow-up on* | Reminder date to chase up. From that day the task appears in the follow-up bar. Found under *More details*. |
| Effort | *Effort (hours)* | Estimated effort (8 h = 1 person-day). Suggested by the AI; a manually set value is **never** overwritten by the AI. The *Budget* block right below states where the task stands (see *Budget line* below). |
| Tags | *Tags* | Free keywords (e.g. `sql, migration, dms`). |
| Waiting for feedback | Checkbox *Waiting for feedback* | Marks the task as waiting on the customer (red card tint). Does not count as active. |
| Plan manually | Checkbox *Plan manually* | Marker from auto-dispatch (top and second choice were at capacity). Removed automatically on manual assignment (blue card tint). Found under *More details*. |
| Participants | *Participants* | Chip buttons per participant from the master data; click to activate. If none is selected yet, open them via *Add* → **Participants**. |
| Subtasks | *Subtasks* | Sub-items with their own owner/status/budget (see below). |
| Time tracking | **Time tracking** (with hour total), at the top in the header | Opens [Time tracking](#6-time-tracking) for this task. |
| Notes | *Notes / history* | Comments with author + timestamp. |
| Activity | *Activity* | Read-only log (status changes, AI assignments, date changes …). The latest entry is visible, earlier ones expand. |

**Footer:** **Send email** (only on assigned tasks) · *Cancel* · *Save*. **To calendar** and **Delete task** (only with the delete right — admins or granted by the admin) are in the **⋯** menu at the top right.

### Budget history, notes and next step
- **Budget history** — shown in the dialog only when there are entries. Every change to the effort (field *Effort (hours)*) is recorded with the old and new value, the user and the date (e.g. “2 h → 4 h”). The list documents budget adjustments and cannot be edited.
- **Notes** — type into *Add note…* and press Enter to save. Each note shows its author and timestamp. Only the note's author or an administrator can delete it (✕).
- **Next step — Done + record time** — next to the ✓ *Done* button there is a button with a clock icon. It marks the step as done (like ✓ *Done*, including an entry in the note list) and opens the [time tracking](#6-time-tracking) for this task directly. The step text is suggested as the service text; if the AI is available, it turns it into a description of the work actually done. For a task that is not saved yet, the button behaves like ✓ *Done*.

### Effects on save
What a change in the dialog triggers in addition:

| Change | Effect |
|---|---|
| **Assigned to** is set to an employee or role | The affected users get a notification via the bell (not when you assign to yourself). *Plan manually* is removed if set. |
| **Priority** set to *Critical* or *High* (or the task gets a role) | The app checks in the background whether the task starts inside the **target start window**. If it starts after it, the column of its employee is re-planned by priority; if it starts inside the window, other tasks stay unchanged. If that is not enough either, a note appears in the activity log. The admin sets the window (Admin → Budget & time → Planning period). |
| **Customer** changed by hand (for tasks from the Outlook add-in) | If *Learn sender domain* is active, the dispatcher remembers the sender's domain. It is only learned on the second matching correction; details in the admin manual under Outlook. |
| **Status** set to *Done* | The task no longer counts toward capacity and planning. After four weeks it can be archived (☰ → Archive). |
| **Effort (hours)** changed | Entry in the budget history and in the activity log. An increase may need a [budget release](#releasing-the-budget). The AI never overwrites an effort set manually. |
| Every change | It appears in the activity log with user and time. |

**Editing at the same time.** If someone else has changed the task since you opened it, saving does not overwrite silently. The dialog shows the message *“Someone else changed this task …”* with two buttons: **Reload task** (shows the current state; your unsaved entries are lost) or **Save mine anyway** (overwrites the other change).

<!-- help: modal.budget -->
### Budget line
Below the effort field, the **Budget** block states recorded and remaining hours and the release. Expanded, a line sums up the task's budget — for tasks **with** subtasks it shows all five figures:

- **Budget** — the main task's estimated effort.
- **Recorded** — tracked time, merged across the main task **and** all subtasks.
- **Remaining** — Budget − Recorded (red if exceeded).
- **Subtasks** — sum of the budgets allocated to subtasks (part of the main budget, **not** on top).
- **Free to allocate** — `Budget − time booked directly on the main task − budget allocated to subtasks` (red if negative). Shows how much budget is neither consumed directly nor reserved by subtasks.

Without subtasks the line shows only *Budget · Recorded · Remaining*. The **forecast** (actual + remaining effort, red if it is above the budget) is always added. A tooltip (hover the line) explains the formulas.

<!-- help: modal.remaining -->
### Remaining effort and forecast
For existing tasks, the field **Remaining effort (hours)** sits in the **Budget** block below the effort: how many hours the task probably still needs.
- Leave it **empty**: the remaining effort is *effort − actual*, never below 0. The value shows in grey in the field.
- **Enter** a value when it is clear that it will take longer or shorter. The value stays until you empty the field again.
- For **Done** the remaining effort is always 0.

From this the program calculates the **forecast** (actual + remaining effort) and the **progress** (actual ÷ forecast). The same figures appear on the project page (overview and times, columns *Remaining* and *Forecast*), in the portfolio (*Forecast / budget*) and in the Excel exports. The project page and the portfolio compare the forecast with the project budget and color it red when it is above.

<!-- help: modal.budget_release -->
### Releasing the budget
The **Budget** block below the effort holds the checkbox **Budget released**; you can see whether it is released even when the block is closed. It shows whether the estimated hours have been approved. Depending on the admin's setting, you cannot track time without a release; [ad-hoc tasks](#ad-hoc-task) and tasks without a project are exempt.

- **Who can release:** planners, administrators and the project lead. Everyone else can only see the checkbox. Below it you can read **who** released the budget and **when**.
- **New tasks** are not released; the checkbox has to be set deliberately. The exception: the project has a **project budget** (see [master data](#8-maintaining-master-data)) and the effort fits **completely** into the part that has not been distributed yet. The app then releases the task automatically. If it does not fit completely, the task is **over the project budget** and waits for its release.
- **Effort increased:** the hours released so far stay released. The additional hours are an open extension unless they fit into the remaining project budget. Release them with the checkbox **Release extension (+… h)**. Until then, time tracking asks for a reason as soon as the released hours are exceeded.
- **Effort reduced:** the released hours go down as well and the project budget becomes available again.
- **Withdrawing a release:** clear the checkbox and save.
- **Subtasks** have no checkbox of their own; the main task applies.
- On the board, the card shows a lock with **Budget not released** or **+… not released**.

Tasks that existed before budget releases were introduced count as released.

<!-- help: modal.change_request -->
### Marking a change request
A **change request** is a task that was not part of the original project scope and not priced in. You mark it in the task dialog with the checkbox **Change request** under *More details* (for a new task after *Show all fields*). It requires a project. Where the budget comes from depends on how you create the task:

- **As a subtask:** open the main task and click **+ Change request** next to *Add* at the bottom. It uses the budget of the main task. You distribute the hours by hand, as with any subtask. The budget release of the main task applies. To mark an existing subtask, use the sheet icon in its row.
- **As a task of its own:** it needs its own budget. It cannot be saved without an **effort**. If the effort fits completely into the remaining project budget, the task is released automatically. Otherwise it waits for its release.

Everyone who may edit the task can set the marker. Only planners, administrators and the project lead can remove it. Both are recorded in the task history with user and time.

Change requests carry the badge **Change request** on the board, in *My tasks*, in the project plan and in the target/actual comparison. In the filter dialog, **Change requests only** shows just these tasks. The target/actual comparison also lists their total.

<!-- help: modal.history -->
### Task history
In the header of the task dialog, the **⋯** button (*More functions*) opens a menu with the entry **Task history**. It lists every change to the task with date, time, user and action. Choose *Show: Budget* to see only budget events: changes to the effort, requested extensions, releases and withdrawals.

<!-- help: modal.subtasks -->
### Subtasks
At the bottom of the dialog, *Add* → **+ Subtask** creates sub-items with their own title, owner, status and budget. They also appear as **their own cards** in the project lead's column (with a "↳ parent task" reference). Per row: title, role, status, budget (h), recorded hours plus one symbol each for tracking time and deleting (delete, incl. recorded times). The allocated budgets feed into the shared **Budget line** (above). Time tracked on subtasks flows onto the main task for reporting. (No sub-subtasks.)

**Jumping between main task and subtask:** On the left in the grey field, above the effort, **Related tasks** shows small tiles with title, status and owner — in the main task its subtasks, in a subtask the main task and the other subtasks. A click switches the dialog to that task; if you have unsaved changes, the dialog asks first. If there are related tasks you are not allowed to see, a dashed note "Related task exists" with **team and location** appears instead — without title or other details and without a jump; such subtasks are also missing from the *Subtasks* list and the budget line. Archived tasks do not appear.

<!-- help: modal.series -->
### Recurring tasks (regular meeting, series)
For regular work such as a weekly project meeting you create **one** task with appointments instead of a new card every week. Tick **Recurring** under *More details* in the task dialog (for a new task after *Show all fields*).

- **Frequency:** weekly, every 2 weeks or monthly, plus *Weekday* and *Hours per appointment*. Monthly follows the first appointment: if it falls on the second Tuesday, that applies to every month.
- **End:** *End date of the project* (the target date, default), *fixed date* or *number of appointments*. If the project has no end date, choose one of the other two.
- **Assignee** is exactly one person. If nobody is selected yet, the dialog suggests the project lead.
- **Holiday or absence:** the appointment is dropped or moves to the next working day. Dropped appointments are not added at the end.

Below the fields you immediately see how many appointments and hours result and whether they fit into the free project budget.

**Planning:** appointments are fixed on their day. Other tasks give way and are planned around them, also with **Recalculate schedule**. *Due by* always shows the next appointment. That is why the due date, the remaining effort and a following budget cannot be changed by hand, and a recurring task cannot be linked to predecessors or successors.

**Appointments** (expandable list in the dialog): **Change** moves a single appointment or changes its duration, **Drop** cancels it, **Takes place** brings it back. This applies immediately and leaves the other appointments alone. **Record time** opens the form with day and duration filled in. Past appointments without hours stay as *not booked*.

The card shows a symbol with two arrows and, for example, "7 of 24 appointments". The calendar shows every appointment; clicking one from today or earlier opens time tracking.

If you remove the tick and save, the series ends and a normal card remains. Effort and recorded hours stay.

<!-- help: modal.series.budget -->
### Budget of a recurring task
The *Budget* field decides where the hours of a series come from and what happens when the project runs longer or shorter:

- *follows the appointments* (default): the effort is the number of appointments times the hours. If the end date of the project moves, appointments and hours are added or become free. If the extra fits into the project budget it is released automatically, otherwise it waits as an extension. The change appears in the task history, and the project lead gets a notice at the bell.
- *fixed quota (Effort field)*: you set the hours yourself. The app shows until which appointment they last. If the quota runs out within the next four weeks and does not cover all appointments, the project lead and the assignee are told once.

<!-- help: modal.deps -->
### Linking tasks (predecessors and successors)
Not every task in a project depends on another — but some build on each other. You define that in the **Dependencies** section of the task dialog (not visible yet? *Add* → **+ Dependencies**): **predecessors** on the left (must be done first), **successors** on the right (wait for this task). Type in the search field (title, ticket number, customer or project) and pick the task; ✕ removes the link again. A task can have **any number of predecessors and successors**. Linking takes effect immediately and does not depend on saving the dialog.

![Screenshot: Subtasks and dependencies in the task dialog](screenshots/aufgabe-verkettung.en.png)

Not possible are loops (A→B→A), linking a task to itself, duplicate links, and linking a main task to its own subtask. **Done or archived** predecessors no longer block; **deferred** ones count as open.

- **Fixed order:** A successor is never planned before its predecessor. This applies to every link, to due dates and to the working days in the calendar, even if the two tasks belong to different people. The successor may be as much later as you like.
- **The same day** is possible as long as both tasks fit into the working day. Example with 8 hours per day: if the predecessor needs 6 hours on Monday and the successor 4, the successor starts on Monday with 2 hours and finishes on Tuesday. Its earliest due date is then Tuesday.
- **Due date too early:** If you set a due date before the end of the predecessor, it is not saved. The message names the earliest date; in the task dialog you accept it with one click. If a due date only becomes too early because of more effort or a different assignee, it moves by itself. Dates from the ERP interface, the target date or a milestone are also set to the earliest possible date.
- **Predecessor moves:** If it moves back, successors that would otherwise be too early move along, including their follow-up chain. A message names the new dates, the task history records them, and affected colleagues see a notice at the bell. If the predecessor moves forward, the successors stay where they are. Done and deferred tasks are never moved.
- **Replan successors:** Linking alone moves nothing, and existing planning stays as it is until you change due date, effort or assignee, or replan the column. A predecessor is then scheduled as early as its most urgent successor requires. If tasks in the chain are too early, the *Dependencies* section shows a note with the button **Replan successors**. It offers the new dates for selection. If only working days are affected, it redistributes them right away.
- **Predecessor not planned yet:** If a predecessor has neither a due date nor working days, the successor gets no working days yet. The calendar then says *waiting for the predecessor to be planned*. You can still set a due date.
- **Status:** A task with open predecessors shows the pill **waits for n** on the board card and in "My tasks"; a *predecessors → successors* counter (chain symbol) shows the link. If you set it to *In progress* or *Done*, the app asks and names the open predecessors. You can go ahead anyway. A bulk status change shows one shared prompt.
- **Project plan and target date risk:** If a predecessor runs late, the delay runs through the chain into forecast, traffic light and target date risk, with the reason *cannot finish before this date because of its predecessor — due date is too early*. Linked cards carry the chain symbol (tooltip: *Waits for* / *Followed by*). If you drag a card before its predecessor, the bar points it out; when you save, that card stays unsaved. Only tasks of the same project enter the risk calculation.
- **Bell:** When a predecessor is done and the follow-up task has no open predecessor left, the assignee (the project lead for inbox tasks) gets the **Ready to start** notice; clicking opens the task.
- **Visibility:** Tasks you may not see do not appear with a title; the list only shows how many there are.

<!-- help: modal.email -->
### Email draft
**✉️ Send email** opens an overlay with *To:*, *Subject:* and the pre-worded text. **✉️ Email** opens the draft in the local mail program (`mailto:`). The subject always contains the ticket number. If the recipient address is missing, it must be stored with the employee (Admin → Employees).

<!-- help: modal.calendar -->
### Hand a task over to your calendar
In the task dialog, **To calendar** (**⋯** menu at the top right) hands the task over to your calendar app as an appointment. It starts at **08:00**, the end is the start plus the planned duration. If the task is **planned per day**, there is one appointment per planning day (with the hours planned there, title with "(1/3)"), otherwise one appointment on the **due date** (duration = effort, at most 8 hours, 1 hour without effort). Hand-over as an **.ics file** (Outlook, Apple Calendar, Thunderbird; exporting again updates the appointments instead of duplicating them) or as a **direct link** for Google Calendar and Outlook on the web. No sign-in with the calendar provider is needed. If a title is set in the dialog, **To calendar** saves the task first (title, due date, responsible person) so the appointment matches. For all your own tasks permanently there is the **calendar subscription** (account menu → User settings).

<!-- help: modal.delete -->
### Delete or archive a task
**Administrators** and users the admin has given the right *May delete tasks* may use **Delete task** (**⋯** menu at the top right of the task dialog, or 🗑 in the multi-selection). A task with **booked time** cannot be deleted — the time entries are the basis for billing; the message names the booked hours. Such tasks are **archived** instead: set the status to *Done*, then ☰ → **Archive** → *Archive completed older than 4 weeks*. Archived tasks disappear from the board but remain available for reports and can be brought back with **↩ Restore** ([Archive](#archive)).

---

<!-- help: board.cards -->
## 5. Task cards: badges & icons

![Screenshot: Task card with badges](screenshots/card-badges.en.png)

| Icon / badge | Meaning |
|---|---|
| **NEW** | Created within the last 24 hours. |
| Colored dot at the front | Priority (green/yellow/red). |
| Struck-through title | Status *Done*. |
| **↳ parent task** | This card is a subtask; references the parent task. |
| **⏳ Waiting for feedback** | Task is waiting on the customer (red card tint). |
| **📌 Plan manually** | Auto-dispatch found no free capacity — please assign manually (blue card tint). |
| **⚑ Target date** (red) | The task endangers the target date of its project: its forecast (deadline or last scheduled day) lies after it. The tooltip shows project, target date and forecast. Also visible in compact view and in "My tasks". Details: [Target date, risk and progress](#target-date-risk-and-progress). |
| **✔ Source system closed** | The ticket was closed in the ERP/CRM. |
| **📁 Project** | Assigned project. |
| **⑂ n** | Number of subtasks. |
| **≈ h** | Estimated effort (8 h = 1 day). |
| **🔔 date** | Follow-up (orange when due). |
| **Due** + **+1w** | Due date (red when overdue). **+1w** postpones the deadline by one week. A dialog then asks whether to prepare a reminder email to the employee — **Without email** or Escape ends without a mail; the new due date stands either way. If no email address is on record for the employee, the question is skipped. |
| Status badge | *In progress / Done / On hold* (no badge for *New*). |
| **✓** | Quickly mark as done. |

**Column headers** have two lines. The top line shows the employee name or **Inbox**, the colour dot and the team/location logo. Below it, the counts *"4 open · 1 on hold"* on the left and the **capacity** as *"14 / 64 h"* on the right — planned hours out of the available net capacity (weekly hours minus buffer, maintained under Admin → Employees).

Capacity covers the **planning period**: from today, normally two weeks. The admin sets it for everyone (Admin → Budget & time → Planning period); the tooltip names it with its end date. The column header therefore states the same figure as the confirmation dialog when distributing. What counts is the **remaining effort** of open, not-on-hold tasks, not the full effort: booked time is already done. If the due date is inside the window, the whole remaining effort counts. With a later due date or none, only what the day planning puts into the window counts. Tasks without a due date and without planning count as base load. **Red** means overbooked. A **—** means no weekly hours are on record for that person. As long as **nobody at all** has weekly hours, the capacity is omitted entirely — the header then shows only the counts. The tooltip gives the workload in percent plus weekly hours and buffer.

One difference that matters: **the counts follow the customer and search filter, the capacity does not.** It always covers all of that person's tasks — otherwise an active filter would make an overbooked person look free.

Via **+ Add task** you create directly in that column. Columns can be moved by their header (with grouping only within their group) and resized at the edge (double-click = reset).

### Column groups

If you see employees from more than one team or location, the columns are grouped under a bar. Clicking the bar collapses the group into a narrow tab and expands it again — like grouping in Excel. Collapsed, the tab shows the number of open tasks and the workload in percent at the top (the hours are in the tooltip), with the name running vertically below. **Shift+click** on a bar expands or collapses all groups at once; the **Collapse all** and **Expand all** buttons above the inbox do the same. The bar states the group's **open tasks** and the **capacity** as the sum of all columns in it (*"120 / 256 h"*, workload in percent in the tooltip). A **red dot** means: at least one person in the group is overbooked — even if the group as a whole still has room. As in the column header, the count follows the filters, the capacity does not. When space is tight (a narrow group or a long name), the bar shows the workload in percent instead of the hours.

**Moving groups:** Drag a bar (a collapsed tab works too) left or right to move the whole group; with the keyboard, use `Alt` + `←` / `→` on the focused bar. Team and location grouping share one order. Your own column layout without grouping is not affected.

**Hits in collapsed groups:** While you search or filter by customer or project, each bar states the number of **hits** instead of the open tasks. A collapsed tab with hits gets a coloured edge so nothing goes unnoticed.

**Choosing the grouping:** Under **☰ → Display → Group columns** choose *No grouping*, *By team* or *By location*. Without your own choice the board groups automatically (team before location). If the chosen dimension yields only one group — also because the team filter leaves only one — the bar is omitted. Employees without an assignment appear under *No team* or *No location*. The board remembers the column order within the groups separately from your own column layout: if you turn grouping off, the columns are back exactly as you arranged them. When moving a task by keyboard (**Ctrl+←/→**), collapsed groups are skipped. If you hold a task over a collapsed tab for a moment while dragging, the group expands. Collapsed groups and the selection are remembered on your user account.

---

<!-- help: time.dialog -->
## 6. Time tracking

Reachable via **Time tracking** at the top, in the header of the task dialog. Booking is in 15-minute steps per ticket. Time in a month **locked** by the administrator can no longer be created, changed or deleted (see [time report](#time-report-monthly-report)).

![Screenshot: Time tracking](screenshots/zeiterfassung.en.png)

| Field | Meaning |
|---|---|
| *Date* | Booking day (default: today). |
| *Employee* | Pre-filled with your own linked employee, changeable. You can track time for yourself and for people whose column you can see. |
| *Activity type* | e.g. Billable / Warranty / Hotline (maintained by the admin). Types that do not count against the budget never trigger the budget check. |
| *From* / *To* | Times (15-min grid) — **or** … |
| *Duration (h)* | … just enter the duration (e.g. `1.5`); the times are derived from 00:00. At most 24 hours per person and day are possible. |
| Activity text | What was done? |
| ⚠️ Budget exceeded — reason | Appears as soon as the sum of all time entries of the task exceeds the budget (effort) beyond the tolerance. For a main task the time of its subtasks counts too; a booking on a subtask also checks the budget of the main task: limit = budget × (1 + tolerance). The admin sets the tolerance in percent under Admin → Budget & time → Budget rules. Without effort there is no check. **Required**; editable afterwards by admins only. |

**Buttons:** *Save* · **🤖 Save with AI text** (polishes the activity text in the background via AI and saves immediately) · *Cancel*.

The list below shows all entries (date, employee, activity type, from–to, hours, recorded by) with sums per activity type and a total. **Editing/deleting** is only for the creator or an admin.

**Budget not released.** If the [budget of the task](#releasing-the-budget) has not been released, a notice appears at the top of the dialog. Depending on the admin's setting, **Save** is disabled (default), the app points it out when you save, or there is no restriction. While time tracking is blocked you can still correct, shorten and delete existing entries. For subtasks, the release of the main task counts.

<!-- help: budget.clarification -->
### Budget clarification
If a task's **forecast** (booked hours that count against the budget, plus [remaining effort](#remaining-effort-and-forecast)) is above its **budget**, the difference is *in clarification*. This applies to tasks with a released budget and to **ad-hoc tasks**. The hours in clarification are a key figure in the overview of the [project page](#project-page), in the portfolio and in target/actual.

Clarify in the *Review and settle budget* dialog. Open it from the [bell](#bell-notifications) or with **Settle** in the project page overview (tasks without a project: only from the bell). Planners, administrators and the project lead decide. Each task has three outcomes, also combined and partial; below the fields you see what is still open afterwards:
- **Transfer from** the undistributed **project budget** or the **unused budget** of another task in the same project (its budget minus forecast). The program does not allow more than is unused. The transfer appears in the history of both tasks.
- **Change request** — the client approves the hours. If the project has a project budget, it grows by these hours.
- **Warranty** — that many already booked hours switch to the [warranty activity type](admin-handbuch.en.md); newest entries first, an entry is split if needed. They no longer count against the budget.

Example: an ad-hoc task has 4 h effort, 6 h are booked and there is no budget: 6 h are in clarification. A 2 h transfer from another task and 4 h warranty close it.

<!-- help: modal.adhoc -->
### Ad-hoc task
Support cases must be handled right away, before anyone releases a budget. For this the task dialog has, in the *Budget* block, the checkbox **Ad-hoc task (bookable right away)**. Tasks from tickets (ERP, HubSpot, Outlook) have it from the start. You can always book time on an ad-hoc task, also in a project and also with the setting *Not possible*. Whatever exceeds the budget goes into the [budget clarification](#budget-clarification). **Tasks without a project** are always bookable too; normal project tasks without a release stay locked depending on the setting.

<!-- help: review.overbooking -->
### Review overbookings (project lead)
If a time entry exceeds the budget the dialog asks for a **reason**. After saving, the AI checks that reason in the background (the booking counts immediately): a **plausible** reason without a signal word counts as approved. Anything else — unclear reason, a signal word (Admin → AI Skills), AI unreachable — stays **open** and goes to the **project lead** (to the admins if the project has no owner). If the project lead books the time themselves it is approved at once.

Open cases are in the [bell](#bell-notifications) as **Review overbooking: …**. A click opens the *Review and settle budget* dialog. For each case it shows employee, time, booking text, the overbooking reason and the **AI assessment** per case and offers three decisions:
- **OK** — overbooking accepted.
- **Set to warranty** — the whole booking becomes warranty (not billable).
- **Split time** — enter the warranty hours; the booking is shortened and the warranty part becomes its own entry (quarter hours, billable first).

**Budget notice.** The bell also tells the project lead that a task's budget was exceeded ("Budget exceeded": target, actual, overrun, the reason given). *Open task* jumps to the task. Without an owner on the project there is no notice.

<!-- help: time.report -->
### Time report (monthly report)
☰ → **Time report** *(for administrators, planners and project leads)*. The dialog shows the **actual hours** of a period, split **by project**, **by client**, **by employee** and **by activity type**. Each row shows the total hours and the hours **against budget** (without activity types such as warranty that do not count against the budget). The default is **last month**; choose the period with *Last month* and *This month* or freely with **From** and **To**. **Export Excel** delivers the same four tables and all entries as separate sheets.

![Screenshot: Time report](screenshots/zeitauswertung.en.png)

Administrators and planners see all projects, a **project lead** sees only their own projects. Locked months in the period are named in the header (🔒).

**Locked month:** if the administrator has locked a month (e.g. after invoicing), time in it can no longer be created, changed or deleted, not via the app or MCP either. The message names the month; ask the administrator for corrections.

<!-- help: time.export -->
### Time tracking export (Excel)
☰ → **Time tracking export (Excel)** *(administrators only)*. The dialog asks for **From**, **To** and an **Employee**; all three are optional (without input: all entries); **⬇ Export Excel** downloads an Excel file with all time entries of the period incl. ticket, task, activity text and over-budget reason. For hand-over to third-party systems see [Interfaces → time tracking export](schnittstellen.md#5-time-tracking-export-for-third-party-systems).

---

<!-- help: view.overview -->
## 7. Other views

<!-- help: view.mytasks -->
### My tasks

Only the tasks of **one** employee, preset to your own (user → employee link, maintained by the admin). The selector next to the title opens the same view for someone else — only for people you may also see on the board.

![Screenshot: My tasks, by customer](screenshots/meine-aufgaben.en.png)

- **Week:** each row is a calendar week, with its tasks beside it; a wider window shows more cards side by side. At the very top is **To plan** with every task that has no due date, below it **Overdue**, then the current week (blue, "this week") and always the next seven weeks — free weeks appear as a slim row. On the left, per week, the count and **planned hours against your net weekly capacity** (red only when overbooked).
- **Customer:** each row is a customer (sorted by the most urgent due date), with all of its tasks beside it, including those without a due date.
- **Calendar:** day cells for a month or a week, see [Calendar in "My tasks"](#calendar-in-my-tasks).
- **Move a due date:** drag a card to another week — the due date moves to the same weekday in the target week (Saturday/Sunday → Friday, never before today). A task from **To plan** gets the Friday of the target week; dragged back to **To plan**, it loses its due date. By keyboard: focus the card, **Ctrl+↑/↓** moves it by one week (for a task without a due date, **Ctrl+↓** schedules it into the current week). Week view only.
- **Set status:** clicking the status pill on the card opens the choice — without the task dialog.
- **Completed** (last 14 days) and **on hold** tasks can each be shown dimmed via a checkbox; both are off initially.
- The header's **customer search** and **free-text search** apply here too; the board's status, team and sort filters deliberately do not.
- Arrangement, month/week and checkboxes are remembered on your account. The chosen person and the displayed month only last until the page is reloaded — next time the view opens with your own tasks again.
- The **Absence** button opens the [Report absence](#report-absence) dialog for the person currently shown.

<!-- help: view.mytasks.calendar -->
### Calendar in "My tasks"
The **Calendar** arrangement shows real day cells, switchable between **Month** and **Week**; page with ‹ ›, **Today** jumps back. In the month each day shows one compact line per task (more than three: “+n more” — opens that week), the week shows full cards. On the left, per week, the calendar week and the same capacity figure as in the week view; clicking the week number opens that week. The person's absences appear as a coloured bar across the days (half days half width); above it the **team band** shows which colleagues are away on which day. **Since v2.154**, a second, blue bar additionally shows the actual working days scheduled for a multi-day task — if a task spans several days, the bar runs continuously across them, even across a week boundary; clicking it opens the task. A day is filled up to the net daily capacity (weekly hours minus buffer, spread over the working days), so several tasks share a day — in the week the bar shows how many hours the task takes on that day, in the month at most two bars plus “+n more planned” appear. Done and deferred tasks release their days. **Recalculate schedule** reschedules the open tasks of the person shown by priority and due date — anyone can recalculate their own schedule, a colleague's only an admin. Above the grid are **To plan** and — if any — **Overdue (before this period)**.

![Screenshot: Calendar in “My tasks”](screenshots/meine-aufgaben-kalender.en.png)

- **Set a due date:** drag a task onto a day — the due date becomes **exactly that day** (unlike the week view). Past days are not a target; weekends or days the person is away are allowed, and the message points it out. Dragged to **To plan**, the task loses its due date. By keyboard: focus the task, **Ctrl+←/→** moves by one day, **Ctrl+↑/↓** by one week.
- **Absence:** clicking the day number (tooltip *Report absence on this day*) opens [Report absence](#report-absence) with that date, clicking a bar opens the absence for editing — both only where you are allowed to change it; otherwise the day number is not clickable.

<!-- help: view.mytasks.events -->
### Appointments in the calendar
If a calendar is connected (User settings → **Connect calendar**, or centrally by the administrator), its appointments appear in the days with a dashed outline, from 7 days back to 60 days ahead. They cannot be dragged. You, planners and admins see the subject, colleagues only "Busy"; for private appointments only you see it. New appointments arrive every 15 minutes. If fetching fails, the last state stays, with its time.

- **Effect on planning** (if switched on by the administrator): depending on the setting, appointments are taken from the planning buffer first or directly from plannable time. The capacity tooltip names the hours.
- **Overbooked days** show "… h over". Tasks never move by themselves; only **Recalculate schedule** redistributes them.
- **Regular meetings and other appointments with a task:** click the appointment and **Link** it to a task or **Take over as task**, for a series optionally **For the whole series**. The time then counts only through the task. **Remove link** undoes this.
- **Whole series:** *For the whole series* with **Take over as task** creates a [recurring task](#recurring-tasks-regular-meeting-series). It first runs until the last fetched appointment; change the end in the task. If you link the series to a recurring task, the days and durations from the calendar apply for the next 60 days, after that the rule you set. The budget keeps following the rule.
- Tasks exported with **To calendar** are recognised by their marker or their subject (number and title) and are not counted twice. Without a number, or after renaming, this does not work for direct links; link the appointment instead.

<!-- help: absence.report -->
### Report absence

☰ → **Report absence** or the **Absence** button in “My tasks”. You report your own absence; administrators can do it for any employee. There is no approval step — the absence applies immediately.

![Screenshot: Report absence](screenshots/abwesenheit-melden.en.png)

When creating it you can optionally add a **note** (max. 500 characters); it is saved with the absence.

**Who sees what?** Colleagues only see **Absent** and the period. The type (e.g. sick) and the note are visible to you, planners and administrators.

- **Left:** employee, type (holiday, sick, training, other), from and to. Below each date you choose whether the day counts in full or only half — **from midday** on the first day, **until midday** on the last.
- **On the right** you see before saving what the absence does: how many **working days** are lost (only this employee's working days count), how many **hours of capacity** that costs, and which **open tasks** fall due in the period — a click opens the task. If the period overlaps an absence already on record, a note says so.
- After saving, capacity drops everywhere at once: in the column header, the workload view, “My tasks” and automatic dispatching.
- **If tasks are affected, the action list “Sort out affected tasks” opens right afterwards.** For each task (with title, customer, start of the description, next step and due date) you decide: **Ignore** (stays as it is), **Move** (new due date, preset to the first free working day after the absence) or **Reassign** (to another person, with their free capacity shown next to it). “All rows” applies one decision to every row. **Apply decisions** writes everything and opens an email draft to the employee listing all moved and handed-over tasks — at the end, each affected customer is listed with their primary contact (name, email, phone) from the customer master data — you write to the customers yourself. If someone changed a task in the meantime, it is not overwritten but named with the reason. **AI suggestion** proposes a reassignment for all rows at once — never to the absent person, by fit and free capacity; rows appear as “Reassign” with a short reason. Tasks nobody can take on are marked red and stay with the current owner. Nothing is written until “Apply decisions”, and you can change any row by hand first. **Later** closes the list without changes; the “n tasks to sort out” button in the list of absences brings you back any time.
- Below that are the person's **current and upcoming absences**; the pencil lets you edit or delete an entry.
- **Public holidays** are maintained by the administrator. They are whole days off: they lower capacity like an absence day, are not counted twice inside your absence, and appear tinted with their name in the calendar.
- If your account is not linked to an employee, the dialog cannot save — an administrator fixes that under Admin → Users.

<!-- help: view.workload -->
### Workload
Reachable via the bars icon in the header.

![Screenshot: Workload view](screenshots/auslastung.en.png)

A matrix of **employee × week** (current + following weeks), plus columns *Overdue*, *No due date* and *Σ open*. A week shows the **remaining effort** the day planning puts into that week: an 80-hour task with 20 hours booked spreads 60 hours over its remaining planned days. Whatever could not be planned before the due date appears in the due week, so overbooking stays visible. Days that were planned but not booked are moved to free days automatically the next day. *No due date* only shows tasks without any planning in the period. Each cell shows count and hour total; the color shows utilization against net capacity (weekly hours minus buffer):

- **Fill** of the cell from the bottom = utilisation (hours ÷ net capacity, full cell = 100 %); the number sits in the cell. The colour follows the scale yellow (up to ~50 %, low load) → green (~50–80 %, good) → orange (from ~80 %, tight)
- **Red** only for **overbooking (> 100 %)** and for weeks that are planned although nobody is available; under-utilisation is yellow, a planning finding without alarm

**Drilldown:** Clicking a cell (also *Overdue* and *No due date*) opens a side panel with that employee's tasks for that week, including hours, capacity and absence. Clicking a task opens the task dialog; `Esc` closes the panel. In the header, *Workload* and *Portfolio* sit side by side as a pair.

An **Avg utilization** row shows the team utilization per week. The board's team filter applies here. Without maintained weekly hours/estimates, the display falls back to plain task count. Absences/holidays are already factored into capacity; weeks with no task but an absence show "away" instead of staying blank. A button on each row (visible on hover, only for your own role or, with admin rights, any role) opens [report absence](#report-absence) directly from this view.

<!-- help: view.project.page -->
### Project page

![Screenshot: Project page, Overview tab](screenshots/projektseite.en.png)

Everything about one project on one page. Reachable via **Project** in the header, with one click on the project name of a tile, via **Project page ›** in the task dialog (next to the *Project* field), in the portfolio (Portfolio) and in master data → Projects. At the top you choose **customer** and **project**; the choice applies to all tabs:

| Tab | Content |
|---|---|
| **Overview** | Status, traffic light, target date, project lead, warning signals and the key figures *Project budget*, *Effort* (sum of estimates), *Actual*, *Still to distribute*, *Open tasks* and *Change requests*, with the progress bar below. |
| **Plan** | The timeline with milestones (formerly "Project plan", see below). |
| **Tasks** | All tasks of the project with milestone, employee, status, due date and effort. A click on the title opens the task. |
| **Times** | The target/actual comparison with the individual bookings per task, period and Excel export (see below). |
| **Settings** | The project's master data at a glance. **Edit project** opens it in master data → Projects, where you also change the status (pause, close). |

Old bookmarks to `#soll-ist` open the project page on the *Times* tab.

<!-- help: view.project -->
### Project plan
The **Plan** tab of the project page.

![Screenshot: Project plan / timeline](screenshots/projektplan.en.png)

Timeline per project: choose **customer** → choose **project**. Zoom **Week / Month / Quarter**, **Today** jumps to the current week, **History** shows the whole past. At the top you see the target date chip, the progress bar, a counter of overdue tasks and the next milestone. Tasks sit as cards under milestone flags 🏁; in the week view they can be dragged into another week (→ **Save**). **⬇ Excel export** exports the plan — with target date, progress, a risk column and the target date week marked in red in the timeline.

<!-- help: golive -->
### Target date, risk and progress
Each project can carry two dates: the **requested date** (what the customer wants) and the **planned target date** (committed). Set them in [Master data → Projects](#8-maintaining-master-data) via **Change target date…** or directly in the project plan via the **target date chip** in the header. If only the requested date is set, it is used as the reference date.

**Deriving deadlines.** Every milestone has a **weeks before target date** field (0 = target date week, negative = after, empty = not derived). Setting or moving the target date opens a preview:
- Milestones get *target date − weeks*; if that falls on a weekend or a (global) public holiday, the working day before is used.
- Tasks **without their own deadline** take the date of their milestone.
- When you **move** an existing target date, dates set by hand move by the same amount too (option *"Move dates set by hand by the same amount"*, on by default). This applies to milestones and to all open project tasks with a deadline — even without a milestone. Such rows are marked *moved along*. Without the option they stay.
- Derived and moved-along dates are pre-selected. Dates that would lie **in the past** are marked and never pre-selected.
- Done and deferred tasks are never touched, nor are tasks outside your visibility.
- Option *"Recalculate the day schedule of the affected employees"* (on by default): re-plans all open tasks of these employees by priority and deadline afterwards, so forecast and risk are correct right away.
- Option *"Email draft to the customer contact"* (shown when the planned target date changes and a contact with an email address exists): opens a draft in your mail client after applying.
- Nothing is written before **Apply**. If someone changed a date since the preview, it stays as it is and you get a notice.

The project plan also shows *"Derive n deadlines from target date"* as soon as tasks with a milestone have no deadline yet. When a task without a deadline is later assigned to a milestone — also by the AI — it takes the milestone date automatically (can be switched off under Admin → Projects & tasks).

How moves are recorded and announced is described under [Baseline and target date notifications](#baseline-and-target-date-notifications); how the risk of each task is assessed, under [Risk levels and project progress](#risk-levels-and-project-progress).

<!-- help: golive.baseline -->
### Baseline and target date notifications
**Baseline.** The first **planned** target date is frozen together with all milestone dates as the **baseline**. Later shifts appear as a deviation in working days: on the target date chip (*"+15 WD vs. baseline"*), on the milestone flags (*"+2 wk"*), in the target date dialog (*Baseline* column), in master data and in the Excel export. After an agreed plan change, **Reset baseline** in the target date dialog makes the current state the new reference.

**Notifications.** When the planned target date moves, the project lead and every employee with open tasks in the project get a notification at the bell (not the person who moved it). When a project's traffic light turns **red**, the bell notifies the project lead — once per change. A click opens the project plan of that project.

<!-- help: golive.risk -->
### Risk levels and project progress
**Risk.** Every open task gets a **forecast**: the later of its deadline and the last scheduled day of the [day schedule](#my-tasks). This yields one of four levels:

| Level | Meaning |
|---|---|
| **Target date at risk** | forecast is after the target date — the card carries the red **⚑ Target date** pill |
| **Milestone at risk** | overdue or after its own milestone date |
| **Requested date at risk** | before the planned but after the requested date |
| **Not assessable** | in the inbox, without deadline, without estimate or not fully scheduled |

Only the first level is shown on the card on purpose; the card's tooltip names every level, the target date chip's tooltip their counts. When you drag a card into another week it is re-assessed **immediately** — the pill appears or disappears, and the change line reports how many moves endanger the target date before you save. The target date week is marked in the grid with a dark line and the *Target date* flag — the line only turns **red** when tasks endanger the target date; the weeks after it are lightly tinted. The target date chip only shows a status when there is something to do: **⚠ Target date at risk** (as soon as one task endangers the target date) or **Watch closely** (milestone or requested-date risks, tasks that cannot be assessed, or less than 5 working days of buffer). When everything is on track, nothing is shown. The tooltip shows forecast, buffer and the count per level.

**Traffic light without target date.** A project without a date also gets a traffic light: **red** if a milestone is overdue and still has open tasks; **yellow** if tasks are overdue. **On track** as long as none of this applies. A missing estimate or assignee does not colour it here. For all projects, in addition: if more is distributed than the project budget allows, the light turns **red**; if the booked time of an open task exceeds its effort, at least **yellow**.

**Progress.** The bar shows **actual progress**: the actual hours of all tasks divided by their **forecast** (actual + remaining effort, see [Remaining effort](#remaining-effort-and-forecast)). Done tasks have no remaining effort and count fully; done tasks without booked time count with their effort. An overbooked open task shows as much progress as its remaining effort allows: if it has not been corrected it is 0 and the task looks finished until the assignee enters it. The vertical line is the **plan**: how much should be done today according to the day schedule or deadlines. Next to it is the lead or delay in percentage points; if the project is more than 10 points behind plan, bar and value turn red. Deferred tasks don't count, tasks without an estimate are listed. If no task has an estimate at all, progress is counted per task. You see the same bar in the master-data project list and in the target/actual view.

<!-- help: view.sollist -->
### Target/actual comparison
The **Times** tab of the project page. **From**, **To** and **⬇ Excel export** are in its header row.

**What the view is for:** At a glance it shows how much of the estimated effort (**Target**) is already used up by recorded time (**Actual**) — i.e. whether a project stays within budget or runs over it. It is meant for project control.

![Screenshot: Target/actual comparison](screenshots/sollist.en.png)

Compares estimated effort (**Target**) and tracked time (**Actual**) per project — on three levels: total project, per milestone (expandable) and per task. Over budget = red, close to budget (≥ 90 %) = yellow, otherwise green. Click a **task** to expand its individual bookings below it: date, employee, activity type, activity text and hours, including the bookings of its subtasks. A second click closes them again. **⬇ Excel export** lists all bookings of the project as a table. Use **From**/**To** (date picker) to narrow the period; the defaults are the day of the first time entry and today. Actual values, bookings and the export then only contain time from that period (the target stays the same).

<!-- help: view.birdview -->
### Portfolio
Reachable via the switcher in the header (crosshair icon, address `/#birdview`) — only with the *Portfolio overview* right (admins always have it).

![Screenshot: Portfolio](screenshots/portfolio.en.png)

Company-wide overview for the management meeting: **across the company**, regardless of which teams, locations or employees the user otherwise sees on the board. Only **open projects** (not closed and not paused) and their open tasks are shown.

- **Key figures:** *Open projects*, *Open tasks*, *Critical tasks*, *Projects at risk (red)*, *Projects to watch (yellow)* and *Unassigned (inbox)*. **Critical, red and yellow** are **quick filters**: one click restricts the lists below, a second click removes the filter.
- **Critical topics:** tasks at the **Target date at risk** level (forecast after target date, see [Target date, risk and progress](#target-date-risk-and-progress)) with customer, project, employee, priority and reason.
- **Projects:** traffic light (*At risk*, *Watch*, *On track*; also without a target date, see [Target date, risk and progress](#target-date-risk-and-progress)), progress, open and critical tasks and target date; sorted by traffic light, then customer and project.
- **Filters:** *Team*, *Location* and *Employee* narrow the whole view; the line *Filtered view* or *Company-wide* states what is shown. **Reset filters** restores everything.
- **Drill-down:** clicking a project opens a panel on the right with its tasks, sorted by risk level. Clicking a task opens the task dialog — **only if the task is visible to you**; otherwise it says *not in your board view (or archived)* and the short info is all you get. `Esc` closes the dialog first, then the panel.
- **Refresh** reloads the figures (as-of time at the top), **Excel** exports key figures, projects and critical topics with the same filters.

<!-- help: bulk.email -->
### Bulk email
☰ → **Status mail to staff**. Overview of open tasks per employee with an **✉️ Email** button per person; plus **📧 Create overdue mails**. Filter by status, customer and team.

**Status filter:** *New + In progress* (default), *Only new* or *Only in progress*. Customer and team narrow the list further.

<!-- help: bulk.actions -->
### Bulk actions (multi-select)
When you tick several cards via their checkbox, a bar appears at the bottom: *Set status*, *Set project*, **↯ Auto-dispatch** (planners and admins only) and **🗑 Delete** (only with the delete right).

| Action | Effect |
|---|---|
| *Set status* | Sets the chosen status (New, In progress, Done, Postponed) for all selected tasks. |
| *Set project* | Only active if all selected tasks belong to the **same customer** and that customer has projects. Assigns all selected tasks to the chosen project. |
| **↯ Auto-dispatch** | Distributes **only the selected** tasks. If employee planning is active, the *With/Without employee planning* window appears first. Unlike the auto-dispatch in the header, there is **no confirmation dialog** here; the result appears afterwards as a message, and the tasks show up directly on the board. |
| **🗑 Delete** | Asks for confirmation and deletes the selected tasks. Tasks with booked time cannot be deleted; *Archive* is the right way for those. |

**Errors on individual tasks:** If an action fails for some tasks, a message shows the count and the first reason. The selection is cleared anyway; the other tasks have been processed.

<!-- help: archive -->
### Archive
☰ → **Archive**. Search, **Archive completed older than 4 weeks** and **↩ Restore** per entry. Only **done** tasks can be archived: open tasks cannot be archived. In addition, the done tasks of a **completed project** are archived automatically eight weeks after the project was completed (see [Projects and phases](#projects-and-phases)). Archived tasks disappear from the board but stay reportable.

![Screenshot: Archive](screenshots/archiv.en.png)

<!-- help: briefing -->
### AI weekly briefing
☰ → **AI weekly briefing** shows your latest briefing: a summarizing text about the week (overdue, critical, due this week, capacity per employee, recommendations). Above it you always see when and how it was made: **Created on** date, time and *manual* or *automatic*. This line is also part of the text that **📋 Copy** puts on the clipboard.

**🔄 Regenerate** creates a new briefing **in the background**. You can close the window; when it is done the [bell](#bell-notifications) reports **Weekly briefing ready**, and a click opens it. If the AI is unreachable, the raw data is shown. Your last 10 briefings are kept, for 90 days at most; the newest one is displayed.

**For project leads:** if the selected person leads **active** projects, a section of its own is added: per project the traffic light, progress, target date, next milestone and tasks at risk with the colleague responsible, red projects first (the first 8 in detail). Planned, paused and completed projects are not included.

**Employee selection** (at the top of the dialog): *All* generates the briefing for the whole board. Choosing a person restricts tasks and capacity to that person; their name then no longer appears in every line. The briefing only uses tasks and employees you can see under the team and location visibility; people outside your view are not offered. The text field is read-only.

<!-- help: board.settings.briefing -->
### Have the weekly briefing created automatically
An administrator can switch on automatic creation for you. Your briefing is then created by itself on the selected weekdays at the start of the day (your start of work, otherwise the time set by the administrator), and the bell reports it. There is none on public holidays or during full-day absence. It covers your own tasks and, if you [lead projects](#ai-weekly-briefing), their status; without a linked employee it covers everything you can see.

Under account menu → **User settings** → **Weekly briefing** you pick the **Weekdays** (Monday to Friday) or go back with **Switch to manual**. Only an administrator can switch automatic creation on again.

**Recommendation:** at most 2 automatic briefings per week. If you only use the briefing on demand, manual is the better choice.

**Briefing not used:** if you open none of the automatic briefings for four weeks, the bell asks: *The briefing has not been used in recent weeks. … Set it to manual now?* **Yes** switches to manual. **No** keeps it automatic; the question only returns after another four weeks in which you neither open nor create a briefing.

<!-- help: import -->
### Import tasks (Excel/CSV)
☰ → **Import tasks (Excel/CSV)** imports an Excel file (`.xlsx`) or a CSV file, one task per row. See [Interfaces → Manual import](schnittstellen.md#3-manual-import-excel--csv).

![Screenshot: Import tasks (Excel/CSV)](screenshots/import-assistent.en.png)

**Input formats** (the preview checks them and marks errors in red):
- **Date:** `DD.MM.YY`, `DD.MM.YYYY` or `YYYY-MM-DD`. Invalid calendar dates such as 31.02. are rejected.
- **Priority:** Low, Medium, High, Critical (English low, medium, high, urgent, critical are accepted too). Empty gives *Medium*.
- **Effort:** hours as a number, with comma or point, optionally with “h” (e.g. `8`, `8,5`, `8.5 h`). Allowed are 0 to 2000. Entries such as “3 days” are rejected.
- **Title** is required. Rows without a title are skipped.

Faulty rows stay visible in the preview, are listed with the reason and are skipped on import.

<!-- help: orders -->
### Import order: turn e-mails and quotation into tasks
☰ → **Import order** turns the e-mail thread and the quotation of an order you have won into a checked task list. Administrators, planners and project leads see the menu item; project leads can only transfer into their own projects.

![Screenshot: Import order](screenshots/auftrag-einlesen.en.png)

1. **Files:** drag e-mails and quotation into the box or select them, or paste the thread under **Or paste text**. Readable formats are `.eml`, `.msg`, PDF, Word (`.docx`), Excel (`.xlsx`) and text. Attachments of an e-mail are unpacked too. The limits are 20 MB per file and 60 MB in total.
2. Choose the **use** of each file: **Commissioned quotation**, **Agreements** or **Store only**. The app suggests the latest quotation. If there are several versions, mark the one that was commissioned.
3. Enter **Customer** and **Project**. A new project name creates the project on transfer; the customer must already exist.
4. **Analyze.** You can close the window, the bell tells you when the preview is ready. The AI service that receives the content is named above the button.

Scanned or encrypted PDFs have no readable text and are marked as such; there is no text recognition. If AI is switched off, **Store files only** still stores the files with the project.

<!-- help: orders.review -->
### Import order: check the preview and the comparison
Nothing is created until you click **Create … tasks**. Title, description, hours and due date can be changed in the preview.

- **From the quotation:** one row per position, with the hours from the quotation. Days count as 8 h. The AI does not estimate hours.
- **Agreements on quoted positions** add to the description and due date of the position.
- **Agreed, but not in the quotation:** here you decide per row: **Task**, **Change request** (needs hours) or **Leave out**.
- Expanding a row shows the **source** with the original excerpt.

**Not preselected** are positions without hours (flat rate, licence, material), optional positions, positions found twice and everything marked **please check**. That mark means the excerpt, the hours or the date do not appear like this in the original text.

The **comparison** above the list sets the hours stated in the quotation against the total of the positions read and your selection. “not assigned” means the quotation states more hours than were read. If a section could not be analyzed, this is shown above the list; **Try again** repeats only that part.

**Set project budget to** enters the hours as the project budget (planners and administrators only). An existing budget is only replaced with the additional checkbox. Tasks that fit into the project budget are then released automatically.

All tasks go to the **Inbox**. Prices are not copied into tasks. Imports that are not transferred are deleted after 30 days.

<!-- help: orders.files -->
### Project files and the source of a task
The imported files are stored with the project: ☰ → **Master data** → **Projects**, section **Files**. You can download and delete them there. Only administrators, planners and the project lead can see them, because quotations contain prices.

A task created this way shows under **Source** in the task dialog which file and which page or e-mail it comes from. Only authorized users see the original excerpt and the link to the file.

---

<!-- help: stammdaten -->
## 8. Maintaining master data

☰ → **Master data** opens one dialog with a **fixed size** for all four areas — switching tabs at the top (customers/task types/participants/projects) never changes the width or height of the mask. On the left a grey overview panel (searchable for customers and projects, deliberately empty for task types/participants — a single field per record gives no meaningful list there), on the right the properties of the selected area. Here you maintain the foundations the board and the AI draw on. Administrators and users with the right *May maintain master data* can make changes.

![Screenshot: Master data — Projects](screenshots/stammdaten-projekte.en.png)

### Customers and contacts

![Screenshot: Master data, Customers tab](screenshots/stammdaten-kunden.en.png)

**Customers.** On the left the list (short name + customer number, where maintained) with a search field and **+ New customer**; clicking one shows exactly that record on the right, in three parts:

| Section | Content |
|---|---|
| **Address data** | Company name (editable here too), **Type** — *External (customer)* or *Internal (department)*: for an internal project, create the department as an internal entry (marked "internal" in the list) and assign the project to it; budget, traffic light and reports work as for customers —, customer number (**Cust. no. (ERP)** — mapping for the ticket interface), **Domains** (mail domains, comma-separated — the Outlook add-in identifies the customer from the sender address by them; **Domain history** shows the timeline), a color, the **address** (street, **address line 2**, ZIP, city, **state/region**, country — the two new fields also cover international addresses, e.g. a US state or a GB county) and **contact details** (phone, email, website). Its own **Save** button; **Delete customer** only appears when the customer is used nowhere (no task, no project, no e-mail match) — otherwise a hint is shown there instead. |
| **Deviating addresses** | Each address is its own card: label (e.g. "Delivery address") as the card's title, below it street, address line 2, ZIP, city, state/region, country. **+ Address**, each card with its own **Save** button and a delete ✕ in the header — freely deletable. |
| **Contacts** | Each person is their own card: first and last name in the card header, below it **salutation** (dropdown Mr/Ms/Mx — free text taken over from the ERP stays selectable as an extra entry), title, position, email, phone, mobile, address assignment and notes. **+ Contact**, each card with its own **Save** button. |

Exactly one address and one contact per customer can be marked **Primary** (switch *Main*). The primary contact is the pre-selection when a task has no contact of its own. **Active** (contacts): inactive contacts (left the company) are kept, but shown dimmed and not chosen as primary contact. An **ERP** badge shows that the entry comes from the source system and may be overwritten by the next sync.

<!-- help: stammdaten.locations -->
### Releasing customers by location
The **Location** field appears as soon as locations exist under Admin → Teams & locations.

- **On the customer:** *All locations* (default) or *Only certain locations* with a selection. Restricted customers show the location in the list on the left.
- **On a further address:** *Same as customer* (default) or narrower. Contacts assigned to an address follow it.
- **Removing a location from a customer:** addresses keep the remaining locations. If an address only applies to the removed location, change its location first.

The admin defines which locations you see (**See customers**). Customers of another location are missing from your lists, search, projects, import and suggestions. If you only see certain locations, you can only assign those.

**Deleting:** if a customer has addresses you cannot see, only an admin can delete it.

**Why can I not see a customer?** It is only released for other locations. If a message says that the customer exists at another location when you create or assign it, contact an admin. You can still edit a task that already belongs to such a customer: you see the customer name, project and the contact of this task, and they are kept when saving.

### Task types and participants
- **Task types** — freely definable task categories (max. 20 characters), selectable in the task dialog under *Task type*.
- **Participants** — names (max. 40 characters) selectable as chips in the task dialog. Renaming updates existing tasks.

Both are plain selection values; deleting one removes it from the selection.

### Projects and phases
**Projects.** On the left a searchable list of **all** projects of all customers, sorted by customer then project (customer as the main text, project name as a tag, below that progress bar, traffic light and target date) instead of the earlier "choose a customer first" — **+ Add project** lets you pick the customer and the **template** (*IT rollout*, *General* or *Empty*, see the [admin manual](admin-handbuch.en.md#project-templates-card)) right in the properties panel (the customer is fixed afterwards; the draft only appears on the left once saved). On the right: project name (renaming takes all tasks of the project along; the same name twice for one customer is not possible), customer (editable only for new projects), the **project status** (saved immediately): **Planned**, **Active**, **Paused** or **Closed**. *Paused* puts all open tasks on hold after a confirmation; they then no longer count towards capacity and workload, and the project has no traffic light and does not appear in the portfolio. Switching back to Active or Planned restores the tasks' previous status (unless you changed them yourself in the meantime). *Closed* asks if there are still open tasks and lists them: **Set open tasks to done**, **Put open tasks on hold** or **Cancel** (nothing changes). Closed projects stay in the list but dimmed. Eight weeks count from completion: after that, the **done** tasks of the project are archived automatically (open tasks stay on the board). Reopening the project cancels the countdown; completing it again starts a new one, **project lead**, a **contact person** of the customer (empty = the customer's primary contact), **requested date** and **planned target date** (button **Change target date…**, see [Target date, risk and progress](#target-date-risk-and-progress); directly editable for a new project) and the progress bar, below that the **phases** (formerly "milestones"): name, *Due by*, *Weeks before target date* (with a note whether the date follows the target date or was set by hand), *Description* and *AI keywords* (both used by the AI for assignment) — each phase carries a number that follows automatically when reordered (▲/▼). The **📋 Milestone template** button fills the default phases. The project's contact person appears in the project plan Excel and in the absence email draft.

<!-- help: stammdaten.project_budget -->
### Setting the project budget
☰ → **Master data** → **Projects**: in the section **Project budget and releases**, enter the total number of released hours in the field **Project budget**. As long as some of it is left, the app automatically releases new tasks of the project if their effort fits completely into the remainder. If the field is empty, every task has to be released individually. Only planners and administrators can change the project budget.

The table below shows the **total** and the part **of which not released** for each row:
- **Project budget** — the value you entered.
- **Distributed project budget** — hours of the tasks covered by the project budget. If change requests are among them, they are listed below as **of which change requests**.
- **Budget from change requests** — hours of marked [change requests](#marking-a-change-request) that are not covered by the project budget.
- **Over project budget** — hours of all other tasks that did not fit into the project budget. If no project budget is set, the row is called **Without project budget**. Hours stay in their row even after they have been released.
- **Left to distribute** — project budget minus distributed project budget. A red, negative value means that more has been distributed than the budget allows.

**Who sees the budget?** If your view is limited to your own tasks or your team, you only see the budget of projects you lead or in which you can see a task. Planners and people with the master data permission see all budgets.

All main tasks count, including completed and archived ones. Tasks that existed before budget releases were introduced count as distributed. If you release a task manually and its effort fits completely into the rest, it counts as distributed. If you enter a project budget later or raise it, tasks already released (oldest first) count as distributed as far as they fit completely. Waiting tasks are not released retroactively.

### Rights and visibility
> **Permissions:** **Employees/roles** are created **not** here but in the admin area (administrators only). The **time-tracking export** is reserved for admins. The admin grants further rights individually: **Planner** (auto-dispatch, planning and absences for others), **May delete tasks**, **May maintain master data** and **Read only** (then only own time entries, comments and absences are possible). Which tasks you may **take** (from the inbox, from colleagues) and **hand over** is set by the **assignment rights** the admin grants per team (and differently per user) — disallowed columns are greyed out in the dialog and dragging there is rejected. Putting your own tasks back into the inbox always works; moving tasks between two other people is reserved for planners. What you see on the board depends on the visibility level (own tasks only, own team, selected teams or everyone) an admin sets per team and per user. Details in the [Admin manual](admin-handbuch.md).

---

<!-- help: outlook -->
## 9. Outlook add-in

The Outlook add-in turns an e-mail into a task straight from Outlook — or attaches it to an existing task. It runs in **Outlook for Mac**, **Outlook on the web** and **Outlook for Windows** (new Outlook, Microsoft 365 subscription or perpetual version from 2021), with a Microsoft 365 or Outlook.com mailbox. In companies your admin sets it up and the button appears by itself. Otherwise they give you an installation file for you to [install](admin-handbuch.md#setting-up-and-deploying-the-outlook-add-in).

**Opening and signing in.** Open a mail → **Create task** (Plan and Dispatch) in the ribbon. The first time you sign in with your **Dispatcher credentials**. The sign-in is valid for your mailbox on all devices until you leave the add-in **unused for 90 days** or **change your password** — then simply sign in again.

**What you see when opening a mail.** The add-in first checks what the Dispatcher already knows about the mail:

| Display | Meaning | What you can do |
|---|---|---|
| **This email is already a task** | Someone has already taken over exactly this mail. | **Open in board** — no second task is created. |
| **Probably belongs to this task** | The subject contains the ticket number of a task, or the mail is part of the same mail thread. | **Attach as comment** (recommended) — or create a new task anyway. |
| **Belongs to a team you cannot see** | The task exists but lies outside your visibility. | Only the ticket number is shown — ask the responsible team if needed. |
| **Customer: …** | The customer a new task would get, and how it was recognized. | — |

**Creating a new task.**
- **Create task for me** — lands in your own column. Greyed out if no employee is assigned to your user.
- **Create task in inbox** — lands in the inbox and is distributed from there.

The subject becomes the title (without "RE:", "FW:", "[EXTERNAL]" …), the mail text the description, the sender the contact. In Outlook the mail gets the category **"Dispatcher"**. After creating, **Open in board** leads straight to the task dialog.

**Attaching as comment.** The mail appears as a comment on the task. If the task was **done**, it is set back to *In progress*; if it was **archived**, it is back on the board — a new mail means the customer has been in touch again.

**How the customer is recognized.** The Dispatcher looks in this order:
1. The mail belongs to an existing task → that task's customer.
2. The mail domain of the sender address — for a mail **forwarded internally** that of the **original sender**, for a mail **you sent** that of the **recipient**.
3. A labelled **customer number** ("Cust. no. 10042") or the **customer name** in the subject or text. For names of at least two words the legal form may be missing: "Muster Bau" finds "Muster Bau GmbH".
4. Name similarity of the domain and, if switched on, the AI — which delivers the customer a few seconds later.

If no customer was recognized, set it on the board. The Dispatcher then notes the domain; from the **second identical assignment** on it recognizes it automatically. Freemail providers (gmail.com, web.de …), your own company domain and all **blocked domains** (Admin → Integrations → Outlook, e.g. suppliers and partners) are never learned.

---

_Next: [AI features](ki-funktionen.md) · [Glossary](glossar.md) · back to the [overview](index.md)_
