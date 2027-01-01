# How Plan and Dispatch AI works
<!-- erzeugt von tools/build_guide.py, nicht von Hand ändern -->

<!-- help: guide.rundblick -->
## Quick tour

Five stops, about three minutes. Stop or skip ahead whenever you like.

- Inbox: Tasks that nobody has taken on yet arrive here.
- Column: Every person has their own column on the board with their tasks.
- Effort: How many hours a task is estimated to take.
- Budget: How many hours have been approved for it.

<!-- help: guide.board -->
### The board shows all open tasks

1. On the left is the **Inbox**. New tasks wait here until someone takes them on.
2. Next to it, every person has **their own column**. Each card is a task.
3. The figure at the top compares **planned and available hours**. Red means it is too much.

<!-- help: guide.aufgabe -->
### Click a card to open the task

1. On the left are the planning essentials: **who, by when and how many hours**.
2. On the right you see what it is about and, above all, the **next step**.
3. Use **Time tracking** to enter how long you worked.

<!-- help: guide.meine -->
### “My tasks” shows only your own work

1. Your tasks, arranged by week, **customer** or calendar. A red date is overdue.
2. In the **calendar** you drag a task to the day you want to have it done.
3. The **bell** tells you about new tasks and important changes.

<!-- help: guide.projekt -->
### Every project has its own page

1. The **overview** shows at a glance whether a project is on track and what is still open.
2. The **Plan** tab places all tasks on a timeline.

<!-- help: guide.auswertung -->
### Reports answer one question: can we make it?

1. **Target/actual** compares the estimated hours with the hours booked.
2. The **workload** view shows, week by week, who has room and who has too much.
3. The **portfolio** brings all projects together. You see it if your admin has enabled it for you.

<!-- help: guide.prozess -->
## How a project runs

From the customer to completion. Click a step to see it.

- **Prepare:** Add a customer, Create a project, Create tasks
- **Plan:** Assign and plan, Project plan
- **Work:** Find your tasks, Calendar, Track time, Reschedule, Complete
- **Review:** Status, Target/actual, Portfolio, Close

<!-- help: guide.kunde -->
### Add a customer

The customer is on file with address and contact person.

1. Open the **☰** menu at the top right and choose **Master data**.
2. On the Customers tab, click **New customer**. First check that it does not exist yet.
3. Enter the **company name** and, if there is one, the customer number.
4. Add **address and contact details**, then click **Save** below them.
5. Under **Contacts**, add the person you deal with.

Result: You can pick the customer when you create projects and tasks.

- The menu item or the fields are locked: You are not allowed to maintain master data. Your admin can grant that right.
- You cannot find a customer: It may be released for another location only. Ask your admin before creating it twice.

<!-- help: guide.projekt-anlegen -->
### Create a project

The project has a lead, milestones and, if agreed, a budget.

1. Open **☰ → Master data → Projects** and click **Add project**.
2. Choose the **customer** and give the project a name.
3. Choose the **template** and the **project lead**. The template comes with ready-made milestones.
4. Enter the dates: what the client **requests** and what you **commit** to.
5. If hours have been agreed, enter them as the **project budget**.
6. Click **Save**.

Result: The project exists and you can assign tasks to it.

- The customer is not in the list: Create it first, see step 1.
- The project budget cannot be changed: Only planners and administrators may do that.

<!-- help: guide.aufgaben-anlegen -->
### Create tasks

All work is in the software as tasks: typed in, or taken from an email, a quote or Excel.

1. Click the **plus** at the top.
2. Enter a **title** and choose customer and project. That is enough to start with.
3. Or paste an email or note on the left and click **Create task**. The AI fills in the fields.
4. A whole quote? With **☰ → Import order** the AI turns it into a task list for you to review.
5. Bring in an Excel list with **☰ → Import tasks**.

Result: Tasks without an owner wait in the inbox.

- The AI leaves the customer empty: It is not in the master data yet. Create it or type it in.
- “Import order” is missing from the menu: Only project leads, planners and administrators see it.

<!-- help: guide.verteilen -->
### Assign and plan

Every task has an owner, a due date, an effort and a released budget.

