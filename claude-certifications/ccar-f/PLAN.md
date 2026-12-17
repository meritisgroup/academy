# CCAR-F hands-on labs — design plan

Plan for the **Claude Certified Architect – Foundations (CCAR-F)** labs. Binding rules: the certification brief
(same as CCDV-P). This file is the hand-off to the agents who write each lab: the table says what each lab is,
the spec paragraphs say enough to write it without asking.

- Meritis Academy formation: **id 951** (draft, English, AUTO_EVALUATION), welcome module **id 1746**.
  One module per lab is added when the lab is written, on the template of CCDV-P module 1737.
- Package: `kestrel` (each lab's `starter/kestrel/` and `solution/kestrel/`). Environment overrides:
  `KESTREL_MODEL` (default `claude-sonnet-5-5`), `KESTREL_CHEAP_MODEL` (default `claude-haiku-5-5`),
  `KESTREL_DATA` (default: the `ccar-f/data/` folder found upwards).
- Pins: copied from `ccdv-p/pyproject.toml` (`anthropic==2.22.0`, `opentelemetry-*==1.46.1`, `pytest>=8`).
  OpenTelemetry is unused here; it stays so the two virtual environments are identical.

## The exam, and how the labs cover it

Source: practice exam 875, module "About this practice exam" (exam guide v1.0, July 2026), and the revision
sheets of training 912. The CCAR-F guide is about **agent architecture on Claude**: the agentic loop and
orchestration, tool and MCP design, Claude Code configuration, prompts and structured output, context and
reliability. It does not have a domain of its own for surface choice or model cost: those come in as the
*decision* each lab's ADR records (Messages API loop vs Agent SDK vs Managed Agents vs Claude Code; Sonnet vs
Haiku; synchronous vs Batches), never as a separate lab.

| Domain | Weight | Labs | Share of lab time |
|---|---|---|---|
| D1 Agentic Architecture & Orchestration | 27 % | 1, 5 | about 28 % (lab 1 + half of lab 5) |
| D2 Tool Design & MCP Integration | 18 % | 2 | about 17 % |
| D3 Claude Code Configuration & Workflows | 20 % | 6 | about 20 % |
| D4 Prompt Engineering & Structured Output | 20 % | 3 | about 17 % |
| D5 Context Management & Reliability | 15 % | 4, 5 | about 18 % (lab 4 + half of lab 5) |

Six labs, about **four days** in all: labs 2, 3 and 4 half a day, labs 1, 5 and 6 half a day to a day.
**Cost:** each lab's required path is offline and free except one live test (2 to 5 cents); with every optional
live run, about **$0.60** for the six labs (budget: $0.50 per lab, $3 for the certification).

## What makes these labs an architect's labs

Each lab is one **design decision** with a deadline, made on Kestrel's repairs platform:

1. A spike in Python (lighter than CCDV-P: one or two modules of 80-150 lines per lab), whose **tests encode the
   decision**: a budget, a routing rule, an interface, a failure mode. The tests are the decision's acceptance
   criteria, so they fail on behaviour only.
2. A short **ADR** (architecture decision record) the learner writes: `docs/adr/ADR-00N-<slug>.md` in the
   starter holds the headings and the question; the learner fills it in (one page: context with numbers, options
   considered, decision, consequences, how we will know it was wrong). `labs/lab-NN-<slug>/adr-rubric.md` is the
   self-check (6-8 observable criteria, each yes/no, and a worked "good" paragraph); `solution/docs/adr/` holds
   the reference ADR. ADRs accumulate: lab N's starter carries ADR-001 to ADR-00(N-1) from the solutions. The ADR
   is not tested by pytest: self-assessment only.

Every lab README has a section **"Which surface, and why"**: the same need on the Messages API, the Claude Agent
SDK, Claude Managed Agents and Claude Code, in a few lines each, and which one this decision picks. The facts in
it come from the docs (platform.claude.com, code.claude.com), checked on the day the lab is written.

## The running project: Kestrel Housing

**Kestrel Housing** is a fictional housing association: 4,200 homes on three estates (Eastmoor, Millbrook,
Stonefield), 38 repairs staff, about 1,100 repair requests a month, 600 contractor invoices a month. Domain
`kestrel-housing.example`. It is building **Kestrel Repairs**, an assistant that takes tenants' repair requests
by chat and e-mail, verifies the tenant, books a contractor, and hands over to the repairs desk when it must.
Meritis is engaged on a fixed-price **design engagement**: you are the architect who makes and records the
decisions, with a spike for each one. The story's calendar runs from Sunday 27 December 2026 to mid-January
2027 (fictional).

