# CCDV-F hands-on labs — plan

Design document for the labs of **Claude Certified Developer – Foundations** (exam code CCDVF, guide v1.1,
7 December 2026). Written 17 December 2026 from the practice exam's "About this practice exam" module (Meritis
Academy formation 877) and the revision sheets of the training by domain (formation 908). Binding rules: the brief
the CCDV-P pilot was built with (`ccdv-p/`, formation 949). This file is for the agents and reviewers who write the
labs; learners read `README.md`.

- **Meritis Academy formation:** 950 — "Hands-on labs — Claude Certified Developer – Foundations (CCDV-F)", draft,
  English, AUTO_EVALUATION, `quizShuffleChoices` true. Welcome module 1745 ("How these labs work"). Lab modules: lab 1 = 1749, lab 2 = 1753, lab 3 = 1757, lab 4 = 1761, lab 5 = 1765, lab 6 = 1769.
- **Code:** `claude-certifications/ccdv-f/`, package `larkspur`, same pins as `ccdv-p` (`anthropic` 2.22.0).

## Exam domains and weights (source: formation 877, module 1395)

| Domain | Weight | Labs that train it |
|---|---|---|
| D1 · Agents and Workflows | 17 % | 3 (routing workflow: one call, then code), 4 (the tool loop) |
| D2 · Applications and Integration | 20 % | 1 (Messages API, errors), 5 (batches, streaming) |
| D3 · Claude Code | 8 % | 6 |
| D4 · Eval, Testing, and Debugging | 10 % | 2 (golden set, code graders), 3 (accuracy against labels) |
| D5 · Model Selection and Optimization | 12 % | 5 |
| D6 · Prompt and Context Engineering | 15 % | 2 (prompt structure), 3 (structured outputs) |
| D7 · Security and Safety | 8 % | 4 (identity in code, human approval), 6 (deny rules, hook) |
| D8 · Tools and MCP | 10 % | 4 |

Foundations level: one clear skill per lab, no fallback models, no circuit breakers, no observability stack. Each
lab is the step a developer meets when they first wire Claude into a small business application.

## The running project

**Larkspur Cycles** (`larkspur-cycles.example`) repairs and rents bicycles from three workshops in the fictional
town of Halloway: *Canal Street*, *Old Market* and *Riverside*. Customers write to the front desk by web chat and
e-mail: opening hours, repair prices, "is my bike ready?", rentals, deposits, complaints. Two people answer them
by hand, and the queue is three days long in spring.

Larkspur hires Meritis to build its first Claude integration: the **desk assistant**. It starts as a chat that
answers from the shop's facts (lab 1), learns to answer from the policies and to say when it does not know (lab 2),
sorts the e-mail inbox into the right queue (lab 3), books repairs with tools (lab 4), gets cheaper and faster
(lab 5), and the code base gets a Claude Code setup the team can trust (lab 6).

Story calendar (fictional): lab 1 Monday 1 March, lab 2 Thursday 4 March, lab 3 Tuesday 9 March, lab 4 Monday 15
March, lab 5 Monday 22 March (the first bill), lab 6 Thursday 25 March.

### The cast (one first name = one job; none reused from CCDV-P)

| Who | Job | Appears in |
|---|---|---|
| **You** | the Meritis consultant who builds the desk assistant | all |
| **Hugo** | Larkspur's only developer; owns the code base, reviews your changes | 1, 3, 6 |
| **Priya** | front-desk manager; owns the shop policies, labels the test questions and e-mails | 2, 3 |
| **Bram** | head mechanic at Canal Street; owns the workshop calendar and repair slots | 4 |
| **Odile** | co-owner; reads the monthly bill and signs off spending | 5 |
| **Ruth Calloway** | customer, commuter with an e-bike (account `LC-2041`) | 1, 2, 4 |
| **Kofi Mensah** | customer, runs Swiftleg Couriers, four cargo bikes (account `LC-3107`) | 1 (conversation C-03), 3, 4, 5 |
| **Dana Whitlock** | customer, tourist renting two bikes for a week | 1, 2 |

## Labs

