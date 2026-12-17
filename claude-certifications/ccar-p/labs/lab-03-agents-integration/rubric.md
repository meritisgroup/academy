# Lab 3 — ADR-003 self-check

Score your ADR before you open `solution/adr/ADR-003-agents-and-integration.md`. One point per criterion that a
colleague could verify by reading your ADR alone. 6 of 8 or more: ready for Astrid's signature.

| # | Criterion | Observable in the ADR |
|---|---|---|
| 1 | Every boundary has an owner | Orchestrator, workers, gateway, each MCP server and the safety database each have a named owner (a person or a team), and the ADR says who changes an allowlist. |
| 2 | What crosses each boundary is listed | For the orchestrator-to-worker boundary: the brief's fields (objective, declared inputs, output schema, tools) and what never crosses (the transcript, other workers' tasks). For the gateway: tool calls in, results out. |
| 3 | Least privilege is a table, not a sentence | Each agent with its exact tools, the effect of each (read or write), and the one agent allowed to write. |
| 4 | Enforcement is in code, outside the model | The ADR says where each rule is enforced (gateway allowlist, `make_brief`, the idempotency key in the gateway) and that a prompt instruction is not a control. |
| 5 | Skill or MCP is decided per resource | Each resource with its kind and the property that decides it (live, writes), and the PHI organisation's fallback with the eligibility table's date. |
| 6 | The MCP client's attack surface is named | SSRF in OAuth discovery (the URLs it refuses, decimal and mapped forms included, DNS checked), per-client consent with exact redirect URIs, and the spec version read. |
| 7 | Retries are safe by construction | The write tool's key: what it is made of, why not the wording or a random value, what a replay returns to the model, with the measured 3 versus 6 queries. |
| 8 | Costs and limits are stated | Tokens per worker request (brief versus transcript) and the number of requests orchestrator-workers adds, which is what the lab measures, and what the tests do not prove (DNS rebinding between check and use, injection: lab 6). |

## A worked "good" excerpt

> **Orchestrator to worker.** A worker receives a brief built by `make_brief`: a one-sentence objective, the
> inputs its catalog entry declares (at most 200 characters each, 1,500 in all), its output schema and its tools,
> both taken from `mcp-servers.json`, never from the plan. The orchestrator's history never crosses: on 17 Dec
> 2026 it cost 7,080 input tokens per worker request with the 14 tools, against 498 to 890 for a brief and its
> allowlist. *Owner of the catalog:* Soren Lund; an allowlist change is a reviewed pull request.
> **Write tools.** Only `case-reviewer` holds one, `open_safety_query`. The gateway computes its idempotency key
> from investigation, case and topic: a retried worker reworded all three of its questions on the live API, so a
> key from the wording, like a random key per call, would have opened 6 queries instead of 3.

What makes it good: every rule has a place where it is enforced and a person who owns it, and the numbers are
measured. What would make it weak: "agents only get the context and tools they need."
