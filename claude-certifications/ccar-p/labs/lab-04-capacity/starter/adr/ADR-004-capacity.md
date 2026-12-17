# ADR-004 — Capacity, routing and limit errors for the Safety Desk

- **Status:** proposed
- **Date:** 2027-02-05 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Hamid Rahimi (FinOps, cost and capacity), Rafael Duarte
  (pharmacovigilance), Ngozi Adeyemi (data protection).

## Context

<!-- Hamid's list of 3 February: the two hours of 429s on the audit day, the night backlog refused on Batches, the
     six hours of retries after the spend cap, the workspace per team. Two or three sentences. -->

## Requirements stated

<!-- The deadlines (triage within 4 h, the night backlog before 08:00, screening within 7 days), the data class
     and organisation of each job (ADR-001), the model and effort of intake (ADR-002), and what a halt means for
     the regulatory clock. -->

## Options

<!-- How to size (the average minute or the burst; what each limiter counts); the levers (a higher tier, a
     workspace limit, more caching, Batches); where the night backlog runs; how limit errors are handled (retry
     all, or classify); how workspaces are cut (per team, per workload). -->

## Decision

<!-- The burst-minute table: required, limit that applies, utilisation, limit to set, per limiter, with the
     measured request shape and the rate limits page's date. The route per job. The batch result handling per
     result type. The action and the owner per limit error. The workspace layout. -->

## What rules each rejected option out

<!-- The number or the documented fact for each: 35,415 against 3,901 input tokens, 15,360 against 1,500 output
     tokens, the tier's share actually used, "HIPAA eligible: No", the 24-hour window, the spend cap's missing
     retry-after, the cache hit rate in one workspace and in three. -->

## Consequences

<!-- Who owns the workspace limits and when they are reviewed; who is paged on a halt; what the capacity model
     does not size (bursts inside the minute, ramp limits); what the offline tests do not prove. -->

## Review trigger

<!-- The observable events that reopen the decision: a bigger burst, a 429 that is not a ramp limit, a new model
     or effort for intake, Batches becoming HIPAA-eligible, a change of tier or of cache isolation. -->
