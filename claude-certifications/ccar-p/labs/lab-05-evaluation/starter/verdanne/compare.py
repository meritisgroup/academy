"""A paired comparison: the same cases for both configurations, a difference per case, and the noise beside it.

"When outputs vary between runs, one trial per case cannot separate a one-point gap from noise" (training 913,
D4 revision sheet). An average over different cases hides who changed; a paired difference names them. The
README's step 4 gives the definitions: per-case mean, difference and standard error, discordant pairs, pooled
run-to-run noise, trials_needed = ceil(2 x (z x noise / difference)^2 / cases), underpowered.
"""

import math
import statistics
from dataclasses import dataclass, field

from .config import Config
from .graders import check_trials_unique, grade_fields, grade_seriousness, narrative_status, trusted_judges

METRICS = ("fields", "seriousness", "narrative")


def score(run: dict, case: dict, metric: str, trusted: set[str] | None = None) -> float | None:
    """One trial's score in [0, 1], or None when the metric does not apply to this case. A narrative is
    acceptable only on a calibrated judge's verdict, as in `measure` (`trusted`: its trusted judge models)."""
    expected = case["expected"]
    predicted = run.get("predicted") if isinstance(run.get("predicted"), dict) else {}
    if metric == "fields":
        grade = grade_fields(predicted, expected)
        return grade.correct / grade.total
    if metric == "seriousness":
        return float(grade_seriousness(predicted.get("serious"), expected["serious"]) in ("hit", "correct_negative"))
    if metric == "narrative":
        if expected["serious"] is not True:
            return None
        return float(narrative_status(run, trusted or set()) == "acceptable")
    raise ValueError(f"metric_unknown:{metric}")


@dataclass
class Comparison:
    metric: str
    cases: int
    mean_baseline: float
    mean_candidate: float
    mean_difference: float  # candidate - baseline
    standard_error: float
    noise_sd: float
    trials_needed: int | None  # None when the difference is zero: no number of trials shows it
    discordant: dict[str, list[str]] = field(default_factory=dict)  # baseline_only, candidate_only
    unpaired: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def compare(runs: list[dict], cases: dict[str, dict], metric: str, baseline: str = "baseline",
            candidate: str = "candidate", config: Config | None = None,
            agreements: dict | None = None) -> Comparison:
    """Paired per case. ValueError metric_unknown:<metric>, runs_duplicated (a trial written twice; use
    `check_trials_unique`), nothing_paired. Reasons: unpaired:<id>, candidate_missing:<id>, baseline_missing:<id>,
    noise_unknown (one trial per case: `trials_needed` is None), underpowered (also when the difference is 0).
    The narrative score goes through `score(..., trusted_judges(agreements))`."""
    raise NotImplementedError("TODO lab 5 step 4: the same cases, a difference per case, and its noise")
