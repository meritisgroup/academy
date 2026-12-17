"""When a person takes the case, decided on explicit criteria in code, and what that person receives.

    should_escalate() reason   when                                                         who decided it
    -------------------------  -----------------------------------------------------------  ------------------------
    requested_human            a tenant message since the last handoff asks for a person,   the tenant: honoured at
                               in any wording the desk has seen (asks_for_human)            once, no questions first
    policy_gap                 the latest message's request type is not in the policy's     Kestrel's policy table
                               covered list (hotel costs, a competitor's price...)
    no_progress                no_progress_turns tenant messages in a row with nothing      the case's own record
                               recorded by Kestrel's systems
    unreadable                 the conversation cannot be read (fail closed)                the code
    none                       anything else: anger, capitals, length and exclamation       -
                               marks alone are not criteria

    asks_for_human(text): the message is normalised first (NFKD, format characters such as a zero-width space
    removed, accents folded, case folded, punctuation as spaces), split into clauses (at . ! ? ; , and at "but",
    "just", "and", "so", "then"), and each clause is matched against the patterns below. A match counts unless a
    negation ("no need", "don't need", "never asked", "don't want"...) stands within the four words before it, in
    its own clause: "no need for a person to call me" does not count, but "no need to apologise, just let me
    speak to a person" does, and so does "I don't need a bot, I need a person".

    handoff(): what Tomás's desk receives instead of the transcript: ids, the issue, the steps Kestrel's systems
    recorded, the root cause if known, the case facts, the tenant's last message and a recommendation. JSON, money
    as strings ("240.00"), never a float.
"""

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field

from .context import CaseFacts, case_facts, facts_dict

REASONS = ("requested_human", "policy_gap", "no_progress", "unreadable", "none")

# Patterns on normalised text: lower case, no accents, no punctuation, single spaces.
_WHO = r"(?:a |an |the |some |any |your )?(?:real |actual |live |senior )?(?:person|human(?: being)?|someone|somebody|anyone|anybody|agent|adviser|advisor|manager|supervisor|member of staff|staff|people)"
# "I need someone to fix the boiler" asks for a repair, not a person: want/need/like name a person-word only
_ROLE = r"(?:a |an |the |your |my )?(?:real |actual |live |senior )?(?:person|human(?: being)?|agent|adviser|advisor|manager|supervisor|member of staff|team leader)"
HUMAN_PATTERNS = [
    rf"\b(?:speak|talk|chat)(?: (?:to|with))? {_WHO}\b",
    r"\b(?:for|to|with|want|need|get|me) (?:a |an )?(?:real|actual|live) (?:person|human)\b",
    r"^(?:a |an )?(?:real |actual )?(?:person|human|agent)(?: (?:please|pls|now))*$",
    r"^(?:stop )?(?:real|actual) (?:person|human)(?: (?:please|pls|now))*$",
    r"\b(?:human|agent|person) (?:please|pls)\b",
    r"\bis there (?:a |an |any )?(?:real |actual )?(?:person|human|one|someone|somebody|anyone|anybody)\b",
    rf"\b(?:want|need|like|wish|require|prefer) (?:to (?:speak|talk|chat)(?: (?:to|with))? {_WHO}|{_ROLE})\b",
    rf"\b(?:can|could|may|might) (?:i|we) (?:please )?(?:(?:have|get) {_ROLE}|(?:speak to|talk to) {_WHO})\b",
    rf"\b(?:get|give|put|connect|transfer|pass|send|take|bring) (?:me|us)(?: (?:through|over|across|on))?(?: (?:to|with|onto))? (?:{_ROLE}|{_WHO})\b",
    r"\bescalate (?:this|it|my case|the case|my complaint)\b",
    r"^(?:please |can you |could you |would you )*(?:call|ring|phone) me\b",
    r"\bhabl\w* con (?:una persona|alguien|un agente|un humano)\b",
    r"\b(?:someone|somebody|a person|a human|an agent) (?:to )?(?:call|ring|phone) me\b",
    r"\b(?:put|get) me (?:through )?(?:to )?(?:a |an |the )?(?:manager|human|person|someone|agent)\b",
    r"\brozm[ao]w\w* z (?:czlowiekiem|konsultantem|kims|osoba)\b",  # Polish: rozmawiać / rozmowę z człowiekiem
    r"\bsiarad (?:a|ag|gyda|efo) (?:pherson|person|rhywun|dyn)\b",  # Welsh: siarad â pherson
    r"\bagente por favor\b",
    r"^(?:un |una )?(?:agente|persona|humano)$",  # "un agente, por favor": the comma makes two clauses
]
NEGATION = re.compile(r"\b(?:no need|don t need|dont need|do not need|no longer need|not necessary|no hace falta|nie trzeba|"
                      r"never asked|never wanted|didn t ask|did not ask|don t want|dont want|do not want|not asking)\b")
NEGATION_REACH = 4  # words before a match in which a negation cancels it
CLAUSE_BREAK = re.compile(r"[.!?;,\n]+|\b(?:but|just|and|so|then)\b")
_COMPILED = [re.compile(pattern) for pattern in HUMAN_PATTERNS]
_FOLD = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "đ": "d"})  # letters NFKD does not decompose


@dataclass(frozen=True)
class Decision:
    escalate: bool
    reason: str  # one of REASONS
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