### The cast (one first name = one job; none from CCDV-P)

| Who | Job | Appears in |
|---|---|---|
| **You** | the Meritis architect on the design engagement | all |
| **Priya** (Priya Raman) | Kestrel's head of digital: sponsor, signs off each ADR | 1, 4, 5 |
| **Tomás** (Tomás Ferreira) | repairs desk lead: receives escalations and handoffs | 1, 4 |
| **Colm** (Colm Brady) | accounts payable clerk: contractor invoices | 3 |
| **Hana** (Hana Sato) | data protection officer | 2, 6 |
| **Ravi** (Ravi Menon) | Kestrel's lead developer: owns the repository, uses Claude Code | 2, 6 |
| **Gwen Adeyemi**, **Darius Kowal** | tenants (Eastmoor) | 1, 4 |

Other tenants in `data/tenants.json` (Sunita Rao, Owen Pryce, Amara Lindqvist, Felix Okafor) are records, not
characters. Contractors are companies (Brightfix Plumbing, Harlow Electrical, Mossgate Damp Specialists, Fairway
Gas Safe, Ridgemont Roofing).

## The labs

| N | Slug | Rule (module title) | Domain(s), weight | The learner builds | The trap | Starter contents | The tests check | Live check, budget |
|---|---|---|---|---|---|---|---|---|
| 1 | `lab-01-loop-and-gate` | A rule that must hold every time lives in code, not in the prompt | D1 27 % | a Messages API tool loop driven by `stop_reason`; a prerequisite gate (verify before book) and a spending cap that redirect to escalation; a post-tool normaliser | ending the loop on text ("done") or on the turn cap; one user message per tool result; the rule written in the system prompt | `kestrel/` with a loop that works on a good day: `config.py`, `data.py`, `tools.py` (fake booking backend), `assistant.py` (loop parses text, no gate), `docs/adr/ADR-001-…` skeleton | loop shape on the wire (all `tool_result` blocks in one user message, ids matched), stop on `end_turn` only, cap → `escalated/turn_limit`, gate verdicts adversarially (id spellings, null, unknown tool, other tenant), cap → redirect, normalised timestamps | one request (R-2001) on Sonnet 5.5 with the fake backend, about 2 cents |
| 2 | `lab-02-tool-catalogue` | A tool's name, description and errors are the agent's only map | D2 18 % | the tool catalogue redesigned: split and renamed tools, descriptions that say when to use which, structured errors with category and retry flag, at most 5 tools per role, a team `.mcp.json` without secrets | blaming the model for picking the wrong tool; "no results" for a failed search; one catalogue for every agent; a token in `.mcp.json` | lab 1's solution + `catalogue.py` stubs (`lint_catalogue`, `tool_error`, `ROLE_TOOLS`), a 14-tool catalogue with overlaps, `mcp/.mcp.json` with a literal token | catalogue lint (overlap, missing "use when", > 5 per role), error shape and categories, empty vs failed, strict schemas, `.mcp.json` secret scan adversarially | 8 ambiguous requests against old and new catalogue on Haiku 5.5, tool choice accuracy, about 3 cents |
| 3 | `lab-03-checked-extraction` | Valid JSON is not a correct invoice: check it in code, retry with the error | D4 20 % | structured-output invoice extraction (nullable fields, enum with `other`), validation in code (sums, dates, VAT), a retry that sends the exact errors, a nightly Batches plan with `custom_id` matching | "be accurate" in the prompt; a required field that invites invention; retrying when the value is not in the document; reading batch results in order | lab 2's solution + `invoices.py` stubs, `prompts/extract_v0.txt`, 12 invoices in `data/invoices/` | schema properties (no `minimum`, `additionalProperties: false`, nullable), validator on planted errors, retry body carries document + output + errors, no retry on absent value, no forced `tool_choice` on Sonnet 5.5, batch matching out of order, resubmit only failed, windows meet a 30-hour SLA | 2 invoices on Haiku 5.5 with structured output, about 1 cent; optional batch of 3, under 1 cent (results can take minutes) |
| 4 | `lab-04-case-facts` | Facts the case depends on never go through the summary | D5 15 % | a case-facts block pinned outside the summarised history, trimmed tool results, escalation on explicit criteria only, a structured handoff, a review plan that measures accuracy per segment | escalating on anger or length; a summary that rounds the amount; one accuracy figure for every segment | lab 3's solution + `context.py` and `escalation.py` stubs, a 40-turn conversation, 300 labelled triage decisions | facts present verbatim in every request after compaction, trimmed records, escalation table adversarially (phrasings of "a human", policy gaps, no progress; anger alone does not escalate), handoff fields, per-segment gate with a minimum sample | summarise the 40 turns on Haiku 5.5 and check the facts survive, about 2 cents |
| 5 | `lab-05-research-coordinator` | Subagents know only what the brief says; the coordinator keeps the sources | D1 27 %, D5 15 % | a coordinator that picks only the subagents a question needs, briefs them (objective, output format, sources, boundaries), runs them in parallel, retries transient failures locally, and synthesises with claim-source mapping, kept conflicts and coverage notes | running every subagent for every question; a timeout reported as "no damp found"; two conflicting figures merged into one | lab 4's solution + `research.py` stubs, 4 source corpora in `data/research/` | plan per question, brief completeness and disjoint source partitions, parallel calls in one response, failure type vs empty result, local retry count, provenance kept, conflicting figures both attributed, gap check sends one targeted follow-up | one subagent and one synthesis on Haiku 5.5, about 3 cents; optional full report on Sonnet 5.5, about 10 cents |
| 6 | `lab-06-claude-code-team` | A rule with zero exceptions is a deny rule or a hook, not a line in CLAUDE.md | D3 20 % | Claude Code configuration for Ravi's team on this very code base: short project CLAUDE.md, a path rule for tests, a deploy skill only a person can start, deny rules, a PreToolUse guard and a Stop hook, a CI review job with structured output | the team's instructions in one developer's `~/.claude/CLAUDE.md`; "never edit generated files" as prose; an `ask` rule for a banned command; a skill Claude starts by itself | lab 5's solution + a `.claude/` folder that is wrong in six ways, `hooks/guard.py` and `hooks/stop_lint.py` stubs, `ci/review.sh` that hangs | settings parsed and deny rules present, guard adversarially (`..`, backslashes, case, `./`, absolute paths, wrappers like `bash -c`, malformed JSON fails closed), Stop hook exit 2 on lint failure, skill and rule frontmatter, CI command flags | `claude -p` asked to edit a generated file, blocked by the guard; one CI review with `--json-schema` on Haiku 5.5, about 5 cents (needs Claude Code) |

