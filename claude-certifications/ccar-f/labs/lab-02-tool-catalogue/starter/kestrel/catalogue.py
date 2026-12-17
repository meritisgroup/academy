"""Kestrel's tool catalogue: what each agent can call, and a linter that reads it the way the model does.

The model sees a tool's name, description and schema, and nothing else: the linter reads only those.
Today there is one catalogue, Ravi's, for the intake, scheduling and reporting agents alike.
"""

from dataclasses import dataclass

MAX_TOOLS_PER_ROLE = 5
CROSS_ROLE_TOOL = "escalate_to_human"  # every agent may hand over to a person: it does not count towards the 5
OVERLAP_THRESHOLD = 0.6


def _tool(name: str, description: str, properties: dict) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": properties, "required": list(properties),
                             "additionalProperties": False}}


# Ravi's catalogue on 3 January: one list for the intake, scheduling and reporting agents.
_OLD = [
    ("verify_tenant", "Verify a tenant.", {"tenant_id": {"type": "string"}, "postcode": {"type": "string"}, "date_of_birth": {"type": "string"}}),
    ("find_contractor", "Find a contractor for a trade.", {"trade": {"type": "string"}}),
    ("book_contractor", "Book a contractor.", {"tenant_id": {"type": "string"}, "contractor_id": {"type": "string"}, "slot": {"type": "string"}, "estimate_gbp": {"type": "number"}, "description": {"type": "string"}}),
    ("escalate_to_human", "Escalate to a human.", {"tenant_id": {"type": "string"}, "reason": {"type": "string"}, "summary": {"type": "string"}}),
    ("search_repairs", "Search the repairs of a tenant and return them.", {"tenant_id": {"type": "string"}}),
    ("lookup_repairs", "Look up the repairs of a tenant and return them.", {"reference": {"type": "string"}}),
    ("get_data", "Run a query on the repairs database and return the rows.", {"sql": {"type": "string"}}),
    ("fetch_url", "Fetch a URL and return the page.", {"url": {"type": "string"}}),
    ("reschedule_booking", "Reschedule a booking.", {"booking_id": {"type": "string"}, "slot": {"type": "string"}}),
    ("cancel_booking", "Cancel a booking.", {"booking_id": {"type": "string"}}),
    ("get_contractor_rates", "Get the rates of a contractor for a trade.", {"trade": {"type": "string"}}),
    ("get_contractor_info", "Get the info of a contractor for a trade.", {"trade": {"type": "string"}}),
    ("repairs_report", "Make a report of repairs.", {"month": {"type": "string"}}),
    ("send_tenant_message", "Send a message to a tenant.", {"tenant_id": {"type": "string"}, "text": {"type": "string"}}),
]
OLD_CATALOGUE = [_tool(name, description, properties) for name, description, properties in _OLD]
OLD_ROLE_TOOLS = {role: [tool["name"] for tool in OLD_CATALOGUE] for role in ("intake", "scheduling", "reporting")}

# TODO step 1: the new catalogue. Split get_data and fetch_url into purpose-specific tools, rename the pair
# search_repairs / lookup_repairs (find_open_repairs_for_tenant, get_repair_by_reference), write descriptions of at
# least 3 sentences that say what the tool does, what it returns, "Use when ..." and "Do not use ...: use <other>".
CATALOGUE: list[dict] = []

# TODO step 4: each role (intake, scheduling, reporting) gets at most MAX_TOOLS_PER_ROLE tools, plus CROSS_ROLE_TOOL.
ROLE_TOOLS: dict[str, list[str]] = {}


def tools_for(role: str) -> list[dict]:
    """The tool definitions one agent receives, in its role's order. An unknown role gets nothing."""
    raise NotImplementedError("TODO step 4: return the CATALOGUE entries listed in ROLE_TOOLS[role]")


@dataclass(frozen=True)
class Finding:
    code: str  # too_short | no_when_to_use | overlap | too_many_tools | unconstrained_parameter
    subject: str  # a tool, "tool_a/tool_b" (sorted), "tool.parameter" or a role
    detail: str = ""


def lint_catalogue(tools: list, roles: dict[str, list[str]]) -> list[Finding]:
    """Every defect of a catalogue that would mislead the model or give an agent too much. See the README, step 1."""
    raise NotImplementedError("TODO step 1: too_short, no_when_to_use, overlap, too_many_tools, unconstrained_parameter")
