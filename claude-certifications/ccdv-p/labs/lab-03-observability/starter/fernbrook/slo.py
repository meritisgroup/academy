"""Service level indicators, objectives and a burn-rate alert, computed from traces. Lab 3, step 3."""

from datetime import datetime, timedelta


def started(trace: dict) -> datetime:
    return datetime.fromisoformat(trace["start"])


def grounded_reply_rate(traces: list[dict]) -> float:
    """TODO (step 3): of the replies the agent drafted, the share that went out (not held back as ungrounded)."""
    return 1.0


def p95_latency_s(traces: list[dict]) -> float:
    """TODO (step 3): the 95th percentile of the ticket duration, in seconds (nearest rank)."""
    return 0.0


def cost_per_resolved_ticket(traces: list[dict]) -> float:
    """TODO (step 3): what the agent spent, divided by the tickets it resolved with a reply."""
    return 0.0


def first_alert(
    traces: list[dict],
    objective: float = 0.95,
    threshold: float = 4.0,
    long_window: timedelta = timedelta(hours=24),
    short_window: timedelta = timedelta(hours=6),
    min_drafts: int = 20,
) -> datetime | None:
    """TODO (step 3): the first hour at which the grounded-reply SLO burns its error budget at `threshold`
    times the sustainable rate over both windows, or None if the alert never fires."""
    return None
