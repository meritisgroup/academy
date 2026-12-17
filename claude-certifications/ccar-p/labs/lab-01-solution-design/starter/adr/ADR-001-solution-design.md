# ADR-001 — Safety Desk solution design

- **Status:** proposed
- **Date:** 2027-01-15 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Ngozi Adeyemi (DPO), Rafael Duarte (pharmacovigilance),
  Dr. Elif Kaya (safety physician).

## Context

<!-- What is being decided, and why now. Two or three sentences: the go-live review, the previous vendor's draft. -->

## Requirements stated

<!-- Only what someone stated, with who stated it and where it is written (data/workloads.json, Ngozi, Rafael).
     Data class, volume, deadline, interactivity, reversibility, per workload. No requirement you invented. -->

## Options

<!-- For the platform: Messages API (real time), Message Batches API, Claude Managed Agents; one or two organisations.
     For each workload: the patterns you considered. Include the previous vendor's draft as an option. -->

## Decision

<!-- One line per workload: pattern, surface, organisation, gate (who approves, or who samples). -->

## What rules each rejected option out

<!-- For each rejected option, the stated fact that rules it out, with its source and date
     (e.g. "Message Batches: HIPAA eligible = No, feature eligibility table, checked 2026-12-17").
     "Simpler", "safer" or "better" are not facts. -->

## Consequences

<!-- What this costs or constrains: two organisations to run, no batch discount on PHI, a person in the loop
     and their capacity, what the schema may not contain. -->

## Review trigger

<!-- The observable events that reopen this decision (a row of the eligibility table changes, a volume doubles,
     a new sponsor, an audit finding). -->