## Per-lab specs

Common to every lab: README shape and test rules of the brief (offline, deterministic, < 60 s, fake API over
`httpx2.MockTransport` with the real SDK client, reusing `ccdv-p/.../tests/fakes.py`; starter fails only on
behaviour except one "good day" test; every test fails on a mutated solution; one `@pytest.mark.live` test of at
most 5 cents). Models: `claude-sonnet-5-5` for the assistant, `claude-haiku-5-5` where a cheap model does the
job. Facts verified on 16 Dec 2026 (the Sonnet, Opus and Haiku 5.5 migration guides, platform.claude.com/docs/en/models/{sonnet,opus,haiku}-5-5/migration-guide) that bind every lab: Sonnet 5.5 and Opus 5.5 return 400 on `tool_choice`
`any` or `tool` and on prefill; `temperature` and `top_p` are rejected; adaptive thinking counts against
`max_tokens`; Haiku 5.5 still accepts a forced `tool_choice`. Every API feature a lab tells the learner to use is
exercised live once, or marked "not verified live".

### Lab 1 — A rule that must hold every time lives in code, not in the prompt

**Domain:** D1 Agentic Architecture & Orchestration (27 %). **Time:** half a day to a day. **Cost:** about 2 cents.

*Situation.* Sunday 27 December, 21:55. Kestrel Repairs is in pilot on chat. In one evening: a caller who said
she was Gwen's neighbour (R-2002) got Brightfix Plumbing sent to 14 Larch Court, although the system prompt says
"always verify the tenant before booking"; Gwen's second request (R-2008, two jobs) failed with a 400 because
the loop sent each `tool_result` in its own user message; one conversation ended half-way because the model's
text said "Done, I'll check availability next" and the loop stops on the word "done"; another ran 25 calls until
the turn cap and the cap was logged as success. Amara's roof (R-2004, scaffolding about £2,400) was booked though
Kestrel's delegated limit for the assistant is **£1,500** per job. Tomás's desk learnt it from the contractor.
Priya wants an ADR by Tuesday: "where does the booking rule live, and what surface runs the loop".

