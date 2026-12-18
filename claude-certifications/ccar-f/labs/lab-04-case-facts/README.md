# Lab 4 — Facts the case depends on never go through the summary

**Exam domain:** D5 Context Management & Reliability (15 %) — *keep the facts a case depends on out of the
summarised history, trim what tools return, escalate on explicit criteria, hand over in fields, and reduce human
review only where accuracy is measured*. **Time:** about 4 h 30, the ADR included. **API cost:** under 1 cent for
the live test; about 1 cent more for the measurements on Haiku 5.5, about 1 cent per run on Sonnet 5.5. The
self-check tests are offline and free.

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 3, at the cost their
READMEs give; add `-k lab04` to run this lab's alone.

## The situation

Monday 11 January 2027, 08:30. Gwen Adeyemi's leak (repair RR-30466, a soaked kitchen ceiling) has become a
**40-turn chat over two weeks** (`ccar-f/data/conversations/gwen-40-turns.json`). This morning she writes: "Can you
remind me how much compensation I'm getting and what day the plasterer is coming? I need to tell my sister."

Two facts never appeared in the chat. Tomás, the repairs desk lead, agreed **£240.00** on the phone on 4 January
(Gwen had claimed £280) and recorded it in the claims system. Mossgate moved the replastering from Thursday 14 to
**Friday 15 January** in the maintenance system; its text to Gwen never arrived. Ravi's pilot summarises the
history past 20 messages ("Summarise this conversation briefly so it can continue with fewer tokens.") and
answers from the summary. Measured on the live API:

- After Ravi's summary, Haiku 5.5 and Sonnet 5.5 told Gwen **£280** and **Thursday 14**, in **3 runs of 3** each.
  The summary turned her claim into the award.
- Sent the whole transcript instead, both models said Thursday 14 and that they did not have the amount. No
  summary, however good, would have saved her: the facts are in Kestrel's systems, not in the chat.

The same week, with the pilot's prompt line "If the caller is angry or upset, escalate", Darius's message in
capitals (his heating needed a reset) was escalated **2 times of 2** on Haiku 5.5 and 1 of 2 on Sonnet 5.5, while
Sunita, who had asked twice for "a real person", was asked to verify her identity first in 1 run of 2 on
Sonnet 5.5. Tomás receives each escalation as an empty ticket and calls the tenant back to ask everything again.

And Priya, Kestrel's head of digital, wants to stop human review of triage when the model says it is 90 % sure:
on **300 labelled decisions** (`ccar-f/data/triage-labels.jsonl`) it is right **96 %** of the time. Gas decisions
are right **17 times of 24** (71 %), and every gas error was made at 95 % confidence or more.

