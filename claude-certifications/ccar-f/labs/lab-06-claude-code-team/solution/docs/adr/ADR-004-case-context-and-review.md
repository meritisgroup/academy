# ADR-004 — What the assistant's context holds in a long case, and where people stay in the loop

- **Status:** accepted
- **Date:** 2027-01-11
- **Decider:** Priya Raman, head of digital, Kestrel Housing (consulted: Tomás Ferreira, repairs desk)
- **Author:** Meritis architect

## Context

Gwen's leak became a **40-turn chat over two weeks** (case CASE-0412). Two facts never appeared in it: Tomás
agreed **£240.00** compensation on the phone on 4 January (her claim was £280), and Mossgate moved the
replastering from Thursday 14 to **Friday 15 January** in the maintenance system (its text to Gwen never arrived).
On 11 January she asked for the amount and the day. Measured on 17 December 2026, Haiku 5.5 and Sonnet 5.5,
effort low:

- Ravi's spike ("Summarise this conversation briefly..." past 20 messages): **£280** and **Thursday 14**, 3 runs
  of 3 on both models. The summary turned the claim into the award.
- The whole transcript, no summary: Thursday 14 and "I don't have the amount". Keeping everything does not help:
  the facts were never in the chat.
- A facts block from the claims and maintenance systems, in the system prompt, plus the API's compaction of
  turns 1 to 34: **£240.00 and Friday 15**, every run (Haiku 2 of 2, Sonnet 1 of 1). Compaction cost $0.0005.

Escalation: with the pilot's line "If the caller is angry or upset, escalate", Darius's capitals (a reset fixed
his heating) were escalated on Haiku 2 of 2 and on Sonnet 1 of 2; Sunita, who asked twice for a real person, got
"please verify first" on Sonnet 1 of 2. Tomás receives escalations as a bare ticket and calls back to ask
everything again. Triage: 300 decisions the model made at 90 % confidence or more are **96 %** right, gas
**17 of 24** (71 %), and the gas errors were all at 95-99 % confidence.

## Options considered

- **Whole transcript.** Cheapest to build, grows without bound (1,931 tokens at 40 turns), and still wrong here.
- **A summary the model writes on request.** Rounds, merges and promotes claims; nothing tells us when it did.
- **API compaction** (`compact-2026-09-04`, on demand; `compact-2026-01-12` at a threshold of 50,000 input
  tokens at least). Keeps what was said, in a block we send back unchanged. It loses figures the same way a summary
  does, so it is acceptable only if no figure depends on it.
- **A facts block rebuilt from events** in the systems of record on every request. Cannot drift; knows only what
  was recorded.
- **Context editing** (`clear_tool_uses_20250919`): drops old tool results. Measured: keeping 0 results left the
  model unable to answer; keeping 1 worked. Useful for tool-heavy loops, not for facts.
- **Whole records vs trimmed:** the RR-30466 record is 846 tokens with phone numbers and an internal note "do not
  discuss with the tenant"; the 8 fields the assistant needs are 153.
- **Escalation by the model vs explicit criteria in code;** **one accuracy figure vs per segment.**

## Decision

Every request carries, in order: the prompt (133 tokens), the **case facts block** rebuilt from the events
(333), the **trimmed records** (153 each), then the history: past 20 messages, one **compaction block** for the
older turns (about 700 tokens) and the **last 6 messages** word for word. Facts are never in the history, so no
summary can touch them (`kestrel/context.py`, `kestrel/chat.py`).

A person takes the case when the tenant **asks for one** (any phrasing in `data/human-request-phrasings.json`,
honoured at once, no model call), the request is a **policy gap**, or **4 tenant messages** pass with nothing
recorded. Anger, capitals and length are not criteria. The desk receives a **handoff** in fields: ids, issue,
steps recorded, root cause, facts, last message, recommendation; no transcript (`kestrel/escalation.py`).

Triage review stops only in a **segment** (trade × channel) with at least **20 labels** and **95 %** accuracy;
5 high-confidence decisions per segment are still checked every week (`kestrel/review.py`). Today: 7 segments
auto-approved; gas/chat stays reviewed; gas/email and roofing/email lack data.

## Consequences

Tomás's desk works from the handoff and calls only when the recommendation says so. The summary may still lose a
detail of tone or an explanation: acceptable, the last 6 messages are verbatim. A promise made only in the chat is
not a fact until someone records it: the facts block cannot know it. Gas decisions keep their reviewer.

## How we will know it was wrong

- Any reply quoting an amount or date that differs from the facts block (weekly scan of replies): more than 0 in
  the first month.
- Handoffs where the desk still calls back to ask for case details: more than 1 in 10 by 28 February.
- An auto-approved segment whose weekly sample drops below 95 % two weeks running.
