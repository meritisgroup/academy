"""A paired comparison: the same cases for both configurations, a difference per case, and the noise beside it.

    per case             mean score over its trials, for each configuration
    difference           candidate - baseline, per case; its mean and standard error over the cases
    discordant pairs     cases right in every trial for one configuration and not for the other, by name
    noise                run-to-run standard deviation within a case (pooled over cases and configurations)
    underpowered         |mean difference| < z x standard error: this run cannot tell the two apart
    trials_needed        trials per case for run-to-run noise alone to hide a difference this size no more:
                         ceil(2 x (z x noise / difference)^2 / cases)

"When outputs vary between runs, one trial per case cannot separate a one-point gap from noise" (training 913,
D4 revision sheet). An average over different cases hides who changed; a paired difference names them.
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
    trials_needed: int | None  # None when the difference is zero (no number of trials shows it) or noise is unknown
    discordant: dict[str, list[str]] = field(default_factory=dict)  # baseline_only, candidate_only
    unpaired: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def compare(runs: list[dict], cases: dict[str, dict], metric: str, baseline: str = "baseline",
            candidate: str = "candidate", config: Config | None = None,
            agreements: dict | None = None) -> Comparison:
    config = config or Config()
    if metric not in METRICS:
        raise ValueError(f"metric_unknown:{metric}")
    check_trials_unique(runs)
    trusted = trusted_judges(agreements)
    scores: dict[str, dict[str, list[float]]] = {baseline: {}, candidate: {}}
    for run in runs:
        name, case_id = (run.get("config"), run.get("case")) if isinstance(run, dict) else (None, None)
        if name in scores and case_id in cases:
            value = score(run, cases[case_id], metric, trusted)
            if value is not None:
                scores[name].setdefault(case_id, []).append(value)
    a, b = scores[baseline], scores[candidate]
    paired = sorted(set(a) & set(b))
    unpaired = sorted(set(a) ^ set(b))
    if not paired:
        raise ValueError(f"nothing_paired:{metric}")
    diffs = [statistics.fmean(b[case]) - statistics.fmean(a[case]) for case in paired]
    mean_diff = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else math.inf
    variances = [statistics.variance(values) for side in (a, b) for case, values in side.items()
                 if case in paired and len(values) > 1]
    noise = math.sqrt(statistics.fmean(variances)) if variances else 0.0
    if math.isclose(mean_diff, 0, abs_tol=1e-9) or not variances:  # a float sum of equal means is not always 0.0
        needed = None  # no difference to show, or one trial per case: there is no noise estimate, not a noise of 0
    else:
        needed = max(1, math.ceil(2 * (config.z_value * noise / abs(mean_diff)) ** 2 / len(paired)))
    discordant = {
        "baseline_only": [case for case in paired if min(a[case]) == 1 and min(b[case]) < 1],
        "candidate_only": [case for case in paired if min(b[case]) == 1 and min(a[case]) < 1],
    }
    reasons = [f"unpaired:{case}" for case in unpaired]
    reasons += [f"candidate_missing:{case}" for case in unpaired if case in a]  # a case the candidate never ran
    reasons += [f"baseline_missing:{case}" for case in unpaired if case in b]
    if not variances:
        reasons.append("noise_unknown")
    if math.isclose(mean_diff, 0, abs_tol=1e-9) or not abs(mean_diff) >= config.z_value * se:
        reasons.append("underpowered")
    return Comparison(metric, len(paired), statistics.fmean(statistics.fmean(a[c]) for c in paired),
                      statistics.fmean(statistics.fmean(b[c]) for c in paired), mean_diff, se, noise, needed,
                      discordant, unpaired, reasons)
