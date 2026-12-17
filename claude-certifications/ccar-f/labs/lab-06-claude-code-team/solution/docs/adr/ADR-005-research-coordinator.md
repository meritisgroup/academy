# ADR-005 — How the board's research is coordinated, and how every figure keeps its source

- **Status:** accepted
- **Date:** 2027-01-15
- **Decider:** Priya Raman, head of digital, Kestrel Housing
- **Author:** Meritis architect

## Context

The board wants a damp-and-mould report every week, and answers to single questions in between. Four sources:
the repair logs (44 jobs, extract of 13 January 2027), the 2024 stock condition inspections (120 homes, May to July
2024), the 2025 tenant survey (602 respondents, June 2025) and the regulator's guidance HSA-DM-03 (2026). Ravi's
spike, measured on 17 December 2026 (Sonnet 5.5 coordinator, Haiku 5.5 subagents, effort low):

- **Every subagent for every question:** 6 calls for "how many open damp jobs on Eastmoor?" ($0.0096), where one
  subagent answers it. The inspections subagent also read the repair logs and counted the same jobs.
- **A swallowed timeout:** with the inspections system timing out, the report never mentioned the inspections, in
  2 runs of 2. Nothing told the board a source was missing.
- **Merged figures:** Millbrook came out as **31 %** (the 2025 survey); the **18 %** of the 2024 inspections was
  dropped by the synthesis, which kept one figure per estate.

## Options considered

- **Fixed pipeline** (all four, always): simplest; 6 calls for a count, duplicated searches, every answer padded.
- **Plan per question, in code** (rules on the question's words): deterministic, testable, free; refuses a
  question no rule matches. **Plan by a model call:** handles new phrasings, needs its own evaluation set.
- **Briefs:** the question alone (the spike) vs five fields: objective, output format, sources, boundaries, what
  is already known. A subagent knows nothing else: no conversation, no other source.
- **Failures:** swallowed (the spike), retried everywhere, or retried once locally when transient and reported
  with type, query, attempts, partial results and alternatives otherwise.
- **Surface:** our coordinator on the Messages API; Agent SDK subagents (`AgentDefinition`, the `Agent` tool, pre-approved in `allowedTools` in the docs' examples; the subagent's context starts fresh
  with its own prompt, the project CLAUDE.md and its tool definitions, a fork inherits the conversation, and only
  its final message returns); Managed Agents'
  multiagent sessions (one level of delegation, at most 25 child threads in a session at a time, beta); Claude Code (same Agent tool).

## Decision

Our own coordinator on the Messages API, for a report run once a week from a server with no file system work to
do (`kestrel/research.py`):

- **The plan is code**; the coordinator model writes each subagent's objective, and a planned subagent it skips
  still runs with the default objective. Q-01 runs one subagent; the board report runs four.
- **Briefs carry five fields**; each source belongs to one subagent, spelt exactly, read once per round
  (`check_briefs` refuses anything else before a call is made).
- **All planned subagents in one coordinator response**, run at the same time. Measured: the dispatch call
  emitted every planned tool call in one response, 4 runs of 4 on Sonnet 5.5 and on Haiku 5.5.
- **`timeout` and `unavailable` are retried once locally**; `permission`, `not_found`, `invalid_query` and
  `bad_output` are not. Every failure reaches the report as a coverage note (`failed/timeout`), never as "none".
- **A finding enters the report only with a source of its brief and record ids that exist in what the subagent
  was given**; its date comes from the record. Two sources that disagree are listed side by side in `conflicts`.
- **One targeted follow-up per gap**: after a partial timeout, the inspections were asked again for Millbrook only.

Cost: the board report with a partial timeout and its follow-up, 7 calls, **$0.030** on Sonnet 5.5; a one-source
question, 3 calls, under $0.01.

## Consequences

The board reads 18 % (inspections, June 2024) and 31 % (survey, June 2025) for Millbrook, with how each was
measured. A missing source is named. A new kind of question fails loudly until a rule is added. Code checks that a
cited record exists, not that the figure was copied right from it: a sample of findings is still checked by hand.
The metric labels are the model's: a timescale of 24 hours and one of 14 days under the same label can look like a
disagreement inside one source, which is why a conflict needs two sources.

## How we will know it was wrong

- A board question refused by the plan more than twice a month: move the plan to a model call with an eval set.
- Any figure in a report without a source and date, found in the monthly sample of 20 findings: more than 0.
- A source failing in more than 1 report in 10 over the first quarter: fix the source, not the retry count.
