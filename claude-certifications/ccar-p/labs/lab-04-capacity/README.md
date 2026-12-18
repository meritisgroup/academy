# Lab 4 — Capacity: size for the limit that binds first, and let what can wait go to a batch

**Exam domain:** D3 Integration (21 %).
**Time:** about 3 h 30, the ADR included. **API cost:** the self-check is offline and free; the
optional live check, a 2-request Message Batch on Haiku 5.5, cost $0.00008 at the batch price and ended in about
2 minutes (measured 17 Dec 2026; count 1 to 5 minutes, up to 24 hours on a busy day).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 3, at the cost their
READMEs give; add `-k lab04` to run this lab's alone.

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

Hamid: "My sheet says the average minute needs 11,805 input tokens, and the peak is three times the average: 35,000.
Do we ask for a higher tier?"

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
uv run pytest labs/lab-04-capacity/starter       # 202 failed, 476 passed, 4 deselected: your to-do list
```

(Run from `ccar-p`, the folder the `cd` takes you to: every `labs/...` path on this page is relative to it. The 4
deselected tests are the live ones, which only run with `-m live`.)

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-04-capacity/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root (the folder that
holds `claude-certifications`), then `cd` to `ccar-p` as above.

The 476 that pass are labs 1 to 3's 469 tests (your starting point is lab 3's solution) and 7 of lab 4's 209: the
"good day" test on the data, the test of the 256 MB constant, and the five cases of `verdict`, which is already
written. The 202 that fail are all lab 4's (including the two `submit_and_join` tests: `submit_and_join` is given, but
it calls `build_batch` and `join_results`). Read the new shared data in `ccar-p/data/`:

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

Work in `starter/`. Run the tests after each step. Every refusal named below is a `ValueError` whose message
contains the code (the tests match the code as text).

### Step 1 — The limit that binds first

`shape_from(record) -> RequestShape` (`model`, `cached`, `cached_prefix_tokens`, `uncached_input_tokens`,
`expected_output_tokens`, `max_tokens`) refuses any missing, negative, boolean, infinite or non-numeric count with
`ValueError` `shape_invalid`; so is a `model` that is not a string or a `cached` that is not a real boolean (`"yes"`).
`burst_requests_per_minute(profile)` is reports / (window_hours × 60) ×
`burst_factor` (1 when absent), rounded up: 70 reports in one hour is 2 a minute. `profile_invalid` when it cannot be
computed: `reports` missing or `None`, `window_hours` zero or not a number, `burst_factor` below 1, or numbers so
large that the rate overflows (a `ValueError`, never an `OverflowError`).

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

The tests also check:

- `required_rates` refuses a `workspaces` that is not an integer of at least 1 (`workspaces_invalid`: 0, −1,
  `True`, 1.5, `"1"`, `None`) and a `parallel_writes` below 1 or not an integer (`parallel_writes_invalid`,
  `True` included); `parallel_writes` above the number of requests counts as the number of requests.
- `cache_hit_rate` has one code for both its arguments, `rate_invalid`: a rate that is negative, `None`, a
  string, a boolean, NaN or infinite, and also a bad workspace count.
- `recommended_limits` refuses a `Config.headroom_target` that is not a number from 0 up to, but not
  including, 1 (`headroom_invalid`: 1.0, 1.5, −0.1, NaN, infinity, `"0.3"`, `None`) and returns whole
  numbers, rounded up.
- A limit key that is **present** counts as set even when its value is `None`, a string, a boolean, negative
  or NaN: `effective_limits` makes it 0 (only an absent key falls back to the organisation's). In
  `binding_limit`, a limit that is missing or zero (the `limits` may be empty, or `None`) binds at once: its
  entry of `utilisation` (a dict keyed `rpm`, `itpm`, `otpm`) is infinite, `headroom` `-inf`, a
  `limit_unknown:<limiter>` reason.

**The trap:** Hamid's sheet (`hamid_sheet` in the data: the **average** minute, 5 requests, 11,805 input and 5,120
output tokens). Counted that way, three times the average, the burst needs 35,415 input tokens and 15,360 output tokens a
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
| a batch job whose `requests` is present but not a positive integer | `message_batches` | `verdanne-general` | `deadline_allows_batch`, `requests_unknown` |
| deadline < `Config.batch_min_deadline_hours` (24) | `messages_api` | `verdanne-general` | `deadline_needs_realtime` |
| otherwise | `message_batches` | `verdanne-general` | `deadline_allows_batch`, `batches` = requests / 100,000 rounded up |

`check_route(surface, organization)` checks a route written by hand with lab 1's `check_features`:
`message_batches` in `verdanne-phi` gives `feature_not_hipaa_eligible:message_batches`, the 400 of the night job.

The tests also check:

- `check_route` returns a list of reasons: `[]` when the route may run (`message_batches` in
  `verdanne-general`, `messages_api` anywhere) and `["unknown_organization"]` for an organisation nobody
  declared.
- A job that is not a dict (`None`, a string, a list) and a data class that is not a string, is empty, or is
  anything but `public` or `pseudonymised` (`"protected"`, `"public health"`) is PHI. Case and surrounding
  spaces do not matter (`"PHI"`, `" phi "`).
- A deadline of 0 is a real deadline (`deadline_needs_realtime`); exactly 24 hours may be batched, 23.5 may
  not. A string (`"168"`), a boolean, NaN, infinity, a list, `None`, a negative number, or a number so large
  it overflows (`10 ** 400`) is `deadline_unknown`, never an exception. Reasons are exactly the lists in the
  table, in that order (`["deadline_allows_batch"]` alone for a good batch job).
- A `requests` key that is present as `None`, `True`, `"250000"`, 2.5, 0, a negative number or NaN counts as
  present: `requests_unknown`, still `message_batches`. `batches` is 3 for 250,000 requests and 1 for exactly
  100,000.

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

The tests also check, for `screening_params`: `output_config.format.type` is `json_schema` and the last message has
the role `user`. For `build_batch`:

- `custom_id_invalid` also covers an empty id, 65 characters, `None` or a number, a trailing newline, and look-alike
  Unicode letters or hyphens (`ｌｉｔ`, `lit‐w05`): ASCII only, the whole string.
- `params_invalid:<id>` is any `params` that is not a dict (`None`, a string, a list, a number); `max_tokens_invalid:<id>`
  is a `max_tokens` that is missing, 0, negative, boolean, a string or a float.
- Exactly `Config.batch_max_requests` requests is accepted; one more is `batch_too_large`. The byte limit is the module
  constant `BATCH_MAX_BYTES` (256 × 1024 × 1024): the test lowers it, so read it when `build_batch` runs.
- `submit_and_join` is given: it posts the batch, polls until `ended`, and joins; past its timeout it raises
  `TimeoutError` naming the batch id, without fetching results.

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

The tests also check, for `join_results`:

- A results line is `{"custom_id", "result": {"type", ...}}`. `succeeded` carries `result.message`;
  `Joined.succeeded` and `Joined.unusable` map each `custom_id` to that `message` object itself (`joined.succeeded[id]["id"]`).
  `errored` carries `result.error`, whose own `error.type` decides: `result.error.error.type` is `invalid_request_error`
  for `fix_request`, anything else (`overloaded_error`) for `resubmit:errored`.
- A `stop_reason` that is absent or `end_turn` is a normal success. `Joined.reasons` has one entry per request sent,
  plus one per unexpected `custom_id`.
- A repeated line adds one `duplicate_result:<id>` note. Whichever order the two lines come in, a success stands
  (`expired` then `succeeded` is `succeeded`).
- `unparsable_line:<n>` numbers the lines from 1 (the cut line of the week-5 file is 13), and
  also covers a parsed line that has no string `custom_id`: it is noted, never filed under `None`, and the request it
  could have answered is `resubmit:missing`.
- Any result that is not a dict, has no type or a type nobody knows, or a `succeeded` whose `message` is missing or
  not an object, is a `resubmit:` reason; an `errored` with no error object too.
- `requests_invalid`: `requests` that is not a list, an item that is not a dict or has no string `custom_id`, or two
  requests with the same `custom_id` (all `ValueError`, the last one with the code `requests_invalid`).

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

Which transport error is which: `httpx2` is the HTTP library the SDK client in this lab runs on (the tests plug its
`MockTransport` under the real client). An `httpx2` error raised **inside the transport**, while the request is being
sent (`ReadTimeout`, `ConnectError`, `RemoteProtocolError`), reaches `classify_error` already wrapped by the SDK as
`anthropic.APIConnectionError` or `APITimeoutError`: `connection_error_retry`. Only a **raw** `httpx2.TransportError`
(for example `ReadError`, the connection dropped while the stream is read) is `stream_error_retry`. Test the SDK
types first, so a `ConnectError` never lands on the second row.

The tests also check, for `classify_error`:

- It never raises: `None`, a plain `ValueError`, the string `"429"` and a `RuntimeError` whose text says
  `enforced_spend_limit_reached` are all `fail` / `request` / `unknown_error`.
- The 400 messages are matched at their start and case-sensitively: a lowercase copy, the same words after another
  prefix (`Invalid request: You have reached ...`) and a truncated `You have reached your specified` are `fail`,
  `request_invalid`. The spend codes decide only on their own status: a 429 carrying the workspace words but no
  spend code is `rate_limit_retry`; a 400 carrying `enforced_spend_limit_reached` is `request_invalid`; an unknown
  429 code is `rate_limit_retry`.
- Status ranges: 500 to 599 (529 and a plain 500 included) retry, every other 4xx (401, 403, 404, 413, 422, 499)
  is `request_invalid`.

`Traffic(clients, organization_of=None, config=None, sleep=time.sleep).send(workspace, request)` streams the
request with that workspace's client and returns the final message. It turns the SDK's retries off
(`with_options(max_retries=0)`): its own policy decides. Before each attempt it raises `Halted` (`scope`, `reason`,
`name`) if the organisation or the workspace is halted; a `halt` marks it and raises `Halted`; a `retry` waits the
`retry-after` header (at most `Config.retry_max_seconds`), or `Config.retry_base_seconds` × 2^(attempt − 1), and
tries again up to `Config.max_retries` times; a `fail` raises. An unknown workspace raises `ValueError`
`unknown_workspace` and sends nothing. Every error goes to `Traffic.events`.

The tests also check, for `Traffic`:

- `events` records one entry per error: only `events[0]["reason"]` is read, the other keys (`workspace`,
  `attempt`, `action`, `scope`) are yours to choose. `halted_organizations` and `halted_workspaces` are
  mappings (a name to the reason, in the solution); the tests only require both to be `{}` after a plain 400.
  A `Halted`'s message includes its reason.
- A `halt` costs exactly one call and no wait; the next `send` to any workspace of that organisation raises
  `Halted` without a call, another organisation keeps running, and a workspace halt stops only that
  workspace. `Halted.name` is the organisation (`verdanne-phi`) or the workspace (`lit-screening`).
- The request goes out with `stream=True`; a retried request is the same request, not a continuation. After
  `Config.max_retries` retries (so `1 + max_retries` calls) the last error is raised as it came
  (`anthropic.RateLimitError`, `APIStatusError`, `APIConnectionError`).
- The wait is `retry-after` in seconds, at most `Config.retry_max_seconds`. A header that is not a usable
  number (`nan`, `inf`, negative, `soon`, empty) or absent falls back to `retry_base_seconds` × 2^(attempt −
  1) (0.5 then 1.0).
- `unknown_workspace` also covers a name in the wrong case, `None`, a workspace that has no client, and a
  client whose workspace is in no organisation.

**The trap:** "a 429 is a rate limit, retry it". The spend cap is a 429 too: it does not clear for days, it has
no `retry-after`, and the SDK alone would already send it three times. Read the error code; halt; tell a person.

### Step 5 — ADR-004

Fill in `starter/adr/ADR-004-capacity.md` in place (it sits beside lab 3's ADR-001 to ADR-003; the solution's is
`solution/adr/ADR-004-capacity.md`, which you open only after scoring): the burst-minute demand, the binding limit and its lever,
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
uv run pytest labs/lab-04-capacity/starter                 # 678 passed, 4 deselected
uv run pytest -m live labs/lab-04-capacity/starter         # live: needs ANTHROPIC_API_KEY, 4 tests, about $0.001, 1 to 5 minutes
cd labs/lab-04-capacity/starter
uv run python -m verdanne capacity                         # binding limit, routes, the week-5 join, offline
uv run python -m verdanne batch                            # live: needs ANTHROPIC_API_KEY, about $0.0001, 1 to 5 minutes
```

```powershell
uv run pytest labs/lab-04-capacity/starter; uv run pytest -m live labs/lab-04-capacity/starter
cd labs\lab-04-capacity\starter; uv run python -m verdanne capacity; uv run python -m verdanne batch
```

The `-m live` run on the lab path is not only the batch: it also runs the live tests of labs 1 to 3 (one each, about
$0.0012 by their own headers) beside lab 4's, so it is 4 tests, about $0.0013 (round: $0.001) in all; the batch is most of the
time (4 passed in 135 s when measured).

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
