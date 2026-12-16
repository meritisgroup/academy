"""Tools the agent can call, and the outbox where e-mails land (nothing is really sent)."""

import json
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
        "description": "Search the Fernbrook support knowledge base. Returns the two most relevant articles.",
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
        "description": "Send an internal e-mail, for example to the claims or customs team. Do not use it to reply to the customer: your final answer is the reply.",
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


def search_kb(query: str) -> list[dict]:
    # Lab 2: the search moved to retrieval.py. TODO (step 2): return citable search results instead of JSON.
    return [{"article": chunk.article, "text": chunk.text} for chunk in retrieval.search(query)]


def run_tool(name: str, tool_input: dict, outbox: Outbox) -> tuple[str, bool]:
    """Run one tool. Returns (result text, is_error)."""
    if name == "lookup_customer":
        record = data.customers().get(tool_input["account_id"])
        if record is None:
            return f"No account {tool_input['account_id']}", True
        return json.dumps(record), False
    if name == "search_kb":
        return json.dumps(search_kb(tool_input["query"])), False
    if name == "send_email":
        outbox.send(tool_input["to"], tool_input["subject"], tool_input["body"])
        return "sent", False
    return f"Unknown tool {name}", True
