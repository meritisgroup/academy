# ADR-002 — Which tools each agent gets, how they fail, and where they come from

- **Status:** proposed
- **Date:** 2027-01-05
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Ravi Menon, lead developer; Hana Sato, DPO)
- **Author:** you, Meritis architect

> The question Ravi asked: "The model keeps picking the wrong tool. Do we force it, or do we rewrite the
> descriptions?" The question Hana asked: "Why is the maintenance system's token in the repository?"
> One page. Check it against `../../../adr-rubric.md`.

## Context

<!-- What happened on 4 January, in numbers: the outage and Owen's three repairs, the 9 wrong picks in 40 logged
     requests, what your measurement says caused them, the 14 tools every agent received, the token. -->

## Options considered

<!-- At least: forcing the tool (tool_choice) vs better descriptions vs removing the prompt line; one catalogue vs
     a catalogue per role; a custom MCP server for the maintenance system vs the community one; the repair
     categories as tools vs as MCP resources. For each: what it guarantees, what it costs, how it fails. -->

## Decision

<!-- Two or three sentences someone could check in kestrel/catalogue.py, kestrel/tools.py and mcp/.mcp.json. -->

## Consequences

<!-- What the team now maintains (the catalogue, the linter, the error categories), what stays a risk. -->

## How we will know it was wrong

<!-- Signals that can be counted, with a threshold and a date. -->
