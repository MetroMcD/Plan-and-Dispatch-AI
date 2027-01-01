# How Plan and Dispatch AI works
Distribute tasks, run projects, keep track of time: take a quick look around. Afterwards you know what the software can do and where to find your work.

## begriffe | Four words to start with
- Inbox | Tasks that nobody has taken on yet arrive here.
- Column | Every person has their own column on the board with their tasks.
- Effort | How many hours a task is estimated to take.
- Budget | How many hours have been approved for it.

## rundblick | Quick tour
Five stops, about three minutes. Stop or skip ahead whenever you like.

### board | Board | The board shows all open tasks
@board-uebersicht 12,60,430,350 | On the left is the **Inbox**. New tasks wait here until someone takes them on.
@board-uebersicht 923,60,412,350 | Next to it, every person has **their own column**. Each card is a task.
@board-uebersicht 1230,92,96,30 | The figure at the top compares **planned and available hours**. Red means it is too much.

### aufgabe | Task | Click a card to open the task
@modal-aufgabe 12,20,280,400 | On the left are the planning essentials: **who, by when and how many hours**.
@modal-aufgabe 315,268,612,60 | On the right you see what it is about and, above all, the **next step**.
@modal-aufgabe 689,19,123,30 | Use **Time tracking** to enter how long you worked.

### meine | My tasks | “My tasks” shows only your own work
@meine-aufgaben 14,124,955,275 | Your tasks, arranged by week, **customer** or calendar. A red date is overdue.
@kalender-woche 90,346,1210,160 | In the **calendar** you drag a task to the day you want to have it done.
@meine-aufgaben 1210,6,40,34 | The **bell** tells you about new tasks and important changes.

### projekt | Project | Every project has its own page
@projektseite 14,146,560,150 | The **overview** shows at a glance whether a project is on track and what is still open.
@projektplan 0,172,650,228 | The **Plan** tab places all tasks on a timeline.

### auswertung | Reports | Reports answer one question: can we make it?
@sollist 378,142,610,240 | **Target/actual** compares the estimated hours with the hours booked.
@auslastung 14,113,775,330 | The **workload** view shows, week by week, who has room and who has too much.
@portfolio 14,150,760,110 | The **portfolio** brings all projects together. You see it if your admin has enabled it for you.

## ende | That is all you need to know today
You will pick up the rest as you go. If a question comes up while you work, open the help assistant with the round button at the bottom left of the software. The process below shows how the individual steps fit together.

## prozess | How a project runs
From the customer to completion. Click a step to see it.

