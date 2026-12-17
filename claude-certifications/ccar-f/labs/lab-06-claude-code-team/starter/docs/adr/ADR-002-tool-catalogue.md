# ADR-002 — Which tools each agent gets, how they fail, and where they come from

- **Status:** accepted
- **Date:** 2027-01-05
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Ravi Menon, lead developer; Hana Sato, DPO)
- **Author:** Meritis architect

## Context

On Monday 4 January, between 09:40 and 10:00, Kestrel's repairs database timed out. Ravi's `search_repairs`
caught the timeout and returned `[]`, and Owen Pryce, who has **three** open repairs, was told the assistant could
"not see any repairs on your record"; the desk ticket said the same, so the desk would have called him to ask
again. Every agent (intake, scheduling, reporting) received the same **14 tools**, including `get_data` (any SQL)
and `fetch_url` (any address). The linter finds **35** defects in that catalogue: 14 descriptions of one sentence,
none saying when to use the tool, two pairs that share over 60 % of their words, two unconstrained parameters, and
13 tools per role against a limit of 5. The maintenance system's bearer token was committed in `.mcp.json`.

Ravi's log shows **9 wrong picks in 40** intake requests, and he forced `tool_choice: any`, which Sonnet 5.5 rejects
with a 400. Measured on 17 December 2026 with Haiku 5.5 on the same 40 requests: the old catalogue picks right
**39/40** with a neutral prompt, and **16/40** with Ravi's line "always look them up first with search_repairs";
the new catalogue with the same kind of line also falls to **16/40**. The wrong picks came from the prompt line,
not from the model, and not mainly from the descriptions.

## Options considered

- *Force the tool* (`tool_choice` `any` or `tool`). A 400 on Sonnet 5.5, Opus 5.5 and the Fable/Mythos 5.x models; on models that accept it, it forces a call
  on every turn, so the agent can never answer. Rejected.
- *Better descriptions only.* Needed (3-4 sentences, "Use when" and "Do not use ...: use X"), but measured: they do
  not beat an "always" line in the system prompt. Kept, with the line removed.
- *One catalogue for every agent* vs *a catalogue per role.* One list gives the reporting agent `book_contractor`
  and the intake agent arbitrary SQL. Per role: at most 5 tools plus `escalate_to_human`, and the gate reads the
  role's catalogue, so a tool outside the role is `unknown_tool`.
- *Errors.* "Operation failed" and `[]` for a failure vs a JSON body with `category` (`transient`, `validation`,
  `business`, `permission`), `retryable` and `next_step`. Only the second lets the model retry a timeout once and
  hand over, which Sonnet 5.5 did live.
- *MCP server for the maintenance system.* A generic community server for the maintenance package would expose its
  whole API, writes included; a small custom server exposes only the lookups our roles need, with our error
  categories and no write path. Custom server, because the workflow is Kestrel-specific; the community server stays a reference.
- *Repair categories.* As a tool, each agent would call it to learn the list; as an MCP **resource**, the list is
  read once by the application. Resource.

## Decision

Each agent gets `tools_for(role)` from `kestrel/catalogue.py` (intake 5 + `escalate_to_human`, scheduling 4 + 1,
reporting 3 + 1); `lint_catalogue` must return nothing in CI. Tools return structured errors from
`tool_error`, and a failed lookup is never an empty one. The team's `.mcp.json` names
`${KESTREL_MAINTENANCE_TOKEN}` and `scan_for_secrets` runs on it before every commit.

## Consequences

- A new tool needs a role, a description that passes the linter and an error category for each failure.
- The model still chooses among the role's tools: the descriptions and the prompt are reviewed together.
- Every developer sets `KESTREL_MAINTENANCE_TOKEN` in their own environment; the committed token is revoked today
  (it stays in the Git history).
- The linter is a heuristic: a description can pass it and still mislead. The tool-choice measurement is the
  check that counts.

## How we will know it was wrong

Reviewed with Ravi on Monday 1 February 2027:

- tool-choice accuracy on the 40 logged requests below **38/40** on the cheap model;
- any reply that says "no repair" while the repairs system logged a timeout (target: **0**);
- more than **2 `tool_unavailable` tickets a week** outside a known outage: the retry advice or the timeout is wrong;
- any finding of `scan_for_secrets` on a commit.
