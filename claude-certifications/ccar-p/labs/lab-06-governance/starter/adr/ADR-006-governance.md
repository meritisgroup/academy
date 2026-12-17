# ADR-006 — What the Safety Desk enforces before regulated data or an irreversible action leaves it

- **Status:** proposed
- **Date:** 2027-02-17 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Ngozi Adeyemi (DPO), Soren Lund (security architect), Dr. Elif Kaya
  (safety physician), Hamid Rahimi (FinOps). **Informed:** Oren Vale (Quillmoor Therapeutics), Halvern Biologics.

## Context

<!-- Ngozi's audit of 16 February: the context-editing fallback of 4 February, submit_to_authority under
     always_allow, the session that kept a removed tool, Quillmoor's runaway job of 10 February, the abstract that
     asked for a query on every case. Two or three sentences. -->

## Requirements stated

<!-- The BAA and the HIPAA-ready organisation (what it covers, feature by feature); Dr. Kaya signs every submission;
     the second sponsor's contract (isolation, its own budget); an audit trail Ngozi can defend. -->

## Options

<!-- Where the data check runs (in each caller, in one function every call goes through, nowhere and trust the
     400); what happens after a refusal (retry elsewhere, halt); how an irreversible tool is gated (prompt
     instruction, auto, always_ask, disabled, removed from the agent); how a fix reaches running sessions; one
     workspace per sponsor or one organisation per sponsor; where the audit comes from (the agent's summary, the
     events); how the injection risk is reduced (tags, instructions, allowlist, always_ask). -->

## Decision

<!-- check_request before every call, PHI never re-routed; the linter rule and when it runs (agent update, session
     update, CI); the session update pushed to every non-terminated session; the workspaces and their limits, summing
     to no more than the organisation's; the audit records and findings; the injection suite in CI. -->

## What rules each rejected option out

<!-- The documented fact or the number for each: the 400 that the fallback turned into a leak; auto "is not a human
     checkpoint"; MCP toolsets default to always_ask and someone changed it; "Running sessions keep the toolset
     configuration you created them with"; an unset workspace limit matches the organisation's; the summed
     proposal (6 M ITPM against 5 M); the agent's message of 12 February against its events; the 4 writes in 12
     live runs without an allowlist. -->

## Consequences

<!-- What each control costs (a person per submission, a confirmation step in the client, a 429 for the sponsor that
     exceeds its share); who keeps the tool catalogue and the risk register current; what the offline tests do not
     prove (no PHI organisation was called live, no session ran a model turn). -->

## Review trigger

<!-- A new sponsor, a new tool on an MCP server, a change to the eligibility table, a new permission policy type or
     reason code, an injection that gets a write past the suite. -->
