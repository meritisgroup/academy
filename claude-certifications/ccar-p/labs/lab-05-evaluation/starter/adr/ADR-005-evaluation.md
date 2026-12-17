# ADR-005 — How a change to the Safety Desk's models or prompts is evaluated and released

- **Status:** proposed
- **Date:** 2027-02-11 (fictional)
- **Decider:** Astrid Holm, CTO. **Consulted:** Rafael Duarte (pharmacovigilance, business owner), Yuki Tanaka
  (clinical quality, owner of the evaluation), Dr. Elif Kaya (safety physician), Hamid Rahimi (FinOps). **Informed:**
  Oren Vale (Quillmoor Therapeutics).

## Context

<!-- Rafael's request of 9 February, the vendor's evaluation (its average, its 50 cases), and what Yuki found in it.
     Two or three sentences. -->

## Requirements stated

<!-- The criteria agreed before the run, with who agreed each and when (the statement of work for C1 and C4), the
     bound that cannot be averaged away, and what Oren asked for. -->

## Options

<!-- How to build the eval set (the vendor's, a random sample, stratified to production); how to grade (code, a
     judge, the physician alone); how to compare (two averages, paired per case, how many trials); what to report
     (the improved metrics, every agreed criterion); what to do with the model (ship, pin, retune, rebaseline,
     defer). -->

## Decision

<!-- The eval set: size, cells, what it excludes. The graders per criterion, and the judge's calibration (agreement
     with Dr. Kaya's labels, which judge model grades which drafts). The paired comparison per metric, with what it
     can and cannot show at three trials. The release report: every criterion, baseline and candidate, pass or
     fail. The response: pin, retune, rebaseline or defer, and why. -->

## What rules each rejected option out

<!-- The number or the documented fact for each: the 6 prompt examples and 0 audit-day reports of the vendor's
     set, the 2 serious cases missed, the narrative rate against its target, the trials needed against the three
     run, the criterion written after the results, a judge grading its own model's drafts. -->

## Consequences

<!-- What the release report now costs (runs, judge calls, Dr. Kaya's labelling time); who keeps the labelled
     narratives and the eval set current; what the offline tests do not prove (the runs are recorded, the judge
     was calibrated on 12 narratives). -->

## Review trigger

<!-- The events that reopen the decision: a new model or prompt, a deprecation notice for Sonnet 5.5, a drift in
     the production mix, the judge's agreement falling on a fresh labelled sample, a new SOW criterion. -->
