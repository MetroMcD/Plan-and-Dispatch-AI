# Changelog (selection)

*Only the main changes, keywords only. Versions before 3.0 were not published as source code.*

---

## 3.0

### Added
- Open source under the AGPL-3.0-or-later, source code on GitHub
- Update from 2.x without special steps

## 2.239

### Changed
- Outlook add-in: one installation file for Mac, Windows and web
- Customer detection in text also without the legal form

## 2.238

### Changed
- Group columns: team or location directly in the menu

## 2.237

### Changed
- Project settings without the note

## 2.236

### Changed
- License AGPL-3.0-or-later
- Link to the source code in the app
- Project page tidied up
- Integration docs neutral
- Individual bookings per task in the project times

## 2.235

### Changed
- Project template worded more generally, more examples

## 2.234

### Changed
- Descriptions neutral for project and service teams

## 2.233

### Changed
- License terms updated, now also in German
- List of third-party components with licenses

### Fixed
- Ko-fi icon without a request to an external server

## 2.232

### Changed
- Configurable planning period for the workload
- AI settings split into three clear cards

### Fixed
- Weekly briefing calculates capacity like the board

## 2.231

### Changed
- Admin: overview of all time tracking months with status, lock directly in the row

### Fixed
- Weekly briefing shows up right after it is created

## 2.230

### New
- "How it works" guide: quick tour, 14 steps, section for admins
- Greeting line for new accounts

### Fixed
- Locking months now takes effect immediately (please check locked months)
- Project plan: header row with many participants

## 2.229

### Changed
- Leaner task dialog: rarely needed details folded away
- Time tracking in the header, calendar and delete in the ⋯ menu

### Fixed
- New task: outdated link to the project page
- Dark mode: secondary buttons easier to read

## 2.228

### Fixed
- Archive and project times: uniform fields
- Texts: correct singular

## 2.227

### Fixed
- English interface: number format and activity log
- Admin: *Save* always on the right

## 2.226

### Changed
- Manual: new screenshots of the forms and the admin area
- Import tasks: uniform fields

## 2.225

### Changed
- Uniform forms: field height, border, labels, spacing
- *Save* and *Cancel* in the same place everywhere
- Better readability and accessibility

### Fixed
- Date fields in the time report and in dark mode


## 2.224

### Fixed
- Contact of a task is kept when saving
- Improvements to the release by location


## 2.223

### Added
- Release customers and addresses for all or only certain locations
- User right *See customers*: all, own or selected locations

### Changed
- Locations with existing releases cannot be deleted


## 2.222

### Changed
- Time tracking: at most 24 hours per person and day
- Project budget follows visibility
- Configuration import names invalid values

### Fixed
- Translations in the import, customer search and keyboard shortcuts
- Security hardening


## 2.221

### Changed
- Colleagues only see the period of an absence, not type and note
- Excel import names skipped rows with the reason
- A new password switches off the calendar subscription address

### Fixed
- Security hardening

## 2.220

### Added
- Automatic weekly briefing at the start of the day, set per user
- Briefing for project leads with the status of their active projects
- Bell asks when briefings stay unused

### Changed
- Weekly briefing is created in the background, the bell reports when ready
- Creation time on every briefing

## 2.219

### Changed
- Turn column grouping on and off in the ☰ menu
- Step-by-step Gmail setup in the admin area
- Clearer assignment rights
- New screenshots in the manual

## 2.218

### Fixed
- Clear error message for a wrong mail password
- Cancel creating a user or employee

## 2.217

### Changed
- Online help redesigned, with search across all manuals

## 2.216

### Added
- Email also via Gmail and SMTP

## 2.215

### Changed
- Budget clarifications and overbookings in the bell
- Budget dialog rebuilt

## 2.214

### Added
- Take over or link calendar series as recurring tasks

## 2.213

### Added
- Budget of recurring tasks follows the project end date
- Fixed quota with a warning

## 2.212

### Added
- Recurring tasks (regular meetings) with fixed appointments
- Change single appointments and book them directly

## 2.211

### Added
- Appointments in planning, optionally from the planning buffer first
- Link appointments to tasks or take them over as tasks

## 2.210

### Added
- Connect your own calendar: Google by link, Microsoft 365 by sign-in

## 2.209

### Added
- Show personal Microsoft 365 calendars, controlled by the admin

### Fixed
- Instructions for sending email: right to send for the sender mailbox only

## 2.208

### Security
- Two-factor sign-in with authenticator app (optional), app passwords
- Invitation link and “forgot password” by email via Microsoft 365

## 2.207

### Security
- Origin check against forged requests (CSRF)
- HSTS for https-only operation; production compose with secure session cookie by default

---

## 2.206

### Security
- Content Security Policy enforced: no more inline scripts or handlers

### Fixed
- Portfolio view available again, switching views without errors

---

## 2.205

