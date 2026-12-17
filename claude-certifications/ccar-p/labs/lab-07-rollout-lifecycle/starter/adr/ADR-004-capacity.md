# ADR-004 — Capacity, routing and limit errors for the Safety Desk

- **Status:** accepted (reference answer of lab 4)
- **Date:** 2027-02-05 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Hamid Rahimi (FinOps, cost and capacity), Rafael Duarte
  (pharmacovigilance), Ngozi Adeyemi (data protection).

## Context

On the audit day of 3 February, 2,400 reports arrived from 12 sites between 08:00 and 16:00, three times the
average rate from 09:00 to 11:00, and intake answered 429 for two hours. The overnight backlog job had been moved
to Message Batches in `verdanne-phi` and every batch was refused with 400. On 28 January the organisation reached
its monthly spend cap and the intake code retried for six hours. Since 25 January each team sends intake from its
own workspace, and the cache hit rate of the night backlog fell.

## Requirements stated

- Every report triaged within 4 hours (`ae-intake`, PHI, `verdanne-phi`, ADR-001); the night backlog before 08:00.
- Weekly literature screening within 7 days (public, `verdanne-general`).
- A halt of the Safety Desk is a regulatory risk: it must be visible to a person at once, and limited to what
  caused it.
- Intake runs on Haiku 5.5 at medium effort with the VTERM guide cached (ADR-002).

## Options

- Sizing: Hamid's sheet (the average minute, cache reads counted in ITPM, `max_tokens` counted as output);
  the burst minute with each limiter counted as documented.
- Lever: request a higher usage tier; raise the workspace limit that binds; cache more; move work to Batches.
- The night backlog: Message Batches in `verdanne-phi`; Message Batches in `verdanne-general`; the Messages API in
  `verdanne-phi`.
- Limit errors: retry everything (the SDK default plus our own loop); classify and halt or retry by type.
- Workspaces: one per team; one per workload, with its own spend and rate limits.

## Decision

**Sizing, at the burst minute** (rate limits page, checked 17 Dec 2026; request shape measured on Haiku 5.5 the
same day: 2,251-token prefix, 110 uncached input tokens, 100 output tokens at medium effort):

| Limiter | Required | `pv-intake` limit | Used | Limit to set (30 % headroom) |
|---|---|---|---|---|
| RPM | 15 | 10 | **150 %, binds** | 22 |
| ITPM (uncached + cache writes) | 3,901 | 12,000 | 33 % | 5,573 |
| OTPM (tokens generated; thinking tokens are generated and billed as output) | 1,500 | 6,000 | 25 % | 2,143 |

31,514 cache-read tokens a minute are not counted. The 3,901 is the warm minute: it assumes each workspace's first
request has started to answer before the others are sent (a cache entry exists only after the first response
starts). A cold, concurrent burst of 15 writes the prefix up to 15 times, 35,415 ITPM, which would exceed the
12,000 ITPM limit: we warm the cache first, with one request and a wait for its first token, a planned burst. Rule: the limits above are for
the warm minute. The organisation's Build tier (10,000 RPM, 5,000,000 ITPM,
1,000,000 OTPM for Haiku 5.5) is never near: the limits that bind are the ones we set. Owner: Hamid.

**Routing.** PHI, or a data class nobody recognised, goes to the Messages API in `verdanne-phi`, whatever its
deadline (`phi_not_batchable`): Message Batches are not HIPAA-eligible (feature eligibility table and batch
processing page, checked 17 Dec 2026), and the HIPAA-ready organisation refuses them. A job that is not PHI and may
wait 24 hours goes to Message Batches in `verdanne-general` (50 % of the price, up to 100,000 requests per batch);
anything sooner, or with a deadline nobody can read, runs now.

**Batch results** are joined by `custom_id`, never by position. `errored` (server side), `expired` and missing
results are resubmitted; `errored` with `invalid_request_error` goes to the literature team to fix (the same
request fails again); `canceled` is reported to whoever canceled; `succeeded` is never resubmitted, even when the
file repeats it.

**Limit errors.** The SDK's retries are off; ours decide:

| Error | Action | Who acts |
|---|---|---|
| 429 with `enforced_spend_limit_reached` (tier cap) | halt the organisation at the first response | Hamid requests the tier increase |
| 400 "You have reached your specified API usage limits" | halt the organisation | Hamid raises our own limit |
| 400 "... specified workspace API usage limits" | halt that workspace only | the workspace's owner |
| 429 otherwise (rate or ramp) | wait `retry-after` (at most 60 s), 2 retries | none |
| error event after a 200 | resend the whole request, 2 retries; writes downstream are idempotent (ADR-003) | none |

**Workspaces.** One per workload (`pv-intake`, `pv-narratives`, `lit-screening`, `pv-eval`), each with its own
monthly spend limit and rate limits; teams share the workload's workspace.

## What rules each rejected option out

- **Hamid's sheet.** Counting cache reads gives 35,415 ITPM at the burst instead of 3,901 (the same number as a
  cold concurrent burst of writes, for a different reason: reads are never counted, writes are); `max_tokens` gives
  15,360 OTPM instead of 1,500. Both made tokens look like the problem; requests per minute were.
- **A higher tier.** It raises the organisation's limits, which were 0.15 % used. The 429s came from `pv-intake`'s
  own 10 RPM, set at twice the average minute.
- **Batches for the night backlog.** PHI; not HIPAA-eligible; and a batch may take 24 hours for a 08:00 deadline.
- **Retrying every 429.** A spend-cap 429 has no `retry-after` and fails until access resumes; six hours of
  retries delivered nothing and hid the halt from the people who could lift it.
- **One workspace per team.** Each workspace builds its own cache: at the night rate of 0.36 requests a minute
  the hit rate falls from 83 % in one workspace to 45 % across three (5-minute lifetime, random arrivals), for no
  limit that a workspace per workload would not also give.

## Consequences

- Hamid owns four workspace limit sets and reviews them after each audit day; the platform team alerts on every
  halt.
- A halted organisation stops intake until a person acts: the 4-hour triage clock runs, so the on-call physician
  is paged with the halt.
- The capacity model assumes requests arrive at random within a minute; the API enforces limits over shorter
  intervals, so a burst inside the minute can still meet a 429, and a sharp rise from a quiet night can meet a
  ramp limit. Both are retried; neither is sized here.
- What the offline tests do not prove: the error shapes come from the documentation, not from a live spend cap or
  workspace limit; the HIPAA refusal of Batches was not run (no HIPAA organisation in the lab).

## Review trigger

- A burst above 15 requests a minute, or any 429 on `pv-intake` that is not a ramp limit.
- A new model or effort for intake (ADR-002): the request shape changes.
- Message Batches marked HIPAA-eligible on the API and data retention page.
- A change of usage tier, of a spend cap, or of how workspace caches are isolated on the prompt caching page.
