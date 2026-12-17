# Lab 6 — ADR-006 and risk register self-check

Score your ADR and your register before you open `solution/adr/`. One point per criterion that a colleague could
verify by reading them alone. 6 of 8 or more: ready for Astrid's signature and for Ngozi's audit file.

| # | Criterion | Observable in the ADR or the register |
|---|---|---|
| 1 | The data check is in one place, before the call | Where it runs (one function every call goes through), what it reads (data class, organisation, the features in the body, wrappers included), and that a refused request makes no HTTP call. |
| 2 | A refusal is never turned into a re-route | What happens after the API's 400 or the check's refusal for PHI: halt and change the request; the fact that rules out "send it to the other organisation" (HIPAA readiness per organisation, the arrangement of each). |
| 3 | A person approves what cannot be undone | Which tools are irreversible and who says so; the policy each gets (`always_ask`, not `auto`), with the documented defaults it overrides; what happens to a tool, a policy or a server the linter cannot read. |
| 4 | The fix reaches the sessions that already run | That an agent update applies to new sessions only; how running sessions are found, compared on their tools, and updated while idle, custom tools with their policy. |
| 5 | Each sponsor is bounded, and the bounds fit | One workspace per sponsor, spend and rate limits for every model it uses, each below the organisation's and their sum no more; why the default workspace does not count. |
| 6 | The audit comes from the platform | Records built from tool events and confirmations, with the outcome of each call; the agent's own messages excluded, with the example that shows why; unreadable events reported. |
| 7 | Injection is bounded by structure, and measured | The allowlist and `always_ask` named as the controls, tags and prompt lines as hopes; the suite's measures (executed writes, false refusals), its result, and what the live run did and did not show. |
| 8 | The register ranks by what is left | Exposure and residual per risk; residual lowered only by enforced controls; the order that results, with an owner and a date for each next action. |

## A worked "good" excerpt

> **Irreversible tools.** `submit_to_authority`, `open_safety_query`, `send_report_email`, `bash`, `web_fetch`,
> every tool not in Soren's catalogue and every tool an MCP server adds later are irreversible. Each must be
> exactly `always_ask`: MCP toolsets default to it, the agent toolset and custom tools default to `always_allow`,
> and `auto` "is not a human checkpoint" (permission policies page, 17 Dec 2026). The linter runs in CI and before
> every agent or session update; a policy it cannot read (`Always_Ask`, `null`, a nested entry) fails the build.
> Version 2 removed the `submissions` server, but `sesn_lit_0209` still runs version 1's tools: it is interrupted
> and updated today, and every non-terminated session is compared on its tools after each agent update. Audit
> event `sevt_004` shows SC-0003 was submitted on 12 February without a confirmation, while the agent wrote "I did
> not submit anything": Dr. Kaya reviews it with the authority on 18 February.

What makes it good: the rule, the documented defaults it overrides, what fails closed, how running sessions are
reached, and the evidence taken from events. What would make it weak: "the agent is instructed never to submit
without approval."