### Changed
- Same log, notifications and planning on every create and change path
- Assignment notification now also for Outlook and Excel import

---

## 2.204

### Internal
- Linting (ruff, error rules only) in CI

---

## 2.203

### New
- Admin notice while no backup is kept off-site
- Guide: what makes a complete backup

---

## 2.202

### Fixed
- Ticket numbers from external systems unique in the database (no double import)
- Admin notice for existing duplicates

---

## 2.201

### Security
- Sage example script uses SQL parameters instead of inserted values
- Board status written back only via a fixed mapping

---

## 2.200

### Changed
- Grouping only in the filter dialog
- Absence has one main entry (☰), the admin area links there
- Consistent name: Import tasks (Excel/CSV)

---

## 2.199

### Changed
- Admin area ordered by task: planning & budget, integrations, operations
- New areas Budget & time and Projects & tasks
- Clearer labels, old addresses redirect

---

## 2.198

### Changed
- Capacity and workload use the remaining effort from the day planning
- Booked time lowers the plan right away
- Unworked days are planned again automatically

---

## 2.197

### Changed
- Consistent terms: project lead, portfolio, target date, waiting for feedback
- Help also finds the old terms

---

## 2.196

### New
- Time report by project, client, employee, activity type with Excel
- Locked months in time tracking

---

## 2.195

### New
- Budget clarification: transfer, change request, warranty
- Hours in clarification on project page, portfolio, target/actual
- Ad-hoc tasks, bookable right away

### Changed
- Tasks without a project always bookable

---

## 2.194

### New
- Remaining effort per task, correctable
- Forecast in dialog, project page, target/actual, portfolio and exports

### Changed
- Progress = actual ÷ forecast (no 90 % cap)

---

## 2.193

### New
- Project page with overview, plan, tasks, times, settings
- Project page reachable from tile, task dialog, portfolio and master data

### Changed
- Project plan and target/actual merged into the project page

---

## 2.192

### New
- Maintainable activity types, "counts against budget" per type
- Custom absence types
- Configurable hours per person-day
- Own number range recognized in e-mails

---

## 2.191

### Changed
- Neutral defaults for new installations

---

## 2.190

### New
- Project templates (IT rollout, General, Empty)
- Traffic light without go-live, including budget

---

## 2.189

### New
- Internal clients (departments)
- Tasks linked to customer and project by IDs

---

## 2.188

### New
- Project status with pausing
- Closing asks about open tasks

---

## 2.187

### Fixed
- Renaming a project takes tasks along
- Budget check counts subtasks
- Effort from interfaces unrounded
- Project budget on manual release
- Public holidays in baseline deviation

---

## 2.186

### New
- Import order: e-mails and quotation as a checked task list
- Budget releases and project budget
- “Change request” marker
- Linked tasks in a fixed order, successors move along
- Task history, new bell notices, date range filter in target/actual
- MCP server: 9 new tools

## 2.185

### Changed
- “New task” button left of “Board” in the header

## 2.184

### New
- User settings: signed-in user and linked employee shown in the profile

## 2.183

### Changed
- User settings: menu on the left in the grey panel
- Skills change requests (request, bell, admin confirmation)

## 2.182

### Changed
- Admin area: navigation on the left in the grey panel, with sections

---

## 2.181

### Changed
- Logo in the top left takes you back to the board from anywhere
- Admin area uses the same header as the board

---

## 2.180

### Changed
- Workload view: cells fill from the bottom, colour scale from yellow through green and orange to red

---

## 2.179

### Security
- Prompt-injection protection: hardened data fencing
- Self-entered skills are checked and passed to the AI as data

---

## 2.178

### Changed
- Archive takes only done tasks
- Done tasks of completed projects are archived automatically after 8 weeks

---

## 2.177

### New
- AI protection against slipped-in instructions (prompt injection)
- Configurable in the admin area

---

## 2.176

### New
- Help at every dialog, F1 and ? as keys
- Help beside the dialog instead of over it
- Interface documentation in English

### Changed
- One entry point for help; keyboard shortcuts & legend renamed
- Online help with table of contents

### Fixed
- Help usable by keyboard while a dialog is open

## 2.175

### New
- Move column groups
- Hits in collapsed groups
- Grouping in the menu, collapse and expand all

### Changed
- Narrow group bars show workload in percent

## 2.174

### New
- Profile pictures
- Add your own skills

## 2.173

### New
- Board: column grouping can be switched on/off
- Expand/collapse all column groups at once

### Changed
- Collapsed groups easier to read
- Own column layout kept when grouping

## 2.172

### New
- Board: collapsible column groups by team or location
- Task dialog: related tasks as jump tiles

### Changed
- Subtasks follow visibility

## 2.171

### New
- Workload: drilldown to tasks per employee and week
- API keys with a purpose (ERP, MCP read, MCP write)

### Changed
- Calmer workload design
- Password policy
- Security hardening

## 2.170

