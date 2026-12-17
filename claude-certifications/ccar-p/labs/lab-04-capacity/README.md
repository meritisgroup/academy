# Lab 4 — Capacity: size for the limit that binds first, and let what can wait go to a batch

**Exam domain:** D3 Integration (21 %).
**Time:** about a day (5 h of code, 1 h for the ADR). **API cost:** the self-check is offline and free; the
optional live check, a 2-request Message Batch on Haiku 5.5, cost $0.00008 at the batch price and ended in about
2 minutes (measured 17 Dec 2026; count 1 to 5 minutes, up to 24 hours on a busy day).

## The situation

Wednesday 3 February 2027, 17:00, at the end of an audit day. Hamid, the FinOps controller, owns cost and
capacity. His incident list:

- **429s for two hours.** 12 sites sent 2,400 reports between 08:00 and 16:00, three times the average rate from
  09:00 to 11:00. Intake (`ae-intake`, Haiku 5.5, workspace `pv-intake` of `verdanne-phi`) answered 429 from 09:02
  to 11:05. On 4 January Hamid had sized `pv-intake` on the average minute with **cache reads counted as input and
  `max_tokens` counted as output**; the platform team set its limits from that sheet: 10 requests, 12,000 input
  tokens and 6,000 output tokens per minute.
- **The night backlog on Batches.** To halve its cost, a developer moved the overnight intake backlog (300
  reports, PHI, due before 08:00) to the Message Batches API in `verdanne-phi`. **Every batch was refused with
  400.**
- **Six hours of retries.** On 28 January a re-run of the case archive on Opus 5.5 at high effort took
  `verdanne-phi` to its monthly spend cap. Every request then returned 429, and the intake code, which retried
  every 429, **retried for six hours** before anyone looked.
- **One workspace per team.** On 25 January each team got its own workspace "for isolation"; the night backlog
  now runs from three of them, and its **cache hit rate fell**.

Hamid: "My sheet says we need 35,000 input tokens a minute at the peak. Do we ask for a higher tier?"

A **rate limit** caps what an organisation, or a workspace, may send per minute: requests (**RPM**), input
tokens (**ITPM**) and output tokens (**OTPM**), per model. A **workspace** groups API keys inside an organisation;
you can give it lower spend and rate limits of its own. A **spend cap** is the most an organisation may spend in a
calendar month on its usage tier; a **spend limit** is a lower ceiling you set yourself. The **Message Batches
API** runs requests asynchronously at half the price, within 24 hours. The **binding limit** is the one the
busiest minute uses the largest share of: the one that answers 429 first.

## What the documentation says (read 17 Dec 2026)

