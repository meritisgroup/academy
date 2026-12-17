# ADR-002 — Models, effort and context for the Safety Desk

- **Status:** proposed
- **Date:** 2027-01-22 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Hamid Rahimi (FinOps), Yuki Tanaka (clinical quality),
  Rafael Duarte (pharmacovigilance).

## Context

<!-- Hamid's invoice: what runs where, what it costs per case and per day, the 0 % cache hit rate, the 400s after
     the prefill, the agent that forgets. Two or three sentences. -->

## Requirements stated

<!-- The bars, who agreed each one and when (data/quality-bars.json), the eval set (size, serious / not serious),
     the arrangement of each organisation. Nothing you assumed. -->

## Options

<!-- The nine model x effort configurations measured; the request layouts (current, cache-ordered); the context
     strategies (context editing, compaction, memory tool, client-side trimming). -->

## Decision

<!-- Per workload: model, effort, the measured values against each bar, cost per case.
     The request layout: render order, the breakpoint, what goes after it, no prefill.
     Per long-running agent: the context strategy and the feature it relies on. -->

## What rules each rejected option out

<!-- Each rejected configuration with the bar it fails, as counts with denominators ("1 of 16 serious cases
     missed"). The "to be safe" configuration with its cost. The prefill with the API's answer. Context editing
     and compaction in verdanne-phi with the eligibility table and its date. -->

## Consequences

<!-- What this costs or constrains: two models to watch, a cache to keep warm, what the eval set is too small to
     prove, the client-side trimming you now maintain. -->

## Review trigger

<!-- The observable events that send you back to the measurement: a new model or model version, a change of
     prompt or of the VTERM guide, a deprecation notice, sampled reviews drifting, a bar renegotiated. -->
