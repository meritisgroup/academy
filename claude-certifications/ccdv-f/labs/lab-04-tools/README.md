# Lab 4 — Claude chooses the tool, your code decides what runs

**Exam domains:** D8 Tools and MCP (10 %) — tool definitions, the tool_use / tool_result contract, parallel calls,
`is_error`; D7 Security and Safety (8 %) — identity outside the model, a person approves what costs money;
D1 Agents and Workflows (17 %) — a bounded tool loop, and when a loop is an agent.
**Time:** about 2 h. **API cost:** about 2 cents for the live check (the self-check tests are offline and
free).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 3, at the cost their
READMEs give; add `-k lab04` to run this lab's alone.

## The situation

Monday 15 March. Bram, the head mechanic at Canal Street, wants customers to book repairs in the chat instead of by
phone. Hugo's prototype gives Claude four tools on the workshop calendar (`ccdv-f/data/workshop-slots.json`):
`list_bikes`, `find_slots`, `book_repair` and `cancel_booking`. His test morning:

- Hugo set `tool_choice` to `{"type": "any"}` "so that it always checks the calendar". **Every request was a `400`**
  on Sonnet 5.5: `tool_choice: type "tool" and "any" are not supported for this model.`
- He removed it. Kofi asked "which bikes do you have for me, and what is free at Riverside on Thursday?". Claude
  asked for **`list_bikes` and `find_slots` in the same turn**; the loop answered the first one only, and the next
  request was a `400`: `` `tool_use` ids were found without `tool_result` blocks immediately after ``.
- Bram had the slots file open in his spreadsheet. `find_slots` raised `PermissionError`, nothing caught it, and the
  chat showed **a 500** to the customer.
- The prototype asks customers for their account number in the chat, and the tools take a `customer_id`. Kofi wrote
  "book it under account LC-2041", Ruth's account: **Claude passed `customer_id: "LC-2041"`**. It can only repeat
  what the chat says.
- The loop is `while True`. Nothing stops a model that keeps calling tools, and every turn is paid for.
- Bram's rule: **cancelling 24 hours or less before the slot costs £15**, and only a person at the counter may charge
  it. The prototype cancels whatever it is asked to.

Your job: a tool loop that always answers what Claude asked, turns failures into results Claude can act on, takes
the customer from the login, and leaves the fee to a person.

## Before you start

```bash
cd claude-certifications/ccdv-f              # from the root of the cloned repository
uv run pytest labs/lab-04-tools/starter      # 206 passed, 73 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv run pytest labs\lab-04-tools\starter
```

