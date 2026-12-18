# Lab 3 — Valid JSON is not a correct invoice: check it in code, retry with the error

**Exam domain:** D4 Prompt Engineering & Structured Output (20 %) — *design schemas for structured output,
write explicit criteria and few-shot examples, validate the values in code, retry with the errors, and plan batch
processing*. **Time:** about 4 h, the ADR included. **API cost:** under 1 cent for the live test; under 1 cent
for each of the three measurements on Haiku 5.5 (about 1.3 cents in all), under 1 cent for the optional batch of three (it usually ends within minutes but may take up to 24 hours, so submit it at the start of the lab and collect it at the end).
The self-check tests are offline and free.

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 2, at the cost their
READMEs give; add `-k lab03` to run this lab's alone.

## The situation

Thursday 7 January 2027, 09:00. Colm, Kestrel's accounts payable clerk, keys about **600 contractor invoices a
month** by hand, and December's 600 are still waiting after the holidays. Before Christmas he built a spike:
"Extract the invoice below into JSON. Be accurate.", on Haiku 5.5 with structured outputs, so the JSON always
parses. He ran it on **12 sample invoices** (`ccar-f/data/invoices/`) and every one came back as valid JSON.
Checked against what he keys by hand, **none of the 12 was entirely right**:

- **11 of 12 dates** copied as printed (`03/01/27`, `4th January 2027`, `4 Jan 2027`...). His ledger import reads
  `03/01/27` as 1 March.
- **9 of 9 VAT numbers** came back with spaces (`GB 318 4402 71`): the ledger's VAT lookup finds none of them.
- The **3 sole traders**, who are not registered for VAT, got a VAT number `""` and VAT `0`: the schema made
  both fields required strings and numbers.
- **4 jobs forced into a trade**: a locksmith as `electrical`, fencing and decorating as `damp`, an invoice that
  never says what the work was as `plumbing`. The schema's category list has five trades and no way out.
- Mossgate's invoice has **no purchase order**. The spike asks again while the PO is empty: three identical
  requests, three times `""`.
- Ridgemont Roofing's items add up to **£1,180.00**; its sub-total says **£1,108.00**. Accepted: nothing checks.

Sonnet 5.5 made the same mistakes on the same 12, at about 15 times the cost in our run (the list price per token is 20 times: Sonnet 5.5 $2 / $10 against Haiku 5.5 $0.10 / $0.50 per million tokens, for prompts up to 100,000 tokens). On Wednesday Colm added `"minimum": 0` to
the amounts "so that no amount can ever be negative", and the night run has failed since with a 400.

Priya, Kestrel's head of digital, wants ADR-003 by Friday: **"How do we turn invoices into ledger lines we can
trust, at the lowest cost, with December's backlog matched to purchase orders by Monday and every new invoice
within 30 hours?"**

## Before you start

```bash
cd claude-certifications/ccar-f
uv sync                                                    # no uv? see the pip line in the ccar-f README (Setup)
uv run pytest labs/lab-03-checked-extraction/starter       # 236 passed, 175 failed: labs 1 and 2 still pass
```

```powershell
cd claude-certifications\ccar-f
uv sync
uv run pytest labs/lab-03-checked-extraction/starter
```

`starter/` is lab 2's solution, plus Colm's spike and the stubs you fill in:

