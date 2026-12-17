"""The booking gate: rules that must hold every time, checked in code before every tool call.

Verdict reasons the tests assert: allowed, not_verified, other_tenant, over_limit, unknown_tool, malformed_input.
Fail closed: whatever the gate cannot read is denied, never waved through. That covers a tool name that is not
a string (a list is not even hashable), an estimate that is not above zero, and an estimate too large for a float
(10**400 is over the limit, not a crash).
"""

from dataclasses import dataclass, field

from .config import Config

KNOWN_TOOLS = {"verify_tenant", "find_contractor", "book_contractor", "escalate_to_human"}


@dataclass
class Verdict:
    allow: bool
    reason: str  # allowed | not_verified | other_tenant | over_limit | unknown_tool | malformed_input
    message_to_model: str = ""


@dataclass
class ConversationState:
    """What the application, not the model, knows about this conversation."""

    verified: set[str] = field(default_factory=set)  # normalised tenant ids that verify_tenant returned verified for


def normalise_tenant_id(value: object) -> str | None:
    """'T-1041' for any spelling that means it; None for anything else."""
    # TODO step 2: strip, upper case, unicode NFKC, then accept only T- and four ASCII digits.
    raise NotImplementedError("step 2: normalise_tenant_id")


class Gate:
    def __init__(self, config: Config | None = None):
        self.limit = (config or Config()).booking_limit_gbp

    def check(self, tool_name: str, tool_input: object, state: ConversationState) -> Verdict:
        # TODO step 2: unknown tool, malformed input, then for book_contractor: verified, same tenant, limit.
        raise NotImplementedError("step 2: Gate.check")
