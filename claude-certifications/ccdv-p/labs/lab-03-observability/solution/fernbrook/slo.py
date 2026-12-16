"""Service level indicators, objectives and a burn-rate alert, computed from traces.

    SLI                          good event / measure                          objective
    ---------------------------  --------------------------------------------  ---------
    grounded-reply rate          drafted replies that went out (not held back)    >= 95 %
    p95 ticket latency           duration of the ticket span, nearest rank        <= 15 s
    cost per resolved ticket     all spend / tickets resolved with a reply        <= $0.02

Burn rate = observed bad share / error budget (1 − objective). At 1, the budget lasts exactly the SLO
period; at 4, a quarter of it (a 14-day budget gone in 3.5 days). The alert fires when both windows burn
at `threshold` or more:

    long window (24 h)   enough events to mean something; ignores a bad hour
    short window (6 h)   still burning now; the alert stops soon after the fix

An escalated ticket still costs money: it counts in the numerator of the cost, not in the denominator.
"""

import math
from datetime import datetime, timedelta


def started(trace: dict) -> datetime:
    return datetime.fromisoformat(trace["start"])


def drafted(trace: dict) -> bool:
    """The agent wrote a final reply: sent, or held back by the grounding gate."""
    return trace["fernbrook.status"] == "replied" or trace["fernbrook.reason"] == "ungrounded"


def grounded_reply_rate(traces: list[dict]) -> float:
    drafts = [trace for trace in traces if drafted(trace)]
    return sum(trace["fernbrook.status"] == "replied" for trace in drafts) / len(drafts) if drafts else 1.0


def p95_latency_s(traces: list[dict]) -> float:
    durations = sorted(trace["duration_ms"] for trace in traces)
    return durations[math.ceil(0.95 * len(durations)) - 1] / 1000 if durations else 0.0


def cost_per_resolved_ticket(traces: list[dict]) -> float:
    resolved = sum(trace["fernbrook.status"] == "replied" for trace in traces)
    return sum(trace["fernbrook.cost_usd"] for trace in traces) / resolved if resolved else 0.0


SLOS = {  # name: (indicator, objective, True if higher is better)
    "grounded_reply_rate": (grounded_reply_rate, 0.95, True),
    "p95_latency_s": (p95_latency_s, 15.0, False),
    "cost_per_resolved_ticket": (cost_per_resolved_ticket, 0.02, False),
}


def report(traces: list[dict]) -> dict[str, tuple[float, bool]]:
    """Each SLI with whether it meets its objective."""
    results = {}
    for name, (indicator, objective, higher_is_better) in SLOS.items():
        value = indicator(traces)
        results[name] = (value, value >= objective if higher_is_better else value <= objective)
    return results


def burn_rate(traces: list[dict], objective: float) -> float:
    return (1 - grounded_reply_rate(traces)) / (1 - objective)


def first_alert(
    traces: list[dict],
    objective: float = 0.95,
    threshold: float = 4.0,
    long_window: timedelta = timedelta(hours=24),
    short_window: timedelta = timedelta(hours=6),
    min_drafts: int = 20,
) -> datetime | None:
    if not traces:
        return None
    ordered = sorted(traces, key=started)
    now = started(ordered[0]).replace(minute=0, second=0) + timedelta(hours=1)
    while now <= started(ordered[-1]) + timedelta(hours=1):
        long = [trace for trace in ordered if now - long_window < started(trace) <= now and drafted(trace)]
        short = [trace for trace in long if now - short_window < started(trace)]
        if (len(long) >= min_drafts and short
                and burn_rate(long, objective) >= threshold and burn_rate(short, objective) >= threshold):
            return now
        now += timedelta(hours=1)
    return None
