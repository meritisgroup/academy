"""Ask one of the board's questions through the coordinator in this folder, and print what came back (live).

    python -m kestrel.research_check Q-01               # Sonnet 5.5 coordinator, Haiku 5.5 subagents
    python -m kestrel.research_check Q-04 --timeout     # the inspections system times out on every call
    python -m kestrel.research_check Q-04 --partial     # it times out after Eastmoor and Stonefield, as on 14 January
    python -m kestrel.research_check Q-02 --haiku       # the coordinator on Haiku 5.5 too (about 6 times cheaper)

    what to look at      Ravi's spike (starter, before you change it)      your coordinator
    -------------------  ------------------------------------------------  ----------------------------------------
    calls for Q-01       6: every subagent, for a count                    3: one subagent, dispatch and narrative
    Q-02 figures         31 % only: the 18 % was merged away               31 % (survey 2025) and 18 % (inspections
                                                                           2024), side by side, each with its date
    Q-04 --timeout       the inspections vanish from the report            failed/timeout in the coverage notes
    Q-04 --partial       the inspections vanish from the report            one follow-up for Millbrook
"""

import sys

import anthropic

from . import data
from .config import Config
from .research import Coordinator, ResearchStore, SourceError


class FlakyStore(ResearchStore):
    """The real sources, except the inspections system, which times out the way it did on 14 January."""

    def __init__(self, mode: str):
        self.mode = mode

    def fetch(self, source_id, scope=()):
        if source_id == "inspections-2024" and (self.mode == "timeout" or (self.mode == "partial" and len(scope) != 1)):
            partial = [r for r in data.research_records(source_id) if r["estate"] != "Millbrook"]
            raise SourceError("timeout", "the inspections system did not answer within 30 s",
                              partial if self.mode == "partial" else [])
        return super().fetch(source_id, scope)


def main(argv: list[str]) -> None:
    questions = {q["id"]: q["question"] for q in data.research_questions()}
    qid = next((arg for arg in argv if arg in questions), "Q-02")
    config = Config()
    if "--haiku" in argv:
        config.model = config.cheap_model
    mode = "timeout" if "--timeout" in argv else "partial" if "--partial" in argv else ""
    report = Coordinator(anthropic.Anthropic(), config, FlakyStore(mode)).research(questions[qid])
    print(f"=== {qid}: {questions[qid]}")
    print(f"{report.calls} calls (coordinator {config.model}), ${report.cost_usd:.4f}, plan {report.plan}")
    for f in report.findings:
        if f.figure:
            print(f"  finding   {f.figure:>8}  {f.metric} {f.estate}  [{f.source_id} {','.join(f.locations[:3])} {f.date}]")
    for c in report.conflicts:
        print(f"  conflict  {c.metric} {c.estate}: " + " vs ".join(f"{v['figure']} [{v['source_id']} {v['date']}]"
                                                                for v in c.values))
    for n in report.coverage_notes:
        print(f"  coverage  {n.subagent}: {n.status} {n.detail}")
    for b in report.follow_ups:
        print(f"  follow-up {b.subagent} for {', '.join(b.scope)}")
    print(f"--- summary\n{report.summary}")


if __name__ == "__main__":
    main(sys.argv[1:])