From [Rate limits](https://platform.claude.com/docs/en/api/rate-limits),
[Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing),
[Errors](https://platform.claude.com/docs/en/api/errors) and
[Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), copied with their date
into `data/traffic-profile.json`:

- ITPM counts `input_tokens` and `cache_creation_input_tokens`; **`cache_read_input_tokens` do not count**. OTPM
  counts the tokens generated; **`max_tokens` does not factor in**.
- The usage tiers are **Start, Build, Scale and Custom** (new organisations may start on a lower Evaluation tier).
  Haiku 5.5 on Build: 10,000 RPM, 5,000,000 ITPM, 1,000,000 OTPM. Monthly spend caps: $500, $1,000, $200,000.
- A workspace limit that is not set matches the organisation's; **the organisation's limits always apply**.
- At the **spend cap**, requests return **429** `rate_limit_error` with `error.details.error_code`
  `enforced_spend_limit_reached` and **no `retry-after`**; retrying, the SDK's own retries included, fails until
  the month ends or the tier is raised. A **spend limit you set** returns **400** `invalid_request_error`, its
  message starting `You have reached your specified API usage limits`, or `You have reached your specified
  workspace API usage limits` for a workspace.
- A **ramp limit** can return 429 (`ramp_limit_exceeded`) after a sharp rise in usage, even under the rate limits.
  Two scope notes: a Claude Code workspace limit can answer a 429 that carries `retry-after`; on APIs other than
  Messages (Managed Agents) the spend-cap 429 has no `error_code` and only its `message` differs, so do not match
  the message in code. SDK 2.22.0 has typed classes for both: `EnforcedSpendLimitReachedError` and
  `RampLimitExceededError`.
- When streaming, an error can arrive **after a 200**, as an `error` event; the SDK does not retry it.
- Batches: up to 100,000 requests or 256 MB, results in **any order** (match them by `custom_id`), result types
  `succeeded`, `errored`, `canceled`, `expired` (only `succeeded` is billed), results kept 29 days. **Not eligible
  for ZDR or HIPAA**: lab 1's table and the batch page agree.
- Caches are isolated **per workspace** on the Claude API: each workspace builds its own.

**What the live API shows:** the tiers are named, not numbered. And
at Verdanne's volume the tier was never the problem: the burst minute uses 0.15 % of Build's RPM. What bound was a
limit Verdanne set itself.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-04-capacity/starter       # 476 passed, 202 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-04-capacity/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

The 374 that pass are labs 1 to 3's tests (your starting point is lab 3's solution) and one "good day" test on
the data. Read the new shared data in `ccar-p/data/`:

- `traffic-profile.json`: the audit day, the night backlog, the tier limits, spend caps and batch limits (with
  their source and date), `pv-intake`'s own limits, the intake request shape **measured on the live API**, Hamid's
  sheet, and the week-5 literature batch.
- `batch-results.jsonl`: that batch's results file, as downloaded: out of order, one line twice, one cut short.

Then the stubs in `starter/verdanne/capacity.py`, `router.py` and `batches.py`, and the new helpers at the end of
`starter/tests/fakes.py` (the limit errors and a streamed answer, shaped as the docs show them).

## By the end you can

- **name** the limit that binds at the busiest minute, with its headroom, from a measured request shape;
- **route** each job to real time or to a batch from its data class and its deadline, and never batch PHI;
- **join** batch results by `custom_id` and resubmit only what a second try can fix;
- **stop** at a spend limit instead of retrying it, for the organisation or for one workspace only.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The limit that binds first

`shape_from(record) -> RequestShape` (`model`, `cached`, `cached_prefix_tokens`, `uncached_input_tokens`,
`expected_output_tokens`, `max_tokens`) refuses any missing, negative, boolean, infinite or non-numeric count with
`ValueError` `shape_invalid`. `burst_requests_per_minute(profile)` is reports / (window_hours × 60) ×
`burst_factor`, rounded up (`profile_invalid` when it cannot be computed).

`required_rates(profile, shape, workspaces=1, config=None, parallel_writes=None) -> Rates` (`rpm`, `itpm`, `otpm`, `cache_read_tpm`) at the burst
minute:

- a cached shape writes its prefix **once per workspace** (each workspace builds its own cache; this is the best
  case: it holds when each workspace's first request has started to answer before its others are sent, because "a
  cache entry only becomes available after the first response starts") and reads it for every other request: ITPM = requests × uncached + writes × prefix, and the reads go to
  `cache_read_tpm`, **not** to ITPM;
- `parallel_writes` sets how many requests write the prefix in the minute (default: `workspaces`; at most the
  number of requests; `parallel_writes_invalid` below 1 or for a non-integer). A cold burst of 15 parallel first
  requests writes 15 times: 15 × (2,251 + 110) = 35,415 ITPM, written tokens that ITPM does count;
- a shape that is not cached counts its whole prefix in every request;
- OTPM = requests × `expected_output_tokens`, **never** `max_tokens`.

`effective_limits(tier_limits, workspace_limits)` is, per limiter, the lower of the two; a workspace limit that is
absent is the organisation's; a value that is not a positive number is 0. `binding_limit(rates, limits) ->
Binding` (`limiter`, `utilisation`, `headroom`, `reasons`): utilisation = required / limit per limiter; the
binding limiter has the highest; headroom = 1 − its utilisation; reasons `binding:<limiter>`, plus
`limit_unknown:<limiter>` for a limit that is missing or zero (its utilisation is infinite: it binds).
`recommended_limits(rates)` = required / (1 − `Config.headroom_target`), rounded up.
`cache_hit_rate(requests_per_minute, workspaces=1)` = 1 − exp(−rate / workspaces × `Config.cache_ttl_minutes`):
the share of requests that arrive less than one cache lifetime after the previous one in their workspace.

**The trap:** Hamid's sheet. Counted that way, the burst needs 35,415 input tokens and 15,360 output tokens a
minute, and a higher tier looks like the answer. Counted as documented, it needs 3,901 and 1,500, and the limit
that answered 429 was the 10 requests a minute set on `pv-intake`. The 3,901 is the warm minute. The first minute
of a cold start, with every request in flight before the first answer, can write the prefix once per request: the
same 35,415 for a different reason. State which one your limits assume, and warm the cache (one request, wait for
its first token) before a planned burst.

### Step 2 — Real time or batch

`route(job) -> Route` (`job`, `surface`, `organization`, `batches`, `reasons`), with lab 1's `is_phi`:

| Job | Surface | Organisation | Reasons |
|---|---|---|---|
| PHI, or a data class that is not exactly `public` or `pseudonymised` after normalisation | `messages_api` | `verdanne-phi` | `phi_not_batchable` (and `deadline_unknown` if its deadline is unreadable) |
| deadline missing, not a number, negative, infinite | `messages_api` | `verdanne-general` | `deadline_unknown` |
| a batch job whose `requests` is present but not a positive integer | `message_batches` (one batch) | `verdanne-general` | `deadline_allows_batch`, `requests_unknown` |
| deadline < `Config.batch_min_deadline_hours` (24) | `messages_api` | `verdanne-general` | `deadline_needs_realtime` |
| otherwise | `message_batches` | `verdanne-general` | `deadline_allows_batch`, `batches` = requests / 100,000 rounded up |

`check_route(surface, organization)` checks a route written by hand with lab 1's `check_features`:
`message_batches` in `verdanne-phi` gives `feature_not_hipaa_eligible:message_batches`, the 400 of the night job.

**The trap:** "the backlog can wait until 08:00, so it can go to a batch". It is PHI: no deadline makes it
batchable. And 10 hours is less than the 24 a batch may take.

### Step 3 — The batch and its results

`screening_params(abstract)` is one literature screening request (Haiku 5.5, structured verdict `relevant`,
`reason`). `build_batch(job, items) -> list[dict]` takes `(custom_id, params)` pairs and returns
`{"custom_id", "params"}` requests, refusing with `ValueError` before anything is sent: a job `route` does not send
to `message_batches` (its first reason, e.g. `phi_not_batchable`), `batch_empty`, `batch_too_large` (over
`Config.batch_max_requests`), `custom_id_invalid:<id>` (not 1 to 64 ASCII letters, digits, `-` or `_`),
`custom_id_duplicate:<id>`, `params_invalid:<id>`, `max_tokens_invalid:<id>` (a batch needs `max_tokens` of at least 1), `batch_too_large:bytes` (over 256 MB), `param_not_batchable:<name>` (`stream`, `speed`, `fallbacks`; the batch page also lists `max_tokens: 0` and
async-tool results), and lab 2's
`prefill_not_supported`. The API itself would validate the params only when the whole batch ends.

`join_results(requests, results) -> Joined` (`succeeded`, `unusable`, `resubmit`, `reasons`, `notes`), `results` being the
JSONL text or a list of results:

| Result | Reason | Resubmitted |
|---|---|---|
| `succeeded` with a message | `succeeded` | never, even when the file repeats it or a failure follows |
| `errored` with `invalid_request_error` | `fix_request` | no: the same request fails again |
| `errored`, any other error | `resubmit:errored` | yes |
| `expired` | `resubmit:expired` | yes |
| `canceled` | `canceled` | no: a person canceled it |
| no line, a line cut short, `succeeded` without a message, a type nobody knows | `resubmit:missing`, `resubmit:unknown` | yes |
| `succeeded` but cut (`stop_reason` `max_tokens`), refused, or with no text block | `unusable:max_tokens`, `unusable:refusal`, `unusable:no_answer` (in `Joined.unusable`) | no: billed, and the same request would be cut or refused again; a person decides |
| a `custom_id` that was never sent | `unexpected_result` | - |

`notes` lists `duplicate_result:<custom_id>` and `unparsable_line:<n>`. `resubmit` holds the original requests in
the order they were sent. `verdict(message)` reads a screening answer (or `None`).

**The trap:** zipping results with requests by position. The week-5 file has 13 lines for 12 requests, in another
order: by position, `lit-w05-001` gets `lit-w05-006`'s verdict.

### Step 4 — Errors that stop, errors that retry

`classify_error(error) -> ErrorAction` (`action`, `scope`, `reason`):

| Error | Action | Scope | Reason |
|---|---|---|---|
| 429 with `error_code` `enforced_spend_limit_reached` | `halt` | `organization` | `spend_limit_halt` |
| 400 whose message **starts with** `You have reached your specified API usage limits` | `halt` | `organization` | `spend_limit_halt` |
| 400 whose message starts with `You have reached your specified workspace API usage limits` | `halt` | `workspace` | `workspace_limit_halt` |
| 429 with `ramp_limit_exceeded` | `retry` | `request` | `ramp_limit_retry` |
| any other 429 | `retry` | `request` | `rate_limit_retry` |
| an error event after a 200 (`APIStatusError` with status 200), or `httpx2.TransportError` | `retry` | `request` | `stream_error_retry` |
| a timeout or a connection error (`anthropic.APIConnectionError`, `APITimeoutError`): the SDK's retries are off, so ours | `retry` | `request` | `connection_error_retry` |
| 500 and above | `retry` | `request` | `server_error_retry` |
| any other 4xx | `fail` | `request` | `request_invalid` |
| anything else | `fail` | `request` | `unknown_error` |

`Traffic(clients, organization_of=None, config=None, sleep=time.sleep).send(workspace, request)` streams the
request with that workspace's client and returns the final message. It turns the SDK's retries off
(`with_options(max_retries=0)`): its own policy decides. Before each attempt it raises `Halted` (`scope`, `reason`,
`name`) if the organisation or the workspace is halted; a `halt` marks it and raises `Halted`; a `retry` waits the
`retry-after` header (at most `Config.retry_max_seconds`), or `Config.retry_base_seconds` × 2^(attempt − 1), and
tries again up to `Config.max_retries` times; a `fail` raises. An unknown workspace raises `ValueError`
`unknown_workspace` and sends nothing. Every error goes to `Traffic.events`.

**The trap:** "a 429 is a rate limit, retry it". The spend cap is a 429 too: it does not clear for days, it has
no `retry-after`, and the SDK alone would already send it three times. Read the error code; halt; tell a person.

### Step 5 — ADR-004

Copy `starter/adr/ADR-004-capacity.md` and fill it in: the burst-minute demand, the binding limit and its lever,
the route per job, the batch result handling, the action and owner per limit error, and the workspace layout.
Score it against [`rubric.md`](rubric.md), then compare with `solution/adr/`.

### What the tests expect

| Shape | RPM | ITPM | OTPM | Cache reads | Against `pv-intake` (10 / 12,000 / 6,000) |
|---|---|---|---|---|---|
| `ae-intake` (cached) | 15 | 3,901 | 1,500 | 31,514 | `binding:rpm`, 150 %, 32.5 %, 25.0 %; headroom −50.0 % |
| `ae-intake-uncached` | 15 | 35,415 | 1,500 | 0 | `binding:itpm`, 295 % |
| `ae-intake`, 3 workspaces | 15 | 8,403 | 1,500 | 27,012 | |

Limits to set for 30 % headroom: 22 RPM, 5,573 ITPM, 2,143 OTPM. Night backlog (0.357 requests a minute):
cache hit rate 83.2 % in one workspace, 44.9 % in three.

| Batch `lit-w05` | Custom ids |
|---|---|
| `succeeded` | 001, 002, 004, 006, 009, 010 |
| resubmitted | 003 (`errored`), 005 and 008 (`expired`), 011 (no line), 012 (cut short) |
| `fix_request` | 007 |
| `unexpected_result` | `lit-w04-019` |

### Check

```bash
uv run pytest labs/lab-04-capacity/starter                 # 678 passed
uv run pytest -m live labs/lab-04-capacity/starter         # live: needs ANTHROPIC_API_KEY, about $0.001 (labs 1 to 4), 1 to 5 minutes
cd labs/lab-04-capacity/starter
uv run python -m verdanne capacity                         # binding limit, routes, the week-5 join, offline
uv run python -m verdanne batch                            # live: needs ANTHROPIC_API_KEY, about $0.0001, 1 to 5 minutes
```

```powershell
uv run pytest labs/lab-04-capacity/starter; uv run pytest -m live labs/lab-04-capacity/starter
cd labs\lab-04-capacity\starter; uv run python -m verdanne capacity; uv run python -m verdanne batch
```

On the live API (17 Dec 2026, Haiku 5.5, SDK 2.22.0):

- **The request shape.** Lab 2's intake request on five reports: a 2,251-token prefix written once and then read,
  84 to 130 uncached input tokens, 54 to 169 output tokens at medium effort. That is where 110 and 100 come from.
- **The headers tell you the limits.** Every response carries `anthropic-ratelimit-requests-limit`,
  `-input-tokens-limit` and `-output-tokens-limit`: for the labs' own organisation, 13,000, 10,000,000 and
  2,000,000, the Scale row of the page. After the call that wrote the cache, `input-tokens-remaining` was
  9,999,000; after the call that read it, 10,000,000 (the header is rounded to the thousand).
- **The batch.** Two screening requests with structured output ended in 135 seconds, both `succeeded`, for
  $0.00008 at half price. Haiku flagged both abstracts as relevant; the second only reports a rate for the drug
  class. The screening flags, a person decides.

Not verified live: a spend cap, a spend limit or a ramp limit (the error shapes in `fakes.py` are copied from the
documentation), an error event in a stream, and the 400 of a batch in a HIPAA-ready organisation (the labs have no
such organisation).

## Going further

- **Priority Tier** was a capacity commitment (tokens per minute for a model, 1 to 12 months) with its own
  `anthropic-priority-*` headers ([Service tiers](https://platform.claude.com/docs/en/api/service-tiers)). It is
  legacy: no longer sold, and not offered for Haiku 5.5, Sonnet 5.5 or Opus 5.5. If intake needed guaranteed
  capacity, what would Verdanne ask its account team for, and what would workspace limits and a retry policy do
  meanwhile?
- **The Rate Limits API** reads the organisation's and the workspaces' limits and sets workspace limits in code
  ([Rate Limits API](https://platform.claude.com/docs/en/manage-claude/rate-limits-api)). Could Hamid's limits be
  a reviewed file, deployed like code?
- **The 1-hour cache** costs 2 times the input price to write, against 1.25 for 5 minutes. At the night rate,
  what does it do to the hit rate of `cache_hit_rate`, and is it worth it for 300 reports?
- **On your own project:** which limit would answer 429 first at your busiest minute, and who would be told if
  your organisation reached its spend cap tonight?

## What the exam asks about this

Rate limits per model (RPM, ITPM, OTPM), what each counts (cache reads outside ITPM, generated tokens not
`max_tokens`), workspace limits under organisation limits, and sizing on the peak; spend caps and spend limits,
and why a spend cap is not retried; the Message Batches API: 50 % price, 24-hour window, results by `custom_id`
in any order, result types, eligibility (not for HIPAA or ZDR); errors that arrive after a 200 in a stream;
cache isolation per workspace. The revision sheet of **D3** in the training by domain covers the facts.

Docs: [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) ·
[Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing) ·
[Errors](https://platform.claude.com/docs/en/api/errors) ·
[Streaming](https://platform.claude.com/docs/en/build-with-claude/streaming#error-events) ·
[Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) ·
[Workspaces](https://platform.claude.com/docs/en/manage-claude/workspaces) ·
[API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#feature-eligibility)
(all read 17 Dec 2026)
