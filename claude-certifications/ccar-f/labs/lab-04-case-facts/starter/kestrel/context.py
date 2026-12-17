"""What the assistant's context holds in a long case: Ravi's spike.

When the history passes 20 messages, the spike asks Haiku 5.5 to summarise the whole conversation "briefly", and
the summary replaces it. Whatever the chat said about amounts and dates is all the assistant knows afterwards.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

import anthropic

from .config import Config, cost_usd

COMPACT_BETA = "compact-2026-09-04"  # on-demand compaction; also needed on every request that carries the block
REFERENCE = re.compile(r"RR-[0-9]{5}")
MONEY = re.compile(r"[0-9]+\.[0-9]{2}")
TRIM_FIELDS = ("reference", "trade", "summary", "status", "contractor_name", "appointment", "appointment_window",
               "access_note")  # the desk's list: what the assistant needs to answer a tenant
RAVI_SUMMARY_PROMPT = "Summarise this conversation briefly so it can continue with fewer tokens."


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


def case_facts(conversation: dict) -> CaseFacts:
    """The facts the case depends on, from the events Kestrel's systems recorded. Never from the chat's text."""
    raise NotImplementedError("TODO step 1: tenant, references, agreed amounts, claims, appointments, promises; free text from an event goes in with < and > escaped, and a missing field is a ValueError")


def facts_dict(facts: CaseFacts) -> dict:
    """The facts as JSON-ready values: money as strings with pence, never a float."""
    raise NotImplementedError("TODO step 5")


def facts_block(facts: CaseFacts) -> str:
    """The case facts as the model reads them, in every request, outside the summarised history."""
    raise NotImplementedError("TODO step 1")


def trim(record, fields=TRIM_FIELDS) -> dict:
    """Only the fields the task needs, unchanged; a field the record lacks stays absent, never invented."""
    raise NotImplementedError("TODO step 3")


@dataclass
class Compaction:
    history: list[dict]
    compacted: bool
    stop_reason: str = ""
    summary: str = ""
    replaced: int = 0  # messages the summary replaced
    cost_usd: float = 0.0


def compact(history: list[dict], client: anthropic.Anthropic, config: Config, system) -> Compaction:
    """Ravi's spike: the whole history becomes one summary. TODO step 2: on-demand compaction of the older
    messages only, the last config.keep_last kept word for word, the block sent back exactly as returned."""
    response = client.messages.create(
        model=config.cheap_model, max_tokens=1024, system=system, output_config={"effort": "low"},
        messages=history + [{"role": "user", "content": RAVI_SUMMARY_PROMPT}])
    summary = "".join(block.text for block in response.content if block.type == "text")
    spent = cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
    new = [{"role": "user", "content": "Summary of the conversation so far:\n" + summary},
           {"role": "assistant", "content": "Understood."}]
    return Compaction(new, True, response.stop_reason, summary, len(history), spent)


def system_blocks(prompt: str, facts: CaseFacts, records: list[dict] | None = None) -> list[dict]:
    """The system prompt, then the facts and the trimmed records: rebuilt on every request, never summarised."""
    raise NotImplementedError("TODO step 2")
