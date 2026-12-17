"""What the assistant's context holds in a long case, and where each part comes from.

    part of every request     comes from                            survives compaction because
    ------------------------  ------------------------------------  -----------------------------------------------
    system prompt             the code                              it is resent on every request
    case facts block          Kestrel's systems of record (events), it is in the system prompt, rebuilt from the
                              never from the chat or its summary    events on every request: never summarised
    trimmed repair records    trim(record, TRIM_FIELDS): 8 of 40    the same: rebuilt from the record
                              fields, no phone, no internal note
    compaction block          the API's summary of older turns      it IS the summary: what was said, not the facts
    last keep_last messages   the chat, word for word               they are not summarised

    case_facts() event          becomes
    --------------------------  ---------------------------------------------------------------------------
    tenant_verified             the tenant id (normalised, T-dddd, or a ValueError)
    repair_referenced           a reference (RR- and five digits, or a ValueError)
    claim_noted                 a claim not yet decided: never shown as an agreed amount
    amount_agreed               an agreed amount, Decimal from a string ("240.00"); it settles the claim
    appointment_booked / moved  the appointment for (reference, what): the latest wins, the previous date kept
    promise, payment_scheduled  a promise Kestrel made
    access_note                 a note
    anything else               ignored (it is in the record, not in the facts)

    compact() request: client.beta.messages.create with betas=[COMPACT_BETA] and compaction={"type": "summarize",
    "instructions": ...} on the older messages only. stop_reason "compaction" with a block: the block goes first,
    then the kept messages. Any other stop_reason: no summary, the history is kept as it was.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import anthropic

from .config import Config, cost_usd
from .gate import normalise_tenant_id

COMPACT_BETA = "compact-2026-09-04"  # on-demand compaction; also needed on every request that carries the block
REFERENCE = re.compile(r"RR-[0-9]{5}")
MONEY = re.compile(r"[0-9]+\.[0-9]{2}")
TRIM_FIELDS = ("reference", "trade", "summary", "status", "contractor_name", "appointment", "appointment_window",
               "access_note")  # what the assistant needs to answer a tenant; the other 32 fields are the desk's
SUMMARY_INSTRUCTIONS = (
    "Summarise this repairs conversation for the assistant who will continue it: what the tenant reported and "
    "asked, what was explained, what is still open, and the tenant's tone. Do not copy amounts, dates or "
    "appointment times: the assistant receives them from Kestrel's systems in a case facts block, and a figure in "
    "the summary can be out of date. Do not call tools; respond with the summary text only."
)


@dataclass(frozen=True)
class AgreedAmount:
    what: str
    amount_gbp: Decimal
    agreed_by: str
    date: str


@dataclass(frozen=True)
class Appointment:
    reference: str
    what: str
    date: str
    window: str
    previous_date: str | None = None


@dataclass
class CaseFacts:
    tenant_id: str
    references: list[str] = field(default_factory=list)
    amounts: list[AgreedAmount] = field(default_factory=list)
    claims: dict[str, Decimal] = field(default_factory=dict)  # claimed, not decided yet
    appointments: list[Appointment] = field(default_factory=list)
    promises: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _money(value) -> Decimal:
    if not isinstance(value, str) or not MONEY.fullmatch(value):  # a float can carry 239.99999...: refuse it
        raise ValueError(f"an amount must be a string with pence, such as '240.00': {value!r}")
    return Decimal(value)


def _day(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"a date must be YYYY-MM-DD: {value!r}")
    date.fromisoformat(value)
    return value


def _text(value) -> str:
    """Free text from an event, safe to print inside the facts block: it is data, never markup or a new section."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"an event needs its text: {value!r}")
    return " ".join(value.split()).replace("<", "&lt;").replace(">", "&gt;")


def _field(event: dict, name: str):
    if name not in event:
        raise ValueError(f"a {event.get('type')} event needs {name!r}")
    return event[name]


def _reference(value) -> str:
    if not isinstance(value, str) or not REFERENCE.fullmatch(value.strip().upper()):
        raise ValueError(f"not a repair reference: {value!r}")
    return value.strip().upper()


def case_facts(conversation: dict) -> CaseFacts:
    """The facts the case depends on, from the events Kestrel's systems recorded. Never from the chat's text."""
    tenant = normalise_tenant_id(conversation.get("tenant_id"))
    references: list[str] = []
    amounts: dict[str, AgreedAmount] = {}
    claims: dict[str, Decimal] = {}
    appointments: dict[tuple[str, str], Appointment] = {}
    promises: list[str] = []
    notes: list[str] = []
    for event in conversation.get("events", []):
        kind = event.get("type")
        if kind == "tenant_verified":
            tenant = normalise_tenant_id(event.get("tenant_id"))
        elif kind == "repair_referenced":
            reference = _reference(event.get("reference"))
            if reference not in references:
                references.append(reference)
        elif kind == "claim_noted":
            claims[_text(_field(event, "what"))] = _money(event.get("amount_gbp"))
        elif kind == "amount_agreed":
            what = _text(_field(event, "what"))
            amounts[what] = AgreedAmount(what, _money(event.get("amount_gbp")), _text(_field(event, "agreed_by")),
                                         _day(event.get("date")))
            claims.pop(what, None)  # decided: the claimed figure is history now
        elif kind in ("appointment_booked", "appointment_moved"):
            key = (_reference(event.get("reference")), _text(_field(event, "what")))
            previous = appointments.get(key)
            day = _day(event.get("date"))
            appointments[key] = Appointment(key[0], key[1], day, _text(_field(event, "window")),
                                            previous.date if previous and previous.date != day else None)
        elif kind == "promise":
            promises.append(_text(_field(event, "text")))
        elif kind == "payment_scheduled":
            promises.append(f"{_text(_field(event, 'what'))}: payment scheduled for {_day(event.get('date'))}")
        elif kind == "access_note":
            notes.append(_text(_field(event, "text")))
    if tenant is None:
        raise ValueError("no verified tenant: a case without one has no facts to give")
    return CaseFacts(tenant, references, list(amounts.values()), claims, list(appointments.values()), promises, notes)


