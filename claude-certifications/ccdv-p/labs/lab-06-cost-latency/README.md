# Lab 6 — Cost, latency and context: the cache only pays if nothing moves before the breakpoint

**Exam domain:** D6 Cost and Latency Optimization at Scale (8 %), and the *context and memory architecture*
skill of D1 (17 %).
**Time:** half a day to a day. **API cost:** about 2 cents for the live test; about $0.21 if you also run the live
comparison of configurations (`economics --live`, optional), and under $0.001 for the nightly batch.

## The situation

Friday 15 January. The pilot is over: Fernbrook wants the agent on all **4,000 tickets a day**, and two people
want an answer before they sign.

Finance asks for two numbers: the cost per resolved ticket, and next month's bill. Lab 3's two weeks of traces
give **1.35 cents a ticket**, $1,622 a month at full volume. In those 496 traces, `cache_read_input_tokens` is
**0 every time**, though every ticket sends the same tools and the same system prompt.

The support leads want the agent-assist screen to show the first words of a draft in **under 2 seconds**. Today
nothing appears for 5 to 6 seconds, then the whole reply at once. And the customers who write back three or four
times in the same thread get slower answers each time, because each answer resends the whole thread, every tool
result included.

Nadia, Fernbrook's on-call engineer, has already tried the obvious: "I switched on prompt caching last month. The
dashboard says it does nothing."

