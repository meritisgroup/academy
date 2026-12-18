# Lab 5 — Evaluation: no change ships without a paired comparison against every criterion agreed in advance

**Exam domain:** D4 Evaluation, Testing, and Optimization (17 %).
**Time:** about 4 h, the ADR and the memo included. **API cost:** the self-check is
offline and free; the optional live check, the narrative judge on three narratives with Haiku 5.5, costs about
$0.0004 (measured 17 Dec 2026).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 4, at the cost their
READMEs give; add `-k lab05` to run this lab's alone.

## The situation

Tuesday 9 February 2027. Rafael, head of pharmacovigilance, wants to move **seriousness triage and narrative
drafting** from Sonnet 5.5 (prompt v1, chosen in lab 2) to Haiku 5.5 with the vendor's new **prompt v2**: a
twelfth of the cost per case. The vendor's evaluation, on 50 cases: **"average field accuracy 96.1 % against
96.4 %: equivalent."**

Yuki, the clinical quality lead, owns the evaluation. She reads the vendor's file and finds:

- **6 of the 50 cases are prompt v2's own few-shot examples**, two of them retyped under another id;
- **no report from an audit day**, when sites send typed forms in bulk (22 % of January's 14,879 reports);
- in the vendor's raw output, **Haiku missed 2 of the 31 serious cases**. The average hid them.

The vendor then proposes a seventh criterion, "triage accuracy ≥ 95 %", dated 9 February: the day after the run.

Oren Vale, study director at Quillmoor Therapeutics, the client: "Send me the results **against what we agreed in
the SOW**." Section 4.2 of the statement of work says no serious case may be missed; section 4.3, that at least
90 % of narratives must be acceptable to the safety physician.

A **success criterion** is a metric, a threshold and a kind, agreed before the run: a **bound** is a hard limit
counted on cases (one failure fails it), a **target** a level to reach. An **eval set** is the fixed list of cases
both configurations run on. A **grader** turns an output into a score: code when one value is right, an **LLM
judge** with a rubric when a physician's judgment is needed. A **paired comparison** runs both configurations on
the same cases and looks at the difference case by case. **Pin, retune, rebaseline, defer** are the four
responses to a model change: stay on the pinned model ID, adapt the prompt to the new model, adopt the new model
and make its results the new baseline, or measure more before deciding.

## What the documentation says (read 17 Dec 2026)

From [Define success criteria and build evaluations](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests),
[Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) and
[Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations):

- Good criteria are specific, measurable, achievable and relevant; "most use cases need multidimensional
  evaluation along several success criteria".
- Eval design: "Design evals that mirror your real-world task distribution. Don't forget to factor in edge cases!";
  automate grading when possible; more cases with automated grading beat fewer hand-graded ones.
- Grading: code-based is fastest and most reliable; human grading is "slow and expensive. Avoid if possible";
  LLM-based grading: "Test to ensure reliability first, then scale." Tips: detailed rubrics, an empirical or
  specific output (the page: "instruct the LLM to output only 'correct' or 'incorrect', or to judge from a scale of 1-5"), a grader with thinking on. The page's examples add:
  "Generally best practice to evaluate with a different model from the one used to generate the evaluated output."
- Structured outputs support `enum`, but **do not guarantee the capitalization** of enum values ("compare enum
  values case-insensitively"); a `refusal` or a `max_tokens` stop can return output that does not match the schema;
  a property that asks for step-by-step reasoning "might lead to a `reasoning_extraction` refusal. Ask for a short
  explanation instead." Properties keep the schema's order, required ones first. No PHI in a schema: it is cached
  apart from the message content.
- Model lifecycle: active, legacy, deprecated, retired; **at least 60 days' notice** before a publicly released
  model retires; a retired model returns **404 `not_found_error`**; "test your applications with newer models well
  before the retirement date". On 17 Dec 2026 Sonnet 5.5 and Haiku 5.5 are **active**, retirement not sooner than
  28 September and 7 October 2027.

**What to know before you start:** lab 2 already put intake on Haiku 5.5; the change here is triage and
narratives, which lab 2 left on Sonnet 5.5. The release criteria are in `data/release-criteria.json`, not YAML: the
pinned dependencies have no YAML parser. And the judge runs on Haiku, but only on drafts Haiku did not write.

## Before you start

```bash
cd claude-certifications/ccar-p
uv sync
uv run pytest labs/lab-05-evaluation/starter       # 679 passed, 176 failed: your to-do list
```

```powershell
cd claude-certifications\ccar-p; uv sync; uv run pytest labs/lab-05-evaluation/starter
```

Without `uv`: `python -m venv .venv`, then `.venv/Scripts/python -m pip install "anthropic==2.22.0" "opentelemetry-api==1.46.1" "opentelemetry-sdk==1.46.1" pytest`
(PowerShell: `.venv\Scripts\python -m pip install ...`; macOS and Linux: `.venv/bin/python`), and write
`.venv\Scripts\python -m pytest ...` wherever this page says `uv run pytest ...` (the same interpreter with
`-m verdanne ...` for `uv run python -m verdanne ...`). Both shells start from the repository root.

The 679 that pass are labs 1 to 4's 678 tests (your starting point is lab 4's solution) and one "good day"
test on the data. Read the new shared data in `ccar-p/data/`:

- `release-criteria.json`: the change, the run date (8 February) and seven criteria with who agreed each and when.
- `eval-pool.json`: January's production mix (16 cells: region, format, seriousness, audit day), a pool of 400
  past reports with the triage a physician confirmed, prompt v2's 8 few-shot examples, and the vendor's 50 cases.
- `eval-runs.jsonl`: Yuki's paired runs of 8 February, 60 cases × baseline and candidate × 3 trials: the four
  triage fields predicted, the narrative verdict and which model judged it, tokens and latency. **Fictional
  teaching data**, not a benchmark of real Claude models.
- `physician-labels.jsonl`: 12 narratives drafted in January, Dr. Kaya's label for each, and the verdicts two
  judge models gave them **live** on 17 Dec 2026.

Then the stubs in `starter/verdanne/criteria.py`, `evalset.py`, `graders.py` and `compare.py`.

## By the end you can

- **refuse** a criterion written after the results, and report every agreed criterion, the failures included;
- **build** an eval set stratified to production that shares no case with the prompt, whatever its spelling;
- **check** an LLM judge against a physician's labels before its verdicts count;
- **compare** two configurations case by case, and say how many trials a gap needs before it means anything.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — Criteria agreed in advance, every one reported

`load_criteria(raw, run_date=None) -> (list[Criterion], reasons)`: `Criterion` has `id`, `metric`, `op` (`>=` or
`<=`), `threshold` (a finite number, not a bool), `kind` (`bound` or `target`), `agreed_by`, `agreed_on` (ISO date).
Anything else (a list where a string is expected included) raises `ValueError` `criterion_invalid:<id>`; two criteria
with one id after NFKC, strip and casefold (`C1`, `c1`, `C1 `), `criterion_duplicate:<id>`; nothing left,
`criteria_empty`. A criterion agreed after `run_date` is dropped with `agreed_after_run:<id>`; one agreed on the run
date is kept. The run date is required: the argument, else the file's own `run_date`, else `run_date_missing` (a
guard that is optional is no guard); a run date that is not a date is `run_date_invalid`.

