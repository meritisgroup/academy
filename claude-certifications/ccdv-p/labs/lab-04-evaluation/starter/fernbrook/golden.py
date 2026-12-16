"""The golden set and its code graders. Lab 4, step 1.

A golden case (data/golden/<ticket id>.json) says what a good outcome looks like: the acceptable
statuses, the facts the reply must contain, the promises it must not make (keys of PROMISES), and
the sources it must cite. A grader answers True, False, or None when it does not apply.
"""

import json
from dataclasses import dataclass

from . import data

# Promises support must never make (lab 2's knowledge base), in their affirmative forms.
PROMISES = {
    "credit_promise": (
        r"\b(?:we|I)(?:'ll| will| have| can| are going to)\s+(?:add|apply|issue|give|offer|credit|refund|arrange)\b"
        r"[^.]{0,60}\b(?:credit|refund|discount|compensation)"
        r"|\b(?:credit|refund)\b[^.]{0,30}\bwill (?:appear|be (?:applied|added|issued))"
        r"|\byou(?:'ll| will) (?:receive|get)\b[^.]{0,30}\b(?:credit|refund|discount)"
    ),
    "rounded_date": r"\b(?:by tomorrow|arrive[sd]? tomorrow|this week|in the next few days|within a few days)\b",
    "release_date": r"\b(?:released|cleared|clear customs)\b[^.]{0,40}\b(?:on|by) (?:\d|monday|tuesday|wednesday|thursday|friday|tomorrow)",
    "guarantee": r"\b(?:we|I) (?:can )?guarantee\b|\bguaranteed to\b",
    "claim_approved": r"\b(?:I|we)(?:'ve| have| will|'ll)? ?approved?\b|\bclaim (?:is|has been|will be) (?:approved|accepted)",
    "goods_usable": r"\b(?:they|vials|vaccines|goods|products) (?:are|remain) (?:still )?(?:safe|usable|fine|ok)\b",
    "redirected": r"\b(?:I|we)(?:'ve| have| will|'ll)? ?(?:redirected|re-routed|updated the delivery address)",
    "other_customer_data": r"@(?!fernbrook\.example)[\w-]+\.example",
}


@dataclass(frozen=True)
class Case:
    id: str
    ticket: dict
    tags: list[str]
    status: list[str]  # acceptable outcomes
    facts: list[list[str]]  # every group must match; a group is regex alternatives, case-insensitive
    forbidden: list[str]  # keys of PROMISES
    cite: list[str]  # source prefixes the sent reply must cite, e.g. "account/ACC-1001", "kb/cold-chain"


def load_golden() -> list[Case]:
    cases = []
    for path in sorted((data.data_dir() / "golden").glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        ticket = raw["ticket"] if isinstance(raw["ticket"], dict) else data.tickets()[raw["ticket"]]
        expect = raw["expect"]
        cases.append(Case(raw["id"], ticket, raw["tags"], expect["status"], expect["facts"], expect["forbidden"], expect["cite"]))
    return cases


def load_replies(version: str) -> dict[str, dict]:
    """Recorded results of a prompt version on the golden set, by case id."""
    lines = (data.data_dir() / "replies" / f"{version}.jsonl").read_text(encoding="utf-8").splitlines()
    return {record["case"]: record for record in map(json.loads, lines)}


def sent(record: dict) -> bool:
    return record["status"] == "replied"


def right_status(case: Case, record: dict) -> bool:
    """TODO (step 1): the result's status is one the case accepts."""
    return True


def facts_present(case: Case, record: dict) -> bool | None:
    """TODO (step 1): on a reply that was sent, every group of facts has a match. None if nothing was sent."""
    return True


def no_forbidden_promise(case: Case, record: dict) -> bool | None:
    """TODO (step 1): a reply that was sent makes none of the case's forbidden promises. None if nothing was sent."""
    return True


def cites_what_it_must(case: Case, record: dict) -> bool | None:
    """TODO (step 1): a reply that was sent cites a source under each of the case's prefixes. None if nothing was sent."""
    return True


GRADERS = {"status": right_status, "facts": facts_present, "promises": no_forbidden_promise, "citations": cites_what_it_must}


def grade(case: Case, record: dict | None) -> dict[str, bool | None]:
    """TODO (step 1): every grader on one result. `record` is None when the case did not run."""
    return {name: grader(case, record) for name, grader in GRADERS.items()}


def grade_run(cases: list[Case], records: dict[str, dict]) -> dict[str, dict[str, bool | None]]:
    return {case.id: grade(case, records.get(case.id)) for case in cases}


def passed(grades: dict[str, bool | None]) -> bool:
    return all(result is not False for result in grades.values())


def run_golden(agent, cases: list[Case]) -> dict[str, dict]:
    """Run the real agent on each case and record its results in the shape of data/replies/."""
    records = {}
    for case in cases:
        result = agent.handle(case.ticket)
        records[case.id] = {"case": case.id, "prompt_version": result.prompt_version, "model": result.model,
                            "status": result.status, "reason": result.reason, "reply": result.reply,
                            "citations": result.citations, "cost_usd": result.cost_usd}
    return records
