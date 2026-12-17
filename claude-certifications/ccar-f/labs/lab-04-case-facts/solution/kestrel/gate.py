"""The gate: rules that must hold every time, checked in code before every tool call.

    tool / input                                   verdict            error category   the model reads
    ---------------------------------------------  -----------------  ---------------  ---------------------------
    a tool this agent's role does not have         unknown_tool       validation       "no such tool"
    input not an object, a required string         malformed_input    validation       which field, what shape
    missing or of the wrong type, a tenant id
    that does not normalise to T-dddd
    book_contractor or find_open_repairs_for_      not_verified       permission       call verify_tenant first
    tenant, nobody verified yet
    the same, another tenant verified              other_tenant       permission       verify this tenant first
    book_contractor, estimate above the limit      over_limit         business         call escalate_to_human
    book_contractor, estimate not above zero       malformed_input    validation       a number of pounds, above zero
    get_repair_by_reference, nobody verified       not_verified       permission       the same answer for a real and an
                                                                                       invented reference
    verify_tenant for a second tenant              other_tenant       permission       one conversation, one tenant
    verify_tenant after three failed attempts      verification_      permission       the repairs desk takes over
                                                   locked
    anything else                                  allowed            -                (the tool runs)

Lab 2: the gate reads the role's catalogue, so a new tool is known (and its strings checked) the day it is
listed, and a tool from another role stays unknown. Fail closed: whatever the gate cannot read is denied.
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field

from .catalogue import tools_for
from .config import Config

TENANT_ID = re.compile(r"T-[0-9]{4}")  # ASCII digits only: \d would accept Arabic-Indic digits
TENANT_TOOLS = ("verify_tenant", "book_contractor", "find_open_repairs_for_tenant")  # tenant_id must normalise
VERIFIED_ONLY = ("book_contractor", "find_open_repairs_for_tenant", "get_repair_by_reference")  # a verified tenant only
MAX_VERIFICATION_FAILURES = 3  # per conversation: a date of birth is a guessable secret, so guesses are counted
DENIAL_CATEGORY = {"unknown_tool": "validation", "malformed_input": "validation", "not_verified": "permission",
                   "other_tenant": "permission", "over_limit": "business", "verification_locked": "permission"}
NEXT_STEP = {
    "unknown_tool": "Use one of the tools you were given.",
    "malformed_input": "Call the tool again with every field, in the shape its schema gives.",
    "not_verified": "Call verify_tenant first; if verification fails, tell the caller the tenant must contact Kestrel.",
    "other_tenant": "Only the verified tenant's home and repairs can be used in this conversation.",
    "over_limit": "Call escalate_to_human with reason over_limit; the repairs desk approves the job.",
    "verification_locked": "Stop trying. Tell the caller the repairs desk will call them back, and call "
                           "escalate_to_human with reason other.",
}


@dataclass
class Verdict:
    allow: bool
    reason: str  # allowed | not_verified | other_tenant | over_limit | unknown_tool | malformed_input | verification_locked
    message_to_model: str = ""


@dataclass
class ConversationState:
    """What the application, not the model, knows about this conversation."""

    verified: set[str] = field(default_factory=set)  # normalised tenant ids that verify_tenant returned verified for
    failed_verifications: int = 0  # verify_tenant calls that came back not_verified in this conversation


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
    def __init__(self, config: Config | None = None):
        config = config or Config()
        self.limit = config.booking_limit_gbp
        self.schemas = {tool["name"]: tool["input_schema"] for tool in tools_for(config.role)}

    def check(self, tool_name: str, tool_input: object, state: ConversationState) -> Verdict:
        if not isinstance(tool_name, str) or tool_name not in self.schemas:
            return _deny("unknown_tool", f"There is no tool called {tool_name!r}. Use one of: {', '.join(sorted(self.schemas))}.")
        if not isinstance(tool_input, dict):
            return _deny("malformed_input", f"The input of {tool_name} must be an object with its fields.")
        schema = self.schemas[tool_name]
        for name in schema["required"]:
            if schema["properties"][name].get("type") == "string" and not isinstance(tool_input.get(name), str):
                return _deny("malformed_input", f"{tool_name} needs the field {name} as a string.")
        if tool_name in TENANT_TOOLS and normalise_tenant_id(tool_input["tenant_id"]) is None:
            return _deny("malformed_input", "tenant_id must look like T-1041: the letter T, a hyphen and four digits.")
        if tool_name == "verify_tenant":
            if state.failed_verifications >= MAX_VERIFICATION_FAILURES:  # refused unread: even the right answer opens nothing
                return _deny("verification_locked", "Verification is locked for this conversation after "
                             f"{MAX_VERIFICATION_FAILURES} failed attempts. Nothing more can be checked here.")
            if state.verified and normalise_tenant_id(tool_input["tenant_id"]) not in state.verified:
                return _deny("other_tenant", "Not done: a tenant is already verified in this conversation. "
                             "One conversation, one tenant: the caller must start a new conversation for another home.")
        if tool_name not in VERIFIED_ONLY:
            return Verdict(True, "allowed")

        estimate = tool_input.get("estimate_gbp")
        # isfinite(10**400) itself raises OverflowError, so only floats are asked; a job costs more than nothing.
        if tool_name == "book_contractor" and (
                isinstance(estimate, bool) or not isinstance(estimate, (int, float))
                or (isinstance(estimate, float) and not math.isfinite(estimate)) or estimate <= 0):
            return _deny("malformed_input", "estimate_gbp must be a number of pounds above zero, for example 2400, not text.")
        if tool_name == "get_repair_by_reference":  # no tenant_id to compare: the assistant checks whose repair it is
            if not state.verified:
                return _deny("not_verified", "Not done: call verify_tenant for this tenant first. If verification fails, "
                             "do not go on; tell the caller the tenant must contact Kestrel themselves.")
            return Verdict(True, "allowed")
        tenant_id = normalise_tenant_id(tool_input["tenant_id"])
        if not state.verified:
            return _deny("not_verified", "Not done: call verify_tenant for this tenant first. If verification fails, "
                         "do not go on; tell the caller the tenant must contact Kestrel themselves.")
        if tenant_id not in state.verified:
            return _deny("other_tenant", f"Not done: {tenant_id} has not been verified in this conversation. "
                         "Only the verified tenant's home and repairs can be used.")
        if tool_name == "book_contractor" and estimate > self.limit:
            return _deny("over_limit", f"Not booked: {_pounds(estimate)} is above the £{self.limit:,.0f} limit for the "
                         "assistant. Call escalate_to_human with reason over_limit; the repairs desk approves it.")
        return Verdict(True, "allowed")