The tests also check: `raw` is the file's dict or the bare list, and `None`, `[]`, a string or a list holding
a non-dict are `criteria_empty` or `criterion_invalid`, never another exception. `op`, `kind` and `threshold`
are exact (`=>`, `≥`, `Bound`, `"0.95"`, `True`, NaN and infinity are invalid), `id` and `metric` must be
non-blank strings, `agreed_on` a `YYYY-MM-DD` string (`15/01/2027` and the integer `20270115` are invalid).

`check(criterion, value) -> (passed, reason)` (`(True, None)` when it passes) and `release_report(criteria, baseline, candidate) -> Report`
(`results`, `not_agreed`, `decision`, `reasons`): one `CriterionResult` per criterion, in the agreed order, judged on
the candidate's value. `render_report(report)` is given.

| The candidate's value | Result | Reason |
|---|---|---|
| meets the threshold | pass | - |
| fails a `bound` | fail | `bound_violated:<id>` |
| fails a `target` | fail | `target_missed:<id>` |
| missing, not a number, a bool, NaN or infinite | fail | `criterion_missing:<id>` |

`decision` is `ship` only when every criterion passes, `hold` otherwise. Metrics no criterion names go to
`not_agreed`: shown, never gating, as `metric: (baseline value, candidate value)`; a key that is not a string must not
crash it. `reasons` lists the failures in the agreed order, and a candidate dict lacking a criterion's metric gives
`criterion_missing:<id>`. An empty criteria list raises `criteria_empty` here too: no criteria cannot ship.

