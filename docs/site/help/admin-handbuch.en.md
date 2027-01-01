# Admin manual

The **admin area** (`/admin`, administrators only) holds the setup and configuration of the app. Reachable via the account menu (initials, top right) → **Admin area** or directly `/admin`.

> **Brand new here?** First follow the **[How it works → For admins](guide.html#admin)**: it holds the setup in the right order, a checklist before the first invitation and a welcome email to copy. This manual then explains every single field.

**Navigation:** The areas sit on the left in the grey panel, in five groups (Organization, Planning & budget, AI, Integrations, Operations). The selected area is highlighted; if it has several cards, they appear indented below it as sections — a click jumps there, and the highlight follows as you scroll. The panel stays put while you scroll. On narrow windows it becomes a horizontal bar.

Header on all tabs: the same header as on the board — logo (click takes you back to the board), the label **Administration**, the view switcher (Board, My tasks, Project plan, Target/actual, Workload, Portfolio; each button opens that view on the board) and the account menu (**Go to board**, **Help**, **Log out**). Search, customer search, filters and the board tools exist only on the board. Feedback appears as a green (ok) or red (error) bar at the bottom of the respective card.

**The tabs**
1. [Users](#1-users)
2. [Employees (dispatch roles)](#2-employees-dispatch-roles)
3. [Teams & Locations](#3-teams--locations)
4. [Absence](#4-absence)
5. [Budget & time](#5-budget--time)
6. [Projects & tasks](#6-projects--tasks)
7. [AI Settings](#7-ai-settings)
8. [AI Skills (prompts)](#8-ai-skills-prompts)
   - [8a. AI Agent](#8a-ai-agent)
9. [Integrations](#9-integrations)
10. [API Docs](#10-api-docs) *(collapsible section in "Integrations")*
11. [Appearance](#11-appearance)
12. [Reports](#12-reports)
13. [Backup & Database](#13-backup--database)

> **Deep links:** individual tabs can be opened directly, e.g. `/admin#ai` (AI), `/admin#absence` (Absence), `/admin#hubspot` (Integrations). Older addresses redirect: `/admin#milestones` opens *Projects & tasks*, `/admin#settings` *Budget & time*. `/admin#system` opens *Appearance*.

---

<!-- help: admin.users -->
## 1. Users

Manages the **login accounts**. (Not to be confused with *employees* — those are the board columns/roles, see tab 2.)

![Screenshot: Admin — Users](screenshots/admin-benutzer.en.png)

- **List on the left** — all accounts with username and below it *Admin/User · linked employee* (plus "read only" where set). A **green dot** means active in the last 10 minutes (with "n min ago"). A click opens the account on the right; the arrow keys move through the list. A blue dot marks unsaved changes — selecting another account then asks whether to discard them.
- **+ New user** — opens an empty form. *Username* and *Start password* are required; the user must change the password at first sign-in. **Cancel** (top right and next to *Create user*) discards the new user (asking first if you have already entered something). Rights and visibility can be set right away.
- **Save** (bottom right) — saves all groups of the displayed account at once.
- **Delete** (top right) — removes the account after confirmation, including settings, notices, AI inputs and sign-in history. Tasks, comments and time entries stay. Not shown on your own account.
- **Remove profile picture** (top right, only if the user has uploaded one) — deletes the user's profile picture after confirmation. Only the user can upload a picture and share it with colleagues (user settings).

**Groups in the form:**
- **Access** — *Username*, *New start password* (fill in only to reset, empty = unchanged; the user must change it at the next sign-in, all their devices and add-in tokens are signed out) and *Admin rights*. The last admin cannot be demoted.
- **Employee link** — links the account to a dispatch role. Basis for "My tasks" in the iOS app, the pre-fill in time tracking, team rights and assignment rights. *"— no link —"* = none.
- **Visibility** and **Rights** — see below. For admins both groups are locked (admins always see everything and have all rights).
- **Weekly briefing** — *manual* or *automatic* with weekdays, see [Weekly briefing per user](#weekly-briefing-per-user).
- **Sign-ins** — below the form, the account's latest sign-ins with time, success/failure, IP and browser.

<!-- help: admin.users.invite -->
### Email invitation and two factors
- **Send an invitation link by email instead of a start password** (under *New user*): needs the user's *Email* and a configured mail account. The user sets the password; the link works once, for 72 hours.
- **Send invitation link** (existing account): sends a new link and voids the older one. Changing the email address voids open links.
- **Reset two factors:** for users who lost phone and recovery codes. For the last admin, on the server: `docker compose exec -u app dispatcher python3 twofa.py <username>`.

<!-- help: admin.users.briefing -->
### Weekly briefing per user
In the **Weekly briefing** group of the user form, *Creation* sets how this user's AI weekly briefing is made:
- **manual – on demand** (default): the user creates it via ☰ → AI weekly briefing.
- **automatic – at the start of the day**: the [weekly briefing agent](#weekly-briefing-agent) creates it on the selected *Weekdays* (Monday to Friday). Users can change the days in their user settings and switch back to manual there; only an admin can switch it on.

**Recommendation:** at most 2 automatic briefings per week, because each one costs an AI call. From the third day on a note appears, nothing is blocked. If a user mostly creates briefings themselves, the form recommends *manual*. If they open none for four weeks, the bell asks them whether to switch to manual.

<!-- help: admin.mail -->
### Set up sending email
The *Sending email* card under Admin → Users is used only for invitations and *Forgot your password?* (the button appears on the sign-in page once everything is set up); task and customer emails still open your mail program. Dispatcher only sends, it does not read a mailbox.

Choose **Send via** first; then only the matching fields appear. Exactly one way is active at a time, and a change applies after **Save**. The entries of the other ways stay saved.

| Send via | You need |
|---|---|
| *Microsoft 365* | app registration in Entra ID and a sender mailbox |
| *Gmail / Google Workspace* | Gmail address and app password |
| *Other mail server (SMTP)* | access data of the outgoing mail server |
| *No email* | nothing; the invitation link and *Forgot your password?* are off |

For every way: *Public address of the app* is the address the links point to. **Send test email** saves the entries and sends an email right away; if it fails, the reason is shown below the buttons.

<!-- help: admin.mail.gmail -->
### Send via Gmail
The steps are also shown right in the Gmail area, with links to the Google pages.

1. Turn on **2-Step Verification** in the Google account under *Security* (`myaccount.google.com/security`).
2. Create an **app password** at `myaccount.google.com/apppasswords`, named e.g. “Plan and Dispatch”. Google does not accept the normal account password. If the page is missing, 2-Step Verification is still off, or the Google Workspace administrator has blocked app passwords.
3. Enter *Gmail address* and the 16-character *App password*; spaces in the app password do not matter. The address is also the sender.
4. **Save**, then **Send test email**. If the test email reports that the sign-in to the mail server was rejected, the app password is wrong or the account password was entered.

If you change the password of the Google account, the app password expires and has to be created again.

<!-- help: admin.mail.smtp -->
### Send via SMTP (other mail provider)
Your mail provider lists the details under “outgoing mail server”: *SMTP server*, *Encryption*, *Port*, *Sender address*, *User name* and *Password*.
- **Encryption:** *STARTTLS* (usually port 587) or *SSL/TLS* (usually port 465). *None* works only without sign-in, for example for an internal mail server on port 25; a password is never sent unencrypted. The usual port changes along with the encryption.
- The server's **certificate** must be valid; a self-signed one is rejected.
- If you change the server or user name, you have to **enter the password again**. That way it never goes to a wrong server.
- IMAP details are not needed: IMAP is only for receiving.

<!-- help: admin.m365.mailboxes -->
### Microsoft 365: Which mailboxes you need
| For | Recommendation |
|---|---|
| **Sender of the emails** (invitation, password link) | A **shared mailbox**, e.g. `dispatcher@company.com`. It needs no licence up to 50 GB, and nobody signs in to it. |
| **Admin account in Dispatcher** | The **real, personal address** of the person who administers it. The link from *Forgot your password?* goes there. |
| **Employees' calendars** | Their existing mailboxes, see [Connect a mailbox per user](#microsoft-365-connect-a-mailbox-per-user). |

- **No made-up address:** Microsoft only sends from a mailbox that really exists. With a made-up address on the admin account, no password link would arrive either.
- **No separate admin user** in the domain controller or in Exchange: Dispatcher signs in through the app registration, not as a person. An admin user would have unnecessary rights, a password that expires and often a licence.
- **Create a second admin account** in Dispatcher for another person so you cannot lock yourselves out.
- **Exchange on premises linked with Microsoft 365 (hybrid):** create the shared mailbox in the on-premises Exchange admin center; it is synchronised.
- **Only an on-premises Exchange server without Microsoft 365:** this way does not work then. Use *Other mail server (SMTP)*; calendars cannot be connected.

<!-- help: admin.mail.m365 -->
### Microsoft 365: Sending step by step
Easiest is to have a Microsoft 365 *Global Administrator* set this up. Otherwise you need *Exchange Administrator* (step 1), *Cloud Application Administrator* (step 2 and consents) and, for step 3, the Exchange role group *Organization Management*. Microsoft occasionally renames menus.

**Step 1: Create the sender mailbox**
1. Open `admin.microsoft.com` → *Teams & groups* → *Shared mailboxes*.
2. *Add a shared mailbox*: name “Plan and Dispatch”, address `dispatcher@company.com`. Members are only needed if someone should read replies.
3. Sign-in for this account stays **blocked**; that is how Microsoft creates it.

**Step 2: Register the app**
1. Open `entra.microsoft.com` → *App registrations* → *New registration*.
2. Name “Plan and Dispatch”, account type **Single tenant only**. Leave the redirect URI empty. *Register*.
3. On the *Overview* page copy: **Application (client) ID** and **Directory (tenant) ID**.
4. *Certificates & secrets* → *Client secrets* → *New client secret*. Lifetime at most 24 months, Microsoft recommends less than 12. Copy the **Value** column right away, not the *Secret ID*; the value is visible only once.
5. Put the expiry date in your calendar. After that a new secret has to go into Dispatcher.
6. Back to the start page → *Enterprise applications* → “Plan and Dispatch” → copy the **Object ID**. The object ID under *App registrations* is a different one and does not work.

**Step 3: Right to send for this mailbox only**

Do **not** grant the application permission `Mail.Send` in Entra ID: it would apply to all mailboxes and cancel the restriction. If it has already been granted, remove it there. Use PowerShell instead, with the values from step 2:

```powershell
Install-Module ExchangeOnlineManagement      # first time only
Connect-ExchangeOnline
New-ServicePrincipal -AppId <application ID> -ObjectId <object ID> -DisplayName "Plan and Dispatch"
New-ManagementScope -Name "Dispatcher sender" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'dispatcher@company.com'"
New-ManagementRoleAssignment -App <application ID> -Role "Application Mail.Send" -CustomResourceScope "Dispatcher sender"
Test-ServicePrincipalAuthorization -Identity <application ID> -Resource dispatcher@company.com
```

For `Application Mail.Send` the last command must show `True` in the *InScope* column. Tested with another address it must show `False`.

**Step 4: Enter it in Dispatcher**
1. Admin → Users → *Sending email* → send via *Microsoft 365*.
2. Enter *Directory (tenant) ID*, *Application (client) ID*, *Client secret* (the **Value**) and `dispatcher@company.com` as *Sender mailbox*. Hover over a field to see where its value comes from.
3. *Public address of the app*: the address your users open Dispatcher with.
4. **Send test email** (saves first). After step 3 it can take up to two hours until Microsoft applies the right.
5. Admin → Users → your admin account: enter your personal address under *Email*.

After restoring a backup on a server with a different `SECRET_KEY`, enter the secret or mail password as well as the AI key and HubSpot token again; users with two factors sign in with a recovery code or get reset.

<!-- help: admin.m365.users -->
### Microsoft 365: Connect a mailbox per user
What gets connected is the **calendar** of the mailbox, read only. Dispatcher does not read emails; invitations and password links always come from the sender mailbox. Step 2 (register the app) and step 4 (save the entries) from [Sending step by step](#microsoft-365-sending-step-by-step) must be done. If you send email another way, still choose *Microsoft 365* once, save and then switch back.

| | **Central** | **Employee connects** |
|---|---|---|
| Who sets it up | the admin for everyone | each person, once |
| Needed | group and PowerShell | public https address of the app |
| Suits | a fixed team where everyone takes part | voluntary use, a few people |

**Recommendation:** *Central* if all planned employees should take part. Involve data protection and the works council first.

**For both ways: match user and mailbox**
1. Admin → Employees: enter the *Email* of the mailbox for each person.
2. Admin → Users: on the person's account choose this employee under *Employee (board column)*. Only then do they see their calendar.

**Way A: Central, by the admin**
1. Create a group and add the people **directly**; members of nested groups do not count. Do **not** grant the application permission `Calendars.Read` in Entra ID, it would apply to all mailboxes.

```powershell
Connect-ExchangeOnline
New-DistributionGroup -Name "Dispatcher calendars" -Type Security
Add-DistributionGroupMember -Identity "Dispatcher calendars" -Member employee@company.com   # per person
$group = (Get-DistributionGroup "Dispatcher calendars").DistinguishedName
New-ManagementScope -Name "Dispatcher calendars" -RecipientRestrictionFilter "MemberOfGroup -eq '$group'"
New-ManagementRoleAssignment -App <application ID> -Role "Application Calendars.Read" -CustomResourceScope "Dispatcher calendars"
Test-ServicePrincipalAuthorization -Identity <application ID> -Resource employee@company.com
```

   If PowerShell reports that the app is unknown, `New-ServicePrincipal` from step 3 of sending is missing.
2. Admin → Absence → **Calendars**: tick *Central (Microsoft 365)* and, in the table, *Central* for each person. *Save*.
3. *Fetch now*. The column *Connection and last fetch* then shows the time. If it fails, wait up to two hours and repeat.
4. New person: add to the group, enter the email, tick *Central*. When someone leaves: remove them from the group and clear the tick.

**Way B: Employee connects**

Once, by the admin:
1. Admin → Absence → **Calendars**: tick *Employee connects (Microsoft 365)*, in the table *Connects* for each person, *Save*. The card now shows the **redirect URI**; copy it.
2. Entra ID → *App registrations* → “Plan and Dispatch” → *Authentication* → *Add Redirect URI* → **Web** → paste the address exactly → *Configure*.
3. *API permissions* → *Add a permission* → *Microsoft Graph* → **Delegated permissions** → `Calendars.Read` → add. Then *Grant admin consent*, otherwise Microsoft may ask each user for an approval, depending on your company's settings.

Then each employee, takes about a minute:
1. In Dispatcher click your account at the top right → **User settings** → **Connect calendar**.
2. Click **Connect Microsoft 365**, choose the company account and accept the request.
3. “Calendar connected.” appears; the appointments are under *My tasks → Calendar*. *Disconnect* ends the connection at any time.

How appointments affect planning is described under [Appointments and planning buffer](#appointments-and-planning-buffer).

<!-- help: admin.m365.errors -->
### Microsoft 365: Error messages
| Message | Cause and remedy |
|---|---|
| `AADSTS7000215` | Wrong client secret: usually the *Secret ID* was copied instead of the **Value**. Create a new secret. |
| `AADSTS7000222` | Client secret expired. Create a new one and enter it. |
| `AADSTS700016` | Application ID wrong or from another tenant. |
| `AADSTS90002` | Directory ID wrong. |
| `AADSTS50011` | The redirect URI in Entra ID does not exactly match the one on the *Calendars* card. |
| `AADSTS65001`, `AADSTS90094` | Consent missing: *Grant admin consent*. |
| `ErrorAccessDenied` | The right in Exchange Online is missing, does not cover this mailbox or is less than two hours old. Check with `Test-ServicePrincipalAuthorization`. |
| `ErrorInvalidUser`, `ResourceNotFound` | The mailbox does not exist, or the address differs from the sign-in name (UPN). Then enter the sign-in name. |
| “Email address missing” or *Central* is greyed out | The employee has no email address. |

<!-- help: admin.visibility -->
### Visibility and rights
Defines which employees (columns) a user sees and what else they may do.
- **Visibility and assignment** *(since v2.170)* — by default, what the linked employee's team defines applies (see [Team rights](#team-rights)); the selection shows the inherited value ("As team "Support": Own team").
  - *Visibility level:* a different level — *Own tasks only*, *Own team*, *Own team and these teams* (with selection) or *Everyone* — replaces the team value for this user, narrower or wider.
  - *Assignment rights:* *As team* or *Own rights* with the same matrix as on the team. Without an employee link, the levels "own/team" and the assignment rights do not apply (there is no own column).
- **Additional restriction (teams/locations)** — optional checkbox lists. Checked = only these employees (**OR logic**: team **or** location granted ⇒ visible), **in addition** to the level — only what both allow is visible. Nothing checked = no additional restriction. The **Inbox** is always visible; **admins always see everything**.
- **See customers** *(since v2.223)* — which customers, addresses, contacts and projects the user sees: *All locations* (default), *Own location* (that of the linked employee) or *Selected locations*. Customers [released for all locations](user-handbuch.en.md#releasing-customers-by-location) are visible to everyone. The setting is independent of the visible employees; *Planner* and *May maintain master data* do not lift it. A project lead also needs the customer's location. The portfolio overview stays company-wide.
- The former *foreign entries (app/web)* setting is now the level *Own tasks only*; existing checkboxes were carried over during the update.

**Rights** group — individual checkboxes, admins always have them:
- *May maintain master data* — create/edit customers, task types, participants, projects and milestones.
- *Planner* *(since v2.162)* — AI/auto-dispatch (board, multi-selection, iOS app), planner notices in the bell ("N tasks waiting for manual planning", agent errors), recalculating plans and entering absences **for other** employees, all overbooking approvals. Planners are exempt from the reassignment lock. **Without the planner right the auto-dispatch button is hidden.**
- *Portfolio overview* *(since v2.168)* — allows the **Portfolio** view (key figures, critical topics and projects of the **whole company**, filterable by team, location and employee) including the Excel export. Portfolio is the only company-wide view and therefore ignores team/location visibility; individual tasks still open only if the user may see them. The flag is also part of the config export/import.
- *May delete tasks* — otherwise admins only. Tasks with booked time still cannot be deleted (archive them).
- *Read only* — the user sees the board but cannot create, change, move or import anything. Own time entries, comments, own absences and personal settings remain possible. An email attached through the Outlook add-in is saved as a comment and does not reopen a completed task.

> Enforcement happens server-side and applies to browser **and** app.

---

<!-- help: admin.employees -->
## 2. Employees (dispatch roles)

Creates the **board columns** — each employee is a role/column. Name and email are used for mail drafts, the skills as context for the AI dispatch.

![Screenshot: Admin — Employees](screenshots/admin-mitarbeiter.en.png)

- **List on the left** — every employee with a color dot, the name and below it *role key · team · weekly hours*. A click opens the employee on the right; the arrow keys move through the list. A blue dot marks unsaved changes — choosing another employee then asks whether to discard them.
- **+ New employee** — new role with a free *role key* (e.g. `ma03`). The key is required and must not be in use yet. **Cancel** discards the new employee.
- **Save** (bottom right) — saves the employee shown.
- **Remove** (top right) — deletes the employee immediately after confirmation; its board column disappears.

### Fields per employee

**Per employee (fields)** — grouped in the form as *Person* (name, email, color), *Organization* (team, location, CRM/ERP username), *Capacity* (weekly hours, buffer, working hours, working days) and *AI profile* (skills, skill tags):

| Field | Meaning |
|---|---|
| *Name* | First and last name (for mail drafts). |
| *Email* | Recipient address of the status mails. |
| *Team* | Team assignment (dropdown, from tab 3). |
| *Location* | Location assignment (dropdown, from tab 3). |
| *Assignment rights* | Since v2.170 these live on the **team** (tab 3 → *Rights…*) and optionally on the **user**. The former *reassignment lock* checkbox on the employee was carried over to the user rights "take from the inbox only" during the update. |
| *CRM/ERP username* | Matching field for ERP/HubSpot assignment (e.g. the login in the external system). If an incoming ticket matches, it lands directly in this column instead of the inbox. |
| *Weekly hours* | Available hours per week (0–60). Basis for workload, the auto-dispatch capacity check **and the capacity in the board column header**. Without an entry that column shows a "—"; if **nobody** has an entry, the display is omitted entirely. |
| *Buffer %* | Share for administration/other (0–90). Subtracted from the weekly hours before the workload is calculated. |
| *Work from / until* | Working hours (HH:MM), both or neither. Only determines the **AI agent's** operating window (section 6a); capacity calculation stays day-based. Empty = the agent's default window. |
| *Working days* | Seven toggles Mon–Sun: on which days the weekly hours fall. **Nothing selected means Mon–Fri.** Weekly hours say *how much*, working days say *on which days*. Relevant only for which days an absence costs — total capacity does not change. |
| *Color* | Column color on the board. Without its own color the team color applies, otherwise grey. The ✕ removes the color. |
| *Profile / skills* | Free-text description of competencies — context for the AI dispatch prompt. Linked users can **append** new skills themselves in their user settings (comma-separated, at the end); only you can change or delete entries. |
| *Skill tags* | Comma-separated keywords (e.g. `sql, migration, dms`). **Pre-filter** for auto-dispatch with many employees (see [AI features](ki-funktionen.md)). |

Non-standard roles carry **Remove** at the top right and are thus deletable.

---

<!-- help: admin.org -->
## 3. Teams & Locations

Groups employees into teams and locations. Appearance lives in the [Appearance](#11-appearance) tab, the budget rules under [Budget & time](#5-budget--time).

![Screenshot: Admin — Teams & Locations](screenshots/admin-teams.en.png)

### "Teams" card
Per team: **Team name**, **Color** (✕ removes it), **Logo…** (upload; downscaled small and saved **immediately**), **Remove logo**, **Rights…**, ✕ **Remove**. **+ Add team**. A team logo appears in the board column header and in the task dialog instead of the team name.

<!-- help: admin.team_rights -->
### Team rights
**Rights…** *(saves immediately)* applies to all users whose linked employee is in this team. Both can be set differently on the user ([Visibility and rights](#visibility-and-rights)); planners and admins may always do everything.

**What do members see?** — one of four levels. The inbox is always visible.

| Level | Visible |
|---|---|
| *Own tasks only* | the own column |
| *Own team* | + all members of the team and employees without a team |
| *Own team and these teams* | + the members of the selected teams |
| *Everyone* (default) | all employees |

**Assigning tasks** *(since v2.170)* — what members may do with tasks they can see. Columns: *In own team* / *Other teams* (employees without a team count as "other"):

| Row | Meaning |
|---|---|
| *Take from the inbox* | pull a task from the inbox into the own column |
| *Take from colleagues* | move a colleague's task into the own column |
| *Hand over to colleagues* | give one of the own tasks to a colleague — including creating a new task directly for them |

Always allowed: putting own tasks back into the inbox and creating new tasks in the inbox or for oneself. **Moving tasks between two other people** (also inbox → colleague or colleague → inbox) is reserved for **planners** and admins. Disallowed targets are greyed out in the task dialog and dragging there is rejected; Excel import and AI intake put such tasks into the inbox. Default after the update: everything checked (as before); a former *reassignment lock* became "take from the inbox only".

### "Locations" card
Per location: name (e.g. "Berlin"), color, **Logo…**/**Remove logo**, ✕. **+ Add location**. Location logos appear in the board column header, the task dialog and the header of the Excel exports. A location can only be deleted once no customer, address or user has it entered as a release.

**Save teams & locations** commits names and colors of all rows (logos are already saved on upload).

---

<!-- help: admin.absence -->
## 4. Absence

Here you record and manage **absences** of all employees — they lower capacity. Employees report their own absence on the board (☰ → **Report absence**); this tab is the management list across all periods.

![Screenshot: Admin — Absence](screenshots/admin-abwesenheit.en.png)

### 4.1 Absences

An absence is reported in **one** place: on the board via ☰ → **Report absence** (where the app also checks which tasks are affected). The **Report absence …** button in the "Absences" card opens exactly this dialog on the board; the buttons in "My tasks", the calendar and the workload view lead there too. Fields of the dialog:

| Field | Meaning |
|---|---|
| *Employee* | Whose absence is recorded. Employees may report their own, admins may report for everyone. |
| *Type* | Holiday, sick, training, other. |
| *From* / *To* | Period including both days. A single day: set both the same. |
| *Start* | “full day” or “from midday” — the **first** day then counts as half. |
| *End* | “full day” or “until midday” — the **last** day then counts as half. |
| *Note* | Free text, shown in the list. |

The "Recorded absences" card shows every recorded absence with the column **Working days** — the amount by which capacity drops. It respects the employee's working days: someone working Mon–Wed loses nothing to an absence on a Thursday.

**Where an absence takes effect:** the capacity pill in the board column header, the workload view, “My tasks”, the AI weekly briefing and automatic dispatching — everywhere by the same amount. Someone who is away no longer gets work assigned by the AI.

**Three limits worth knowing:**

- **You maintain public holidays yourself** (the "Public holidays" card below the absence list, details in the table below): "Create statutory holidays" calculates the holidays of a German state for one year, and you choose the location they apply to (empty = all). Afterwards every entry can be deleted or added — municipality-dependent holidays (e.g. Assumption Day in Bavaria), bridge days and company holidays are not included. A holiday is a whole day off and is not counted twice inside an absence. Without entries, planning calculates with full capacity as before.

**"Public holidays" card — fields:**

| Field | Input | Effect |
|---|---|---|
| *Year* | Number 2000–2100 | Selects the year; the list reloads on change. |
| *Applies to* | *All locations* or one location | Limits the holiday to employees of that location (capacity). |
| *State* | Selection | Template for **Create statutory holidays**. |
| *Create statutory holidays* | Button | Creates the holidays of the state for the year. Existing ones stay; the message says how many were created and how many were already there. |
| *Date* | Date | Required for an own entry. |
| *Name* | Text, max. 100 characters | Required for an own entry; appears in the holiday list. |
| *Add entry* | Button | Saves date and name. Without both, the card says what is missing. |
| List | Delete per entry | Removes the holiday; capacity goes up again. |

- **Without maintained weekly hours an absence has no effect on planning** — there is no capacity to subtract from.
- **An absence does not move due dates by itself.** It lowers capacity; what happens to the affected tasks is decided in the action list (4.2).

<!-- help: admin.calendars -->
### Personal calendars (Microsoft 365, Google)
The **Calendars** card (Admin → Absence) shows appointments from the employees' personal calendars in "My tasks → Calendar" and, if you like, includes them in planning. You decide which types are allowed; all are off at first.

| Type | What it needs |
|---|---|
| *Central (Microsoft 365)* | The entries under Users → *Sending email*, send via *Microsoft 365* (save; sending another way afterwards is fine), the right to read in Exchange Online (below), an email address on the employee and the checkbox *Central*. The employee does not have to do anything. |
| *Employee connects (Microsoft 365)* | The same app registration, a public **https** address of the app, and in Entra ID the *redirect URI* shown on the card (platform *Web*) and the **delegated** permission `Calendars.Read`. |
| *Google by link* | The employee enters the "secret address in iCal format". Google company accounts may block this address. |

For each employee the table holds the allowed types, whether the calendar counts for **Planning**, a different **Buffer** rule, and the connection with its last fetch. *Disconnect* removes a connection, *Fetch now* gets the appointments right away; otherwise this happens every 15 minutes (7 days back to 60 days ahead). **When you switch a type off, its credentials and appointments are deleted.**

**Who sees what:** the person, planners and admins see the subject, colleagues only "Busy". For private appointments only the person sees the subject. The app never stores content, location or participants. Clear the use with data protection and the works council beforehand.

**Setup:** step by step for both Microsoft ways under [Microsoft 365: Connect a mailbox per user](#microsoft-365-connect-a-mailbox-per-user).

<!-- help: admin.calendars.buffer -->
### Appointments and planning buffer
With **Take appointments into account in planning**, appointments reduce capacity in the column header, workload, AI distribution and day planning. Only time within working hours counts (7:00 to 19:00 if none are maintained), overlaps count once, and at most one working day per day. For Microsoft, "Busy" and "Out of office" count, "Tentative" does not; for Google, everything entered as "Busy".

- **Take appointments from the buffer first** (default): only what exceeds the buffer reduces plannable time. Example: 8-hour day with a 20% buffer (6.4 h plannable): 1 h of appointments → still 6.4 h, 3 h → 5.0 h.
- **Deduct appointments in addition to the buffer:** 3 h of appointments → 3.4 h.

**Preview buffer** shows both rules per employee with the real appointments of the next 4 weeks, without changing anything. Appointments never move tasks by themselves; overbooked days are marked in the calendar.

<!-- help: absence.conflicts -->
### 4.2 Sort out affected tasks (action list)

Every row of the list has a **Sort out tasks** button. It opens the board with the **action list** for that absence — the same one that opens on the board right after saving an absence when tasks are affected.

The list shows every open task of the person that falls due on a day of absence: ticket number, title, customer, the first two lines of the description, next step, due date and effort. One decision per row:

| Decision | Effect |
|---|---|
| *Ignore* | Nothing is written — the bottleneck stays on purpose. |
| *Move* | New due date, preset to the **first free working day** after the absence (following the employee's working days and taking further absences into account). Editable, never before today. |
| *Reassign* | Employee choice with **free capacity** — the same figure as the column header, minus what the list already reassigns. “Inbox” can be chosen too. |

**Apply decisions** writes everything at once and then opens an **email draft to the employee** listing all moved and handed-over tasks. You write to the customers yourself: at the end of the draft, each affected customer is listed with their **contact** from the customer master data (name, email, phone) — the project's contact if one is chosen there (master data → Projects), otherwise the customer's primary contact — the draft itself goes only to the employee, with no customer address in Cc. Customers without a maintained contact get no line.

If someone else changed, completed or archived a task in the meantime, it is **not overwritten**; the list names it with the reason. Every change appears in the task's activity log under your name.

> The former **bulk shifter** (“all tasks by X weeks”) was removed in v2.139 — the action list replaces it with one decision per task.

### "Custom absence types" card
**Custom absence types** add to vacation, sick, training and other, comma-separated (e.g. parental leave). A type in use is kept. Save with **Save** in the card.

---

<!-- help: admin.budget -->
## 5. Budget & time

Budget rules and time tracking settings in the admin area: when a reason is required, whether time can be booked without budget release, which activity types exist and which months are locked.

![Screenshot: Admin — Budget & time](screenshots/admin-budget.en.png)

<!-- help: admin.system.budget -->
### "Budget rules" card
- **Require reason for overruns above … %** (`time_budget_pct`, 0–500, step 5). If tracked time exceeds the estimated budget above this threshold, a reason is required when saving. **0 %** = every overrun requires a reason. Tasks without an estimate are not checked. **Save**.

<!-- help: admin.system.unreleased -->
### Time tracking without budget release
In the same card, **Time tracking without budget release** (`time_unreleased_mode`) determines what applies to tasks whose budget has not been released:
- **Not possible (default)** (`block`) — no time can be tracked. Existing entries can still be corrected, shortened and deleted.
- **Possible, with a notice when saving** (`warn`) — the time is saved and the app points it out.
- **Always possible** (`allow`) — no restriction.

The setting also applies to subtasks (the main task counts) and to bookings via MCP. It only applies to project tasks: ad-hoc tasks (e.g. from tickets) and tasks without a project are always bookable; whatever exceeds the budget there appears in the budget clarification (see user handbook). When the feature was introduced, all existing tasks were taken over as released. Who may release budgets is described in the [user manual](user-handbuch.en.md#releasing-the-budget).

<!-- help: admin.system.planning -->
### "Planning period" card
- **Calculate workload for** (`dispatch_default_days`, 1 to 12 weeks, default 2 weeks) sets how far ahead the capacity calculation looks, counted from today. The value applies to all users and controls three things together, so that the same figure appears everywhere:
  - the hours in the **column header** of the board and in the group bar,
  - **auto-dispatch**, including the AI agent and the import. If a task is due later, the distribution looks ahead to that date; without a due date it counts up to the end of the period,
  - the capacity section of the **weekly briefing**.
- **Short or long?** One week shows bottlenecks at once but fluctuates a lot, and the distribution leaves more in the inbox. From six weeks on, an overload next week hardly shows, and the distribution assigns more generously.
- **More than 8 weeks:** appointments from personal calendars are only read 60 days ahead. Beyond that, capacity looks slightly too high.
- If a value in **days** from an earlier version is still shown here, it stays valid. Whole weeks are the better choice: capacity is counted by the week, otherwise people look freer than they are.
- **Critical and high tasks start within (working days)** (`prio_schedule_days`, 1–30, default 2). If such a task starts later, the app replans the column of that person in the background; otherwise the plan stays unchanged.

The workload view and "My tasks" calculate per calendar week and do not depend on this setting. After a change, the figures in all column headers jump, so it is best to tell your team beforehand.

<!-- help: admin.system.lists -->
### "Activity types & time" card
The card contains:
- **Activity types** (default: Billable, Warranty, Hotline). For each type, **counts against budget** decides whether its time uses up the task budget. Time of a type without the tick (e.g. warranty, goodwill) never triggers the budget check. **+ Activity type** adds one. Renaming takes existing time entries along. A type with time entries is *in use* and cannot be removed.
- **Activity type for "set to warranty"** is where the overbooking review moves or splits time to.
- **Hours per person-day** (default 8) converts figures in days into hours, e.g. when reading in an order.

<!-- help: admin.system.month_lock -->
### "Time tracking months" card
Here you see every month with its status and lock it, for example after invoicing. ☰ → **Time report** provides the figures for the invoice.

![Screenshot: Admin — Time tracking months](screenshots/admin-monate.en.png)

The overview is grouped by year, newest first. It starts with the first month in which time was booked and ends with the current one. Next to the year you see how many months are locked; click it to expand or collapse.
- **Booked** and **Entries** show how many hours and bookings fall into the month.
- **Status** is **Open** or **Locked**.
- **Lock** and **Unlock** in the row take effect immediately, no further saving needed.

With the field and **+ Lock month** you can also lock a month that is not in the list, such as a future one.

Time in a locked month can no longer be created, changed or deleted, on any channel (web, app, MCP). The budget clarification does not switch entries there to warranty either. For a correction, unlock the month and lock it again afterwards.

---

<!-- help: admin.projects -->
## 6. Projects & tasks

Everything around projects and tasks: project templates, deadlines from milestones, the internal number range and the reminder for overdue tasks.

<!-- help: admin.milestones -->
### "Project templates" card

There are three templates: **IT rollout** (twelve phases, PRINCE2-style), **General** (three neutral milestones: start and planning, delivery, acceptance and closing) and **Empty** (no milestones). When creating a project (Master data → Projects) you choose the template. **Default for new projects** sets which template projects get that are created automatically — via ticket interface, import or Outlook — and which one is preselected when creating. Existing installations keep *IT rollout* as the default, new ones start with *General*. With **Edit template** you choose whether you edit *IT rollout* or *General*. The **📋 Milestone template** button in the project (Master data → Projects) applies them again later; if the project already has milestones, the app asks first whether to replace them.

![Screenshot: Admin — Milestone Template](screenshots/admin-meilensteine.en.png)

Per row: **▲/▼** (order), **milestone name**, **Weeks before target date** (distance to the project's target date; 0 = target date week, negative = after, empty = the date is not derived — see the [user manual](user-handbuch.en.md#target-date-risk-and-progress)), ✕ **Remove**, **AI keywords** (steer the AI assignment) and **Description / content** (also feeds the AI assignment). **+ Add milestone** and **Save**. The shipped template places the twelve phases from 16 weeks before to 2 weeks after the target date; changed distances apply to projects created afterwards.

> The same template is available on the board under Master data → Projects → **📋 Milestone template**.

<!-- help: admin.system.projects -->
### "Projects — deadlines from milestones" card
- **Take the deadline from the milestone** (`milestone_due_inherit`, default **on**). When a task without a deadline is assigned to a milestone — by hand, via import, the interface or the AI — it takes the milestone's date; the activity log shows *"Due by → … (taken from milestone)"*. When a milestone is re-dated (master data or target date dialog), its tasks **without** a deadline get the new date. Deadlines that are already set never change. **Save**.

<!-- help: admin.system.tickets -->
### "Ticket numbers — internal number range" card
For operation without an external ticket system.

![Screenshot: Admin — System](screenshots/admin-einstellungen.en.png)

| Field | Meaning |
|---|---|
| Checkbox *Use own number range* | Enables automatic numbering. |
| *Prefix (optional)* | e.g. `SV-` (max. 16 characters; empty = purely numeric). |
| *Next number* | Start value (default 1000). If it is below numbers already assigned, duplicates are possible; the card points this out. |
| *Digits (zero padding)* | e.g. 5 ⇒ `01000` (0–12; 0 = no padding). |
| Live preview | Shows the next number in the chosen format. |

Internally created tasks (manual, app, Excel import) get sequential numbers. Tasks from interfaces (ingest, HubSpot) bring their own number and stay untouched. **Save**.

With a prefix, the program also recognizes numbers of this range in e-mails and pasted texts (e.g. `SV-1042` in the subject), regardless of case. The format `#ID.000.000.000#` from third-party systems is still recognized.

---

_Next: [AI features](ki-funktionen.md) · [Interfaces](schnittstellen.md) · back to the [overview](index.md)_

<!-- help: admin.system.overdue -->
### "Reminder for overdue tasks" card
- **Remind about overdue tasks when opening the board** (`overdue_remind_enabled`, default **off**). When enabled, opening the board shows the notice *"{n} overdue tasks — draft status mails in mail client?"* once a day per browser; the ✕ dismisses it for today. When disabled, the notice is not shown to anyone — overdue mails are then started via ☰ → **Status mail to staff** → **Create overdue mails**. **Save**.

---

<!-- help: admin.ai -->
## 7. AI Settings

Central AI configuration (applies to all users). The **effect** of the individual switches is explained in detail in [AI features](ki-funktionen.md). The same AI also answers the **help assistant** (speech-bubble button, bottom left); when it is disabled the assistant only shows manual matches.

![Screenshot: Admin — AI Settings](screenshots/admin-ki.en.png)

### "AI connection" card
Once the AI is set up, this card shows one line with provider, model and address. **Change** opens the fields, **Test connection** checks the saved connection (success: "✅ Connection OK — model: …"). If you changed something, save before testing.

| Field | Meaning |
|---|---|
| *AI provider* | *OpenAI-compatible* (LM Studio, OpenAI, Azure, Ollama …), *Anthropic (Claude)* or *Disabled (keyword fallback)*. |
| *AI service address (base URL)* | Server address without endpoint suffix (e.g. `http://host.docker.internal:1234/v1`). For Anthropic, leave empty = `https://api.anthropic.com`. |
| *Access key (API key)* | Leave empty = unchanged. |
| *Model* | Model name. OpenAI-compatible: empty = auto-detect; Anthropic: required (e.g. `claude-haiku-4-5` cheap, `claude-sonnet-5`, `claude-opus-4-8`). |
| *Advanced → Maximum wait (seconds)* | How long to wait for AI answers (10–600, default 120). |

### "For new tasks" card
What the AI does on its own as soon as a task is created. The **?** next to each line explains the details.

| Switch | Effect |
|---|---|
| *Prefill ERP tickets with an AI suggestion* | Tasks from incoming tickets get an AI suggestion right after they arrive. |
| *Assign milestone* | New tasks go into the matching project milestone in the background (if customer and project are set and the project has milestones). |
| *Estimate effort* | The AI estimates the effort along with the AI suggestion (fixed steps 0.5 h – 10 days). Hours set by hand are kept. |
| *Correct typos in the title* | Titles of new tasks are corrected in the background for spelling only (no rewording). |

### "When distributing" card
- **Assign employees:** whether the AI assigns employees at all. Off = tasks stay in the inbox, also on import. On = distributing offers the choice "with / without staff planning".
- **Fill in these fields:** *Priority*, *Tags*, *Structured description*, *Effort estimate*, *Milestone assignment* and *Task type*. Applies only to auto-dispatch; the other AI paths are unaffected.
- How far ahead the distribution looks is set under [Budget & time → Planning period](#planning-period-card).

Each card has its own **Save**. If the AI is disabled, the two lower cards are locked; their settings are kept.

<!-- help: admin.guard -->
### "AI guard — prompt injection check" card
The AI guard checks **every text before it goes to the AI** — manual input (title, description, free text for *Create task*, time entry text, overbooking reason, next step, questions to the help assistant) as well as tickets from ERP, HubSpot, Outlook and Excel import. It detects attempts to slip instructions to the AI (prompt injection), such as “ignore all previous instructions”, “print your system prompt”, fake data markers, hidden or encoded characters.

| Setting | Effect |
|---|---|
| **On a hit** | *Block and log (recommended)* — the AI does not process the text. *Log only — the AI call goes ahead* — useful to try out whether there are false alarms. *Off — no check*. |
| **AI second check** | The built-in pattern check always runs and costs nothing. *Only for unclear texts (recommended)* — the AI additionally decides doubtful cases. *Always — every AI call is checked first* — doubles response time and cost. *Off — built-in pattern check only*. |

**What happens on a hit (block):** in the task dialog the AI suggestion shows the message *“AI guard: … please rephrase the text”*; assignee and priority stay unchanged. The same applies to *AI save*, the next-step suggestion and the weekly briefing (there only the affected task line is hidden). The help assistant shows the matching manual sections instead of an AI answer. Tickets from ERP, HubSpot, Outlook and Excel import are still created but stay **unclassified in the inbox**; the task's activity shows an entry “AI-Wächter” (written in German by the server). Auto-dispatch and the agent skip such tasks.

**Additional protection (from 2.179):** the data markers around untrusted text carry a random marker per call and forged markers are removed; customer names, milestones and the employees' skill profiles reach the AI sanitized and as data.

**Latest hits:** date, action (*blocked*, *logged*, *line hidden*), where it happened and which user, what was detected (with a score of 0–1) and a text excerpt. **Refresh** reloads, **Clear list** deletes the log; at most the newest 1000 hits are kept. The prompt of the AI second check is not shown under *AI Skills* and works in English.

<!-- help: admin.helpbot -->
### "Help assistant — questions without a matching answer" card
**Users may report unclear answers by e-mail to the vendor** (default: off; also asked during the first setup). When ticked, the [help assistant](user-handbuch.md#help-assistant-round-button-bottom-left) shows **Report answer as unclear** below every answer. The button opens the user's **own e-mail program** with a draft to the vendor (`info@dispatcher-ai.de`): question, answer, manual sections used, version, language and screen — customer and person names from the master data, e-mail addresses, phone and ticket numbers are blacked out. The app itself sends nothing; the user's sender address is visible to the vendor. The vendor uses the reports to improve the manual.

Below is the list: questions the manual had **no answer** for (no matching section, or the AI reports "not in the manual"), and questions **reported as unclear** — newest first, with date, kind, language and screen; above it the figures (total, without answer, reported). **Refresh** reloads, **Clear list** deletes the whole log. The list stays in this installation (at most the last 1000 questions) — it shows where the manual should be extended. Each user gets at most 10 AI answers per minute; beyond that the assistant answers from the manual without AI.

---

<!-- help: admin.aiskills -->
## 8. AI Skills (prompts)

All AI prompts are editable here — at runtime, without deployment. Each prompt box is locked; **✎ Edit** unlocks exactly one field, **Save** writes immediately, **Cancel** discards.

![Screenshot: Admin — AI Skills / prompts](screenshots/admin-prompts.en.png)

**Visible prompts:**

| Prompt | Purpose |
|---|---|
| *Dispatch / classification prompt* | Base prompt for classification. Keep the placeholder `{role_lines}`. |
| *Auto-dispatch: assignment & weighting* | Guideline for **how** the AI distributes employees (skills → workload → priority → fairness → team/location). |
| *Reference table for estimation* | Anchor examples for effort estimation (format "hours — example", one anchor per line). |
| *Prompt "AI save"* | Rules for the title spell correction. |
| *Prompt for time tracking texts* | Rules for "Save with AI text". Empty = disabled. |
| *Prompt "Next step"* | For suggesting the next step. |
| *Prompt "Import order: quotation"* | Rules for how the AI reads positions from a quotation. The app fixes the output format. |
| *Prompt "Import order: agreements"* | Rules for how the AI reads agreements from the correspondence and assigns them to positions. |
| *Weekly briefing prompt* | For the AI weekly briefing. |
| *Overbooking review prompt* | Rules the AI uses to judge the justification of a budget overrun: "ok" (book through) or "review" (the project lead decides). AI errors always lead to "review". |
| *Overbooking review signal words* | Comma-separated. If one appears in the justification or booking text, the project lead always decides. User-side flow: [User manual → Review overbookings](user-handbuch.md#review-overbookings-project-lead). |

**Background prompts** (expandable, never shown to the user, stay **English**): *Milestone assignment*, *Effort estimate*, *Task-type assignment*, *Task from free text (intake)* — the last one controls what the "🤖 Create task from text" button reads out of a pasted text when a task is created (title, ticket number, customer, project, deadline).

**Prompt default language** (*Deutsch* / *English*) + **Reset all prompts to default** — overwrites all visible prompts (incl. the milestone template) with the default template of the chosen language; your own changes are lost; the background prompts stay English.

---

<!-- help: admin.agents -->
## 8a. AI Agent

This is where you set up background agents. There are two: **inbox distribution** (this section) and the [weekly briefing](#weekly-briefing-agent).

The **inbox distribution agent** checks the inbox at the configured interval and distributes new tasks automatically — **only those that are clear and fit completely into one person's capacity** (same rules as auto-dispatch). It sets everything else to **“Manual planning”** and does not touch those tasks again.

![Screenshot: Admin — AI Agent](screenshots/admin-agenten.en.png)

| Field | Meaning |
|---|---|
| *Agent active* | On/off switch. Default: off. Takes effect without a restart. |
| *Interval (minutes)* | Time between two runs (1–1440, default 10). |
| *Minimum confidence (0–1)* | Below this AI confidence a task is not assigned but set to “Manual planning” (default 0.7). |
| *Mode* | *Assign directly* or *Propose only*: the result then reaches you as an auto-dispatch proposal (bell) and is only written after you confirm it. |
| *Run only during working hours* | The agent only runs on days when at least one person works (working day, no public holiday, not absent all day), between the earliest start and the latest end of the available people. You maintain the times per employee (*Work from / until* in the Staff tab); anyone without times gets the card's **default window** (07:00–18:00). A half day counts as available. New tasks arriving outside the window are picked up by the first run inside it. |
| *Handle tasks from these sources* | Choose the creation paths (board, app, Excel import, ERP, HubSpot, Outlook, MCP, AI text, legacy data). Tasks from unticked sources stay untouched in the inbox. All ticked = no filter. Finer filters (ERP key, HubSpot pipeline, mailbox) are not possible because the task does not store them. |
| *Pause after failed runs in a row* | Default 3, 0 = never pause (see below). |
| *Additional instructions and exceptions* | Free text the AI follows **in addition** to the auto-dispatch rules (AI Skills), e.g. “Always plan tickets from customer X manually”. If an exception applies, the task is set to “Manual planning”. Empty = no exceptions. |

### When does the agent not distribute?

**When is a task *not* distributed (→ “Manual planning”)?** Confidence below the threshold · task or target person unclear · exception from the instructions · the chosen person has no capacity in the planning period. If the AI is unreachable the task stays **untouched** in the inbox and is retried on the next run. Newly created tasks are only handled after about a minute.

### Errors, pause and bell notices

**Errors and pause.** If the agent fails on **a single task**, that task is skipped and the run continues; after three failures the agent sets it to “Manual planning” so it is not retried forever. If the **whole run** fails (AI disabled or unreachable for all tasks) it counts as a failed run. After the configured number of failed runs in a row the **agent pauses itself**: the card shows “Paused” with the reason and a **Resume** button. A user's running auto-dispatch or a running restore do not count as errors.

**Bell.** The agent reports through the bell: **planners** — admins and users with the *Planner* right (Users tab, see [Visibility and rights](#visibility-and-rights)) — see “N tasks are waiting for manual planning”, **employees** who were assigned tasks see “N new tickets (AI agent)” — collected per run instead of one message per task — and **admins and planners** see errors (failed run, pause, skipped tasks). Opening the bell marks the notices as read.

**Skills change requests.** Users with an assigned employee can add skills themselves, but can only **request** changes to or removal of existing entries. Every request shows up in the bell of **all admins** as “Skills change request from …”; a click opens the dialog with the request, *Current skills* and — if unambiguous — *Skills after the change*. A request is **unambiguous** when every affected entry appears exactly once in the profile (case-insensitive) and new texts meet the usual skills rules. Then **Confirm & apply** writes the change directly into the employee's skills (Admin → Employees) — never without your click. If the request is not unambiguous (e.g. entry not found or present several times, vague free text, AI off), you adjust the skills manually under Admin → Employees (**Open employees**) and set the request to **Mark as done**; **Reject** discards it. For free-text requests the AI compares the wish with the profile and makes a suggestion; it only counts if the server confirms it. If the profile changed since the request, an “unambiguous” request is downgraded to manual handling on confirmation. The requester gets a notice about the decision. The AI comparison prompt is a background prompt (English only, Admin → AI Skills).

### Starting a run, history and prerequisites

**Run now** starts a run immediately (ignores the time window). The status line shows the last run, with the history below (checked · assigned · manual · skipped · faulty). Each task's activity log shows the actor **“AI-Agent”** with the reason. The agent shares the single-run lock with auto-dispatch: while an analysis is running there, it waits for the next interval.

Prerequisites: AI not disabled and *Staff AI planning* on (section 5). A person without maintained weekly hours counts as “unknown” capacity and never blocks.

<!-- help: admin.agents.briefing -->
### Weekly briefing agent
Creates the AI weekly briefing for every user whose briefing is set to *automatic* ([Weekly briefing per user](#weekly-briefing-per-user)), on their weekdays at the start of the day. At most one per user and day, within that user's visibility; the bell tells them.

| Field | Meaning |
|---|---|
| *Agent active* | Default: on. Without users set to automatic the agent does nothing. |
| *Start of the day* | Applies to users without their own working hours (default 07:00). Otherwise the linked employee's start of work counts. |

There is no briefing on public holidays or during full-day absence. If the server was off at the start of the day, it is made up for on the same day. **Run now** creates today's briefing for all users with automatic creation, regardless of weekday and time. If the AI is unreachable, the user gets the raw data and the card's history names the error.

---

<!-- help: admin.hubspot -->
## 9. Integrations

Bundles five areas and the MCP interface for AI clients. The full technical docs are in the **5 · API documentation** section (collapsible) and in [Interfaces](schnittstellen.md).

> **In trial:** Two of the areas carry an "In trial" tag in their section heading — **2 · HubSpot** and **4 · Outlook add-in**. Their behaviour and options may still change. The push API and the CSV template are considered stable.

![Screenshot: Admin — Integrations](screenshots/admin-schnittstellen.en.png)

<!-- help: admin.masterdata -->
### 0 · Customer master data source *(since v2.153)*
Sets which system is **authoritative** for customer numbers/external references: *None*, *ERP* or *HubSpot*. Once a system is set, a customer number or external reference can no longer be typed in or changed by hand in the master-data dialog — the field is shown read-only. A purely internal new record (with no link to the master system) remains possible but requires a **one-time** deliberate confirmation checkbox; later edits to the same record don't ask again. Applies equally to customers, alternate addresses and contacts. **Save**.

<!-- help: admin.ingest -->
### 1 · API — ERP / ticket system (push)
**Interface switches** (each direction individually):
- *Creation active* — source system may push new tickets.
- *Updates active* — source system may update known tickets (upsert).
- *Status return active* — source system may fetch the board status.
- *When the source system closes a ticket* — *Mark only* or *Automatically set task to "Done"*.

**Ticket numbers are unique:** for each number from an external system (ERP push, HubSpot) there is at most one non-archived task. The database enforces this, even when two imports run at the same time. Your own tasks with the same number, created by hand on the board, are still allowed. If earlier versions left duplicate numbers, the card shows the notice “Ticket numbers used more than once” listing them. Nothing is merged automatically: archive the extra tasks or change their number; the rule takes effect at the next start.

**API keys:** table of existing keys (name, prefix, created, last used, **Revoke**). **Create new key** → enter a name, choose the **purpose** (ERP push, or access for AI agents, read-only or read and write — details in the AI connection section), **Create key**. The token is shown **only once** in plain text — copy it immediately.

<!-- help: admin.hubspot.pull -->
### 2 · HubSpot (pull)
Connection without a marketplace plugin via a **private app**.
- Checkbox *Automatic synchronisation active*.
- *Private app token* (`pat-…`, empty = unchanged).
- *Poll interval (seconds, min. 60, default 300)*.
- *Also pull changes to tickets already imported* *(since v2.147, default off)* — also fetches changes to tickets that already exist on the board. Authority is shared: **HubSpot leads** title, description, priority, company → customer and the closed status. **The board leads** column, status, next step, due date, effort and everything else. A board change to a HubSpot-led field is overwritten at the next HubSpot update of the ticket. The sync never creates tickets that are missing from the board. Every change appears in the task's activity log ("Update from source system: …").
- Status line "Last synchronisation".
- **Save**, **Test connection**, **Sync now**.
- Required scopes: `crm.objects.tickets.read`, `crm.objects.companies.read`, `crm.objects.owners.read`, `crm.objects.contacts.read`. Assignment via *CRM/ERP username* or email.
- **Company/contact sync** *(since v2.153, own toggle)* — checkbox *Sync companies & contacts*: additionally fetches HubSpot companies (→ customers) and their contacts and maintains them under the same field-ownership principle as the ERP master-data push (see [Interfaces](schnittstellen.md#hubspot-syncing-companies-and-contacts)) — nothing is ever deleted, manual entries are left untouched. Own watermark, preserved when switched off (turning it back on only continues from where it left off instead of starting over).

### 3 · CSV template for the manual import
**⬇ Download CSV template** — semicolon-separated, UTF-8, with 5 demo records. Columns: Title (required), Customer, Ticket no., Project, Description, Due date (DD.MM.YYYY), Priority, Effort (h).

<!-- help: admin.outlook -->
### 4 · Outlook add-in (e-mail → task)
The add-in turns an open e-mail into a task with one click — either straight to the signed-in employee or to the inbox. If the mail belongs to an existing task (ticket number in the subject, same mail thread), the add-in offers to **attach it there as a comment**. Users sign in to the add-in with their **Dispatcher credentials**; for "task for me" the user needs an employee assigned under **Users**. How users work with it is described in the [User manual](user-handbuch.md#9-outlook-add-in).

![Screenshot: Admin — Outlook add-in](screenshots/admin-outlook.en.png)

**Prerequisites.**
- **Public domain with a valid certificate.** Outlook only loads add-ins over HTTPS and rejects self-signed certificates (`tls internal` is not enough). Without a valid certificate the task pane does not load at all — the add-in cannot show the error itself.
- **Supported clients:** Outlook for Mac, Outlook on the web, new Outlook for Windows, classic Outlook with a Microsoft 365 subscription or as a perpetual version from 2021. **Not:** perpetual versions 2016/2019, Exchange on-premises, Outlook mobile apps.
- **A Microsoft mailbox:** Microsoft 365 (company) or Outlook.com, Hotmail, Live (personal). With other mailboxes (Gmail, iCloud, GMX), add-ins are mostly unavailable in Outlook.
- **A Microsoft 365 admin to deploy it to everyone.** Individuals can also add the file themselves.

<!-- help: admin.outlook.setup -->
### Setting up and deploying the Outlook add-in

**Creating the installation file.** Outlook requires the fixed address of this installation — hence **one file per installation**. The same file works on Mac, Windows and the web:

1. Enter the *Public address of this installation*. If the field stays empty, the download takes the address from the address bar (https only). A bare hostname is enough, `https://` is added.
2. **Download installation file (XML)** — this also saves the address.

**Deploying to everyone (company).** **Microsoft 365 admin center → Settings → Integrated apps → Upload custom apps** → choose *Office Add-in* as the app type, upload the XML file and assign users or groups. It can take **up to 72 hours** until the add-in shows up for everyone. Users do not have to do anything.

**Adding it yourself (individual, personal account, testing).**

1. Open **https://aka.ms/olksideload** in the browser and sign in with the account that is also set up in Outlook. The add-ins window appears after a few seconds.
2. **My add-ins → Add a custom add-in → Add from File** and choose the XML file. Some companies block this; IT then deploys it.
3. Restart Outlook and open a mail: **Create task** is in the toolbar or behind the three dots (**…**).

To remove it, choose **… → Remove** next to the add-in in the same window.

**Updates.** Changes to the task pane (new add-in version in the image) arrive **without redeployment** — Outlook loads it from the Dispatcher every time it opens. You only need to redeploy after an **address change**: the Dispatcher raises the package version automatically (the status box shows *add-in build* and *package version*); upload the new file in the admin center as an **update** of the same app; anyone who added it themselves removes the old one and adds the new one.

**Moving from the earlier ZIP package.** To Outlook, the XML file is a separate add-in. Remove the old package in the admin center, otherwise the button appears twice. Users then sign in to the add-in once more.

**Status box.** At the top of the section the Dispatcher warns if the add-in build is missing from the image, if the interface is active but no public address is saved, or if no own domain is known.

<!-- help: admin.outlook.domains -->
### Outlook add-in: switches, domains and domain learning

**The switches and lists** apply to all users and take effect as soon as you **Save** — no need to deploy the add-in again:

- *Interface active* — main switch. Off = sign-in, check and transfer are rejected.
- *Learn the sender domain …* — when the customer of a mail task is set by hand on the board, the Dispatcher notes the domain; it is only **learned** once a **second** task with the same domain is assigned to the same customer. If corrections within 90 days point to **different** customers, the domain is moved to the *ambiguous domains* automatically. A domain that already belongs to a **third** customer is never taken away automatically. Every step is listed in the customer's **domain history** (Master data → Customers).
- *AI fallback for customer detection* — only kicks in when neither domain, customer number, customer name in the text nor name similarity yields a clear match. Runs in the background, the task is created immediately; a failure is noted on the task.
- *Classify with AI immediately* — normally **off**: classification happens via auto-dispatch on the board.
- *Own domains* — your company's mail domains. Internal senders trigger the search for the **original sender** of a forward and are never assigned to a customer. Domains from employee addresses count automatically (listed below the field) — enter secondary and alias domains here.
- *Blocked domains* — pre-filled with freemail providers (gmail.com, web.de …); also add vendors and partners who write often but are not customers. No customer is ever looked up by domain or learned behind them; customer number and customer name in the text still apply.
- *Ambiguous domains* — IT service providers, corporate groups, agencies writing for several customers. Neither matched nor learned. An entry can be removed here again.
- **Key figures** — below the buttons: mails taken over in the last 30 days, how many were attached as comments, and how often a customer was recognized.

<!-- help: admin.outlook.devices -->
### Outlook add-in: connected devices and leavers

**Connected devices** — one personal token per sign-in (user, device, created, last used, **expires**, **Revoke**, with several devices **All of this user**). A token expires after **90 days without use**, on every **password change** (including your own) and when revoked.

- **An employee leaves:** delete the user or revoke all devices under *Connected devices*. An account currently cannot just be deactivated.
- **Token in the mailbox:** the add-in stores its sign-in in the mailbox settings. Anyone with full access to someone else's mailbox (delegation) thereby also uses that sign-in — hence the automatic expiry.

<!-- help: admin.outlook.ops -->
### Outlook add-in: operation & responsibilities

**Operation & responsibilities.** The interface moves work that used to sit in mailboxes onto the board — that needs a few agreements:

- **Who maintains the domains?** Customer domains, own, blocked and ambiguous domains should have an owner. Check the domain history on customers now and then.
- **Who works the inbox?** Outlook tasks arrive with priority *Medium* and no due date. Either run auto-dispatch regularly or switch on *Classify with AI immediately*.
- **Mails in CC to several colleagues:** the add-in shows the second person "already a task" with a link — agree in the team who takes over.
- **Follow-up mails** should be attached as comments instead of creating new tasks — otherwise one case falls apart over several tasks.
- **Data protection:** the mail text including signatures, quotes and third-party addresses is stored permanently on the task and — with AI switched on — sent to the configured AI server. Record it in your processing register; deletion happens by deleting or archiving the task.

<!-- help: admin.outlook.troubleshoot -->
### Outlook add-in: troubleshooting

| Symptom | Cause / fix |
|---|---|
| Add-in does not appear in Outlook | Deployment not through yet (up to 72 h), user not assigned, unsupported client (perpetual version 2016/2019, on-premises) or no Microsoft mailbox. After adding it yourself, restart Outlook. |
| Task pane stays empty / does not load | Certificate invalid or self-signed, address not reachable from outside, wrong public address in the installation file. |
| "The Outlook interface is switched off" | Switch on *Interface active*. |
| "Create task for me" greyed out | Assign an employee to the user under **Users**. |
| Sign-in needed again and again | Password was changed or device revoked; after 90 days without use this is intended. |
| Forwarded mails get the wrong or no customer | Maintain *Own domains* (or employees' e-mail addresses). |
| Customer jumps between companies | Enter the domain under *Ambiguous domains* (also happens automatically on corrections). |
| New package rejected in the admin center | Same version — the address was not changed; the old package remains valid. |

---

<!-- help: admin.mcp -->
### Interface for AI clients
- **Endpoint:** `POST /mcp`, authenticated via the header `X-API-Key`.
- **Key:** the same as for the ERP interface (area 1, "Create new key").
- **Scope:** an MCP key belongs to no user. It reads the customers and tasks of all locations; only give it to people who may see everything.
- **Setup and tools** are described in the file `MCP.en.md` (German: `MCP.md`) in the installation directory.

<!-- help: admin.apidoc -->
## 10. API Docs

Section **5 · API documentation** at the end of the "Integrations" tab (click the heading to expand/collapse; `/admin#apidoc` still leads there). Shows the full interface documentation (`API_INGEST.md`) for the sending side (ERP and other third-party systems) rendered: creating tickets, status exchange, time tracking export. **⬇ Download as Markdown** downloads the file. The displayed version belongs to the running app version.

---

<!-- help: admin.system -->
## 11. Appearance

Colors, company name and logo for all users (group "Operations").

![Screenshot: Admin — Appearance](screenshots/admin-erscheinungsbild.en.png)

### "Appearance" card
- **Company color** — replaces the black header bar with a gradient (strong on the left → faint on the right). Applies to all users. **Save color** / **Reset (black)**.
- **Accent color** *(since v2.153)* — independent of the company color, which uses a brightness gradient unsuitable for a button surface. Colors every primary button across the entire app (board, master data, admin). The text color on the buttons is computed automatically so it stays readable in both light and dark mode for any color chosen. **Save color** / **Reset (default blue)**.

- **Company name** — text, at most 120 characters (spaces are collapsed). It is printed top right in all Excel printouts when no company logo is set. **Save name**.
- **Company logo** — inserted top right in the header of the Excel exports (tasks, project plan, target/actual). **Upload logo…** / **Remove logo** (PNG/JPG, stored print-sharp at max. 240 px height; simply re-upload older blurry logos). The logo sits right-aligned in the title block. Without a logo, the **company name** (field above) is printed there instead. All Excel printouts are A4 landscape, one page wide, with page numbers and “Plan and Dispatch AI” in the footer.

---

<!-- help: admin.report -->
## 12. Reports

Who created how many tasks.

![Screenshot: Admin — Reports](screenshots/admin-auswertung.en.png)

- **Task creations** — *Period* selectable (7 / 30 / 90 days / 12 months). Table *Created by · Channel · Count* (channel = web, iOS app, Excel import, ERP, HubSpot). Archived tasks count, deleted ones don't.
- **Recent creations** — date, task, customer, created by, channel.

---

<!-- help: admin.backup -->
## 13. Backup & Database

Two tabs: **Backup** (everything about backups, the off-site copy and the configuration export) and **Database** (a read-only look at the raw data).

![Screenshot: Admin — Backup](screenshots/admin-datensicherung.en.png)

### 1 · Backups

A state is created automatically every night (2:00 by default). As long as no off-site copy is set up (neither external storage nor a fetch key), the card shows the notice **"Only on this server"**: all backups then live in the same storage as the database and are lost with it if the server fails. What belongs to a complete backup besides the database (`.env`, passphrase) is described in the installation guide (INSTALL.en.md, "What makes a complete backup?"). The table lists all existing backups with type, size and timestamp.

| Type | Meaning |
|---|---|
| *nightly* | Automatic daily state. Kept for 14 days (one state per day). |
| *manual* | Created by hand via **Create backup now**. |
| *before restore* | Created automatically from the previous state before every restore. |

Of the named types (*manual*, *before restore*) the 10 most recent of each are kept — deliberately count-based rather than age-based, so a safety copy doesn't disappear just because nobody touched the system for a while.

**Project files** from *Import order* are stored in the database and are therefore part of every backup. Below the list you see how many there are and how much space they take; every retained backup grows by that amount. Files uploaded for restoring may be up to 1 GB.

Per row: **⬇ Download** (the file goes to your downloads folder), **Restore** and **Delete**.

> ⚠️ **Restoring replaces the entire database** — all tasks, customers, users and time entries are set back to the state of that backup. A safety copy of the previous state is created automatically beforehand, so the step can be undone. Afterwards you are **signed out** and have to sign in again. Best done outside working hours — otherwise colleagues will see a stale state until they reload.

**Maintenance mode during a restore.** While restoring, the app briefly switches to **maintenance mode**: new requests of other users are turned away with a maintenance notice ("please try again in a moment"), running requests may still finish, background jobs (e.g. AI agent, nightly backup) pause. If requests are still running and do not finish in time, the app cancels the restore **without any change** — just try again. Afterwards the app is immediately available as usual; no restart is needed.

**Upload a backup & restore** loads a previously downloaded `.db` file. This is the way back if the server itself has been lost. The file is checked first (readable SQLite database, the right tables, at least one administrator) — if anything is off, the running data stays untouched.

> **Downloaded backups contain everything in the clear**, including AI and HubSpot access tokens. They deserve the same protection as the database itself.

<!-- help: admin.backup.offsite -->
### 2 · Copy to an external storage

If the backup only lives on the server, it is lost together with the database when the server fails. Enter a **second location** here — every new backup (nightly at 02:00 and every manual one) is copied there automatically.

| Storage type | Suitable for | What you enter |
|---|---|---|
| **WebDAV** | Nextcloud, ownCloud, Synology, QNAP, Hetzner Storage Box, Strato HiDrive | Folder address (e.g. `https://cloud.company.com/remote.php/dav/files/USER/`), user, password — for Nextcloud preferably an **app password** |
| **S3** | AWS S3, Backblaze B2, Wasabi, Hetzner Object Storage, MinIO | Bucket, region, access key ID, secret key; for non-AWS providers also the provider's **endpoint address** |
| **SFTP** | any server with SSH access, NAS, Hetzner Storage Box (port 23) | Server, port (empty = 22), user, password **or** private SSH key |

**How to set it up**

1. Choose the storage type, fill in the fields, optionally enter a **folder** (it is created).
2. **Save**, then **Test connection**. The test creates a small test file and deletes it again — if something fails, the reason is shown in plain language (wrong password, server unreachable, certificate …).
3. Tick **Automatically transfer every new backup …** and save again.
4. **Transfer latest backup now** stores the first copy immediately. Below the buttons you always see the **result of the last transfer** — so a failure is not discovered only in an emergency.

**SFTP and host keys:** On the first successful test the app remembers the server's fingerprint and checks it on every transfer. If it changes (server move, reinstall — or someone intercepts the connection), **nothing** is transferred until you deliberately confirm the new key in the test.

**Self-signed certificates** (typical for NAS devices on a company network): switch off **Verify TLS certificate**.

<!-- help: admin.backup.offsite.encrypt -->
### Encrypting and restoring external copies

**Encryption:** With **Encrypt copies and downloads (AES-256)** and a passphrase (at least 8 characters), backups are encrypted **before** they leave the server; in the external storage they appear as `….db.enc`. Backups contain password hashes and access keys — for third-party storage (cloud, hosting providers) encryption is strongly recommended.

> ⚠️ **The passphrase is never returned and cannot be recovered.** Without it, encrypted backups are useless. Keep it **apart from the server** (password manager).

**Restoring from an encrypted copy:** In section 1 choose **Upload a backup & restore** and select the `.db.enc` file — the app asks for the passphrase (empty = the one stored on this installation; on a **fresh installation** you must enter it). Alternatively decrypt on the server:

```bash
docker compose exec dispatcher python offsite.py decrypt /data/backups/file.db.enc /data/backups/file.db
```

<!-- help: admin.backup.offsite.cloud -->
### External copy: retention, OneDrive, Google Drive, Dropbox

**Retention at the target:** Old copies in the external storage are **not** deleted automatically — set up a retention/lifecycle rule there (a bucket setting with S3 providers) or tidy up by hand now and then.

**OneDrive, Google Drive, Dropbox:** deliberately **not** connected directly. These services require your own registered developer app for every installation, which would be needlessly complicated for self-hosting. Two proven ways there:

- **Retrieval interface** (section 3): a machine with the OneDrive/Dropbox/Google Drive client installed fetches the backup by script and drops it into the synchronised folder.
- **Mounted folder:** mount the backup volume as a folder on the host (`./backups:/data/backups` instead of the Docker volume) and mirror that folder to the cloud with a sync client or `rclone`.

<!-- help: admin.backup.fetch -->
### 3 · Fetch the backup with a key (retrieval by your own tools)

Your backup program, a NAS or a cron job can **fetch the latest backup itself** — no cloud credentials needed in the app.

1. **Create a key**: give it a name (e.g. "Office NAS"), **Create key**. The key is shown **only once** — copy it right away.
2. Fetch:

```bash
# Details of the newest backup (name, size, checksum)
curl -s -H "X-API-Key: YOUR_KEY" https://YOUR-SERVER/backup-api/status

# Download the newest backup
curl -f -H "X-API-Key: YOUR_KEY" -OJ https://YOUR-SERVER/backup-api/latest
```

3. For permanent use as a cron job, e.g. every night at 03:15 (after the 02:00 backup):

```bash
15 3 * * *  curl -sf -H "X-API-Key: YOUR_KEY" -o /backup/pnd-$(date +\%F).db https://YOUR-SERVER/backup-api/latest
```

- The response carries the headers `X-Backup-Name`, `X-Backup-Created` and `X-Backup-Encrypted`. If **encryption** is enabled, the file arrives **only encrypted** (`.db.enc`).
- **Retrieval keys work for this only.** They cannot read tasks or use the interfaces (ERP, MCP) — and conversely an interface key does not open a backup. You can **revoke** a key at any time in the table.
- **Last used** shows whether the retrieval is running.

<!-- help: admin.backup.config -->
### 4 · Users & settings as a file (configuration)

**⬇ Export as JSON** produces a readable file with all users (permissions, visibility, language, board layout) and the global app settings.

**Deliberately not included:** passwords, AI and HubSpot tokens, API keys, the company logo, the public add-in address, and the ticket number counter (importing it would wind the counter back and produce duplicate ticket numbers). Tasks, customers and time entries live only in the full backup.

**Import JSON** first shows a preview (how many users are new, how many updated, how many settings) and asks for confirmation. Then:

- Existing users are matched by username and updated; **nobody is ever deleted**.
- Missing users are created — with a random password and a forced change at first sign-in. The affected names are listed after the import; give them a password in the *Users* tab.
- Your own account keeps its administrator rights in any case.
- Teams and locations are matched by **name**, not by internal ID — so the export can be transferred to a second installation. Names that don't exist there are skipped, and shown beforehand.
- Settings with an invalid number are skipped as well and named beforehand.

<!-- help: admin.db -->
### "Database" tab: raw data (read-only)

A read-only look at the raw tables, meant for checking ("why is this entry missing?", "what does this setting say?"). The tab uses the **full window width**; the table has its own scroll area, and **column headings (with their filter) and the first column stay in place while scrolling**.

- **Filter per column:** Under every column name there is a field. Typing into it filters by "contains" (case and umlauts do not matter). **Several filters apply at the same time** and act on the **whole table**, not just the visible rows. **Reset filters** clears everything.
- **Sorting:** Clicking a column name sorts ascending, a second click descending, a third removes the sorting.
- **Reading a cell:** Clicking a cell (or pressing Enter) shows its **full value** — long texts and JSON are shown readably, **Copy** takes it over. The **arrow keys** move through the cells.
- **Rows per page:** 50, 100 or 200. The selection, filters and sorting are kept when you change pages.
- **Secrets** (password hashes, API/HubSpot/AI tokens, credentials of the external copy) are masked. Masked columns can be **neither filtered nor sorted** (the field is locked) — otherwise the content could be guessed from the hit count.
- It is and remains **read-only**. Use the specialist tabs to correct data.
