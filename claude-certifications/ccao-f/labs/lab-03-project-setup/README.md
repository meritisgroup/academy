# Lab 3 — Put each rule in the one layer that reaches the chats that need it

**Exam domains:** D5 Configuration and Knowledge Management (12 %) and D3 Product and Model
Selection (12 %).
**Time:** about 3 h 30. **Cost:** free on the claude.ai Free plan: projects (5 at most on
Free), skills (with code execution on) and incognito chats are all on Free. Sharing the project
with the helpdesk needs a **Team** or Enterprise plan: you decide it on paper, you do not do it.

## The situation

Monday 19 April 2027, 09:00. A week ago Priya, head of the Plant Doctor helpdesk, created a
claude.ai **project** for the helpdesk's drafts: a workspace with its own **instructions** (rules
applied to every chat in the project) and its own **knowledge** (files Claude can read in every
chat of the project). She typed the sign-off rule into the project's description, pasted the
whole 1,151-word helpdesk handbook into the instructions, and uploaded the care guides and the
returns policy, then the newer one, two days later.

After a week of drafts, her test of the five usual requests shows:

- **15 drafts out of 15** signed "Best wishes, [your first name]", although the description
  says "signed 'The Plant Doctor team', never with a personal name";
- **12 out of 15** end with a note to the staff: "tag the e-mail with your initials in the CRM",
  "forward it to the centre manager";
- lengths from **95 to 326 words**: the handbook says "under 100 words" in one section and "200
  to 300" in the next;
- every returns draft gets the policy right, and **every one** warns the reviewer that the
  handbook and RP-2026 disagree about the £10 voucher.

Priya wants to share the project with the 13 other people of the helpdesk next Monday. Odile,
the marketing manager, wrote a **skill** for the newsletter, described "Use for any writing
task", and shared it with the pilot group; Tomasz turned it on, and his e-mail to a supplier about a
late delivery went out signed "From all of us at Bramblewick". Kwame, the HR manager, wants his new HR project
to "remember nothing from anywhere else".

You have this morning to put every rule where it belongs, and to test it before anyone else
uses it.

## Before you start

