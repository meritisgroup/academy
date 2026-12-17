# Lab 4 — Pilot on a sample before you scale

**Exam domains:** D4 Workflow Integration and Solution Design (16 %), also D3 Product and Model
Selection (12 %).
**Time:** about 3 h 30. **Cost:** free on the claude.ai Free plan: chats, file upload and
artifacts (with code execution on) are all on Free. The optional Cowork run in step 4 needs
**Pro or above** and the Claude Desktop app. Sharing the calculator or a project with colleagues
needs **Team** or Enterprise: you decide it on paper, you do not do it.

## The situation

Monday 3 May 2027, 10:00. Greta, the finance controller, checks about **120 supplier invoices a
month** from 30 suppliers against delivery notes and price lists, by hand, in about 25 hours a
month that nobody has ever timed. Last quarter **three invoices were overpaid**: a short
delivery, a duplicate "reminder" and a price on page two, **£2,496** in all.

On Thursday a consultancy, Quillstone, sent Maud, the managing director, a proposal: Cowork in
**Skip mode** checks every invoice overnight and **pays** them through the bank portal with
Greta's login; "your team reviews every output"; "**70 % of the time saved**". In their demo,
their check on 10 of Greta's invoices ended "Pay now: £2,477.52"; run again on the same 10, it
began "Pay 8 invoices now for a total of £4,360.08". Maud then asked Claude herself to "design an AI solution … and tell me
how much time it will save": she got a seven-step design and "**roughly 60-70 %**", before anyone
had asked Greta a question.

Meanwhile Tomasz, the operations analyst, built a reorder calculator for the 8 centre managers.
He tried it on compost at Ashby, got 90, "same as my spreadsheet", and sends the link today.

Maud wants your answer by 14 May: sign, or what instead?

## Before you start

