# ADR-003 — How invoices become ledger lines we can trust

- **Status:** accepted
- **Date:** 2027-01-08
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Colm Brady, accounts payable)
- **Author:** Meritis architect

## Context

Colm keys about **600 contractor invoices a month**; December's 600 are waiting. His spike ("Extract the invoice
below into JSON. Be accurate.", a schema where every field is a required string and the category one of five
trades) returned valid JSON for all **12** sample invoices and got **none** entirely right, on Haiku 5.5 ($0.003
for the 12) and on Sonnet 5.5 ($0.047) alike: 11 dates copied as printed, 9 of 9 VAT numbers with spaces, `""` and
£0 VAT for the 3 sole traders, 4 jobs forced into the wrong trade, a missing PO as `""` (asked three times), and
an invoice whose items add up to £1,180.00 against a sub-total of £1,108.00, accepted. His `minimum: 0` made every
request a 400.

Measured on 17 December 2026, Haiku 5.5, the same 12 (`kestrel.invoice_check`):

- new schema **without** field descriptions, Colm's prompt: the checks rejected 10 first outputs. A retry that
  said "copy every value exactly as printed" corrected **0 of 9** VAT numbers; reworded, it corrected **7**, and
  one retry dropped two line items from a correct invoice (caught: `still_invalid`). Decorating filed as `damp`
  passed every check;
- new schema **with** descriptions, Colm's prompt: **12/12**, $0.0036;
- the same with prompt v1 (criteria and three examples): **11/12** (a `category_detail` of "security" for a
  locksmith), $0.0055. About 2,850 input and 320 output tokens per invoice.

## Options considered

- *Forced tool for the schema.* `tool_choice` `tool` is a 400 on Sonnet 5.5; `output_config.format` gives the same
  guarantee with `tool_choice` left alone. Rejected.
- *Schema only, or schema and checks.* The schema fixes shape and absence (null branches, `other`, `unclear`); it
  cannot say that items add up, that a date is not in the future, or that a value is on the invoice. Both.
- *Retry policy.* The same request again returns the same answer (three `""`). One retry with the document, the
  output and the exact errors corrected 7 of 9 format errors; a retry for a PO that is not on the invoice cannot
  succeed. One retry, never for `not_in_source`.
- *Haiku or Sonnet.* Same 12/12 once the schema is right; Sonnet costs 20 times as much per token.
- *Synchronous or Batches.* At the measured tokens, 600 invoices cost **$0.27** synchronous on Haiku, **$0.13** as
  a batch ($5.34 and $2.67 on Sonnet). A batch may take 24 hours: under a 30-hour SLA it must be submitted at
  least every **6 hours**. Our batch of 3 ended in 1 min 35 s, results in a different order from the requests.

## Decision

Haiku 5.5 with `output_config.format` = `INVOICE_SCHEMA` and `prompts/extract_v1.txt`; every output goes through
`validate`, with one retry carrying the errors, and `needs_human/*` lands in Colm's queue. December's backlog runs
as one batch tonight (`kestrel/batch.py`, matched by `custom_id`, errored and expired resubmitted); the daily flow
(about 30 a day) runs synchronously on arrival.

## Consequences

- Colm stops keying and works a queue: on the sample, 2 of 12 (no PO; a sub-total that does not add up).
- The category is not checked by code; prompt v1 stays for the rules a reviewer can read, at $0.0002 more per
  invoice, and is dropped if a larger sample shows the schema alone does as well.
- The batch saves $0.13 on the backlog; for the daily flow it would save under $0.15 a month and add a 6-hourly
  job, so we do not use it there.

## How we will know it was wrong

Reviewed with Colm on Friday 5 February 2027:

- Colm checks 20 accepted invoices a week by hand: **more than 1 wrong field in 20** reopens this ADR;
- `needs_human` above **15 %** of a week's invoices;
- any batch result that cannot be matched to an invoice, or any invoice older than **30 hours** without a status.
