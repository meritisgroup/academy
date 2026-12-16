# Lab 7 — Durable multi-agent: a claim survives a restart, and no one promises money a person has not approved

**Exam domain:** D1 Advanced Agent Architecture and Orchestration (17 %) — *multi-agent orchestration*, *durable
execution and state management*, *architecture selection*.
**Time:** about half a day. **API cost:** about 3 cents for the live test, about 2 cents per claim with
`python -m fernbrook.claims` (the self-check tests are offline).

## The situation

Monday 25 January. Since lab 6, the agent answers every ticket, and damage claims such as `T-1002` now get more than
a reply. For each claim, Fernbrook wants three things: the shipment and the photos checked against the account
record, a claim file for the claims team, and a support lead's approval before the customer is promised any credit.
A claim takes six model calls over six steps and, when there is a credit, hours of waiting for a person.

Last Thursday a worker pod restarted in the middle of a claim. The queue delivered the ticket again and the runner
started it from scratch: **11 model calls instead of 6**, **two e-mails** to the claims team for the same two crushed
boxes, and the approval Irene Moss, the support lead, had granted an hour earlier was **gone**: it lived in the memory of
the pod that died. She approved it a second time the next morning.

Nadia, Fernbrook's on-call engineer: "Every process can die. I need a claim to pick up where it stopped, on whichever
pod gets it, without e-mailing anyone twice. And Irene should approve once."