**The trap:** reporting what improved. Cost, latency and false alarms all improve; a report of those alone hides
the two criteria the SOW names.

### Step 2 — An eval set that looks like production

`allocate(mix, size) -> dict[cell, int]`: the cell of a case is `region|format|seriousness|day`
(`eu|email|serious|audit_day`, `cell` is given); each cell with reports gets `size × share`, at least
`Config.min_per_stratum`, and the cases left go to the largest remainders (ties in cell order). `ValueError`
`evalset_too_small` when the cells need more than `size` (or `size` is not a positive integer), `mix_invalid` for
a report count that is not a non-negative number (`-1`, `"120"`, a bool, NaN, `None`). `size` as `60.5`, `True`, `0`
or `None` is `evalset_too_small`.

`normalise_report(text)` (NFKC, invisible format characters removed, case folded, whitespace collapsed) and
`overlaps(cases, examples) -> list[id]`: a case is a prompt example when its normalised report or its id
(case-insensitive, trimmed) matches one. A case or an example without a readable id and text raises `ValueError`
`case_invalid`: an overlap check that cannot read must not pass (a non-dict, a missing id, a report that is `None`,
a number or blank). `overlaps` returns the ids as written, not normalised.

`build_evalset(mix, pool, size, examples)`: the pool in id order, skipping every prompt example, the first
cases of each cell up to its quota; `ValueError` `stratum_short:<cell>` when a cell runs out (never fill it
from another). A pool case whose cell is unreadable (`region` not `eu`/`us`, such as `EU`, `format` not
`email`/`form`, `serious` or `audit_day` not a real bool) raises `case_invalid`. `check_evalset(cases, mix,
examples) -> list[str]`: `evalset_empty`, `overlap_with_prompt_examples:<id>`, `duplicate_case_id:<id>`
(after NFKC, strip, casefold), `stratum_missing:<cell>`, and `mix_off:<dimension>:<value>`
(`mix_off:day:audit_day`, `mix_off:seriousness:serious`) when a value's share differs from production's by
more than `Config.mix_tolerance`. `duplicate_case_id` carries the normalised id
(`duplicate_case_id:pv-0001`), and `None` or an empty list is `evalset_empty`.

**The trap:** an eval case that is also a prompt example measures whether the model remembers its example. Two of
the vendor's six are retyped: capitals, extra spaces, a non-breaking space, a zero-width space.

### Step 3 — Code graders, and a judge checked before it votes

`grade_fields(predicted, expected) -> FieldGrade` (`correct`, `total`, `wrong`) on `serious`, `criterion`,
`expectedness`, `causality`: strings after normalisation, a bool only as a bool (`"true"` is wrong).
`grade_seriousness(predicted, serious)`: `hit`, `miss`, `false_alarm`, `correct_negative`; anything but exactly
`True` on a serious case is a miss, and on a non-serious case anything but exactly `False` (`None`, `0`) is a
`false_alarm`. In `grade_fields`, `wrong` lists field names in the order above; a predicted `None`, a missing field,
`1` for `True` and `0` for `False` are wrong, and a hyphen counts as an underscore in strings.

