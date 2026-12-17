# ADR-003 — Agents and integration boundaries for signal investigation

- **Status:** proposed
- **Date:** 2027-01-29 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Soren Lund (security), Rafael Duarte (pharmacovigilance),
  Dr. Elif Kaya (safety physician).

## Context

<!-- Soren's review of 25 January: the transcript sent to every worker, the 14 tools, the doubled queries, the
     forwarded consent, the metadata URL fetched. Two or three sentences. -->

## Requirements stated

<!-- What the investigation must do (signal SIG-2027-003), the data class of each server (data/mcp-servers.json),
     the organisation it runs in (ADR-001), and the rule that a site answers every query it receives. -->

## Options

<!-- How to hand work to a worker (transcript, summary, typed brief); how to give tools (one shared set, per-agent
     allowlist in the prompt, per-agent allowlist in a gateway); Skill or MCP per resource; how to make the write
     safe to retry (none, random key, key from wording, key from the query's identity). -->

## Decision

<!-- The boundaries and their owners: orchestrator, workers, gateway, MCP servers, safety database.
     What crosses each boundary, and what the gateway refuses there (allowlist, URL, consent, idempotency).
     The allowlist table. Skill or MCP per resource and organisation. -->

## What rules each rejected option out

<!-- The fact or the measurement that rules out each one: tokens per request, the write tools in reach, the
     queries opened twice, the consent cookie of the confused deputy, the decimal form of 169.254.169.254. -->

## Consequences

<!-- What this costs or constrains: a catalog to own and review, a gateway in every path, briefs that can be
     too narrow, what the offline tests do not prove (DNS between check and use, injection). -->

## Review trigger

<!-- The observable events that reopen the decision: a new tool or server, a new worker, a new MCP spec version,
     a tool's effect changing from read to write, the MCP connector or Agent Skills becoming HIPAA-eligible. -->
