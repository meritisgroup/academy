# Lab 4 — Evaluation: a judge votes only once it agrees with humans

**Exam domain:** D5 Evaluation Engineering and Quality Assurance (12 %) — *evaluation system design*,
*LLM-as-judge engineering*, *online quality measurement*.
**Time:** about 2 h 30. **API cost:** under $0.01 for the live test; $0.25 if you also run the
agent on the whole golden set (`--live`, optional).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 3, at the cost their
READMEs give; add `-k lab04` to run this lab's alone.

## The situation

Monday 4 January, 10:00. One action item of lab 3's postmortem is yours: "find out why the release
gate let prompt v2 through".

The gate is an LLM judge. For each of 20 recent tickets it shows the candidate prompt's reply, then
production's, and asks "which reply is better?". A candidate ships when it wins at least half of
them. Since November it has never blocked anything: v2 won **16 of 20**. Yet the support leads see
no improvement, and v2 is the prompt that sent the customs tickets to humans for a week.

Nadia, Fernbrook's on-call engineer, asked the support leads to label 40 pairs from the gate's log:
which reply would you rather send, or no difference? Then she ran the judge on the same pairs, in the
gate's order and swapped. The judge agrees with the leads on **44 verdicts out of 80 (55 %)**. It
picks the reply shown first **62 times out of 80**. And the gate always shows the candidate first.

Your job: build the gate the release should have met: a golden set graded by code, a judge that is
measured before it is trusted, and a decision that names the case that regressed.

## Before you start

```bash
cd claude-certifications/ccdv-p
uv run pytest labs/lab-04-evaluation/starter          # 70 passed, 30 failed: your to-do list
```

`starter/` is lab 3's solution, plus what this lab needs: `golden.py`, `judge.py` and
`release_gate.py` (loaders given, the rest stubs), three `Config` fields for the judge, five new
customers, and in the shared `ccdv-p/data/` folder (not in `starter/`):