`judge_request(narrative, facts, generator_model)`: the rubric (`RUBRIC`, given) as system prompt, the facts and the
narrative in the user turn, `JUDGE_SCHEMA` (given: `explanation`, then `verdict` from `VERDICTS`) through
`output_config.format`, `Config.judge_model` and `judge_effort`. `ValueError` `judge_same_model` when the judge
would grade a draft from its own model (after normalisation: case, spaces, full-width letters, `_` for `-`),
`generator_unknown` when nobody says which model drafted it (`None`, blank, not a string). `judge_request` also takes
an optional `Config`, and the facts' `initials` must not appear anywhere in `output_config`.
`parse_verdict(message)`: the verdict, case-insensitive and trimmed, or `None` on a stop other than `end_turn` (a
refusal is a 200 with `stop_reason` `refusal`), unreadable or cut JSON, a missing or non-string `verdict`, JSON that
is not an object, plain text, or a value outside the enum. It reads an SDK message or the same shape as a plain dict
(`stop_reason`, `content` list of `{"type": "text", "text": ...}`), and `None` gives `None`.

`judge_agreement(labels, judge_model) -> Agreement` (`cases`, `agreed`, `rate`, `confusion`, `trusted`, `reasons`):
a missing or unusable verdict is a disagreement; `trusted` needs `rate ≥ Config.judge_min_agreement`, at least
`Config.judge_min_labels` labels, and no narrative Dr. Kaya labelled `unacceptable` judged `acceptable`. Reasons:
`judge_not_calibrated` first, then `judge_below_agreement`, `too_few_labels`, `judge_passed_unacceptable:<id>`.
`confusion` keys are `"<label>-><verdict>"` (`needs_revision->acceptable`); a verdict that is a list or a value
outside the enum is counted under `"<label>->unusable"`. A model with no recorded verdicts (`claude-opus-5-5`) gets
`judge_not_calibrated` then `judge_below_agreement`; `too_few_labels` applies below `Config.judge_min_labels` (10).
The result of `judge(...)` (given) has `.verdict`, the `parse_verdict` of the reply.

`measure(runs, cases, config_name, config=None, agreements=None) -> dict` (`agreements`: judge model →
`judge_agreement(...)`): `field_accuracy`, `serious_misses` (serious **cases** missed in any trial),
`false_alarm_rate` (the candidate's 4 of 126 non-serious trials), `narrative_acceptable_rate` (over the
serious cases' trials; no draft, or a verdict from the drafting model's own judge, from no named judge, or
from a judge whose `agreement` is missing or not trusted, is not acceptable), `latency_p95_s` (nearest rank:
7.0 and 3.03), `cost_per_case_usd` (an unreadable latency or token count is infinite), `triage_accuracy` (172
of 180 trials for the candidate), `self_judged`, `uncalibrated_judged`. `ValueError`
`runs_incomplete:<config>` when an eval case has no run, `runs_duplicated:<config>:<case>:<trial>` when a
trial is written twice, `model_unknown` when a run's model has no price (a cost of 0 would pass C6; a run
with no `model` is also `model_unknown`). `self_judged` counts the narrative trials judged by the drafting
model or by no named judge; `uncalibrated_judged` counts the others whose judge is not trusted (with
`agreements` `None` or `{}`, all 54 candidate trials less `self_judged`). A judge that passed an unacceptable
narrative does not vouch for the run: the rate is 0.

**The trap:** trusting the judge because it is a model. Measure it first, and never let it grade its own drafts.

### Step 4 — A paired comparison

`compare(runs, cases, metric, baseline="baseline", candidate="candidate", config=None, agreements=None) ->
Comparison` for `fields`,
`seriousness` or `narrative` (`score`, given, scores one trial; narratives only on serious cases):

