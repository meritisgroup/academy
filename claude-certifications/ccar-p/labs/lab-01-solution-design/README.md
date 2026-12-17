# Lab 1 — Solution design: the simplest pattern, on a platform the data arrangement allows

**Exam domains:** D1 Solution Design and Architecture (18 %), with D5 Governance, Safety, and Risk Management
(16 %) for the data arrangement.
**Time:** about 2 h 30, the ADR included. **API cost:** the self-check is offline and free; the
optional live check costs about $0.0001 (one Haiku 5.5 extraction, measured 17 Dec 2026).

## The situation

Monday 11 January 2027, go-live review of the Safety Desk. Astrid, Verdanne's CTO, must sign the architecture on
Friday. The draft from the previous vendor proposes:

- **one multi-agent system for everything**, seven workloads, hosted on Claude Managed Agents;
- the weekly literature screening (3,000 abstracts) **and the nightly intake backlog** (up to 2,400 reports on an
  audit day) on the Message Batches API, "for the 50 % discount";
- **automatic submission to the authority** when the model's confidence is above 0.95.

Ngozi, the data protection officer, points out that the `verdanne-phi` organisation has **HIPAA readiness** (it
signed a business associate agreement, BAA, with Anthropic) and that intake reports contain protected health
information (PHI). Rafael, head of pharmacovigilance: "a missed serious case is the one error we cannot afford".
Dr. Elif Kaya, the safety physician, signs every submission and is personally accountable for it.

Your job: turn the stated requirements of each workload into a design the tests can check, then write the ADR
Astrid signs.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync                                                 # no uv? see "Without uv" below
uv run pytest labs/lab-01-solution-design/starter       # 1 passed, 125 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-01-solution-design/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

Read the shared data first, in `ccar-p/data/`:

- `workloads.json`: the seven workloads and their **stated** properties (data class, volume, deadline,
  `steps_known_in_advance`, `subtasks_independent`, `categories`, `open_ended`, `tightly_coupled`,
  `intermediate_checkable`, `interactive`, `long_running`, `features_needed`, `actions`),
  and the two organisations with their arrangement (`hipaa`, `standard`).
