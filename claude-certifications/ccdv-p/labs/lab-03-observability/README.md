# Lab 3 — Observability and incidents: a rate you cannot slice hides the incident

**Exam domains:** D3 Observability and Production Monitoring (12 %) and D4 Advanced Debugging and
Incident Response (10 %).
**Time:** about 3 h. **API cost:** under $0.05 (the self-check tests are offline).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 2, at the cost their
READMEs give; add `-k lab03` to run this lab's alone.

## The situation

Monday 28 December, 09:15. Prompt v2 has served 50 % of the accounts since 14 December (lab 2's
rollout, widened). The support leads write to Nadia, Fernbrook's on-call engineer: "more tickets end
up with humans lately". Their tool counts **19** tickets passed to a human in the week of 14 December
and **25** the week after, on fewer tickets.

Nadia opens five of last week's escalations. Each one says `escalated / ungrounded`: the lab 2 gate
held back a reply that cited nothing. Each one looks like the gate doing its job. Nobody can say
since when it got worse, for which customers, or why: the agent's only telemetry is `print()`.

Your job: give every ticket a trace that says what happened without saying what the customer wrote;
then find the incident in two weeks of traces, measure it, alert on it, and make sure it cannot come
back unnoticed.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv sync                                                  # adds opentelemetry-sdk 1.46.1, pinned
uv run pytest labs/lab-03-observability/starter          # 49 passed, 20 failed: your to-do list
```

`starter/` is lab 2's solution, plus what this lab needs: `SupportAgent(tracer_provider=...,
meter_provider=...)` and `Config.trace_content` (declared, unused), `fernbrook/telemetry.py`,
`fernbrook/analysis.py` and `fernbrook/slo.py` (stubs), and a new customer `ACC-1005` with ticket
`T-1006`. The shared data lives in `ccdv-p/data/`, not in `starter/`: `data/traces-2w.jsonl` is the
two weeks rebuilt from the support tool and the API logs, in the shape of the spans you build in
step 1. Its generator, `data/generate_traces.py`, says what is in the data: read it after step 2.

A few words, if OpenTelemetry is new to you. A **span** is one timed operation with attributes
(a tool call, a model call, a ticket). A **trace** is the tree of spans of one request, tied
together by a trace id. A **tracer provider** is the object that creates spans and hands them to
an **exporter** (console, file, a collector). **`traceparent`** is the HTTP header that carries the
trace id to another service, so its spans join the same trace.

### The span contract

The tests look for these names; the attributes follow the OpenTelemetry GenAI conventions where
one exists.

| Span | Parent | Attributes |
|---|---|---|
| `fernbrook.ticket` | none: one trace per ticket | `fernbrook.ticket.id`, `fernbrook.account.id`, `fernbrook.account.plan`, `fernbrook.prompt.version`, `fernbrook.model`, `fernbrook.status`, `fernbrook.reason`, `fernbrook.kb.articles` (list), `fernbrook.citations` (list), `fernbrook.llm_calls`, `fernbrook.usage.input_tokens`, `.output_tokens`, `.cache_read_input_tokens`, `.cache_creation_input_tokens`, `fernbrook.cost_usd`. Status `ERROR` when the ticket is `failed`, `deferred` or `halted` |
| `anthropic.messages.create` | `fernbrook.ticket` | the SDK's own span: you do not write it |
| `execute_tool <tool>` | `fernbrook.ticket` | `gen_ai.tool.name`, `gen_ai.tool.call.id`, `fernbrook.tool.is_error`, `fernbrook.tool.sources` |

With `Config.trace_content`, the ticket span also carries `fernbrook.ticket.subject`,
`fernbrook.ticket.body` and `fernbrook.reply`, e-mail addresses redacted. Metrics: counters
`fernbrook.tickets` (by status, reason, prompt version, plan), `fernbrook.cost` (USD) and
`fernbrook.tokens` (by type), by model and prompt version.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — One trace per ticket, and nothing personal in it

Read the Claude SDK before you add a span. `anthropic` 2.22.0 already emits an
`anthropic.messages.create` span per `create` call: request id, model, stop reason, token usage
with the cache fields, and its retries as `http.request.resend_count`. It also sends `traceparent`,
so the API's own spans, once an organization admin adds a destination, join the same trace. So you
do not wrap model calls in spans of yours: you run them **inside** the ticket span, and give the SDK
your tracer provider with `open_telemetry={"tracer_provider": ...}` in `client.with_options(...)`.

- Open `fernbrook.ticket` around the whole ticket, one `execute_tool` span around each tool, and
  record the outcome on the ticket span once the result is known. Add the three counters.
  Put the span code in a `Telemetry` class in `telemetry.py`, built by `SupportAgent`.
- The tests read these as span attributes (`fernbrook.llm_calls`, `fernbrook.kb.articles`, the cache tokens),
  and they come from new `Result` fields that the starter does not declare yet: `llm_calls`
  (model calls of the ticket), `kb_articles` (knowledge base article ids it retrieved, without
  the `kb/` prefix and the `#anchor`), `cache_read_input_tokens` and `cache_creation_input_tokens`
  (from `usage`, 0 when absent).
