# ADR-003 — Agents and integration boundaries for signal investigation

- **Status:** accepted (reference answer of lab 3)
- **Date:** 2027-01-29 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Soren Lund (security), Rafael Duarte (pharmacovigilance),
  Dr. Elif Kaya (safety physician).

## Context

Soren's review of the signal-investigation prototype (25 January) found every worker given the orchestrator's
80-message history and all 14 tools of four MCP servers, a retried worker that opened the same three queries to
the sites twice, an MCP proxy that let a second client ride on the consent given to the first, and an MCP client
that fetched `http://169.254.169.254/latest/meta-data/` because a server named it as its authorization URL.

## Requirements stated

- Signal investigation is open-ended and parallel: orchestrator-workers in `verdanne-general`, on pseudonymised
  data (ADR-001).
- The safety database is pseudonymised; the literature and labels are public (`data/mcp-servers.json`).
- A site must answer every query it receives: a duplicate query is work imposed on a trial site.
- Dr. Kaya approves the Signal Desk client once, for the scopes she sees, at its registered redirect URI.

## Options

- Handing work to a worker: (a) the whole transcript; (b) a free-text summary written by the orchestrator;
  (c) a typed brief built by code from the plan.
- Giving tools: (a) one shared set of 14; (b) per-agent lists written in each prompt; (c) per-agent allowlists
  enforced by a gateway.
- Per resource: an Agent Skill, a prompt block, or an MCP server.
- The write: no key; a random key per call; a key from the question's wording; a key from the query's identity.

## Decision

| Boundary | Owner | What crosses | What is refused there |
|---|---|---|---|
| orchestrator to worker | platform team (Tomasz) | a brief: objective, declared inputs, output schema, tools from the catalog | undeclared inputs, values over 200 characters, briefs over 1,500, any history |
| worker to gateway | Soren Lund (catalog and gateway) | tool calls by exact name | any name not exactly in the agent's allowlist (`tool_not_allowed`) |
| gateway to MCP servers | each server's owner | calls, results; OAuth discovery URLs | non-HTTPS, userinfo, private addresses in any notation, unresolvable names; consent not given to this client at this redirect URI |
| gateway to safety database | Rafael Duarte | `open_safety_query` with a key computed by the gateway | a second effect for the same key; a key reused for another query |

| Agent | Tools | Writes |
|---|---|---|
| orchestrator | none | no |
| case-counter | `count_cases` | no |
| literature-reviewer | `search_literature`, `fetch_abstract` | no |
| label-checker | `read_label` | no |
| case-reviewer | `list_case_ids`, `get_case_summary`, `open_safety_query` | yes, one tool |

An allowlist changes only by a reviewed change to `mcp-servers.json`; a prompt never grants a tool.

| Resource | `verdanne-general` | `verdanne-phi` |
|---|---|---|
| VTERM guide, signal procedure SOP-PV-014 (static know-how) | Agent Skill | cached prompt block: Agent Skills "HIPAA eligible: No" (eligibility table, checked 17 Dec 2026) |
| safety database, literature (live, writes) | MCP through the gateway | MCP through the gateway |

The idempotency key of `open_safety_query` is a hash of investigation, case and topic, computed by the gateway.
A replay returns the first query id with the status `already_open_no_new_query_sent`.

## What rules each rejected option out

- **The whole transcript.** 7,080 input tokens per worker request with the 14 tools, against 498 to 890 for a
  brief and its allowlist (`count_tokens`, Haiku 5.5, 17 Dec 2026); the prototype's literature worker used about
  23,500 input tokens per run instead of 3,786. And it hands each worker another investigation's notes.
- **A free-text summary.** Nothing checks what it contains: a summary can carry the transcript in other words.
- **One shared set of 14 tools.** Seven write or export tools in reach of workers that only read. The literature
  worker did not call one in three runs; least privilege is for the run that goes wrong (lab 6).
- **Allowlists in the prompt.** A prompt is not a control: the gateway is the only place a refusal cannot be
  talked out of.
- **A random key per call, or a key from the wording.** The case reviewer run twice opened 6 queries with a
  random key and 3 with ours; on the retry it reworded all three questions, so a key from the wording would also
  have doubled them.
- **A bare `created: false` on a replay.** Haiku read it as "the sites may not have received them" and said so.
- **Validating URLs with `ipaddress` alone.** It rejects `2852039166`, which a URL parser (browsers) or an
  `inet_aton`-style resolver (glibc, macOS) turns into 169.254.169.254 (Windows' `getaddrinfo` does not, but the
  client library might): a check that falls back to "it is a name" fails open.
- **Consent keyed by user only.** That is the confused deputy of the MCP security best practices (spec
  2026-07-28): a client that registered itself (Dynamic Client Registration, deprecated in the 2026-07-28 spec but still
  exploitable where supported) with its own redirect URI inherits a consent it never got.

## Consequences

- One more component in every tool path: the gateway, its catalog and its tests are Soren's to maintain.
- A brief can be too narrow: a worker that needs an input it does not declare fails, and the catalog changes.
- Orchestrator-workers costs more than one agent; it is kept for open-ended, parallel investigations only.
- The offline tests do not prove DNS stability between the check and the HTTP request: OAuth discovery goes
  through the egress proxy, which pins the address. Injection through an abstract is tested in lab 6.

## Review trigger

- A new tool, a new server, or a tool whose effect changes from read to write.
- A new worker, or a worker that needs an input it does not declare.
- A new version of the MCP specification or of its security best practices.
- The MCP connector or Agent Skills marked HIPAA-eligible on the API and data retention page.
