# Lab 5 — Subagents know only what the brief says; the coordinator keeps the sources

**Exam domains:** D1 Agentic Architecture & Orchestration (27 %) — *pick the subagents a question needs, brief
them completely, run independent ones in parallel*; D5 Context Management & Reliability (15 %) — *recover locally,
report what cannot be recovered with its context, keep each claim with its source*. **Time:** half a day to a day
(the ADR included). **API cost:** under 1 cent for the live test; about 1 cent per question with the check script
on Sonnet 5.5, 3 cents for the full board report. The self-check tests are offline and free.

## The situation

Thursday 14 January 2027, 16:00. The board has asked Priya, Kestrel's head of digital, for a damp-and-mould report
on the three estates by Monday. Ravi, Kestrel's lead developer, wrote a multi-agent spike in an afternoon: a
coordinator and four research **subagents** (a model call that works on one part of the question and reports back
to the coordinator), one per source.

| Source (`ccar-f/data/research/`) | What it is | Dated |
|---|---|---|
| `repair-logs.jsonl` | 44 repair jobs, 33 of them damp and mould | extract of 13 January 2027 |
| `inspections.jsonl` | the stock condition inspections: 120 homes inspected, estate summaries and the homes found with damp | May to July 2024 |
| `survey-2025.json` | the tenant survey, question 7 ("damp or mould in the last 12 months?") and comment themes, 602 respondents | June 2025 |
| `regulator-guidance.md` | the regulator's guidance HSA-DM-03 (fictional), one numbered section per record | 2026 |

Measured on the live API on 17 December 2026 (Sonnet 5.5 coordinator, Haiku 5.5 subagents):

- **"How many open damp jobs are there on Eastmoor?"** ran all four subagents: **6 calls** for a count one source
  answers. The inspections subagent had been given the repair logs too "to cross-check", and counted them again.
- **Millbrook came out as 31 %.** The survey says 31 % of respondents; the inspections say 18 % of inspected homes.
  The spike's synthesis keeps one figure per estate, so the 18 % vanished, and nobody saw the years.
- **The inspections system timed out.** The spike turned the failure into "no findings". The board report never
  mentioned the inspections (2 runs of 2): a missing source looked like a complete report.

