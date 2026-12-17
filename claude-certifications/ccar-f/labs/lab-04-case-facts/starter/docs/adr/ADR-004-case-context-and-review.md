# ADR-004 — What the assistant's context holds in a long case, and where people stay in the loop

- **Status:** proposed
- **Date:** 2027-01-11
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Tomás Ferreira, repairs desk)
- **Author:** you, Meritis architect

> The questions Priya asked: "What does the assistant keep in mind in a case that lasts two weeks, so it never
> tells a tenant the wrong amount or the wrong day again? When does a person take over, and what do they receive?
> And can we stop reviewing triage when the model says it is 90 % sure?"
> One page. Check it against `../../../adr-rubric.md`.

## Context

<!-- What happened to Gwen on 11 January, in numbers: what the assistant told her and what Kestrel's systems say,
     with and without a summary, on which models. Darius and Sunita. What Tomás receives. Priya's 96 %, and gas. -->

## Options considered

<!-- At least: no summary (the whole transcript); a summary the model writes on request; the API's compaction
     (on demand, or at a token threshold); a facts block rebuilt from the systems of record; context editing of old
     tool results; whole records vs trimmed ones. Escalation by the model's judgement vs explicit criteria in code.
     One accuracy figure vs accuracy per segment. For each: what it guarantees, what it costs, how it fails. -->

## Decision

<!-- What every request contains, in order, with its token budget (measured). Who decides an escalation, on which
     criteria, and what the desk receives. Which triage segments stop being reviewed, and what is still sampled.
     Someone should be able to check it in kestrel/context.py, kestrel/chat.py, kestrel/escalation.py and
     kestrel/review.py. -->

## Consequences

<!-- What Tomás's desk does differently; what the summary may still lose and why that is acceptable; what the
     facts block cannot know (a promise made only in the chat). -->

## How we will know it was wrong

<!-- Signals that can be counted, with a threshold and a date. -->
