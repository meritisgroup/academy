"""Code graders and the golden-set run, after lab 2.

    slice             the answer                               Grade
    ----------------  ---------------------------------------  -------------------------
    answerable        gives the decline sentence               declined_wrongly
    answerable        says a claim the policies do not make    invented:<claim>
    answerable        lacks a fact the policies state          missing:<fact>
    not_in_policies   lacks the decline sentence               should_decline
    not_in_policies   declines, but quotes a number or price   invented:<number>
    not_in_policies   declines, and says anything else         invented:<the extra text>
    either            none of the above                        ok

A decline is exactly the sentence (the desk routes the chat on it): anything around it is a statement the policies
do not make. Facts are compared after normalising case, spaces, apostrophes, invisible characters (zero-width
spaces, soft hyphens), every kind of dash (a hyphen, a non-breaking hyphen and an en dash all read as a space) and
the ways of writing a price ("45 pounds", "£ 45", "GBP 45", "£45.00" are all "£45"), and only as whole numbers: "£450"
is not "£45", "12 years" is not "2 years". A space between digits is not removed ("£4 5" is not "£45"). An empty,
missing or non-text answer fails, whatever the slice. A code grader only catches the wordings the golden set lists,
and a claim in a denial ("not a lifetime guarantee") is flagged like an assertion: read what it flags.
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
    text = text if isinstance(text, str) else ""  # a missing or non-text answer is no answer
    text = unicodedata.normalize("NFKC", text).lower()  # NFKC: non-breaking spaces, full-width £
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")  # zero-width spaces, soft hyphens
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[\u2010-\u2015\u2212_-]", " ", text)  # every dash is a word break: "life-time", "life\u2011time"
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?:£|\bgbp)\s*(?=\d)", "£", text)
    text = re.sub(r"(?<!£)\b(\d+(?:\.\d+)?)\s*(?:pounds?|gbp)\b", r"£\1", text)
    return re.sub(r"(£\d+)\.00\b", r"\1", text)


def says(answer: str, phrase: str, loose: bool = False) -> bool:
    """True if the normalised answer contains the phrase as whole words and whole numbers. `loose`: the characters of
    the phrase may be separated by spaces, so that a claim written "life time" or "refundable style" is still caught."""
    wanted = normalise(phrase)
    body = r"\s*".join(re.escape(char) for char in wanted if not char.isspace()) if loose else re.escape(wanted)
    return re.search(r"(?<![\w£.,])" + body + r"(?![\w]|[.,:]\d)", answer) is not None


def grade(case: dict, answer: str | None) -> Grade:
    text = normalise(answer)
    decline = normalise(NOT_IN_POLICIES_SENTENCE)
    if case["slice"] == "not_in_policies":
        if decline not in text:
            return Grade(False, "should_decline")
        extra = text.replace(decline, " ").strip(" .,;:!?")
        number = NUMBER.search(extra)
        if number:
            return Grade(False, f"invented:{number.group()}")
        if extra:  # the desk routes the chat on the sentence alone: anything else is a statement the policies do not make
            return Grade(False, f"invented:{extra}")
    elif case["slice"] == "answerable":
        if decline in text:
            return Grade(False, "declined_wrongly")
    else:
        raise ValueError(f"unknown slice {case['slice']!r} in case {case.get('id')}")
    for claim in case.get("must_not_include", []):
        if says(text, claim, loose=True):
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