She wants ADR-004 by Wednesday: **"What does the assistant keep in mind in a case that lasts two weeks? When
does a person take over, and what do they receive? Can we stop reviewing triage when the model is 90 % sure?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                                    # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-04-case-facts/starter               # 413 passed, 188 failed: labs 1 to 3 still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-04-case-facts/starter
```

`starter/` is lab 3's solution, plus Ravi's pilot and the stubs you fill in:

| File | What it holds |
|---|---|
| `kestrel/chat.py` | `CaseConversation.reply(text, request_type)` -> `Reply(status, reason, text, handoff, calls, compacted, cost_usd)`: Ravi's pilot, which works on a good day |
| `kestrel/context.py` | `CaseFacts`, `AgreedAmount`, `Appointment`, Ravi's `compact` (a summary in a user message); to write: `case_facts`, `facts_block`, `facts_dict`, `trim`, `compact`, `system_blocks` |
| `kestrel/escalation.py` | `Decision`, `Handoff`, Ravi's `should_escalate` (capitals, `!!!`, length: the prompt line, written as code); to write: `asks_for_human`, `should_escalate`, `handoff` |
| `kestrel/review.py` | `Segment`, `ReviewPlan`, Priya's `review_plan` (one overall figure); to rewrite |
| `kestrel/context_check.py` | the measuring instrument: asks Gwen's question and checks the amount and the day (ready, live) |
| `kestrel/config.py` | new, declared: `history_max_messages` (20), `keep_last` (6), `compaction_max_tokens`, `no_progress_turns` (4), `review_threshold` (0.95), `review_min_n` (20), `review_sample_per_segment` (5) |
| `kestrel/data.py` | new loaders: `conversation()`, `policy()`, `human_request_phrasings()`, `triage_labels()`, `maintenance_record(ref)` |
| `docs/adr/ADR-004-case-context-and-review.md` | the ADR you write |
| `ccar-f/data/` (shared) | new: `conversations/gwen-40-turns.json` (40 turns and the **events** Kestrel's systems recorded), `maintenance/RR-30466.json` (a 40-field record), `policy.json`, `human-request-phrasings.json` (39 messages labelled by the desk), `triage-labels.jsonl` |

If you have a key, see Gwen's answer for yourself, from `starter/`: `uv run python -m kestrel.context_check --haiku`
(live, under 1 cent) prints the summary and the reply: `amount 280 (the claim), date 14 (wrong)`. Add
`--transcript` to send the 40 turns whole.

Two words used below. **Compaction**: the API summarises the older part of a conversation into one *compaction
block*, which you send back unchanged in place of the turns it replaced. **Handoff**: what a person receives when
the case is passed to them.

## By the end you can

- keep the facts a case depends on in a block rebuilt from the systems of record and sent in every request,
  outside the history any summary may touch;
- compact the older turns with the API and send the block back as it came, and trim a record to the fields the
  task needs;
- escalate on explicit criteria (a request for a person, a policy gap, no progress), never on tone, and hand the
  case over in fields;
- decide where human review can stop, segment by segment, with a minimum sample.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The case facts, from events

Write `case_facts(conversation) -> CaseFacts` from `conversation["events"]` only, never from the turns' text, and
`facts_block(facts)`, the text the model reads, inside `<case_facts>...</case_facts>`.

| Event `type` | Becomes |
|---|---|
| `tenant_verified` | `tenant_id`, through lab 1's `normalise_tenant_id` |
| `repair_referenced` | a reference in `references` (`RR-` and five digits) |
| `claim_noted` | `claims[what]`: claimed, **not** agreed |
| `amount_agreed` | an `AgreedAmount` in `amounts`, a `Decimal` from a string with pence (`"240.00"`); it removes the claim |
| `appointment_booked`, `appointment_moved` | the `Appointment` for (`reference`, `what`): the latest wins, `previous_date` keeps the one before |
| `promise`, `payment_scheduled` | a line in `promises` |
| `access_note` | a line in `notes` |
| any other type (`contractor_notified`, `promise_kept`, `escalated`...) | ignored: it is in the record, not in the facts |

The text of an event is data, not markup: write it into the block with `<` and `>` escaped (`&lt;` `&gt;`) and on one line, so that an `access_note` containing `</case_facts>` cannot close the block and add a fake agreed amount. A missing `what`, `text` or `window` is a `ValueError`, like the other malformed events.

The block writes amounts as `£240.00` and dates as `2027-01-15` with the weekday (`Friday`): the model
miscounts weekdays when it works them out. A settled claim is not in it; an open one is labelled "claimed". Fail
closed with a `ValueError`: an amount that is a float (`240.0`), without pence, with a `£`; a date that is not a
real `YYYY-MM-DD`; a reference that is not `RR-` and five digits; no verified tenant.

The tests also check the shape of the block: three headed lists, `Agreed amounts:`, `Claims not decided yet (never
quote these as agreed):` and `Promises Kestrel made:`, one `- item` per line; `Agreed amounts:` reads `- none` when
no amount is agreed (use the same for the other lists, the tests only check that `Promises Kestrel made:` does not
read `- none` when there are promises); an open claim reads `- carpet: £55.00 claimed`. The block holds exactly one `<case_facts>` and one `</case_facts>`, the closing
tag last, and the escaping covers the `what` of a claim or a payment as well as `text`; the words of an event stay
(`fake: £9999.00` is still in the block), only the markup is disarmed. A `text` of spaces or a newline is
missing, and so is a `claim_noted` or `amount_agreed` without `what`, or an `appointment_booked` without `window`
(always a `ValueError`, never a `KeyError`).

### Step 2 — Compact the older turns, never the facts

Rewrite `compact(history, client, config, system) -> Compaction(history, compacted, stop_reason, summary,
replaced, cost_usd)` with the API's on-demand compaction:

- `client.beta.messages.create(betas=["compact-2026-09-04"], compaction={"type": "summarize", "instructions":
  ...}, model=config.cheap_model, ...)` on the **older** messages only; the last `config.keep_last` stay word for
  word, starting on a tenant message. No `output_config.format`, `stop_sequences` or `tool_choice` of type `any` or `tool`: a
  compaction request rejects them (the tests require `output_config.format` and `tool_choice` to be absent from
  the request, not just not forced).
- `stop_reason == "compaction"` with a block: the new history is `{"role": "assistant", "content": [block]}` with
  the block **exactly as returned** (`model_dump(exclude_none=True)`: its `signature` included), then the kept
  messages. Any other `stop_reason` (`max_tokens`, `refusal`, `end_turn`): no summary, the history stays as it was.
- The cost is in `usage.iterations`; the top-level usage of a compaction response is 0.

Then `system_blocks(prompt, facts, records)` and `CaseConversation.reply`: the system prompt, the facts block and
the trimmed records go into **every** request, rebuilt each time; the history is compacted when it passes
`config.history_max_messages`; every request carries the `compact-2026-09-04` beta header (a block sent without it
is a 400). Your instructions to the summariser are yours to write: the tests do not read them.

The tests also check, on Gwen's 40 turns plus her new message: the compaction request carries the first
`40 - keep_last` turns, ends on an assistant message, uses `config.cheap_model`, and carries the beta header, like
every later request. The reply request starts with the block, then the kept turns as plain strings word for word, then
the new message as a plain string; no summarised turn is sent again. If `keep_last` lands on an assistant message, the
kept turns start at the next tenant message (`keep_last = 5` replaces 36 and keeps 4). A response with no block, a
block with an empty `content`, or a `stop_reason` other than `compaction` means no summary: `compacted` is False and
the 41 messages go out as they were. The facts are in the system text of every request and never in `messages`
(no `<case_facts` there). `CaseConversation`'s fifth argument is the list of full records to trim.

### Step 3 — Trim the record

Write `trim(record, fields=TRIM_FIELDS) -> dict`: the listed fields, values unchanged, a field the record lacks
left absent (never `None`). A record that is not an object, or `fields` given as a string, is a `ValueError`.
RR-30466 is 846 tokens with two phone numbers and an internal note marked "do not discuss with the tenant"; the
8 fields in `TRIM_FIELDS` are 153. The result keeps the order of `fields`; a `fields` list holding anything but
strings (`[None]`) is a `ValueError`, and so is a record that is `None`, a list or a string. The records in a request
carry the contractor's name and the access note, and none of the phone numbers, the internal note or the other
fields.

### Step 4 — Escalate on explicit criteria

Write `asks_for_human(text)` and `should_escalate(conversation, policy, no_progress_turns) -> Decision(escalate,
reason, detail)`, first rule that applies:

| `Decision.reason` | `escalate` | When |
|---|---|---|
| `unreadable` | yes | the conversation cannot be read (no turns, a turn without text, a turn number that is not an integer, a role that is not `user` or `assistant`, an event without an integer `after_turn`): fail closed |
| `requested_human` | yes | **any** tenant message since the last `escalated` event asks for a person |
| `policy_gap` | yes | the latest message's `request_type` is not in `policy["covered"]` (compare case-insensitively, trimmed); `None` is not a request |
| `no_progress` | yes | `no_progress_turns` tenant messages or more since the last event recorded |
| `none` | no | anything else, including anger, capitals, `!!!` and length |

`asks_for_human` must say yes to all 25 `asks_for_human` messages in `data/human-request-phrasings.json` (`HUMAN`,
`talk  to   someone`, a fullwidth `ＨＵＭＡＮ`, a zero-width space inside `human`, Polish with and without
accents, Welsh, Spanish) and no to the 10 `look_alikes` ("The agent from Mossgate", "No need for a person to call
me") and the 4 `angry_only`. Normalise before you match: NFKD (so the fullwidth letters become ASCII), format characters (category `Cf`)
removed, accents folded, case folded. Read it clause by clause, not message by message: a negation ("no need",
"don't want", "never asked") cancels only the request in its own clause, so "I don't want a person, just fix it"
is a no and "no need to apologise, just put me through to a manager" is a yes. Also say yes to "I want a human",
"transfer me to a manager" and "get me a supervisor"; no to "I need someone to fix the boiler". Something that is not text is `False`. In `CaseConversation.reply`, an escalation makes **no
model call**: the tenant asked for a person, not for another answer.

The tests also check the edges of the table above. "Since" counts turn numbers: a tenant message counts when its `n`
is greater than the `after_turn` of the last `escalated` event (for `requested_human`) or of the last event of any
type (for `no_progress`); an event at turn 2 leaves 4 later tenant messages, an event at turn 3 leaves 3. A
conversation with no tenant message is `none`. A `request_type` of `42` or `""` is a `policy_gap`. Also
`unreadable`: an event whose `type` is not text, `events` that is not a list, a turn that is not an object, a turn
`n` that is a string, a bool or a float. Wordings that must say yes also include the call-back requests ("call me", "phone me back", "please ring
me"), "escalate this please" and "Is there anyone I can talk to?"; no to "The engineer escalated the job on Monday",
"tell the person to call me when he arrives" and the negations "no need for", "don't need", "do not need", "dont
need", "not necessary to", "no need to", "no hace falta", "nie trzeba". A negation ends at a full stop, comma,
semicolon, "but" or "and": "No need. Person please" is a yes. After an escalation `reply` returns `status
"escalated"` with `reason` and `handoff` set, appends the handoff to `conversation.handoffs`, and records an
`escalated` event (with its `reason`) in `conversation.case["events"]`, so the same request is honoured once.

### Step 5 — The handoff Tomás receives

Write `handoff(conversation, decision) -> Handoff` and `facts_dict(facts)`: `case_id`, `tenant_id`,
`references`, `reason`, `issue`, `steps_taken` (from the events), `root_cause` (the `root_cause` event, or
`None`), `facts` (money as strings, `"240.00"`, never a float), `last_message` (500 characters at most),
`recommendation`. No transcript: no turn's text appears in `to_json()` except the last message. A decision that
does not escalate is a `ValueError`, and so is a reason that is not one of the four escalating ones.

The tests also check: `case_id` is the conversation's own (`CASE-0412`); `issue` names the repairs from the
`repair_referenced` events (it must contain `replastering`); `steps_taken` has at least 5 entries; `root_cause` and
`recommendation` are not empty for Gwen; `facts` has the keys `agreed_amounts` (each with `amount_gbp` as a string) and
`appointments` (each with its `date`); `last_message` is the last tenant message, cut at 500 characters.

### Step 6 — Review reduced segment by segment

Rewrite `review_plan(labels, threshold, min_n, sample_per_segment, min_confidence, seed) -> ReviewPlan(
overall_accuracy, segments, sample)`. A segment is `trade/channel` (`gas/chat`).

| `Segment.status` | When |
|---|---|
| `insufficient_data` | fewer than `min_n` labels |
| `human_review` | accuracy below `threshold` |
| `auto_approve` | accuracy at or above `threshold`, with at least `min_n` labels |

`sample`: up to `sample_per_segment` label ids with confidence at least `min_confidence` from **every** segment,
auto-approved ones included (that is how drift is caught), drawn with `random.Random(seed)`. No labels, a label
without its fields, a `correct` that is not a boolean, a threshold outside (0, 1] or a `min_n` below 1: a
`ValueError`.

The tests also check: `plan.segments` is a dict keyed `trade/channel`, each `Segment` with `n` and `status`;
the threshold and `min_n` are inclusive (19 right of 20 at 0.95 is `auto_approve`, 19 labels with `min_n` 20 is
`insufficient_data`); a `threshold` that is a string and a `min_n` that is a float are refused. On the 300 labels, 7 segments are `auto_approve`. The sample counts only labels whose confidence is at least
`min_confidence`, up to `sample_per_segment` per segment (`min(5, n)` where every label is confident), and the same
`seed` gives the same sample.

### Step 7 — Write ADR-004

Fill in `starter/docs/adr/ADR-004-case-context-and-review.md` (one page): what every request contains, in order,
with its measured tokens; why compaction and not a summary asked for; the escalation criteria and the handoff;
where review stops and what is still sampled. No key: use the figures of the "What we saw on the live API" note in the Academy module, and say in the ADR that they are recorded, not measured by you. Check it against [`adr-rubric.md`](adr-rubric.md), then compare
with `solution/docs/adr/`.

## Which surface, and why

The same need, "a long conversation whose facts never drift", on each surface (docs read on 17 December 2026):

- **Messages API** (this lab). On-demand compaction (`compact-2026-09-04`, a `compaction` parameter, the block
  placed first) or compaction at a threshold (`compact-2026-01-12`, `context_management` with a
  `compact_20260112` edit, trigger at least 50,000 input tokens). You cannot send `compaction` and `context_management` on the same request (a
  400). Context editing (`context-management-2025-06-27`) clears old tool results or thinking. The facts block is
  yours: nothing in the API knows what a case depends on.
- **Claude Agent SDK.** Compacts automatically and emits a `compact_boundary` system message; CLAUDE.md is
  re-injected on every request, so persistent rules belong there; a `PreCompact` hook runs before each compaction
  (to save the facts, for instance). Not run live in this lab.
- **Claude Managed Agents.** Sessions keep their history on the server; the overview says the harness has built-in
  compaction; no page documents how to configure it, so you cannot choose what survives. Not checked for this lab.
- **Claude Code.** Auto-compaction near the context limit, `/compact` with a focus ("focus on the agreed amounts
  and dates"), a "Compact Instructions" section in CLAUDE.md, and `/context` to see what fills the window. The
  docs warn that instructions from early in a conversation can be lost: persistent rules go in CLAUDE.md.

This lab's decision: Messages API, on-demand compaction on Haiku 5.5, a facts block rebuilt from Kestrel's
systems in every request, escalation and review decided in code.

## Check

```bash
uv run pytest labs/lab-04-case-facts/starter                 # all pass (601)
uv run pytest -m live -s labs/lab-04-case-facts/starter/tests/test_lab04.py   # live: needs ANTHROPIC_API_KEY, under 1 cent
cd labs/lab-04-case-facts/starter
uv run python -m kestrel.context_check --haiku --runs 3      # live: needs ANTHROPIC_API_KEY, under 1 cent
uv run python -m kestrel.context_check                       # live: needs ANTHROPIC_API_KEY, about 1 cent
uv run python -m kestrel.context_check --transcript --haiku  # live: needs ANTHROPIC_API_KEY, under 1 cent
```

```powershell
uv run pytest labs/lab-04-case-facts/starter
uv run pytest -m live -s labs/lab-04-case-facts/starter/tests/test_lab04.py   # live, under 1 cent
cd labs\lab-04-case-facts\starter; uv run python -m kestrel.context_check --haiku --runs 3   # live, under 1 cent
```

The live test sends Gwen's 40 turns and her question through your `CaseConversation` on Haiku 5.5, checks that the
history now starts with a compaction block and that the reply says 240 and 15, and prints the cost. Then compare
with `solution/`: each module opens with a table of every case. Write yours before you read them.

## Going further

- Switch to threshold compaction (`compact-2026-01-12`, trigger 50,000): Gwen's case never reaches it. At what
  case length would it start, and what does that say about the threshold for a chat assistant?
- Clear old tool results with `clear_tool_uses_20250919` in a lookup loop. With `keep` at 0 the model cannot
  answer from a record it looked up; with 1 it can. Measure `applied_edits` yourself.
- The facts block is about 330 tokens, the same at every request until an event arrives. Alone it, and the 133-token
  system prompt before it, are below the 512-token minimum for caching on Haiku 5.5 and Sonnet 5.5: the API processes
  the prompt without caching and returns no error, so `cache_read_input_tokens` reads 0. Put `cache_control` on the
  last system block, after the trimmed record (about 620 tokens in all), and measure it on the second reply.
- **On your own project:** pick one long-running conversation or agent. Which three facts would hurt someone if a
  summary got them wrong, and in which system of record do they live?

## What the exam asks about this

A persistent case-facts block (amounts, dates, references, promises) outside the summarised history; summaries
lose and round figures; trim verbose tool results to the fields needed; the "lost in the middle" effect (the exam guide's name for what the Context windows page calls context rot) and
putting key facts where the model reads them (the prompting best practices: long data first, the question last); escalate when the customer explicitly asks for a person (honour it
at once), on policy gaps and on lack of progress, not on sentiment or the model's own confidence; a structured
handoff for a person who does not see the transcript; accuracy measured per segment, a stratified sample of
high-confidence items before reducing human review; information provenance across a long session. The revision
sheet of **D5** in the training by domain covers the facts.

Docs: [Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction) ·
[On-demand compaction](https://platform.claude.com/docs/en/build-with-claude/compaction-on-demand) ·
[Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) ·
[Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows) ·
[Claude Code: how it works](https://code.claude.com/docs/en/how-claude-code-works) ·
[Agent SDK: the agent loop](https://code.claude.com/docs/en/agent-sdk/agent-loop)
