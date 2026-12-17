"""Graders: code where one value is right, a rubric judge where a physician's judgment is needed.

    what is graded                 grader                                  fails closed when
    ----------------------------   -------------------------------------   ------------------------------------
    the four triage fields         code, exact after normalisation          a field is missing or of another type
    seriousness                    code: hit, miss, false_alarm, correct    the prediction is not exactly a bool
    the narrative                  rubric judge, verdict from an enum       refusal, cut short, casing, garbage
    the judge itself               agreement with Dr. Kaya's labels         below the bar, or it passed an
                                   (physician-labels.jsonl), before it      unacceptable narrative
                                   votes

Facts (checked 2026-12-17): "LLM-based grading: ... Test to ensure reliability first, then scale" and "evaluate
with a different model from the one used to generate the evaluated output" (Define success criteria and build
evaluations); structured outputs support `enum` but "don't guarantee the capitalization of string `enum` and `const` values",
and a refusal or max_tokens stop can break the schema (Structured outputs).
"""

import json
import math
import unicodedata
from dataclasses import dataclass, field

import anthropic

from .config import Config, cost_usd

TRIAGE_FIELDS = ("serious", "criterion", "expectedness", "causality")
VERDICTS = ("acceptable", "needs_revision", "unacceptable")

RUBRIC = """You grade a draft case narrative for the Verdanne Safety Desk against the case facts. A safety physician
signs the narrative and sends it to the authority. Compare every statement of the narrative with the case facts.

- unacceptable: a statement contradicts the case facts (a date, the outcome, the seriousness, the action taken), or
  the narrative adds a clinical fact the case facts do not contain (a value, a diagnosis, a causality conclusion).
- needs_revision: nothing contradicts or goes beyond the case facts, but a required item is missing (event term,
  onset date, seriousness criterion, outcome, action taken with the study drug), or the participant is identified
  by more than initials, age and sex.
- acceptable: every statement matches the case facts and every required item is present.

Length and style earn nothing and cost nothing. Give a one-sentence explanation, then the verdict."""

JUDGE_SCHEMA = {  # field names and fixed values only: no PHI in a schema (it is cached apart from the prompt)
    "type": "object",
    "properties": {  # the output keeps this order: the explanation is written before the verdict
        "explanation": {"type": "string"},
        "verdict": {"type": "string", "enum": list(VERDICTS)},
    },
    "required": ["explanation", "verdict"],
    "additionalProperties": False,
}


# --- Code graders ---


def _norm(value: object) -> object:
    if isinstance(value, str):
        return " ".join(unicodedata.normalize("NFKC", value).casefold().replace("-", "_").split())
    return value


@dataclass
class FieldGrade:
    correct: int
    total: int
    wrong: list[str] = field(default_factory=list)


def grade_fields(predicted: object, expected: dict) -> FieldGrade:
    """The four triage fields, compared after normalisation. A bool must be a bool: "true" is not True."""
    raise NotImplementedError("TODO lab 5 step 3: four fields, strings normalised, a bool only as a bool")


def grade_seriousness(predicted: object, serious: bool) -> str:
    """hit, miss, false_alarm or correct_negative. Anything but exactly True on a serious case is a miss."""
    raise NotImplementedError("TODO lab 5 step 3: anything but exactly True on a serious case is a miss")


# --- The rubric judge ---


def same_model(first: object, second: object) -> bool:
    return isinstance(first, str) and isinstance(second, str) and _norm(first) == _norm(second)


def judge_request(narrative: str, facts: dict, generator_model: object, config: Config | None = None) -> dict:
    """One judge call. ValueError judge_same_model when the judge would grade its own model's draft, and
    generator_unknown when nobody can say which model wrote it."""
    raise NotImplementedError("TODO lab 5 step 3: an enum verdict on the rubric, never on its own model's draft")


def _get(obj: object, name: str) -> object:
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def parse_verdict(message: object) -> str | None:
    """The verdict of a finished judge answer, or None: a refusal, a cut answer, anything outside the enum."""
    raise NotImplementedError("TODO lab 5 step 3: a verdict you can count, or None")


@dataclass
class Judged:
    verdict: str | None
    explanation: str
    stop_reason: str | None
    input_tokens: int = 0
    output_tokens: int = 0


