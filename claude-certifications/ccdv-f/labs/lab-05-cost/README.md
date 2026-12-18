# Lab 5 — Pay for what each call needs

**Exam domains:** D5 Model Selection and Optimization (12 %) — model choice from measurements, prompt caching, cost
from the usage fields; D2 Applications and Integration (20 %) — the Batches API, streaming and its mid-stream errors.
**Time:** about 3 h. **API cost:** about 1 cent for the live check (the self-check tests are offline and
free); every optional live command below together, about 5 cents.

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 4, at the cost their
READMEs give; add `-k lab05` to run this lab's alone.

## The situation

Monday 22 March. Odile, Larkspur's co-owner, opens the first bill: **$61** for the February pilot, about 6,100
policy answers in the chat. Hugo's dashboard said **$6.50**. In February, Hugo had read that prompt caching makes a
long prompt cheap, so his `build_cached_request` (in `starter/larkspur/prompting.py`) sends lab 2's v2 prompt with
two changes. Measured on the live API (Sonnet 5.5, 17 Dec 2026):

- It starts the system prompt with **`Today is Monday 22 March, 09:14:07.`** and turns on **automatic caching**
  (`cache_control` at the top level of the request), which puts the breakpoint on the last block: the question.
  Every call **writes** about 3,550 tokens to the cache and **reads 0**. A write costs 1.25 times the input price:
  **$0.0099 per answer**.
- His dashboard adds up `input_tokens` and `output_tokens`. With the breakpoint on the last block, `input_tokens` is
  **4**: the 3,549 other tokens are in `cache_creation_input_tokens`, which nobody counted. Dashboard: **$0.0011 per
  answer**, nine times too low.
- The nightly triage of the inbox (lab 3) makes **one live call per e-mail, at full price**: $0.072 for 30 e-mails on
  Sonnet 5.5, although nobody reads the queues before 8 o'clock.
- In the chat, a short answer appears **whole after 1.3 to 1.6 seconds**; a long one (1,100 tokens, a guide to
  winter care of e-bike batteries) after **9.3 seconds**, with nothing on screen until then.
- Everything runs on Sonnet 5.5. Nobody has tried Haiku 5.5, which costs a twentieth of the price per token.

Odile's question: "What will a month cost, and what do we actually need to pay for?"

## Before you start

```bash
cd claude-certifications/ccdv-f              # from the root of the cloned repository
uv run pytest labs/lab-05-cost/starter      # 280 passed, 62 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv run pytest labs\lab-05-cost\starter
```

The tests that pass already are labs 1 to 4's and one "good day" test. Read `starter/larkspur/cost.py` (the stubs),
`config.py` (the prices: `PRICES` now has a `cache_read` price per model, with `CACHE_WRITE_5M`, `CACHE_WRITE_1H` and
`BATCH_DISCOUNT`), Hugo's `build_cached_request` in `prompting.py`, `nightly.py` and `starter/tests/test_lab05.py`.
The recorded model comparison is `ccdv-f/data/model-results.json` (`data.model_results()`): lab 2's golden set and
lab 3's inbox, run on both models on 17 Dec 2026.

**Prompt caching** stores the processed start of a prompt (the *prefix*) for 5 minutes, or 1 hour; the next request
whose bytes are identical up to the same point reads it instead of paying for it again. The end of the cached prefix
is a **breakpoint**: a `cache_control` on a content block. The prefix runs in the order `tools`, `system`, `messages`:
one byte that differs before the breakpoint, and nothing is read. The minimum cacheable prefix is 512 tokens on
Sonnet 5.5 and Haiku 5.5; shorter, nothing is cached and nothing says so. The **Batches API** runs many requests
asynchronously at half price; each request carries a **`custom_id`** that identifies its result. **Streaming** sends
the reply as server-sent events, one text *delta* (a piece of text) at a time.

## By the end you can

- **compute** the cost of a call from every usage field, and forecast a month from measured calls;
- **choose** the cheapest model that passes every slice of a task's test set;
- **cache** a stable prefix, and prove it with `cache_read_input_tokens`;
- **send** the work nobody waits for as a batch and match its results by `custom_id`, and **stream** the replies
  someone waits for, without showing a failed stream as an answer.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Count every input field

`cost_of(usage, model, batch=False)` in `cost.py`, where `usage` is the SDK's `response.usage` or a dict with the
same field names:

