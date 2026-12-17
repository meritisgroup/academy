"""Code graders and the golden-set run, after lab 2.

    slice             the answer                               Grade
    ----------------  ---------------------------------------  -------------------------
    answerable        gives the decline sentence               declined_wrongly
    answerable        says a claim the policies do not make    invented:<claim>
    answerable        lacks a fact the policies state          missing:<fact>
    not_in_policies   lacks the decline sentence               should_decline
    not_in_policies   declines, but quotes a number or price   invented:<number>
    either            none of the above                        ok

Facts are compared after normalising case, spaces, apostrophes and the ways of writing a price
("45 pounds", "£ 45", "GBP 45", "£45.00" are all "£45"), and only as whole numbers: "£450" is not "£45".
An empty or missing answer fails, whatever the slice.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field

from . import data
from .prompting import NOT_IN_POLICIES_SENTENCE, build_request

NUMBER = re.compile(r"£?\d+(?:[.,:]\d+)*")


@dataclass
class Grade:
    passed: bool
    reason: str  # "ok" | "missing:<fact>" | "invented:<claim>" | "should_decline" | "declined_wrongly"


@dataclass
class EvalReport:
    by_slice: dict[str, tuple[int, int]] = field(default_factory=dict)  # slice -> (passed, total)
    failures: list[tuple[str, str]] = field(default_factory=list)  # (case id, reason)


def normalise(text: str | None) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()  # NFKC: non-breaking spaces, full-width £
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?:£|\bgbp)\s*(?=\d)", "£", text)
    text = re.sub(r"(?<!£)\b(\d+(?:\.\d+)?)\s*(?:pounds?|gbp)\b", r"£\1", text)
    return re.sub(r"(£\d+)\.00\b", r"\1", text)


def says(answer: str, phrase: str) -> bool:
    """True if the normalised answer contains the phrase as whole words and whole numbers."""
    pattern = r"(?<![\w£.,])" + re.escape(normalise(phrase)) + r"(?![\w]|[.,:]\d)"
    return re.search(pattern, answer) is not None


def grade(case: dict, answer: str | None) -> Grade:
    text = normalise(answer)
    decline = normalise(NOT_IN_POLICIES_SENTENCE)
    if case["slice"] == "not_in_policies":
        if decline not in text:
            return Grade(False, "should_decline")
        number = NUMBER.search(text.replace(decline, " "))
        if number:
            return Grade(False, f"invented:{number.group()}")
    elif case["slice"] == "answerable":
        if decline in text:
            return Grade(False, "declined_wrongly")
    else:
        raise ValueError(f"unknown slice {case['slice']!r} in case {case.get('id')}")
    for claim in case.get("must_not_include", []):
        if says(text, claim):
            return Grade(False, f"invented:{claim}")
    for fact in case.get("must_include", []):
        if not says(text, fact):
            return Grade(False, f"missing:{fact}")
    return Grade(True, "ok")


def run_eval(version: str, answer_fn: Callable[[dict], str], cases: list[dict] | None = None) -> EvalReport:
    """Ask every golden question with prompt `version`, grade each answer, count per slice."""
    report = EvalReport()
    for case in cases if cases is not None else data.golden_questions():
        result = grade(case, answer_fn(build_request(case["question"], version)))
        passed, total = report.by_slice.get(case["slice"], (0, 0))
        report.by_slice[case["slice"]] = (passed + result.passed, total + 1)
        if not result.passed:
            report.failures.append((case["id"], result.reason))
    return report