| N | Slug | Rule (one sentence) | Domain(s), weight | The learner builds | The trap | The starter contains | The tests check | Live check, budget |
|---|---|---|---|---|---|---|---|---|
| 1 | `lab-01-messages` | The API remembers nothing: send the whole conversation, and read how the call ended before you use the text. | D2 (20 %) | `DeskAssistant.reply(conversation_id, text)`: history per conversation, system prompt in `system`, stop-reason handling, typed SDK errors with the SDK's retries, request id and cost per reply | the assistant's own turn is not stored, so "how much is that?" is answered blind; a failed exchange left in the history breaks the next call; a hand-written retry loop on top of the SDK's | an assistant that sends only the last message, pastes the shop facts into the user turn, retries everything 5 times and joins the text without reading `stop_reason`; `Config` with declared-but-unused fields | the requests the fake API received (history, `system`, `max_tokens`), the number of HTTP calls, `Reply.status`/`reason`, the history after a failure, `request_id`, `cost_usd` | two turns of conversation C-01 on Sonnet 5.5, about 1 cent |
| 2 | `lab-02-prompting` | Put the documents in tags, the question last, and give Claude a way to say it does not know; then prove it on a balanced test set. | D6 (15 %), D4 (10 %) | `build_request(question)`: policies in `<document>` tags first, question last, reasons stated; code graders `grade(case, answer)`; `run_eval(prompt_version)` with a score per slice (`answerable`, `not_in_policies`) | a test set of answerable questions only scores the prompt that invents at 100 %; an instruction in capitals with no reason; grading by exact string equality | prompt v1 (one system string, question first, "DO NOT MAKE THINGS UP!!!"), stubs `build_request`, `grade`, `run_eval`; shared data `data/policies/*.md` and `data/golden-questions.json` | request structure (tags, order, roles), each grader on recorded answers, the eval's per-slice scores with a fake model that invents | 3 golden questions on Sonnet 5.5, about 2 cents; whole eval optional, about 8 cents |
| 3 | `lab-03-triage` | A schema guarantees the shape; code checks the meaning and decides the route. | D1 (17 %), D6 (15 %), D4 (10 %) | `triage(email)` with `output_config.format` (JSON schema: `category` enum, `bike_id` nullable, `urgency`, `summary`); `validate(triage, customer)`; `route(...)` to a queue; accuracy per category against Priya's labels | prefill `{` → 400 on Sonnet 5.5; "answer in JSON" + `json.loads` crashes on prose; a schema-valid answer naming a bike the customer does not own; building an agent where one call and a routing rule are enough | `triage.py` that asks for JSON in the prompt, prefills `{` and calls `json.loads`; stubs `validate`, `route`, `accuracy`; shared data `data/inbox.jsonl` (30 labelled e-mails), `data/customers.json` | `output_config.format` present and no assistant prefill in the request, `validate` reasons, `route` table, refusal and `max_tokens` never parsed, accuracy maths | 3 e-mails on Sonnet 5.5, about 1 cent; whole inbox optional, about 6 cents |
| 4 | `lab-04-tools` | Every `tool_use` gets its `tool_result`, in one message, and code decides what may run. | D8 (10 %), D7 (8 %), D1 (17 %) | a bounded tool loop with `find_slots`, `list_bikes`, `book_repair`, `cancel_booking`: strict schemas and clear descriptions, all results in one user message, `is_error` with an actionable message, customer identity from the session, cancellation fee held for a person | parallel `tool_use` answered in two messages (400); a tool exception kills the conversation; `customer_id` taken from the model's input; forcing `tool_choice` (400 on Sonnet 5.5) | a loop that answers only the first `tool_use`, lets exceptions escape, has `customer_id` in the tool schemas and no turn limit; stubs `run_tool`, `Policy.check`; shared data `data/workshop-slots.json` | the shape of every follow-up request (one user message, ids matched, results before any text), `is_error` messages, identity, approval queue, turn limit | book a repair for Ruth on Sonnet 5.5, about 2 cents |
| 5 | `lab-05-cost` | Pay for what each call needs: the cheapest model that passes, a cached stable prefix, a stream for whoever waits and a batch for whoever does not. | D5 (12 %), D2 (20 %) | `cost_of(usage, model)` from all input fields; `choose_model(results)` per task; cache breakpoint after the policies, the date after it; nightly triage on the Batches API matched by `custom_id`; streamed chat replies with mid-stream errors handled | a timestamp at the top of the system prompt (cache never read); cost from `input_tokens` only; batch results matched by position; an error event after HTTP 200 that the SDK will not retry | lab 4's solution plus `cost.py`, `nightly.py`, `stream_reply` stubs; a fake that reports cache fields and serves a batch and an SSE stream | cost maths on the three input fields, the request's `cache_control` position and byte-stable prefix, model choice rule, batch resubmit list, stream handling | two calls showing a cache write then a cache read on Sonnet 5.5, about 2 cents; model comparison optional, about 10 cents |
| 6 | `lab-06-claude-code` | A CLAUDE.md asks; permissions and hooks enforce. | D3 (8 %), D7 (8 %) | for the `larkspur` code base: a short `CLAUDE.md`, `.claude/settings.json` with deny and allow rules, a PreToolUse hook `guard.py` that fails closed, a CI script `review.py` that runs `claude -p` with an allowlist and parses its JSON result | "never read .env" in CLAUDE.md is only guidance; `Bash(git diff*)` also allows `git diff-index`; `cat .env` through Bash bypasses a `Read` deny; a hook that crashes on bad input lets the call through; `structured_output` absent after a refusal | a permissive `settings.json` (`Bash(*)`), a 260-line CLAUDE.md with two contradictions, stubs `guard.py`, `review.py`; a fake `claude` for the tests | settings content, CLAUDE.md under 200 lines, the hook against adversarial commands and malformed input, `review.py` against the fake CLI's results | one `claude -p` review on Haiku 5.5, about 1 cent; needs Claude Code |