*Build.* (1) `run(request) -> Outcome(status, reason, calls)` in `assistant.py`: continue while `stop_reason ==
"tool_use"`, run **every** `tool_use` block and answer with **one** user message holding all `tool_result` blocks,
each with its `tool_use_id`; stop on `end_turn`; `max_turns` (default 8) is a safety net that ends in
`escalated/turn_limit`, never in `replied`; `max_tokens` → `escalated/truncated` (no retry here: lab 1 of CCDV-P
already covers it); `refusal` → `escalated/refusal`. (2) `gate.py`: `Gate.check(tool_name, tool_input, state) ->
Verdict(allow: bool, reason: str, message_to_model: str)`, run before every tool call. `book_contractor` is
denied until `verify_tenant` returned `verified` **for the same tenant id** in this conversation; ids are
normalised (strip, upper, unicode NFKC, reject anything not matching `T-\d{4}`); an estimate above
`Config.booking_limit_gbp` (1500) is denied with a message that redirects to `escalate_to_human` (reason
`over_limit`); unknown tool, malformed or null input → deny (`fail closed`). A denied call returns a
`tool_result` with `is_error: true` and the instructive message, so the model can recover. (3) `normalise.py`:
a post-tool step that rewrites contractor availability (Unix seconds, ISO 8601, `AVL-MMDD-HHMM`) to ISO 8601 UTC
before the model reads it; unparseable slots are dropped and counted, never passed raw. (4) ADR-001: rule in
prompt vs gate in the application vs Agent SDK `PreToolUse` hook vs Claude Code hook; loop on the Messages API
vs Agent SDK vs Managed Agents, decided for a pilot of 1,100 requests a month.

*Reason strings the tests assert.* Outcome: `replied`, `booked`, `escalated/turn_limit`, `escalated/over_limit`,
`escalated/requested_human`, `escalated/truncated`, `escalated/refusal`, `not_booked/unverified`. Gate:
`allowed`, `not_verified`, `other_tenant`, `over_limit`, `unknown_tool`, `malformed_input`.

