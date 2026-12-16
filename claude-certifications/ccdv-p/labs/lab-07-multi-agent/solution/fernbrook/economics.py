"""What a ticket costs, per resolved ticket, and what a month will cost.

    measure                 formula                                          answers
    ----------------------  -----------------------------------------------  ---------------------------------
    spend per ticket        all spend / tickets handled                      what each ticket adds to the bill
    spend per resolved      all spend / tickets resolved                     what finance asked: escalated and
                                                                             cascaded tickets, triage calls and
                                                                             retries are paid by the resolved ones
    monthly forecast        tickets a day x days x spend per ticket          the bill, before it arrives
                            + nightly jobs x days

"Resolved" is the stricter word: a reply that went out and passed the golden graders (lab 4), not a reply
that went out. A cheaper configuration that resolves fewer tickets can cost more per resolved ticket.

    python -m fernbrook.economics           the forecast from lab 3's two weeks of traces (offline)
    python -m fernbrook.economics --live    five configurations on six golden tickets (about $0.21)
    python -m fernbrook.economics --live one routed    only the configurations whose name starts so
"""

import sys
from dataclasses import dataclass
from statistics import mean

from .config import Config

TICKETS_PER_DAY = 4000


@dataclass(frozen=True)
class Spend:
    tickets: int
    resolved: int
    total_usd: float

    @property
    def per_ticket(self) -> float:
        return self.total_usd / self.tickets if self.tickets else 0.0

    @property
    def per_resolved(self) -> float:
        return self.total_usd / self.resolved if self.resolved else float("inf")  # spend that resolved nothing


def spend(costs: list[float], resolved: int) -> Spend:
    return Spend(len(costs), resolved, sum(costs))


def forecast(per_ticket_usd: float, tickets_per_day: int = TICKETS_PER_DAY, days: int = 30,
             nightly_usd: float = 0.0) -> float:
    """Monthly spend, from the spend per ticket handled (not per resolved: every ticket is billed)."""
    return per_ticket_usd * tickets_per_day * days + nightly_usd * days


def from_traces() -> Spend:
    from .analysis import load_traces

    traces = load_traces()
    return spend([trace["fernbrook.cost_usd"] for trace in traces], sum(trace["fernbrook.status"] == "replied" for trace in traces))


SAMPLE = ["T-1003", "T-1010", "T-1013", "T-1020", "T-1002", "T-1009"]  # four simple tickets, two complex ones
CONFIGURATIONS = {  # one lever at a time; Sonnet 5.5 already runs at effort low, its lowest level
    "before: no cache, no prefetch": dict(cache_ttl=None, prefetch=False),
    "cache": dict(prefetch=False),
    "cache + prefetch": dict(),
    "one cheaper model: Haiku 5.5 low": dict(primary_model="claude-haiku-5-5"),
    "routed: triage, then Haiku or Sonnet": dict(route_by_complexity=True),
}


def compare_live(only: list[str]) -> None:
    from .agent import SupportAgent
    from .golden import grade, load_golden, passed

    cases = [case for case in load_golden() if case.id in SAMPLE]
    for name, overrides in CONFIGURATIONS.items():
        if only and not any(name.startswith(prefix) for prefix in only):
            continue
        agent = SupportAgent(config=Config(rollout_percent=100, rollout_file=None, **overrides))
        results = [agent.handle(case.ticket) for case in cases]
        records = [{"status": r.status, "reply": r.reply, "citations": r.citations} for r in results]
        grades = [grade(case, record) for case, record in zip(cases, records)]
        resolved = sum(map(passed, grades))
        total = spend([r.cost_usd for r in results], resolved)
        replied = [r for r in results if r.status == "replied"]
        print(f"=== {name}: {total.resolved}/{total.tickets} resolved, ${total.per_ticket:.4f} per ticket, "
              f"${total.per_resolved:.4f} per resolved, forecast ${forecast(total.per_ticket):,.0f}/month")
        print(f"    calls {sum(r.llm_calls for r in results)}, cache read {sum(r.cache_read_input_tokens for r in results)}"
              f" / written {sum(r.cache_creation_input_tokens for r in results)} / uncached {sum(r.input_tokens for r in results)}"
              f" tokens; first reply word {mean(r.first_text_s for r in replied):.1f} s, ticket {mean(r.latency_s for r in replied):.1f} s")
        for case, result, graded in zip(cases, results, grades):
            failed = [grader for grader, ok in graded.items() if ok is False]
            print(f"    {case.id} {result.route or '-':7} {result.status}:{result.reason or 'ok'} {result.model} "
                  f"{'cascaded ' if result.cascaded else ''}${result.cost_usd:.4f} "
                  f"first word {result.first_text_s:.1f} s / {result.latency_s:.1f} s {'FAILED ' + ','.join(failed) if failed else ''}")


def main(argv: list[str]) -> None:
    if "--live" in argv:
        compare_live([arg for arg in argv if arg != "--live"])  # optional: configuration name prefixes
        return
    measured = from_traces()
    print(f"lab 3's traces: {measured.tickets} tickets, {measured.resolved} replied, ${measured.total_usd:.2f}")
    print(f"${measured.per_ticket:.4f} per ticket, ${measured.per_resolved:.4f} per replied ticket")
    print(f"forecast at {TICKETS_PER_DAY} tickets a day: ${forecast(measured.per_ticket):,.0f} a month")


if __name__ == "__main__":
    main(sys.argv[1:])