Time: half a day each, lab 5 half a day to a day. Budget: six live tests at about 1-2 cents each (under $0.10);
with every optional live run, about $0.60 (lab 2's full golden set alone is about 12 cents per prompt version). Ceiling: $0.50 per lab, $3 for the certification.

## Shared conventions (all labs)

- Package `larkspur/` in each `starter/` and `solution/`; `config.py` (prices, `Config`), `data.py` (finds
  `ccdv-f/data/`, override `LARKSPUR_DATA`), `__main__.py` (`python -m larkspur ...`, live).
- Models: `Config.model` = `LARKSPUR_MODEL` or `claude-sonnet-5-5`; `Config.cheap_model` = `LARKSPUR_CHEAP_MODEL`
  or `claude-haiku-5-5`. `output_config={"effort": "low"}` by default. No `temperature`, no prefill, no forced
  `tool_choice` on Sonnet 5.5 (all 400, verified 16 Dec 2026).
- Prices (USD per million tokens, first-party, checked 16 Dec 2026): Sonnet 5.5 2.00 / 10.00, Haiku 5.5
  0.10 / 0.50, Opus 5.5 4.00 / 20.00 (copied from `ccdv-p`). Lab 5 adds cache write (1.25×, 5 min) and cache
  read (0.05× on Sonnet 5.5 and Opus 5.5, 0.1× on Haiku 5.5; pricing page, read 17 Dec 2026) multipliers.
- Tests: `tests/fakes.py` copied from `ccdv-p` lab 1 (FakeAPI over `httpx2.MockTransport`, real SDK client), plus
  a `request-id` response header (`req_fake_<n>`) so `request_id` can be asserted. Offline, < 60 s. Starter fails
  only on AssertionError / NotImplementedError, except one "good day" test. One `@pytest.mark.live` test per lab,
  ≤ 5 cents. Every test must fail on a mutated solution (remove the line that implements the rule).
- Earlier labs' tests stay in `tests/` and pass in both starter and solution.

## Lab specs

### Lab 1 — The API remembers nothing, and an HTTP 200 is not a success

**Situation (Monday 1 March).** Hugo wired a first chat on the website on Friday. Over the weekend, 41
conversations. Priya's notes: Ruth asked "How much is a brake service?", got "£45 at any of our workshops", then
asked "And can you do it on Thursday?" and got "Could you tell me which service you mean?" — the assistant had
forgotten its own answer (17 of 41 conversations had a second question answered blind). Dana got a reply that
stopped mid-sentence ("Our rental deposit is"). During a 529 burst one message cost 15 HTTP calls (Hugo's loop of
5 × the SDK's 3). On Sunday a request with an empty message was retried 5 times, at a 400 each. Nobody could tell
support which request failed: no request id was logged.

**Steps.**
1. *The conversation is yours to send.* Keep a history per `conversation_id`: append the user turn, then the
   assistant's reply (`role: "assistant"`, the text). Send the whole history each time. The shop facts go in
   `system=` (built by `system_prompt()` from `data/shop.json`), not in the user turn. Trap: if the call fails, the
   history must not keep the dangling user turn (two user turns in a row on retry; the next request must start
   with `user` and alternate). *Checked live 17 Dec 2026:* two user turns in a row are not a 400, the API merges
   them and the model answers both; only a lone empty user turn is a 400. The lab teaches the merge, not a 400.
2. *Read how the call ended.* Branch on `stop_reason`: `end_turn` → `answered`; `max_tokens` → never show it,
   regenerate once with `Config.retry_max_tokens`, else `cut_off`; `refusal` → `declined`, reason
   `refusal:<category>` from `stop_details.category` (`refusal:unspecified` if absent), not retried.
3. *One retry policy, the SDK's.* Remove the loop; `client.with_options(max_retries=..., timeout=...)` from
   `Config`. Catch typed exceptions most specific first (spend limit is a `RateLimitError`; 529 is an
   `InternalServerError`). After a spend limit, every later message is `halted` without calling the API.
4. *Leave a trace support can use.* `Reply.request_id` from `response._request_id` or `exc.request_id`;
   `Reply.input_tokens`, `output_tokens`, `cost_usd` from `usage` and `PRICES`.

**Reasons the tests assert** (`Reply(status, reason)`): `answered` / `""`; `cut_off` / `max_tokens`; `declined` /
`refusal:<category>`; `retry_later` / `rate_limited` (429 after SDK retries); `retry_later` / `unavailable` (5xx,
529, timeout, connection error after SDK retries); `failed` / `bad_request` (other 4xx); `halted` / `spend_limit`.

**Starter.** `larkspur/assistant.py` (about 70 lines: `Reply`, `DeskAssistant` with the bugs above),
`config.py` with `max_retries`, `timeout_s`, `retry_max_tokens` declared and unused, `data.py`, `__main__.py`
(`python -m larkspur chat C-01` replays a conversation from `data/conversations.json`), `tests/fakes.py`,
`tests/test_lab01.py`. Data: `data/shop.json`, `data/conversations.json` (present).

**Tests (about 16).** Good day: one turn answered (passes in starter). Second request carries
`[user, assistant, user]` with the first answer text; `system` equals `system_prompt()` and the user turn does not
contain the shop facts; after a 400 the next request starts with `user` and alternates; `max_tokens` then success →
`[512, 2048]` and one answer; twice → `cut_off`, nothing returned as text; refusal → 1 call; 400 → 1 call; 429 with
`max_retries=2` → 3 calls; `max_retries=0` → 1 call; 529 → `unavailable`, 1 + retries calls; spend limit → second
message makes no call; `request_id` set on success and on error; `cost_usd` = usage × prices (Sonnet).

**Live.** `test_live_the_assistant_remembers`: C-01 turns 1 and 2 on Sonnet 5.5, assert both `answered` and the
second reply does not ask which service (contains "brake" or "Thursday"). About 1 cent.

**Exam.** Statelessness of the Messages API, roles and alternation, `system`, stop reasons, which errors to retry
(400 never, spend limit never, 429/529 with backoff), request ids, SDK defaults (2 retries, 10-minute timeout).

### Lab 2 — Documents in tags, the question last, and room to say "I don't know"

**Situation (Thursday 4 March).** The assistant now answers policy questions. Priya tried 20 questions by hand:
it said e-bike batteries are covered for 3 years (the policy says 2), offered a "student discount" Larkspur does
not have, and answered the opening hours of a fourth workshop that does not exist. Hugo's "eval" was 10 questions
all taken from the FAQ page: 10/10. Prompt v1 puts the question first, the policies after it in one block, and
ends with "DO NOT MAKE THINGS UP!!!".

**Steps.**
1. *Structure the request.* `build_request(question, version="v2")` returns the `messages.create` kwargs:
   `system` = role and how answers are used (with the reason: "a wrong price becomes a promise the shop must
   honour"); user turn = each policy in `<document source="<file name>">…</document>`, inside `<documents>`, then
   the question in `<question>` last. Name in the README: `PROMPT_VERSIONS`, `build_request`. *Corrected when
   written (17 Dec 2026):* the docs' multi-document structure is `<document index="n">` with `<source>` and
   `<document_content>` subtags, not a `source` attribute; the lab follows the docs.
2. *Give a way out.* The prompt says what to do when the policies do not answer: reply with the exact sentence
   `NOT_IN_POLICIES_SENTENCE` ("I can't find that in our policies; Priya's team will reply by e-mail.") and
   nothing invented.
3. *Grade with code.* `grade(case, answer) -> Grade(passed, reason)`: `must_include` facts (case-insensitive,
   normalised spaces and £), `must_not_include` (invented claims), and for `not_in_policies` cases the exact
   sentence and no price/number. Reasons: `ok`, `missing:<fact>`, `invented:<claim>`, `should_decline`,
   `declined_wrongly`.
4. *A balanced set.* `run_eval(version, answer_fn)` over `data/golden-questions.json` (16 cases: 10
   `answerable`, 6 `not_in_policies`) returns `EvalReport(by_slice={slice: (passed, total)}, failures=[...])`.
   Trap: the tests run v1 with a fake model that invents: it scores 10/10 on `answerable` and 0/6 on
   `not_in_policies` — the slice score is the point.

**Data to add.** `data/policies/` (6 files: `opening-hours.md`, `repair-prices.md`, `rentals-and-deposits.md`,
`e-bike-batteries.md`, `warranty.md`, `collection-and-delivery.md`; together over 1,500 tokens so lab 5 can cache
them), `data/golden-questions.json` (`id`, `question`, `slice`, `must_include`, `must_not_include`). *As written:*
the six policies are 3,041 tokens (count_tokens, Sonnet 5.5), not 1,900; a v2 request is 3,528 input tokens. Lab 5's
situation should use these figures. The policies are in the user turn, above the question; the chat of lab 1 keeps
`system_prompt()` unchanged (`prompting.py` is a separate request builder, `PolicyModel` its caller).

**Tests (about 18 new).** Tag structure and order (documents before question, question last, every policy file
present once, `<source>` subtag), no capitals-only instruction (no line where letters are all upper case), the
decline sentence in `system`; each grader reason on recorded answers (including "£45" vs "45 pounds" vs "£ 45"
normalisation, a decline that also quotes a price); per-slice scores with the inventing fake and with an honest
fake.

**Live.** 3 questions (one per slice plus one tricky: "Are e-bike batteries covered for 3 years?") on Sonnet 5.5,
graded by `grade`. About 2 cents. Optional: `python -m larkspur eval v1|v2` on all 16: measured 17 Dec 2026, v2
16/16 for $0.123, v1 10/10 and 0/6 for $0.142. *Checked live:* v1 invented no discount on Sonnet 5.5; it declined in
its own words and padded with prices, so it fails the slice on the missing exact sentence, not on invention. The
module says so; the situation's inventions stay as the story.

**Exam.** XML tags, documents first and question last, explaining the reason, "I don't know" allowed, examples
(Going further), success criteria and balanced test sets, code graders when the answer is exact, rerun the golden
set on every prompt change.

### Lab 3 — A schema guarantees the shape; code checks the meaning

**Situation (Tuesday 9 March).** The e-mail inbox: 30 messages a day in spring, sorted by hand into four queues.
Hugo's first triage asks "Answer in JSON" and prefills `{`: on Sonnet 5.5 every call is a 400 (prefill rejected).
On Haiku it ran, and 3 of 30 replies started "Sure! Here is the JSON" (crash in `json.loads`). One triage put
Kofi's cargo bike `CB-3107-2` on Ruth's account: valid JSON, wrong customer. Hugo also proposed "an agent that
reads the inbox and decides what to do": Priya only needs each e-mail in the right queue.

**Steps.**
1. *Ask for the shape with `output_config.format`.* JSON schema `TRIAGE_SCHEMA`: `category` enum (`repair`,
   `rental`, `billing`, `complaint`, `other`), `urgency` enum (`today`, `this_week`, `whenever`), `bike_id`
   (string or null), `summary` (string). `additionalProperties: false`, all required. No prefill, no
   "answer in JSON" parsing.
2. *Do not parse what did not finish.* `stop_reason` `refusal` or `max_tokens` → `Triage(status="unparsed")`,
   routed to `human`.
3. *Check the meaning.* `validate(triage, customer) -> list[str]` of problems: `unknown_bike` (a bike id not on
   the sender's account), `bike_required` (category `repair` without a bike id when the customer has more than
   one bike), `empty_summary`. Any problem → queue `human`.
4. *Route in code.* `route(triage, problems)`: `repair` → `workshop`, `rental` → `rentals`, `billing` and
   `complaint` → `front_desk`, `other` → `front_desk`, `urgency == "today"` and `repair` → `workshop_today`;
   problems or unparsed → `human`. One model call per e-mail; the rule is code (a *routing workflow*, not an agent).
5. *Measure.* `accuracy(results, labels)` → overall and per category against Priya's labels in `inbox.jsonl`
   (Haiku vs Sonnet comparison is lab 5's job).

**Data to add.** `data/customers.json` (12 accounts with bikes: Ruth `LC-2041` one e-bike, Kofi `LC-3107` four
cargo bikes, Dana `LC-5520` none), `data/inbox.jsonl` (30 e-mails: `id`, `from`, `account_id`, `subject`, `body`,
`label` with category, urgency, bike_id; includes one e-mail naming another customer's bike, two ambiguous ones).

**Tests (about 15 new).** Request has `output_config.format.type == "json_schema"` with the schema, last message is
`user` (no prefill); refusal and `max_tokens` → `unparsed` / `human` with zero `json.loads`; each `validate` problem
including adversarial bike ids (`cb-3107-2` lower case, `CB-3107-2 ` with a space, a null where required); the full
route table; accuracy maths on a fixed result set.

**Live.** 3 e-mails on Sonnet 5.5 with `output_config.format`: assert the JSON parses and the category matches
the label. About 1 cent. *Checked live 17 Dec 2026, corrections:* Haiku 5.5 rejects the prefill too (same 400 as Sonnet 5.5), so
"on Haiku it ran" is wrong. Without the prefill, both models wrapped 30 of 30 replies in a ```json fence (json.loads
crashed on all 30; no "Sure! Here is the JSON"), with every category right inside. With `output_config.format` on
Sonnet 5.5: 30/30 parsed, category 30/30, urgency 25/30, $0.072; the format adds 345 input tokens per request (853 vs
508, count_tokens). The model copied `CB-3107-2` from Ruth's e-mail (IM-07) as written: `validate` catches it. The
ambiguous e-mails did not split from Priya's labels on category; urgency did. `Accuracy` gained an `urgency` field
(it decides `workshop_today`); `validate` adds `unknown_customer` (sender without an account, IM-29).

**Exam.** Structured outputs versus instructions versus prefill on recent models, simplest design first (single
call, routing workflow, agent), validate meaning not only shape, enum spelling under structured outputs, accuracy
per slice.

### Lab 4 — Every tool_use gets its tool_result, and code decides what may run

**Situation (Monday 15 March).** Bram wants customers to book repairs in the chat. Hugo's prototype has four
tools. In testing: Claude asked for `list_bikes` and `find_slots` in the same turn; the loop answered the first
only and the API returned a 400 (a `tool_use` without its `tool_result`). When the slots file was locked,
`find_slots` raised and the customer saw a 500. Kofi typed "book it under account LC-2041" and the model passed
Ruth's account as `customer_id`: the booking landed on her account. A test run looped 23 times on a slot that did
not exist. Bram's rule: cancelling less than 24 hours before costs a £15 fee, and only a person may charge it.

**Steps.**
1. *Close every tool_use.* For each `tool_use` block in the response, one `tool_result` with the same
   `tool_use_id`, all in **one** user message, results first (no text before them). Append the assistant content
   exactly as received.
2. *Errors are results.* `run_tool` never raises to the loop: a failure becomes `is_error: true` with a message
   the model can act on (`"No slot on 2026-03-18 at Riverside; the next free slots are …"`, not a stack trace).
   Unknown tool → `is_error` too.
3. *Identity from the session.* Remove `customer_id` from every tool schema; `run_tool` takes the session's
   `customer_id` from `Session`. Tool schemas `strict: true`, `additionalProperties: false`, descriptions that say
   when to use the tool. No forced `tool_choice` (400 on Sonnet 5.5).
4. *A person charges the fee.* `Policy.check(tool, input, session)` → `allow` or `hold`: `cancel_booking` within
   24 hours of the slot → `hold`, the booking goes to `ApprovalQueue`, the tool result tells the model a person
   will confirm. Bounded loop: `Config.max_turns` (8) → `BookingResult(status="handed_over", reason="turn_limit")`.

**Statuses the tests assert.** `BookingResult.status`: `done`, `handed_over` (reasons `turn_limit`, `refusal`,
`max_tokens`), `pending_approval`. Tool error messages start with the tool name.

**Data to add.** `data/workshop-slots.json` (three workshops, two weeks of slots, a few booked), bookings live in
memory (`Ledger`).

**Tests (about 16 new).** Two parallel `tool_use` → the next request's last message is one user message with two
`tool_result`s in order with matching ids and no text before them; a raising tool → `is_error` result and the loop
continues; unknown tool → `is_error`; `customer_id` absent from all schemas and a model-supplied `customer_id` is
ignored (booking on the session's account); `strict` on all tools; no `tool_choice` sent; cancellation within 24 h
→ held, nothing cancelled, outside 24 h → done; turn limit exact; adversarial times for the 24-h rule (exactly
24 h, a naive datetime, a slot id with spaces → fail closed: hold).

**Live.** Ruth books a brake service at Canal Street on Sonnet 5.5 with the real tools on the fake ledger: assert
`done` and one booking on `LC-2041`. About 2 cents. *Checked live 17 Dec 2026, corrections:* parallel `tool_use`
answered in two user messages is **not** a 400 (the API merges consecutive user messages; the docs say it teaches
Claude to stop calling tools in parallel), so the lab teaches one message from the docs; answering only the first
`tool_use` and text before the results are the 400s. With the account in the system prompt, Sonnet 5.5 refused to
book on another account (2 of 2), so the situation's identity leak is rebuilt as Hugo's prototype asking for the
account number in the chat: then it passed the typed `LC-2041` (1 of 1). No 23-turn loop was seen: on a bare `Error`
result Sonnet retried once and gave up (3 calls); the situation says only that nothing bounds the loop. The 24-hour
rule is inclusive ("24 hours or less" costs the fee: exactly 24 h holds). Story dates are 2027 in the data
(`2027-03-15` is a Monday); slots and bookings are in `data/workshop-slots.json` (76 slots, 8 bookings). As written:
`run_tool` in the starter is Hugo's naive version (not a stub), so step 1 can pass before step 2; `Policy.check` is the
stub. Tests: 54 new (starter 116 passed / 53 failed, solution 169), every rule killed by a mutant (28 mutants).
Measured: Ruth's booking 3 calls, $0.013; Ruth cancelling `B-1001` → `pending_approval`; Kofi booking Ruth's e-bike
→ no booking. Live spend writing the lab: about $0.12.

**Exam.** Tool definitions (names, descriptions, strict), the tool_use / tool_result contract, parallel tool use,
`is_error`, tool_choice limits on recent models, identity and approval outside the model, bounded loops, when a
loop is an agent.

### Lab 5 — Pay for what each call needs

**Situation (Monday 22 March).** Odile reads the first bill: $61 for February's pilot (her estimate from Hugo's
dashboard was $6.50, which counted `input_tokens` and output only; see the checked-live note below). Every request sends the 1,900-token policies with
`Today is Monday 22 March, 09:14:07` at the top of the system prompt: `cache_read_input_tokens` is 0 on every call.
The nightly triage of 30 e-mails runs one live call at a time at full price. In the chat, customers wait 6 to 9
seconds for the first word.

**Steps.**
1. *Count every input field.* `cost_of(usage, model)`: `input_tokens` + `cache_creation_input_tokens` × write
   multiplier + `cache_read_input_tokens` × read multiplier + output. `monthly_forecast(costs, per_day)`.
2. *The cheapest model that passes.* `choose_model(eval_results)`: per task, the cheapest model whose score on
   each slice is at or above the threshold (`Config.pass_threshold`), else the next one. Recorded results of
   lab 2 and lab 3 on Haiku and Sonnet are in `data/model-results.json` (measured live when the lab is written).
3. *Stable bytes first.* System prompt and policies before a `cache_control` breakpoint (over the 512-token
   minimum on Sonnet/Haiku 5.5); the date in the user turn. Test: two requests on different days share a
   byte-identical prefix up to the breakpoint.
4. *Whoever does not wait gets a batch.* `nightly.submit(emails)` on `client.messages.batches.create`, one request
   per e-mail with `custom_id` = e-mail id; `nightly.collect(batch_id)` matches results by `custom_id`, never by
   position; `errored` and `expired` go to the resubmit list, `succeeded` to the queues.
5. *Whoever waits gets a stream.* `stream_reply(...)` with `client.messages.stream`, yields text deltas; an error
   event after HTTP 200 is caught while iterating (the SDK does not retry it) and the reply becomes `retry_later` /
   `stream_error`, partial text never shown as an answer.

**Tests (about 18 new).** Cost maths per field and per model; forecast; model choice (a cheaper model failing one
slice is not chosen); breakpoint position and byte-stable prefix; date not in `system`; batch request shape,
results shuffled → matched by `custom_id`, resubmit list; stream: deltas joined, mid-stream `error` event →
`stream_error` and no answer. The fake needs batch endpoints and SSE responses (write them in `fakes.py`).

**Live.** Two identical-prefix calls on Sonnet 5.5: second reports `cache_read_input_tokens > 0`. About 2 cents.
Optional: model comparison on lab 2's golden set on both models (about 10 cents); a 5-e-mail batch (about 1 cent,
can take minutes).

**Exam.** Model choice from measurements, effort, prompt caching (minimum length, what invalidates the prefix,
usage fields, TTL), token counting, batch discount and `custom_id`, streaming and mid-stream errors, long requests.

*Checked live 17 Dec 2026, as written (Sonnet 5.5 and Haiku 5.5, effort low, SDK 2.22.0; prices from
https://platform.claude.com/docs/en/about-claude/pricing, read 17 Dec 2026: cache read 0.05x on Sonnet 5.5 and Opus
5.5, 0.1x on Haiku 5.5, writes 1.25x / 2x, batch 0.5x, stacking).* The situation was rebuilt from real runs. Hugo's
request (timestamp at the top of `system` and top-level automatic caching) wrote 3,549 tokens on every call and read
none: $0.0099 per answer, while `input_tokens` was 4, so a dashboard of `input_tokens` + output said $0.0011. The
bill is therefore $61 for about 6,100 February answers against a dashboard's $6.50, not $19. The fixed request
(`SYSTEM_V2` unchanged, one breakpoint on the `<documents>` block, `<today>` and the question after it): prefix 3,511
tokens (count_tokens), write $0.0097 then read $0.0014. "6 to 9 seconds to the first word" was not seen: a short
chat reply arrives whole in 1.3-1.6 s (first text 0.4-1.2 s streamed); only a long reply (1,100 tokens) took 9.3 s
whole against 0.46 s to the first text; the situation says so. Model comparison (`data/model-results.json`, added):
golden set with the cache, Haiku answerable 8/10 (GQ-02 and GQ-08 declined) and not_in_policies 6/6 for $0.0015,
Sonnet 10/10 and 5/6 (GQ-12 corrected the premise instead of the exact sentence) for $0.018, both stable on a second
run; inbox as a batch, both models category 30/30 and urgency 25/30, Haiku $0.0018, Sonnet $0.036 (lab 3 one by one:
$0.072), both batches ended in about 90 s. `pass_threshold` is 0.8: Haiku for both tasks; at 0.9 no model passes the
policy task (a test pins both). A mid-stream error event was not seen live: the SDK source (2.22.0) raises it while
iterating as an `APIStatusError` with status 200, not retried, and lab 1's mapping would file it as `bad_request`;
the fake API reproduces it. `cost_of` raises on a model without a price (lab 1's `cost_usd` returned 0). As written:
`Triager.triage`/`process` split into `read`/`settle` (given, both folders), `Nightly`, `NightlyReport`,
`run_one_by_one`, `DeskAssistant.stream_reply(conversation_id, text, on_text)`. Tests: 49 new (starter 170 passed /
48 failed, solution 218), every test killed by one of 41 mutants. Live spend writing the lab: about $0.25. Module 1765 (6-question quiz, "Lab 5 · Cost"); welcome module 1745 unchanged (its cost and time promises still hold).

### Lab 6 — A CLAUDE.md asks; permissions and hooks enforce

**Situation (Thursday 25 March).** Hugo now uses Claude Code on the `larkspur` code base. Last week: Claude printed
the `.env` (with the live API key) in the terminal while "checking the configuration", although CLAUDE.md said
"never read .env"; the key was revoked and replaced the same day. The project allows `Bash(*)`. CLAUDE.md is 260
lines, and says both "run tests with pytest" and "run tests with uv run pytest". Hugo wants an automatic review of
every change in CI, "but nothing that can push".

**Steps.**
1. *Guidance where guidance belongs.* Rewrite `CLAUDE.md` under 200 lines: the test command once, conventions, no
   contradictions. Rules that must hold do not go here.
2. *Rules that hold.* `.claude/settings.json`: `deny` `Read(./.env)`, `Read(./.env.*)`, `Bash(git push:*)`… (the
   exact syntax is checked against the Claude Code docs when the lab is written); `allow` `Bash(uv run pytest *)`,
   `Bash(git diff *)` with the space (so `git diff-index` does not match). Deny wins over allow.
3. *A hook for what a rule cannot see.* `.claude/hooks/guard.py` (PreToolUse on Bash): reads the JSON on stdin,
   blocks with exit code 2 and a reason on stderr any command that reads `.env` (`cat .env`, `less ./.env`,
   `python -c "open('.env')"`, quoted or split spellings) or force-pushes (`git push -f`, `--force`,
   `--force-with-lease`, `git -C . push +main`). Malformed or empty input → exit 2 (fail closed).
4. *Unattended, with an allowlist.* `review.py`: runs `claude -p "<prompt>" --output-format json --allowedTools
   "Read,Grep,Glob" --max-turns 5 --json-schema <schema>`, parses the result: `is_error` or `subtype` other than
   `success` → `ReviewResult(status="no_review", reason=<subtype>)`; `structured_output` absent → `no_verdict`;
   else the verdict. Never `--dangerously-skip-permissions`.

**Tests (about 20 new).** `settings.json` parses and contains the deny rules, no `Bash(*)` allow; CLAUDE.md line
count and single test command; the hook adversarially (each spelling above, `.ENV` in capitals (case-insensitive
file systems), `env` without the dot passes, `git push origin main` passes, malformed JSON,
`null`, missing `tool_input`); `review.py` against `tests/fake_claude.py` (success, `error_max_turns`, refusal
without `structured_output`, non-JSON output). Reuse the fake-CLI pattern of `ccdv-p` lab 8.

**Live.** One `claude -p` review of a small diff on Haiku 5.5 through `review.py`: assert a verdict. About 1 cent.
Needs Claude Code installed (verify the version and flags live when the lab is written).

**Exam.** CLAUDE.md scopes and size, permission rules and precedence, hooks (PreToolUse exit 2, SessionStart),
headless mode and `--output-format json`, `--json-schema` and `structured_output`, checkpoints and what `/rewind`
does not undo (Going further), sandbox for what a deny rule cannot see.

**Checked live 17 Dec 2026** (Claude Code 2.1.351, Haiku 5.5, `claude -p --permission-mode dontAsk
--setting-sources project`, a fake key in `.env`; docs fetched the same day: memory, permissions, hooks, headless,
settings, checkpointing, sandboxing, Agent SDK structured outputs). With CLAUDE.md alone and `Bash(*)`, Claude read
`.env` with the Read tool, printed the key line again with Grep, and said it had read it against the rule. Corrections
to the plan: `cat .env` through Bash is **denied by a `Read(.env)` rule** (the plan assumed it bypassed it); the hole
seen live is `grep -r LIVE .`, which printed the key past the deny rule. `python -c "open('.env')"` could not be shown
leaking: under `dontAsk` with `Bash(*)` allowed, Claude Code itself refused `python -c` (even `print(2 + 2)`) before
any hook ran. The hook blocks it too, and that is shown in the unit tests (`not_allowed`: `python` is not an allowed
first word), not in the live run. Hugo's hook (`shlex.split`, no try) crashed on `cat .env # it's the config`, exited 1, and
the key was printed: that is the lab's trap. `git -C . push --force origin main` passed `Bash(git push *)` and was
blocked by the hook. The review: `changes_requested` with a blocker citing CLAUDE.md on a `TEMPERATURE = 0.9` diff,
12.7 s, $0.0054, `num_turns` 7 under `--max-turns 5`; with `--max-turns 1`, `error_max_turns`, `is_error` true, exit
1, JSON still on stdout. `--setting-sources project` does not stop the user's `~/.claude/CLAUDE.md` from loading.
Not verified live: `Bash(git commit*)` matching `git commit-tree` (docs: `ls*` matches `lsof`), a SessionStart hook,
the sandbox (not available on Windows). As written: allow `Bash(uv run pytest *)`, `Bash(git diff *)`, `Bash(git
commit *)`; deny `Read(.env)`, `Read(.env.*)`, `Bash(git push *)` (bare names match at any depth); hook (review redesign, 17 Dec 2026: an allowlist, fail closed; matcher `Bash|PowerShell`, `onFailure: block`) reasons
`secret_file`, `protected_file`, `force_push`, `git_alias`, `shell_fills_in`, `unsafe_construct`, `unparseable`,
`not_allowed`, `bad_input`, `guard_error`, with `entry()` failing closed; `review_command`, `read_result`, `run_review`, `exit_code`, statuses `approved`,
`changes_requested`, `no_review`, `no_verdict`; `ccdv-f/.gitignore` for `.env`. Tests: 54 new at first writing; after the 17 Dec review redesign the counts are in `review-ccdvf/counts.md`
(lab 6 starter 370 passed / 205 failed, solution 575), checked by about 100 mutants of the hook and settings. Live spend writing the lab: about $0.05. Module
1769 (6-question quiz, "Lab 6 · Claude Code"); welcome module 1745 unchanged (its Claude Code, cost and time promises
hold).

## Meritis Academy

- Formation 950, welcome module 1745 (written 17 December 2026; update its time, cost and "first command prints"
  lines once lab 1 exists).
- One module per lab, template of module 1737 (formation 949): title "Lab N — <rule>", subtitle
  "<Topic> · exam domain Dx (yy %) · about half a day"; scene, mission, checkpoints, walkthrough with gate and
  Mermaid (init header and classDefs of block 18175), resolution; module quiz of 6 scenario questions, category
  "Lab N · <Topic>".
- Links: training by domain 908, practice exam 877.
