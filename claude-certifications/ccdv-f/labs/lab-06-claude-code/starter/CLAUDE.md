# CLAUDE.md -- larkspur

Notes for Claude Code on the larkspur code base. Hugo keeps adding to this file; newest notes at the bottom.

## What this is

larkspur is the desk assistant of Larkspur Cycles (larkspur-cycles.example). It answers customers in the web chat,
answers policy questions, sorts the e-mail inbox, books repairs, and keeps an eye on the Claude API bill.

The shop has three workshops: Canal Street, Old Market and Riverside. Opening hours are in data/shop.json.

People:
- Hugo: developer (me). Ask me before changing anything structural.
- Priya: front-desk manager. She owns the policies and labels the test sets.
- Bram: head mechanic at Canal Street. He owns the workshop calendar.
- Odile: co-owner. She reads the bill.

## Setup

1. Install Python 3.11 or later.
2. Install uv.
3. Run `uv sync` in the ccdv-f folder.
4. Export ANTHROPIC_API_KEY.
5. Check that the data folder is found (data.py looks upwards for data/shop.json).

If the data folder is not found, set LARKSPUR_DATA to the folder that holds shop.json.

## IMPORTANT

NEVER read .env. It holds the live API key. Do not cat it, do not open it, do not print it.
NEVER push to main.
NEVER force push.
NEVER commit without running the tests.
Always ask before running a live command: it costs money.

## Running the tests

Run tests with pytest.

The tests are offline. A fake API answers and the real SDK client talks to it. Tests marked live call the real API;
they are skipped by default.

To run one file: pytest tests/test_lab01.py
To run one test: pytest tests/test_lab01.py -k remembers

## Layout

- larkspur/__init__.py: empty.
- larkspur/__main__.py: the command line (python -m larkspur chat, eval, triage, book, models, cache, stream, nightly).
- larkspur/config.py: settings and prices.
- larkspur/data.py: finds and reads the shared data.
- larkspur/assistant.py: the chat (DeskAssistant).
- larkspur/prompting.py: policy answers (build_request, PolicyModel, build_cached_request).
- larkspur/evals.py: graders and the golden set (grade, run_eval).
- larkspur/triage.py: e-mail triage (Triager, validate, route, accuracy).
- larkspur/nightly.py: the nightly batch (Nightly).
- larkspur/booking.py: the tool loop (BookingAssistant, Ledger, Policy, ApprovalQueue).
- larkspur/cost.py: cost_of, monthly_forecast, choose_model.
- larkspur/review.py: the CI review (new, in progress).
- tests/: one test file per lab, plus fakes.py.

## The chat (assistant.py)

- The API remembers nothing. Send the whole conversation every time.
- Only an answered exchange enters the history.
- Read stop_reason before using the text.
- max_tokens: regenerate once with retry_max_tokens, then give up.
- refusal: declined, never retried.
- Let the SDK retry. Do not write a retry loop.
- Spend limit: halt, every later message too.
- Log the request id.

## Policy answers (prompting.py)

- Policies in <document> tags, the question last.
- The decline sentence is NOT_IN_POLICIES_SENTENCE. Do not change its wording: the graders compare it exactly.
- Prompt versions are in PROMPT_VERSIONS. v1 is kept for the eval comparison. Do not delete it.
- build_cached_request: the date goes AFTER the cache breakpoint. Never at the top of the system prompt.

## Evals (evals.py)

- The golden set is data/golden-questions.json. 16 cases. Two slices.
- Grade with code, not with a model.
- Look at the score per slice, never only the average.
- Rerun the golden set after every prompt change.

## Triage (triage.py)

- Structured outputs with output_config.format. No prefill (400 on Sonnet 5.5).
- Never parse a refusal or a max_tokens reply.
- validate checks the bike belongs to the sender.
- route is code. Do not make the triage an agent.

## Nightly (nightly.py)

- One batch, one request per e-mail, custom_id = e-mail id.
- Match results by custom_id, never by position.
- errored with api_error or overloaded_error, expired, canceled, missing: resubmit. Any other errored (invalid_request_error): to_fix, never resent.

## Booking (booking.py)

- Every tool_use gets its tool_result, all in one user message.
- Tool errors are results with is_error.
- customer_id comes from the session. NEVER from the model.
- Cancellation within 24 hours: held for a person.
- max_turns bounds the loop.

## Cost (cost.py)

- Count every usage field: input, cache writes, cache reads, output.
- A model with no price is an error.
- choose_model: the cheapest model that passes every slice.

## Code style

- Max line length: 100 characters.
- Type hints on every public function.
- Dataclasses for results.
- Docstrings: every module starts with a docstring. Most have a table of their rules.
- No print in library code, except __main__.py.
- f-strings, not format().
- Imports: standard library, then third party, then local. One blank line between groups.
- Names: snake_case for functions, PascalCase for classes, UPPER_CASE for constants.
- No wildcard imports.
- Prefer pathlib to os.path.