### Prepare | Project leads
#### kunde | Add a customer
goal: The customer is on file with address and contact person.
who: Everyone allowed to maintain master data
@board-menu 395,95,130,28 | Open the **☰** menu at the top right and choose **Master data**.
@stammdaten-kunden 22,84,260,30 | On the Customers tab, click **New customer**. First check that it does not exist yet.
@stammdaten-kunden 318,138,702,146 | Enter the **company name** and, if there is one, the customer number.
@stammdaten-kunden 318,386,702,190 | Add **address and contact details**, then click **Save** below them.
@stammdaten-kunden 924,674,96,34 | Under **Contacts**, add the person you deal with.
result: You can pick the customer when you create projects and tasks.
tip: An internal project? Create the department as a customer and set **Type** to **Internal (department)**.
stuck: The menu item or the fields are locked | You are not allowed to maintain master data. Your admin can grant that right.
stuck: You cannot find a customer | It may be released for another location only. Ask your admin before creating it twice.
more: Customers and contacts | user-handbuch/customers-and-contacts
#### projekt-anlegen | Create a project
goal: The project has a lead, milestones and, if agreed, a budget.
who: Everyone allowed to maintain master data
@projekt-neu 22,79,248,28 | Open **☰ → Master data → Projects** and click **Add project**.
@projekt-neu 310,132,688,38 | Choose the **customer** and give the project a name.
@projekt-neu 310,176,456,58 | Choose the **template** and the **project lead**. The template comes with ready-made milestones.
@projekt-neu 310,301,688,58 | Enter the dates: what the client **requests** and what you **commit** to.
@projekt-neu 310,397,420,86 | If hours have been agreed, enter them as the **project budget**.
@projekt-neu 928,696,70,36 | Click **Save**.
result: The project exists and you can assign tasks to it.
tip: With a project budget, the software releases new tasks by itself as long as their effort still fits.
stuck: The customer is not in the list | Create it first, see step 1.
stuck: The project budget cannot be changed | Only planners and administrators may do that.
more: Projects and phases | user-handbuch/projects-and-phases
more: Setting the project budget | user-handbuch/setting-the-project-budget
#### aufgaben-anlegen | Create tasks
goal: All work is in the software as tasks: typed in, or taken from an email, a quote or Excel.
who: Project leads, planners and everyone who takes in tasks
@board-uebersicht 868,8,32,32 | Click the **plus** at the top.
@aufgabe-neu 310,66,590,122 | Enter a **title** and choose customer and project. That is enough to start with.
@aufgabe-neu 18,72,254,115 | Or paste an email or note on the left and click **Create task**. The AI fills in the fields.
@auftrag-einlesen 20,164,1064,84 | A whole quote? With **☰ → Import order** the AI turns it into a task list for you to review.
@import-assistent 20,98,866,160 | Bring in an Excel list with **☰ → Import tasks**.
result: Tasks without an owner wait in the inbox.
tip: **Create task & close** keeps working in the background. The bell tells you when the task is ready.
stuck: The AI leaves the customer empty | It is not in the master data yet. Create it or type it in.
stuck: “Import order” is missing from the menu | Only project leads, planners and administrators see it.
more: New task and AI buttons | user-handbuch/new-task-and-ai-buttons
more: Import tasks | user-handbuch/import-tasks-excelcsv
more: Import order | user-handbuch/import-order-turn-e-mails-and-quotation-into-tasks
### Plan | Project leads
#### verteilen | Assign and plan
goal: Every task has an owner, a due date, an effort and a released budget.
who: Project leads and planners
@board-uebersicht 12,60,430,350 | Open a task in the **Inbox**, or drag its card straight into a person's column.
@aufgabe-budget 14,22,278,68 | Under **Assigned to**, choose who takes it on.
@aufgabe-budget 14,266,278,146 | Fill in **Due by** and **Effort**. The software uses them to plan the days.
@aufgabe-budget 14,612,278,72 | In the Budget block, tick **Budget released**. As a rule, time can only be booked after that.
@aufgabe-budget 852,786,76,38 | Click **Save**. The person is notified through the bell.
result: The task is in the person's column and counts towards their workload.
tip: Many tasks at once? The **auto-dispatch** icon in the header lets the AI suggest a plan for the whole inbox. You review it before it takes effect.
stuck: The hours at the top of the column are red | The person is overbooked. Choose a later due date or someone else.
stuck: The “Budget released” box cannot be ticked | Only planners, administrators and the project lead may release a budget.
more: Releasing the budget | user-handbuch/releasing-the-budget
more: How the AI distributes tasks | ki-funktionen/2-how-a-task-gets-distributed-dispatch
#### projektplan | Project plan
goal: Milestones and target date are set, and every task has its place on the timeline.
who: Project leads and planners
@projekt-meilensteine 310,130,680,122 | For each milestone, enter how many **weeks before the target date** it should be done.
@zieltermin 18,94,256,64 | Set the **target date**, either in the master data or right in the project plan.
@zieltermin 310,136,590,152 | The software works out the **milestone dates**. You see them before you apply them.
@plan-wochen 126,38,508,112 | On the project page, the **Plan** tab shows all milestones and tasks week by week.
@plan-wochen 380,60,126,56 | If something does not fit, **drag the task to another week** and click Save.
result: Everyone sees what has to be done by when, and the software warns you if the target date is at risk.
tip: If one task has to wait for another, link them in the task dialog under **Dependencies**. The second is then never planned before the first.
stuck: A task is missing from the timeline | It has no due date, or it is not assigned to the project.
stuck: A card cannot be dragged | That only works in the week view. Switch to **Week** at the top.
more: Project plan | user-handbuch/project-plan
more: Target date, risk and progress | user-handbuch/target-date-risk-and-progress
more: Linking tasks | user-handbuch/linking-tasks-predecessors-and-successors
### Work | Everyone
#### finden | Find your tasks
goal: You know what is due for you today.
who: Everyone
@aufgaben-woche 903,8,101,32 | Click **My tasks** at the top. It only shows what is assigned to you.
@aufgaben-woche 15,181,1280,407 | Start at the top: **Overdue** means the due date has passed.
@aufgaben-woche 15,597,1280,74 | Below it comes **this week**, then the weeks after.
@glocke 264,44,344,98 | The **bell** tells you about new tasks. Click the message to open it.
@modal-aufgabe 315,268,612,60 | Open a task and read the **next step**. That is where you begin.
result: You know what to start with.
tip: Looking for something specific? Type a title, customer or number into the **search field** at the top left.
stuck: “My tasks” is empty | Nothing is assigned to you yet, or your account is not linked to an employee. Your admin sets that up.
stuck: A task has disappeared | It is done or on hold. Tick the matching box at the top to show it.
more: My tasks | user-handbuch/my-tasks
more: Bell | user-handbuch/bell-notifications
#### kalender | Calendar
goal: You see your week, plan tasks on days and enter absences.
who: Everyone
@kalender-woche 850,60,84,30 | In “My tasks”, choose **Calendar** at the top.
@kalender-woche 90,372,864,130 | For each day you see **what to work on and for how many hours**.
@kalender-woche 203,210,1028,119 | Drag a task onto a day. That day becomes its **new due date**.
@kalender-woche 1114,61,99,27 | Holiday, sick or training? Click **Absence**.
@abwesenheit-melden 22,22,262,398 | Choose **type and period**, half days work too. The right side shows which tasks are affected.
@abwesenheit-melden 790,390,136,34 | Click **Save absence**. It applies at once, no approval needed.
result: Your week is planned, and nobody schedules you while you are away.
tip: You can show the appointments from your office calendar: user settings, **Connect calendar**.
stuck: A task cannot be placed on the day | Past days are not possible. Or it is waiting for another task that finishes later.
stuck: The hours per day no longer fit | Click **Recalculate schedule**.
more: Calendar in “My tasks” | user-handbuch/calendar-in-my-tasks
more: Report absence | user-handbuch/report-absence
#### zeit | Track time
goal: Your working time is recorded on the right task.
who: Everyone who works on tasks
@modal-aufgabe 689,19,123,30 | Open the task and click **Time tracking** at the top.
@zeit-buchen 14,428,278,68 | Enter the hours under **Duration**, for example 1.5. You can then leave From and To empty.
@zeit-buchen 315,74,612,72 | Under **Activity text**, note briefly what you did.
@zeit-buchen 14,182,278,68 | Check the **activity type**. The default is usually right.
@zeit-buchen 852,462,76,38 | Click **Save**.
result: The hours appear in the list below and count in the project's target/actual comparison right away.
tip: **Save with AI text** turns your notes into a full sentence.
stuck: “Save” is disabled | The budget of this task has not been released yet. Talk to the project lead.
stuck: The software asks for a reason | This booking exceeds the budget. Explain briefly why.
stuck: The month is locked | Your admin has closed it for new bookings. Ask them about it.
more: Time tracking in the manual | user-handbuch/6-time-tracking
#### umplanen | Reschedule
goal: The plan is right again when something comes up or you are waiting for someone.
who: Everyone, for their own tasks
@board-uebersicht 1160,374,116,24 | Need more time? **+1w** on the card moves the due date by one week.
@aufgabe-budget 14,266,278,146 | For any other date, open the task and change **Due by**.
@modal-aufgabe 318,606,162,32 | Waiting for an answer? Tick **Waiting for feedback**.
@aufgaben-status 360,312,92,28 | Stuck for longer? Set the status to **On hold**. The task then no longer counts towards the workload.
@aufgabe-budget 14,22,278,68 | Should someone else take over? Choose them under **Assigned to**.
result: The plan shows what is really possible again. When you hand a task over, the new person is notified.
tip: Use the **notes** to say why something is moving. It saves questions later.
stuck: The new due date is not saved | The task depends on a predecessor that finishes later. The message names the earliest date.
stuck: The person you want is not in the list | You are not allowed to assign tasks to them. Ask the project lead.
more: Effects on save | user-handbuch/effects-on-save
more: Linking tasks | user-handbuch/linking-tasks-predecessors-and-successors
#### erledigen | Complete
goal: Finished tasks leave the board, and whoever is waiting for them finds out.
who: Everyone who works on tasks
@modal-aufgabe 689,19,123,30 | First check that all your **time** has been booked.
@board-uebersicht 1277,372,30,26 | Click the **green tick** on the card.
@aufgaben-status 360,285,60,26 | In “My tasks”, click the status and choose **Done**.
@aufgabe-verkettung 306,84,298,86 | If another task is waiting for yours, its owner gets the message **Ready to start**.
result: The task is off the board and no longer counts towards the workload.
tip: Only part of it is finished? Click **Done** next to the next step and enter what comes next.
stuck: The software asks about open predecessors | A task yours is waiting for is still open. You can continue anyway.
stuck: Marked as done by mistake | In “My tasks”, show the **completed** tasks and set the status back.
more: My tasks | user-handbuch/my-tasks
more: Linking tasks | user-handbuch/linking-tasks-predecessors-and-successors
### Review | Project leads
#### status | Status
goal: You can say at any time how a project is doing.
who: Project leads
@projektseite 14,143,240,56 | Open the project page. The top tells you whether the project is **on track** and, if not, why.
@projektseite 14,203,1320,190 | The fields below show **budget, booked time and open tasks**.
@projektplan 8,134,1000,34 | On the **Plan** tab you see how far the project is and how far it should be.
@board-menu 182,264,136,28 | For the report, open **☰ → AI weekly briefing** and click **Regenerate**.
result: You have the status in figures and a text you can copy and pass on.
tip: If you lead active projects, your weekly briefing has its own section on them. You can also have it created automatically every week.
stuck: The project says “Watch closely” | The reason is right below, usually overdue tasks. Sort them out or reschedule them.
stuck: Progress looks too low | Often tasks are finished but not yet set to Done.
more: Project page | user-handbuch/project-page
more: AI weekly briefing | user-handbuch/ai-weekly-briefing
more: Risk levels and project progress | user-handbuch/risk-levels-and-project-progress
#### sollist | Target/actual
goal: You see where more or less time was needed than planned.
who: Project leads
@sollist 378,142,610,132 | On the project page, open the **Times** tab. Target is the estimated hours, actual the booked ones.
@sollist 226,400,915,320 | Below you see the same for each **milestone and task**. Red means more booked than estimated. Click a task to see its individual bookings.
@sollist 792,50,338,38 | Use **From** and **To** to narrow the period.
@sollist 1136,50,120,38 | **Excel export** gives you everything as a spreadsheet, including every booking.
@zeitauswertung 20,72,546,58 | All projects of one month? You find them under **☰ → Time report**.
result: You know where hours are short and where some are left.
tip: Do not only look at the actual hours. The **forecast** includes the remaining work and shows earlier when things get tight.
stuck: The actual hours are too low | Someone has not booked yet, or the period is too narrow.
stuck: A task exceeds its budget | Talk to the person and clarify whether the budget has to be raised.
more: Target/actual comparison | user-handbuch/targetactual-comparison
more: Time report | user-handbuch/time-report-monthly-report
#### ueberblick | Portfolio
goal: You notice early which project needs attention.
who: Everyone with access to the portfolio
@portfolio-projekt 1009,8,98,32 | Click **Portfolio** at the top.
@portfolio-projekt 385,172,540,76 | Look at **critical tasks and red and yellow projects** first. A click filters the list.
@portfolio-projekt 19,382,824,275 | The list shows all open projects, the ones **at risk first**.
@portfolio-projekt 861,266,430,574 | Click a project. Its tasks appear on the right, along with **what is holding them up**.
result: You know which project to look after first.
tip: For a meeting, **Excel** at the top right gives you the same status as a file.
stuck: The icon is missing from the header | Your admin has to enable the portfolio for you.
stuck: A project is missing | Paused and closed projects do not appear here.
more: Portfolio | user-handbuch/portfolio
more: Risk levels and project progress | user-handbuch/risk-levels-and-project-progress
#### abschliessen | Close
goal: The project is closed and can still be found in the archive.
who: Project leads allowed to maintain master data
@sollist 378,142,610,240 | On the **Times** tab, check that all hours have been booked.
@stammdaten-projekte 318,184,230,60 | Open **☰ → Master data → Projects** and set the **project status** to **Closed**.
@projekt-abschliessen 14,95,578,136 | If tasks are still open, the software shows them to you.
@projekt-abschliessen 228,252,360,36 | Decide whether they count as **done** or are put **on hold**.
@archiv 18,72,496,40 | Later you find completed tasks under **☰ → Archive**.
result: The project is closed. Its completed tasks move to the archive by themselves after eight weeks.
tip: If a project is only on a break, choose **Paused** instead of Closed. When you resume it, the tasks get their old status back.
stuck: Closed too early | Set the project status back to **Active**.
stuck: You cannot find an old task | Search the archive. **Restore** brings it back to the board.
more: Projects and phases | user-handbuch/projects-and-phases
more: Archive | user-handbuch/archive

