"""Success criteria agreed before the run, a release report that shows every one of them, and the response to a
model change.

The vendor reported "average field accuracy 96.1 % against 96.4 %: equivalent" and proposed a criterion of its own
the day after the run. Oren wants the results against what the SOW says. The README's steps 1 and 5 give the
rules and the reason strings; release-criteria.json holds the criteria, who agreed each and when.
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
    """The criteria file's `criteria` list (or the file itself) -> (criteria kept, reasons). ValueError:
    criterion_invalid:<id>, criterion_duplicate:<id> (ids compared after NFKC, strip, casefold), criteria_empty,
    run_date_missing (no `run_date` argument and none in the file), run_date_invalid. A criterion agreed after
    `run_date` is dropped with agreed_after_run:<id>; one agreed on the run date is kept."""
    raise NotImplementedError("TODO lab 5 step 1: criteria nobody can check are refused, late ones dropped")


@dataclass
class CriterionResult:
    criterion: Criterion
    baseline: float | None
    candidate: float | None
    passed: bool
    reason: str | None  # None when it passes


def check(criterion: Criterion, value: object) -> tuple[bool, str | None]:
    """(True, None), (False, "bound_violated:<id>"), (False, "target_missed:<id>") or, for a value nobody measured,
    (False, "criterion_missing:<id>")."""
    raise NotImplementedError("TODO lab 5 step 1: a bound, a target, and a value that is not there")


@dataclass
class Report:
    results: list[CriterionResult]
    not_agreed: dict[str, tuple] = field(default_factory=dict)  # metric -> (baseline, candidate), never gating
    decision: str = "hold"
    reasons: list[str] = field(default_factory=list)


def release_report(criteria: list[Criterion], baseline: dict, candidate: dict) -> Report:
    """Every criterion, in the agreed order, on the candidate's value; the baseline beside it; decision "ship" only
    when every criterion passes; metrics no criterion names in `not_agreed`."""
    raise NotImplementedError("TODO lab 5 step 1: every criterion, never the subset that improved")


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
    """rebaseline, defer, retune or pin (the table of step 5). reasons: migration:<response>, and
    retirement_in:<n>d with a notice, and model_retired when that is negative. `today` may be a date or a datetime.
    ValueError notice_invalid when retires_on or today is not a date."""
    raise NotImplementedError("TODO lab 5 step 5: the response that fits the report and the notice")