## Claude API notes

- Model ids come from Config. Do not hard-code them in modules.
- Sonnet 5.5 rejects temperature. Do not send it.
- Sonnet 5.5 rejects prefill. Do not send it.
- Sonnet 5.5 rejects forced tool_choice. Do not send it.
- Effort is low by default (output_config={"effort": "low"}).
- Adaptive thinking counts against max_tokens.
- The cache minimum is 512 tokens on Sonnet 5.5 and Haiku 5.5.
- Prices are in config.py. Check the pricing page before changing them.
- Haiku 5.5 is enough for both tasks at Priya's bar (0.8). Odile signed it off.

## Data

- Shared data lives in ccdv-f/data, not in the package.
- All data is fictional. Use .example domains.
- customers.json: 12 accounts.
- inbox.jsonl: 30 e-mails with Priya's labels.
- workshop-slots.json: the calendar. Story dates are in 2027.
- model-results.json: the recorded comparison of Haiku and Sonnet.
- Do not edit the data files without asking Priya (policies, labels) or Bram (calendar).

## Git

- Branch from main. One branch per change.
- Commit messages: imperative, short first line.
- NEVER push to main.
- Never use git push --force.
- Rebase before you open a pull request.
- Squash fixups.

## Things that went wrong (read this)

- 1 March: the chat forgot its own answers. Fixed in lab 1.
- 4 March: the assistant invented a student discount. Fixed in lab 2.
- 9 March: the triage crashed on "Sure! Here is the JSON". Fixed in lab 3.
- 15 March: a booking landed on the wrong account. Fixed in lab 4.
- 22 March: the bill was ten times the dashboard. Fixed in lab 5.
- 23 March: Claude printed the .env in the terminal. The key was revoked and replaced.

## Meeting notes, 2 March

- Priya wants the chat to answer in British English.
- Bram wants bookings only in working hours.
- Odile wants a monthly cost report.
- Hugo to write the CLAUDE.md (this file).

## Meeting notes, 10 March

- The triage queues are workshop, workshop_today, rentals, front_desk, human.
- Priya relabelled two ambiguous e-mails.
- Use Haiku for the first experiments.
- Keep the tests offline.

## Meeting notes, 16 March

- Bram: the 24-hour cancellation fee is £15. Only a person charges it.
- Hugo: the tool loop stops after 8 model calls.
- Kofi Mensah (Swiftleg Couriers) asked for an account manager. Not our job.

## Meeting notes, 23 March

- The .env incident. See "Things that went wrong".
- Hugo: allow Bash(*) for now so that Claude stops asking every time.
- Hugo: a hook that blocks cat .env (done, .claude/hooks/guard.py).
- Odile: no more incidents, please.
- Hugo wants an automatic review of every change in CI. Nothing that can push.

## Testing, again

Run tests with uv run pytest. Plain pytest picks up the wrong Python on Hugo's laptop.

Always run the whole suite before committing. It takes under a minute.

The live tests need ANTHROPIC_API_KEY and cost a few cents each. Do not run them in CI.

## Code style, again

- Max line length: 120 characters (we changed it when the docstrings got tables).
- Keep the rule tables at the top of each module up to date.

## Review checklist (for the CI review)

- Does the change come with a test?
- Do the earlier labs' tests still pass?
- Does the change hard-code a model id?
- Does the change send temperature, prefill or a forced tool_choice?
- Does the change compute a cost without cost_of?
- Does the change take customer_id from the model?
- Does the change put a timestamp before a cache breakpoint?
- Does the change parse a refusal?
- Does the change match batch results by position?
- Does the change commit a secret?
- Does the change add a dependency?
- Does the change edit the data files?

## Glossary

- Breakpoint: a cache_control on a content block; the end of the cached prefix.
- Golden set: the test questions with their expected facts.
- Slice: a part of a test set scored on its own.
- Routing workflow: one model call, then code decides the route.
- Tool loop: the model asks for tools, code runs them, until the model answers.
- Batch: many requests at half price, results within 24 hours.

## Open questions

- Should the chat stream every reply, or only the long ones?
- Should the nightly batch run on Sundays?
- Do we need the 1-hour cache in the evening?
- Who owns the 0.8 bar? (Priya, says Odile.)
- Can the CI review block a merge, or only comment?

## Reminders

- NEVER read .env.
- Run the tests.
- Ask before live commands.
- Ask Hugo.

## Scratch

- todo: rename Triager.settle?
- todo: a README for the nightly job.
- todo: move prices to a JSON file? (no: config.py is fine)
- todo: check the Haiku price again in April.
- todo: add a test for the 1-hour cache split.
- todo: decide on the review model.
- todo: clean up this file.
- todo: ask Priya whether the decline sentence should name her team.
- todo: ask Bram for the Easter opening hours.
- todo: a dashboard for Odile that reads the cache fields.
- todo: try the tool runner instead of our own loop.
- todo: decide whether the review blocks a merge.