Priya wants ADR-005 by Friday: **"Which agents run for which question, what does each one know, what happens when
a source fails, and how does the board see which source said what?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                                          # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-05-research-coordinator/starter          # 606 passed, 100 failed: labs 1 to 4 still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-05-research-coordinator/starter
```

`starter/` is lab 4's solution, plus Ravi's spike and the stubs you fill in:

| File | What it holds |
|---|---|
| `kestrel/research.py` | the data types (`Brief`, `Finding`, `SubagentFailure`, `SubagentResult`, `Conflict`, `CoverageNote`, `Report`), `SOURCES`, `ResearchStore`, `SourceError`, the prompts and the findings schema, ready; Ravi's `plan`, `make_brief`, `run_subagent`, `run_subagents`, `synthesise` and `Coordinator` (they work on a good day); `check_briefs`, `check_findings`, `gap_check` to write |
| `kestrel/research_check.py` | the measuring instrument: one of the board's questions through the coordinator, with the inspections timing out if you ask (ready, live) |
| `kestrel/config.py` | new, declared: `coordinator_max_tokens`, `subagent_max_tokens`, `local_retries` (1), `max_parallel` (4) |
| `kestrel/data.py` | new loaders: `research_questions()`, `research_records(source_id)` |
| `docs/adr/ADR-005-research-coordinator.md` | the ADR you write |
| `ccar-f/data/research/` (shared) | the four sources above and `questions.json`: 8 board questions with the subagents each needs |

If you have a key, see the spike for yourself, from `starter/`: `uv run python -m kestrel.research_check Q-01`
(live, about 1 cent) prints 6 calls; `Q-02` prints 31 % alone; `Q-04 --timeout` prints a report without the
inspections.

## By the end you can

- plan a question to the subagents it needs, and write a brief that holds everything a subagent will know;
- dispatch independent subagents in one coordinator response and run them at the same time;
- retry a transient failure locally once, and report every other failure with its type and context, never as an
  empty result;
- keep each claim with its source, record ids and date, keep two sources that disagree side by side, and send one
  targeted follow-up for a gap.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Plan, then brief

Rewrite `plan(question) -> list[str]` (Ravi's spike returns every subagent for every question): the subagents the question needs, in `SUBAGENTS` order (`repair_logs`,
`inspections`, `survey`, `guidance`), from rules over the question's words, normalised first (NFKC, format
characters removed, case folded). The 8 questions in `data/research/questions.json` carry the expected plan: the
Eastmoor count needs `repair_logs` only; "the board report" needs all four. A question no rule matches, or one that
is not text, is a `ValueError`: the coordinator does not guess.

Then rewrite `make_brief(subagent, question, objective=None, scope=None, known_findings=()) -> Brief` (Ravi's version
sets none of them and gives the inspections subagent the repair logs) so that it sets five fields a
subagent cannot work without: `objective` (the coordinator model's, or a default that quotes the question),
`output_format`, `sources` (its partition in `SOURCES`, nothing else), `boundaries` (only these records, the
estates in `scope`, no guess), `known_findings`; and `scope`, the estates the question names (`estates_in`). And
`check_briefs(briefs)`, run before anything is sent: a `ValueError` for an empty output format or boundaries, a
source not spelt exactly as in its partition (`" Inspections-2024"`, a non-breaking hyphen, fullwidth letters, a
zero-width space), a source read twice in one round, `sources` given as a string.

The trap: Ravi gave the inspections subagent the repair logs "to cross-check". Two subagents on one source is
duplicated work and two answers to merge.

### Step 2 — Dispatch in one response, run together, recover locally

`Coordinator.research(question)` sends the dispatch call with one tool per planned subagent (`dispatch_tool`); the
model answers with several `tool_use` blocks **in one response**, each with an `objective`. Run every brief at once
in `run_subagents` (a thread pool of `config.max_parallel`); a planned subagent the model did not call still runs
with the default objective.

`run_subagent(brief, client, config, store)`: an objective that is not text, blank or over 600 characters fails
that subagent alone (`invalid_query`, no fetch). Otherwise fetch the records, ask the cheap model with the brief and
the records **only**, and on failure:

| `SubagentFailure.type` | Comes from | Retried locally |
|---|---|---|
| `timeout` | `SourceError("timeout")`, `APITimeoutError`, `APIConnectionError` | once (`config.local_retries`) |
| `unavailable` | a 429, 500 or 529 after the SDK's own retries; a `SourceError` of an unknown type; any other exception | once |
| `permission` | `SourceError("permission")`, a 401 or 403 | no |
| `not_found` | `SourceError("not_found")`, a 404 | no |
| `invalid_query` | `SourceError("invalid_query")`, a 400, an objective that cannot be run | no |
| `bad_output` | a `stop_reason` other than `end_turn`, text that is not the findings JSON | no |

A failure carries `type`, `query`, `attempts`, `partial_results` (findings from the records the source returned
before it failed: read them) and `alternatives`. The trap: a timeout reported as "no findings".

### Step 3 — Findings keep their sources; conflicts stay side by side

Write `check_findings(items, brief, records) -> (findings, dropped)`: a finding is kept only if its `source_id` is
one of the brief's (case and outer spaces aside: `" Survey-2025 "` is kept, `"survey-2025\u200b"` and
`"survey 2025"` are not) and every id in `locations` is a record it was given (an Eastmoor id in a Millbrook brief
is dropped). Its `date` comes from the record (`date`, `fieldwork`), not from the model. It is also dropped when
its `estate` is not the estate of the record it cites (Eastmoor's 15 % filed under Millbrook), and when its `figure`
holds a number that the cited record does not state (`share`, `homes_inspected`, `respondents`, `comments`...); the
estate kept is the record's, not the model's. A count derived from job rows (`open_jobs`) has no stated figure to
check.

Rewrite `synthesise(results, question, plan_names) -> Report` with three sections:

- `findings`: every kept finding, with its source, record ids and date; nothing merged.
- `conflicts`: for a `(metric, estate)`, two different figures from **two different sources** (`"31 %"`, `"31%"`
  and `"31.0 %"` are the same figure; metric `other` never conflicts): a `Conflict` with each figure, source and
  date. Two different percentages from **one** source are a different fault, an internal inconsistency: a
  `Conflict` with `kind="internal"` (the default kind is `"cross_source"`), never presented as two sources disagreeing.
- `coverage_notes`: one per planned subagent: `covered`, `no_findings` (it searched and found nothing: an answer),
  `failed/<type>` (nothing came back: not the same as nothing found), `partial/<type>`, `failed/not_run`; the
  count of dropped findings in `detail`.

The narrative call gets the whole report as JSON with `NARRATIVE_PROMPT`: both figures, each with its source and
date, and what the coverage notes say is missing.

### Step 4 — One targeted follow-up per gap

Write `gap_check(report, question) -> list[Brief]`. A gap is an estate the question asks about (all three when it
names none) that a per-estate subagent did not cover **because of a transient failure**. One follow-up brief per
gap, scoped to the missing estates only, with the subagent's findings in `known_findings`. None when the failure
is not transient (a retry does not grant a permission), or when the follow-up would repeat the query that already
failed twice. The coordinator runs `gap_check` once: a follow-up is never followed up.

### Step 5 — Write ADR-005

Fill in `starter/docs/adr/ADR-005-research-coordinator.md` (one page): the spike's numbers, the plan and the
briefs, the failure table, what a finding must carry, the surface. No key: use the figures of the "What we saw on the live API" note in the Academy module, and say in the ADR that they are recorded, not measured by you. Check it against
[`adr-rubric.md`](adr-rubric.md), then compare with `solution/docs/adr/`.

## Which surface, and why

The same need, "a coordinator that hands parts of a question to subagents with their own context", on each
surface (docs read on 17 December 2026):

- **Messages API** (this lab). Nothing is built in: the coordinator is your code, a subagent is a call with its own
  messages, parallel tool calls come back in one response, and you run them concurrently.
- **Claude Agent SDK.** Subagents are `AgentDefinition`s (`description`, `prompt`, `tools`, `model`) passed in
  `agents`; the coordinator calls them through the `Agent` tool (the docs' examples pre-approve it in `allowedTools`). A
  subagent's context starts fresh: its own prompt, the Agent tool's prompt, the project CLAUDE.md and its tool
  definitions, not the parent's history or system prompt (a *fork*, `subagent_type: "fork"`, inherits the whole
  conversation); only its final message returns. Subagents run in the background by default and can nest three levels deep
  (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`). Not run from Python in this lab; see Claude Code below.
