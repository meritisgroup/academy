# ADR-002 — Models, effort and context for the Safety Desk

- **Status:** accepted (reference answer of lab 2)
- **Date:** 2027-01-22 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Hamid Rahimi (FinOps), Yuki Tanaka (clinical quality),
  Rafael Duarte (pharmacovigilance).

## Context

Intake and triage run on Claude Opus 5.5 at high effort: $0.040 per case, about $24 a day at 600 cases. The prompt
cache hit rate is 0 % because the system prompt starts with the date and the case id. An assistant prefill added
to force JSON makes every intake call fail with `400`. The signal-investigation agent loses its early findings
after about an hour.

## Requirements stated

| Workload | Bar | Kind | Agreed by, when |
|---|---|---|---|
| `ae-intake` | field accuracy ≥ 95 % | target | Yuki, 15 January, before the run |
| `seriousness-triage` | serious cases missed ≤ 0 | bound, counted on cases | Rafael, 15 January |
| `seriousness-triage` | false alarms ≤ 10 % of non-serious cases | target | Dr. Kaya (review queue capacity), 15 January |

Eval set: Yuki's 40 cases, 16 serious and 24 not, each run once per configuration on 18 January
(`data/tier-effort-runs.jsonl`). `verdanne-phi` has HIPAA readiness, `verdanne-general` is standard (ADR-001).

## Options

- Nine configurations: Haiku 5.5, Sonnet 5.5, Opus 5.5, each at low, medium and high effort.
- Request layout: (a) as today, date and case id in the system prompt, prefill for JSON; (b) tools, constant
  system prompt, the VTERM guide, one breakpoint, then the case and the question; the shape from structured output.
- Context, per long-running agent: context editing, threshold compaction, the memory tool, client-side trimming.

## Decision

| Workload | Model, effort | Measured against the bars | Cost per case |
|---|---|---|---|
| `ae-intake` | Haiku 5.5, medium | 192 of 200 fields (96.0 %) | $0.00026 |
| `seriousness-triage` | Sonnet 5.5, low | 0 of 16 serious missed; 2 of 24 false alarms (8.3 %) | $0.00449 |

Effort is pinned per workload in the configuration, never varied per request.

Request layout (b), checked by tests: two cases built by `build_request` have byte-identical prefixes up to the
breakpoint on the VTERM guide; nothing per case (date, case id, report) comes before it. On the live API (Haiku
5.5, 17 Dec 2026) the first case wrote 2,251 tokens to the cache and the second read them, for 80 % less on that
call. The answer's shape comes from `output_config.format`; a request ending with an assistant message is refused
in code before it is sent.

| Agent | Organisation | Strategy |
|---|---|---|
| `signal-investigator` | `verdanne-general` | memory tool: findings written to storage we run, read back in a new window |
| `signal-worker` | `verdanne-general` | context editing (clear old tool results) |
| `site-query-chat` | `verdanne-general` | threshold compaction |
| `case-coding-agent` | `verdanne-phi` | client-side trimming of old tool results |
| `narrative-assistant` | `verdanne-phi` | client-side summary of earlier turns |

## What rules each rejected option out

- **Opus 5.5 high for both workloads (today).** It meets every bar, at $0.0202 per case per workload: 78 times
  the intake choice and 4.5 times the triage choice, for no bar that it alone meets.
- **Haiku 5.5 low for intake.** 186 of 200 fields (93.0 %), under the 95 % bar.
- **Opus 5.5 low for triage.** 1 of 16 serious cases missed, although its 39 of 40 correct verdicts are the best
  average of the grid. A bound is a count.
- **Haiku 5.5 medium for triage.** 1 of 16 serious cases missed. **Haiku 5.5 high:** 0 missed but 4 of 24 false
  alarms (16.7 %), over the 10 % bar. **Haiku 5.5 low:** 2 missed and 3 of 24 false alarms (12.5 %).
- **Date and case id in the system prompt.** They make every prefix unique from its first token: 0 % hits.
- **Prefill to force JSON.** Sonnet 5.5, Opus 5.5 and Haiku 5.5 refuse it: `400` "This model does not support
  assistant message prefill" (measured on Haiku 5.5, 17 Dec 2026).
- **Context editing and threshold compaction in `verdanne-phi`.** Both "HIPAA eligible: No" in the feature
  eligibility table of *API and data retention* (checked 17 Dec 2026): the API answers `400`.

## Consequences

- Two models to watch for deprecation notices instead of one, and their caches are separate.
- 16 serious cases is a small set: "0 missed on 16" does not prove a miss rate. Before the second sponsor joins,
  extend the set to 100 serious cases (lab 5).
- The cache stays warm only while requests sharing the prefix start less than 5 minutes apart; at night intake is
  slower, and the first case after a gap pays the write again.
- Client-side trimming in the PHI organisation is our code to maintain; trimming an earlier turn invalidates the
  cache from that turn on.

## Review trigger

- A new model or model version, or a deprecation notice for Haiku 5.5 or Sonnet 5.5: re-run the grid.
- A change to the system prompt, the schema or the VTERM guide: re-run the grid and the cache check.
- The sampled reviews (ADR-001) show a serious case missed, or false alarms above 10 % over a month.
- Context editing or compaction marked HIPAA-eligible on the API and data retention page.