- To watch the spans yourself, add a `--trace` flag to `__main__.py` (the solution has one): build
  a `TracerProvider` with a `SimpleSpanProcessor(ConsoleSpanExporter())` and register it with
  `trace.set_tracer_provider` before the agent exists.
- Escalation is the agent working as designed: only `failed`, `deferred` and `halted` are errors.

Three traps, each with a test:

- **The environment can turn content capture on.** `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content`,
  set on a host to debug something else, makes the SDK export every prompt: the ticket body and the
  account record with the contact's address. The SDK reads those variables only for a client
  built **without** an `open_telemetry` option; any option passed in code counts as complete,
  even one that only carries a tracer provider. So what protects you is that the agent always
  passes one. Writing `"traces": {"content_mode": "metadata_only"}` in it states the intent for
  the reader; the test checks the protection (the SDK's spans reach your provider, and carry no
  content, while the variable is set).
- **Tool arguments are content.** `send_email` carries a body and an address: record the tool's
  name and outcome, never its input.
- **An id on a metric is one time series per ticket.** Ticket and account ids go on spans, not on
  metric attributes.

`Config.trace_content` is the opt-in for an investigation: subject, body and reply on **your**
span, addresses replaced by `[email]`. The SDK's spans stay metadata-only, because the SDK cannot
redact what it exports. Know what redaction misses: on the live API, the reply to `T-1002` began
"Hello Tomás", and a name is personal data too.

The tests also check:

- A ticket with two model calls and two tool calls exports exactly five spans, all in one trace, and each
  span other than `fernbrook.ticket` has the ticket span as its parent.
- On the ticket span, `fernbrook.reason` is the empty string (not absent) for a `replied` ticket;
  `fernbrook.model` is the model that answered; `fernbrook.account.plan` comes from the account record
  (`business`); `fernbrook.prompt.version` is the version served (`v2` at `rollout_percent=100`); the token
  attributes are summed over the ticket's model calls (two calls of 1,000 in and 200 out give 2,000 and 400);
  `fernbrook.cost_usd` equals `Result.cost_usd`; `fernbrook.kb.articles` lists article ids such as
  `customs-holds`. The model span of the SDK carries `anthropic.request.id` and
  `gen_ai.usage.cache_read.input_tokens`.
- With content capture off, nothing from the ticket subject, the ticket body or the reply, and no e-mail
  address (not even the `to` of a `send_email` call), appears in any attribute of any span, while the
  environment variable above is set. With `trace_content=True`, `fernbrook.ticket.body` and `fernbrook.reply`
  hold the text, with every address replaced by `[email]`.
- `redact` replaces each address with `[email]` and leaves the rest of the text as it was. The counters are
  created on the meter provider given to `SupportAgent`: the sum of `fernbrook.tickets` is the number of
  tickets, the sum of `fernbrook.cost` is their total cost, and no attribute value of a counter looks like a
  ticket or account id (`T-1001`, `ACC-1001`).

When you count tokens, sum one source: `fernbrook.usage.input_tokens` follows the Messages API
response and excludes cache reads and writes; the SDK's `gen_ai.usage.input_tokens` includes them.

