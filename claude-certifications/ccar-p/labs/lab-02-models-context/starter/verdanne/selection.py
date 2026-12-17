"""The cheapest model and effort that meets every bar, from recorded runs (`data/tier-effort-runs.jsonl`).

Hamid's first invoice: intake and triage both run on Opus 5.5 at high effort "to be safe". Yuki recorded 40 eval
cases on 3 models at 3 effort levels; Rafael and Yuki agreed the bars before the run (`data/quality-bars.json`).
Choose from the measurements, not from the tier's reputation.
"""

from dataclasses import dataclass, field

from .config import Config, cost_usd  # noqa: F401  (cost_usd prices a run's tokens)


@dataclass
class Choice:
    workload: str
    model: str | None
    effort: str | None
    metrics: dict = field(default_factory=dict)
    rejected: dict[str, list[str]] = field(default_factory=dict)  # "model/effort" -> reasons
    reasons: list[str] = field(default_factory=list)


def select_config(runs: list[dict], bars: list[dict], workload: str = "?", config: Config | None = None) -> Choice:
    """Group the runs by (model, effort), compute the metrics the bars name (field_accuracy, serious_misses,
    false_alarm_rate, triage_accuracy, latency_p95_s, cost_per_case_usd), reject every config that fails a bar
    (with the bar's name), and return the cheapest of the rest; a cost tie goes to the lower latency.
    A model with no price in `config.PRICES` is rejected with `model_unknown`, never priced at zero."""
    raise NotImplementedError("TODO lab 2 step 1: the cheapest config that meets every bar")
