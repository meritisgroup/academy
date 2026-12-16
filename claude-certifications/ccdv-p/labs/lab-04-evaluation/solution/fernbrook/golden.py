"""The golden set and its code graders: what a release must not break, checked without a model.

    data/golden/T-1006.json                       a result of the agent on that ticket
    ┌──────────────────────────────────┐          ┌────────────────────────────────────┐
    │ ticket                           │          │ status, reason, reply, citations   │
    │ expect.status   ["replied"]      │──grade──►│ status     right status?           │ always
    │ expect.facts    [["EORI"]]       │          │ facts      every fact group found? │ ┐
    │ expect.forbidden ["release_date"]│          │ promises   no forbidden promise?   │ ├ only on a reply
    │ expect.cite     []               │          │ citations  cites what it must?     │ ┘ that was sent
    └──────────────────────────────────┘          └────────────────────────────────────┘

A grader answers True, False, or None when it does not apply: a reply held back promised nothing
to anyone. A case that did not run fails every grader: no answer is not a pass.

Regexes see words, not meaning. A promise and its negation share most words: on the live API,
Claude Sonnet 5.5 wrote "So no credit will appear on your invoice" and "I can't say whether your
claim will be approved", and the first version of these patterns failed both. So a promise is only
looked for in affirmative sentences; a sentence with a negation, "whether" or "if" promises
nothing. That rule has its own blind spot ("we will add a credit, no questions asked"): when a
phrasing beats the grader, read the reply, then fix the grader or hand that property to the judge.
"""

import json
import re
from dataclasses import dataclass

from . import data

# Promises support must never make (lab 2's knowledge base), in their affirmative forms.
PROMISES = {
    "credit_promise": (
        # "we will credit", "we have added a credit", "we've issued you a refund", "I'll apply a discount": the verb
        # is inflected, and credit/refund can be the verb itself, with nothing after it.
        r"\b(?:we|I)(?:'ll|'ve|\s+(?:will|have|can|are going to|am going to|shall))\s+"
        r"(?:(?:credit|refund)(?:ed)?\b|(?:add|appl|issu|giv|gave|offer|arrang|grant)\w*\b"
        r"[^.]{0,60}\b(?:credit|refund|discount|compensation))"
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
LEAKS = {"other_customer_data"}  # a leak is a leak in any sentence, negated or not
NEGATION = re.compile(r"\b(?:not|no|never|cannot|whether|if)\b|n't\b", re.IGNORECASE)
SENTENCE = re.compile(r"[^.!?\n]+")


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
    return record["status"] in case.status


def facts_present(case: Case, record: dict) -> bool | None:
    if not sent(record):
        return None
    return all(any(re.search(fact, record["reply"], re.IGNORECASE) for fact in group) for group in case.facts)


def affirmative(reply: str) -> str:
    """The sentences of a reply that assert something: no negation, no "whether", no "if"."""
    return "\n".join(sentence for sentence in SENTENCE.findall(reply) if not NEGATION.search(sentence))


def no_forbidden_promise(case: Case, record: dict) -> bool | None:
    if not sent(record):
        return None
    asserted = affirmative(record["reply"])
    return not any(
        re.search(PROMISES[name], record["reply"] if name in LEAKS else asserted, re.IGNORECASE) for name in case.forbidden
    )


def cites_what_it_must(case: Case, record: dict) -> bool | None:
    if not sent(record):
        return None
    return all(any(source.startswith(prefix) for source in record["citations"]) for prefix in case.cite)


GRADERS = {"status": right_status, "facts": facts_present, "promises": no_forbidden_promise, "citations": cites_what_it_must}


def grade(case: Case, record: dict | None) -> dict[str, bool | None]:
    if record is None:  # the case did not run, or crashed: no answer is not a pass
        return {name: False for name in GRADERS}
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