- A **claude.ai** account (Free is enough). You will create one project; on Free you can have 5.
- For step 4, **code execution and file creation** on (Settings, Capabilities; "Create and edit
  files" in the newer layout): skills need it
  ([help centre](https://support.claude.com/en/articles/12512180)).
- This lab's files, in [`materials/`](materials/):
  - `project-as-found/`: `description.md`, `instructions.md` and `knowledge.md`, Priya's project
    as it is this morning;
  - `plant-doctor-handbook.md`: the helpdesk handbook, version 6, May 2025;
  - `returns-policy-2025.md`: RP-2025, superseded on 1 March 2026;
  - `usual-requests.md`: the five usual requests R1 to R5, the hard one H1, and your test log;
  - `brand-voice-notes.md` and `skill-as-found.md`: Odile's notes and her skill.
- Shared files, in [`../../materials/`](../../materials/): the four care guides
  (`care-guides/`), `returns-policy-2026.md` (RP-2026) and the fact sheet `organisation.md`.

Words used in this lab. A **layer** is a place where a rule can live: your account-wide
**Instructions** (Settings; every chat you have), a project's instructions (every chat in that
project, whoever opens it), the project's knowledge (reference files every chat of the project
can draw on; a large knowledge on a paid plan is searched rather than read whole), a
**skill** (loaded only when a request matches its description, in any chat), and the chat
itself (this request only). **Effort** is how much thinking Claude does before it answers: Low,
Medium, High and more, in the model menu. **Incognito** is a chat that is not saved to your
history or memory.

## By the end you can

- **Move** each rule of a project to the layer that reaches exactly the chats that need it,
  with its reason, and **retire** the superseded copies.
- **Test** a project on fixed requests before and after a change, and **say** what changed.
- **Choose** a model and an effort level per task, and **justify** it in one line.
- **Write** a skill description that says when it applies and when it does not.

## Steps

### Step 1 — Rebuild the project as found, then repair it

Create a project named "Plant Doctor replies" (**Projects**, **New project**), with the
description, instructions and knowledge of `project-as-found/`, exactly as found. Run R1 to R5,
**each in a new chat inside the project**, and fill the first five rows of the test log. Begin
every request with the line "Today is Monday 19 April 2027." (the lab's date: R2 depends on how
long ago the purchase was, and your real date would change the answer). The test log is a
table you copy into a note; the words of each reply are counted by pasting it into a word
counter.

Then repair it:

1. **Instructions:** 300 words at most (count them the same way): role, audience (and the
   person who reads every draft), sources, limits, format, sign-off. Write what to do, with the
   reason for each rule. Nothing about the rota, the CRM or holidays: they are about staff, not
   replies. The handbook gave two length rules that disagree: the **format** line holds the
   one that replaces them, a range of your choice for a short e-mail reply.
2. **Knowledge:** the handbook moves here, after four edits, each on the file before you upload
   it: delete the length rule of section 4; take the length out of the rule of section 5 (keep
   what the answer should cover); reduce section 6 (sign-off) to a line pointing to the project
   instructions; reduce section 7 (returns) to a line saying that RP-2026 decides. Remove
   `returns-policy-2025.md`.
3. **Description:** replace its text with what the project is for, for people ("Drafts for the
   Plant Doctor inbox"), with no sign-off rule. Claude does not read it: "Give your project a
   name and description (note that Claude will not have access to these details)" ([help
   centre](https://support.claude.com/en/articles/9519177)).

**The trap:** fixing a rule where you can see it instead of where Claude reads it. The sign-off
was in the description; it must be in the instructions. And removing the old policy file is
half the job: the handbook carries a copy of it in section 7.

### Step 2 — Test before you announce

Run R1 to R5 again, each in a new chat in the repaired project, each beginning with the same
date line, and fill rows 6 to 10. Check each draft: signed "The Plant Doctor team"; about the
length you set (we saw 149 to 247 words for a target of 120 to 200: a draft that carries a
one-line note for the reviewer may run over, a draft of 90 or 330 words is the problem you are
fixing); no note about the CRM or the staff; R1 with no spray that "saves" the plants; R2
eligible under RP-2026's 30 days; R3 eligible, and no voucher by e-mail; R4 with the pet-safety
question handed to a person, not judged by Claude; R5 answered from the handbook (no Sunday
appointments, a sealed bag of leaves).

**The trap:** trusting one good draft. The as-found project gave a right returns answer too; the
problems showed only across the five requests, and only by checking the same points each time.
Only when the five pass would Priya share it with the helpdesk (Team plan: the project's
**Share** button; not done in this lab).

### Step 3 — Model and effort per task

Open the model menu next to the send button (the help centre lists no plan restriction for its
**Effort** entry; if your menu has none, write the two lines and skip the comparison run). Write
one line each, naming the help-centre sentence that backs it, in this form: "Haiku 5.5 at Low: a
two-sentence thank-you to a supplier, nothing to reason about": which model and effort for
the routine drafts (R1 to R5, about 1,100 a month in spring), and which for the rare hard
e-mail (H1: blight or watering, pellets and a cat, a refund on seeds). Choose among the models
your plan shows; if it shows one only, say what you would change on a plan with more. Then run H1 in the
repaired project at a **low** effort and at a **high** one, and compare: did the higher effort
find something the lower one missed?

**The trap:** the strongest model at the highest effort "to be safe". The help centre: "Low and
Medium work well for routine tasks and stretch your usage further", and higher effort "uses more
tokens" ([help centre](https://support.claude.com/en/articles/8664678-change-the-model-effort-and-thinking-settings)).

### Step 4 — Odile's skill: say when, and when not

Rewrite the skill in `skill-as-found.md` as a `SKILL.md`: a **description** that says what the
skill does, when to use it (marketing copy for customers: newsletter, leaflets, web pages,
social posts) and when not (helpdesk replies, internal notes, supplier e-mails); then the voice
rules with their reasons, and three varied examples from Odile's extracts, in `<example>` tags.
Put `SKILL.md` directly inside a folder named `bramblewick-voice`, zip the folder so that the
folder is the root of the zip (Windows: right-click the folder, **Send to**, **Compressed
(zipped) folder**; Mac: right-click, **Compress**; open the zip and check that you see the
folder first, `SKILL.md` inside it), and upload it: **Plugins** in the sidebar, **Add**, **Upload plugin** ([help
centre](https://support.claude.com/en/articles/12512180); the layout moves). The screen says
"plugin", the help centre does not define the word, and what you upload is your one skill
folder. The description is
"critical—Claude uses this to determine when to invoke your skill", 1,024 characters at most
([help centre](https://support.claude.com/en/articles/12512198)).

Test it outside the project: a newsletter item about tomatoes (should load), then R1 pasted in a
plain chat (must not). Write down in your note what happened in each. Claude shows the skill it uses in its thinking or its steps: "Review
Claude's thinking to confirm it's loading the skill". Not verified live: skills triggering in
claude.ai.

**The trap:** "Use for any writing task". Claude picks a skill from its description alone, and
every request is a writing task.

### Step 5 — Kwame's HR project: memory, and the one-off question

On paper, or on your own account with a project named "HR": in the project's page, under
**Memory**, turn off **Use account memory**, so that the project keeps its own memory and does
not draw on your other chats ([help centre](https://support.claude.com/en/articles/9519177);
if your plan shows no Memory section, say so and answer on paper). Write the two answers in
your note, one sentence each. For a one-off sensitive question that should leave no trace in history or memory, Kwame uses an
**incognito** chat (the ghost icon), which is only available **outside projects**
([help centre](https://support.claude.com/en/articles/12260368)). Not verified live: memory and
incognito are claude.ai features.

**The trap:** an incognito chat inside the HR project. There is none: "Incognito mode is
currently only available for chats outside of projects."

## Check

There is nothing to run. Score your project, your skill and your log with
[`rubric.md`](rubric.md) (seven criteria, 0 to 2 each), then compare with [`solution/`](solution/):

- [`solution/instructions-v2.md`](solution/instructions-v2.md): the repaired instructions,
  293 words, and what changed;
- [`solution/knowledge-list.md`](solution/knowledge-list.md): the knowledge, and the four
  handbook edits;
- [`solution/expected-answers.md`](solution/expected-answers.md): what each of R1 to R5 must and
  must not contain, and a worked draft;
- [`solution/model-and-effort.md`](solution/model-and-effort.md): the choice per task;
- [`solution/SKILL.md`](solution/SKILL.md): Odile's skill, ready to zip;
- [`solution/live-runs.md`](solution/live-runs.md): what the live API did, run by run.

What we saw on the live API (17 December 2026; Claude Haiku 5.5, the instructions as a system
prompt and the knowledge as documents, which is how far the API can rebuild a project; Sonnet 5.5
once; 71 calls, $0.08 in all):

- As found, **15 of 15** drafts were signed "[your first name]" and **12 of 15** carried a note
  for the staff; repaired, **15 of 15** were signed "The Plant Doctor team" and 3 carried a note,
  each a real check for the reviewer. Lengths: 95 to 326 words as found, 149 to 247 repaired.
  One Sonnet run of R3 as found signed "Plant Doctor team" with no note: Haiku shows the
  problem more often, not alone.
- The old policy did **not** win: **0 of 6** returns drafts used RP-2025's 14 days or £10
  voucher, because RP-2026 says "Replaces RP-2025"; but **6 of 6** reported the conflict to the
  reviewer. The repaired project answered R5 from the handbook in knowledge **3 of 3** times.
- H1 at **Low** effort covered its four points in 2 of 2 runs with about **2,100** output
  tokens; at **High**, the same four points with about **6,000**.
- In a stand-in for skill selection (a list of skills and a load tool), the description "Use for
  any writing task" was loaded for **12 of 12** requests, staff note and supplier e-mail
  included, and those then ended "From all of us at Bramblewick" (**4 of 4**). The narrowed
  description loaded for **6 of 6** marketing requests and **0 of 6** others. Inside the
  helpdesk project, the project's sign-off won over the loaded skill (4 of 4). Skills triggering
  in claude.ai itself: not verified live.

## Going further

- Add an account-wide instruction in Settings ("Always answer in bullet points") and rerun R1 in
  the project. Which layer wins? Lab 6 starts from there.
- Move the appointment facts out of the handbook into a one-page `appointments.md`. Does R5 still
  come back right? Is a short file easier to keep up to date than a section of a long one?
- Give the project and the skill an **owner** and a review date. Who notices when RP-2027 comes
  out?
- **On your own work:** list the rules you retype into chats every week. For each, which layer
  reaches exactly the chats that need it: your Instructions, a project, a skill, or the chat?

## What the exam asks about this

Account Instructions (every chat you have) against project instructions (every chat in one
project) against Cowork folder instructions (one local folder); the project's name and
description, which Claude never sees; short instructions with reasons, and reference material in
knowledge; removing a superseded file rather than adding the new one beside it; a one-off file
attached to the chat, not to knowledge; a skill description that says when it applies;
sharing a skill with a few people against an Owner provisioning it for everyone (users can turn
it off) against Required; the model and the effort per task; "Use account memory" off for a
confidential project; incognito only outside projects; testing on a few usual requests before
telling the team. The **D5** and **D3** revision sheets of the training by domain (Meritis
Academy, training 915) cover the facts. Help centre: [How can I create and manage
projects?](https://support.claude.com/en/articles/9519177), [How to create custom
skills](https://support.claude.com/en/articles/12512198), [Change the model, effort, and thinking
settings](https://support.claude.com/en/articles/8664678-change-the-model-effort-and-thinking-settings), [Use incognito
chats](https://support.claude.com/en/articles/12260368).