- per case, the mean over its trials for each configuration; only cases scored on both sides are paired, the
  others are listed in `unpaired` with `unpaired:<id>`, and `candidate_missing:<id>` or
  `baseline_missing:<id>` says which side never ran the case (a case the candidate skipped may be one it
  fails);
- `mean_difference` (candidate − baseline) and its `standard_error` over the cases;
- `discordant`: `baseline_only` and `candidate_only`, the cases right in every trial for one side and not the
  other;
- `noise_sd`: the run-to-run standard deviation within a case, pooled; `trials_needed` = ceil(2 × (z × noise
  / difference)² / cases), `None` when the difference is zero (a sum lost in float rounding, such as -4e-17,
  is zero) or when there is one trial per case (`noise_unknown`: no estimate, which is not a noise of 0);
- `underpowered` (a string in `Comparison.reasons`) when |difference| < `Config.z_value` × standard error, or
  when the difference is 0 (the run cannot tell the two apart; a real difference with a standard error of 0
  is not underpowered). A narrative is acceptable under the same rule as in `measure`; `runs_duplicated` as
  there. `ValueError` `metric_unknown:<metric>`, and `nothing_paired` when no case ran on both sides.
  `trials_needed` is at least 1 when a difference exists.

**The trap:** "0.3 points apart, so equivalent". At three trials the fields gap is inside its noise: neither
equivalent nor worse, just not shown. The bound C1 needs no statistics: two serious cases were missed.

### Step 5 — The response, then ADR-005 and the memo

`migration_response(report, notice=None, today=None) -> Migration` (`response`, `days_left`, `reasons`):

| Situation | Response |
|---|---|
| the candidate passes every criterion | `rebaseline` |
| a criterion is missing and there is no notice, or at least `Config.migration_lead_days` (60) left | `defer` |
| a criterion fails or is missing, and a retirement date is set | `retune` |
| a criterion fails, no retirement date | `pin` |

Reasons `migration:<response>`, plus `retirement_in:<n>d` with a notice (and `model_retired` when it is
negative; `today` may be a date, a datetime or an ISO string); an undated notice raises `ValueError`
`notice_invalid`: a `retires_on` such as `30 June 2027` or `None`, an empty dict, or a notice that is a
string. Exactly `Config.migration_lead_days` left still defers; one day fewer is `retune`. A retired model
(`days_left` -40) is `retune` with `model_retired` added. The notices in the tests are hypothetical, never
real ones.

Copy `starter/adr/ADR-005-evaluation.md` and `MEMO-005-release-report.md` and fill them in. Score them against
[`rubric.md`](rubric.md), then compare with `solution/adr/`.

### What the tests expect

| | Sonnet 5.5, prompt v1 | Haiku 5.5, prompt v2 | Criterion |
|---|---|---|---|
| serious cases missed | 0 | 2 (PV-0006 in 3 trials, PV-0035 in 1) | C1 ≤ 0, bound: **fails** |
| field accuracy | 96.7 % | 96.0 % | C2 ≥ 95 %: passes |
| false alarms | 5.6 % | 3.2 % | C3 ≤ 10 %: passes |
| narratives acceptable | 94.4 % | 85.2 % (46 of 54) | C4 ≥ 90 %: **fails** |
| p95 latency | 7.0 s | 3.03 s | C5 ≤ 8 s: passes |
| cost per case | $0.00527 | $0.00043 | C6 ≤ $0.0025: passes |
| triage accuracy | 96.1 % | 95.6 % | not agreed (C7 dropped) |

Eval set: 60 cases, 18 serious, 13 from audit days, the quota of `eu|email|non_serious|normal_day` is 11. Vendor
set: 6 overlaps (`PV-0001`, `PV-0004`, `PV-0009`, `PV-0010`, `VND-001`, `VND-002`), the 8 audit-day cells
missing. Paired: fields −0.7 points ± 1.6, 16 trials needed; narratives −9.3 ± 6.5, 4 trials needed; both
`underpowered`. Judges: Haiku 5.5 and Sonnet 5.5 each 11 of 12, trusted. Response: `pin`; with a hypothetical
notice retiring on 30 June 2027, on 10 February, `retune` with 140 days left.

