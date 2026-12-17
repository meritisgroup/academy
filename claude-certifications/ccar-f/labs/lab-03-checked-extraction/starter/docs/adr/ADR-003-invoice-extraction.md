# ADR-003 — How invoices become ledger lines we can trust

- **Status:** proposed
- **Date:** 2027-01-08
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Colm Brady, accounts payable)
- **Author:** you, Meritis architect

> The question Priya asked: "How do we turn invoices into ledger lines we can trust, at the lowest cost, with
> December's backlog matched to purchase orders by Monday and every new invoice within 30 hours?"
> One page. Check it against `../../../adr-rubric.md`.

## Context

<!-- What the spike did on the 12 sample invoices, in numbers: how many entirely right, which fields went wrong
     and how often, on which models, at what cost. The volume (600 a month, December's 600 waiting) and the 30 h. -->

## Options considered

<!-- At least: structured outputs vs a strict tool (and a forced tool_choice); what the schema expresses vs what
     code checks; retry policy (none, the same request again, once with the errors); Haiku vs Sonnet;
     synchronous calls vs the Batches API, for the backlog and for the daily flow. For each: what it guarantees,
     what it costs, how it fails. -->

## Decision

<!-- Two or three sentences someone could check in kestrel/invoices.py, prompts/extract_v1.txt and
     kestrel/batch.py. -->

## Consequences

<!-- What Colm now does (the needs_human queue), what code checks and what it cannot (the category), what stays a
     risk. -->

## How we will know it was wrong

<!-- Signals that can be counted, with a threshold and a date. -->
