"""Failure-cohort analysis of exported traces. Lab 3, step 2.

A trace is one line of data/traces-2w.jsonl: the attributes of a `fernbrook.ticket` span, its start and
duration, and a summary of its child spans. An attribute may hold a list (`fernbrook.kb.articles`): a ticket
then belongs to the cohort of each value.
"""

import json
from dataclasses import dataclass
from datetime import date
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
    """TODO (step 2): tickets and escalations per combination of values of the `by` attributes.

    Keys are tuples of values in the order of `by`; a ticket counts once in every combination it belongs to.
    """
    return {}


def most_deviant_cohort(traces: list[dict], dimensions: list[str], min_volume: int = 30) -> Cohort | None:
    """TODO (step 2): among cohorts on one or two of the `dimensions` with at least `min_volume` tickets,
    the one whose escalation rate is furthest above the rest of the traffic."""
    return None


def incident_start(traces: list[dict], cohort: dict) -> date | None:
    """TODO (step 2): the day from which the cohort's escalation rate changed."""
    return None


def excess_escalations(traces: list[dict], cohort: dict, since: date) -> int:
    """TODO (step 2): escalations in the cohort since `since`, minus what its rate before `since` predicts."""
    return 0
