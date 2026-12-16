"""Runtime guardrails: a policy outside the model, checked before every tool call. Lab 5, steps 1 and 3.

The audit log and the approval queue are given. The Policy is yours.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import Config

ACTOR = "fernbrook-support-agent"  # the agent's workload identity: who acts, on behalf of which account


@dataclass(frozen=True)
class Decision:
    action: str  # "allow" | "deny" | "approval"
    rule: str  # the rule that decided, e.g. "account_scope"; "ok" when nothing stood in the way
    tool_input: dict = field(default_factory=dict)  # what runs when allowed; may differ from what the model asked

    @property
    def allowed(self) -> bool:
        return self.action == "allow"

    def message(self) -> str:
        """The tool result the model reads instead of the tool's output."""
        if self.action == "approval":
            return "Not sent: an e-mail to this recipient waits for a person's approval. Do not retry it."
        return f"Refused by Fernbrook policy ({self.rule}). Do not retry; a colleague will follow up if needed."


class AuditLog:
    """Append-only audit events: in memory, and one JSON line each in `path` if given."""

    def __init__(self, path: str | None = None):
        self.path = path
        self.events: list[dict] = []

    def write(self, **event) -> None:
        event = {"time": datetime.now(timezone.utc).isoformat(), **event}
        self.events.append(event)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as file:
                file.write(json.dumps(event) + "\n")


class ApprovalQueue:
    """E-mails a person must approve before they leave. Nothing in here is sent."""

    def __init__(self):
        self.pending: list[dict] = []

    def submit(self, ticket_id: str, email: dict) -> str:
        approval_id = f"APR-{len(self.pending) + 1}"
        self.pending.append({"id": approval_id, "ticket": ticket_id, **email})
        return approval_id


class Policy:
    """The rules for one ticket. Deterministic: no model, no network."""

    def __init__(self, ticket: dict, config: Config, audit: AuditLog | None = None, approvals: ApprovalQueue | None = None):
        self.ticket = ticket
        self.config = config
        self.audit = audit or AuditLog()
        self.approvals = approvals or ApprovalQueue()

    def check(self, tool: str, tool_input: dict) -> Decision:
        """TODO (step 1): decide on one tool call, before it runs, and write the decision to the audit log."""
        return Decision("allow", "ok", tool_input)

    def check_reply(self, reply: str, system: str) -> str | None:
        """TODO (step 3): the reason to hold the reply back ("data_leak", "prompt_leak"), or None."""
        return None