| field | price (USD per million tokens) |
|---|---|
| `input_tokens` (what follows the last breakpoint, not the whole prompt) | `PRICES[model]["input"]` |
| `cache_creation_input_tokens` | input price × 1.25 (`CACHE_WRITE_5M`) |
| the same, split in `usage.cache_creation`: `ephemeral_5m_input_tokens`, `ephemeral_1h_input_tokens` | × 1.25 and × 2 (`CACHE_WRITE_1H`): use the split when it is there |
| `cache_read_input_tokens` | `PRICES[model]["cache_read"]`: 0.05 × input on Sonnet 5.5 and Opus 5.5, 0.1 × on Haiku 5.5 |
| `output_tokens` (thinking included) | `PRICES[model]["output"]` |
| `batch=True` | everything × 0.5 (`BATCH_DISCOUNT`): the multipliers stack |

A field that is absent or `None` counts 0. A model with no price raises `ValueError`: lab 1's `cost_usd` returned 0,
which is how a bill grows unseen. The model name is matched exactly: `claude-sonnet-5`, `Claude-Sonnet-5-5`, a name
with a trailing space and `""` all raise. The tests price all three models in `config.py` (Sonnet 5.5, Haiku 5.5 and
Opus 5.5), one field at a time. If the 5m/1h split adds up to **less** than `cache_creation_input_tokens` (an all-zero
split, say), the missing part is still a write: price the whole total, never less. A 1-hour write in a batch is half
of twice the input price. `monthly_forecast(costs, per_day, days=30)` is the mean of the measured costs ×
calls per day × days; no measured cost raises `ValueError`.

Then make every cost the package reports go through `cost_of(response.usage, response.model)`: `DeskAssistant`
(`_call`), `PolicyModel`, `Triager.read` (with `batch=batch`) and `BookingAssistant.book`, and the streamed reply of step 5, whose cost must include the cache read too. They still use
lab 1's `cost_usd`, which `config.py` keeps for the starter only.

**The trap:** `input_tokens` is the uncached remainder only. The whole prompt is `input_tokens +
cache_creation_input_tokens + cache_read_input_tokens`. The step 1 tests are then green (the totals depend on the version of this lab: watch the failures fall).

### Step 2 — The cheapest model that passes

`choose_model(results, threshold) -> {task: model or None}`, where `results` is `data.model_results()["tasks"]`:
`{task: {model: {"slices": {slice: [passed, total]}, "cases": n, "cost_usd": x}}}`. Per task, the model with the
lowest **measured cost per case** whose score on **every** slice is at least `threshold` (`Config.pass_threshold`,
0.8, declared in `config.py` and unused so far). The slices to pass are all the slices measured for that task: a
slice missing from a model's run, or with no case, does not pass. No model passes: `None`, and a person reads the
failures. A task with **no slice at all** passes nothing either ("every slice passes" is true of no slice, and would
pick the cheapest model on no evidence), and `passed > total` or a negative count is a `ValueError`: a wrong number is
not a pass. A score exactly at the threshold passes; a threshold of 0 still needs a slice with cases. A run
with no case is never the cheapest, and a tie goes to the smaller model name.

**The trap:** an average hides a slice. Haiku's 14 out of 16 on the golden set is 88 %; its `answerable` slice is
8/10. And a cheaper model per token is not always cheaper per answer: compare what the runs cost.

### Step 3 — Stable bytes first

Rewrite `build_cached_request(question, now)`:

- `system` is lab 2's `SYSTEM_V2`, byte for byte: no date, no time;
- the user turn is a list of text blocks: the `<documents>` of v2 (every policy) with
  `"cache_control": {"type": "ephemeral"}`, then `<today>Monday 22 March 2027</today>` and the `<question>`, last
  (two blocks is the natural shape; the tests read the first and the last);
- one breakpoint, no top-level `cache_control`.

The tests also check: the breakpoint is exactly `{"type": "ephemeral"}` (5 minutes, no `ttl`), on the **first** block of
the user turn, which holds every policy and no `<question>`; the last block is
`<today>Monday 22 March 2027</today>`, a blank line, then `<question>`, the question and `</question>` on their own
lines, and it ends the turn: the weekday and date only, no time of day. Apart from the `<today>` line and line breaks,
the text of the request is what lab 2's v2 sends for the same question.

