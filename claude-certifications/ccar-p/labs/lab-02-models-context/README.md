# Lab 2 — Models and context: measured choices, and a prompt laid out for the cache

**Exam domains:** D2 Claude Models, Prompting, and Context Engineering (13 %), with D4 Evaluation, Testing, and
Optimization (17 %) for choosing from evidence.
**Time:** about 3 h, the ADR included. **API cost:** the self-check is offline and free; the
optional live check costs about $0.0004 (two Haiku 5.5 extractions, measured 17 Dec 2026).

**Live tests:** `-m live` on this starter also runs one live test from each of lab 1, at the cost its
README gives; add `-k lab02` to run this lab's alone.

## The situation

Tuesday 19 January 2027. Hamid, the FinOps controller, brings the Safety Desk's first invoice:

- **intake and triage both run on Claude Opus 5.5 at high effort**, "to be safe": about $0.040 per case, $24 a
  day at 600 cases, $730 a month before an audit day;
- the **prompt cache hit rate is 0 %**: the system prompt starts with `Today is 2027-01-18, case AE-1093`;
- a developer added an **assistant prefill** `{"` to force JSON after an upgrade, and every intake call now
  returns `400`;
- the **signal-investigation agent loses its early findings** after about an hour of tool calls.

Yuki, the clinical quality lead, has recorded 40 eval cases (16 serious, 24 not) on three models at three effort
levels: 360 runs. Rafael and Yuki agreed the bars **before** the run: intake must get at least 95 % of fields
right; triage must miss **no** serious case and send at most 10 % of non-serious cases to Dr. Kaya's review
queue. Hamid: "Which model, which effort, and show me the measurement."

*Effort* is the request setting (`output_config.effort`: `low`, `medium`, `high`, `xhigh`, `max`) that tells the
model how many tokens to spend, thinking included; its default is `medium` on Haiku 5.5 and Opus 5.5, `high` on
Sonnet 5.5. A *prefill* is an assistant message placed last in the request to start the model's answer; the 5.5
models refuse it.

## What the documentation says (read 17 Dec 2026)