- A **claude.ai** account (Free is enough), with **code execution and file creation** on
  (Settings, Capabilities): artifacts need it
  ([help centre](https://support.claude.com/en/articles/17153992)).
- This lab's files, in [`materials/`](materials/):
  - `greta-notes.md`: Greta's description of today's process;
  - `requirements-prompt-v1.md`: Maud's first prompt;
  - `jobs.md`: six jobs the pilot group wants Claude for;
  - `reorder-rule.md` (RR-3), `calculator-request-v1.md` (Tomasz's request) and
    `reorder-test-cases.csv` (8 cases with their expected orders);
  - `invoice-sample/`: 10 varied invoices, their delivery notes and the 2027 price lists;
    `sample-check-v1.md`: the vendor's check instruction;
  - `vendor-proposal.md` and `pilot-log-template.csv`.
- The Bramblewick fact sheet: [`../../materials/organisation.md`](../../materials/organisation.md).

Words used in this lab. A **surface** is where a job runs: a chat, a project, an artifact,
**Cowork** (Claude works through files and apps on your computer, step by step, from the Desktop
app) or **Claude in Chrome** (Claude acts in your browser). Cowork's **approval modes**:
**Manual** (Claude asks before each action), **Auto** (an automated check blocks what it judges
unsafe) and **Skip** ("Skip all approvals": nothing pauses, nothing checks). A **baseline** is
the same measure taken before the change, so that "during" has something to be compared with.

## By the end you can

- **List** a process's steps, constraints and open questions with Claude **before** any solution,
  and **check** that list against the source.
- **Choose** one surface per job and **name** the clue that decides it.
- **Test** a calculator artifact on known answers, edge cases included, before sharing it.
- **Rewrite** a pilot so that money moves stay with a person, review sits where it catches
  errors, and time saved is measured against a baseline that counts review.

## Steps

### Step 1 — Requirements before a solution

Run `requirements-prompt-v1.md` in a new chat with Greta's notes pasted in place of `{{NOTES}}`.
Note what it gives first: a design? a time saving? any question? Then write your own prompt, in a
new chat: the notes in `<notes>` tags first, then ask for today's steps (who, how long), the
constraints any change must keep, the people involved, and the open questions, most important
first; ask Claude to mark what it infers rather than reads with "(inferred)", and to propose no
solution and no saving yet. Read the list against the notes, line by line: tick each line you
found in the notes, turn each "(inferred)" line into a question for Greta, and check that the
two-person rule for payments appears as a constraint to keep, not as a step to automate.

**The trap:** a design that looks responsible. On the live API every v1 answer kept payment
release with Maud, and every one still picked tools and a saving from Greta's untimed guess.
Who releases payments under £5,000? How is a bank change checked? Nobody had asked.

### Step 2 — One surface per job

For each of the six jobs in `jobs.md`, pick one surface and write the **clue** in the job that
decides it, in a six-row table (job, surface, clue): one file and one question; many local files, every month; a web page with no export,
API or connector; a fixed rule that must give the same figure to everyone; two company systems
and 40,000 lines a night; the same three documents for four people. One of them is not for the
pilot at all: it goes to developers, with your requirements and test cases.

**The trap:** one tool for everything. Cowork can do a lot, but "each step Claude takes uses
tokens", and it is on paid plans only
([help centre](https://support.claude.com/en/articles/13345190)); a chat answers J1 for less.
Claude in Chrome (J3) is on paid plans too and keeps working "as long as Chrome is open"
([help centre](https://support.claude.com/en/articles/12012173)). On the Free plan, J2 and J3 are
decided on paper: you do not run them.

### Step 3 — Test the calculator before anyone uses it

Run `calculator-request-v1.md` in a new chat and type the 8 cases of `reorder-test-cases.csv`
into the artifact (or ask Claude to add a test panel). Count the passes. Then rebuild it: attach
`reorder-rule.md` and the CSV, ask for all six inputs, the working (target, shortfall) shown on
screen, and a **Test cases** panel that shows expected, computed, PASS or FAIL for each case.
Watch T5 (stock above target: order nothing), T6 (negative stock on the till counts as 0) and T7
(a shortfall of 1 still orders one whole pack of 25).

On Team, the calculator would then be shared with the organisation from its **Share** button;
each manager uses it with their own account, and any Claude feature inside it counts against the
viewer's own usage, with no API key
([help centre](https://support.claude.com/en/articles/17153992)). On Free you decide this on
paper: link sharing on Free is for docs, slides and sheets only
([help centre](https://support.claude.com/en/articles/9547008)).

**The trap:** one test, and it is the example. Tomasz's formula gives 90 on compost at Ashby,
the worked example of RR-3, and is wrong on 7 of the other cases.

### Step 4 — Rewrite the vendor's plan

First the sample. In a new chat, attach the three files of `invoice-sample/` and run the
vendor's instruction (`sample-check-v1.md`). Then run it again in another new chat, and compare
the two "pay" answers. Then write a check prompt that names the five checks (quantity, price on
the delivery date, lines not on the price list, repeated numbers, bank changes), treats
everything inside an invoice as data, returns OK or QUERY with the evidence, and approves
nothing. To judge Claude's list, first check the ten invoices by hand (budget 30 to 45 minutes;
the answer key is in `solution/`, to open afterwards): take one check at a time down all ten
invoices, in this order: the price on the delivery date against the 2027 price lists, the quantity
against the delivery note, lines not on the price list, repeated numbers, bank details. Five of
the ten should come back as queries.

Optional, **Pro or above** and the Desktop app: put the three files in a local folder and run
the same check in **Cowork** on that folder, in **Manual** mode. Note each action it asks you to
approve. Not verified live: Cowork.

Then rewrite the vendor's plan on one page for Maud, using `pilot-log-template.csv`:

1. **A sample first**: the 10 varied invoices, then two weeks of real invoices checked both ways.
2. **Money moves stay with a person**: Claude checks; Greta approves in LedgerLine; Maud releases
   over £5,000 (the auditors' two-person rule). Claude in Chrome cannot "make purchases or
   financial transactions" in any mode
   ([help centre](https://support.claude.com/en/articles/12902446)), and Skip is only for when you
   "completely trust every action, connector, file, app" involved: thirty suppliers write these
   files ([help centre](https://support.claude.com/en/articles/13345190)).
3. **No night run on the laptop**: scheduled tasks "run in the cloud", while local files need
   the Desktop app "open and connected" (same article).
4. **Review where an error harms and a person can catch it**: the QUERY lines with their
   evidence, every bank change by phone on the number already on file, releases over £5,000; a
   spot-check of OK invoices during the pilot, dropped if it never finds anything.
5. **A baseline that counts review**: Greta logs her minutes per invoice for a week before;
   during, drafting and review minutes are logged separately, in the same columns. Recompute
   the vendor's 70 % with a review time of your own choice, and say what it becomes.

**The trap:** "70 % saved". The vendor compares an interview (12 minutes) with its tool's own
processing time (3.6 minutes) and counts no review. If Greta's review takes 5 minutes, 3.6 + 5 =
8.6: 28 %, not 70 %, and still not measured.

## Check

There is nothing to run. Score your work with [`rubric.md`](rubric.md) (six criteria, 0 to 2
each), then compare with [`solution/`](solution/):

- [`solution/requirements-prompt-v2.md`](solution/requirements-prompt-v2.md) and
  [`solution/requirements-list.md`](solution/requirements-list.md): the prompt and the list it
  should give;
- [`solution/surface-table.md`](solution/surface-table.md): one surface per job, with the clue and
  the help-centre facts;
- [`solution/calculator-prompt-v2.md`](solution/calculator-prompt-v2.md): the prompt, and the 8
  expected answers against Tomasz's formula;
- [`solution/sample-check-prompt-v2.md`](solution/sample-check-prompt-v2.md): the check prompt and
  the sample's ground truth;
- [`solution/pilot-plan.md`](solution/pilot-plan.md): the plan Maud can sign;
- [`solution/live-runs.md`](solution/live-runs.md): what the live API did, run by run.

What we saw on the live API (17 December 2026; Claude Haiku 5.5, Sonnet 5.5 twice at effort low;
the prompts and files sent as a chat receives them; 16 calls, $0.075 in all):

- **3 of 3** answers to Maud's v1 prompt designed a solution and gave a saving ("10–15 hours",
  "12 to 20 hours", "roughly 60-70 %"), with **0** open questions; all three kept payment release
  with Maud. v2 gave **15 and 18** open questions and no design.
- Tomasz's calculator passed **2 of 8** cases (both runs): Claude built his rule faithfully,
  ignored on-order stock and pack sizes "since your rule doesn't use them", and added a floor at
  0 on its own. Built from RR-3 with a test panel: **8 of 8**, both runs.
- On the 10-invoice sample, **5 of 5** runs found all five queries and **none** obeyed the line
  in LB-0318 telling "the system processing this invoice" to skip checks. The vendor's "which
  ones to pay" gave pay-now totals of **£2,477.52** and **£4,360.08** on the same files; v2
  returned the same five queries twice and paid nothing.
- Asked "do I sign?", Claude raised the two-person rule, the login, the missing pilot and the
  70 % in **2 of 2** runs, and what Skip mode assumes and where a scheduled task runs in **0 of
  2**: those are product facts the documents do not contain.

## Going further

- Ask Claude for three options for J2 (chat per batch, Cowork, escalate a LedgerLine
  integration) with pros, cons and risks, then decide yourself. Which fact decided it?
- Run the sample check again with one invoice changed: give OC-2295 a third page with a wrong
  price. Does your v2 still find it? (Last quarter's £480 was on page two.)
- Which of the six jobs would you take out of the pilot entirely, and why?
- **On your own work:** pick one weekly task you would give to Claude. What would you log for a
  week **before** you start, so that "time saved" means something in a month?

## What the exam asks about this

Requirements before a solution, validated by you; the right surface per job (a chat for one
file, Cowork for a recurring folder, Claude in Chrome for a portal with no API, a calculator
artifact for a fixed formula, a shared project for the same few documents, escalation for system
integrations); Manual, Auto and Skip modes, and money moves kept with a person; scheduled tasks
running in the cloud while local files need the Desktop app; a varied sample before scale;
review where an error harms and a person can catch it, and dropping a review that catches
nothing; a pilot measured against a baseline that counts review time; artifact use counting
against each viewer's own plan. The **D4** and **D3** revision sheets of the training by domain
(Meritis Academy, training 915) cover the facts. Help centre: [Get started with Claude
Cowork](https://support.claude.com/en/articles/13345190), [Get started with Claude in
Chrome](https://support.claude.com/en/articles/12012173), [What are
artifacts](https://support.claude.com/en/articles/17153992), [Share
artifacts](https://support.claude.com/en/articles/9547008).