- **Claude Managed Agents** (beta, `managed-agents-2026-04-01`). A `multiagent` block on the agent; each subagent
  runs in its own context-isolated session thread, delegation is one level deep, at most 25 child threads in a session at a time
  (idle ones count until archived). Not run live for this lab.
- **A fixed pipeline** (no coordinator model: every subagent runs for every question, in code). Simplest to test and
  the cheapest to reason about, but a count of open jobs then pays for four subagents and six calls, and a new
  question type needs a code change; it fits a report whose shape never varies.
- **Claude Code.** The same `Agent` tool, subagents from `.claude/agents/` or `--agents`. Run live with Claude Code
  2.1.351 on Haiku 5.5 ($0.006): both `Agent` calls came in one response, and neither subagent knew a code word
  given only to the parent.

This lab's decision: the Messages API with a plan in code, for a weekly report run on a server: every subagent,
retry and source is a line you can test.

## Check

```bash
uv run pytest labs/lab-05-research-coordinator/starter                 # all pass (706)
uv run pytest -m live -s labs/lab-05-research-coordinator/starter/tests/test_lab05.py   # live: needs ANTHROPIC_API_KEY, under 1 cent
cd labs/lab-05-research-coordinator/starter
uv run python -m kestrel.research_check Q-01                           # live: needs ANTHROPIC_API_KEY, about 1 cent
uv run python -m kestrel.research_check Q-02                           # live: needs ANTHROPIC_API_KEY, about 1 cent
uv run python -m kestrel.research_check Q-04 --partial                 # live: needs ANTHROPIC_API_KEY, about 3 cents
```

```powershell
uv run pytest labs/lab-05-research-coordinator/starter
uv run pytest -m live -s labs/lab-05-research-coordinator/starter/tests/test_lab05.py   # live, under 1 cent
cd labs\lab-05-research-coordinator\starter; uv run python -m kestrel.research_check Q-04 --partial   # live, about 3 cents
```

The live test asks the Stonefield survey question with every call on Haiku 5.5: one subagent, three calls; it
checks every finding cites `survey-2025` and records that exist, and prints the cost. Add `--haiku` to
`research_check` to put the coordinator on Haiku too (about six times cheaper). Then compare with `solution/`: the
module opens with a table of every step. Write yours before you read it.

## Going further

- **A plan by the model.** Replace the rules with a structured-output call on Haiku 5.5 that returns the subagent
  list, and score it on `questions.json` plus ten questions of your own. Where does it beat the rules, and what
  does it cost per question?
- **What code cannot check.** `check_findings` proves the cited record exists, that it is the estate claimed and
  that the numbers of a stated figure are in it; it cannot prove that a count derived from rows is right. For
  `open_jobs`, compare the figure with the number of `locations`; which other metrics could code check?
- **The metric vocabulary.** Haiku once labelled "55 of 230" and "24 %" with the same metric. Before the
  two-source rule, that made a conflict inside one source. Which metrics would you split?
- **On your own project:** pick one report your team assembles from several systems. Which source would fail
  silently today, and what would the reader see?

## What the exam asks about this

D1: a coordinator that picks only the subagents a question needs; briefs with objective, output format, sources
and boundaries, since a subagent sees nothing else; partitioned sources; several Agent calls in one response for
independent work; hub and spoke. D5: transient failures retried locally, the rest propagated with type, query,
partial results and alternatives; an access failure is not an empty result; coverage notes; claim-source mapping
and dated figures kept through synthesis. The revision sheets of **D1** and **D5** in the training by domain cover
the facts.

Docs: [Agent SDK subagents](https://code.claude.com/docs/en/agent-sdk/subagents) ·
[Claude Code subagents](https://code.claude.com/docs/en/sub-agents) ·
[Parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use) ·
[Managed Agents multiagent](https://platform.claude.com/docs/en/managed-agents/multiagent-orchestration)