- **Effort** defaults to `medium` on Haiku 5.5 and Opus 5.5 and to `high` on Sonnet 5.5
  ([Effort](https://platform.claude.com/docs/en/build-with-claude/effort)).
- **The cache minimum** is 512 tokens on the three 5.5 models, and caches are per model: a request on another model
  never reads this entry ([Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)).

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-02-models-context/starter       # 128 passed, 94 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-02-models-context/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

The 128 that pass are lab 1's 126 tests (your starting point is lab 1's solution) and two of this lab's: a
"good day" test on the data and a test that a model with no price is an error, not a free call. Read the new
shared data in `ccar-p/data/`:

- `tier-effort-runs.jsonl`: one row per eval case, model and effort (`serious`, `predicted_serious`,
  `fields_correct`, `fields_total`, `input_tokens`, `output_tokens`, `latency_s`). **Fictional teaching data**,
  not a benchmark of real Claude models.
- `quality-bars.json`: the bars per workload, and the definition of every metric.
- `vterm-guide.md`: the fictional VTERM coding guide, about 2,000 tokens that never change per case.
- `agent-profiles.json`: how the context of five long-running agents grows.

Then the stubs in `starter/verdanne/selection.py`, `prompt.py` and `context.py`.

## By the end you can

- **select** the cheapest model and effort that meets every agreed bar from recorded runs, and name the bar
  each rejected configuration fails;
- **lay out** a request so that two cases share a byte-identical prefix up to one cache breakpoint;
- **refuse** a prefill before it reaches the API, and get the answer's shape from structured output instead;
- **choose** a context strategy for a long-running agent on a feature its data arrangement covers.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The cheapest configuration that meets every bar

`select_config(runs, bars, workload="?", config=None) -> Choice` (`workload`, `model`, `effort`, `metrics`,
`rejected`, `reasons`):

1. group the runs by `(model, effort)`; a configuration that does not cover every case of the set is rejected
   with `incomplete_runs`;
2. compute the metrics of `quality-bars.json`: `field_accuracy`, `serious_misses`, `false_alarm_rate`,
   `triage_accuracy`, `latency_p95_s` (nearest rank, at `Config.latency_percentile`), `cost_per_case_usd`
   (with `cost_usd` and the prices in `config.py`; a model with no price raises `model_unknown`, and the
   configuration is rejected with that reason, never priced at zero). A missing or garbled prediction counts as the bad outcome: a
   serious case whose `predicted_serious` is not exactly `True` is a miss;
3. check **every** bar (`metric`, `op` `>=` or `<=`, `value`). A bar on a metric you do not compute, an unknown
   operator, a value that is not a number, or no bars at all: the bar fails (`fails_bar:<metric>`), it is never
   skipped;
4. `rejected` maps `"<model>/<effort>"` to its reasons; among the others, choose the lowest cost, then the lowest
   latency. If nothing passes, `model` is `None` and `reasons` is `["no_config_meets_bars"]`: you report it, you
   do not relax a bar.

The tests also check: reasons follow the order of the bars (`serious_misses` before `false_alarm_rate`), and a
configuration that meets the bars but costs more is simply not listed in `rejected`; `Choice.metrics` are the chosen
configuration's; a `True`/`False` bar value or a `bars` argument that is not a list (`None`, a lone dict) counts as
not a number or no bars; a `NaN` metric (for example from a `NaN` latency) fails its bar; rows with no `model`
field never yield a choice; the order of the rows must not decide a tie, and `Config(latency_percentile=0.5)`
changes the percentile that `latency_p95_s` reports (the name stays).

**The trap:** an average hides the one error Rafael cannot afford. Opus 5.5 at low effort gets 39 of 40
triage verdicts right, tied for the best average of the grid and the only 39 with no false alarm; the 40th is
a serious case sent home. A *bound* is a count on cases, not a mean.

### Step 2 — A request the cache can reuse

Prompt caching stores the prefix of a request up to a `cache_control` breakpoint; a later request that starts with
the **same bytes** reads it at a tenth of the input price on Haiku 5.5 (a twentieth on Sonnet and Opus 5.5). The
API renders `tools`, then `system`, then `messages`: one changed byte invalidates everything after it.

`build_request(report, case_id, received, documents, config=None, model=None, tools=None) -> dict`, the keyword
arguments of `client.messages.create`:

- `tools` sorted by name, keys sorted; `system` is the constant `SYSTEM`, with no date, case or report;
- the user turn starts with the long `documents` (the VTERM guide), with one breakpoint
  (`{"type": "ephemeral"}`) on the last of them, or on the system block if there is none;
- then the case id, the date received, the report, and the question last;
- `output_config` with `effort` from the config and `format` (the JSON schema of lab 1, `"type": "json_schema"`):
  never a prefill.

Shapes the tests read: `system` is a list of text blocks, and `messages` holds one user message whose `content` is a
list of text blocks (each document is a block whose `text` is the document itself, unchanged); the last block
contains the case id and its text ends with `Extract the fields of this report.`; the system block has no
`cache_control` when a document carries it. Tools are compared by the bytes the SDK would send, so each tool's keys
must be reordered in the request itself, not just when comparing.

`check_request(request)` raises `ValueError` before anything is sent: `prefill_not_supported` when the last
message's role is `assistant` (whatever its case or spacing), `last_message_not_user` when there is no last message
or its role is anything but `user` (`messages` that is not a list, entries that are not dicts and a role that is
missing, `None` or not a string all count; the role is compared after trimming and lower-casing).
`send(client, request) -> CaseFields` checks **first** (a refused request makes no API call), calls, parses, and
fills `cache_read_input_tokens` and `cache_creation_input_tokens` from the response's `usage`; when the response's
`stop_reason` is not `end_turn` (`refusal`, `max_tokens`), it stores nothing and raises `ValueError` whose message
contains that stop reason.

`prefix_bytes(request)` returns the bytes up to and including the last breakpoint (empty when there is none);
`same_cache_entry(first, second)` says whether `second` would read what `first` wrote: same prefix bytes, same
`model`, `thinking`, `speed` and `tool_choice` (caches are per model; a thinking toggle invalidates; fast and
standard speed do not share; a changed `tool_choice` invalidates the message blocks; a setting present on one
request and absent on the other counts as a change, and `effort` is not compared). A request with no breakpoint shares nothing, not even with
itself: `same_cache_entry(r, r)` is `False`; a different document or system text is a different entry (it changes the
bytes). `cacheable(prefix_tokens, model, config=None) -> CachePlan` (`cacheable`, `minimum`, `reason`): the
minimum is 512 tokens on the three 5.5 models (`Config.cache_min_tokens`); below it the API caches nothing and
says nothing (`below_cache_minimum`); an unknown model (`unknown_model`) or a length that is not a non-negative
integer (`unknown_prefix_length`) is assumed not to cache. "Integer" excludes `True`, `600.0` and `"600"`; "model"
must be one of the three exact names (`claude-haiku-4-5`, `claude-haiku-5`, `""`, `None` and `5` are unknown);
512 itself caches, 511 does not (`minimum` is then 512), and a `Config(cache_min_tokens=...)` replaces the minimum.

**The trap:** `Today is <date>, case <id>` at the top of the system prompt makes every request unique from its
first token: the breakpoint is there, and nothing is ever read.

### Step 3 — A context strategy the arrangement covers

`choose_context_strategy(profile, arrangement) -> ContextChoice` (`profile`, `strategy`, `feature`, `reasons`). The
first question answered yes wins:

| Question | Strategy | Feature checked with lab 1's `check_features` |
|---|---|---|
| must findings survive a new context window or session (`state_across_windows`)? | `memory_tool` | `memory_tool` |
| do old tool results dominate the context (`tool_heavy`)? | `context_editing` | `context_editing` |
| does one conversation outgrow the window (`grows`)? | `compaction` | `threshold_compaction` |
| none of these | `none` | - |

*Context editing* clears old tool results server-side; *compaction* summarises the conversation when it crosses a
threshold; the *memory tool* lets the model write notes to storage you run, which survive a new window. When the
arrangement does not cover the feature, the strategy is `client_trim` (your code trims or summarises), `feature`
is `None`, and `reasons` holds lab 1's violation (`feature_not_hipaa_eligible:<feature>`, `unknown_arrangement`).
The tests also check: the arrangement is read after trimming and lower-casing (`" Hipaa "` is `hipaa`); an unknown
or non-string arrangement (`"hipaa-ish"`, `""`, `None`, `3`) gives `client_trim`, `feature` `None` and
`reasons == ["unknown_arrangement"]`; a profile that does not grow and is not tool-heavy gives `none` with no
reasons (under `hipaa`); the memory tool stays available under `hipaa`, context editing under `legacy_zdr`.

**The trap:** context editing and threshold compaction are "HIPAA eligible: No" (feature eligibility table,
checked 17 Dec 2026); in `verdanne-phi` the API would answer `400`. The memory tool is client-side storage and is
eligible.

### Step 4 — ADR-002

Copy `starter/adr/ADR-002-models-and-context.md` and fill it in: the model and effort per workload with the
measurement behind each, the request layout and its cache check, the context strategy per agent, and **when you
re-measure** (a new model, a prompt change, a deprecation notice). Score it against [`rubric.md`](rubric.md), then
compare with `solution/adr/`.

### What the tests expect

This table is the answer key: build the selection and make the tests pass first, then compare your numbers with it.

| Workload | Choice | Cost per case | Rejected (reason) |
|---|---|---|---|
| `ae-intake` | `claude-haiku-5-5` / `medium` | $0.00026 | Haiku low (`fails_bar:field_accuracy`) |
| `seriousness-triage` | `claude-sonnet-5-5` / `low` | $0.00449 | Haiku low (`serious_misses`, `false_alarm_rate`), Haiku medium (`serious_misses`), Haiku high (`false_alarm_rate`), Opus low (`serious_misses`) |

Opus 5.5 at high effort meets every bar of both workloads, at $0.0202 per case: 78 times the intake choice and 4.5
times the triage choice. The two choices together cost $0.0048 per case instead of $0.040.

| Agent | Organisation | Strategy | Reasons |
|---|---|---|---|
| `signal-investigator` | `verdanne-general` | `memory_tool` | |
| `signal-worker` | `verdanne-general` | `context_editing` | |
| `site-query-chat` | `verdanne-general` | `compaction` | |
| `case-coding-agent` | `verdanne-phi` | `client_trim` | `feature_not_hipaa_eligible:context_editing` |
| `narrative-assistant` | `verdanne-phi` | `client_trim` | `feature_not_hipaa_eligible:threshold_compaction` |

### The reasons the tests assert

| Reason | When |
|---|---|
| `fails_bar:<metric>` | a bar does not hold, or cannot be checked (unknown metric or operator, value not a number, no bars) |
| `incomplete_runs` | a configuration does not cover every case of the eval set |
| `model_unknown` | a configuration's model has no price in `config.PRICES` (`cost_usd` raises `ValueError`) |
| `no_config_meets_bars` | no configuration passes (in `Choice.reasons`) |
| `prefill_not_supported` | the last message is the assistant's (`ValueError`) |
| `last_message_not_user` | no last message, or its role is not `user` (`ValueError`) |
| `below_cache_minimum` | the prefix is shorter than the model's minimum |
| `unknown_model`, `unknown_prefix_length` | the cache plan cannot be computed: assume no cache |
| `feature_not_hipaa_eligible:<feature>`, `unknown_arrangement` | from lab 1's `check_features` |

### Check

```bash
uv run pytest labs/lab-02-models-context/starter                   # 222 passed
uv run pytest -m live labs/lab-02-models-context/starter           # live: needs ANTHROPIC_API_KEY, about $0.0004
cd labs/lab-02-models-context/starter
uv run python -m verdanne select                                   # choices and rejections, offline
uv run python -m verdanne cache AE-0007 AE-0008                    # live: needs ANTHROPIC_API_KEY, about $0.0004
```

```powershell
uv run pytest labs/lab-02-models-context/starter; uv run pytest -m live labs/lab-02-models-context/starter
cd labs\lab-02-models-context\starter; uv run python -m verdanne select; uv run python -m verdanne cache AE-0007 AE-0008
```

On the live API (17 Dec 2026, Haiku 5.5, SDK 2.22.0, effort low), the first call wrote **2,251 tokens** to the
cache ($0.00032) and the second read the same 2,251 tokens ($0.00007, 80 % less). With the VTERM guide in the
prompt, Haiku coded AE-0007 and AE-0008 as the guide says (`decreased appetite`, `anaphylactic reaction`) and got
both outcomes right, where lab 1's prompt without the guide got all four wrong. Two more things we measured:
a request with an assistant prefill returned `400` ("This model does not support assistant message prefill"), and
a call at `high` then at `low` effort after a `medium` one **still read** the 2,269 cached tokens of a single-turn
request. The [effort docs](https://platform.claude.com/docs/en/build-with-claude/effort#change-effort-mid-conversation)
warn that a top-level effort change can invalidate prefixes from earlier turns of a conversation: in a multi-turn
agent, hold effort constant or use per-message effort.

## Going further

- **Fast mode** (`speed: "fast"`, Opus 5.5) raises output tokens per second up to 2.5 times at twice the price; it
  does not shorten the time to the first token, and fast and standard requests do not share the cache
  ([Fast mode](https://platform.claude.com/docs/en/build-with-claude/fast-mode)). Would it help the site-query
  assistant's 2-second first-words requirement?
- **The 1-hour cache.** A 5-minute entry stays warm while requests sharing the prefix start less than 5 minutes
  apart; at night, intake is quieter. At what gap does the 1-hour write (2x) pay for itself?
- **Effort mid-conversation.** In beta (header `mid-conversation-output-config-2026-07-01`; a 400 without it) the
  5.5 models accept a per-message `output_config` in a `system` message that changes effort without touching the
  cache; it is refused (400) on Haiku 5.5 with thinking disabled and on Sonnet 5.5 with `between_tools`
  ([per-message effort](https://platform.claude.com/docs/en/build-with-claude/effort-per-message)). Which Safety
  Desk agent would use it?
- **On your own project:** which setting did you choose "to be safe"? What would you have to record to replace it
  with a measurement, and who agrees the bar before you run?

## What the exam asks about this

Choosing a model tier and an effort level from measured quality, latency and cost, not from reputation; that
effort covers all output tokens, thinking included, and that thinking counts against `max_tokens`; prompt
structure for caching (tools, system, messages; stable content first, volatile content after the breakpoint;
the minimum cacheable length; caches per model and per workspace); replacing prefill with structured outputs on
models that refuse it; long-context strategies (context editing, compaction, the memory tool) and their
eligibility per data arrangement; fast mode raises output speed, not time to first token. The revision sheets of
**D2** and **D4** in the training by domain cover the facts.

Docs: [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) ·
[Effort](https://platform.claude.com/docs/en/build-with-claude/effort) ·
[Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) ·
[Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) ·
[Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool) ·
[API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention#feature-eligibility) ·
[Pricing](https://platform.claude.com/docs/en/about-claude/pricing)
