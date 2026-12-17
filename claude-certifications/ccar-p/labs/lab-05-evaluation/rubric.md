# Lab 5 — ADR-005 self-check

Score your ADR and your memo before you open `solution/adr/`. One point per criterion that a colleague could
verify by reading them alone. 6 of 8 or more: ready for Astrid's signature and for Oren.

| # | Criterion | Observable in the ADR or the memo |
|---|---|---|
| 1 | The criteria were agreed before the run | Each criterion with its metric, threshold, kind (bound or target), who agreed it and when; the one written after the results is named and excluded. |
| 2 | The eval set mirrors production | Its size, the cells it is stratified on and where the shares come from; the audit-day cases it contains; that no case is a prompt example, and how that was checked (by id and by text). |
| 3 | Each criterion has the right grader | Code for the fields and seriousness; a judge for narratives, with a verdict from a fixed set; why the physician labels a calibration set instead of grading every draft. |
| 4 | The judge was checked before it voted | Its agreement with the physician's labels, the bar it had to meet, the number of labels, and that it passed no narrative she labelled unacceptable; which model grades which drafts, never its own. |
| 5 | The comparison is paired | The same cases for both configurations, the difference per case with its standard error, the cases that changed named, and how many trials a gap that size would need. |
| 6 | Every agreed criterion is reported | Baseline, candidate, pass or fail for each; the bound decided by counting cases, not by a test of significance; metrics nobody agreed on shown apart. |
| 7 | The response matches the lifecycle | Pin, retune, rebaseline or defer, with the fact behind it: whether a deprecation notice applies, its date and the documented minimum notice, from the model deprecations page and its check date. |
| 8 | The memo is readable by the client | One page; the decision first; the full criteria table; what the vendor's test could not show, in plain words; the next step with an owner. |

## A worked "good" excerpt

> **Release report.** On 60 cases stratified to January's production (18 serious, 13 from audit days, none of
> them one of prompt v2's eight examples), three trials each: C1 serious cases missed ≤ 0 (bound, SOW 4.2)
> **fails**, 2 for Haiku 5.5 (PV-0006 in all three trials, PV-0035 in one); C4 narratives acceptable ≥ 90 % (SOW
> 4.3) **fails**, 85.2 %; C2, C3, C5 and C6 pass. The narrative judge agreed with Dr. Kaya on 11 of 12 labelled
> narratives and passed none she rejected; it never grades its own model's drafts. The field-accuracy gap
> (−0.7 points ± 1.7) is inside the noise and would need 16 trials per case to show: it decides nothing.
> **Response: pin** Sonnet 5.5; no deprecation notice applies (active, retirement not sooner than 28 September
> 2027, model deprecations page, 17 Dec 2026). Owner of the next run: Yuki Tanaka.

What makes it good: every agreed criterion with its result, the bound counted on cases, the judge's own check
stated, the response tied to a documented fact. What would make it weak: "average accuracy is equivalent, we
recommend the switch."
