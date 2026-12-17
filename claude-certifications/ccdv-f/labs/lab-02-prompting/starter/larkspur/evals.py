"""Code graders and the golden-set run. Hugo's "eval" was 10 questions from the FAQ page, read by eye: 10/10.

Lab 2 replaces it with graders in code (step 3) and a balanced golden set (step 4).
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from . import data
from .prompting import NOT_IN_POLICIES_SENTENCE, build_request


@dataclass
class Grade:
    passed: bool
    reason: str  # "ok" | "missing:<fact>" | "invented:<claim>" | "should_decline" | "declined_wrongly"


@dataclass
class EvalReport:
    by_slice: dict[str, tuple[int, int]] = field(default_factory=dict)  # slice -> (passed, total)
    failures: list[tuple[str, str]] = field(default_factory=list)  # (case id, reason)


def grade(case: dict, answer: str | None) -> Grade:
    # TODO step 3: compare after normalising (case, spaces, apostrophes, invisible characters, every dash read as a
    #   space, "45 pounds" / "£ 45" / "£45.00"), whole numbers only ("£450" is not "£45", "12 years" is not
    #   "2 years"; "£4 5" stays "£4 5"). An empty, None or non-text answer fails.
    #   not_in_policies: NOT_IN_POLICIES_SENTENCE present (else should_decline), no number outside it (else
    #   invented:<number>), nothing else outside it (else invented:<the extra text>): a decline is exactly the
    #   sentence. answerable: the sentence absent (else declined_wrongly). An unknown slice raises ValueError.
    #   Then must_not_include (invented:<claim>), then must_include (missing:<fact>), else ok.
    raise NotImplementedError("grade: step 3")


def run_eval(version: str, answer_fn: Callable[[dict], str], cases: list[dict] | None = None) -> EvalReport:
    # TODO step 4: for each case of `cases` (default data.golden_questions()), answer_fn(build_request(question,
    #   version)), grade it, count (passed, total) per slice, and list the failures as (case id, reason).
    raise NotImplementedError("run_eval: step 4")