## nach | More, step by step
You do not have to learn everything at once. Here is one way to go about it. None of it is mandatory.
### Day 1
- Take the quick tour | #board
- Find your tasks | #finden
- Track time | #zeit
- Complete a task | #erledigen
### Week 1
- Plan in the calendar | #kalender
- Report vacation or sick leave | user-handbuch/report-absence
- Read the notices in the bell | user-handbuch/bell-notifications
### Later
- Search quickly with Ctrl + K | user-handbuch/command-palette
- Use keyboard shortcuts | user-handbuch/keyboard-shortcuts--legend
- Read the AI weekly briefing | user-handbuch/ai-weekly-briefing

## ueben | Try things out safely
Create a task of your own, for example “Practice” with your name, and assign it to yourself. Change whatever you like. Then delete it again: if you do not see the button for that, your admin can do it.

## admin | For admins: setting up
Set up the program in this order, each step builds on the one before. You find all areas in the account menu under Admin area.
- Sign in | Sign in with the initial password and set your own. Then choose the language. | /admin#users | user-handbuch/1-sign-in--first-start
- Connect AI (optional) | Enter provider and key and test the connection. Without AI you distribute tasks by hand. | /admin#ai | ki-funktionen/1-turning-the-ai-on-or-off-provider
- Employees and teams | Create an employee with weekly hours and skills for every person. They become the columns on the board. | /admin#employees | admin-handbuch/2-employees-dispatch-roles
- Templates | Adapt the milestones of the project template to your projects. | /admin#projects | admin-handbuch/project-templates-card
- Users and rights | Create the accounts, link each one to an employee and decide who may see and change what. | /admin#users | admin-handbuch/visibility-and-rights
- Backup | Check that the nightly backup runs and set up a copy in a second place. | /admin#backup | admin-handbuch/13-backup--database
- Integrations | Connect ERP, HubSpot or Outlook if you need them. This can wait until daily work runs smoothly. | /admin#hubspot | admin-handbuch/9-integrations

## einladen | Before you invite someone
Four things that make the first day work:
- Account linked to an employee | Otherwise “My tasks” stays empty.
- Rights set | People see what they need, and no more.
- First task assigned | So there is something to look at right after signing in.
- Contact person named | Someone in the company who can be asked.

## mail | Welcome email to copy
Replace the details in square brackets. It is better to pass on the initial password separately.
> Subject: Your access to Plan and Dispatch AI
>
> Hello [first name],
>
> from now on we plan our tasks and projects with Plan and Dispatch AI. It shows you what is coming up, and you track your time there.
>
> Address: [address of the program]
> Username: [username]
> I will send you the initial password separately.
>
> After signing in, take three minutes for the quick tour: click your initials at the top right, then “How it works”. Your first task is already waiting.
>
> If you have questions, ask [contact person].
>
> Best regards
> [your name]
