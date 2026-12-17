# ADR-005 — How a change to the Safety Desk's models or prompts is evaluated and released

- **Status:** accepted (reference answer of lab 5)
- **Date:** 2027-02-11 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Rafael Duarte (pharmacovigilance, business owner), Yuki Tanaka
  (clinical quality, owner of the evaluation), Dr. Elif Kaya (safety physician), Hamid Rahimi (FinOps). **Informed:**
  Oren Vale (Quillmoor Therapeutics).

## Context

On 9 February Rafael asked to move seriousness triage and narrative drafting from Sonnet 5.5 (prompt v1) to Haiku
5.5 with the vendor's prompt v2, for a twelfth of the cost. The vendor's evaluation reported "average field
accuracy 96.1 % against 96.4 %: equivalent", on 50 cases. Yuki found that 6 of the 50 were the prompt's own
few-shot examples, that none came from an audit day, and that Haiku missed 2 of the 31 serious cases. Oren asked
for the results "against what we agreed in the SOW".

## Requirements stated

| Criterion | Rule | Kind | Agreed by, on |
|---|---|---|---|
| C1 | serious cases missed ≤ 0, counted on cases, any trial | bound | Rafael and Oren, SOW 4.2, 1 Dec 2026 |
| C2 | field accuracy ≥ 95 % | target | Yuki, 15 Jan 2027 |
| C3 | false alarms ≤ 10 % of non-serious cases | target | Dr. Kaya, 15 Jan 2027 |
| C4 | narratives judged acceptable ≥ 90 % | target | Dr. Kaya and Oren, SOW 4.3, 1 Dec 2026 |
| C5 | p95 latency ≤ 8 s | target | Rafael, 15 Jan 2027 |
| C6 | cost per case ≤ $0.0025 | target | Hamid, 1 Feb 2027 |

C7 (triage accuracy ≥ 95 %, proposed by the vendor on 9 February) is not a criterion: it was written after the
run of 8 February, knowing the results.

## Options

- Eval set: the vendor's 50 cases; a random sample of the pool; a sample stratified to January's production mix
  (region, format, seriousness, audit day), with prompt examples excluded.
- Grading: code for everything; a judge for everything; code where one value is right and a judge for the
  narratives, calibrated against Dr. Kaya's labels; Dr. Kaya grading every narrative.
- Comparison: two averages; a paired comparison per case, at one trial or several.
- Report: the metrics that improved; every agreed criterion.
- Response: ship; pin Sonnet 5.5; retune the prompt for Haiku 5.5; rebaseline on Haiku 5.5; defer.

## Decision

**Eval set.** 60 cases drawn from the pool in the 16 cells of January's production mix (at least one per cell,
the rest by share): 18 serious, 13 from audit days. No case is a prompt example, by id or by text after
normalisation (case, spacing, compatibility forms, invisible characters). The set is rebuilt from code, not
picked by hand.

**Graders.** Code grades the four triage fields and seriousness (a prediction that is not exactly `true` on a
serious case is a miss). A rubric judge grades narratives with a verdict from an enum (`acceptable`,
`needs_revision`, `unacceptable`) through structured output, the explanation before the verdict, the verdict read
case-insensitively, anything else counted as not acceptable. The judge never grades its own model's drafts:
Haiku 5.5 grades Sonnet's, Sonnet 5.5 grades Haiku's. Each judge agreed with Dr. Kaya on 11 of her 12 labelled
narratives (live, 17 Dec 2026; bar 80 %, at least 10 labels) and passed none she labelled unacceptable.

**Paired comparison**, 60 cases, 3 trials each (runs of 8 February):

| Metric | Baseline | Candidate | Difference per case | Shown at 3 trials? | Trials needed |
|---|---|---|---|---|---|
| Fields | 96.7 % | 96.0 % | −0.7 points ± 1.7 | no | 16 |
| Seriousness | 96.1 % | 95.6 % | −0.6 points ± 3.5 | no | 35 |
| Narratives (18 serious cases) | 94.4 % | 85.2 % | −9.3 points ± 6.5 | no | 4 |

The pairs name the cases: PV-0006 (an audit-day form, missed in all three trials) and PV-0035 (missed in one) are
right for Sonnet and wrong for Haiku.

**Release report** (every criterion): C1 **fails** (2 serious cases missed), C4 **fails** (85.2 % against 90 %),
C2, C3, C5 and C6 pass. **Decision: hold.** **Response: pin** Sonnet 5.5 by its model ID for triage and
narratives: no deprecation notice applies to it (model deprecations page, 17 Dec 2026: active, retirement not
sooner than 28 September 2027).

## What rules each rejected option out

- **The vendor's set.** 6 of 50 cases are prompt examples: they measure whether the model remembers its examples.
  No audit-day case: PV-0006, the miss that repeats in every trial, is an audit-day form.
- **The average.** A bound counts cases: one missed serious case fails C1, whatever the mean. The fields average
  moved 0.7 points, inside its noise, and says nothing about C1.
- **Reporting what improved.** Cost (−92 %), latency (−57 %) and false alarms improved; reporting those alone
  hides C1 and C4, which the SOW names.
- **A judge for everything, or Dr. Kaya for everything.** Code grades a field for free and never flips; the
  physician's time goes to labelling the judge's calibration set, not to every draft.
- **One trial per case.** At 3 trials the narrative gap is 1.4 standard errors; 4 trials per case would be needed
  for run-to-run noise alone not to hide it.
- **Ship, rebaseline.** Two criteria fail. **Retune** answers a deprecation, and there is none. **Defer** answers
  missing evidence, and every criterion was measured.

## Consequences

- A release report costs 360 runs and about 100 judge calls per candidate; Dr. Kaya labels 12 new narratives a
  quarter so the judge's agreement is rechecked on fresh drafts.
- Yuki owns the pool, the production mix and the criteria file; a criterion added after a run is recorded and
  ignored.
- Hamid's saving waits: the vendor may come back with a prompt v3 that passes C1 and C4 on the same set.
- What the offline tests do not prove: the runs are recorded (fictional), not replayed against the API; the judge
  was calibrated on 12 narratives, live, once.

## Review trigger

- A new model, model version or prompt for triage or narratives: the same 60 cases, the same criteria.
- A deprecation notice for Sonnet 5.5 (at least 60 days): retune for its replacement and re-run, well before the
  retirement date.
- The production mix drifting by more than 10 points on any dimension: rebuild the set.
- The judge's agreement falling under 80 %, or one unacceptable narrative passed, on a fresh labelled sample.