- `feature-eligibility.json`: which feature each data arrangement covers, copied from the official
  [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#feature-eligibility)
  page on 17 Dec 2026 (`_source`, `_checked`). Eligibility changes: re-read the page before you rely on a row.
- `cases.json`: twelve fictional adverse-event reports.

Then `starter/verdanne/intake.py` (the good-day prototype, about 60 lines: one Messages call with structured
output, no prefill) and the stubs in `starter/verdanne/design.py` and `starter/verdanne/eligibility.py`.

## By the end you can

- **choose** the simplest of five patterns from a workload's stated properties, and say which property rules out
  each of the others;
- **place** each workload in an organisation and on a surface from its data class and deadline;
- **check** a list of features against a data arrangement so that no spelling slips through and nothing unknown
  passes;
- **put** a named person where an action cannot be undone, whatever the model's confidence.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The simplest pattern that meets the stated requirement

`choose_pattern(workload) -> str` returns one of `single_call`, `chaining_with_gate`, `routing`,
`orchestrator_workers`, `single_agent`. Ask the questions in this order:

1. open-ended (`open_ended`), parallelisable (`subtasks_independent`) and not `tightly_coupled` →
   `orchestrator_workers`: an orchestrator plans subtasks it cannot know in advance and hands them to workers;
2. otherwise open-ended, or steps not known in advance → `single_agent`: one model loop with tools;
3. two or more `categories`, each with its own handling → `routing`;
4. an intermediate result you can check in code (`intermediate_checkable`) → `chaining_with_gate`: fixed steps
   with a check between them;
5. otherwise `single_call`.

The tests also check: exactly two categories route and one does not (it falls through to `single_call` when nothing
else applies); `literature-screening` with `open_ended=True` becomes `orchestrator_workers`; a coupled
`signal-investigation` gives `single_agent`, and `choose_surface` then lists `coupled_single_agent`.

**The trap:** a tightly coupled task is never split into agents (each would need the others' context); work that
is parallel but has known steps, such as 3,000 abstracts screened one by one, is not an orchestrator either: it
is one call per abstract.

### Step 2 — Organisation and surface from the data arrangement

`check_features(features, arrangement) -> list[Violation]` reads `data/feature-eligibility.json`. A **surface**
is the API product a workload runs on (`messages_api`, `message_batches`, `managed_agents`). Before you compare,
normalise the name: unicode compatibility form (NFKC, which turns full-width `ＭＥＳＳＡＧＥ` into `MESSAGE`),
case, and any run of spaces, hyphens or underscores into one `_`; then look it up in the table's `aliases`
(`Batch processing` is the page's name for `message_batches`). Anything that is still not a known feature,
`None`, a number, or a feature list that is not a list, is a violation: **fail closed**. Under HIPAA readiness the
API itself returns a `400` for a non-eligible feature; under Legacy ZDR (zero data retention) it does **not**
block, so your check is the only one.

The tests also check: a `Violation` has a `.reason`; the result holds one violation per offending feature, in the
order of the request (`["messages_api", 3, "files_api"]` under `hipaa` gives `unknown_feature`, then
`feature_not_hipaa_eligible:files_api`), and `[]` when everything is covered; the reason names the canonical feature,
not the alias that was typed. Only spaces, hyphens and underscores are folded: a tab or newline inside or after the
name, a zero-width space, a Cyrillic look-alike, `batches`, `batch`, `messagebatches`, `b"message_batches"` or a
list are not known features. The arrangement name gets the same normalisation (`HIPAA`, `" Hipaa "` work); an
unknown or non-string one (`hipaa-ish`, `zdr`, `""`, `None`) returns exactly one violation, `unknown_arrangement`,
whatever the features. In `standard` every known feature passes and an unknown one is still `unknown_feature`. A
`hipaa` column other than `yes` is a violation, and checking every feature of the table under `hipaa` yields one
reason per non-`yes` row, in table order.

`choose_surface(workload, config=None) -> Design` returns the whole design (`pattern`, `surface`, `organization`, `features`,
`reasons`, `feasible`):

1. PHI → `verdanne-phi` on `messages_api`, **whatever the deadline or the run length says**: `message_batches`
   and `managed_agents` are both "No" for HIPAA on 17 Dec 2026. A `data_class` that is not exactly `public` or
   `pseudonymised` (after normalisation) counts as PHI, missing included. (Lab simplification: here
   `pseudonymised` counts as not PHI because ADR-001 says the signal investigation runs on pseudonymised counts
   only. Under HIPAA, pseudonymised data stays PHI unless it is de-identified by Safe Harbor or expert
   determination; do not take the simplification as the rule.);
2. interactive → `messages_api` in `verdanne-general`, with streaming;
3. long-running and open-ended → `managed_agents` in `verdanne-general`;
4. a deadline of at least `Config.batch_min_deadline_hours` (24: a batch may run the full 24 hours and expire,
   so keep margin to resubmit) →
   `message_batches` in `verdanne-general`;
5. otherwise `messages_api` in `verdanne-general`.

The tests also check: a PHI workload keeps its pattern (`signal-investigation` as PHI stays `orchestrator_workers`,
built by you on `messages_api`, in `verdanne-phi`); a missing `data_class`, `" phi "`, `"PHI"`, `3` and `None` all
count as PHI, while `"Pseudonymised"` does not; the 24 h deadline is inclusive (`23.9` is not enough); rule 3 needs
both `long_running` and `open_ended`; `feasible` is `True` for all seven shipped workloads, whose features pass
their own organisation's table.

`features` is the surface plus the workload's `features_needed`; check them against the organisation's
arrangement and set `feasible` to `False` (with the violation's reason) when one is not covered.

### Step 3 — A person decides what cannot be undone

`gate_for(action, volume_per_day=0, confidence=None, config=None) -> Gate` (`kind`, `role`, `reasons`):

- irreversible (`reversible` not exactly `True`) or regulatory (`regulatory` not exactly `False`) →
  `named_approver`, with the action's `accountable_role`;
- reversible and at least `Config.sample_review_min_volume` (100) per day → `review_sample`: a person reviews a
  sample after the fact;
- otherwise `none`;
- a volume that is not a finite number of at least 0 (NaN, negative, text, `True`, `None`) is the cautious
  branch too: `review_sample`, never `none`. The number that decides sampling gets the rule the flags get.

The tests also check: an `action` that is not a dict (`None`, a string, a list) or whose flags are missing, `None`,
`"true"` or `1` gets `named_approver` with reason `irreversible_needs_named_approver`, whatever the volume; a
regulatory action keeps its own `accountable_role` even if reversible; the threshold is inclusive (100 samples, 99
does not) and comes from `Config(sample_review_min_volume=...)`; `True` is not a number, and `-inf` counts as
garbled.

**The trap:** `confidence` is accepted and ignored. A model's confidence of 0.99 does not make a submission
reversible, and it does not move Dr. Kaya's accountability onto the model.

### Step 4 — ADR-001

Copy `starter/adr/ADR-001-solution-design.md` and fill it in: for each workload the decision, **the stated fact
that rules out each rejected option** (not "it is better"), the consequences, and a review trigger such as
"reopen if Message Batches becomes HIPAA-eligible". Score it against [`rubric.md`](rubric.md), then compare with
`solution/adr/`.

### The design the tests expect

| Workload | Pattern | Surface | Organisation | Gate |
|---|---|---|---|---|
| `ae-intake` | `chaining_with_gate` | `messages_api` | `verdanne-phi` | `review_sample` |
| `seriousness-triage` | `routing` | `messages_api` | `verdanne-phi` | `review_sample` |
| `narrative-draft` | `single_call` | `messages_api` | `verdanne-phi` | `none` (the physician signs at submission) |
| `authority-submission` | `chaining_with_gate` | `messages_api` | `verdanne-phi` | `named_approver` (`safety_physician`) |
| `literature-screening` | `single_call` | `message_batches` | `verdanne-general` | `review_sample` |
| `signal-investigation` | `orchestrator_workers` | `managed_agents` | `verdanne-general` | `none` |
| `site-query-assistant` | `single_agent` | `messages_api` (streaming) | `verdanne-general` | no action |

### The reasons the tests assert

| Reason | When |
|---|---|
| `phi_requires_hipaa_org` | the data class is PHI (or unclear): `verdanne-phi`, Messages API |
| `feature_not_hipaa_eligible:<feature>` | the `hipaa` column of the feature is not `yes` |
| `feature_not_zdr_eligible:<feature>` | under `legacy_zdr`, the `zdr` column is not `yes`, `yes_qualified` or `legacy_only` |
| `unknown_feature` | not a known name after normalisation and aliases; `None`; not a string; features not a list |
| `unknown_arrangement` | an arrangement other than `hipaa`, `legacy_zdr`, `standard` (after normalisation) |
| `deadline_allows_batch` | no PHI, not interactive, deadline ≥ 24 h |
| `interactive_needs_streaming` | no PHI, interactive |
| `long_running_managed_agents` | no PHI, long-running and open-ended |
| `open_ended_parallel` | the pattern is `orchestrator_workers` |
| `coupled_single_agent` | the pattern is `single_agent` and the work is tightly coupled |
| `irreversible_needs_named_approver` | the gate is `named_approver` |

### Check

```bash
uv run pytest labs/lab-01-solution-design/starter                  # 126 passed
uv run pytest -m live labs/lab-01-solution-design/starter          # live: needs ANTHROPIC_API_KEY, about $0.0001
cd labs/lab-01-solution-design/starter
uv run python -m verdanne                                          # your design table, offline
uv run python -m verdanne extract AE-0007 AE-0008                  # live: needs ANTHROPIC_API_KEY, about $0.0002
```

```powershell
uv run pytest labs/lab-01-solution-design/starter; uv run pytest -m live labs/lab-01-solution-design/starter
cd labs\lab-01-solution-design\starter; uv run python -m verdanne; uv run python -m verdanne extract AE-0007 AE-0008
```

Then compare with `solution/`: its `design.py` opens with the decision table. Write yours before you read it.

On the live API (17 Dec 2026, Haiku 5.5, SDK 2.22.0) one extraction used about 530 input and 60 output tokens.
It got the initials, dates and seriousness of AE-0007 and AE-0008 right, but wrote `loss of appetite` and
`severe allergic reaction` where the coding list says `decreased appetite` and `anaphylactic reaction`, and got
both outcomes wrong: `recovering` for AE-0007, whose report says "ongoing" (expected `not_recovered`), and
`unknown` for AE-0008 (expected `recovered`). That is why intake is a chain with a gate, not a
single call, and why lab 5 evaluates it before any change ships.

## Going further

- **Inference geography.** US sites' PHI may have to be processed in the US: the `inference_geo` parameter of the
  Messages API ([data residency](https://platform.claude.com/docs/en/manage-claude/data-residency)) is
  HIPAA-eligible. Check its price factor on the [pricing page](https://platform.claude.com/docs/en/about-claude/pricing)
  before you promise it in the ADR.
- **The schema is not covered.** Under HIPAA readiness a structured-output JSON schema is cached apart from the
  prompt; no PHI may appear in property names, `enum`, `const` or `pattern`
  ([PHI handling guidelines](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#phi-handling-guidelines)).
  Would a site-specific enum of patient initials pass that rule?
- **A ZDR organisation does not protect you.** Under Legacy ZDR the API does not block a non-eligible feature: a
  request that succeeds is not proof of coverage. Where in the Safety Desk would that bite?
- **On your own project:** which workload would you move to a separate organisation, and what does that cost
  you (a second set of rate limits, keys, spend limits, and no shared prompt cache)?

## What the exam asks about this

Choosing a pattern from stated requirements (single call, chaining, routing, orchestrator-workers, single agent)
and the simplest one that meets them; where a human must review, and that a confidence score does not replace
an accountable approver; choosing a surface per constraint (real time, batch, Managed Agents); Legacy ZDR and
HIPAA readiness are per feature and per organisation, and HIPAA readiness blocks non-eligible features with a
`400`. The revision sheets of **D1** and **D5** in the training by domain cover the facts.

Docs: [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) ·
[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) ·
[Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing) ·
[Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
