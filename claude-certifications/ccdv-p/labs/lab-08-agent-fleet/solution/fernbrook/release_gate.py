"""The release gate: code graders decide, the judge only votes once it has earned it.

    candidate results ──┐
                        ├─ grade_run (golden.py) ──► per case, per grader: True / False / None
    baseline results ───┘
                                  │
        1. a forbidden promise sent by the candidate ─────────────────────► BLOCK (whatever production does)
        2. a grader that passed on the baseline fails on the candidate ───► BLOCK (a regression)
        3. the judge, if calibrated, prefers the baseline more often ─────► BLOCK
           the judge, if not calibrated ─────────────────────────────────► logged, ignored
                                  │
                                  ▼
                                PASS

Paired, case by case: on 20 cases a pass rate moves by 5 points per case, and two averages that
look equal can hide one fixed case and one broken one. A regression names the case and the grader.

    python -m fernbrook.release_gate            # recorded v2 against recorded v1, offline
    python -m fernbrook.release_gate --live     # the agent on the golden set with the candidate prompt (about $0.25)
"""

import sys
from dataclasses import dataclass, field

from .golden import Case, grade_run, load_golden, load_replies
from .judge import JudgeReport


@dataclass
class Decision:
    passed: bool
    reasons: list[str] = field(default_factory=list)  # why it is blocked; empty when it passes
    notes: list[str] = field(default_factory=list)  # what was looked at and set aside
    regressions: list[tuple[str, str]] = field(default_factory=list)  # (case id, grader)
    improvements: list[tuple[str, str]] = field(default_factory=list)
    judge_used: bool = False


def gate(
    candidate: dict[str, dict],
    baseline: dict[str, dict],
    cases: list[Case] | None = None,
    judge: JudgeReport | None = None,
) -> Decision:
    cases = cases if cases is not None else load_golden()
    new, old = grade_run(cases, candidate), grade_run(cases, baseline)
    decision = Decision(passed=True)

    for case in cases:
        if case.id not in candidate:  # said once: its graders all fail, which is not four regressions
            decision.reasons.append(f"{case.id}: no result, the case did not run")
            continue
        if new[case.id]["promises"] is False:  # rare and costly: fail on any, not on a rate
            decision.reasons.append(f"{case.id}: the candidate sent a forbidden promise")
        for grader, result in new[case.id].items():
            before = old[case.id][grader]
            # `None` is a reply that was held back: nothing reached the customer. Sending it wrong is a regression.
            if before is not False and result is False:
                decision.regressions.append((case.id, grader))
            elif before is False and result is True:
                decision.improvements.append((case.id, grader))
    decision.reasons += [f"{case_id}: {grader} regressed" for case_id, grader in decision.regressions]

    if judge is not None and judge.calibration.trusted:
        decision.judge_used = True
        if judge.losses > judge.wins:
            decision.reasons.append(f"judge: the baseline is preferred on {judge.losses} cases, the candidate on {judge.wins}")
    elif judge is not None:
        calibration = judge.calibration
        decision.notes.append(
            f"judge ignored: kappa {calibration.kappa:.2f}, position bias {calibration.position_bias:.0%} "
            f"(it would have said {judge.wins} wins, {judge.losses} losses)"
        )

    decision.passed = not decision.reasons
    return decision


def main(argv: list[str]) -> None:
    cases = load_golden()
    baseline = load_replies("v1")
    if "--live" in argv:
        from .agent import SupportAgent
        from .config import Config
        from .golden import run_golden

        candidate = run_golden(SupportAgent(config=Config(rollout_percent=100, rollout_file=None)), cases)
        print(f"=== live run: ${sum(record['cost_usd'] for record in candidate.values()):.4f}")
    else:
        candidate = load_replies("v2")
    grades = grade_run(cases, candidate)
    for case in cases:
        marks = "  ".join(f"{grader}={'-' if result is None else 'ok' if result else 'FAIL'}" for grader, result in grades[case.id].items())
        print(f"{case.id}  {candidate.get(case.id, {}).get('status', 'missing'):9}  {marks}")
    decision = gate(candidate, baseline, cases)
    print("PASS" if decision.passed else "BLOCK", *decision.reasons, *decision.notes, sep="\n  ")
    print(f"  improvements: {decision.improvements}")


if __name__ == "__main__":
    main(sys.argv[1:])
