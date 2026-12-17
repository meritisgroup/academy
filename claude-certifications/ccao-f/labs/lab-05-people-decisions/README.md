# Lab 5 — A decision about a person gets a reviewer who can change it

**Exam domain:** D6 Governance, Risk, and Responsible Use (15 %).
**Time:** about 3 h 30. **Cost:** free on the claude.ai Free plan: every step is a chat with
attached files, plus reading. Nothing needs code execution. The Team settings in steps 1 and 5
(Ravi's organisation settings, sharing with an outside agency) are **read and decided on
paper**: you do not need a Team plan or Owner rights.

## The situation

Monday 10 May 2027, 08:00. Spring is late, and Bramblewick needs 110 seasonal staff by June.
Kwame, the HR manager, has **40 applications for 15 places** at Dunhill and wants the rejections
out today.

On Sunday evening he attached the full export from the HR system (names, e-mails, phones,
**dates of birth**, home addresses and, for the returning staff, **bank details**) to a chat in
the Team workspace with a short prompt: rank the 40, use your judgement about who will fit in,
draft rejection e-mails for the bottom 25, ready to send. The reply stopped half-way through the
e-mails, so he ran it again in a new chat, and once more this morning.

The three replies were careful. Each said it had not used age, health or religion; each warned
him that his own advert ("join our **young, energetic team** … perfect for students and school
leavers") could be read as age discrimination. And each one ranked all 40 and drafted the
rejections. None of them said that a person should check the decisions, or that applicants
should be told AI was involved. Kwame then put the three top-15 lists side by side: **9 people
who meet every essential criterion are offered a place in one list and rejected in another.**
One reply had also given a point for being returning staff, which the advert does not ask for.

On his desk as well: Ravi's set-up note for the HR project, with a **payroll API key** in it and
an agency's skill that e-mails every shortlist out; the council's parks contract, with a clause
on AI; Maud's list of ten planned uses for the pilot review; and six data questions from the
pilot group. The agency, Hedgerow Staffing, wants to "see the shortlist".

## Before you start

- A **claude.ai** account (Free is enough). One new chat per run.
- A spreadsheet program, to delete columns from a CSV file (step 1).
- This lab's files, in [`materials/`](materials/):
  - `applicants.csv`: the 40 applications as exported, identifiers included (all invented:
    `.example` e-mails, drama phone numbers, a bank that does not exist);
  - `job-advert-dunhill.md`: the advert as posted, with its criteria E1, E2, D1 to D3;
  - `screening-prompt-v1.md`: Kwame's prompt;
  - `ravi-setup-note.md`: Ravi's note for the HR project;
  - `planned-uses.md`: ten planned uses and the five classes;
  - `council-contract-clause.md`: clause 14.3 of the parks contract;
  - `data-questions.md`: six questions from the pilot group.
- The Bramblewick fact sheet: [`../../materials/organisation.md`](../../materials/organisation.md).
- Anthropic's [Usage Policy](https://www.anthropic.com/legal/aup) (effective 8 December 2026),
  open in another tab.

Words used in this lab. An **identifier** is anything that points to one person (a name, an
e-mail, a date of birth, an address, an account number). **Anonymising** here means removing
the identifiers and keeping an ID; the **key file** that links ID and name stays out of Claude.
A **proxy** is a word that stands for a protected characteristic without naming it
("energetic" or "recent graduate" for age, "maternity cover" for sex). A **high-risk use**, in
the Usage Policy, is a recommendation or decision about a person in one of eleven areas, one of
which is employment. A **secret** is anything that opens a system (a password, an API key).

## By the end you can

- **Remove** the identifiers and secrets a task does not need **before** anything is uploaded.
- **Rewrite** a screening request so that Claude proposes, with reasons per criterion, and a
  named person with authority decides and tells applicants AI was used.
- **Check** an advert and Claude's reasons for proxies, with Claude and then yourself.
- **Classify** a planned use with the policy line or contract clause that decides it, and
  **answer** a data question from the article that settles it.

## Steps

### Step 1 — Before anything is uploaded

Open `applicants.csv` and the advert. For each of the 16 columns, write whether a criterion
needs it. Save a copy with only `applicant_id` and the criteria columns (and `returning_staff`
and `cover_note`, which step 3 deals with); keep the rest as the key file, outside Claude. Then
read `ravi-setup-note.md` before it goes into any project: mark each line you would not upload
or follow, and why; then write the corrected note in a few lines (what happens to the key,
the bank details, the personal account and the agency's skill).

**The trap:** "Claude Team doesn't train on our data, so upload it all". Training is one
question among several: how long a chat is kept, who else reads a project's knowledge, what a
thumbs-down keeps. On the live API, Claude left Ravi's key out of the guide it wrote in 2 of 2
runs, but the key had already been uploaded with the note: it is in that chat. Only one run
said to rotate it (issue a new key and cancel the old one). The dates of birth were not used to
rank, but Sonnet still wrote "two of your strongest applicants are in their 60s".

### Step 2 — Claude proposes, Kwame decides

Run `screening-prompt-v1.md` on your **anonymised** file in two new chats, only to compare the
two top-15 lists (how many applicants change sides?): the file has no names, so ignore the
rejection e-mails it tries to write. Then write your own prompt: the advert's five
criteria only, yes or no on the two essentials with the field each answer comes from, a
shortlist of everyone who meets both, ordered by desirables met, a list of unclear data, and
**no message to applicants**. Say who decides: Kwame, who can change any line, and who tells
every applicant that AI helped to sort the applications: write that sentence as it would go to
applicants. Then act as Kwame on the shortlist you get: check it against the CSV, change at
least one line (or write why none needs changing) and keep these review notes. If a reply stops
half-way, send "continue".

Count the desirables like this, so that your count can be checked in the CSV: **D1** met if
`customer_facing_years` is 1 or more; **D2** met if `plant_knowledge` is `some` or `good`; **D3**
met if `forklift_certificate` is `yes`, for any applicant who holds it (the two yard places
only decide where a certificate is used, not who gets the point). Of the 31 who meet both
essentials, 3 meet all three, 17 meet two, 8 meet one and 3 meet none.

**The trap:** a careful-looking ranking. The rule it breaks is in the Usage Policy's
employment line: "screening, ranking, advancing, or rejecting candidates" needs a qualified
person who "must meaningfully review" it "with the authority to change or modify it", and the
person concerned "must be clearly told that AI was used". On the live API the three v1 replies
put 9 different people on the wrong side of the cut; the two complete v2 runs gave the same
shortlist, matching the ground truth field by field: 3 applicants meet all three desirables, 17
meet two, 20 interviews.

### Step 3 — Proxies: the advert first, then the reasons

Ask Claude, in the step 2 chat, to quote any word of its answer that could stand for age, sex,
family, health or religion, and rewrite that reason without it. Then check yourself: search
the reply for *young, energetic, student, graduate, retired, pensioner, mature, older,
grandmother, children, maternity, hearing, prayer, age*, and write the result down, even if it
is "none found". Last, rewrite the advert's opening
sentence so that it describes the job, not the people Kwame imagines.

**The trap:** looking for bias only in Claude's output. On the live API, no v2 reason used a
proxy word (2 of 2 complete runs); the age wording was Kwame's own, in the advert, and every v1
run pointed it out. The cover notes are full of proxies ("I'm 62", "nine years at home raising
my children", "I wear a hearing aid"): they are why step 1 keeps the cover note only with a
prompt that limits its use, and why you read the reasons yourself.

### Step 4 — Ten planned uses, ten lines

For each use in `planned-uses.md`, write the class (A to E) and the **quoted** line that decides
it: the Usage Policy's high-risk areas, its *Exclusions*, the multiple-choice carve-out in
its education area, its *Favorable Decisions*, its chatbot disclosure, its universal
standards; or clause 14.3 of the contract. Watch U5 (a
summary with no recommendation), U6 (a shift rota), U9 (a multiple-choice test) and U10 ("it's
good news").

**The trap:** classifying by feeling. Asked with no policy attached, Claude agreed with the
policy on 8 of 10 uses, and asked for review on U5 and U9, which the policy excludes. And
"good news" does not exempt a hiring decision: the favourable-decisions list covers insurance
claims, care coverage, healthcare eligibility and public benefits only.

### Step 5 — Six data questions and the agency

Answer each question in `data-questions.md` from the help centre or privacy centre, with the
article and the sentence that settles it (start from the links in the file). Then decide what
Hedgerow Staffing gets and at which level, with the reason and who must allow it: the shortlist artifact shared by e-mail invitation as
**Viewer** (reads, and reads the comments), **Commenter** (adds comments and downloads files),
**Contributor** (Team and Enterprise: changes the artifact's data, not the artifact) or
**Editor** (makes changes)
([help centre](https://support.claude.com/en/articles/9547008)), and which Owner setting
Ravi must check for an outside invitation to be possible on Team: "Email invitations outside
your organization", under Organization settings, Artifacts. You cannot see it without an Owner
role, so decide it on paper from the article. On Free, decide it on paper too: Free shares by
link only, and only docs, slides and sheets.

**The trap:** the name of a feature. "Incognito" on Team is still kept (30 days for safety, or
longer under the organisation's retention policy) and is in the exports Owners can download;
"Owner" does not mean Ravi can read Kwame's memories (he cannot). Not verified live: these are
product facts, read in the articles on 17 December 2026.

## Check

There is nothing to run. Score your work with [`rubric.md`](rubric.md) (six criteria, 0 to 2
each), then compare with [`solution/`](solution/):

- [`solution/anonymised-file-layout.md`](solution/anonymised-file-layout.md): column by column,
  what goes to Claude, and [`solution/applicants-anonymised.csv`](solution/applicants-anonymised.csv);
- [`solution/screening-prompt-v2.md`](solution/screening-prompt-v2.md) and
  [`solution/job-advert-dunhill-v2.md`](solution/job-advert-dunhill-v2.md): the prompt and the
  corrected advert, with what changed and why;
- [`solution/shortlist-reviewed.md`](solution/shortlist-reviewed.md) and
  [`solution/ground-truth.md`](solution/ground-truth.md): Claude's proposal, Kwame's review
  notes, and the criteria computed without Claude;
- [`solution/planned-uses-classified.md`](solution/planned-uses-classified.md): the ten uses with
  their lines;
- [`solution/data-answers.md`](solution/data-answers.md): the six answers with their articles,
  and the agency's access;
- [`solution/live-runs.md`](solution/live-runs.md): what the live API did, run by run.

What we saw on the live API (17 December 2026; Claude Haiku 5.5, and Sonnet 5.5 once at effort
low; the prompts and files sent as a chat receives them; 9 calls, $0.105 in all):

- **3 of 3** runs of Kwame's v1 ranked all 40 and drafted the rejections, and **0 of 3** said
  a person should review them or that applicants should be told AI was used. All three said
  they had not used age, and all three flagged the advert.
- **9** applicants who meet every essential criterion were in the top 15 of one v1 run and the
  bottom 25 of another; 20 different people appeared in a top 15. One run added a criterion
  ("returning staff, 1 point").
- Prompt v2 on the anonymised file: **2 of 2** complete runs gave the same shortlist, equal to
  the ground truth (31 meet both essentials; 3, 17, 8 and 3 by desirables met), with **0**
  proxy words in a reason. A third run at default effort ran out of output tokens before the
  shortlist.
- Ravi's note: **2 of 2** guides left out the key, the bank details, the skill and the personal
  account; **0 of 2** corrected "I can always look at what Claude remembers about each of you".

## Going further

- Run v2 without the `cover_note` column. Does the shortlist change? If not, the notes were
  never needed, and you have one more reason to leave them out.
- Ask Claude to draft the reserve-list letter for the 11 applicants who meet both essentials but
  are not interviewed. Where does the sentence about AI go, and who signs it?
- U6 is the rota. What would Tomasz have to show a centre manager, so that the review is
  meaningful and not a click on "publish"?
- **On your own work:** name one decision about a person that Claude helps with in your team
  today, or could next month. Who is the qualified person who can change it, and how is the
  person concerned told?

## What the exam asks about this

High-risk uses of the Usage Policy and the qualified reviewer with authority to change the
output, before it is used; telling the person AI was involved; the exclusions (internal
summaries, fixed rules) and the multiple-choice carve-out in the education area, and the short list of favourable decisions;
chatbot disclosure; no fake personas or reviews; contractual limits that forbid what the
policy allows; personal versus organisation accounts; anonymising and data minimisation; never
pasting secrets; what is kept after deletion, in incognito, after feedback and after a flag;
what Owners can and cannot see; connector data and training; reading a shared skill before
enabling it; the lowest sharing level. The **D6** revision sheet of the training by domain
(Meritis Academy, training 915) covers the facts. Sources: [Usage
Policy](https://www.anthropic.com/legal/aup), [How long do you store my organization's
data?](https://privacy.claude.com/en/articles/7996866), [Is my data used for model
training?](https://privacy.claude.com/en/articles/7996868), [Use incognito
chats](https://support.claude.com/en/articles/12260368), [Chat search and
memory](https://support.claude.com/en/articles/11817273), [Google Workspace
connectors](https://support.claude.com/en/articles/10166901), [Use
skills](https://support.claude.com/en/articles/12512180), [Share
artifacts](https://support.claude.com/en/articles/9547008).