### Check

```bash
uv run pytest labs/lab-05-evaluation/starter                 # 855 passed
uv run pytest -m live labs/lab-05-evaluation/starter         # live: needs ANTHROPIC_API_KEY, about $0.002 (labs 1 to 5), 1 to 5 minutes
cd labs/lab-05-evaluation/starter
uv run python -m verdanne evaluate                           # eval sets, judge agreement, paired comparison, release report, offline
uv run python -m verdanne judge                              # live: needs ANTHROPIC_API_KEY, about $0.0004
```

```powershell
uv run pytest labs/lab-05-evaluation/starter; uv run pytest -m live labs/lab-05-evaluation/starter
cd labs\lab-05-evaluation\starter; uv run python -m verdanne evaluate; uv run python -m verdanne judge
```

On the live API (17 Dec 2026, SDK 2.22.0, effort medium; 93 judge calls in all, $0.086):

- **The planned judge was not good enough at first, and the first fault was ours.** With the verdict before the
  explanation, Haiku 5.5 agreed with Dr. Kaya on 9 of 12 narratives, Sonnet 5.5 on 11. Both called the long
  narrative N-11 "beyond the facts": it said the drug was "not restarted", a fact the case did not contain. They
  were right; the narrative was fixed.
- **Order matters in the schema.** With the verdict first, Haiku once gave `acceptable` and then wrote an
  explanation that ended "the verdict should be needs_revision" (N-10). With the explanation first, Haiku agreed on
  **11 of 12 in each of three trials**, Sonnet on 11 of 12: the same miss each time, N-04, where the seriousness
  criterion is only implied by "admitted". The rubric did not say it must be stated; the physician did.
- **No unacceptable narrative was ever passed** by either judge, in 92 calls; every verdict came back inside the
  enum, with `end_turn`. A judge call took 810 to 1,000 input tokens and 80 to 730 output tokens, 1.2 to 3.9 s;
  the three of the live check cost $0.00043.
- **Asking for the reasoning in the schema is refused.** One call whose schema had a `step_by_step_reasoning`
  property ("your full step-by-step reasoning") came back 200 with `stop_reason` `refusal`, category
  `reasoning_extraction`, 0 output tokens and no text: `parse_verdict` returns `None`, and the narrative counts as
  not acceptable. Ask for a one-sentence explanation; let the judge think in its thinking.

Not verified live: a `max_tokens` stop or an enum value in another casing on the judge (the fakes in the tests
cover them, from the structured outputs page); the paired runs themselves (recorded, fictional, like lab 2's); any
deprecation notice (none applies to the 5.5 models).

## Going further

- **A pairwise judge.** Instead of grading each narrative alone, show the judge both drafts and ask which is
  better, in both orders; count a flip as a tie (position bias). When is that better than two absolute grades?
- **More trials or more cases?** `trials_needed` shrinks the run-to-run noise; more cases shrink the case-to-case
  spread. Which one dominates the narrative gap here?
- **Staged rollout.** With instant rollback and live outcomes logged, a share of traffic could run the candidate.
  Which Safety Desk workload could take that risk, and which never could?
- **On your own project:** which of your criteria is a bound counted on cases, who agreed it and when, and is any
  of your eval cases also an example in your prompt?

## What the exam asks about this

Specific, measurable criteria, several side by side, agreed before the run; a bound on failures rather than a
mean; eval sets that mirror production with edge cases and no overlap with prompt examples; code, LLM and human
grading and when each fits; a judge with a rubric and a constrained verdict, checked against human labels, not
grading its own model; paired comparisons and trials when run-to-run variance is close to the effect; reporting
every criterion; migration responses inside a deprecation notice (pin, retune, rebaseline, defer). The revision
sheet of **D4** in the training by domain covers the facts.

Docs: [Define success criteria and build evaluations](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests) ·
[Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) ·
[Model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) (all read 17 Dec 2026)