| File | What it holds |
|---|---|
| `kestrel/invoices.py` | `SPIKE_SCHEMA` (Colm's, kept for the measurement), `INVOICE_SCHEMA` (his, with Wednesday's `minimum`), `Error`, `Extraction`, `request_params`, the spike's `extract`; to write: the schema, `validate`, `feedback`, `extract` |
| `kestrel/batch.py` | `read_invoice`, `nightly_cost` and a `submit`/`collect` command; to write: `build_requests`, `match`, `outcomes`, `to_resubmit`, `windows` |
| `kestrel/invoice_check.py` | the measuring instrument: runs the 12 invoices and compares each field with what Colm keys (ready, live) |
| `kestrel/config.py` | new, declared but unused: `run_date` (`2027-01-07`, the story's night), `extract_max_tokens`, `invoice_sla_hours` (30), `batch_max_hours` (24) |
| `prompts/extract_v0.txt` | Colm's prompt; you write `prompts/extract_v1.txt` |
| `docs/adr/ADR-003-invoice-extraction.md` | the ADR you write; ADR-001 and ADR-002 are labs 1 and 2's |
| `ccar-f/data/invoices/` (shared) | new: `INV-0701.txt` to `INV-0712.txt` (five tables, four letters, three sole traders), and `expected.json`: what Colm keys from each, and the trap it holds |

If you have a key, see both failures for yourself, from `starter/`: `uv run python -m kestrel.invoice_check --v0`
(live, under 1 cent) prints the 12 invoices field by field, `0/12 invoices entirely right`; `uv run python -m
kestrel.invoice_check INV-0701` (live, free) ends in `400 output_config.format.schema: For 'number' type, property
'minimum' is not supported`.

## By the end you can

- write a schema that says what may be absent (a null branch), what may not fit (`other`, `unclear`), and nothing
  the structured-outputs subset rejects;
- check every value in code against arithmetic, the calendar and the document itself, to the penny;
- retry once with the document, the failed output and the exact errors, and never retry for a value the
  document does not hold;
- plan a batch run: match results by `custom_id`, resubmit only what can succeed, and size the submission
  interval against an SLA.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A schema that says what may be absent

Rewrite `INVOICE_SCHEMA`. Structured outputs (`output_config.format` with `type: json_schema`) guarantee the
shape; the schema decides what the model is allowed to say.

- **Nullable** (`"type": ["string", "null"]`): `invoice_number`, `po_reference`, `vat_number`, `vat_amount`, and a
  new `category_detail`. A required non-null field invites invention: the sole traders' `""` and `0`.
- **Not nullable**: `supplier_name`, `invoice_date`, `category`, `line_items`, `net_total`, `stated_total`.
- `category`: the five trades (`TRADES`) plus `other` (with `category_detail`) and `unclear`.
- Every object `additionalProperties: false`, every property in `required` (a field that may be absent is
  required and nullable, not optional). The API answers a missing `additionalProperties: false` with a 400.
- **No `minimum`, `maximum`** (a 400 on the live API: "property 'minimum' is not supported"). Colm's `minimum: 0`
  would also have forbidden Harlow's credit of -£35.00. Ranges and sums are code's job (step 3). The tests refuse
  every range keyword (`exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `minLength`, `maxLength` too), check the
  closed-object and `required` rules on the nested line-item object as well, and expect at least two objects in the
  schema (the invoice and its items).
- A `description` on a field is read by the model: say the form you want (`GB and 9 digits, no spaces`).

### Step 2 — A prompt with explicit criteria and three examples

Write `prompts/extract_v1.txt` and make it the default of `load_prompt`. "Be accurate" is not a criterion. Say
what to copy and what never to compute, which fields are null when absent, the date rule (UK day-first:
`03/01/27` is 3 January 2027, written `2027-01-03`), what a VAT number is and is not (a UTR, Unique Taxpayer
Reference, has 10 digits), what a line item is (not a subtotal), when the category is `other` or `unclear`.

Then three examples, each `<example><invoice>...</invoice>{the JSON}</example>`, one per layout: a table, a
letter, a sole trader without VAT. The tests run your own `validate` on each example (an example the checks
reject teaches the wrong thing; only `not_in_source` is tolerated, and `validate` is step 3, so write the examples
now and run that test after step 3), and refuse an example copied from the 12 sample invoices (it would inflate the
measurement: no `invoice_number` or `stated_total` of any sample). The three examples must include one with a null
`vat_number` and one with category `other`; each JSON is a single `{...}` object, and the `system` text is where the
tests look for them. The user message wraps the document as `<invoice>`, a newline, the text, a newline,
`</invoice>`, and the request uses `Config().cheap_model`. The request keeps `output_config.format`, sets no `tool_choice` (a forced choice is a 400 on Sonnet
5.5 and Opus 5.5), no `temperature`, and ends on the user's message (an assistant turn last is a prefill: a 400).

Measure: `uv run python -m kestrel.invoice_check` (live, under 1 cent). Then try `--schema-only` (your schema,
Colm's prompt). Compare invoices right and cost, and write the numbers in your ADR. Either answer is acceptable and
it depends on step 1: if your field `description`s already carry the date, VAT and null rules, the schema alone can
reach 12/12 and the prompt only adds cost (a learner's trial run: 12/12 for $0.0038 against 12/12 for $0.0061);
if they do not, the prompt does the work. The ADR says where each rule lives (schema description, prompt or code)
and why.

### Step 3 — Check every value in code

Write `validate(invoice, document, today) -> list[Error]` (`Error(code, field, detail)`). `[]` means the invoice
can be paid. Compare money as `Decimal(str(x))`, within £0.01. Fail closed: anything not of the promised type is
`malformed`, never skipped.

| `Error.code` | `field` | When |
|---|---|---|
| `sum_mismatch` | `line_items` | the items do not add up to `net_total` |
| `sum_mismatch` | `stated_total` | `net_total` + `vat_amount` (0 when null) is not `stated_total` |
| `vat_mismatch` | `vat_amount` | present, and not 20 % of `net_total` |
| `bad_date` | `invoice_date` | not a real `YYYY-MM-DD` date (`2026-02-30`, `20261228`, `28/12/2026`) |
| `future_date` | `invoice_date` | after `today` (`Config.run_date`): `03/01/27` read as 1 March; an invoice dated `today` is fine. A future date **also** raises `invented_value` when the invoice does not print it (`2027-03-01` for `03/01/27`): both errors, not one or the other |
| `invented_value` | `invoice_date` | a real date that the invoice does not print: derive the printed forms (day-first `03/01/27` and `03/01/2027`, `4th January 2027`, `4 Jan 2027`, ISO) and require the date to be one of them; this catches a month-first misread of a *past* date (`12/01/26` as 1 December) |
| `zero_total` | `stated_total` | `net_total` or `stated_total` is 0: the model gave up (an all-zero invoice adds up, and `0.00` may even be printed) |
| `bad_vat_number` | `vat_number` | present, and not `GB` and 9 ASCII digits (spaces, lower case, fullwidth digits, `""`) |
| `invented_value` | the field | a VAT number, reference or amount the document does not print (`line_items[1]` for an item). Amounts are matched **with their sign** (a credit is printed `-35.00` or `(35.00)`: `35.00` is not it, and a sign-flipped invoice is not clean). References are matched as the **exact token** printed: no prefix (`PO-4118` of `PO-41187`), no re-casing, no added or removed space, nothing more than the token; a `po_reference` is `PO-` and 5 digits, and an `invoice_number` is neither a PO nor a job reference (`RR-ddddd`) |
| `missing_value` | `vat_number`, `vat_amount` | null, although the invoice prints a VAT number (`GB` and 9 digits) or a VAT line with an amount |
| `not_in_source` | `po_reference`, `invoice_number` | null: the invoice does not show it, and accounts payable needs it |
| `malformed` | the field | not a JSON object, an amount that is not a number (`"457.08"`, `NaN`, `true`), no line items, a `category` outside the list, or `other` without a `category_detail` (and a detail on any other category) |

The trap is `invented_value`. A substring check is not enough: Lena Kovacs's UTR `58392 01746` contains nine
digits that look like a VAT number, and `60.00` is inside `160.00`. Read the document as tokens.

The tests also check, beyond the table:

- **Never a crash.** `validate` returns a list of `Error` for `None`, a list, a string, `net_total` of `10**400`,
  `inf` or `1e308`; it never raises, and `[]` is returned only for an invoice that can be paid.
- **`""` is not the same everywhere.** `""` for a VAT number is `bad_vat_number`; `""` or surrounding spaces on
  `po_reference` or `invoice_number` (`" PO-41187"`, `"  "`) is `malformed`. `vat_number` `"GB318440271\n"` is
  `bad_vat_number`.
- **Where each malformed value is reported.** An item that is not an object (`["x", 5]`), or `line_items: null`:
  `malformed` on the field `line_items` (an item with a string `amount` is an error too). A string `vat_amount`, a null `net_total`
  or a boolean `stated_total`: `malformed` on that field. A `category` that is `None`, a number or not on the list:
  `malformed` on `category`; `other` with a missing or blank detail, or a detail on a trade: `malformed` on
  `category_detail`.
- **Amounts are printed numbers.** `£1,060.00` matches `1060.0`; `1.60.00` and `60.001` do not match `60.00`; a
  zero is not exempt (`0` is `invented_value` unless the invoice prints it, on `net_total`, `vat_amount`,
  `line_items[i]`), and a `vat_amount` of `0` on a sole trader's invoice, which prints no VAT, is `invented_value`
  on `vat_amount`. A zero total still raises `zero_total` when `0.00` is printed; an invoice whose totals are `-0.0`
  is not clean either (the tests assert that some error comes back).
- **A VAT number is read as printed.** `VAT GB 123 456 789` and `vat gb 123 456 789` print `GB123456789`;
  `GB1234567890` and `UTR 123456789` do not.
- **The penny.** A total or VAT amount one penny off is accepted (`20.01` on a net of `100.00`, a total of
  `120.01`); two pennies off is `vat_mismatch` or `sum_mismatch`. Sums are exact: `0.10 + 0.20` is `0.30`.
- **A reference is case- and space-exact.** `po-41187`, `PO- 41187`, `PO-411870`, `O-41187` and a Kestrel job
  reference (`RR-30401`) are `invented_value` (or `malformed`); an `invoice_number` equal to the PO printed on the
  invoice is `invented_value` too.
- **Dates.** `invoice_date` is accepted when it is one of the printed forms (`28/12/2026`, `03/01/27`,
  `4th January 2027`, `4 Jan 2027`, `30 Dec 2026`, an ISO date) and not after `today`; `2026-12-01`, `1999-01-01` and
  `0001-01-01` for `28/12/2026` are `invented_value`.

### Step 4 — One retry with the errors, none for an absent value

Write `feedback(errors)` and `extract(document, client, config) -> Extraction(status, invoice, errors,
first_errors, calls, cost_usd)`: one call; if `validate` finds errors, **one** retry whose messages are the
document, the failed output (as the assistant's turn) and a user message with each error's code, field and
detail.

| `Extraction.status` | When |
|---|---|
| `accepted` | the first output passes every check |
| `corrected_on_retry` | the retry passes |
| `needs_human/not_in_source` | the only errors left are `not_in_source`: **no retry** when that is all there is (one call); if a fixable error sits next to it, one retry, then this status with 2 calls |
| `needs_human/still_invalid` | errors left after the retry (Ridgemont's invoice that does not add up); a retry that breaks a good field is not accepted either |
| `needs_human/no_output` | the call did not end on `end_turn` with JSON (`max_tokens`, `refusal`: whatever the text holds, even `{}`): one call, no retry, `invoice` is `None` |

The tests also check: `result.errors` holds the errors left after the last call (only `not_in_source` for the
absent PO, only `sum_mismatch` on `line_items` for Ridgemont); the retry request has the same `output_config` as the
first, and its messages are exactly `user` (the document), `assistant` (the failed JSON, parseable back to the first
output) and `user` (the feedback, with every error's code); `calls` and `cost_usd` add up both calls.

The trap is in the wording of the retry: a message that says "copy every value exactly as printed" contradicts a
`bad_vat_number` error, and the model obeys the message. Say what may change (forms) and what may not (amounts,
references: never change a value to make a check pass).

### Step 5 — The batch run, and its window

Write in `batch.py`:

- `build_requests(invoices, config)`: `invoices` is a dict of file stem to document; one request per invoice, in the
  dict's order, `custom_id` = the file stem (`INV-0701`), `params` = exactly `request_params(document, config)`
  (no `stream`). Refuse an id the API would refuse (`^[a-zA-Z0-9_-]{1,64}$`): `ValueError` for `"INV 0701"`, `""`,
  `None`, 65 characters, and `"INV-0701\n"` (a trailing newline).
- `match(results)`: a dict of `custom_id` to result. The SDK says results are "not guaranteed to be in the same
  order as requests". Two results for one id, or a result whose `custom_id` is `""` or `None`, is a `ValueError`.
- `outcomes(results)`: a dict with the four keys `succeeded`, `errored`, `expired`, `canceled`, each a sorted list of
  ids (all four keys always present).
- `to_resubmit(results)`: a sorted list of ids, `errored` and `expired` only, except an `errored` whose error is
  `invalid_request_error` (the same request fails the same way). `canceled` is reported, not resubmitted: a person
  canceled it.
- `windows(sla_hours=30, batch_hours=24)`: the longest interval between two submissions that keeps arrival to
  result within the SLA. A batch may take 24 hours (a request not processed by then **expires** and must be
  resubmitted, so it misses the SLA), so an invoice arriving just after a submission can wait the interval plus
  24 hours: 6 hours. An SLA at or under 24 hours is a `ValueError`: synchronous calls. It returns a float
(`windows(48, 24)` is `24.0`, `windows(25.5, 24)` is `1.5`), and refuses with `ValueError` a `None`, a string, a
`bool`, `NaN`, and a batch ceiling that is zero or negative.

### Step 6 — Write ADR-003

Fill in `starter/docs/adr/ADR-003-invoice-extraction.md` (one page): structured outputs vs a strict tool (and
why not a forced `tool_choice`), what the schema says and what code still checks, the retry policy, Haiku vs
Sonnet, synchronous vs Batches for the backlog and for the daily flow, with your measured tokens and costs
(`batch.nightly_cost`). No key: use the recorded figures below, and say in the ADR that they are recorded, not measured by you. Check it against [`adr-rubric.md`](adr-rubric.md), then compare with `solution/docs/adr/`.

**What we saw on the live API** (checked 17 December 2026, Haiku 5.5 and Sonnet 5.5, SDK 2.22.0, effort low):

- **0/12 on both models** with Colm's spike: valid JSON for all 12 and none entirely right, on Haiku 5.5 ($0.003) and
  on Sonnet 5.5 ($0.047, 15 times the cost in this run; 20 times per token at list price): dates as printed, VAT
  numbers with spaces, `""` and 0 for the sole traders, 4 trades forced.
- **Three 400s:** `minimum` ("property 'minimum' is not supported"), an object without `additionalProperties:
  false`, and a forced `tool_choice` on Sonnet 5.5. Haiku 5.5 accepts the forced tool. `minLength` went through
  once, but the docs list string constraints as unsupported: check lengths in code.
- **0 of 9, then 7 of 9:** a retry that also said "copy every value exactly as printed" fixed no VAT number;
  reworded, it fixed 7, and one retry dropped two line items from a correct invoice (caught as `still_invalid`).
- **12/12 with the schema's descriptions alone** ($0.0036 for 12); prompt v1 with three examples: 11/12, $0.0055,
  within the noise of 12 invoices.
- **One batch of three:** it ended in 2 to 3 minutes in a trial run, results out of order.

## Which surface, and why

The same need, "JSON whose shape is guaranteed and whose values are checked", on each surface (docs read on
17 December 2026):

- **Messages API** (this lab). `output_config.format` with a JSON schema constrains the reply; a strict tool
  (`strict: true`) constrains a tool's input instead. The 5.5 models support both; Sonnet 5.5 and Opus 5.5 reject
  a forced `tool_choice`, so a "tool used only for its schema" cannot be forced there. The Message Batches API
  takes the same requests at half the price, with no tool loop inside a request.
- **Claude Agent SDK.** `output_format={"type": "json_schema", "schema": ...}` on `query()`; the result message
  carries `structured_output`. The SDK validates against the schema and re-prompts on a mismatch; when it gives
  up, the result's subtype is `error_max_structured_output_retries`. It checks the shape, not that a total adds
  up: your `validate` still runs. Useful when the agent needs tools before answering. Not run live in this lab.
- **Claude Managed Agents.** A hosted agent with a sandbox and sessions, for long-running work with tools. A
  one-call extraction with no tools does not need it. Not checked for this lab.
- **Claude Code.** `claude -p` with `--output-format json` and `--json-schema` returns schema-checked JSON from a
  headless run, for a CI job (lab 6 runs it).

This lab's decision: Messages API with `output_config.format` on Haiku 5.5, `validate` and one retry in the
application; the Batches API where nothing waits for the answer.

## Check

```bash
uv run pytest labs/lab-03-checked-extraction/starter                 # all pass (411)
uv run pytest -m live -s labs/lab-03-checked-extraction/starter/tests/test_lab03.py   # live: needs ANTHROPIC_API_KEY, under 1 cent
cd labs/lab-03-checked-extraction/starter
uv run python -m kestrel.invoice_check                               # live: needs ANTHROPIC_API_KEY, under 1 cent
uv run python -m kestrel.invoice_check --schema-only                 # live: needs ANTHROPIC_API_KEY, under 1 cent
uv run python -m kestrel.batch submit INV-0701 INV-0705 INV-0710     # live: needs ANTHROPIC_API_KEY, under 1 cent
uv run python -m kestrel.batch collect msgbatch_...                  # the id that submit printed; live: needs ANTHROPIC_API_KEY, free
```

```powershell
uv run pytest labs/lab-03-checked-extraction/starter
uv run pytest -m live -s labs/lab-03-checked-extraction/starter/tests/test_lab03.py   # live, under 1 cent
cd labs\lab-03-checked-extraction\starter; uv run python -m kestrel.invoice_check     # live, under 1 cent
uv run python -m kestrel.invoice_check --schema-only                                  # live, under 1 cent
uv run python -m kestrel.batch submit INV-0701 INV-0705 INV-0710                      # live, under 1 cent
uv run python -m kestrel.batch collect msgbatch_...                                   # the id that submit printed; free
```

The `cd` line leaves you in `starter/`: the commands after it run from there.

The live test runs INV-0702 (the `03/01/27` date) and INV-0711 (the UTR) through your `extract` on Haiku 5.5 and
prints the status, the date, the VAT number and the cost. Then compare with `solution/`: `kestrel/invoices.py` and
`kestrel/batch.py` open with a table of every case. Write yours before you read them.

## Going further

- `validate` checks that `category` is on the list and that `other` has its detail, but not that it is *right*:
  decorating filed as `damp` passes every check. What would? (A second model
  as a reviewer, a sample checked by Colm, the purchase order's own trade?) Price each.
- A UK VAT number has a check digit (a weighted sum modulo 97). Add it to `bad_vat_number`: which of the 12
  invoices would fail, and is that the model's fault?
- The system prompt and schema are about 2,900 input tokens per invoice, the same every time. Mark the system
  prompt with `cache_control` and measure the second request's `cache_read_input_tokens`.
- **On your own project:** pick one structured output your code consumes today. Which of its values does any
  code check, and which field would the model fill in rather than leave empty?

## What the exam asks about this

Structured outputs (`output_config.format`) or a strict tool for guaranteed shape, and what they do not
guarantee (sums, dates, values not in the source); nullable fields so the model can say "absent" instead of
inventing; an enum with `other` plus a detail field, and `unclear`; explicit criteria instead of "be accurate";
few-shot examples for ambiguous cases and varied layouts; validate in code, retry with the document, the failed
output and the specific errors; no retry when the information is absent from the source; `tool_choice` `auto`,
`any` and a forced tool; the Message Batches API: 50 % cheaper, up to 24 hours (then unprocessed requests expire and must be resubmitted), no promise of a faster result, `custom_id`
matching, resubmitting only failed requests, not for blocking workflows. The revision sheet of **D4** in the
training by domain covers the facts.

Docs: [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) ·
[Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing) ·
[Prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices) ·
[Agent SDK structured outputs](https://code.claude.com/docs/en/agent-sdk/structured-outputs)