The cached prefix (the system prompt and the policies: about 3,500 tokens; `count_tokens` on Sonnet 5.5 says 3,511
for the whole request, and the first call's cache write says 3,507: the difference is the few tokens after the breakpoint) is then the same
on every day and for every question. The tests compare the bytes of two requests up to the breakpoint.

**The trap:** two things defeat Hugo's cache, and either is enough. A timestamp ahead of the breakpoint changes the
prefix on every call; automatic caching puts the breakpoint after the question, which changes with every customer.
The cache never fails loudly: `cache_read_input_tokens` stays 0 and the bill grows.

### Step 4 — Whoever does not wait gets a batch

In `nightly.py`:

- `Nightly.submit(emails) -> batch id`: one `client.messages.batches.create` call, one request per e-mail with
  `"custom_id"`: the e-mail id and `"params"`: `self.triager.request(email)` (lab 3's request, unchanged). An empty
  list or a repeated e-mail id raises `ValueError` before any call: the ids are what match the results.
- `Nightly.collect(batch_id, emails) -> NightlyReport(status, routed, resubmit, to_fix, cost_usd)`: `status` is
  `in_progress` (nothing else read) until `client.messages.batches.retrieve(batch_id).processing_status` is
  `ended`. Then, for each item of `client.messages.batches.results(batch_id)`, matched by `item.custom_id`:

| `item.result.type` | in the report |
|---|---|
| `succeeded` | `self.triager.read(item.result.message, batch=True)`, then `self.triager.settle(email, triage)` into `routed[email id]`; its cost into `cost_usd` |
| `errored` with `item.result.error.error.type` `api_error` or `overloaded_error`, `expired`, `canceled` | the e-mail id in `resubmit` (a server-side failure: the same request can work next time) |
| `errored` with any other type (`invalid_request_error` first) | the e-mail id in `to_fix`, **not** in `resubmit`: it fails again the same way, the docs say to fix the request before sending it again |
| no result at all for an e-mail | the e-mail id in `resubmit` |
| a `custom_id` that was not sent, or one that comes back twice | ignored (the second is not routed or billed again) |

While the batch is `in_progress`, `collect` does not ask for the results. The report's `cost_usd` is the sum of the
succeeded results at the **batch** price (half), each counted once, and `submit` makes no live call. `resubmit`
lists the ids in the order of `emails`. With `emails=None`, `collect` reads the **whole inbox**: any e-mail
that was not in your batch then shows up in `resubmit`, so pass the list you submitted. `Triager.read` and
`Triager.settle` are lab 3's `triage` and `process` split in two (given): a succeeded result is a whole `Message`,
and a refusal or a cut reply in it is still never parsed. The tests also build `Triager(config=...)` with no client
to compare requests: keep that working.

**The trap:** the results do not come back in the order you sent them. Hugo's `collect` pairs the n-th result with
the n-th e-mail.

### Step 5 — Whoever waits gets a stream

`DeskAssistant.stream_reply(conversation_id, text, on_text) -> Reply`: lab 1's request, sent with
`client.messages.stream(...)`. Pass each delta of `stream.text_stream` to `on_text` as it arrives, then read
`stream.get_final_message()` and `stream.request_id`.

| how the stream ended | `Reply(status, reason)` | text and history |
|---|---|---|
| `end_turn` | `answered` / `""` | the text; both turns enter the history |
| `max_tokens` | `cut_off` / `max_tokens` | no text, no history (not regenerated: the draft is already on screen) |
| `refusal` | `declined` / `refusal:<category>` | no text, no history (the spec, as in lab 1; no test streams a refusal) |
| an `error` event after HTTP 200 (raised while you iterate: an `APIStatusError` whose `status_code` is 200) | `retry_later` / `stream_error` | no text, no history |
| an error before the stream starts (429, 529...) | lab 1's statuses: the SDK has retried it | no text, no history |

`on_text` is optional (a call without it must work). The request carries `stream=True`, one HTTP call, and a failed
stream still gives `Reply.request_id` (from `stream.request_id`). After a failed stream the history is as it was, so the
next request holds only the new message. A 529 before the stream starts is retried by the SDK, then answered normally.

What `on_text` received is a draft for the screen; the `Reply` decides whether it was an answer. A stream that fails
after the 200 does not report the tokens it had already produced (they were billed, and nothing here counts them).

**The trap:** an error event arrives after the HTTP 200, so the SDK's retries do not apply, and the exception is
neither a `RateLimitError` nor an `InternalServerError`: lab 1's last branch would file an overloaded API as
`bad_request`, "our request is wrong, never retry".

### Check

```bash
uv run pytest labs/lab-05-cost/starter              # 342 passed
uv run pytest -m live labs/lab-05-cost/starter -k lab05   # live: needs ANTHROPIC_API_KEY, about 1 cent
cd labs/lab-05-cost/starter
uv run python -m larkspur models                    # offline: the recorded comparison and the choice
uv run python -m larkspur cache                     # live: needs ANTHROPIC_API_KEY, about 1 cent
uv run python -m larkspur stream C-02               # live: needs ANTHROPIC_API_KEY, about 1 cent
LARKSPUR_MODEL=claude-haiku-5-5 uv run python -m larkspur nightly submit   # live, about 0.2 cents
uv run python -m larkspur nightly collect <batch id>                       # free
```

```powershell
uv run pytest labs\lab-05-cost\starter
uv run pytest -m live labs\lab-05-cost\starter -k lab05
cd labs\lab-05-cost\starter
uv run python -m larkspur models
uv run python -m larkspur cache
uv run python -m larkspur stream C-02
$env:LARKSPUR_MODEL = "claude-haiku-5-5"; uv run python -m larkspur nightly submit
uv run python -m larkspur nightly collect <batch id>
```

The live test sends two policy questions on two different days: the second must read more than 3,000 tokens from
the cache and cost under $0.003. `cache` prints the usage fields of the same two calls. `stream` prints the reply as
it comes, with the time to the first text and to the end. A batch usually ends well under an hour (up to 24 hours);
`collect` says `in_progress` until then. Then compare with `solution/`: each module opens with a table of its rules.

## Going further

- **What we saw on 17 Dec 2026** (Sonnet 5.5 and Haiku 5.5, effort low): the fixed request wrote 3,507 tokens on the
  first call ($0.0097) and read them on the second ($0.0014). The golden set cost $0.0011 per answer on Sonnet with
  the cache, $0.0001 on Haiku. The 30-e-mail batch ended in 86 s on Haiku and 90 s on Sonnet: $0.036 on Sonnet (half
  of lab 3's $0.072), $0.0018 on Haiku, same accuracy (category 30/30, urgency 25/30). A long reply's first text came
  after 0.46 s instead of 9.3 s for the whole.
- **The threshold is a decision.** At 0.9, no model passes the policy task: Haiku declined the two questions with a
  false premise (GQ-02, GQ-08), and Sonnet corrected the premise of GQ-12 instead of using the exact sentence (twice
  each, on two runs). Six cases in a slice: one miss is 17 points. Who at Larkspur should set the bar, and on what?
- **Haiku over 100,000 tokens.** Haiku 5.5's price holds for prompts up to 100,000 tokens; above that it costs more per
  token (pricing page). `PRICES` does not model it: fine for Larkspur's 3,500-token prompts, wrong for a long-document task.
- **`cost_of` raises after the call was paid.** A model with no price is an error, but only once the answer is back and
  billed: a price table is a deploy-time check, not something to discover in production.
- **The 1-hour cache.** The chat is quiet for more than 5 minutes between customers in the evening. Measure
  `cache_creation_input_tokens` over an evening, then decide whether `"ttl": "1h"` (a write at 2×) pays.
- **Effort.** Rerun the golden set with `Config(effort="medium")`: cost per answer and score per slice.
- **On your own project:** where does your cost estimate come from? Does it read `cache_creation_input_tokens` and
  `cache_read_input_tokens`, and which of your calls has someone waiting for it?

## What the exam asks about this

Model choice from measurements on the task, per slice, not from a benchmark; the smallest model that passes, and
effort. Prompt caching: the prefix order (tools, system, messages), breakpoints (at most 4, one at the end of the
stable part), automatic caching, the minimum length (512 tokens on Sonnet 5.5 and Haiku 5.5), the 5-minute and
1-hour TTLs, what invalidates the cache (a timestamp, a changed tool definition or `tool_choice`, images, the thinking or effort settings), the usage fields and their prices
(writes 1.25× or 2×, reads 0.1× or 0.05×), and a cache entry that only exists once the first response starts.
Token counting before a call. The Batches API: half price, up to 24 hours, results by `custom_id` in any order,
`errored` and `expired` results to resend. Streaming for whoever waits, and long requests; error events after HTTP
200 that no retry covers.
