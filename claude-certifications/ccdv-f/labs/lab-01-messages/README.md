# Lab 1 — The API remembers nothing: you send the conversation

**Exam domain:** D2 Applications and Integration (20 %) — the Messages API, its errors and retries.
**Time:** about 1 h 30. **API cost:** about 1 cent for the live check (the self-check tests are offline and free).

## The situation

Monday 1 March. Hugo, Larkspur's only developer, wired a first chat on the website on Friday. Over the weekend it
held 41 conversations, and Priya, the front-desk manager, kept notes:

- Ruth asked "How much is a brake service?" and got "£45 at any of our workshops". She then asked "And can you do it
  on Thursday? I can drop the bike off at 8." and got **"Which service do you need?"**: the assistant had forgotten
  its own answer. **17 of the 41 conversations** had a second question answered blind.
- Dana got a reply that **stopped mid-sentence**: "Our rental deposit is".
- During a burst of `529 overloaded_error` on Saturday, **one message cost 15 HTTP calls**: Hugo's loop of 5
  attempts, around the SDK's own 3.
- On Sunday a message sent empty was **retried 5 times**, and got the same `400` five times.
- Nobody could tell support which request had failed: **no request id was logged**.

Your job: make the assistant hold a conversation, and make every way a call can end lead to the right handling.

## Before you start

```bash
cd claude-certifications/ccdv-f                  # from the root of the cloned repository
uv sync                                          # no uv? see "Setup" in the ccdv-f README (install, or the pip line)
uv run pytest labs/lab-01-messages/starter       # 2 passed, 35 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv sync
uv run pytest labs\lab-01-messages\starter
```

Read `starter/larkspur/assistant.py` (about 80 lines) and `starter/tests/test_lab01.py`. The shop's facts are in
`ccdv-f/data/shop.json`, the weekend's conversations in `ccdv-f/data/conversations.json`. The tests use a fake API,
but the **real SDK client** runs against it: when a test counts HTTP calls, it counts what your code would really
send.

## By the end you can

- **send** a whole conversation to a stateless API, with the instructions in `system`;
- **branch** on `stop_reason` before you show a word of the reply;
- **name** which errors are worth retrying, and let the SDK retry them, once;
- **log** a request id and a cost for every reply.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — The conversation is yours to send

The Messages API is *stateless*: it keeps nothing between calls. If the second request carries only "And can you do
it on Thursday?", the model has never heard of a brake service.

- Keep a history per `conversation_id` in `DeskAssistant`. Send the whole history plus the new user turn, then
  append both the user turn **and the assistant's reply** (`{"role": "assistant", "content": <text>}`).
- The shop facts go in the `system` parameter, built by `system_prompt()`, not pasted into the user turn: the user
  turn is the customer's words, nothing else.
- **The trap:** append the user turn only once the reply is answered. If the call fails and the turn stays, the next
  request holds two user turns in a row. The API does not reject that: it merges them, and the model answers the
  failed question again inside the new one. `history(conversation_id)` returns what you stored.

### Step 2 — Read how the call ended

An HTTP 200 is not a success. `response.stop_reason` says how the reply ended:

- `end_turn`: the model finished. Show the text.
- `max_tokens`: the reply hit the token budget and is cut. **Never show it.** Regenerate once with
  `Config.retry_max_tokens`; if it is cut again, give up with `cut_off`. With adaptive thinking (the model decides
  how long to think before it answers; this lab does not turn it on), thinking tokens would count against
  `max_tokens` too. An `end_turn` whose text is empty or blank is not an answer either (`failed` / `empty_reply`): the
  customer would see an empty bubble.
- `refusal`: a safety classifier declined. **Do not send the same request again to the same model**: it gets the
  same refusal. The docs describe a retry on another model (out of scope here), and a `reasoning_extraction` refusal
  needs a different prompt. Only some categories are billed (`bio`, `frontier_llm`, `reasoning_extraction`; the
  others are not). The category is in `response.stop_details.category` (it can be absent: `refusal:unspecified`).
- anything else: never show the text either.

The tests also check: the `system` parameter equals `system_prompt()` exactly; the first call sends
`Config.max_tokens` and the regeneration `Config.retry_max_tokens` (read from the config, not hard-coded); the
regeneration sends the same messages, and the cut text is never sent back as a turn; a reply that is not `answered`
leaves the history untouched (nothing stored for a cut, empty or failed reply); a refusal costs one call;
`history()` returns a copy (clearing what it returns leaves the stored conversation alone).

### Step 3 — One retry policy, the SDK's

The SDK already retries `429`, `5xx`, `529`, `408`, `409` and network errors, twice by default, with exponential
backoff, jitter and the `retry-after` header. Its default timeout is 10 minutes. A response header `x-should-retry`
overrides the status: `true` forces a retry, `false` forbids it.

- Remove the hand-written loop. Set `max_retries` and `timeout` from `Config` with
  `client.with_options(max_retries=..., timeout=...)`.