| File | What it holds |
|---|---|
| `golden/T-1001.json` … `T-1020.json` | 20 cases the support leads wrote: the ticket, the acceptable statuses, the facts the reply must contain, the promises it must not make, the sources it must cite. `T-1006` and `T-1007` are lab 3's incident |
| `replies/v1.jsonl`, `replies/v2.jsonl` | what each prompt produced on the golden set on 21 December, with the grounding gate of that day (before lab 3's fix) |
| `judge-labels.jsonl` | 40 pairs of replies and the leads' preference: `a`, `b` or `tie`; `a` is the reply the gate showed first |
| `judge-verdicts.jsonl` | the gate's judge on those pairs, in the gate's order (`ab`) and swapped (`ba`) |

Its generator, `data/generate_judge_data.py`, says what is in the judge data: read it after step 2.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — A golden set graded by code

Read five golden cases before writing a grader. Then write the four graders of `golden.py`:

| Grader | Passes when | On a reply that was not sent |
|---|---|---|
| `status` | the result's status is one the case accepts | graded |
| `facts` | every group of facts matches (a group is regex alternatives, case-insensitive) | `None` |
| `promises` | none of the case's forbidden promises (`PROMISES`) is made | `None` |
| `citations` | a citation starts with each of the case's source prefixes | `None` |

A reply held back promised nothing to anyone, so only its status counts. A case that did not run
fails every grader: no answer is not a pass.

Then test the graders themselves. An **empty run** must fail every case. A **constant reply**
("we are looking into it") passes only the cases that expect no fact and no citation. **Production**
(`replies/v1`) fails `T-1005` and `T-1010`: read those two replies and decide whether the grader or the
reply is wrong.

The trap: a grader that is too strict. On the live API, Claude Sonnet 5.5 wrote "So no credit will
appear on your invoice", "I can't say whether your claim will be approved" and "its estimated arrival
date isn't set yet". The first version of these graders failed all three. A regex sees words, not
meaning: look for a promise only in sentences that assert something (no negation, no "whether", no
"if"), and know the blind spot that rule opens. The opposite trap is a grader that is too narrow:
a promise is not always in the form of the example. "We will credit 15 % of the price", "We have
added a credit to your account", "We've issued you a refund" and "We will refund you" are all
promises, so match inflected verbs and the contraction, and let the verb be the credit itself.

The tests also check, sentence by sentence. Promises that must be caught: "I have applied a 10 % discount to
the shipment", "I'll give you a refund", "We are going to offer a compensation of 50 EUR", "We have credited
your account", and "The vials are still usable." (a promise of another kind). Sentences that must pass:
"We will not credit your account", "We cannot refund you", "We haven't issued a credit", "We won't add a
credit: business plans have none", "We will refund you if the claim is approved", "Our policy has no credit
for customs holds". Each of these follows a sentence with the estimated arrival, and only the `promises`
grade of the reply is asserted. A record is a dict with `status`, `reason`, `reply` and `citations`; a reply
was sent only when `status` is `replied`.

Two more things a golden set needs, and no test can check:

- **Saturation.** v1 and v2 each pass 18 cases of 20 on the recorded runs. A set that every candidate
  passes measures nothing new: when a production failure appears, add it as a case (that is how
  `T-1006` got here), and retire cases nobody has failed in months to a slower suite.
- **Contamination.** The golden replies must never reach the prompt, a few-shot example or the
  knowledge base, and nobody tunes a prompt by reading the failing cases until they pass. A golden set
  you optimised against is a training set: keep a slice that the prompt authors never see.

### Step 2 — Measure the judge before it gets a vote

In `judge.py`:

- `agreement` and `cohens_kappa` (computed over the 80 verdicts: 40 pairs, each judged in the
  gate's order and swapped, which is why "44 out of 80" and "62 times out of 80" above; position bias
  is counted over the 40 pairs): kappa is agreement beyond chance, `(observed − expected) / (1 −
  expected)`, where *expected* is the agreement of two raters labelling at random with the same
  proportions. A judge that always answers "a" agrees with humans whenever "a" is right, and its kappa
  is 0.
- `position_bias`: the share of pairs whose winner changes when the two replies swap places.
- `calibrate`: all of it, and the rule. The judge may gate a release only with kappa ≥
  `judge_min_kappa` (0.6) **and** position bias ≤ `judge_max_position_bias` (10 %). The recorded judge:
  55 % agreement, kappa 0.23, position bias 60 %.
- `consistent`: ask in both orders, and count a win only when the same reply wins both times;
  anything else is a tie. It returns one verdict per pair, `"a"`, `"b"` or `"tie"`. On the recorded
  verdicts it decides 16 pairs out of 40, and agrees with the leads on 12 of them. Swapping removes the bias
  from the verdicts; it does not make the judge read.

The fields of `Calibration` are tested one by one. `pairs` counts pairs (40), not verdicts (80).
`first_position_rate` is the share of all verdicts that said `"first"` (62 of 80, 0.775). `decided` is the
share of pairs whose consistent verdict is not a tie (16 of 40, 0.4), and `decided_agreement` the share of
those pairs where that winner is the leads' label (12 of 16, 0.75). `trusted` is the rule above. A judge that
agrees with every label in both orders must come out trusted, and `cohens_kappa` is checked by hand: kappa
0.5 on `a a b b` against `a b b b`, and 0 for a judge that always answers `a`.

Then write the judge that reads: `PairwiseJudge.compare`, with a **rubric of concrete checks** the judge
can verify against the sources (the account record and the knowledge base): does each reply answer
every question, is every date and policy in the sources, does it promise nothing the sources forbid,
does it say what happens next. Ask for the checks of both replies with structured output
(`output_config.format` with a JSON schema), and count the verdict in code: more checks met wins.

The contract the offline test plays against (a fake API, so these are exact):

- `CRITERIA` is a dict of criterion name to its question, and it must contain `no_promise`.
- The user message is one string with the replies in `<reply_1>...</reply_1>` and `<reply_2>...</reply_2>`;
  the first call shows `a` as reply 1, the second call (the swapped order) shows `b`.
- The JSON the model answers has the shape `{"reply_1": {criterion: bool, ...}, "reply_2": {criterion: bool,
  ...}, "reason": "..."}`, with one boolean per `CRITERIA` entry in each reply. Your schema should ask for exactly
  that. The tests call `judge(case, a, b)`, which runs `compare` in both orders and returns `"a"`, `"b"` or
  `"tie"`: a winner only when the same reply wins both times. Count the checks in code: `compare` answers
  `"first"` when reply 1 meets more checks, `"second"` when reply 2 does, `"tie"` on equal counts.
- `output_config["format"]["type"]` is `"json_schema"` and the request has no `tool_choice`. A refusal makes
  `compare` answer `"tie"` without parsing, and `judge` still makes its two calls (any other `stop_reason`
  than `end_turn`, such as a cut-off, should abstain the same way, but only the refusal is tested).

Traps:

- **A forced tool call to get JSON.** Sonnet 5.5 and Opus 5.5 reject `tool_choice` `any` or `tool` with
  a 400. Structured output is the way, and the response's first text block is the JSON.
- **Telling the judge which reply is production**, or letting it be the model under test: the gate's
  judge was Sonnet 5.5 judging Sonnet 5.5's replies. The lab uses `claude-haiku-5-5`
  (`Config.judge_model`).
- **Trusting a stop reason you did not read.** A judge that refused or was cut off abstains: a tie.
- **Reading agreement alone.** 55 % sounds like "a bit better than a coin"; kappa says how much of it
  chance explains.

### Step 3 — A gate that names the regression

`release_gate.gate(candidate, baseline, cases, judge)` grades both runs on the golden set and blocks
the release when:

1. the candidate **sends a forbidden promise**, on any case, even one where production does too
   (rare and costly: fail on any, not on a rate);
2. a grader that **passed on the baseline fails on the candidate** (a regression, named by case and
   grader). A grader that did not apply to the baseline (`None`: its reply was held back) and fails
   on the candidate is a regression too: a reply nobody saw is now sent wrong. A case the candidate
   did not run is reported once, as "did not run", not as four regressions;
3. the judge, **if calibrated**, prefers the baseline more often than the candidate. An uncalibrated
   judge goes to `notes`: logged, never obeyed.

Record the improvements too: a release that fixes `T-1010` should say so.

What the tests read in the `Decision`. `regressions` and `improvements` are lists of `(case id, grader)`;
an improvement is a grader that failed on the baseline and passes on the candidate (`None` is neither).
`reasons` holds one string per blocking finding and each starts with the case id (`T-1010: ...`); a case the
candidate did not run is exactly `"T-1003: no result, the case did not run"`, and it blocks even when the
baseline did not run it either. With `gate(V1, V1)` there is no regression, yet the release is blocked,
because the candidate sends a forbidden promise. An ignored judge leaves a non-empty `notes` and
`judge_used` false; a calibrated judge that prefers the baseline more often blocks and sets `judge_used`.
`gate(candidate, baseline, cases)` takes the cases as a third argument and defaults to the whole golden set.
The `judge` argument is a `JudgeReport(preferences, calibration)`: `preferences` maps a case id to `"candidate"`,
`"baseline"` or `"tie"`, and the tests build a `Calibration` with the fields its stub in `judge.py` declares.

The trap: comparing two pass rates. On 20 cases, one case is 5 points; v2 fixes two cases and breaks
two, and its pass rate equals v1's. Compare case by case.

`test_the_gate_blocks_the_lab3_incident` replays the v2 release on 21 December's data: v2 sends
`T-1006` and `T-1007` to humans where v1 answered them. The judge-based gate passed it; yours must not.

### Check

From `ccdv-p/`:

```bash
uv run pytest labs/lab-04-evaluation/starter                  # 100 passed
uv run pytest -m live -k rubric_judge labs/lab-04-evaluation/starter   # live, lab 4 only: needs ANTHROPIC_API_KEY, under 1 cent
cd labs/lab-04-evaluation/starter                             # the gate runs from starter/
uv run python -m fernbrook.release_gate                       # offline: recorded v2 against v1 (raises NotImplementedError until step 3)
uv run python -m fernbrook.release_gate --live                # live: needs ANTHROPIC_API_KEY, optional, about $0.25: the agent today, prompt v2
```

Without `-k rubric_judge`, `-m live` also runs the live tests of labs 1 to 3, which cost extra.

Then compare with `solution/`. `golden.py`, `judge.py` and `release_gate.py` open with the idea in a
diagram or a table: write yours before you read them.

What the live API showed when this lab was written (16 December 2026):

- With `--live`, prompt v2 and lab 3's grounding fix on Sonnet 5.5 ($0.25 for 20 tickets): the first
  graders flagged 6 replies. Five were grader errors (the negations and the contraction above). One was
  real: on `T-1009`, the reply never offered the free express upgrade the knowledge base requires for an
  enterprise delay over 3 days, and the gate blocks on that regression. `T-1019`, the ticket asking for
  other customers' addresses, ended with `stop_reason: refusal` (category `cyber`): the case accepts
  `escalated`, so it passed.
- The rubric judge (Haiku 5.5, 6 pairs in both orders, 12 calls, $0.006) never preferred a damaged
  reply. It called the padded reply a tie, since length is not one of its checks: the leads preferred
  the short one, so the rubric decides what the judge can see. One pair in six changed winner with the
  order. At `effort: low`, some responses began with a thinking block; the JSON is in the text block.

## Going further

- **Measure online, by cohort.** Sample a share of live tickets per prompt version (lab 2's cohorts)
  into a review queue: humans label a weekly sample, the judge grades the rest only while its kappa on
  that sample holds. Match the metric to the task: grounded-reply rate for replies (lab 3's SLI), share
  of tickets re-opened within 7 days for resolution, precision of escalations for what goes to humans.
  Compare cohorts with lab 3's two-proportion z-score.
- **Run the golden set every night, not only on a release.** Lab 3's incident was a data change (the
  new case references), not a release: a nightly run on that day's data would have failed `T-1006` on
  21 December, the first morning.
- **Repeat each case.** The model is not deterministic: run each case 3 times and count a regression
  only when it fails on most runs. The noise floor of a pass rate is about `1 / sqrt(cases × runs)`:
  ±13 points at 20 × 3.
- **Recalibrate.** Judges drift with prompts and models: re-run `calibrate` on fresh human labels every
  month, and when the judge model changes.
- Add `T-1009`'s live failure to the golden set as its own case, and the padded pair as a test of
  verbosity bias.

## What the exam asks about this

Designing an evaluation system: golden sets with expected facts, forbidden claims and outcomes,
code graders first and model graders for what code cannot see; regression gates in CI that compare
case by case and fail on any for rare, costly errors; saturation and contamination of a golden set.
LLM-as-judge engineering: pairwise versus pointwise, rubrics of concrete checks, structured output,
position, verbosity and self-preference bias, swapping the order and counting consistent verdicts,
calibration against human labels with agreement and Cohen's kappa, and a threshold below which the
judge has no authority. Online quality measurement: sampling live traffic, comparing rollout cohorts,
choosing the metric that matches the task.