1. Open a task in the **Inbox**, or drag its card straight into a person's column.
2. Under **Assigned to**, choose who takes it on.
3. Fill in **Due by** and **Effort**. The software uses them to plan the days.
4. In the Budget block, tick **Budget released**. As a rule, time can only be booked after that.
5. Click **Save**. The person is notified through the bell.

Result: The task is in the person's column and counts towards their workload.

- The hours at the top of the column are red: The person is overbooked. Choose a later due date or someone else.
- The “Budget released” box cannot be ticked: Only planners, administrators and the project lead may release a budget.

<!-- help: guide.projektplan -->
### Project plan

Milestones and target date are set, and every task has its place on the timeline.

1. For each milestone, enter how many **weeks before the target date** it should be done.
2. Set the **target date**, either in the master data or right in the project plan.
3. The software works out the **milestone dates**. You see them before you apply them.
4. On the project page, the **Plan** tab shows all milestones and tasks week by week.
5. If something does not fit, **drag the task to another week** and click Save.

Result: Everyone sees what has to be done by when, and the software warns you if the target date is at risk.

- A task is missing from the timeline: It has no due date, or it is not assigned to the project.
- A card cannot be dragged: That only works in the week view. Switch to **Week** at the top.

<!-- help: guide.finden -->
### Find your tasks

You know what is due for you today.

1. Click **My tasks** at the top. It only shows what is assigned to you.
2. Start at the top: **Overdue** means the due date has passed.
3. Below it comes **this week**, then the weeks after.
4. The **bell** tells you about new tasks. Click the message to open it.
5. Open a task and read the **next step**. That is where you begin.

Result: You know what to start with.

- “My tasks” is empty: Nothing is assigned to you yet, or your account is not linked to an employee. Your admin sets that up.
- A task has disappeared: It is done or on hold. Tick the matching box at the top to show it.

<!-- help: guide.kalender -->
### Calendar

You see your week, plan tasks on days and enter absences.

1. In “My tasks”, choose **Calendar** at the top.
2. For each day you see **what to work on and for how many hours**.
3. Drag a task onto a day. That day becomes its **new due date**.
4. Holiday, sick or training? Click **Absence**.
5. Choose **type and period**, half days work too. The right side shows which tasks are affected.
6. Click **Save absence**. It applies at once, no approval needed.

Result: Your week is planned, and nobody schedules you while you are away.

- A task cannot be placed on the day: Past days are not possible. Or it is waiting for another task that finishes later.
- The hours per day no longer fit: Click **Recalculate schedule**.

<!-- help: guide.zeit -->
### Track time

Your working time is recorded on the right task.

1. Open the task and click **Time tracking** at the top.
2. Enter the hours under **Duration**, for example 1.5. You can then leave From and To empty.
3. Under **Activity text**, note briefly what you did.
4. Check the **activity type**. The default is usually right.
5. Click **Save**.

Result: The hours appear in the list below and count in the project's target/actual comparison right away.

- “Save” is disabled: The budget of this task has not been released yet. Talk to the project lead.
- The software asks for a reason: This booking exceeds the budget. Explain briefly why.
- The month is locked: Your admin has closed it for new bookings. Ask them about it.

<!-- help: guide.umplanen -->
### Reschedule

The plan is right again when something comes up or you are waiting for someone.

1. Need more time? **+1w** on the card moves the due date by one week.
2. For any other date, open the task and change **Due by**.
3. Waiting for an answer? Tick **Waiting for feedback**.
4. Stuck for longer? Set the status to **On hold**. The task then no longer counts towards the workload.
5. Should someone else take over? Choose them under **Assigned to**.

Result: The plan shows what is really possible again. When you hand a task over, the new person is notified.

- The new due date is not saved: The task depends on a predecessor that finishes later. The message names the earliest date.
- The person you want is not in the list: You are not allowed to assign tasks to them. Ask the project lead.

<!-- help: guide.erledigen -->
### Complete

Finished tasks leave the board, and whoever is waiting for them finds out.

1. First check that all your **time** has been booked.
2. Click the **green tick** on the card.
3. In “My tasks”, click the status and choose **Done**.
4. If another task is waiting for yours, its owner gets the message **Ready to start**.

Result: The task is off the board and no longer counts towards the workload.