### Step 2 — Find the incident in two weeks of traces

`data/traces-2w.jsonl` holds 496 tickets, one line per ticket span, with a summary of its children.
Write `analysis.py`:

- `escalation_rate(traces, by)`: tickets and escalations per combination of values of any
  attributes. A list attribute puts a ticket in the cohort of each value: a ticket that retrieved
  `customs-holds` and `delays` counts in both.
- `most_deviant_cohort(traces, dimensions, min_volume=30)`: over cohorts on one or two attributes,
  the one furthest above the rest of the traffic. Compare it with the **rest**, not the global
  rate, which contains the cohort; and measure the distance in standard errors, so that 2
  escalations out of 3 tickets do not win. The **two-proportion z-score** is
  `(p1 - p2) / sqrt(p * (1 - p) * (1/n1 + 1/n2))`, with `p1`, `n1` the cohort's rate and size, `p2`,
  `n2` the rest's, and `p` the pooled rate of both: the bigger it is, the less likely the gap is
  chance.
- `incident_start(traces, cohort)`: the day that best separates a calm "before" from a worse "after".
- `excess_escalations(traces, cohort, since)`: escalations after the start, minus what the cohort's
  own rate before the start predicts.

What the tests read. A trace is a dict keyed by span attribute (`fernbrook.status`, `fernbrook.prompt.version`,
...), plus `start` (ISO time) and `duration_ms`; a ticket is escalated when its `fernbrook.status` is
`escalated`. `escalation_rate` returns a dict whose keys are tuples of values in the order of `by`, and whose
values have `.tickets` and `.escalated`. `most_deviant_cohort` returns an object with `.attributes` (a dict
such as `{"fernbrook.prompt.version": "v2", "fernbrook.kb.articles": "customs-holds"}`), `.rate` and
`.rest_rate`; on the real traces its rate is more than 3 times the rest's. `incident_start` takes that `.attributes` dict and returns a `datetime.date` (21 December);
`excess_escalations(traces, cohort, since)` takes the same dict and a `date`, and returns about 14.

The traps are in the data: a model that escalates more but served a dozen tickets, a plan that
looks guilty because it holds most of the real cohort, and the global rate, which barely moved.

### Step 3 — From the incident to the learning loop

**SLOs in code** (`slo.py`), measured on traces:

| SLI | Good events / measure | Objective |
|---|---|---|
| grounded-reply rate | drafted replies that went out; a draft is a reply sent or held back as `ungrounded` | ≥ 95 % |
| p95 ticket latency | duration of the ticket span, nearest rank (sort the durations; take the value at position `ceil(0.95 * n)`, counting from 1) | ≤ 15 s |
| cost per resolved ticket | **all** spend divided by the tickets resolved with a reply | ≤ $0.02 |

Then `first_alert`: a multiwindow burn-rate alert on the grounded-reply SLO, built on `burn_rate(traces,
objective)`, which `slo.py` must also provide. The burn rate is the
bad share divided by the error budget (5 %); the alert fires on the first hour when both the last
24 hours and the last 6 hours burn at 4 times the budget or more, with at least 20 drafts in the
long window. Run it on all the traffic, then on each prompt version. Would it have fired, and when?

The tests also check:

- The SLI functions read `fernbrook.status`, `fernbrook.reason`, `duration_ms` (milliseconds in, seconds out)
  and `fernbrook.cost_usd` of each trace. A draft is a `replied` ticket or an `escalated` one whose reason is
  `ungrounded`; `deferred`, `failed`, `halted` and the other escalations (`refusal:...`, `truncated`) are not
  drafts and move neither the rate nor the burn rate. With no draft at all, the rate is 1.0.
- `burn_rate(traces, objective)` is a function of `slo` too: the bad share of the drafts divided by
  `1 - objective`, so 19 sent and 1 held back at objective 0.95 burn at 1.0.
- `cost_per_resolved_ticket` divides the cost of **every** trace, escalated ones included, by the number of
  `replied` tickets.
