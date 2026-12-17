# Lab 2 — ADR-002 self-check

Score your ADR before you open `solution/adr/ADR-002-models-and-context.md`. One point per criterion that a
colleague could verify by reading your ADR alone. 6 of 8 or more: ready for Astrid's signature.

| # | Criterion | Observable in the ADR |
|---|---|---|
| 1 | The bars predate the measurement | The ADR names each bar, who agreed it and when, and says it was agreed before the runs (no bar tuned to fit a result). |
| 2 | Each choice cites its numbers | For each workload: model, effort, and the measured values against each bar (for example "0 of 16 serious cases missed, 2 of 24 false alarms, $0.0045 per case"), with the eval set's size. |
| 3 | Each rejected configuration names the bar it fails | At least the configuration with the best average that fails a bound (Opus low on triage), and the "to be safe" configuration, rejected on cost with its figure. |
| 4 | A bound is a count | Serious-case misses are stated as a count on cases ("0 of 16"), not as a recall percentage or an average. |
| 5 | The request layout is checkable | The ADR states the render order, where the breakpoint is, what may never appear before it (date, case id, report), and the check that proves it (two requests, same prefix bytes; `cache_read_input_tokens > 0` on the second). |
| 6 | Prefill is replaced, not patched | The ADR says the 5.5 models refuse a prefill with `400` and that the answer's shape comes from `output_config.format`. |
| 7 | Context strategy per agent and arrangement | Each long-running agent has a strategy, and the PHI agents' fallback cites the eligibility table and its check date. |
| 8 | Re-measurement trigger | At least two observable events that reopen the choice: a new model or version, a prompt or guide change, a deprecation notice, a drift in the sampled reviews, a change of bar. |

## A worked "good" excerpt

> **Seriousness triage: Claude Sonnet 5.5, effort low.** Bars agreed on 15 January, before the run: no serious
> case missed (Rafael), at most 10 % false alarms (Dr. Kaya's queue). On Yuki's 40 cases (16 serious, 24 not,
> run once per configuration on 18 January): 0 of 16 missed, 2 of 24 false alarms (8.3 %), $0.0045 per case.
> *Rejected:* Opus 5.5 low (1 of 16 missed, although 39 of 40 verdicts are right, the best average of the grid);
> Haiku 5.5 high (0 missed, 4 of 24 false alarms, 16.7 %); Opus 5.5 high (passes every bar at $0.0202 per case,
> 4.5 times the cost for no bar it alone meets). *Limits:* 16 serious cases is a small set: the bound says "none
> missed on 16", not "none will be missed". Re-measure on 100 serious cases before the second sponsor joins.

What makes it good: the bar and its owner come first, the numbers are counts with their denominators, every
rejection has the bar it fails, and the ADR says what the measurement does not prove. What would make it weak:
"Sonnet offers the best balance of quality and cost."