Your job: make the cache hit, price it correctly, give finance a cost per resolved ticket and a forecast, move what
nobody waits for to the Batches API, and get the first word on screen sooner. Measure each change live.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv run pytest labs/lab-06-cost-latency/starter          # 174 passed, 23 failed: your to-do list
```

`starter/` is lab 5's solution, plus two changes made since, and what this lab needs:

| File | What it holds |
|---|---|
| `fernbrook/agent.py` | since lab 5: the model is told the current time; `handle(ticket, history)` continues a thread |
| `fernbrook/config.py` | `cost_usd(..., cache_read, cache_write_5m, cache_write_1h, batch)` and `usage_cost` (cache not priced) |
| `fernbrook/routing.py` | the triage prompt and schema (given); `triage_request`, `read_route` (stubs) |
| `fernbrook/economics.py` | `Spend`, `from_traces`, the live comparison (given); `per_resolved`, `forecast` (stubs) |
| `fernbrook/nightly.py` | the digest and its `main` (given); `batch_requests`, `wait`, `collect` (stubs) |
| `Config` | `cache_ttl`, `prefetch`, `route_by_complexity`, `triage_model`, `simple_route`, `clear_tool_results_at`, `keep_tool_uses`, `clear_at_least`, `summary_model` (declared, unused) |
| `SupportAgent(on_text=...)`, `Result` | `on_text` declared, unused; `route`, `cascaded`, `first_text_s`, `latency_s`, `cleared_input_tokens` |
| `data/escalations-week.jsonl` (in `ccdv-p/data/`, shared by all labs) | six escalated tickets of the week, with their reason and the draft, for the nightly digest |
| `data/threads/TH-3001.json` (same folder) | one customer, five messages in the same thread |

`tests/fakes.py` now also plays a stream (server-sent events) and the Batches API. Labs 2 and 5's tests read
the system prompt through `system_text()`: it may become a list of blocks.

Words you will meet. A **cache breakpoint** is a `cache_control` marker: it says "cache everything up to here".
A **TTL** (time to live) is how long a cache entry lives after its last use: 5 minutes by default, or 1 hour at a
higher write price. A **thinking block** is the model's reasoning, returned as a content block before its text or
tool call; it streams too. **SSE** (server-sent events) is the HTTP streaming format of `messages.stream`: the
response arrives as a series of small events instead of one body.

The rules of step 1 are inlined below, with the official pages to check them against: prompt caching
<https://platform.claude.com/docs/en/build-with-claude/prompt-caching> and pricing
<https://platform.claude.com/docs/en/about-claude/pricing>.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A cache that hits, priced correctly

The cache is a **prefix match**. The API renders a request as `tools`, then `system`, then `messages`; a
`cache_control` breakpoint caches everything before it, and a later request reads it only if every byte up to
the breakpoint is the same. Find what changes per request in the starter's prefix, move it after the breakpoint,
then place the breakpoints:

- one on the last `system` block: tools + system, read by every ticket of the same prompt version;
- the top-level `cache_control` (automatic caching): it moves to the last cacheable block, so the next call of
  the same ticket reads the conversation so far.

The caching rules, in short:

- **Order.** The prompt is rendered as `tools`, then `system`, then `messages`. A breakpoint caches everything
  before it; a request reads the entry only if every byte up to the breakpoint is identical.
- **Where.** At most four breakpoints per request. Either on a content block (`"cache_control": {"type":
  "ephemeral", "ttl": "5m"}`) or the top-level `cache_control` field, which puts one on the last cacheable block
  and moves it forward as the conversation grows.
- **TTL.** `"5m"` (default) or `"1h"`. A longer-lived entry must not come after a shorter-lived one in the rendered
  order.
- **Minimum.** A prefix shorter than the model's minimum (512 tokens on Sonnet 5.5 and Haiku 5.5) is not cached, and
  nothing tells you.
- **Usage.** `input_tokens` counts the uncached remainder only; `cache_read_input_tokens` and
  `cache_creation_input_tokens` count the rest (and `usage.cache_creation` splits writes by TTL).

Then price it. Lab 3 recorded the cache tokens and priced none of them. The rates (checked 16 December 2026
against the pricing page above), per model:

| Model | Input | Output | Cache read | Cache write 5 min | Cache write 1 h |
|---|---|---|---|---|---|
| Sonnet 5.5 | $2 | $10 | $0.10 (0.05×) | $2.50 (1.25×) | $4 (2×) |
| Haiku 5.5, prompt up to 100K | $0.10 | $0.50 | $0.01 (0.1×) | 1.25× | 2× |
| Haiku 5.5, prompt above 100K | $0.50 | $2.50 | $0.05 (0.1×) | 1.25× | 2× |

Per million tokens. The Batches API halves all of it, cache included. `usage.cache_creation` splits the writes
by TTL. Haiku 5.5's second rate card applies to a prompt of more than 100K tokens (input, cache reads and cache
writes together), on every token of that call.

Traps:

- **A timestamp in the system prompt.** One `datetime.now()` before the breakpoint and every request writes the
  cache, none reads it, and each write costs 25 % more than no cache at all. The same goes for a request id, a
  user's name, or tools listed in a different order. The model still needs the time: put it in the user message.
- **A prefix under the minimum.** Below 512 tokens on Sonnet 5.5 and Haiku 5.5 the breakpoint is ignored, without
  an error. The minimum is not monotonic across generations: Haiku 4.5 needs 4,096. Count with `count_tokens`.
- **A cache hit read from `input_tokens`.** `input_tokens` is the uncached remainder only. A hit shows in
  `cache_read_input_tokens`; the total input is the sum of the three fields.
- **One multiplier for every model.** A read is 0.05× on Sonnet 5.5 and Opus 5.5 but 0.1× on Haiku 5.5.
- **A model nobody priced.** `cost_usd` returns 0 for a model id it does not know, so a typo in
  `FERNBROOK_MODEL` (or a new model) turns the whole bill into zeros. Log a warning, once per model.

### Step 2 — Cost per resolved ticket, routing, and the nightly batch

Finance asked per **resolved** ticket. A ticket that is escalated, retried or cascaded costs money and resolves
nothing; "resolved" here is lab 4's definition: the reply went out and passed the golden graders. Write
`Spend.per_resolved` and `forecast(per_ticket, tickets_per_day, days, nightly)`.

Then try a cheaper model, in two ways, and keep the one the numbers support:

- **the simpler one first:** the cheap model for every ticket (`primary_model="claude-haiku-5-5"`). The usual
  "lower effort" alternative is already spent: lab 1 put Sonnet 5.5 at `effort: low`, its lowest level;
- **routing:** a Haiku 5.5 triage call with a structured output (`output_config.format`, a JSON schema with
  `route: simple | complex`) sends simple tickets to `Config.simple_route` and the rest to the primary model.
  A cheap attempt that ends `ungrounded`, `truncated` or `turn_limit` **cascades** to the primary model, as a new
  conversation, with a **new `Policy`**: the tool caps are per attempt, or the strong model finds the cheap one's
  lookups already counted against it and is refused its own (`tool_cap`). The triage is a call like any other: it
  must not run while the agent is halted by a spend limit or the circuit is open, and a spend limit it hits halts
  the agent (do not swallow `EnforcedSpendLimitReachedError` with the other API errors).

Last, the nightly digest of the week's escalated tickets for the support leads: nobody waits for it, so it goes to
the Message Batches API, at half price. Write `batch_requests` (one request per ticket, `custom_id` = ticket id),
`wait` (poll `processing_status` with a sleep, give up after a timeout without cancelling) and `collect`.

Traps:

- **Judging by price per call.** A model that costs a tenth and resolves half the tickets is not ten times cheaper:
  the other half goes to a person. The triage call, the cascades and the escalations are in the bill.
- **A forced tool call for the triage.** Sonnet 5.5 and Opus 5.5 reject `tool_choice` `any` or `tool` with a
  400. A JSON schema output works on all three, and needs no parsing luck.
- **Trusting the triage.** A triage that refuses, answers off-schema or is unavailable must send the ticket to the
  strong model, not stop it.
- **Cascading what must not be redone.** A refusal is not a capability problem; an attempt that already sent an
  e-mail or queued an approval must not run twice. And the cascade cannot reuse the cache: a cache is per model.
- **Batch results by position.** Results come back in any order (the fake returns them reversed). Match them by
  `custom_id`. And `succeeded` means the request ran: the message inside can still be a refusal, or cut off.
  `errored`, `canceled` and `expired` go to the resubmit list, and so does any id missing from the results.

### Step 3 — The first word, sooner

Measure two latencies per ticket: until the first word of the reply is on the screen (`first_text_s`), and until
the ticket is done (`latency_s`). Then shorten the first:

- **Stream** every call and pass each text delta to `on_text`, the agent-assist screen.
- **Prefetch.** Before the first call, the application already knows the ticket's account, and can search the
  knowledge base with the ticket's own words. Put the account record and the matching sections in the first user
  message, as citable `search_result` blocks. The model can still call the tools; on most tickets it no longer
  needs to, and each call it skips is a round trip before the first word.
- The model already asks for both lookups in **one turn** when it needs both (two `tool_use` blocks in one
  response): keep the tools independent so it can, and run them before the next call.

Traps:

- **Streaming a draft the gate will hold back.** The support agent sees the draft as it is written; the customer
  sees nothing until lab 2's grounding check and lab 5's policy have passed. Streaming to a person is fine;
  streaming to the customer would send what the gates exist to stop.
- **Measuring the first token, not the first word.** A thinking block or a tool call streams first too. Time the
  first text delta of the call whose text is the reply.
- **Prefetch that widens access.** Fetch the ticket's own account only: lab 5's scope still holds. Send the
  prefetch through the policy like any tool call: it is then an audit event, and counts against the tool's cap
  (the account lookup uses one of the ticket's two).
- **A broken stream that restarts.** When the primary model's stream fails after some text was shown and the
  fallback model starts over, `on_text` receives the failed attempt's words and then the whole reply again. The
  deltas carry no marker for it: a screen that cannot show that has to clear itself when a new stream starts.

### Step 4 — Long threads: context editing, and what it costs the cache

A follow-up resends the whole thread. Let the server trim it: context editing (beta header
`context-management-2025-06-27`) with the `clear_tool_uses_20250919` edit clears the oldest tool results once the
input passes `trigger`, keeps the last `keep` tool uses, and skips a clear that would free less than
`clear_at_least`. The response says what it cleared (`context_management.applied_edits`). Use `client.beta.messages`
for those calls, streaming included.

Check what your SDK and your models support before you choose: the Models API (`client.models.retrieve`, a live
call, free) lists `context_management` and `effort` capabilities per model. To count a prefix against the minimum,
`client.messages.count_tokens` is a live call too (free, rate-limited).

Traps:

- **Clearing on every call.** Each clear rewrites the conversation after the system prompt: the next request writes
  it to the cache again. Tools and system stay cached, the thread does not. `clear_at_least` is the knob: clear
  rarely, and a lot.
- **Prefetching into a follow-up.** Context editing clears tool results, not what you pasted in a user message.
  A follow-up looks up what it needs with the tools.
- **Compaction for a support thread.** Compaction (`compact_20260112`) summarises the whole conversation: right for
  a long agent session, too blunt when what grows is a few tool results.

### Check

```bash
uv run pytest labs/lab-06-cost-latency/starter                  # 197 passed
uv run pytest -m live labs/lab-06-cost-latency/starter          # live: needs ANTHROPIC_API_KEY, about 2 cents
uv run python -m fernbrook.economics --live                     # live: needs ANTHROPIC_API_KEY, about $0.21; from starter/: five configurations
uv run python -m fernbrook.nightly --live                       # live: needs ANTHROPIC_API_KEY, under $0.001, a few minutes; from starter/: the batch
FERNBROOK_MODEL=claude-haiku-5-5 uv run python -m fernbrook --thread TH-3001   # live, under 1 cent (bash)
$env:FERNBROOK_MODEL = "claude-haiku-5-5"; uv run python -m fernbrook --thread TH-3001   # the same in PowerShell
```

Then compare with `solution/`. `agent.py`, `routing.py`, `nightly.py` and `economics.py` open with the idea in a
table or a diagram: write yours before you read them.

What the live API showed when this lab was written (16 December 2026, prompt v2, `effort: low`, six golden
tickets: four simple, two that need more than one lookup):

| Configuration | Resolved | Per ticket | Per resolved | Month at 4,000/day | First word | Done |
|---|---|---|---|---|---|---|
| Sonnet 5.5, no cache (before) | 5/6 | $0.0131 | $0.0158 | $1,578 | 4.8 s | 4.8 s |
| + cache | 5/6 | $0.0081 | $0.0098 | $976 | 4.3 s | 4.4 s |
| + cache + prefetch | 5/6 | $0.0070 | $0.0084 | $843 | 2.4 s | 4.0 s |
| Haiku 5.5 for every ticket | 3/6, then 4/6 | $0.0007–0.0008 | $0.0010–0.0017 | $82–99 | 5.0–5.9 s | 5.9–6.8 s |
| routed: triage, Haiku or Sonnet | 4/6 twice | $0.0053 | $0.0080 | $638–649 | 7.1 s | 7.7–8.1 s |

- **The cache.** Before: 13 calls, 27,034 uncached input tokens, nothing read. After moving the time out of the
  system prompt: 18,236 tokens read, 8,910 written, 38 uncached. In the live test, the second ticket read 2,492
  tokens. The stable prefix (tools + system) counts 823 tokens with prompt v1 and 928 with v2, above the 512
  minimum. `"ttl": "5m"` was accepted on the breakpoint and on the top-level field. The 1-hour TTL was checked
  separately on Haiku 5.5 (two identical requests, a 4,212-token system prefix, `"ttl": "1h"`): the first wrote
  all 4,212 tokens under `usage.cache_creation.ephemeral_1h_input_tokens` (`ephemeral_5m_input_tokens` 0), the
  second read them (`cache_read_input_tokens` 4,212). The top-level `cache_control` accepted `"ttl": "1h"` too.
- **The cost.** Cache: −38 % per ticket. Prefetch: one call per simple ticket instead of two or three (6 calls for
  6 tickets instead of 13), −47 % in all.
- **The first word.** Streaming alone moved it little (4.8 s to 4.3 s): the reply is in the last call, after the
  tool round trips. Prefetch did: 0.5 to 1.3 s on the four simple tickets, 3.4 and 5.5 s on the two that still
  looked something up. The 2-second goal holds for simple tickets, not for all.
- **Routing did not pay here.** The triage call and Haiku's thinking made the first word slower (7.1 s, and 15 s on
  a ticket that cascaded), and it resolved fewer tickets for about the same cost per resolved ticket. Haiku for
  everything is five to eight times cheaper per resolved ticket and resolves one or two tickets fewer out of six:
  those go to a person, which this table does not price. On this screen, Sonnet with cache and prefetch wins; routing belongs to
  work nobody watches.
- **The batch.** Six requests ended in 166 s, for $0.0004 at batch prices; all six succeeded with `end_turn`.
- **Context editing.** On `TH-3001` (Haiku 5.5, `trigger` 4,000), nothing was cleared with `keep` 2 and
  `clear_at_least` 1,000. With `keep` 1 and `clear_at_least` 500, the fifth message cleared 580 tokens and wrote
  7,503 to the cache, against 1,000 without editing: $0.0013 instead of $0.0004. On a thread this short, clearing
  costs more than it saves. Earlier, a four-lookup probe cleared 702 tokens and three tool uses.
- **Parallel tool calls.** On Sonnet 5.5, one response asked for `lookup_customer` and `search_kb` together.
- **What the models support.** The Models API lists `clear_tool_uses_20250919`, `clear_thinking_20251015` and
  `compact_20260112` as supported on both Sonnet 5.5 and Haiku 5.5, and every effort level on both.
- All the live runs for this lab cost about $0.33.

## Going further

- **A 1-hour TTL for the quiet hours.** At night a ticket can arrive more than 5 minutes after the last one, and
  the prefix is written again. A 1-hour write costs 2× instead of 1.25×: worth it when the gaps between tickets
  are often longer than 5 minutes and shorter than an hour. A 1-hour entry must not come after a 5-minute
  one in the rendered order (tools, system, messages): a 1-hour breakpoint on the system prompt with a 5-minute
  automatic tail is accepted, the reverse (5-minute breakpoint, 1-hour top-level field) returns a 400. For a whole
  thread that lives an hour, set `1h` on both.
- **Price the human.** Add the cost of a person handling an escalation to `Spend`, then compare again: the cheap
  configurations look different.
- **Route by what the screen needs.** Keep Sonnet with prefetch for the agent-assist screen, and send the tickets
  nobody watches live (the night queue, the e-mail backlog) through the triage, or to the Batches API.
- **Cache across a batch.** Requests that share a prefix can hit the cache inside a batch; it is best-effort. Put
  a breakpoint on the shared system prompt and look at `cache_read_input_tokens` in the results.
- **Tokens, not words, in the forecast.** Forecast from the token counts per route and the rate card, so a price
  change or a new model needs no new measurement.

## What the exam asks about this

Prompt caching as a prefix match over tools, system and messages; breakpoint placement, the limit of four, the
minimum cacheable prefix per model, TTLs and what silently invalidates a cache (timestamps, ids, ordering); reading
`usage` (uncached input, cache reads, cache writes) and pricing each with the right multiplier; cost per completed
task rather than per call, with retries, escalations and cascades counted; model routing and cascades, and
measuring the simpler alternative first; structured output for classification; the Message Batches API for work
nobody waits for: half price, results matched by `custom_id`, the result types and what `succeeded` does not mean;
time to first token versus total latency, streaming, and removing round trips (prefetch, parallel tool calls);
effort per route; context editing and compaction for long conversations, and their cost to the cache.
