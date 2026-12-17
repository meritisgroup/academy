"""The cheapest model and effort that meets every bar, from recorded runs, never from the tier's reputation.

    step                                   rule                                              reason when it fails
    -------------------------------------  ------------------------------------------------  -----------------------
    group the runs by (model, effort)      a config must cover every case of the eval set    incomplete_runs
    score each config                      counts on cases; a missing value is the bad case
    price the config                       a model with no price is rejected, never free     model_unknown
    check every bar                        all must hold; a bound is a count, not an average fails_bar:<metric>
    pick                                   cheapest passing config, then lowest latency
    nothing passes                         say so, do not relax a bar                        no_config_meets_bars
"""

import math
import operator
from dataclasses import dataclass, field

from .config import PRICES, Config, cost_usd

OPS = {">=": operator.ge, "<=": operator.le}


@dataclass
class Choice:
    workload: str
    model: str | None
    effort: str | None
    metrics: dict = field(default_factory=dict)
    rejected: dict[str, list[str]] = field(default_factory=dict)  # "model/effort" -> reasons
    reasons: list[str] = field(default_factory=list)


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
        return None
    return float(value)


def _cost(row: dict) -> float:
    """An unknown model has no price: infinite, so it can never be the cheapest (select_config also names it)."""
    try:
        return cost_usd(row.get("model"), _number(row.get("input_tokens")) or 0, _number(row.get("output_tokens")) or 0)
    except ValueError:
        return math.inf


def score(rows: list[dict], config: Config | None = None) -> dict:
    """Metrics of one (model, effort) over its rows. A missing or garbled value counts as the bad outcome."""
    config = config or Config()
    serious = [row for row in rows if row.get("serious") is True]
    not_serious = [row for row in rows if row.get("serious") is False]
    correct = sum(_number(row.get("fields_correct")) or 0 for row in rows)
    total = sum(_number(row.get("fields_total")) or 0 for row in rows)
    latencies = [_number(row.get("latency_s")) for row in rows]
    costs = [_cost(row) for row in rows]
    return {
        "cases": len({row.get("case") for row in rows}),
        "field_accuracy": correct / total if total else 0.0,
        "serious_misses": sum(1 for row in serious if row.get("predicted_serious") is not True),
        "false_alarm_rate": (sum(1 for row in not_serious if row.get("predicted_serious") is not False)
                             / len(not_serious)) if not_serious else 1.0,
        "triage_accuracy": sum(1 for row in rows if row.get("predicted_serious") is row.get("serious")
                               and isinstance(row.get("serious"), bool)) / len(rows) if rows else 0.0,
        "latency_p95_s": _percentile([math.inf if value is None else value for value in latencies],
                                     config.latency_percentile) if rows else math.inf,
        "cost_per_case_usd": sum(costs) / len(costs) if costs else math.inf,
    }


def failed_bars(metrics: dict, bars: object) -> list[str]:
    """Every bar is checked; an unknown metric, operator or value fails closed."""
    if not isinstance(bars, list) or not bars:
        return ["fails_bar:no_bars"]
    reasons = []
    for bar in bars:
        name = bar.get("metric") if isinstance(bar, dict) else None
        check = OPS.get(bar.get("op")) if isinstance(bar, dict) else None
        threshold = _number(bar.get("value")) if isinstance(bar, dict) else None
        value = _number(metrics.get(name)) if isinstance(name, str) else None
        if check is None or threshold is None or value is None or not check(value, threshold):
            reasons.append(f"fails_bar:{name}")
    return reasons


def select_config(runs: list[dict], bars: list[dict], workload: str = "?", config: Config | None = None) -> Choice:
    config = config or Config()
    groups: dict[tuple, list[dict]] = {}
    for row in runs:
        groups.setdefault((row.get("model"), row.get("effort")), []).append(row)
    all_cases = {row.get("case") for row in runs}

    passing, rejected = [], {}
    for (model, effort), rows in groups.items():
        metrics = score(rows, config)
        reasons = [] if metrics["cases"] == len(all_cases) else ["incomplete_runs"]
        if model not in PRICES:
            reasons.append("model_unknown")
        reasons += failed_bars(metrics, bars)
        if reasons:
            rejected[f"{model}/{effort}"] = reasons
        else:
            passing.append((metrics["cost_per_case_usd"], metrics["latency_p95_s"], model, effort, metrics))

    if not passing:
        return Choice(workload, None, None, rejected=rejected, reasons=["no_config_meets_bars"])
    cost, latency, model, effort, metrics = min(passing, key=lambda item: (item[0], item[1]))
    return Choice(workload, model, effort, metrics, rejected)
