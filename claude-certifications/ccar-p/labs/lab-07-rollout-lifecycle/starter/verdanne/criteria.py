"""Success criteria agreed before the run, a release report that shows every one of them, and the response to a
model change.

    step                    rule                                                    reason
    ---------------------   -----------------------------------------------------   ------------------------------
    load the criteria       id, metric, op (>= or <=), finite threshold, kind        criterion_invalid:<id>,
                            (bound or target), agreed_on as a date; ids unique       criterion_duplicate:<id>,
                                                                                     criteria_empty (ValueError)
    agreed in advance       agreed after the run date: dropped, and said            agreed_after_run:<id>
    check each criterion    on the candidate's measured value                       bound_violated:<id>,
                            no measured value: it fails, never skipped               target_missed:<id>,
                                                                                     criterion_missing:<id>
    report                  every criterion, in the agreed order; other metrics      decision ship only when all pass
                            under "not agreed in advance", never gating
    migration               rebaseline, pin, retune or defer (table in the README)   migration:<response>
"""

import datetime as dt
import math
import operator
from dataclasses import dataclass, field

from .config import Config

OPS = {">=": operator.ge, "<=": operator.le}
KINDS = ("bound", "target")
RESPONSES = ("rebaseline", "pin", "retune", "defer")


@dataclass(frozen=True)
class Criterion:
    id: str
    metric: str
    op: str
    threshold: float
    kind: str  # bound: a hard limit counted on cases; target: a level to reach
    agreed_by: str
    agreed_on: str  # ISO date


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _date(value: object) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def load_criteria(raw: object, run_date: str | None = None) -> tuple[list[Criterion], list[str]]:
    """The criteria file's `criteria` list (or the file itself) -> (criteria kept, reasons). A criterion agreed
    after `run_date` is dropped with agreed_after_run:<id>: it was written knowing the results."""
    entries = raw.get("criteria") if isinstance(raw, dict) else raw
    if not isinstance(entries, list) or not entries:
        raise ValueError("criteria_empty")
    limit = _date(run_date) if run_date is not None else None
    if run_date is not None and limit is None:
        raise ValueError("run_date_invalid")
    kept, reasons, seen = [], [], set()
    for index, entry in enumerate(entries):
        name = entry.get("id") if isinstance(entry, dict) else None
        label = name if isinstance(name, str) and name.strip() else f"#{index}"
        if not isinstance(entry, dict) or label.startswith("#"):
            raise ValueError(f"criterion_invalid:{label}")
        threshold, agreed_on = _number(entry.get("threshold")), _date(entry.get("agreed_on"))
        if (not isinstance(entry.get("metric"), str) or entry.get("op") not in OPS or threshold is None
                or entry.get("kind") not in KINDS or agreed_on is None):
            raise ValueError(f"criterion_invalid:{label}")
        if name in seen:
            raise ValueError(f"criterion_duplicate:{name}")
        seen.add(name)
        if limit is not None and agreed_on > limit:
            reasons.append(f"agreed_after_run:{name}")
            continue
        kept.append(Criterion(name, entry["metric"], entry["op"], threshold, entry["kind"],
                              str(entry.get("agreed_by", "")), entry["agreed_on"]))
    if not kept:
        raise ValueError("criteria_empty: none agreed before the run")
    return kept, reasons


@dataclass
class CriterionResult:
    criterion: Criterion
    baseline: float | None
    candidate: float | None
    passed: bool
    reason: str | None  # None when it passes


def check(criterion: Criterion, value: object) -> tuple[bool, str | None]:
    measured = _number(value)
    if measured is None:
        return False, f"criterion_missing:{criterion.id}"
    if OPS[criterion.op](measured, criterion.threshold):
        return True, None
    return False, f"{'bound_violated' if criterion.kind == 'bound' else 'target_missed'}:{criterion.id}"


@dataclass
class Report:
    results: list[CriterionResult]
    not_agreed: dict[str, tuple] = field(default_factory=dict)  # metric -> (baseline, candidate), never gating
    decision: str = "hold"
    reasons: list[str] = field(default_factory=list)


def release_report(criteria: list[Criterion], baseline: dict, candidate: dict) -> Report:
    """Every criterion, in the agreed order, on the candidate's value; the baseline beside it."""
    if not criteria:
        raise ValueError("criteria_empty")
    results = []
    for criterion in criteria:
        passed, reason = check(criterion, candidate.get(criterion.metric))
        results.append(CriterionResult(criterion, _number(baseline.get(criterion.metric)),
                                       _number(candidate.get(criterion.metric)), passed, reason))
    agreed = {criterion.metric for criterion in criteria}
    not_agreed = {metric: (baseline.get(metric), candidate.get(metric))
                  for metric in sorted(set(baseline) | set(candidate)) if metric not in agreed}
    reasons = [result.reason for result in results if result.reason]
    return Report(results, not_agreed, "ship" if not reasons else "hold", reasons)


def _show(value: object) -> str:
    if value is None:
        return "not measured"
    return f"{value:.4g}" if isinstance(value, float) else str(value)


def render_report(report: Report, title: str = "Release report") -> str:
    """Markdown for Rafael and Oren: one line per agreed criterion, pass or fail, then what nobody agreed on."""
    lines = [f"# {title}", "", f"**Decision: {report.decision}.**", "",
             "| Criterion | Metric | Agreed | Baseline | Candidate | Result |", "|---|---|---|---|---|---|"]
    for result in report.results:
        criterion = result.criterion
        lines.append(f"| {criterion.id} ({criterion.kind}) | {criterion.metric} | {criterion.op} "
                     f"{criterion.threshold:g}, {criterion.agreed_by}, {criterion.agreed_on} | {_show(result.baseline)} "
                     f"| {_show(result.candidate)} | {'pass' if result.passed else 'FAIL ' + str(result.reason)} |")
    if report.not_agreed:
        lines += ["", "Not agreed in advance, shown for information, never a reason to ship:", ""]
        lines += [f"- {metric}: baseline {_show(a)}, candidate {_show(b)}" for metric, (a, b) in report.not_agreed.items()]
    return "\n".join(lines) + "\n"


@dataclass
class Migration:
    response: str
    days_left: int | None
    reasons: list[str] = field(default_factory=list)


def migration_response(report: Report, notice: dict | None = None, today: str | dt.date | None = None,
                       config: Config | None = None) -> Migration:
    """What to do about the model under the release report:

    candidate passes every criterion                         rebaseline (move; its numbers become the baseline)
    a criterion cannot be measured, enough notice left       defer (measure it first)
    a criterion fails or cannot be measured, retirement set  retune (the prompt, for the replacement), then re-run
    a criterion fails, no retirement date                    pin (stay on the pinned snapshot)
    """
    config = config or Config()
    days_left = None
    if notice is not None:
        retires = _date(notice.get("retires_on")) if isinstance(notice, dict) else None
        today = today if isinstance(today, dt.date) else _date(today) if today is not None else dt.date.today()
        if retires is None or today is None:
            raise ValueError("notice_invalid: retires_on and today must be ISO dates")
        days_left = (retires - today).days
    missing = any(reason.startswith("criterion_missing:") for reason in report.reasons)
    if report.decision == "ship":
        response = "rebaseline"
    elif missing and (days_left is None or days_left >= config.migration_lead_days):
        response = "defer"
    elif days_left is not None:
        response = "retune"
    else:
        response = "pin"
    reasons = [f"migration:{response}"] + ([f"retirement_in:{days_left}d"] if days_left is not None else [])
    return Migration(response, days_left, reasons)