- Catch the SDK's typed exceptions, **most specific first**. `EnforcedSpendLimitReachedError` (the organization's
  spend limit) is a subclass of `RateLimitError`, and `OverloadedError` (`529`) of `InternalServerError`: a broad
  `except` placed first swallows them.
- After a spend limit, nothing succeeds until someone raises it: every later message is `halted` **without calling
  the API**. The first message that meets it is another matter: the SDK treats every `429` as retryable unless the
  response carries `x-should-retry: false` (read in the 2.22.0 source, `_should_retry`; whether the API sends that
  header for a spend limit is not verified live), so with the default `max_retries=2` that one message can cost 3
  calls. The test `test_the_sdk_retries_a_spend_limit_like_any_429...` shows it; the halt then stops the rest.
- Keep the SDK client in `self.client`: a test reads the timeout back through `assistant.client.timeout`.

### Step 4 — Leave a trace support can use

- `Reply.request_id`: from `response._request_id` on success (an underscore name: the SDK's own accessor on the
  response object, not a documented public field, so read it in one place), from `exc.request_id` on an HTTP error (a
  network error or a timeout has no response, so no id). If a cut reply is followed by an error, the id of the error
  wins.
- `Reply.input_tokens`, `output_tokens` and `cost_usd`, from `response.usage` and `PRICES` in `config.py`, summed over
  every call of the reply: a reply cut by `max_tokens` was paid for too.
- `Reply.model` is the model that answered (`response.model`), and every request carries
  `output_config={"effort": Config.effort}` and nothing else in `output_config`.

### The statuses the tests assert

Each reply is a `Reply(status, reason)`. Use these exact strings:

| `status` / `reason` | When |
|---|---|
| `answered` / `""` | `end_turn` (or `stop_sequence`) with a text: shown and stored |
| `cut_off` / `max_tokens` | `max_tokens` twice, even with `retry_max_tokens` |
| `declined` / `refusal:<category>` | `refusal`; `<category>` from `stop_details.category`, `refusal:unspecified` if absent |
| `failed` / `stop_reason:<reason>` | any other stop reason |
| `retry_later` / `rate_limited` | a `429` that survived the SDK's retries |
| `retry_later` / `unavailable` | a `5xx`, `529`, timeout or network error that survived the SDK's retries |
| `retry_later` / `unavailable` | also a `408` or `409` that survived the SDK's retries |
| `failed` / `auth_or_billing` | a `401`, `402` or `403`: a key, a bill or a permission, not our request; one call, no retry |
| `failed` / `empty_reply` | `end_turn` (or `stop_sequence`) with no text, or only blanks: nothing to show, nothing stored |
| `failed` / `bad_request` | any other `4xx`: the reason is a bucket, not a diagnosis; the request itself is probably wrong, never retried |
| `halted` / `spend_limit` | the spend limit: this message and every later one, without a call |

`Reply.text` is empty unless the status is `answered`.

### Check

```bash
uv run pytest labs/lab-01-messages/starter              # 37 passed
uv run pytest -m live labs/lab-01-messages/starter      # live: needs ANTHROPIC_API_KEY, about 1 cent
cd labs/lab-01-messages/starter
uv run python -m larkspur chat C-01                     # live: needs ANTHROPIC_API_KEY, about 1 cent
```

```powershell
uv run pytest labs\lab-01-messages\starter
uv run pytest -m live labs\lab-01-messages\starter
cd labs\lab-01-messages\starter; uv run python -m larkspur chat C-01
```

`python -m larkspur chat` with no id replays the four conversations (about 3 cents). Then compare with `solution/`.
Its `assistant.py` opens with a table of every ending and its handling: write yours before you read it.

## Going further

- Real truncation: `DeskAssistant(config=Config(max_tokens=60))`. On 17 Dec 2026 the reply to Dana was cut, then
  regenerated with 2,048 tokens: 2,378 input tokens for one answer instead of 1,189, because both calls are paid.
- The SDK raises `ContractSpendLimitReachedError` and `RampLimitExceededError` too, both subclasses of
  `RateLimitError`. Which ones should halt the assistant, and which only slow it down?
- A conversation grows with every turn, and every turn is sent again. When would you cut or summarise the history,
  and what would the assistant forget?
- **On your own project:** find one place where your code calls the API. What happens to the user's message if the
  call fails, and which request id would support ask you for?

## What the exam asks about this

The Messages API is stateless: the client sends the history, with `user` and `assistant` roles and the
instructions in `system`. A 200 is read through `stop_reason` (`end_turn`, `max_tokens`, `refusal`, `tool_use`…).
Which errors to retry: `429`, `5xx` and `529` with backoff, a `400` never, a spend limit not worth retrying (the SDK
still retries a `429` unless `x-should-retry: false`); the SDK's defaults (2 retries, 10-minute timeout) and why a
second retry loop multiplies calls. A refusal is not retried on the same model. Request ids for support, cost from
`usage`.
