# Lab 1 — Reliability: survive a bad day

**Exam domain:** D2 Production Integration, Reliability, and Knowledge Grounding (20 %) —
*Reliability Engineering for Claude Services*.
**Time:** about 2 h. **API cost:** under $0.10 (the self-check tests are offline).

## The situation

The support agent in `starter/` answers tickets well on a good day. Last night the API had a
rough hour and the on-call engineer found this in the logs:

- one ticket made **15 HTTP calls** for a request that could never succeed (a `400`);
- during an overload the agent **hammered the API** for an hour instead of backing off;
- a customer received a reply that **stopped mid-sentence**;
- a ticket the model declined was **retried five times**, at full price, with the same result;
- after the monthly spend limit was hit, every ticket **kept calling the API** until morning.

Your job: make every way a call can end lead to the right handling.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv sync                                              # no uv? see the pip line in the ccdv-p README (Setup)
uv run pytest labs/lab-01-reliability/starter        # 1 passed, 17 failed: your to-do list
```

Read `starter/fernbrook/agent.py` (about 100 lines) and `starter/tests/test_lab01.py`. The
tests use a fake API, but the **real SDK client** runs against it: when a test counts HTTP
calls, it counts what your code would really cost.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — One retry policy, and it is the SDK's

The SDK already retries `429`, `5xx`, `529` and timeouts, with exponential backoff, jitter and
the `retry-after` header. `_call_model` wraps it in its own loop: retries multiply (5 × 3 = 15
calls), and a `400` is retried although it will fail the same way every time.

- Remove the hand-written loop. Set `max_retries` and `timeout_s` from `Config` with
  `client.with_options(...)`.
- Catch the SDK's typed exceptions, **most specific first**, and map them to a `Result`:
  `failed / client_error` for a 4xx, `deferred / rate_limited` for a 429.
- Watch the class hierarchy: `EnforcedSpendLimitReachedError` is a `RateLimitError`, and
  `OverloadedError` (529) is an `InternalServerError`.

### Step 2 — Fall back to another model when the service is unavailable

When the primary model is overloaded (`529`), returns a `5xx` or times out, try the fallback
model (`Config.fallback_model`) before giving up with `deferred / unavailable`.

Do **not** fall back on a `429`: a rate limit is *backpressure* (the server telling you to send
less, not that it is broken), and the answer is to slow down.
A spend limit (`enforced_spend_limit_reached`) is different again: nothing will succeed until
someone raises it, so `halted / spend_limit` for this ticket **and every later one**, without
calling the API.

### Step 3 — Read the stop reason before trusting the content

An HTTP 200 is not a success. Branch on `response.stop_reason`:

| `stop_reason` | What it means | Handling |
|---|---|---|
| `end_turn` | finished | send the reply |
| `tool_use` | wants a tool | run it, call again — at most `max_turns` calls per ticket |
| `max_tokens` | cut off | **never send it**; regenerate once with `retry_max_tokens`, else escalate |
| `refusal` | declined by a safety classifier | **do not retry**; escalate with `stop_details.category` |
| `model_context_window_exceeded` | context full | escalate |

### Step 4 — Stop hammering an API that is down

Add a circuit breaker: after `breaker_threshold` consecutive unavailable tickets, the circuit
**opens** and tickets are deferred (`circuit_open`) without any call. Only outages count, and
only consecutive ones: a success resets the count, and a `429` is backpressure, not an outage,
so it never feeds the breaker. After
`breaker_cooldown_s`, one probe goes through: success closes the circuit, failure reopens it.
The tests pass a fake clock to `SupportAgent(clock=...)`.

### The reasons the tests assert

Each ending is a `Result(status, reason)`. Use these exact strings:

| `status` / `reason` | When |
|---|---|
| `replied` | `end_turn` (or `stop_sequence`): the reply was sent |
| `escalated` / `truncated` | `max_tokens` twice: the reply is cut off even with `retry_max_tokens` |
| `escalated` / `turn_limit` | the tool loop used all `max_turns` calls without an `end_turn` (a model that keeps asking for tools ends here) |
| `escalated` / `context_window` | `model_context_window_exceeded` |
| `escalated` / `refusal:<category>` | `refusal`; `<category>` comes from `stop_details.category` (`refusal:unspecified` if absent) |
| `deferred` / `rate_limited` | a `429` that survived the SDK's retries |
| `deferred` / `unavailable` | both models failed with 5xx, 529, timeout or network error |
| `deferred` / `circuit_open` | the breaker is open: no call was made |
| `failed` / `client_error` | any other 4xx: our request is wrong |
| `halted` / `spend_limit` | monthly spend limit: this ticket and every later one |

The tests also check these details:

- The fallback call has the same SDK retry budget as the primary: with `max_retries=1` and both models down,
  the models called are primary, primary, fallback, fallback; with `max_retries=2` and only the primary down,
  primary three times, then the fallback once (`result.model` is then the fallback).
- A `429` never calls the fallback model, and a spend limit makes no call at all for the tickets after the
  first.
- No mail reaches the customer unless the ticket is `replied`: then exactly one mail, to the ticket's `from`,
  whose body is the model's text. A truncated reply is never sent, not even in part. A `400` and a ticket with
  both models down leave the outbox empty.
- A truncated reply is regenerated once: the first request uses `Config.max_tokens`, the second
  `retry_max_tokens`; two truncations make exactly 2 calls. A tool loop that never ends makes exactly
  `max_turns` calls.
- The breaker counts tickets that ended `deferred / unavailable` (after the SDK retries and the fallback). The
  ticket that reaches the threshold still answers `unavailable`; the next one answers `circuit_open` with no
  call. After the cooldown one ticket goes through; if it succeeds, the next ticket goes through too; if it
  fails, the following ticket is `circuit_open` again with no call.

Four words used above. **Effort** (`output_config={"effort": ...}`) is how much work the model
puts into an answer: lower is cheaper and faster. **Adaptive thinking** means the model decides
by itself whether and how long to think before answering, and those thinking tokens count
against `max_tokens`. **Backpressure** is a signal from the server to slow down (a `429`), as
opposed to an outage. A **circuit breaker** stops calls to a service that keeps failing.

### Check

```bash
uv run pytest labs/lab-01-reliability/starter                 # 18 passed
uv run pytest -m live labs/lab-01-reliability/starter         # live: needs ANTHROPIC_API_KEY, about 2 cents
uv run python -m fernbrook T-1001 T-1002                      # live: needs ANTHROPIC_API_KEY, about 2 cents; from starter/
```

Then compare with `solution/`. Its `agent.py` opens with a table of every outcome and its
handling: write yours before you read it.

## Going further

- Real truncation: run the agent with `Config(max_tokens=60)`. With adaptive thinking, thinking
  tokens count against `max_tokens` too.
- The SDK retries a spend-limit `429` like any other `429` before your code sees it. What would
  it take to avoid those calls?
- On Claude Opus 5.5 and Sonnet 5.5, the server-side `fallbacks` parameter (beta header
  `server-side-fallback-2026-07-01`) re-runs a refused request on another model inside the same call, but only on a
  target the model permits (`allowed_fallback_models` in the Models API: `claude-sonnet-5` for Sonnet 5.5,
  `claude-opus-5` and `claude-opus-4-8` for Opus 5.5); Haiku 5.5 does not support it (400). When is that the right answer to a
  refusal, and when is a human the right answer?

## What the exam asks about this

Classifying failures before handling them: rate limits vs. overload vs. length stops vs.
refusals vs. context-window stops; why a single undifferentiated retry path raises cost; when a
fallback helps and when it only moves the failure; graceful degradation and circuit breakers.
