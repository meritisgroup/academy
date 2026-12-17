"""When a person takes the case: Ravi's rule, added after a complaint.

"If the tenant is upset, hand over": a message mostly in capitals, with "!!!", or longer than 600 characters goes
to the desk. Nothing else does. The desk receives no handoff.
"""

import json
from dataclasses import asdict, dataclass

REASONS = ("requested_human", "policy_gap", "no_progress", "unreadable", "none")


@dataclass(frozen=True)
class Decision:
    escalate: bool
    reason: str  # TODO step 4: one of REASONS
    detail: str = ""


@dataclass
class Handoff:
    case_id: str
    tenant_id: str
    references: list[str]
    reason: str
    issue: str
    steps_taken: list[str]
    root_cause: str | None
    facts: dict
    last_message: str
    recommendation: str
    escalated_at_turn: int = 0

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def asks_for_human(text) -> bool:
    """True when the tenant explicitly asks for a person. Not a mood detector: anger alone is False."""
    raise NotImplementedError("TODO step 4: every phrasing in data/human-request-phrasings.json, plus 'I want a human', 'transfer me to a manager'; a negation cancels only its own clause: 'I don't want a person, just fix it' is no, 'no need to apologise, put me through to a manager' is yes")


def should_escalate(conversation, policy: dict, no_progress_turns: int = 4) -> Decision:
    """Ravi's rule. TODO step 4: requested_human, policy_gap, no_progress, unreadable; never on tone."""
    try:
        text = conversation["turns"][-1]["text"]
    except (KeyError, TypeError, IndexError):
        raise NotImplementedError("TODO step 4: a conversation that cannot be read goes to a person: a turn n that is not an int, a role that is not user/assistant, user text that is not a string, an event without an int after_turn") from None
    letters = [ch for ch in text if ch.isalpha()]
    shouting = len(letters) > 10 and sum(ch.isupper() for ch in letters) / len(letters) > 0.6
    if shouting or "!!!" in text or len(text) > 600:
        return Decision(True, "upset", "the tenant sounds upset")
    return Decision(False, "none")


def handoff(conversation: dict, decision: Decision, facts=None) -> Handoff:
    """What the desk receives: the case in fields, never the transcript."""
    raise NotImplementedError("TODO step 5: ids, issue, steps taken, root cause, facts, last message, recommendation")