def facts_dict(facts: CaseFacts) -> dict:
    """The facts as JSON-ready values: money as strings with pence, never a float."""
    return {
        "tenant_id": facts.tenant_id,
        "references": list(facts.references),
        "agreed_amounts": [{"what": a.what, "amount_gbp": f"{a.amount_gbp:.2f}", "agreed_by": a.agreed_by,
                            "date": a.date} for a in facts.amounts],
        "claims_not_decided": [{"what": what, "amount_gbp": f"{amount:.2f}"} for what, amount in facts.claims.items()],
        "appointments": [{"reference": a.reference, "what": a.what, "date": a.date, "window": a.window,
                          "previous_date": a.previous_date} for a in facts.appointments],
        "promises": list(facts.promises),
        "notes": list(facts.notes),
    }


def _weekday(day: str) -> str:
    return date.fromisoformat(day).strftime("%A")  # the model gets the weekday wrong when it works it out itself


def facts_block(facts: CaseFacts) -> str:
    """The case facts as the model reads them, in every request, outside the summarised history."""
    lines = ['<case_facts source="Kestrel maintenance and claims systems">', f"Tenant: {facts.tenant_id}",
             f"Repairs: {', '.join(facts.references) or 'none'}", "Agreed amounts:"]
    lines += [f"- {a.what}: £{a.amount_gbp:.2f}, agreed by {a.agreed_by} on {a.date}" for a in facts.amounts] or ["- none"]
    if facts.claims:
        lines.append("Claims not decided yet (never quote these as agreed):")
        lines += [f"- {what}: £{amount:.2f} claimed" for what, amount in facts.claims.items()]
    lines.append("Appointments:")
    lines += [f"- {a.reference} {a.what}: {_weekday(a.date)} {a.date}, {a.window}"
              + (f" (moved from {a.previous_date})" if a.previous_date else "") for a in facts.appointments] or ["- none"]
    lines.append("Promises Kestrel made:")
    lines += [f"- {text}" for text in facts.promises] or ["- none"]
    if facts.notes:
        lines.append("Notes:")
        lines += [f"- {text}" for text in facts.notes]
    lines.append("</case_facts>")
    return "\n".join(lines)


def trim(record, fields=TRIM_FIELDS) -> dict:
    """Only the fields the task needs, unchanged; a field the record lacks stays absent, never invented."""
    if not isinstance(record, dict):
        raise ValueError("a record must be a JSON object")
    if isinstance(fields, str) or not all(isinstance(name, str) for name in fields):
        raise ValueError("fields must be a list of field names")
    return {name: record[name] for name in fields if name in record}


@dataclass
class Compaction:
    history: list[dict]
    compacted: bool
    stop_reason: str = ""
    summary: str = ""
    replaced: int = 0  # messages the block replaced
    cost_usd: float = 0.0


def _split(history: list[dict], keep_last: int) -> int:
    """Where the kept messages start: keep_last from the end, moved forward to a tenant message."""
    start = max(len(history) - keep_last, 0)
    while start < len(history) and history[start]["role"] != "user":
        start += 1
    return start


def _usage_cost(model: str, usage) -> float:
    iterations = getattr(usage, "iterations", None) or []
    spent = cost_usd(model, usage.input_tokens or 0, usage.output_tokens or 0)
    return spent + sum(cost_usd(model, it.input_tokens, it.output_tokens) for it in iterations)


def compact(history: list[dict], client: anthropic.Anthropic, config: Config, system) -> Compaction:
    """Summarise the older messages with the API (on-demand compaction); keep the last ones word for word."""
    start = _split(history, config.keep_last)
    if start == 0:
        return Compaction(history, False, "nothing_to_compact")
    older, kept = history[:start], history[start:]
    response = client.beta.messages.create(
        betas=[COMPACT_BETA],
        model=config.cheap_model,
        max_tokens=config.compaction_max_tokens,
        system=system,  # the summariser reads the facts too; they stay out of what the block replaces
        messages=older,
        compaction={"type": "summarize", "instructions": SUMMARY_INSTRUCTIONS},
    )  # no output_config.format, no stop_sequences, no tool_choice any/tool: the API rejects them on a compaction request
    spent = _usage_cost(response.model, response.usage)
    block = next((b for b in response.content if b.type == "compaction"), None)
    if response.stop_reason != "compaction" or block is None or not block.content:
        return Compaction(history, False, response.stop_reason or "", cost_usd=spent)  # no summary: keep it all
    first = {"role": "assistant", "content": [block.model_dump(exclude_none=True)]}  # exactly as returned
    return Compaction([first] + kept, True, response.stop_reason, block.content, len(older), spent)


def system_blocks(prompt: str, facts: CaseFacts, records: list[dict] | None = None) -> list[dict]:
    """The system prompt, then the facts and the trimmed records: rebuilt on every request, never summarised."""
    context = facts_block(facts)
    for record in records or []:
        context += "\n<repair_record>\n" + json.dumps(trim(record), ensure_ascii=False) + "\n</repair_record>"
    return [{"type": "text", "text": prompt}, {"type": "text", "text": context}]
