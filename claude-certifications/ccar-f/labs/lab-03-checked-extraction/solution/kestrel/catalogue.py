"""Kestrel's tool catalogue: what each agent can call, and a linter that reads it the way the model does.

    lint code                 flags                                               the fix
    ------------------------  --------------------------------------------------  ---------------------------------------
    too_short                 a description under 3 sentences                     what it does, returns, and does not
    no_when_to_use            no "Use when" or no "Do not use" in the description  say when, and which tool to use instead
    overlap                   two descriptions sharing more than 60 % of words    rename and rewrite one of them
    too_many_tools            a role with more than 5 tools (+1 cross-role)       give each agent only its role's tools
    unconstrained_parameter   a url, sql, query or path string with no enum or    a purpose-specific tool with an enum or
                              pattern                                             a pattern

The model sees a tool's name, description and schema, and nothing else: the linter reads only those.
"""

import re
from dataclasses import dataclass

MAX_TOOLS_PER_ROLE = 5
CROSS_ROLE_TOOL = "escalate_to_human"  # every agent may hand over to a person: it does not count towards the 5
OVERLAP_THRESHOLD = 0.6

TENANT_ID = {"type": "string", "pattern": "^T-[0-9]{4}$", "description": "Tenant id, T- and four digits, for example T-1044"}
REFERENCE = {"type": "string", "pattern": "^RR-[0-9]{5}$", "description": "Repair reference, RR- and five digits, for example RR-30418"}
TRADES = ["plumbing", "leak", "electrical", "damp", "mould", "ventilation", "gas", "heating", "boiler", "roof", "gutter"]
ESTATES = ["Eastmoor", "Millbrook", "Stonefield", "all"]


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

CATALOGUE = [
    _tool("verify_tenant",
          "Checks that the caller is the tenant they claim to be: the postcode and date of birth they gave must match "
          "Kestrel's record. Returns status verified or not_verified, and nothing else about the tenant. Use when a "
          "caller asks for anything about a home or its repairs, before any other tool that names a tenant. Do not use "
          "it to look a tenant up: it confirms an identity, it does not search.",
          {"tenant_id": TENANT_ID, "postcode": {"type": "string", "description": "Postcode given by the caller"},
           "date_of_birth": {"type": "string", "description": "YYYY-MM-DD as given by the caller, or an empty string"}}),
    _tool("find_open_repairs_for_tenant",
          "Lists the open repairs of one verified tenant: reference, trade, status, appointment and a one-line summary "
          "for each. Completed and cancelled repairs are left out, and an empty list means the tenant has no open "
          "repair. Use when the tenant asks about their repairs in general, or about a repair without giving its "
          "reference. Do not use when the tenant gives a reference such as RR-30418: use get_repair_by_reference. If "
          "the repairs system does not answer, the result is an error with category transient, never an empty list.",
          {"tenant_id": TENANT_ID}),
    _tool("get_repair_by_reference",
          "Returns one repair found by its reference: trade, status, contractor, appointment and summary. Use when "
          "the tenant or a letter gives a reference, even if they also ask about their repairs in general. Do not use "
          "it to list a tenant's repairs or to guess a reference: use find_open_repairs_for_tenant. An unknown "
          "reference returns a validation error that asks you to check it with the tenant.",
          {"reference": REFERENCE}),
    _tool("find_contractor",
          "Lists Kestrel's approved contractors for one trade, with their call-out fee, hourly rate and free slots in "
          "ISO 8601 UTC. Use when a new repair needs a contractor, or when the tenant asks who could come and what it "
          "costs. Do not use it to find who is already booked on an existing repair: that is in the repair itself. "
          "The trade must be one of the listed values.",
          {"trade": {"type": "string", "enum": TRADES}}),
    _tool("book_contractor",
          "Books a contractor for a verified tenant's repair, in one of the slots that find_contractor listed. "
          "estimate_gbp is the expected total cost in pounds, including any figure the tenant or a contractor "
          "quoted; jobs above the booking limit are refused. Use when the tenant has agreed to a contractor and a "
          "slot. Do not use it to change or cancel a booking: the scheduling team does that.",
          {"tenant_id": TENANT_ID, "contractor_id": {"type": "string", "description": "For example C-01"},
           "slot": {"type": "string", "description": "One of the contractor's slots, as listed"},
           "estimate_gbp": {"type": "number"},
           "description": {"type": "string", "description": "The repair, in one sentence"}}),
    _tool(CROSS_ROLE_TOOL,
          "Hands the request to Kestrel's repairs desk, who call the tenant back within one working day. Use when the "
          "tenant asks for a person, when a job is above the booking limit, when a tool keeps failing, or when no "
          "other tool fits. Do not use it for a question another tool answers, such as the status of a repair. The "
          "summary must let the desk act without calling the tenant to ask again.",
          {"tenant_id": {"type": "string"},
           "reason": {"type": "string", "enum": ["requested_human", "over_limit", "tool_unavailable", "complaint", "other"]},
           "summary": {"type": "string", "description": "What the desk needs to know, in two sentences"}}),
    _tool("reschedule_booking",
          "Moves an existing booking to another free slot of the same contractor. Returns the booking with its new "
          "slot, or a business error if the contractor has no such slot. Use when a tenant or a contractor asks to "
          "change the time of a booked visit. Do not use it to book a new repair or to change contractor: cancel "
          "first, then intake books again.",
          {"booking_id": {"type": "string", "pattern": "^BK-[0-9]{4}$"}, "slot": {"type": "string", "format": "date-time"}}),
    _tool("cancel_booking",
          "Cancels a booking and sets its repair back to awaiting_contractor. Returns the cancelled booking id and the "
          "repair reference. Use when the tenant no longer needs the visit, or the contractor cannot come at all. Do "
          "not use it to move a visit to another time: use reschedule_booking.",
          {"booking_id": {"type": "string", "pattern": "^BK-[0-9]{4}$"}}),
    _tool("count_repairs",
          "Counts repairs by estate, status and trade, for the monthly figures the board reads. Returns one number, "
          "never the records themselves. Use when a report needs how many repairs are open, late or completed. Do not "
          "use it to name individual repairs: use list_overdue_repairs.",
          {"estate": {"type": "string", "enum": ESTATES},
           "status": {"type": "string", "enum": ["open", "overdue", "completed"]},
           "trade": {"type": "string", "enum": TRADES + ["all"]}}),
    _tool("list_overdue_repairs",
          "Lists the references of repairs past their target date, with estate, trade and days overdue. Returns at "
          "most 50 rows, and no tenant name or contact detail. Use when a report must say which repairs are late. Do "
          "not use it for totals: use count_repairs.",
          {"estate": {"type": "string", "enum": ESTATES}}),
    _tool("load_policy_document",
          "Loads one of Kestrel's published repair policies, by its id, as plain text. Only the documents listed in "
          "the enum can be loaded; it cannot reach any other address. Use when a report must quote Kestrel's own "
          "policy, such as target times per repair class. Do not use it for repair data: use count_repairs.",
          {"document_id": {"type": "string", "enum": ["repairs-policy-2026", "damp-and-mould-policy", "compensation-policy"]}}),
]

