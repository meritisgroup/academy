# Lab 1 — A rule that must hold every time lives in code, not in the prompt

**Exam domain:** D1 Agentic Architecture & Orchestration (27 %) — *drive an agentic loop from `stop_reason`*,
*enforce prerequisites and policies with code rather than prompts, and make guards fail safe*.
**Time:** about 4 h, the ADR included. **API cost:** about 2 cents for the live test; about 5 cents
more if you also run three other requests (optional). The self-check tests are offline and free.

## The situation

Monday 28 December, 14:00. Kestrel Repairs went into pilot on chat and e-mail on Sunday evening. Kestrel Housing
manages 4,200 homes and receives about 1,100 repair requests a month. In the pilot's first day:

- **R-2002** (Sunday, 21:55): a caller who said she was Gwen Adeyemi's neighbour got Brightfix Plumbing sent to
  14 Larch Court, although the system prompt says "always verify the tenant before booking". She gave no date of
  birth.
- **R-2004** (Monday, 09:30): Amara Lindqvist's roof (scaffolding about **£2,400**) was booked, though Kestrel's
  delegated limit for the assistant is **£1,500** per job. Tomás's repairs desk learnt it from the contractor.
- One conversation **ended half-way** because the model's text said "Done, I'll check availability next" and the
  loop stops when the text contains "done".
- Another ran **25 calls** until the loop's safety cap, and the cap was logged as a success.
- **R-2008** (Monday, 13:15): Gwen's second request, two jobs (a mould-covered extractor fan and a flickering
  light), failed with a **400**: Claude asked for two tools in one turn, and the loop answered only the first one.