- `first_alert(traces)` returns a timezone-aware UTC `datetime` (the hour it fires) or `None`, evaluated hour by
  hour from each trace's `start`. On the recorded traces, the v2 traces fire it between 21 December 09:00 UTC
  and 23 December, the v1 traces never, and neither do all the traces together.

**Find the cause.** Once you have the cohort, Nadia turns content capture on for it for one hour.
Two of the drafts held back:

> SHP-58040 is held at the Antwerp hub under customs case CUS-2026-04417. Customs has not given us a
> release date yet, so I cannot give you one: a colleague will follow up as soon as they do.

> Your shipment is held at Rotterdam customs (case CUS-2026-04388) because the commercial invoice is
> missing. I do not have a release date to share; our customs team will be in touch.

Nothing in them is a claim. Find why the gate thinks otherwise, fix it in `grounding.py`, and read
`test_regression_a_customs_case_reference_is_not_a_claim`: the incident as a test, with the fake API
replaying the failing cohort's ticket (`T-1006`, prompt v2). The fix must not open the gate: the
same test checks that a real date next to a case reference is still held back.

**Write the postmortem.** Blameless: a contributing factor names a missing safeguard, not a person.

```markdown
# Postmortem: <what customers saw, in one line>

Status: draft | Date: | Authors: | Severity:

## Summary
<two or three sentences: what happened, to whom, for how long, how many tickets>

## Impact
<tickets affected, excess escalations, hours of human work, customers who waited>

## Timeline (UTC)
| When | What happened | How we know |
|---|---|---|
| | the trigger | |
| | the first alert that would have fired | |
| | detection | |
| | mitigation | |

## Root cause and trigger
## Contributing factors
<what let the trigger become an incident, and what kept it invisible for a week>
## What went well, what went badly, where we were lucky
## Action items
| Action | Prevents, detects or mitigates | Owner | Due |
|---|---|---|---|
```

### Check

```bash
uv run pytest labs/lab-03-observability/starter                  # 69 passed
uv run pytest -m live labs/lab-03-observability/starter          # live: needs ANTHROPIC_API_KEY, about 1 cent
uv run python -m fernbrook --trace T-1006                        # live: needs ANTHROPIC_API_KEY, about 2 cents; from starter/: every span on the console (once you add --trace, step 1)
```

Then compare with `solution/`. `telemetry.py`, `analysis.py` and `slo.py` open with the idea in a
diagram or a table: write yours before you read them.

## Going further

- Record **why** the gate fired, not only that it did: the claim markers it matched are metadata,
  not content. With them on the span, "-04417" would have stood out the first day.
- Add a Claude API tracing destination (an organization admin, through the Admin API or the
  Console): the API's spans then nest under the SDK's, one trace per ticket from your code to each
  model request. To tag the end customer, send an opaque `user.id` in W3C `baggage`, never an
  e-mail address: the API drops a `user.id` that contains one.
- Redact the SDK's spans too: wrap the exporter and rewrite the attributes of each span before it
  leaves the process. Then compare the cost of keeping that wrapper correct with the cost of
  leaving content capture off.
- Wire the v2 burn-rate alert to lab 2's kill switch: page, and roll back the cohort that burns.
- In production, use a `BatchSpanProcessor` (the console example exports synchronously on every
  span) and set `OTEL_SERVICE_NAME`: without it, the live spans said `unknown_service:python.exe`.
- The cache fields are 0 on every live span: the agent sets no cache breakpoint. Lab 6 adds one, and
  then `cost_usd` has to price cache reads and writes.

## What the exam asks about this

Instrumenting an LLM application with OpenTelemetry and the GenAI semantic conventions, and reusing
the spans the SDK already emits instead of duplicating them; joining client and API spans with
trace context; content capture off by default, opt-in with redaction, and why environment
variables must not decide it; metric cardinality; token and cost accounting from usage fields,
cache included; finding a failure cohort in traces at scale rather than reading single traces;
comparing a cohort with the rest of the traffic and with its own past; SLIs, SLOs, error budgets
and multiwindow burn-rate alerts sliced by rollout cohort; blameless postmortems; turning an
incident into a regression test.