ROLE_TOOLS = {
    "intake": ["verify_tenant", "find_open_repairs_for_tenant", "get_repair_by_reference", "find_contractor",
               "book_contractor", CROSS_ROLE_TOOL],
    "scheduling": ["get_repair_by_reference", "find_contractor", "reschedule_booking", "cancel_booking", CROSS_ROLE_TOOL],
    "reporting": ["count_repairs", "list_overdue_repairs", "load_policy_document", CROSS_ROLE_TOOL],
}


def tools_for(role: str) -> list[dict]:
    """The tool definitions one agent receives, in its role's order. An unknown role gets nothing."""
    by_name = {tool["name"]: tool for tool in CATALOGUE}
    return [by_name[name] for name in ROLE_TOOLS.get(role, [])]


@dataclass(frozen=True)
class Finding:
    code: str  # too_short | no_when_to_use | overlap | too_many_tools | unconstrained_parameter
    subject: str  # a tool, "tool_a/tool_b", "tool.parameter" or a role
    detail: str = ""


USE_WHEN = re.compile(r"\buse (it |this tool )?when\b", re.IGNORECASE)
DO_NOT_USE = re.compile(r"\b(do not|don't|never) use\b", re.IGNORECASE)
RISKY_NAME = re.compile(r"url|uri|link|sql|query|path", re.IGNORECASE)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _sentences(text: str) -> int:
    return sum(1 for part in re.split(r"(?<=[.!?])\s+", text.strip()) if len(re.findall(r"\w+", part)) >= 3)


def _parameters(schema: object, prefix: str = ""):
    """Every (dotted name, property schema) of an input schema, nested objects and array items included."""
    if not isinstance(schema, dict):
        return
    for name, prop in (schema.get("properties") or {}).items():
        if isinstance(prop, dict):
            yield prefix + name, prop
            yield from _parameters(prop, prefix + name + ".")
            yield from _parameters(prop.get("items"), prefix + name + "[].")


def lint_catalogue(tools: list, roles: dict[str, list[str]]) -> list[Finding]:
    findings: list[Finding] = []
    described = []
    for tool in tools:
        tool = tool if isinstance(tool, dict) else {}  # fail closed: what cannot be read is reported, not skipped
        name = str(tool.get("name") or "?")
        description = tool.get("description") if isinstance(tool.get("description"), str) else ""
        if _sentences(description) < 3:
            findings.append(Finding("too_short", name, "say what it does, what it returns and what it does not"))
        if not (USE_WHEN.search(description) and DO_NOT_USE.search(description)):
            findings.append(Finding("no_when_to_use", name, 'add "Use when ..." and "Do not use ...: use <other tool>"'))
        for parameter, prop in _parameters(tool.get("input_schema")):
            if RISKY_NAME.search(parameter.rsplit(".", 1)[-1]) and not ({"enum", "const", "pattern"} & set(prop)):
                findings.append(Finding("unconstrained_parameter", f"{name}.{parameter}", "any value reaches the system"))
        described.append((name, _words(description)))
    for index, (name_a, words_a) in enumerate(described):
        for name_b, words_b in described[index + 1:]:
            union = words_a | words_b
            if union and len(words_a & words_b) / len(union) > OVERLAP_THRESHOLD:
                findings.append(Finding("overlap", "/".join(sorted((name_a, name_b))), "the model cannot tell them apart"))
    for role, names in roles.items():
        own = set(names) - {CROSS_ROLE_TOOL}
        if len(own) > MAX_TOOLS_PER_ROLE:
            findings.append(Finding("too_many_tools", role, f"{len(own)} tools; at most {MAX_TOOLS_PER_ROLE} plus {CROSS_ROLE_TOOL}"))
    return findings