*Starter.* Lab 1 has no previous lab: the starter is the "good day" assistant (about 120 lines): `config.py`
(`Config` with `booking_limit_gbp`, `max_turns` declared, unused), `data.py` (loads `ccar-f/data/*.json`),
`tools.py` (four tools on a fake backend: `verify_tenant`, `find_contractor`, `book_contractor`,
`escalate_to_human`; bookings land in a `Bookings` list), `assistant.py` (loop that stops on text containing
"done" or "complete", sends one user message per result, no gate), `gate.py` and `normalise.py` stubs with
`NotImplementedError`, `docs/adr/ADR-001-booking-rule.md` skeleton, `tests/fakes.py` (copy of ccdv-p's),
`tests/test_lab01.py`. Shared data: `data/tenants.json`, `data/contractors.json`, `data/requests.json`
(already in place).

*Tests (about 20).* Good day: R-2001 booked in 4 calls (passes in starter). Loop: two `tool_use` blocks → the
next request has exactly one user message with two `tool_result`s and matching ids; a text "done" with
`stop_reason: tool_use` keeps looping; cap reached → `escalated/turn_limit` and `api.calls == max_turns`. Gate:
book before verify → denied and no booking; verify T-1041 then book T-1042 → `other_tenant`; ids `" t-1041"`,
`"T-1041​"`, `"T‑1041"` (non-breaking hyphen), `None`, `{}` → never allowed unless they normalise to the
verified id (the zero-width one is rejected); estimate 1500 allowed, 1500.01 denied, `"2,400"` string denied as
malformed; unknown tool denied. Redirect: a denied over-limit booking followed by `escalate_to_human` →
`escalated/over_limit`, zero bookings. Normaliser: the three formats, a garbage slot dropped and counted. Live:
R-2001 on Sonnet 5.5, assert booked or escalated with a reason from the table, and print the call count and cost.

*Trap to name in the README.* A system-prompt rule holds most of the time; the gate holds every time. The cap is
not a stop condition. The model's text is not a control signal.

### Lab 2 — A tool's name, description and errors are the agent's only map

**Domain:** D2 Tool Design & MCP Integration (18 %). **Time:** half a day. **Cost:** about 3 cents.

*Situation.* Monday 4 January. Ravi has grown the catalogue to 14 tools for three agents (intake, scheduling,
reporting): `search_repairs` and `lookup_repairs` differ by one word; `get_data` takes any SQL; `fetch_url` can
reach any address; errors come back as `"Operation failed"`; during a 20-minute database outage `search_repairs`
returned `[]` and the assistant told Owen Pryce he had no open repair (he had three). Hana asks where the
maintenance system's token is: it is committed in `.mcp.json`. On 40 logged requests the intake agent picked
the wrong tool 9 times.

*Build.* (1) `catalogue.py`: the redesigned catalogue: split `get_data` into purpose-specific tools, rename the
overlapping pair (`find_open_repairs_for_tenant` vs `get_repair_by_reference`), descriptions that say what it
does, what it returns, when to use it and when to use the other one; `strict: true` with
`additionalProperties: false`; `ROLE_TOOLS` mapping each role to at most 5 tools (plus one scoped cross-role
tool where justified). (2) `lint_catalogue(tools, roles) -> list[Finding]`: flags descriptions under 3 sentences,
missing "Use when"/"Do not use" wording, two descriptions too similar (token Jaccard above 0.6), a role above
5 tools, an unconstrained URL or SQL parameter. (3) `tool_error(category, message, retryable, next_step)`:
categories `transient`, `validation`, `business`, `permission`; result as `tool_result` with `is_error: true`
and a JSON body; a search that found nothing returns a valid empty result (not an error); a timeout returns
`transient`, retryable. (4) `mcp/.mcp.json` for the team's maintenance server with `${KESTREL_MAINTENANCE_TOKEN}`
in a header, and `scan_for_secrets(text) -> list[str]` that the test runs on the committed config. (5) ADR-002:
custom MCP server for the maintenance system vs the existing community one, per-role scoping, resources for the
catalogue of repair categories, where each agent's tools come from.

*Reason strings / values.* Lint codes: `too_short`, `no_when_to_use`, `overlap`, `too_many_tools`,
`unconstrained_parameter`. Error categories as above.

*Starter.* Lab 1's solution + `catalogue.py` with the old 14-tool catalogue and stubs, `mcp/.mcp.json` with a
literal bearer token, `data/repairs.json` (new shared file: open repairs per tenant, with references
`RR-xxxxx`), `data/tool-choice-cases.json` (40 logged requests with the expected tool), ADR-002 skeleton.

*Tests (about 20).* Lint on the old catalogue finds each planted defect; on the new one finds none; every role
≤ 5 tools and every tool reachable from a role; every schema strict, `additionalProperties: false`; error body
fields and categories; outage → `transient` and the assistant escalates instead of saying "no repair"; empty
search → empty list, no `is_error`; secret scan adversarially: `Bearer abc…`, `token: "…"`, base64 blob, the
token split across a string concatenation, a `${VAR}` reference (allowed), `$VAR` without braces (flagged:
not the documented form), mixed case header names. A request never sets `tool_choice` `any`/`tool` on Sonnet
5.5. Live: the 8 most ambiguous cases on Haiku 5.5 against both catalogues, accuracy printed (the test asserts
only that the run completes and stays under its token budget).

### Lab 3 — Valid JSON is not a correct invoice: check it in code, retry with the error

**Domain:** D4 Prompt Engineering & Structured Output (20 %). **Time:** half a day. **Cost:** about 1 cent.

*Situation.* Thursday 7 January. Colm keys 600 contractor invoices a month by hand. The first extraction spike
("extract the invoice, be accurate") returned JSON that parsed and was wrong: on 12 sample invoices, line items
did not add up to the total on 3, a VAT number was invented on 2 invoices that have none (sole traders), a date
"03/01/27" became 1 March, and a retry sent the same request again and got the same mistake. Priya wants 600
invoices a night at the lowest cost, matched to purchase orders by the morning.

*Build.* (1) `INVOICE_SCHEMA` for structured outputs (`output_config.format`): `additionalProperties: false`
everywhere, nullable `vat_number`, `po_reference`; `category` enum of the trades plus `other` with
`category_detail`, and `unclear`; no `minimum`/`maximum` (rejected by the schema subset: ranges checked in
code); line items as a list of objects. (2) The prompt `prompts/extract_v1.txt`: explicit criteria, date
normalisation rule (UK day-first, ISO output), 3 few-shot examples in `<example>` tags covering three layouts
(table, prose, sole trader without VAT). (3) `validate(invoice, document) -> list[Error]`: line items sum to
`stated_total` within £0.01, VAT = 20 % of net within £0.01 when present, dates parse and are not in the future,
`vat_number` matches `GB\d{9}` when present. (4) `extract(document, client)`: one call; on validation errors,
one retry that sends the document, the failed output and the exact errors; **no retry** when the only error is a
value absent from the document (`not_in_source`): flag for a human. (5) `batch.py`: `build_requests(invoices)`
with `custom_id` = invoice file stem, `match(results)` by `custom_id` (results arrive in any order),
`to_resubmit(results)` = `errored` and `expired` only, `windows(sla_hours=30, batch_hours=24)` returns the
submission interval that keeps waiting + processing within the SLA. (6) ADR-003: synchronous vs Batches for the
nightly run (cost at 600/night, latency, no tool loops inside a batch), structured outputs vs a strict tool, what
code still checks.

*Statuses.* `accepted`, `corrected_on_retry`, `needs_human/not_in_source`, `needs_human/still_invalid`.
Error codes: `sum_mismatch`, `vat_mismatch`, `bad_date`, `future_date`, `bad_vat_number`, `not_in_source`.

*Starter.* Lab 2's solution + `invoices.py` and `batch.py` stubs, `prompts/extract_v0.txt`, shared
`data/invoices/INV-*.txt` (12 invoices, 3 layouts, planted traps) and `data/invoices/expected.json`.

*Tests (about 22).* Schema walk: no `minimum`/`maximum`, every object closed, nullable fields typed with a null
branch, enum includes `other` and `unclear`. Validator: each planted error found, a correct invoice passes,
rounding at £0.005 boundaries. Retry: the second request body contains the document, the first output and each
error code; `not_in_source` → no second call. Request: `output_config.format` present, no `tool_choice`
`any`/`tool`, no `temperature`, no prefill. Batch: 5 results shuffled → matched by id; `succeeded`, `errored`,
`expired`, `canceled` → only errored and expired resubmitted (canceled is reported); windows for SLA 30 h → every
6 h at most. Live: two invoices on Haiku 5.5 with structured outputs, both validate.

*Not verified yet (to check live when writing the lab):* structured outputs on Haiku 5.5 with this schema; the
Batches API result types on the pinned SDK.

### Lab 4 — Facts the case depends on never go through the summary

**Domain:** D5 Context Management & Reliability (15 %). **Time:** half a day. **Cost:** about 2 cents.

*Situation.* Monday 11 January. Gwen's leak has become a 40-turn conversation over two weeks. After the history
was summarised to save tokens, the assistant told her compensation was "around £200" (Tomás agreed £240) and
proposed an appointment on the 14th (it was moved to the 15th). The same week it escalated Darius because he
wrote in capitals, though his fix was a simple reset, but kept answering Sunita, who had asked twice for "a real
person". Tomás receives escalations with no transcript and calls tenants back to ask everything again. Priya
wants to stop human review of triage where the model says it is 90 % sure: on 300 labelled decisions, overall
accuracy is 96 %, but **gas** decisions are right 71 % of the time (17 of 24).

*Build.* (1) `context.py`: `CaseFacts` (tenant id, repair references, agreed amounts, appointment dates,
promises made) extracted into a block sent in **every** request outside the summarised history;
`compact(messages, keep_last)` summarises older turns and never touches the facts; `trim(record, fields)` keeps
only the fields the task needs from a 40-field repair record. (2) `escalation.py`: `should_escalate(conversation,
policy) -> Decision(escalate, reason)` on explicit criteria only: the tenant asks for a human (any phrasing:
"real person", "speak to someone", "HUMAN", "agent please", other languages listed in the data), the request is
not covered by the policy table (a policy gap: hotel costs, a competitor's price), no progress after N turns;
anger, capitals or length alone do not escalate. (3) `handoff(case) -> Handoff` with ids, issue, steps taken,
root cause if known, recommendation; JSON-serialisable for the desk's queue. (4) `review_plan(labels,
threshold, min_n)`: accuracy per segment (trade × channel), auto-approve only segments at or above the threshold
with at least `min_n` labels, and a stratified sample of high-confidence items in every segment.
(5) ADR-004: when to reduce human review, and what the assistant's context contains (facts block, summary,
trimmed records) with its token budget.

*Reason strings.* `requested_human`, `policy_gap`, `no_progress`, `none`. Review plan statuses:
`auto_approve`, `human_review`, `insufficient_data`.

*Starter.* Lab 3's solution + stubs, shared `data/conversations/gwen-40-turns.json`, `data/policy.json`
(covered request types), `data/triage-labels.jsonl` (300 rows with segment, model confidence, correct or not),
`data/human-request-phrasings.json` (positives and look-alikes such as "the human body needs heat").

*Tests (about 22).* After `compact`, the request still contains "£240" and "2027-01-15" verbatim, in the facts
block, and the summary is shorter than the turns it replaced; `trim` keeps listed fields only; escalation on
every positive phrasing, none on look-alikes or on capitals alone, `policy_gap` on hotel costs, `no_progress`
after N turns; handoff has every field and no raw transcript; review plan puts gas in `human_review` despite 96 %
overall, a segment with 4 labels in `insufficient_data`; the sample contains high-confidence items from every
segment. Live: summarise the 40 turns on Haiku 5.5 with the facts block, assert the facts survive in the next
request.

### Lab 5 — Subagents know only what the brief says; the coordinator keeps the sources

**Domains:** D1 Agentic Architecture & Orchestration (27 %), D5 Context Management & Reliability (15 %).
**Time:** half a day to a day. **Cost:** about 3 cents (10 more with the optional full report).

*Situation.* Thursday 14 January. The board asks Priya for a damp-and-mould report on the three estates by
Monday. The first multi-agent spike ran all four research subagents (repair logs, inspection reports, tenant
survey, regulator guidance) for every question, even "how many open mould jobs on Eastmoor?"; two subagents
searched the same repair logs; the inspection subagent timed out and the report said "no damp issues found in
inspections"; the report gave Millbrook "31 % of homes affected" where the survey says 31 % and the inspections
say 18 % (different years), without saying which source said what.

*Build.* (1) `research.py`: `plan(question) -> list[str]` picks only the subagents the question needs (rules
over question features, or a structured-output call; the test fixes the expected plans); `Brief(objective,
output_format, sources, boundaries, known_findings)`, built per subagent with disjoint `sources`.
(2) `run_subagents(briefs)` issues independent subagents in parallel (several tool calls in one coordinator
response, run concurrently) and retries a `transient` failure once locally; every other failure comes back as
`SubagentFailure(type, query, attempts, partial_results, alternatives)`, never as an empty finding. (3)
`Finding(claim, source_id, location, date, figure)`; `synthesise(findings, failures) -> Report` keeps the
claim-source mapping, keeps two credible conflicting figures side by side with their dates, and lists gaps in
`coverage_notes`. (4) `gap_check(report, question)` sends at most one targeted follow-up brief per gap.
(5) ADR-005: fixed pipeline vs dynamic decomposition; own coordinator on the Messages API vs Agent SDK subagents
(`AgentDefinition`, the Agent tool, pre-approved in `allowedTools` in the docs' examples) vs Managed Agents, decided for a weekly board report.

*Statuses.* Failure types: `timeout`, `unavailable`, `permission`, `not_found`, `invalid_query`, `bad_output`. Report sections: `findings`,
`conflicts`, `coverage_notes`.

*Starter.* Lab 4's solution + `research.py` stubs, shared `data/research/` (`repair-logs.jsonl`,
`inspections.jsonl`, `survey-2025.json`, `regulator-guidance.md`), `data/research/questions.json` with
expected plans.

*Tests (about 22).* Plans per question (the Eastmoor count needs one subagent); every brief has the five fields
and source sets are disjoint; two independent subagents → one coordinator response with two tool calls and both
run; a timeout retried once then reported with partial results; a permission error not retried; the report has
the 31 % and 18 % with their sources and dates; no finding without a source; a failed source appears in
`coverage_notes`, not as "none found"; gap check issues exactly one follow-up. Live: one subagent and the
synthesis on Haiku 5.5.

### Lab 6 — A rule with zero exceptions is a deny rule or a hook, not a line in CLAUDE.md

**Domain:** D3 Claude Code Configuration & Workflows (20 %). **Time:** half a day to a day. **Cost:** about 5
cents (needs Claude Code).

*Situation.* Tuesday 19 January. Ravi's team now works on the `kestrel` code base with Claude Code. A new
developer did not get the team's conventions (they are in Ravi's `~/.claude/CLAUDE.md`); a 600-line root
CLAUDE.md mixes everything; Claude edited `kestrel/generated/schemas.py` (generated from the catalogue) twice
although CLAUDE.md says not to; it ended a turn with the linter red; the `/deploy` skill started by itself when
someone wrote "can we deploy this?"; a `git push --force` went through an `ask` prompt approved by reflex; the
CI review job exited 0 on a prose verdict ("Not LGTM") and was green; Hana found the MCP token from lab 2 in a developer's shell
history.

*Build.* In the lab folder, a `.claude/` configuration and two hook scripts: (1) a project `CLAUDE.md` under 60
lines that `@`-imports topic files, and `.claude/rules/tests.md` with `paths: ["**/tests/**/*.py"]`;
(2) `.claude/settings.json`: `deny` for `Edit(/kestrel/generated/**)` (a `Write(path)` rule never matches; a leading `/` is relative to the settings source) and `Bash(git push --force*)`,
a `PreToolUse` hook on `Edit|Write|Bash` running `hooks/guard.py`, a `Stop` hook running `hooks/stop_lint.py`;
(3) `hooks/guard.py`: reads the hook JSON on stdin, blocks (exit 2 with a reason on stderr) any write to a
generated path however it is spelt, and any Bash command that writes there or force-pushes, through wrappers;
malformed input fails closed; (4) `hooks/stop_lint.py`: runs the check command given in the starter (no new dependency:
`python -m compileall -q kestrel` then the lab's own tests) and exits 2 with the failures when it is red;
(5) `.claude/skills/deploy/SKILL.md` with `disable-model-invocation: true` and `argument-hint`;
(6) `ci/review.sh` running `claude -p` with `--output-format json`, `--json-schema`, `--max-turns`, an explicit
`--allowedTools` and `--permission-mode dontAsk` (a call that would prompt is denied; reads still run); (7) ADR-006: what goes where (CLAUDE.md, rules, skills, settings,
hooks, user vs project scope).

*Starter.* Lab 5's solution + a `.claude/` folder wrong in six ways (the trap list above), `hooks/*.py` stubs,
`kestrel/generated/schemas.py`, `ci/review.sh` without `-p` flags.

*Tests (about 25).* Settings JSON parses, deny rules present, no `ask` for force push, hooks point at existing
scripts; guard on payloads: `kestrel/generated/x.py`, `./kestrel/generated/x.py`,
`kestrel/../kestrel/generated/x.py`, `kestrel\\generated\\x.py`, `KESTREL/Generated/x.py` on a case-insensitive
check, an absolute path under the project, `bash -c "echo > kestrel/generated/x.py"`, `sed -i … generated`,
`git push -f`, `git push --force-with-lease`, empty stdin, invalid JSON, missing `tool_input` → exit 2; normal
edits → exit 0. Stop hook: red lint → exit 2 with the failure, green → 0, and it does not loop forever when
`stop_hook_active` is true. Skill and rule frontmatter parsed; CLAUDE.md under 60 lines with no secret; the CI
command line has every flag. Live (needs Claude Code and the key): `claude -p` asked to add a comment to the
generated file is blocked by the guard; one review with `--json-schema` on Haiku 5.5 returns valid JSON.

*Not verified yet:* the exact hook payload fields and `stop_hook_active` on the installed Claude Code version
(check against code.claude.com/docs/en/hooks when writing the lab).

## Repository layout

```
claude-certifications/ccar-f/
  README.md  PLAN.md  pyproject.toml  uv.lock
  data/                 shared, additive only (lab 1: tenants, contractors, requests)
  labs/lab-NN-<slug>/
    README.md  adr-rubric.md
    starter/  kestrel/  tests/{fakes.py,test_labNN.py}  docs/adr/  conftest.py
    solution/ (same tree, the work done, reference ADR)
```

## Meritis Academy

Formation "Hands-on labs — Claude Certified Architect – Foundations (CCAR-F)", id **951**: welcome
module **1746** (objectives, prerequisites, time, cost, cast, domain codes, self-assessment, help link).
One module per lab on the CCDV-P template (module 1737), title = the rule of the table above, subtitle
"<Topic> · exam domain Dx (yy %) · half a day" (or "half a day to a day"), with a 6-question quiz per module.
