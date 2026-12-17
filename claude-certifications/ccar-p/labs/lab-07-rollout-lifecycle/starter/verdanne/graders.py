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
    predicted = predicted if isinstance(predicted, dict) else {}
    wrong = []
    for name in TRIAGE_FIELDS:
        got, want = predicted.get(name), expected.get(name)
        same = (got is want) if isinstance(want, bool) else (isinstance(got, str) and _norm(got) == _norm(want))
        if not same:
            wrong.append(name)
    return FieldGrade(len(TRIAGE_FIELDS) - len(wrong), len(TRIAGE_FIELDS), wrong)


def grade_seriousness(predicted: object, serious: bool) -> str:
    """hit, miss, false_alarm or correct_negative. Anything but exactly True on a serious case is a miss."""
    if serious is True:
        return "hit" if predicted is True else "miss"
    return "correct_negative" if predicted is False else "false_alarm"


# --- The rubric judge ---


def same_model(first: object, second: object) -> bool:
    return isinstance(first, str) and isinstance(second, str) and _norm(first) == _norm(second)


def judge_request(narrative: str, facts: dict, generator_model: object, config: Config | None = None) -> dict:
    """One judge call. ValueError judge_same_model when the judge would grade its own model's draft, and
    generator_unknown when nobody can say which model wrote it."""
    config = config or Config()
    if not isinstance(generator_model, str) or not generator_model.strip():
        raise ValueError("generator_unknown: say which model drafted the narrative")
    if same_model(generator_model, config.judge_model):
        raise ValueError(f"judge_same_model: {config.judge_model} would grade its own draft")
    content = (f"<case_facts>\n{json.dumps(facts, ensure_ascii=False, sort_keys=True)}\n</case_facts>\n\n"
               f"<narrative>\n{narrative}\n</narrative>\n\nGrade the narrative.")
    return {
        "model": config.judge_model,
        "max_tokens": config.judge_max_tokens,  # thinking counts against it
        "system": RUBRIC,
        "messages": [{"role": "user", "content": content}],  # PHI only in message content
        "output_config": {"effort": config.judge_effort, "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
    }


def _get(obj: object, name: str) -> object:
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def parse_verdict(message: object) -> str | None:
    """The verdict of a finished judge answer, or None: a refusal, a cut answer, anything outside the enum."""
    if _get(message, "stop_reason") != "end_turn":
        return None
    try:
        text = next(_get(block, "text") for block in _get(message, "content") or []
                    if _get(block, "type") == "text")
        answer = json.loads(text)
    except (StopIteration, TypeError, json.JSONDecodeError):
        return None
    verdict = answer.get("verdict") if isinstance(answer, dict) else None
    if not isinstance(verdict, str):
        return None
    verdict = unicodedata.normalize("NFKC", verdict).strip().casefold()  # enum casing is not guaranteed
    return verdict if verdict in VERDICTS else None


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
    config = config or Config()
    agreed, confusion, reasons = 0, {}, []
    for record in labels:
        label = record.get("physician_label")
        verdicts = record.get("judge_verdicts") if isinstance(record.get("judge_verdicts"), dict) else {}
        verdict = verdicts.get(judge_model)
        verdict = verdict.strip().casefold() if isinstance(verdict, str) else None
        verdict = verdict if verdict in VERDICTS else "unusable"
        key = f"{label}->{verdict}"
        confusion[key] = confusion.get(key, 0) + 1
        agreed += verdict == label
        if label == "unacceptable" and verdict == "acceptable":
            reasons.append(f"judge_passed_unacceptable:{record.get('id')}")
    cases = len(labels)
    rate = agreed / cases if cases else 0.0
    if cases < config.judge_min_labels:
        reasons.insert(0, "too_few_labels")
    if rate < config.judge_min_agreement:
        reasons.insert(0, "judge_below_agreement")
    trusted = not reasons
    if not trusted:
        reasons.insert(0, "judge_not_calibrated")
    return Agreement(judge_model, cases, agreed, rate, confusion, trusted, reasons)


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
    the bad outcome. A narrative verdict counts as acceptable only from a judge named in `agreements` (model ->
    `judge_agreement`) whose calibration was trusted, and never from the drafting model or from no named judge
    (`self_judged`, `uncalibrated_judged`). A model with no price raises model_unknown."""
    config = config or Config()
    mine = config_runs(runs, cases, name)
    trusted = trusted_judges(agreements)
    correct = total = false_alarms = negatives = right = acceptable = drafted = self_judged = uncalibrated = 0
    missed: set[str] = set()
    latencies, costs = [], []
    for run in mine:
        expected = cases[run["case"]]["expected"]
        predicted = run.get("predicted") if isinstance(run.get("predicted"), dict) else {}
        grade = grade_fields(predicted, expected)
        correct, total = correct + grade.correct, total + grade.total
        outcome = grade_seriousness(predicted.get("serious"), expected["serious"])
        right += outcome in ("hit", "correct_negative")
        if outcome == "miss":
            missed.add(run["case"])
        if expected["serious"] is False:
            negatives += 1
            false_alarms += outcome == "false_alarm"
        else:
            drafted += 1
            status = narrative_status(run, trusted)
            self_judged += status == "self_judged"
            uncalibrated += status == "uncalibrated"
            acceptable += status == "acceptable"
        latency = _count(run.get("latency_s"))
        latencies.append(math.inf if latency is None else latency)
        tokens_in, tokens_out = _count(run.get("input_tokens")), _count(run.get("output_tokens"))
        costs.append(math.inf if tokens_in is None or tokens_out is None
                     else cost_usd(run.get("model", "?"), tokens_in, tokens_out))
    return {
        "field_accuracy": correct / total,
        "serious_misses": len(missed),
        "false_alarm_rate": false_alarms / negatives if negatives else 1.0,
        "narrative_acceptable_rate": acceptable / drafted if drafted else 0.0,
        "latency_p95_s": _percentile(latencies, config.latency_percentile),
        "cost_per_case_usd": sum(costs) / len(costs),
        "triage_accuracy": right / len(mine),
        "self_judged": self_judged,
        "uncalibrated_judged": uncalibrated,
    }