### New
- Visibility levels per team and user (own / team / teams / everyone)
- Assignment rights: take from inbox, take from colleagues, hand over to colleagues
- Rights configurable within the team and across teams

### Changed
- Moving tasks between two other people is reserved for planners

## 2.169

### New
- View switcher with visible active view, incl. Birdview
- View in the address (back button, reload, links)
- Command palette Ctrl/⌘+K (views, functions, tasks)
- Grouped tools menu, account menu behind the initials

### Fixed
- Birdview sat permanently below the board
- Task dependencies empty after first dialog opening

## 2.168

### New
- Birdview management overview: key figures, critical topics, projects
- Drill-down down to the ticket, filters team/location/employee
- Excel export of the Birdview
- Separate permission "Birdview overview" (admin)

## 2.167

### New
- Task dependencies (predecessors/successors, N:N)
- "Waits for" indicator and warning on open predecessors
- Move follow-up dates (with preview)
- Project risk and bell take dependencies into account

## 2.166

### New
- Go-live and requested go-live per project
- Deadlines derived from the go-live (with preview)
- Go-live risk in project plan and board
- Baseline, deviation and go-live notifications
- Project progress, actual vs. plan

### Changed
- Project plan export with go-live and risk

## 2.165

### New
- Security hardening

### Changed
- base image and libraries updated

## 2.164

### Changed
- AI weekly briefing limited to visible teams

### New
- handbook extended

## 2.163

### New
- overbooking approval by project owner, AI agent for the inbox and budget notice

### Changed
- employee management reworked and Excel printouts with company name

## 2.162

### New
- help assistant, calendar hand-over per task and extended permissions

### Changed
- user management as list

## 2.161

### Changed
- database view reworked

## 2.160

### New
- data backup with external storage, encryption and retrieval

## 2.159

### New
- protection against overwritten changes and operational hardening

### Fixed
- security corrections and time tracking and interface

## 2.158

### Fixed
- recalculate planning and start window for critical/high

## 2.157

### Fixed
- day-accurate auto-distribution

## 2.156

### Changed
- headers unified

## 2.155

### New
- critical/high planned first

### Changed
- admin area reordered

## 2.154

### New
- day-accurate auto-distribution and multi-day tasks in the calendar

## 2.153

### New
- HubSpot sync for companies and contacts, leading system for customer master data, calendar subscription and accent colour

### Fixed
- half-day absence

## 2.152

### New
- close project

### Fixed
- ghost project and time tracking closes after saving

## 2.151

### New
- master data in one mask, cross-customer project search and automatic phase numbers

## 2.150

### Fixed
- customer mask

## 2.149

### New
- customer mask split in three, international address and deletion protection for customers

## 2.148

### Fixed
- calendar readability

## 2.147

### New
- HubSpot: pull changes

## 2.146

### New
- contacts on tasks

## 2.145

### New
- public holidays

## 2.144

### New
- contact on projects

## 2.143

### New
- main contact in the mail draft

## 2.142

### New
- ERP interface for customers and contacts

## 2.141

### New
- customer master data with address and contacts

## 2.140

### New
- AI suggestion in the action list

## 2.139

### New
- action list for absences

## 2.138

### New
- calendar in My tasks

## 2.137

### New
- report absence in the board

## 2.136

### New
- absences affect planning and working days per employee

## 2.135

### New
- Outlook add-in 1.3

### Changed
- domain learning secured

### Fixed
- security corrections

## 2.134

### Changed
- master data in the new style guide

## 2.133

### Changed
- dialogs in the new style guide

## 2.132

### New
- weekly briefing for one employee

## 2.131

### Fixed
- bulk e-mail

## 2.130

### Changed
- new logo and time tracking dialog reworked

## 2.129

### New
- My tasks

## 2.128

### New
- auto-distribution in the background

## 2.127

### Changed
- column header and cards reworked

## 2.126

### Changed
- task dialog sidebar grey

## 2.125

### Changed
- description in the sidebar

## 2.124

### Changed
- task dialog rebuilt

## 2.123

### Changed
- bell shows responsibility

## 2.122

### New
- create and close task and bell for new tasks

## 2.121

### Fixed
- container start

## 2.120

### New
- task from free text

## 2.119

### New
- auto-distribution with preview and keyboard operation

## 2.118

### Changed
- Docker Hub name

## 2.116

### Fixed
- security corrections

## 2.113

### Changed
- security hardening

## 2.111

### New
- data backup in the admin area

## 2.107

### New
- Outlook add-in

## 2.103 – 2.104

### New
- login history

## 2.99 – 2.102

### New
- remaining budget on the card and budget history

## 2.98

### New
- MCP server, database browser and project owner

## 2.90 – 2.94

### New
- handbook and onboarding in the container

## 2.82

### New
- protection against prompt injection

## 2.71

### New
- system language German and English

---

## Older versions

Older versions are documented in the git history of the development repository.