Your job: split the claim between a supervisor and workers that see only what they need, make every step durable,
and make the approval a state, not a memory.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv run pytest labs/lab-07-multi-agent/starter          # 200 passed, 29 failed: your to-do list
```

`starter/` is lab 6's solution, plus last week's claims runner and what this lab needs:

| File | What it holds |
|---|---|
| `fernbrook/claims.py` | last week's runner: sequential, in memory, every worker on the primary model with every tool and the whole ticket. Given and kept: the prompts, the JSON schemas, the typed results (`ShipmentCheck`, `ClaimDraft`), the credit rule (`credit_proposal`), the reply's facts, the model calls. TODO: `is_claim`, `worker_brief`, `claim_file`, and the orchestration in `ClaimRunner` |
| `fernbrook/state.py` | `Store` and `DurableOutbox`: stubs that keep nothing |
| `Config` | `state_file`, `checker_model`, `drafter_model`, `worker_turns` (declared; the runner ignores most of them) |
| `data/claims.json` (in `ccdv-p/data/`, shared by all labs) | when each claim ticket was received, the photos attached to it, the transport price of each shipment |

`ClaimRunner(fault=...)` calls `fault(step)` after a step's work and before its checkpoint: the tests raise there to
kill the pod at the worst moment, then build a second runner on the same SQLite file. `tests/fakes.py` now has
`ByRole`: one script per role, read from the first line of the system prompt, because workers that run in parallel
would consume one shared script in any order.

Words this lab uses. **At-least-once**: a step may run more than once after a crash, so nothing is lost;
**at-most-once**: a step never runs twice, so something may be lost. **Idempotent**: doing it twice has the effect of
doing it once (an e-mail sent under a key the outbox has already delivered). **Outbox**: a table that records each
e-mail under its key before it is delivered, and whether it was. **Lease**: "this is mine until <time>": a pod claims
a key with one atomic `UPDATE`, and if it dies, the claim expires and the next pod takes over. **Checkpoint**: a
step's result saved, so a resume skips the step.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A supervisor, and workers that see only their brief

First decide where multi-agent does **not** belong. Lab 6's agent answers a delay, an invoice or a customs question in
one conversation and one or two calls; a supervisor would only add calls and latency. A damage claim is different:
two pieces of work that do not depend on each other, an e-mail that must not go twice, and a person to wait for.
Write `is_claim` as a rule that costs nothing and that a test can check; keep every other ticket on `SupportAgent`.

Then the claim itself:

- **The supervisor plans** (given): one structured output, the shipment and one brief per worker. No forced tool
  call: Sonnet 5.5 and Opus 5.5 reject `tool_choice` `any` or `tool`.
- **Each worker gets its own context:** its own system prompt, its own model (`checker_model`, `drafter_model`), only
  its tools (the checker `lookup_customer`, the drafter `search_kb`), and a brief with only what it needs
  (`worker_brief`): the checker the account, the shipment and the photo list; the drafter the customer's words.
  Neither sees the supervisor's conversation nor the other's output.
- **Run them in parallel** (a thread pool around the one SDK client, or `AsyncAnthropic` with `asyncio.gather`), and
  merge their typed results **in code** (`claim_file`): the claims e-mail, and the credit amount from the checker's
  numbers.

Traps:

- **The whole ticket for everyone.** A worker that sees everything reads tokens it does not need, and whatever is
  written in the ticket can steer it. The brief is the worker's whole world: write it as if for a contractor.
- **Free text the supervisor must parse.** A worker returns a JSON schema result that builds a dataclass, or nothing.
  Even then, a free `string` field invites prose: on the live API Haiku 5.5 wrote 47 words into `status`. Use an
  `enum` where the values are known.
- **A model that sets an amount.** The credit is the transport price times damaged boxes over shipped boxes: code
  computes it from typed fields. The model reports the boxes, and code checks them before they become money:
  `0 < damaged <= total`, the shipment belongs to the ticket's account, the counts match the CRM note, and the
  delivery date comes from the CRM record (`delivered_on()`), not from what the checker wrote. A claim whose numbers do
  not hold up is `escalated` (`check:<problem>`) before anything is sent.
- **One failed worker throws away the other.** Keep each worker's result as it lands; a worker that fails ends the
  run `deferred`, and the resume runs that worker only.

### Step 2 — Checkpoints, an outbox that remembers, and a model change

Write `state.py` with `sqlite3`. A run keeps its ticket (any pod resumes it from the id alone), and every step ends
with a checkpoint: its output and the model id the API answered with. `run` on a ticket that already has a run
resumes it; `resume` skips every step that has a checkpoint and calls no model for it.

A step with a side effect can still be replayed: the pod dies after the e-mail went out, before the checkpoint. Send
through `DurableOutbox.send(key, ...)` with a key that names the effect (`T-1002:claim_email`), recorded before
delivery and marked after it. A replay finds the key delivered and sends nothing.

Then change the model under a waiting run (`primary_model`): the next step runs on the new model, the checkpoints
say which model made what.

Traps:

- **Testing only crashes between steps.** The bad crash is inside a step, after its effect and before its
  checkpoint. That is where `fault` fires.
- **A key that changes on replay.** A timestamp, an attempt number or a random id in the key makes every replay a new
  e-mail. The key is the ticket and the step.
- **At most once by accident.** Marking the e-mail sent before delivering it loses it if the pod dies in between.
  Record, deliver, mark: a crash between the last two sends it again under the same key, which the mail system can
  drop. Choose the window you can live with, and know which one you have.
- **Checkpointing a conversation.** A transcript holds the model's thinking blocks and is tied to the model that
  wrote it; a checkpoint holds a step's result. After a model change, the next step starts its own conversation.
- **Workers writing to SQLite from their threads.** Let the threads call the model and return; the runner saves.
- **Two pods, one key.** "Look up the key, deliver, mark" lets both pods see it undelivered and both deliver. Claim the
  key with `UPDATE outbox SET delivered = 2 ... WHERE key = ? AND delivered = 0` and deliver only if one row changed;
  a claim older than the lease (60 s) is taken over. `save` returns the checkpoint that is in the table, so the pod that
  lost the race carries on with the winner's output, not its own.
- **A terminal run run again.** A ticket a person already has (`escalated`) must not call a model when the queue
  delivers it again.

### Step 3 — A person approves the money, once

A credit to promise stops the run: `awaiting_approval`, saved with the proposal. `run` and `resume` return at once;
nothing waits in a thread. `resume(ticket_id, Approval(approved, by))`, on any pod, saves the decision before anything
else runs and goes on. A rejected credit leads to a reply without it: the reply writer is never told about it, and
a gate in code holds back a reply that promises one anyway (lab 4's `credit_promise` grader works as a gate).

Traps:

- **Waiting for a person in a thread.** A pod restart loses it, and a person answers in hours. The wait is a row in a
  table.
- **The approval in memory.** That is last week's incident.
- **Approving one thing and sending another.** The decision binds to the proposal the person saw: the reply uses the
  stored proposal, not a new draft. The first decision stands.
- **Trusting the prompt.** The writer's prompt says "no credit without approval". The code makes sure, and also that
  an approved reply states only the approved amount (`wrong_amount`).

### Check

```bash
uv run pytest labs/lab-07-multi-agent/solution                 # 229 passed (the starter, once your steps work)
uv run pytest -m live labs/lab-07-multi-agent/starter          # live: needs ANTHROPIC_API_KEY, about 3 cents
cd labs/lab-07-multi-agent/starter                             # then, live (needs ANTHROPIC_API_KEY, about 2 cents a claim):
uv run python -m fernbrook.claims T-1002 --crash-after claim_email   # dies after the claims e-mail
uv run python -m fernbrook.claims T-1002                       # resumes: no model call before the approval
uv run python -m fernbrook.claims T-1002 --approve "Irene"     # the support lead decides; the reply goes out
```

From inside the lab folder, `uv` finds `ccdv-p/.venv` by searching upwards through the parent folders; if it does not,
activate that venv first (`source .venv/Scripts/activate`, or `.venv\Scripts\Activate.ps1` in PowerShell).

The state lives in `fernbrook-claims.sqlite` (`FERNBROOK_STATE_FILE`); delete it to start over. Then compare with
`solution/`. `claims.py` and `state.py` open with the idea in a diagram and a table: write yours before you read them.

What the live API showed when this lab was written (16 December 2026, `T-1002`, `effort: low`):

| Run | Model calls | Cost | What happened |
|---|---|---|---|
| plan, both workers, claims e-mail | 5 | $0.0141 | stopped `awaiting_approval`, credit EUR 140.00 proposed |
| approved, reply | 1 | $0.0068 | reply sent, citing the claims procedure, the credit in the approved terms |
| same ticket delivered again | 0 | $0 | nothing redone, nothing sent |
| crash after the claims e-mail, then resume | 5, then 0 | $0.0145 | one claims e-mail; the resume made no call before the approval |
| approved, reply on Opus 5.5 | 1 | $0.0130 | checkpoints: plan and drafter on Sonnet 5.5, checker on Haiku 5.5, reply on Opus 5.5 |

- **Resume.** Without checkpoints, the crash costs the whole claim again: 11 calls instead of 6. With them, the
  resume made no model call; the five calls before the crash were not repeated.
- **Parallel workers.** 4.7 s and 5.8 s for both workers in parallel, 6.9 s and 6.6 s one after the other (the
  checker 3.2 to 3.4 s, the drafter 3.1 to 3.8 s): the gain is bounded by the slower worker. The first run with a new
  schema also pays its compilation.
- **Structured output with tools.** `output_config.format` with a JSON schema and `strict` tools worked on Haiku 5.5
  and Sonnet 5.5, across a tool round trip. The documentation says the API returns a 400 when citations are enabled
  together with `output_config.format`. A `document` block with `citations` enabled does return that 400 ("Citations
  cannot be enabled when output format is set"). Citable `search_result` blocks, in a tool result or at the top of a
  user message, are not rejected: the API accepted them and answered with plain JSON, without citations. The reply writer, without a schema, cites.
- **What the models wrote.** Given a free `status` string, Haiku 5.5 wrote a 47-word paragraph about what it could
  not see in the photos; the enum fixed it. The checker found the missing photo (contents of box 11) from the file
  names. Opus 5.5 added, unprompted, that the claims team still decides on the claim.
- All the live runs for this lab cost about $0.10.

## Going further

- **Build or buy.** This lab builds durability by hand: one SQLite file, 130 lines of state, and every failure mode
  is yours to find and test. Claude Managed Agents sells it as a service: the agent loop runs on Anthropic's
  orchestration layer, a session keeps its event history on the server and goes `rescheduling` after a retryable
  error, a multiagent session gives each worker its own context-isolated thread with its own model, prompt and
  tools, and a tool with the `always_ask` permission pauses the session (`requires_action`) until a
  `user.tool_confirmation` arrives. Agents are versioned and a session pins its version, which answers part of the
  model-change question. What stays yours either way: the idempotency of your own side effects (a custom tool runs in
  your code), the business rules, the screen where a person approves. It is in beta, sessions run in a container,
  and a session's cost includes its running time. The Claude Agent SDK is the other way to buy less: Claude Code's
  agent loop and subagents as a library, in a process you operate (it runs the Claude Code binary); the process, and
  what survives it, stay yours.
- **Two pods, one claim.** Nothing stops two pods from resuming the same ticket at once. Add a lease to the `runs`
  row (owner, expiry), taken in a transaction before any step.
- **The approvals screen.** `SELECT * FROM approvals WHERE approved IS NULL` is Irene's inbox. Add an expiry: a
  credit nobody decided on in two days goes back to the claims team without a promise.
- **Measure the alternative.** Run `T-1002` through lab 6's `SupportAgent` and compare calls, cost and what each
  version sends. Multi-agent has to earn its calls.

## What the exam asks about this

Choosing between a single agent, a workflow and multi-agent, and justifying it by the shape of the work; supervisor
and worker patterns, context isolation and explicit briefs, parallel fan-out and merging typed results; durable
execution: checkpointing at step boundaries, resuming without repeating work, idempotent side effects (idempotency
keys, outbox), at-least-once against at-most-once; human-in-the-loop approvals as persisted state that survives a
restart; surviving a model version change (results, not conversations, in checkpoints; model ids recorded); managed
sessions against a self-built runtime.
