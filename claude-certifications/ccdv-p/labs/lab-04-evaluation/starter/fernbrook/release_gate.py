"""The release gate. Lab 4, step 3.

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
    """TODO (step 3): compare the candidate's results with the baseline's on the golden set, and decide."""
    raise NotImplementedError("step 3: write the release gate")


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