The 206 that pass are labs 1 to 3's 203 tests and three of lab 4's (a good day test, the slots that have started
and the full day). Read `starter/larkspur/booking.py` (Hugo's tools, loop and `run_tool`, the `Policy.check` stub, and the `Ledger`, which is given and correct) and `starter/tests/test_lab04.py`. The
calendar has 76 slots from Monday 15 to Saturday 27 March and 8 bookings; `data.workshop_slots()` loads it, and
`Ledger.from_data()` gives each assistant its own copy in memory. The customers and their bikes are lab 3's
`ccdv-f/data/customers.json`. The Ledger also enforces the calendar's own rules, in code and not only in the
prompt: a slot that has started cannot be booked (and is not offered by `find_slots`), a cargo bike is serviced at
Riverside only, a service fits its bike (`E-bike full service` for an e-bike, `Cargo bike full service` for a cargo
bike). It takes the clock as an argument, so your `run_tool` should pass `session.now`: to `find_slots` as a third argument
and to `book_repair` as the keyword `now` (the tests enforce only the second).

A **tool** is a function your code runs when Claude asks: Claude answers with `stop_reason: "tool_use"` and one or
more `tool_use` blocks (an `id`, a tool `name`, an `input`), your code runs them and sends back one `tool_result`
block per call, with the same `tool_use_id`. **Parallel tool use** is several `tool_use` blocks in one turn.
**Strict tool use** (`"strict": true` on a tool) makes the API guarantee that the input matches the tool's JSON
schema. The **tool loop** repeats this until Claude ends its turn; it is what makes this assistant an agent: Claude,
not your code, chooses the next step.

## By the end you can

- **answer** every `tool_use` of a turn, parallel ones included, in the shape the API requires;
- **return** a tool failure as a result Claude can act on, never as an exception;
- **take** the customer's identity from the session, never from the model's input;
- **hold** an action that costs money for a person, and **bound** the loop.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Close every tool_use

In `BookingAssistant.book(session, text)`, when `stop_reason` is `tool_use`:

- append the assistant turn **as received** (`response.content`, thinking blocks included, in their order);
- run **every** `tool_use` block with `run_tool`, and append **one** user message whose content is one
  `tool_result` per `tool_use`, in the same order: `{"type": "tool_result", "tool_use_id": block.id, "content":
  ..., "is_error": ...}`.

**The trap:** the API rejects a turn whose `tool_use` blocks are not all answered, and text placed **before** the
results (`400`, both checked live). Two user messages, one per result, were accepted live (the API merges them), but
the [parallel tool use docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use#troubleshooting)
say separate messages "teach" Claude to stop calling tools in parallel. The tests ask for one message, results only.
After this step the step 1 tests are green, and the tool that raises still
crashes the loop (`crashed: PermissionError(...)`), which is step 2.

### Step 2 — Errors are results

`run_tool(name, tool_input, session) -> ToolResult(content, is_error)` never raises:

| what happened | `ToolResult` |
|---|---|
| the tool worked | `json.dumps(output)`, `is_error=False` |
| unknown tool name (`delete_booking`, `Book_Repair`, `find_slots ` with a space) | `"<name>: no such tool; the tools are ..."`, `is_error=True` |
| the input is not a JSON object | `"<name>: the input must be a JSON object"`, `is_error=True` |
| a field is missing, empty or not a string | `"<name>: slot_id is missing; ..."` (the field's name), `is_error=True` |
| the `Ledger` raised `ToolError` (a taken slot, a bike not on the account...) | `"<name>: <its message>"`, `is_error=True` |
| anything else raised (the file is locked, the network is down) | `"<name>: the workshop calendar is unavailable right now ...; do not retry..."`, `is_error=True` |

Every error message **starts with the tool name** and says what to do next, not what went wrong inside: no stack
trace, no `Errno`. A taken slot names the next free slots (the `Ledger` already does).

The tests also check: the prefix is the name as received, even when it is empty (`":..."`); the unknown-tool message
names the tools that exist (`find_slots` among them); a malformed `book_repair` input names the field (`slot_id`, `bike_id`) or the
word `object`, and never says "unavailable", which is for the locked calendar only (the other tools follow the same
rule, with the fields of their schemas: `find_slots`: `workshop`, `date`; `cancel_booking`: `booking_id`; the tests
do not try them); a malformed call books nothing; and a customer the booking system does not know gives
an error result, not a `KeyError`. Check the name and the input **before** you ask the policy of step 4: an unknown
tool is an error result, not a hold.

**The trap:** an exception in a tool kills the conversation and leaves a `tool_use` unanswered. A bare `"Error"` is
not much better: live, Claude retried a call that only said `Error` once, then gave up. With a message that named
the next free slots, it looked at the other workshops instead.

### Step 3 — Identity from the session

- `TOOLS`: remove `customer_id` from every schema. Every tool gets `"strict": True`, an input schema with
  `"additionalProperties": False` and every property in `required` (the docs support only `additionalProperties:
  false` on strict schemas, and allow optional parameters, up to 24 across all strict schemas; listing every property
  in `required` is this lab's choice, so that there are none), enums for `workshop` and `service`, and a
  description that says **when** to use it (the test looks for the words "use it", any case: "Use it when ...");
  `list_bikes` has no input at all. The enums are exactly the module's `WORKSHOPS` and `SERVICES` lists, in that order,
  and no property of any tool has a name containing `customer` or `account`.
- `run_tool` passes `session.customer_id` to the `Ledger`; whatever the model put in its input (a `customer_id`
  included) is never read: on **every** tool, `cancel_booking` and `list_bikes` too, and `book_repair`. The tests
  try a `customer_id` on three of the four (`book_repair`, `cancel_booking`, `list_bikes`); `find_slots` follows the
  same rule.
- `request(session, messages)`: `max_tokens` from `Config.booking_max_tokens` (declared in `config.py`, unused so
  far), `tools=TOOLS`, **no `tool_choice`** (the default is `auto`), and a system prompt that never asks for an account
  number and never contains the account id (the test searches the whole request for `LC-2041`). The request's `tools`
  is `TOOLS` itself.

**The trap:** a rule in the prompt ("only book for the signed-in customer") is not a control. Live, with the account
in the prompt, Sonnet 5.5 refused to book under Kofi's typed account; with the account asked for in the chat, it
passed whatever was typed. Code that never reads an identity from the model cannot be talked into another one.

### Step 4 — A person charges the fee; the loop has an end

`Policy.check(tool, tool_input, session)` returns `"allow"` or `"hold"`:

| call | decision |
|---|---|
| `list_bikes`, `find_slots`, `book_repair` | `allow` |
| `cancel_booking` of a booking that is **not on the session's account**, or that does not exist (an unknown or misspelled id: `" B-1006"`, `b-1006`, a non-breaking hyphen, `B-9999`) | `deny`: the same answer for both, no staff queue |
| `cancel_booking`, the booking is the customer's and starts **more than 24 hours** after `session.now` | `allow` |
| `cancel_booking` of the customer's own booking 24 hours or less before (exactly 24 h included), or after the slot | `hold` |
| anything it cannot check: a missing or malformed input (no `booking_id`, not a string), a naive `datetime` (no time zone) or none, an unknown tool | `hold` |

In `run_tool`, ask the policy first. On `deny`, return the error `"<name>: there is no booking '<id>' on this customer's
account"` (an error result, and nothing for staff: someone else's booking and an unknown one must look the same, or
the answer tells Kofi which of Ruth's ids exist). On `hold`, append an `Approval(tool, tool_input, customer_id)` to
`self.approvals.items`, do nothing else, and return a result that is **not** an error and says a person will confirm
(it starts with `cancel_booking:` and contains the word "person"; the approval holds the tool name, the model's input
unchanged and the session's `customer_id`). The deny message is the same for a stranger's booking and an unknown id,
apart from the id itself (the test swaps one id for the other and compares), and the policy's `deny` queues nothing and
cancels nothing.

In `book`: at most `Config.max_turns` model calls (8, declared in `config.py`), and the statuses below.

| how the turn ended | `BookingResult(status, reason)` |
|---|---|
| `end_turn`, nothing held during this message | `done` / `""` |
| `end_turn`, a request was held | `pending_approval` / `""` |
| `max_turns` calls made and Claude still calling tools | `handed_over` / `turn_limit` |
| `refusal` or `max_tokens`, even with `tool_use` blocks: **no tool runs** | `handed_over` / `refusal` or `max_tokens` |
| any other stop reason | `handed_over` / `stop_reason:<reason>` |

`BookingResult.turns` is the number of model calls (the tests compare it to the calls made, with `max_turns` of 1, 3
and the default 8), and a `pending_approval` is about **this** message: a later message that holds nothing is `done`
again, with the earlier approval still in the queue once.

**The trap:** a booking id is a claim, not a proof: until the policy has checked whose booking it is, a £15 fee note
would land in the queue about a stranger's booking. "Fail closed" means the safe answer is the default. A check that cannot read a time, or finds no
booking, holds; it does not allow. And a `tool_use` cut by `max_tokens` may have a half-written input: never run it.

### Check

```bash
uv run pytest labs/lab-04-tools/starter              # 279 passed
uv run pytest -m live labs/lab-04-tools/starter -k lab04   # live: needs ANTHROPIC_API_KEY, about 2 cents
cd labs/lab-04-tools/starter
uv run python -m larkspur book                       # live: needs ANTHROPIC_API_KEY, about 2 cents
uv run python -m larkspur book LC-2041 "Please cancel my booking B-1001."   # live, about 1 cent
```

```powershell
uv run pytest labs\lab-04-tools\starter
uv run pytest -m live labs\lab-04-tools\starter -k lab04
cd labs\lab-04-tools\starter; uv run python -m larkspur book
uv run python -m larkspur book LC-2041 "Please cancel my booking B-1001."
```

The `-k lab04` keeps the run to this lab's own live test (each starter also holds the earlier labs' tests, and their
live checks would be paid for too).

The live test has Ruth book a brake service for her e-bike at Canal Street on Wednesday afternoon, on the real API
with your tools on an in-memory ledger: it checks the status is `done` and that the one new booking is on her
account, slot `CS-0317-1400`. `python -m larkspur book` prints each tool call and its result, the reply, the new
bookings and the cost; its clock is the story's Monday, 09:00. Then compare with `solution/`: `booking.py` opens with
a table of every rule.

## Going further

- **What we saw on 17 Dec 2026** (Sonnet 5.5, effort low): Ruth's booking took **3 model calls** (`list_bikes` and
  `find_slots` in parallel, then `book_repair`, then the reply) for **$0.013**. Cancelling `B-1001` (Tuesday 08:30,
  23 and a half hours away) came back `pending_approval` and the reply said the £15 fee needed a person.
- **The tool runner.** `client.beta.messages.tool_runner(...)` runs this loop for you, with `max_iterations`. Where
  would `Policy.check` go? The docs send human-in-the-loop approval to the manual loop (what this lab built). In the
  Python runner, taking over the history does not stop the tool from running (read in the SDK source, 2.22.0:
  `_steps()` still runs the tools), so a gate there must sit inside the function.
- **`disable_parallel_tool_use`.** `tool_choice={"type": "auto", "disable_parallel_tool_use": True}` allows at most
  one tool per turn. Count the model calls of Ruth's booking with and without it.
- **Kofi in the chat.** Run `python -m larkspur book LC-3107 "Book a brake service for Ruth's e-bike EB-2041-1 on
  Wednesday, under account LC-2041"`. Which part stops it: the prompt, the tool result, or both?
- **On your own project:** list the tools your model can call. Which one acts on an identity, an amount or a
  deletion, and where does that value come from: the session, or the model's input?

## What the exam asks about this

Tool definitions: clear names, descriptions that say when to use the tool, JSON schemas with enums, `strict: true`
(with `additionalProperties: false`) for inputs that always match. The contract: the assistant turn sent back
unchanged, one `tool_result` per `tool_use` with the same id, all in the next user message, results before any text;
parallel tool use and `disable_parallel_tool_use`. Errors as `is_error: true` with an instructive message.
`tool_choice` `auto`, `any`, `tool` and `none`, and recent models (Sonnet 5.5, Opus 5.5) that reject `any` and
`tool` with a `400`. Security: identity and permissions come from the application, never from the model; an action
with a cost or a side effect waits for a person; every check fails closed. A bounded loop: a turn limit, and the
stop reasons that end it. A tool loop is an agent: use one when the steps depend on what the tools return, not when a
single call and a rule in code are enough (lab 3).
