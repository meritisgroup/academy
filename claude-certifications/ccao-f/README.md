# CCAO-F hands-on labs — the Bramblewick Claude pilot

Labs for the **Claude Certified Associate – Foundations** certification. No code and no
command line: you work in **claude.ai** (web or desktop app) with the files of this folder.

One running project: *Bramblewick Garden Centres*, a fictional chain of 8 garden centres and
a plant nursery, runs a six-month Claude pilot. You are the consultant who coaches it. Each
lab is one week of the pilot, one team and one problem: a prompt that invents advice, figures
nobody checked, a project whose rules sit where Claude never reads them, a pilot that forgets
review time,
a decision about people, and a week of support tickets.

| Lab | Exam domains | You practise | Status |
|---|---|---|---|
| [1. Let Claude say the guide is silent](labs/lab-01-grounded-replies/) | D1 (14 %), D7 | structure a prompt around documents, keep pasted e-mails as material, allow "not in the guide", examples, one change at a time | ready |
| [2. Check a figure against a reference Claude did not write](labs/lab-02-check-the-figures/) | D2 (21 %), D1 | totals by code, reconciliation with an independent reference, claims quoted or dropped, page counting, independent sources, targeted edits | ready |
| [3. Put each rule in the one layer that reaches the chats that need it](labs/lab-03-project-setup/) | D5 (12 %), D3 (12 %) | project instructions and knowledge, superseded files, skills and their description, model and effort, memory and incognito | ready |
| [4. Pilot on a sample before you scale](labs/lab-04-pilot-design/) | D4 (16 %), D3 | requirements first, the right surface per job, a calculator artifact tested on known answers, a sample before scale, money moves kept with a person, a pilot measured against a baseline that counts review | ready |
| [5. A decision about a person gets a reviewer who can change it](labs/lab-05-people-decisions/) | D6 (15 %) | identifiers and secrets kept out, a shortlist that a named person decides on, applicants told AI was used, proxy words in an advert and in reasons, high-risk uses and their exclusions, contractual limits, what happens to data, sharing levels | ready |
| [6. Find what changed before you fix anything](labs/lab-06-find-what-changed/) | D7 (10 %), D5 | eight support tickets traced to what changed and who owns the fix (connectors, an outside viewer, Research on mobile, length and usage, Drive moves, cache); escalation with the exact error; two instruction layers that disagree, reproduced and fixed with one change | ready |

Each lab is about half a day; together they close the pilot's story, and lab 6 ends with the
page you would give Maud for her June decision. Shared files (the Bramblewick fact sheet, the
Plant Doctor care guides, the returns policy, six customer e-mails) are in
[`materials/`](materials/). Each lab folder holds its own `materials/`, a `rubric.md` to score
yourself, and a `solution/`. Lab 6 reuses lab 3's Plant Doctor project.

## What you need

- A **claude.ai account**. The **Free** plan is enough for every required step, within its
  message limit: lab 1 takes about 30 short chats, labs 3 and 6 about 20 each. If you hit the
  limit mid-lab, carry on when it resets, or run fewer repeats.
- **Pro or above** only for the optional steps: Research (lab 2), Cowork with the Claude
  Desktop app (lab 4).
- Nothing else: no API account and no code. Where a lab compares two prompts, you run them in
  two chats side by side.
- The files: on GitHub, **Code → Download ZIP**, or open a file and use the copy button.

Steps that need an organisation Owner (Team or Enterprise settings) are read and decided on
paper: you are not asked to change any organisation setting.

**Self-assessment only:** nothing is graded and there is no certificate. Questions:
[github.com/meritisgroup/academy/issues](https://github.com/meritisgroup/academy/issues).

The design of the labs is in [`PLAN.md`](PLAN.md). The only code in this folder is
[`tools/`](tools/), for the lab writers who check each prompt on the live API (`uv sync`, then
`uv run python tools/run_prompt.py --help`; lab 2's files and their ground truth come from the
seeded `tools/make_sales.py`, lab 5's applicants from `tools/make_applicants.py`;
`tools/check_lab02.py` to `tools/check_lab06.py` hold each lab's live probes); learners never
need it. Plan availability was checked on
support.claude.com on 17 December 2026; features move, so check the linked article when a
step does not match what you see.

All data is fictional. These labs are not affiliated with or endorsed by Anthropic and contain
no exam content.
