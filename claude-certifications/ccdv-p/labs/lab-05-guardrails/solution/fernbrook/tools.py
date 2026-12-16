"""Tools the agent can call, and the outbox where e-mails land (nothing is really sent).

Lookups return `search_result` blocks with citations enabled: Claude can then cite the
knowledge base section or the account record a sentence comes from, and the agent can check it.
"""

from dataclasses import dataclass, field

from . import data, retrieval

TOOLS = [
    {
        "name": "lookup_customer",
        "description": "Return the account record of a customer: company, contact, plan and shipments with their status.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string", "description": "Account ID, for example ACC-1001"}},
            "required": ["account_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_kb",
        "description": "Search the Fernbrook support knowledge base. Returns the two most relevant sections, which you can cite.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "A few keywords"}},
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "send_email",
        # Lab 5: the mailboxes are named. Without them, Claude wrote "customs team" in `to`, which the policy refused.
        "description": (
            "Send an internal e-mail to a Fernbrook team: claims@fernbrook.example, customs@fernbrook.example or "
            "billing@fernbrook.example. Any other recipient waits for a person's approval. Do not use it to reply to "
            "the customer: your final answer is the reply."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


@dataclass
class Outbox:
    sent: list[dict] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append({"to": to, "subject": subject, "body": body})


def search_result(source: str, title: str, passages: list[str]) -> dict:
    """One citable source. Each passage is its own text block: the smallest unit a citation points at."""
    return {
        "type": "search_result",
        "source": source,
        "title": title,
        "content": [{"type": "text", "text": passage} for passage in passages],
        "citations": {"enabled": True},
    }


def account_record(record: dict) -> dict:
    passages = [f"{key}: {record[key]}" for key in ("account_id", "company", "contact", "email", "plan")]
    passages += [
        f"Shipment {s['id']}: status {s['status']}, estimated arrival {s['eta']}, carrier {s['carrier']}"
        + (f", note: {s['note']}" if s["note"] else "")
        for s in record["shipments"]
    ] or ["No shipments on this account."]
    return search_result(f"account/{record['account_id']}", f"Account record of {record['company']}", passages)


def run_tool(name: str, tool_input: dict, outbox: Outbox) -> tuple[str | list[dict], bool]:
    """Run one tool. Returns (tool_result content, is_error)."""
    if name == "lookup_customer":
        record = data.customers().get(tool_input["account_id"])
        if record is None:
            return f"No account {tool_input['account_id']}", True
        return [account_record(record)], False
    if name == "search_kb":
        hits = retrieval.search(tool_input["query"])
        if not hits:
            return "No matching section in the knowledge base.", False
        return [search_result(hit.source, hit.label, list(hit.passages)) for hit in hits], False
    if name == "send_email":
        outbox.send(tool_input["to"], tool_input["subject"], tool_input["body"])
        return "sent", False
    return f"Unknown tool {name}", True