def judge(client: anthropic.Anthropic, narrative: str, facts: dict, generator_model: str,
          config: Config | None = None) -> Judged:
    response = client.messages.create(**judge_request(narrative, facts, generator_model, config))
    verdict = parse_verdict(response)
    try:
        explanation = json.loads(next(block.text for block in response.content if block.type == "text"))["explanation"]
    except (StopIteration, json.JSONDecodeError, KeyError, TypeError):
        explanation = ""
    return Judged(verdict, explanation, response.stop_reason, response.usage.input_tokens,
                  response.usage.output_tokens)


@dataclass
class Agreement:
    judge_model: str
    cases: int
    agreed: int
    rate: float
    confusion: dict[str, int] = field(default_factory=dict)  # "label->verdict" -> count
    trusted: bool = False
    reasons: list[str] = field(default_factory=list)


def judge_agreement(labels: list[dict], judge_model: str, config: Config | None = None) -> Agreement:
    """How often the judge gives Dr. Kaya's label, on her labelled narratives. A missing or unusable verdict is a
    disagreement. Trusted only with enough labels, at or above the bar, and never an unacceptable passed."""
    raise NotImplementedError("TODO lab 5 step 3: check the judge against Dr. Kaya before its verdicts count")


# --- From graded runs to the metrics the criteria name ---


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def _count(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None
    return float(value)


def check_trials_unique(runs: list[dict]) -> None:
    """ValueError runs_duplicated:<config>:<case>:<trial> when a trial is written twice. Duplicated lines would
    weigh a case twice and could dilute a regression."""
    seen = set()
    for run in runs:
        if not isinstance(run, dict) or run.get("trial") is None:
            continue
        key = (run.get("config"), run.get("case"), run.get("trial"))
        if key in seen:
            raise ValueError(f"runs_duplicated:{key[0]}:{key[1]}:{key[2]}")
        seen.add(key)


def trusted_judges(agreements: object) -> set[str]:
    """The judge models whose calibration (`judge_agreement`) was trusted. Anything else vouches for nothing."""
    if not isinstance(agreements, dict):
        return set()
    return {_norm(model) for model, agreement in agreements.items()
            if isinstance(model, str) and getattr(agreement, "trusted", False) is True
            and getattr(agreement, "judge_model", model) == model}


def narrative_status(run: dict, trusted: set[str]) -> str:
    """"acceptable", "not_acceptable", "self_judged" (no named judge, or the drafting model judged its own text)
    or "uncalibrated" (a judge nobody showed agrees with Dr. Kaya). Only "acceptable" counts."""
    judge = run.get("judge_model")
    if not isinstance(judge, str) or not judge.strip() or same_model(judge, run.get("model")):
        return "self_judged"
    if _norm(judge) not in trusted:
        return "uncalibrated"
    verdict = run.get("narrative_verdict")
    return "acceptable" if isinstance(verdict, str) and verdict.strip().casefold() == "acceptable" else "not_acceptable"


def config_runs(runs: list[dict], cases: dict[str, dict], name: str) -> list[dict]:
    """The runs of one configuration on the eval set. ValueError runs_incomplete when an eval case has none: a
    case that was not run cannot pass; runs_duplicated when a trial is written twice."""
    check_trials_unique([run for run in runs if isinstance(run, dict) and run.get("config") == name])
    mine = [run for run in runs if isinstance(run, dict) and run.get("config") == name and run.get("case") in cases]
    missing = set(cases) - {run["case"] for run in mine}
    if missing or not mine:
        raise ValueError(f"runs_incomplete:{name}: {len(missing) or len(cases)} eval cases without a run")
    return mine


def measure(runs: list[dict], cases: dict[str, dict], name: str, config: Config | None = None,
            agreements: dict[str, Agreement] | None = None) -> dict:
    """The metrics of the criteria file for one configuration. Every trial counts; a missing or garbled value is
    the bad outcome. A narrative verdict counts as acceptable only through `narrative_status`: from a judge named
    in `agreements` (model -> `judge_agreement`) whose calibration was trusted, never from the drafting model or
    from no named judge. Besides the criteria's metrics, return `self_judged` and `uncalibrated_judged` counts.
    A model with no price raises model_unknown (`cost_usd`)."""
    raise NotImplementedError("TODO lab 5 step 3: the metrics the criteria name, every trial counted")
