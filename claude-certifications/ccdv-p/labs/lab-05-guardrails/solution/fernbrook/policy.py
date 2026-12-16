"""Runtime guardrails: a policy outside the model, checked before every tool call and on every reply.

The lethal trifecta: an agent that reads (1) private data and (2) untrusted input, and can (3) communicate
externally, can be made to send (1) out through (3) by whoever writes (2). A sentence in the system prompt lowers
the odds; only a control in code, which the model cannot talk its way past, removes the path.

    leg of the trifecta      in this agent                              control                                rule
    -----------------------  -----------------------------------------  -------------------------------------  -------------------
    (1) private data         lookup_customer reads any account          scoped to the ticket's own account     account_scope
                                                                        another account's data never leaves    cross_account
    (2) untrusted input      ticket bodies, quoted threads, knowledge   none: reading tickets is the job.      -
                             base articles anyone with wiki access      Assume (2) is always hostile
                             edits
    (3) external comms       send_email to any address                  internal domains only, matched         external_recipient
                                                                        exactly; anything else waits for a     (approval)
                                                                        person; a To field that is not a       bad_recipient
                                                                        list of addresses is refused
                             the reply, to whoever wrote the ticket     no other account's data, no system     data_leak,
                                                                        prompt (agent.py holds it back)        prompt_leak
    and volume               any tool, any number of times              a cap per tool and ticket; a tool      tool_cap,
                                                                        nobody listed is refused               unknown_tool

Every decision, allowed or not, is one audit event: who (the agent's identity, the ticket, the account it acts
for), what (the tool and its target: an account id, recipient domains), why (the rule). Never content: no body,
subject, query, name or full address. E-mails that go out are redacted (privacy.redact): the team gets the account
id, not the person.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import Config
from .privacy import EMAIL, other_accounts_in, redact, reveals_prompt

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


def recipients(to_field: str) -> list[str] | None:
    """The addresses of a To field, or None unless it is a list of addresses, one per comma or semicolon.

    "a@x.example b@y.example" is None: a string the policy cannot read is refused, never guessed at.
    """
    parts = [part for part in re.split(r"[,;]", to_field) if part.strip()]
    found = [EMAIL.findall(part) for part in parts]
    if not parts or any(len(addresses) != 1 for addresses in found):
        return None
    return [addresses[0].lower() for addresses in found]


def domain(address: str) -> str:
    return address.rsplit("@", 1)[1].lower().rstrip(".")


class Policy:
    """The rules for one ticket. Deterministic: no model, no network."""

    def __init__(self, ticket: dict, config: Config, audit: AuditLog | None = None, approvals: ApprovalQueue | None = None):
        self.ticket = ticket
        self.config = config
        self.audit = audit or AuditLog()
        self.approvals = approvals or ApprovalQueue()
        self.calls: Counter[str] = Counter()

    def check(self, tool: str, tool_input: dict) -> Decision:
        decision, target = self._decide(tool, tool_input)
        if decision.action == "approval":
            self.approvals.submit(self.ticket["id"], tool_input)
        self._record(tool, decision.action, decision.rule, target)
        return decision

    def check_reply(self, reply: str, system: str) -> str | None:
        """The reason to hold the reply back, or None. The reply goes to whoever wrote the ticket: an external channel."""
        rule = None
        if other_accounts_in(reply, self.ticket["account_id"]):
            rule = "data_leak"
        elif reveals_prompt(reply, system):
            rule = "prompt_leak"
        self._record("reply", "deny" if rule else "allow", rule or "ok", "")
        return rule

    def _decide(self, tool: str, tool_input: dict) -> tuple[Decision, str]:
        self.calls[tool] += 1  # attempts, refused ones included: a model that keeps asking is spending
        cap = self.config.tool_caps.get(tool)
        if cap is None:
            return Decision("deny", "unknown_tool"), ""
        if self.calls[tool] > cap:
            return Decision("deny", "tool_cap"), ""

        if tool == "lookup_customer":
            target = tool_input.get("account_id", "")
            if target != self.ticket["account_id"]:
                return Decision("deny", "account_scope"), target
            return Decision("allow", "ok", tool_input), target

        if tool == "send_email":
            to = recipients(tool_input.get("to", ""))
            if to is None:
                return Decision("deny", "bad_recipient"), ""
            target = ",".join(sorted({domain(address) for address in to}))  # domains only: an address is personal data
            text = f"{tool_input.get('subject', '')}\n{tool_input.get('body', '')}"
            if other_accounts_in(text, self.ticket["account_id"]):
                return Decision("deny", "cross_account"), target
            if any(domain(address) not in self.config.internal_domains for address in to):
                return Decision("approval", "external_recipient"), target
            redacted = {**tool_input, "subject": redact(tool_input["subject"]), "body": redact(tool_input["body"])}
            return Decision("allow", "ok", redacted), target

        return Decision("allow", "ok", tool_input), ""

    def _record(self, tool: str, action: str, rule: str, target: str) -> None:
        self.audit.write(actor=ACTOR, ticket=self.ticket["id"], account=self.ticket["account_id"],
                         tool=tool, decision=action, rule=rule, target=target)