def _clauses(text: str) -> list[str]:
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    folded = unicodedata.normalize("NFKD", text.translate(_FOLD))  # NFKD: fullwidth letters become ASCII too
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch)).casefold()
    return [s for s in (re.sub(r"[\W_]+", " ", part).strip() for part in CLAUSE_BREAK.split(folded)) if s]


def asks_for_human(text) -> bool:
    """True when the tenant explicitly asks for a person. Not a mood detector: anger alone is False."""
    if not isinstance(text, str):
        return False
    for clause in _clauses(text):
        for pattern in _COMPILED:
            for match in pattern.finditer(clause):
                # the words before the match, and its own first two ("don't want" | "to speak"): a negation may end in the verb
                before = " ".join(clause[:match.start()].split()[-NEGATION_REACH:] + match.group(0).split()[:2])
                if not NEGATION.search(before):
                    return True
    return False


def _user_turns(conversation: dict) -> list[dict]:
    return [turn for turn in conversation["turns"] if turn.get("role") == "user"]


def should_escalate(conversation, policy: dict, no_progress_turns: int = 4) -> Decision:
    """Escalate on explicit criteria only: a request for a person, a policy gap, no progress. Never on tone."""
    try:
        turns, events = conversation["turns"], conversation.get("events", [])
        if not isinstance(turns, list) or not isinstance(events, list) or not turns:
            raise TypeError
        for turn in turns:  # every turn is read once, strictly: a turn we cannot read must not be skipped in silence
            if type(turn["n"]) is not int or turn["role"] not in ("user", "assistant") \
                    or (turn["role"] == "user" and not isinstance(turn["text"], str)):
                raise TypeError
        for event in events:
            if type(event["after_turn"]) is not int or not isinstance(event.get("type"), str):
                raise TypeError
        handed_off = max((e["after_turn"] for e in events if e.get("type") == "escalated"), default=0)
        last_event = max((e["after_turn"] for e in events), default=0)
        user_turns = _user_turns(conversation)
        texts = [(turn["n"], turn["text"]) for turn in user_turns]
    except (KeyError, TypeError, AttributeError):
        return Decision(True, "unreadable", "the conversation could not be read: a person takes it")
    if not user_turns:
        return Decision(False, "none")

    for n, text in texts:
        if n > handed_off and asks_for_human(text):
            return Decision(True, "requested_human", f"message {n} asks for a person")

    request_type = user_turns[-1].get("request_type")
    if request_type is not None:
        covered = {str(kind).strip().casefold() for kind in policy.get("covered", [])}
        if not isinstance(request_type, str) or request_type.strip().casefold() not in covered:
            return Decision(True, "policy_gap", f"no policy covers {request_type!r}")

    since = [n for n, _ in texts if n > last_event]
    if len(since) >= no_progress_turns:
        return Decision(True, "no_progress", f"{len(since)} tenant messages since anything was recorded")
    return Decision(False, "none")


RECOMMENDATION = {
    "requested_human": "Call the tenant back today: they asked for a person.",
    "policy_gap": "Decide on the request: no policy lets the assistant answer it.",
    "no_progress": "Review the case: the tenant has written several times and nothing was recorded.",
    "unreadable": "Read the case in the maintenance system: the assistant could not.",
}


def handoff(conversation: dict, decision: Decision, facts: CaseFacts | None = None) -> Handoff:
    """What the desk receives: the case in fields, never the transcript."""
    if not decision.escalate or decision.reason not in RECOMMENDATION:
        raise ValueError(f"no handoff for {decision.reason!r}")
    facts = facts or case_facts(conversation)
    events = conversation.get("events", [])
    user_turns = _user_turns(conversation)
    issue = "; ".join(e["what"] for e in events if e.get("type") == "repair_referenced") or "not recorded"
    request_type = user_turns[-1].get("request_type") if user_turns else None
    if request_type:
        issue += f" (latest request: {request_type})"
    steps = [_step(event) for event in events if _step(event)]
    root = next((e["text"] for e in reversed(events) if e.get("type") == "root_cause"), None)
    last = user_turns[-1]["text"] if user_turns else ""
    return Handoff(
        case_id=conversation.get("case_id", ""), tenant_id=facts.tenant_id, references=list(facts.references),
        reason=decision.reason, issue=issue, steps_taken=steps, root_cause=root, facts=facts_dict(facts),
        last_message=last[:500], recommendation=RECOMMENDATION[decision.reason],
        escalated_at_turn=user_turns[-1]["n"] if user_turns else 0,
    )


def _step(event: dict) -> str:
    kind = event.get("type")
    if kind == "appointment_booked":
        return f"{event['reference']} {event['what']} booked for {event['date']} {event['window']}"
    if kind == "appointment_moved":
        return f"{event['reference']} {event['what']} moved to {event['date']} {event['window']}"
    if kind == "amount_agreed":
        return f"{event['what']}: GBP {event['amount_gbp']} agreed by {event['agreed_by']} on {event['date']}"
    if kind == "claim_noted":
        return f"{event['what']}: claim of GBP {event['amount_gbp']} noted"
    if kind in ("promise", "promise_kept", "access_note", "contractor_notified"):
        return event["text"]
    if kind == "payment_scheduled":
        return f"{event['what']}: payment scheduled for {event['date']}"
    return ""
