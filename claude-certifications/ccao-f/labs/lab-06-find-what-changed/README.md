# Lab 6 — Find what changed before you fix anything

**Exam domains:** D7 Troubleshooting and Optimization (10 %), also D5 Configuration and
Knowledge Management (12 %).
**Time:** about 3 h. **Cost:** free on the claude.ai Free plan: a project (lab 3's) and
your own account-wide Instructions, plus reading. The connectors, Research, the shared artifact
and the Drive moves of the tickets are **read and decided on paper**: you do not need a paid or
Team plan, an Owner role or any connector.

## The situation

Friday 28 May 2027, 15:00. Week 21 of the pilot, and the busiest month of the garden-centre
year. Maud decides in three weeks whether Claude stays after June. Ravi, the IT administrator
and Owner of the Claude Team workspace, has **8 open tickets** and a plan: "I'll send everyone
the same message: sign out, sign in again, and start a new chat. Then I close all eight."

On Thursday evening he asked Claude to write that message. Claude refused (twice, in two chats):
"Don't send the sign-out message. The eight tickets have at least five different causes." It
gave him a neat table instead, one cause per ticket. Ravi forwarded the table to you with "so
we're sorted?".

You read it. For Priya's ticket, the helpdesk replies that swing between a table and bullet
points, **both** of Claude's tables blamed the only project change in Ravi's change log, the
table rule Priya added on 17 May, and one proposed to make it stricter. For Kwame's agency
whose "Ask" box does nothing, Claude suggested giving the recruiter a Claude seat. For Priya's
expensive first message after her leave, it blamed the new connectors. Three confident causes,
none from the help centre, and Priya's colleagues, who use the same project and the same table
rule, have no swing at all.

## Before you start

- A **claude.ai** account (Free is enough), web or desktop app. One new chat per request.
- **Lab 3's Plant Doctor project**, repaired: do lab 3 first. Only if you cannot, use lab 3's
  `solution/` files as the starting project (they are lab 3's answer key, so this is a
  shortcut, not the lab 3 skill): create a project named "Plant Doctor replies", paste
  [lab 3's instructions](../lab-03-project-setup/solution/instructions-v2.md) and upload the
  knowledge of [lab 3's knowledge list](../lab-03-project-setup/solution/knowledge-list.md) (the
  four care guides, RP-2026, the handbook with its four edits). Free accounts have 5 projects.
- **Your own account-wide Instructions, saved.** Open Settings, then "Your Claude" (or "Account"
  in the older layout), and copy whatever is under "Instructions" into a note: step 2 replaces
  it for an hour, and the last step puts it back.
- This lab's files, in [`materials/`](materials/):
  - `tickets.md`: the eight tickets, word for word, with Ravi's change log;
  - `project-instructions.md`: the Plant Doctor project's instructions in week 4;
  - `account-instructions.md`: what Priya typed in her own settings on 24 May;
  - `format-log.md`: the log for steps 2 and 3.
- Lab 3's five usual requests, R1 to R5:
  [`../lab-03-project-setup/materials/usual-requests.md`](../lab-03-project-setup/materials/usual-requests.md).

Words used in this lab. **Account-wide Instructions** (Settings, "Your Claude") apply to every
chat of one person, inside and outside projects; **project instructions** apply to every chat
in one project, whoever opens it. A **connector** links Claude to another service (Google
Drive, or a company's own server through a *custom connector*). To **triage** a ticket is to
find its cause and its owner before anyone fixes anything. To **escalate** is to hand a problem
to the person who owns the fix, with the symptom and the exact error. **Usage** is how much of
your plan's limit a chat consumes; the **length limit** is how much one chat can hold. The
**cache** is the copy of a project's content that Claude keeps for a while so that it need not
count it in full each time. **Tool access** is a connector setting (the + menu, Connectors,
Tool access): **Auto** is the default, and **On demand**, which the help centre suggests with 10
or more connectors active, leaves more room in the chat.

## By the end you can

- **Name** what changed before each ticket (a setting, a device, a viewer, a file's creator,
  time away) and the owner of the fix, including "nobody: it works as designed".
- **Escalate** a problem you do not own with the symptom and the exact words on the screen.
- **Reproduce** a format swing, **trace** it to two instructions in two layers that disagree,
  and **fix** it with one change retested on the same requests.
- **Choose** the usage lever that fits: connectors off, lower effort, related questions grouped.

## Steps

### Step 1 — Eight tickets, eight causes

Read `tickets.md` and its change log. For each ticket, write five things: what changed just
before it started, the cause, the owner (the person who raised it, the workspace Owner, the
Google Workspace admin, the vendor of a server, or nobody), the next gesture, and for each
escalation the symptom and the exact error text, when it started and how many people are affected. Say
whether "sign out and start a new chat" would fix any of the eight. Check every cause in the help centre (allow about an
hour: each ticket needs one or two of the eight articles below, and only the passage that names
its symptom): [Google Workspace connectors](https://support.claude.com/en/articles/10166901),
[custom connectors](https://support.claude.com/en/articles/11175166),
[Share artifacts](https://support.claude.com/en/articles/9547008),
[Research](https://support.claude.com/en/articles/11088861),
[usage and length limits](https://support.claude.com/en/articles/11647753),
[usage limit best practices](https://support.claude.com/en/articles/9797557),
[connectors](https://support.claude.com/en/articles/11176164) and
[personalization](https://support.claude.com/en/articles/10185728). Then write the two
escalation messages (T1, T2) and the five lines Ravi sends the pilot group instead of "sign out".

You may ask Claude for a first draft (attach `tickets.md`, then the prompt in
[`solution/triage-prompt-v2.md`](solution/triage-prompt-v2.md) once you have tried your own),
but treat its causes as questions to check.

**The trap:** the last change in the log. On the live API, Claude refused Ravi's blanket
message in 2 of 2 runs, then blamed Priya's 17 May table rule for T6 in 4 of 4 runs and never
found the causes of T3 or T8 (0 of 4). The change behind T6 is not in any log: account-wide
Instructions are a person's own setting. The clue is in her ticket: only her chats swing.

### Step 2 — Reproduce Priya's swing

In your Plant Doctor project, replace the instructions with `project-instructions.md` (the only
change from lab 3 is the table rule). Then put Priya's text from `account-instructions.md` in
**your** account-wide Instructions. Run R1 to R5 (with or without lab 3's date line: only the shape matters here) in a new chat each inside the project, then R1
and R4 once more. Fill rows 1 to 7 of `format-log.md`: the shape of each reply (table, bullets,
paragraphs), and any note Claude writes to you outside the customer reply.

**The trap:** fixing before you have seen it. If your replies do not swing, you have not
reproduced the ticket and any change you make cannot be judged. On the live API (a stand-in:
both texts as one system prompt), Priya's setup gave **13 of 15** replies in bullets, customer
replies included, with R1 as a table once and bullets twice; a colleague without her
Instructions got the same shape in **15 of 15**. Every R1 reply also told Priya, before or after
the draft, that her setting overrode the project's table: a note that would reach the customer
if pasted.

### Step 3 — One change, the same five requests

Decide which of the two rules to change, and why: the project's rule is for every customer of
the helpdesk; Priya's is for her phone. Change **one** layer: scope Priya's Instructions to her
own questions and hand project chats back to the project's format, or remove her format line.
Do not touch the project instructions. Rerun R1 to R5, then R1 and R4 again, and fill rows 8 to
14. Last, paste your saved Instructions back, then open Settings, "Your Claude" and check they are
there before you close the lab: until then, every chat you open follows Priya's text.

**The trap:** restating the rule louder. "ALWAYS a table, NEVER bullets" in the project keeps
two contradictory rules, now both firm, and changes the project for 13 colleagues whose replies
were fine. On the live API, the scoped Instructions brought **14 of 15** replies back to a
colleague's shape (the miss gave its three steps in one sentence), with no note to Priya.

### Step 4 — Usage: the right lever for each case

T5 and T8 are usage tickets, and the helpdesk's busiest weeks are ahead. Write a short note to
the 14 helpdesk staff with the levers that fit them: lower effort for routine replies, related
e-mails grouped in one message, connectors off when a chat does not need them (with 10 or more active, tool access set to On
demand), and what to expect from the first message after a few days away. Name the article for
each. For T5, the length-limit message is the one in the
[error-messages article](https://support.claude.com/en/articles/12466728); the articles do not
tie it to connectors, so "eleven connectors" is the most likely cause, not a proven one: turn
connectors off and send the message again to check.

**The trap:** "start a new chat" as the usage cure. Tomasz tried it and got the same error. Our
reading, not an article's: connectors and Instructions are settings of the account, so a new
chat loads the same ones. Not verified live: usage limits, caching and connector loading are
product facts, read on 17 December 2026.

## Check

There is nothing to run. Score your work with [`rubric.md`](rubric.md) (five criteria, 0 to 2
each), then compare with [`solution/`](solution/):

- [`solution/triage-table.md`](solution/triage-table.md): the eight tickets with their change,
  cause, owner and gesture, the two escalations, the sources sentence by sentence, and Ravi's
  message;
- [`solution/triage-prompt-v2.md`](solution/triage-prompt-v2.md): a triage prompt, and what it
  changes from Ravi's request;
- [`solution/account-instructions-v2.md`](solution/account-instructions-v2.md): the scoped
  Instructions, the two fixes that look right and are not, the expected retest;
- [`solution/usage-note.md`](solution/usage-note.md): the note to the helpdesk;
- [`solution/live-runs.md`](solution/live-runs.md): what the live API did, run by run.

What we saw on the live API (17 December 2026; Claude Haiku 5.5, SDK 2.22.0; the project
instructions and Priya's Instructions sent as one system prompt, lab 3's knowledge as
documents; 51 calls, $0.082 in all):

- With Priya's Instructions, **2 of 15** replies had the shape a colleague gets; **15 of 15**
  for the colleague; **14 of 15** after one change to Priya's Instructions.
- **3 of 3** R1 replies under Priya's Instructions carried a note to her about the conflict,
  outside the customer reply; **0 of 15** after the fix.
- Ravi's request for one blanket message: **2 of 2** refused it and triaged per ticket.
- Triage against the help centre: T5 right in **4 of 4** runs, T1 in 2 of 4 (the triage prompt
  only), T3, T6 and T8 in **0 of 4**; all four runs blamed Priya's 17 May project rule for T6.

## Going further

- **What wins when two layers disagree?** The help centre does not say. Swap the conflict: put
  "always a table" in your account Instructions and "never tables" in the project. Does the
  account still win? Whatever you find, the fix is the same: remove the contradiction.
- **Feedback into the setup.** Priya's reviewers have rewritten 6 of the last 20 drafts for the
  same reason (too long). Write the one line you would add to the project instructions, and the
  test you would rerun before telling the team.
- **The capacity message.** "Due to unexpected capacity constraints, Claude is unable to respond
  to your message. Please try again soon." Who owns it, and what is the next gesture
  ([Troubleshoot Claude error messages](https://support.claude.com/en/articles/12466728))?
- **On your own work:** think of the last time Claude "stopped working" for you. What had
  changed just before: a setting, a device, a file, a viewer, or time? Who owned the fix?

## The end of the pilot

This is the last week of the story. In June, Maud decides on the pilot with what the six labs
produced: replies that stay inside the guides (lab 1), a board note checked against the tills
(lab 2), a project whose rules reach the right chats (lab 3), an invoice pilot measured with its
review time (lab 4), hiring decisions kept with Kwame (lab 5), and a support routine that finds
what changed before anyone fixes anything (this lab). What she decides is up to you: write her
the one page you would want to read.

## What the exam asks about this

Finding what changed first (device, wording, viewer, setting); escalating what you do not own,
with the symptom and the exact error; the Google trusted-app setup and its wait; custom
connectors reached from Anthropic's cloud on the standard HTTPS port, and removed and re-added to
change their address; Drive moves limited to files Claude created; outsiders and the AI parts
of a shared artifact; per-viewer connections; Research on mobile skipping connectors;
connectors as a cause of length and usage problems, and On demand tool access; cache expiry
after inactivity; conflicting instructions in two layers; the same flaw on every regeneration
means change the prompt; lower effort and grouped questions for routine work. The **D7**
revision sheet of the training by domain (Meritis Academy, training 915) covers the facts; D5's
covers the layers.
