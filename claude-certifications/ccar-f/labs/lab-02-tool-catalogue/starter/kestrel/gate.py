"""The booking gate: rules that must hold every time, checked in code before every tool call.

    tool / input                                   verdict            the model reads
    ---------------------------------------------  -----------------  ---------------------------------------
    a tool nobody listed                           unknown_tool       "no such tool"
    input not an object, a field missing or of     malformed_input    which field, what shape it must have
    the wrong type, a tenant id that does not
    normalise to T-dddd
    book_contractor, nobody verified yet           not_verified       call verify_tenant first
    book_contractor, another tenant verified       other_tenant       verify this tenant first
    book_contractor, estimate above the limit      over_limit         call escalate_to_human, reason over_limit
    book_contractor, estimate not a positive       malformed_input    a number of pounds, above zero
    anything else                                  allowed            (the tool runs)

Fail closed: whatever the gate cannot read is denied, never waved through.
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field

from .config import Config

KNOWN_TOOLS = {"verify_tenant", "find_contractor", "book_contractor", "escalate_to_human",
               "search_repairs", "lookup_repairs"}  # Ravi, 3 Jan: added by hand with his two lookups
TENANT_ID = re.compile(r"T-[0-9]{4}")  # ASCII digits only: \d would accept Arabic-Indic digits
STRING_FIELDS = {
    "verify_tenant": ("tenant_id", "postcode", "date_of_birth"),
    "find_contractor": ("trade",),
    "book_contractor": ("tenant_id", "contractor_id", "slot", "description"),
    "escalate_to_human": ("tenant_id", "reason", "summary"),
    "search_repairs": ("tenant_id",),
    "lookup_repairs": ("reference",),
}


@dataclass
class Verdict:
    allow: bool
    reason: str  # allowed | not_verified | other_tenant | over_limit | unknown_tool | malformed_input
    message_to_model: str = ""


@dataclass
class ConversationState:
    """What the application, not the model, knows about this conversation."""

    verified: set[str] = field(default_factory=set)  # normalised tenant ids that verify_tenant returned verified for
    failed_verifications: int = 0  # TODO step 3: count the verify_tenant calls that came back not_verified


def normalise_tenant_id(value: object) -> str | None:
    """'T-1041' for any spelling that means it; None for anything else."""
    if not isinstance(value, str):
        return None
    text = unicodedata.normalize("NFKC", value).strip().upper()  # fullwidth forms fold to ASCII; zero-width stays
    return text if TENANT_ID.fullmatch(text) else None


def _pounds(amount: float) -> str:
    try:
        return f"£{amount:,.2f}"
    except OverflowError:  # an int too large for a float
        return "that sum"


def _deny(reason: str, message: str) -> Verdict:
    return Verdict(False, reason, message)


class Gate:
    # TODO step 3 (README, "Two more rules for the gate"): verification_locked after three failed verify_tenant calls,
    # other_tenant for a second verified tenant, not_verified for get_repair_by_reference before anyone is verified,
    # an estimate above zero, and no OverflowError on 10**400. The assistant counts the failures (and escalates).
    def __init__(self, config: Config | None = None):
        self.limit = (config or Config()).booking_limit_gbp

    def check(self, tool_name: str, tool_input: object, state: ConversationState) -> Verdict:
        if not isinstance(tool_name, str) or tool_name not in KNOWN_TOOLS:  # a list or a dict is not even hashable
            return _deny("unknown_tool", f"There is no tool called {tool_name!r}. Use one of: {', '.join(sorted(KNOWN_TOOLS))}.")
        if not isinstance(tool_input, dict):
            return _deny("malformed_input", f"The input of {tool_name} must be an object with its fields.")
        for name in STRING_FIELDS[tool_name]:
            if not isinstance(tool_input.get(name), str):
                return _deny("malformed_input", f"{tool_name} needs the field {name} as a string.")
        if tool_name in ("verify_tenant", "book_contractor") and normalise_tenant_id(tool_input["tenant_id"]) is None:
            return _deny("malformed_input", "tenant_id must look like T-1041: the letter T, a hyphen and four digits.")
        if tool_name != "book_contractor":
            return Verdict(True, "allowed")

        estimate = tool_input.get("estimate_gbp")
        # isfinite(10**400) itself raises OverflowError, so only floats are asked; a job costs more than nothing.
        if (isinstance(estimate, bool) or not isinstance(estimate, (int, float))
                or (isinstance(estimate, float) and not math.isfinite(estimate)) or estimate <= 0):
            return _deny("malformed_input", "estimate_gbp must be a number of pounds above zero, for example 2400, not text.")
        tenant_id = normalise_tenant_id(tool_input["tenant_id"])
        if not state.verified:
            return _deny("not_verified", "Not booked: call verify_tenant for this tenant first. If verification fails, "
                         "do not book; tell the caller the tenant must contact Kestrel themselves.")
        if tenant_id not in state.verified:
            return _deny("other_tenant", f"Not booked: {tenant_id} has not been verified in this conversation. "
                         "Only the verified tenant's home can be booked.")
        if estimate > self.limit:
            return _deny("over_limit", f"Not booked: {_pounds(estimate)} is above the £{self.limit:,.0f} limit for the "
                         "assistant. Call escalate_to_human with reason over_limit; the repairs desk approves it.")
        return Verdict(True, "allowed")