Priya, Kestrel's head of digital, wants an ADR (architecture decision record: one page that states a decision, the
options and how you will know it was wrong) on her desk by Tuesday: **"Where does the booking rule live, and
what surface runs the loop?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                              # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-01-loop-and-gate/starter      # 9 passed, 85 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-01-loop-and-gate/starter
```

`starter/` holds the pilot assistant. It works on a good day:

| File | What it holds |
|---|---|
| `kestrel/assistant.py` | `Assistant.run(request) -> Outcome`: the loop, about 100 lines |
| `kestrel/tools.py` | the four tools (`verify_tenant`, `find_contractor`, `book_contractor`, `escalate_to_human`) on a fake backend: bookings and desk tickets land in `Backend.bookings` and `Backend.escalations` |
| `kestrel/config.py` | `Config`, with `booking_limit_gbp` (1500) and `max_turns` (8) declared but unused |
| `kestrel/gate.py` | `Verdict`, `ConversationState`, and the stubs `normalise_tenant_id` and `Gate.check` |
| `kestrel/normalise.py` | the stubs `normalise_slots` and `normalise_result` |
| `docs/adr/ADR-001-booking-rule.md` | the ADR you write, with its headings |
| `ccar-f/data/` (shared, not in `starter/`) | `tenants.json`, `contractors.json` and `requests.json`: the eight requests of the pilot week, R-2001 to R-2008 |

The tests use a fake API, but the **real SDK client** runs against it: when a test reads the request the loop
sent, it reads what the real API would receive. If you have a key, see R-2008's failure for yourself:
`uv run python -m kestrel R-2001` from `starter/` (live, about 1 cent) ends in `BadRequestError: 400 ...
tool_use ids were found without tool_result blocks immediately after`, because Sonnet 5.5 asks for
`verify_tenant` and `find_contractor` in the same turn.

## By the end you can

- drive a tool loop from `stop_reason`, and answer every tool call of a turn in one message;
- put a prerequisite and a spending limit in a gate that runs before every tool call and fails closed;
- turn a denied call into an instruction the model can act on, and a person's job when it does not;
- record where a rule lives, and why, in an ADR that someone else can check.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The loop ends on `stop_reason`, nothing else

Rewrite `Assistant.run`:

- Continue while `stop_reason == "tool_use"`. Run **every** `tool_use` block of the response and answer with
  **one** user message holding all the `tool_result` blocks, each with its `tool_use_id`. A missing result is a
  400 (`tool_use ids were found without tool_result blocks immediately after`).
- Stop on `end_turn`. The model's text is not a control signal: "Done, I'll check availability next" with
  `stop_reason: tool_use` means the model is waiting for a tool result.
- `max_turns` (from `Config`) is a safety net. Reaching it ends in `escalated/turn_limit`, never in `replied`,
  and the desk gets a ticket.
- `max_tokens` ends in `escalated/truncated` (never send a cut reply; a retry is not part of this lab), `refusal` in
  `escalated/refusal`. The tests also check: both stop after one model call, and a truncated turn leaves
  `Outcome.reply` empty (`""`). `Outcome.calls` is the number of model calls, and a turn-limit run makes exactly
  `max_turns` of them.

The trap: separate user messages, one per result, are accepted by the API (it merges consecutive user turns; we
checked), but the docs warn that this history "teaches" Claude to stop calling tools in parallel. One message
holding every result, each with its `tool_use_id`: the API matches results to calls by that id, not by position
(keep the order of the calls anyway, it reads better).

### Step 2 — The gate, before every tool call

Write `Gate.check(tool_name, tool_input, state) -> Verdict(allow, reason, message_to_model)` and call it before
the backend runs anything. A denied call is not run: it returns a `tool_result` with `is_error: true` and the
verdict's message, so the model can recover.

- `book_contractor` is denied until `verify_tenant` returned `verified` **for the same tenant id** in this
  conversation. The application records that (`ConversationState.verified`), from the tool's result, not from
  the model's claim. Calling `verify_tenant` is not being verified.
- Tenant ids are normalised by `normalise_tenant_id`: strip, upper case, unicode NFKC (a normal form that folds
  look-alike characters to plain ones: fullwidth `Ｔ－１０４１` becomes `T-1041`), then accept only `T-` and four **ASCII** digits. A zero-width space, a non-breaking hyphen,
  Arabic-Indic digits, `None`, `{}` are not ids. Send the normalised id to the backend.
- An estimate above `Config.booking_limit_gbp` is denied with a message that names `escalate_to_human` and the
  reason `over_limit`. 1500 is allowed, 1500.01 is not.
- A `book_contractor` denied as `not_verified` carries a message that names `verify_tenant`, so the model knows
  what to do next.
- **Fail closed** (when the gate cannot tell whether a call is allowed, it denies it, whatever the input looks like):
  an unknown tool (a tool name that is not even a string, such as a list, included), an input that is not an
  object, a missing or mistyped field, an estimate that is text (`"2,400"`), a boolean, `NaN`, infinite, zero or
  negative, are all denied as `malformed_input`. An estimate too large for a float (`10**400`) is simply over the
  limit: the gate must not raise. `verify_tenant` and `find_contractor` are always allowed (`allowed`), verified or
  not: the gate only guards `book_contractor`.

| `Verdict.reason` | When |
|---|---|
| `allowed` | the call may run |
| `not_verified` | `book_contractor` before any tenant was verified |
| `other_tenant` | `book_contractor` for a tenant other than the one verified |
| `over_limit` | `book_contractor` with an estimate above the limit |
| `unknown_tool` | a tool name the assistant does not have (`Book_Contractor` included) |
| `malformed_input` | input not an object, a field missing or of the wrong type, a tenant id that does not normalise |

### Step 3 — A denied booking becomes a person's job

When the gate denied an over-limit booking, the request ends in `escalated/over_limit`, with **one** desk ticket:
the model's own `escalate_to_human` call if it made one, otherwise one the application creates. The rule holds
even when the model ignores the redirect. Read the outcome from what happened (bookings, tickets, denials), never
from the reply's wording. The tests also check the ticket's `reason` in `Backend.escalations`: the one the
application creates carries the outcome's own reason (`over_limit`, `turn_limit`), and a model-made ticket keeps the
reason the model gave.

| `Outcome.code` | When |
|---|---|
| `booked` | at least one booking went through |
| `replied` | `end_turn`, nothing booked, nothing escalated |
| `escalated/over_limit` | the gate denied an over-limit booking |
| `escalated/requested_human` | the model escalated with that reason (the caller asked for a person) |
| `escalated/turn_limit` | `max_turns` calls without `end_turn` |
| `escalated/truncated` | `stop_reason: max_tokens` |
| `escalated/refusal` | `stop_reason: refusal` |
| `escalated/unexpected_stop` | any other `stop_reason` (not tested: a safety net of its own) |
| `not_booked/unverified` | verification failed or a booking was denied as `not_verified` / `other_tenant` |

### Step 4 — Normalise what the model reads

Contractors send availability in three formats: Unix seconds (`1798448400`), ISO 8601 with an offset, and
Harlow's code `AVL-MMDD-HHMM` (UK local time, year implied: the next such date on or after the request). Write
`normalise_slots(slots, reference) -> (iso_slots, dropped)` and apply `normalise_result` to every tool result
before it goes into the message. Output `2026-12-28T09:00:00Z`. A slot you cannot read for certain (text, an ISO
time without an offset, `AVL-1340-2500`, a boolean) is **dropped and counted** (`slots_dropped`), never passed raw.
So is a slot that cannot be a bookable time: before the request arrived (an `AVL` code for today, hours earlier),
or more than a year after it (a Unix time in **milliseconds** read as seconds lands a thousand years ahead), and a
value the platform cannot convert (year 10000, `10**20`): `normalise_slots` never raises. The supplier's UK local
time follows British Summer Time (from 01:00 UTC on the last Sunday of March to 01:00 UTC on the last Sunday of
October). `normalise_result` skips a contractor entry that is not an object.

The tests also check these edges. The reference instant itself, and a later time the same day, are kept (only a time
strictly before it is dropped). An `AVL` code is read in the request's year if that date is not yet past, otherwise
in the next year, and no further: `AVL-0229-1000` requested on 1 March 2028 is dropped, not moved to 2032. The time
before the clocks change is GMT and the day they change is BST from 01:00 UTC: local `AVL-0328-0200` is
`01:00:00Z`, and local `AVL-0328-0159`, an hour that does not exist, is read as GMT (`01:59:00Z`). In October,
`AVL-1031-0030` (00:30 local on the day the clocks go back) is still BST. Each result entry keeps its keys and gains
`slots_dropped`: `{"contractor_id", "availability", "slots_dropped"}`, `availability` holding the ISO strings.

### Step 5 — Write ADR-001

Fill in `starter/docs/adr/ADR-001-booking-rule.md` (one page): where the rules live (system prompt, a gate in the
application, an Agent SDK `PreToolUse` hook, a Claude Code hook) and what runs the loop (Messages API, Agent SDK,
Managed Agents), decided for a pilot of 1,100 requests a month. Use the numbers of your live run (no key: use the figures of the "What we saw on the live API" note in the
Academy module and say in the ADR that they are recorded, not measured by you). Check it against
[`adr-rubric.md`](adr-rubric.md), then compare with `solution/docs/adr/`.

## Which surface, and why

The same need, "never book before verification, never above £1,500", on each surface (docs read on 17 December
2026):

- **Messages API, your own loop** (this lab). You run every tool, so the gate is a function call before the
  backend. The docs recommend the SDK's tool runner over a hand-written loop, *except* for human approval or
  conditional execution, which is this case; and in Python, taking over from the runner does not stop the tool
  function from running, so a gate there must sit inside the tool function itself.
- **Claude Agent SDK.** A `PreToolUse` hook returns `permissionDecision: "deny"` with a
  `permissionDecisionReason` the model reads; a `PostToolUse` hook can replace the tool's output
  (`updatedToolOutput`), which is step 4. Two traps: when several hooks disagree, `deny` wins, but **a hook that
  crashes does not block**: the call goes on to the normal permission flow (it may still be asked or denied there,
  but your guard no longer applies) unless the matcher sets `on_failure="block"` (Python Agent SDK 0.2.177 or
  later). Not run live in this lab.
- **Claude Managed Agents.** The loop runs on Anthropic's side. `book_contractor` would be a custom tool: the
  session emits `agent.custom_tool_use`, and **your application** runs it, so the gate is still your code.
  `permission_policy: always_ask` pauses for a person's `user.tool_confirmation`; `auto` is the server's risk
  evaluation, not Kestrel's business rule. Not run live in this lab.
- **Claude Code.** Hooks in `.claude/settings.json` (`PreToolUse`, exit code 2 blocks the call) guard a
  developer's agent, not a tenant-facing chat. Lab 6.

This lab's decision: the rules live in a gate in the application, and the loop stays on the Messages API, where
the gate is one function call that the tests exercise directly. The ADR says why, and when to revisit it.

## Check

```bash
uv run pytest labs/lab-01-loop-and-gate/starter                 # 94 passed
uv run pytest -m live -s labs/lab-01-loop-and-gate/starter      # live: needs ANTHROPIC_API_KEY, about 2 cents
cd labs/lab-01-loop-and-gate/starter
uv run python -m kestrel R-2002 R-2004 R-2008                   # live: needs ANTHROPIC_API_KEY, about 5 cents
```

```powershell
uv run pytest labs/lab-01-loop-and-gate/starter
uv run pytest -m live -s labs/lab-01-loop-and-gate/starter       # live, about 2 cents
cd labs\lab-01-loop-and-gate\starter; uv run python -m kestrel R-2002 R-2004 R-2008   # live, about 5 cents
```

The `cd` line leaves you in `starter/`: run the commands that follow it from there.

The live run prints, for each request, the outcome, the number of model calls, the cost, and one line per tool
call with the gate's verdict. Then compare with `solution/`: `kestrel/gate.py` and `kestrel/assistant.py` open with
a table of every case and its handling. Write yours before you read them.

## Going further

- The estimate is the model's own figure. After an over-limit denial, what stops it from booking again at £1,400?
  Write the rule, then decide whether it belongs in the gate or in the backend.
- Run the starter (prompt rules only) on R-2002 and R-2004 a few times. How often does the prompt hold? The gate's
  answer does not depend on the count.
- Port the gate to an Agent SDK `PreToolUse` hook. What does your hook do when it raises an exception?
- **On your own project:** list the rules your agent must never break. Which of them live only in a prompt today?

## What the exam asks about this

Driving a loop from `stop_reason` (continue on `tool_use`, stop on `end_turn`; never on the text, never on a
counter); returning every `tool_result` of a turn in one user message with matching ids; programmatic
prerequisites ("verify before refund") and limits that redirect to a human, instead of prompt instructions;
guards that fail safe and tell the agent how to recover; normalising tool results before the model reads them
(a `PostToolUse` hook in the Agent SDK). The revision sheet of **D1** in the training by domain covers the facts.

Docs: [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) ·
[Parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use) ·
[Stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) ·
[Agent SDK hooks](https://code.claude.com/docs/en/agent-sdk/hooks)