- The software asks about open predecessors: A task yours is waiting for is still open. You can continue anyway.
- Marked as done by mistake: In “My tasks”, show the **completed** tasks and set the status back.

<!-- help: guide.status -->
### Status

You can say at any time how a project is doing.

1. Open the project page. The top tells you whether the project is **on track** and, if not, why.
2. The fields below show **budget, booked time and open tasks**.
3. On the **Plan** tab you see how far the project is and how far it should be.
4. For the report, open **☰ → AI weekly briefing** and click **Regenerate**.

Result: You have the status in figures and a text you can copy and pass on.

- The project says “Watch closely”: The reason is right below, usually overdue tasks. Sort them out or reschedule them.
- Progress looks too low: Often tasks are finished but not yet set to Done.

<!-- help: guide.sollist -->
### Target/actual

You see where more or less time was needed than planned.

1. On the project page, open the **Times** tab. Target is the estimated hours, actual the booked ones.
2. Below you see the same for each **milestone and task**. Red means more booked than estimated. Click a task to see its individual bookings.
3. Use **From** and **To** to narrow the period.
4. **Excel export** gives you everything as a spreadsheet, including every booking.
5. All projects of one month? You find them under **☰ → Time report**.

Result: You know where hours are short and where some are left.

- The actual hours are too low: Someone has not booked yet, or the period is too narrow.
- A task exceeds its budget: Talk to the person and clarify whether the budget has to be raised.

<!-- help: guide.ueberblick -->
### Portfolio

You notice early which project needs attention.

1. Click **Portfolio** at the top.
2. Look at **critical tasks and red and yellow projects** first. A click filters the list.
3. The list shows all open projects, the ones **at risk first**.
4. Click a project. Its tasks appear on the right, along with **what is holding them up**.

Result: You know which project to look after first.

- The icon is missing from the header: Your admin has to enable the portfolio for you.
- A project is missing: Paused and closed projects do not appear here.

<!-- help: guide.abschliessen -->
### Close

The project is closed and can still be found in the archive.

1. On the **Times** tab, check that all hours have been booked.
2. Open **☰ → Master data → Projects** and set the **project status** to **Closed**.
3. If tasks are still open, the software shows them to you.
4. Decide whether they count as **done** or are put **on hold**.
5. Later you find completed tasks under **☰ → Archive**.

Result: The project is closed. Its completed tasks move to the archive by themselves after eight weeks.

- Closed too early: Set the project status back to **Active**.
- You cannot find an old task: Search the archive. **Restore** brings it back to the board.

<!-- help: guide.nach -->
## More, step by step

You do not have to learn everything at once. Here is one way to go about it. None of it is mandatory.

- **Day 1:** Take the quick tour, Find your tasks, Track time, Complete a task
- **Week 1:** Plan in the calendar, Report vacation or sick leave, Read the notices in the bell
- **Later:** Search quickly with Ctrl + K, Use keyboard shortcuts, Read the AI weekly briefing

<!-- help: guide.ueben -->
## Try things out safely

Create a task of your own, for example “Practice” with your name, and assign it to yourself. Change whatever you like. Then delete it again: if you do not see the button for that, your admin can do it.

<!-- help: guide.admin -->
## For admins: setting up

Set up the program in this order, each step builds on the one before. You find all areas in the account menu under Admin area.

1. **Sign in:** Sign in with the initial password and set your own. Then choose the language.
2. **Connect AI (optional):** Enter provider and key and test the connection. Without AI you distribute tasks by hand.
3. **Employees and teams:** Create an employee with weekly hours and skills for every person. They become the columns on the board.
4. **Templates:** Adapt the milestones of the project template to your projects.
5. **Users and rights:** Create the accounts, link each one to an employee and decide who may see and change what.
6. **Backup:** Check that the nightly backup runs and set up a copy in a second place.
7. **Integrations:** Connect ERP, HubSpot or Outlook if you need them. This can wait until daily work runs smoothly.

<!-- help: guide.einladen -->
## Before you invite someone

Four things that make the first day work:

- **Account linked to an employee:** Otherwise “My tasks” stays empty.
- **Rights set:** People see what they need, and no more.
- **First task assigned:** So there is something to look at right after signing in.
- **Contact person named:** Someone in the company who can be asked.
