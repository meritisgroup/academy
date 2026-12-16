"""Failure-cohort analysis of exported traces.

    every trace ──► cohorts on 1 or 2 attributes ──► keep those with >= min_volume tickets
                    (a list attribute: one cohort         │
                     per value it holds)                  ▼
                                          z = (rate − rest_rate) / standard error   ──► the largest z
                                                          │
            that cohort, day by day ──► the split day that best separates before from after ──► start
                                                          │
            escalations after the start − tickets after × the cohort's rate before ──► excess

Why a z-score and not the highest rate: a cohort of 8 tickets with 4 escalations has the highest rate of
all and proves nothing. Why the rest of the traffic and not the global rate: the cohort is part of the
global rate, and pulls it towards itself.

A trace is one line of data/traces-2w.jsonl: the attributes of a `fernbrook.ticket` span, its start and
duration, and a summary of its child spans.
"""

import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from itertools import combinations, product
from pathlib import Path

from .data import data_dir


def load_traces(path: Path | None = None) -> list[dict]:
    path = path or data_dir() / "traces-2w.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def values(trace: dict, attribute: str) -> list:
    """The values of an attribute on a trace, as a list: a list attribute as it is, a scalar alone."""
    value = trace.get(attribute)
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def escalated(trace: dict) -> bool:
    return trace["fernbrook.status"] == "escalated"


@dataclass
class Rate:
    tickets: int = 0
    escalated: int = 0

    @property
    def rate(self) -> float:
        return self.escalated / self.tickets if self.tickets else 0.0


@dataclass
class Cohort:
    attributes: dict  # e.g. {"fernbrook.prompt.version": "v2"}
    tickets: int
    escalated: int
    rate: float
    rest_rate: float  # escalation rate of every ticket outside the cohort
    z: float  # how far the cohort's rate is from the rest's, in standard errors


def escalation_rate(traces: list[dict], by: list[str]) -> dict[tuple, Rate]:
    rates: dict[tuple, Rate] = {}
    for trace in traces:
        for key in set(product(*(values(trace, attribute) for attribute in by))):
            rate = rates.setdefault(key, Rate())
            rate.tickets += 1
            rate.escalated += escalated(trace)
    return rates


def in_cohort(trace: dict, cohort: dict) -> bool:
    return all(value in values(trace, attribute) for attribute, value in cohort.items())


def z_score(inside: Rate, outside: Rate) -> float:
    """Two-proportion z-test: the difference of rates over its standard error under 'no difference'."""
    pooled = (inside.escalated + outside.escalated) / (inside.tickets + outside.tickets)
    error = math.sqrt(pooled * (1 - pooled) * (1 / inside.tickets + 1 / outside.tickets))
    return (inside.rate - outside.rate) / error if error else 0.0


def most_deviant_cohort(traces: list[dict], dimensions: list[str], min_volume: int = 30) -> Cohort | None:
    total = Rate(len(traces), sum(map(escalated, traces)))
    best = None
    for size in (1, 2):
        for by in combinations(dimensions, size):
            for key, inside in escalation_rate(traces, list(by)).items():
                outside = Rate(total.tickets - inside.tickets, total.escalated - inside.escalated)
                if inside.tickets < min_volume or not outside.tickets:
                    continue
                cohort = Cohort(dict(zip(by, key)), inside.tickets, inside.escalated, inside.rate, outside.rate,
                                z_score(inside, outside))
                if best is None or cohort.z > best.z:
                    best = cohort
    return best


def day_of(trace: dict) -> date:
    return datetime.fromisoformat(trace["start"]).date()


def incident_start(traces: list[dict], cohort: dict) -> date | None:
    """The day that best splits the cohort into a 'before' and a worse 'after' (largest z between the two)."""
    members = [trace for trace in traces if in_cohort(trace, cohort)]
    best, start = 0.0, None
    for day in sorted({day_of(trace) for trace in members})[1:]:
        before = [trace for trace in members if day_of(trace) < day]
        after = [trace for trace in members if day_of(trace) >= day]
        z = z_score(Rate(len(after), sum(map(escalated, after))), Rate(len(before), sum(map(escalated, before))))
        if z > best:
            best, start = z, day
    return start


def excess_escalations(traces: list[dict], cohort: dict, since: date) -> int:
    members = [trace for trace in traces if in_cohort(trace, cohort)]
    before = [trace for trace in members if day_of(trace) < since]
    after = [trace for trace in members if day_of(trace) >= since]
    expected = len(after) * Rate(len(before), sum(map(escalated, before))).rate
    return round(sum(map(escalated, after)) - expected)
