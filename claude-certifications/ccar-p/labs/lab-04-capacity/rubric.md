# Lab 4 — ADR-004 self-check

Score your ADR before you open `solution/adr/ADR-004-capacity.md`. One point per criterion that a colleague could
verify by reading your ADR alone. 6 of 8 or more: ready for Astrid's signature.

| # | Criterion | Observable in the ADR |
|---|---|---|
| 1 | The demand is sized on the busiest minute | Requests, uncached input and output tokens per minute at the burst (not the day's average), with the shape it comes from and the date it was measured. |
| 2 | What each limit counts is stated | ITPM counts uncached input and cache writes, not cache reads; OTPM counts generated tokens, not `max_tokens`; RPM counts requests. With the rate limits page and its check date. |
| 3 | The binding limit is named, with its headroom | The limiter with the highest required-to-limit ratio, the ratio itself, and the limit that applies (the lower of the workspace's and the organisation's). |
| 4 | The lever matches the binding limit | The change proposed acts on the limit that binds (here a workspace RPM you set), and the ADR says why a tier increase or a bigger ITPM would not have helped. |
| 5 | Real-time or batch is decided per job | Each job with its data class, its deadline and its surface; PHI never on Batches, with the fact that rules it out (eligibility table, date); the 24-hour bound. |
| 6 | Batch results are handled by type | Joined by `custom_id`; which result types are resubmitted, which are reported and to whom; that `succeeded` is never resubmitted. |
| 7 | Each limit error has an owner and an action | Spend cap (429 with `enforced_spend_limit_reached`): halt the organisation, who raises it. Spend limit you set (400): halt the organisation or that workspace only. Rate and ramp limits: retry after `retry-after`, bounded. Error after a 200: resend the whole request, downstream idempotent. |
| 8 | Workspaces are chosen for limits, not by habit | What one workspace per team costs (each workspace builds its own cache: the measured or computed hit rate) against what it buys (a spend or rate limit per team), and the review trigger. |

## A worked "good" excerpt

> **Binding limit.** At 09:00 on an audit day intake sends 15 requests a minute: 3,901 input tokens that count
> (110 uncached per request plus one 2,251-token cache write; 31,514 cache-read tokens do not count) and 1,500
> output tokens. Against `pv-intake`'s own limits (10 RPM, 12,000 ITPM, 6,000 OTPM, set on 4 January) the ratios are
> 150 %, 32.5 % and 25.0 %: **requests per minute bind first**, the tokens Hamid's sheet worried about are a third used.
> The organisation's Build tier allows 10,000 RPM for Haiku 5.5. *Lever:* set `pv-intake` to 22 RPM, 5,573 ITPM and
> 2,143 OTPM (30 % headroom at the burst). Owner: Hamid Rahimi.
> **Spend cap.** A 429 with `enforced_spend_limit_reached` halts every workspace of the organisation at the first
> response; nothing retries it. Hamid is paged and requests the tier increase; a monthly spend limit per workspace
> (a 400) stops a runaway evaluation in its own workspace before the organisation reaches its cap.

What makes it good: one number per claim, the limit that binds rather than the one that worried us, and an owner
for each halt. What would make it weak: "we will request a higher tier to be safe."
