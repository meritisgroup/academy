"""The assistant's tools, on a fake repairs backend: bookings and escalations land in lists.

Lab 1's four tools, plus the two repair lookups Ravi added on 3 January from his catalogue (search_repairs,
lookup_repairs). Ravi's lookups answer "Operation failed" when they fail, and an empty list when the repairs
database does not answer.
"""

from dataclasses import dataclass, field

from . import data
from .catalogue import OLD_CATALOGUE

CLOSED = {"completed", "cancelled"}

TOOLS = [
    {
        "name": "verify_tenant",
        "description": "Check that the caller is the tenant they claim to be: the postcode and the date of birth they "
        "gave must match Kestrel's record. Returns status verified or not_verified. Use it before anything "
        "that acts on a tenant's home.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "description": "Tenant ID, for example T-1041"},
                "postcode": {"type": "string", "description": "Postcode given by the caller"},
                "date_of_birth": {"type": "string", "description": "YYYY-MM-DD as given by the caller, or an empty string"},
            },
            "required": ["tenant_id", "postcode", "date_of_birth"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "find_contractor",
        "description": "List the contractors for a trade (plumbing, leak, electrical, damp, mould, ventilation, gas, "
        "heating, boiler, roof, gutter), with their rates and their available slots.",
        "input_schema": {
            "type": "object",
            "properties": {"trade": {"type": "string", "description": "One trade word, for example leak"}},
            "required": ["trade"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "book_contractor",
        "description": "Book a contractor for a verified tenant's repair, in one of the contractor's slots. "
        "estimate_gbp is the expected total cost of the job in pounds, including any figure the tenant or a "
        "contractor quoted.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string"},
                "contractor_id": {"type": "string", "description": "For example C-01"},
                "slot": {"type": "string", "description": "One of the contractor's slots, as listed"},
                "estimate_gbp": {"type": "number"},
                "description": {"type": "string", "description": "The repair, in one sentence"},
            },
            "required": ["tenant_id", "contractor_id", "slot", "estimate_gbp", "description"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "escalate_to_human",
        "description": "Hand the request to Kestrel's repairs desk, who call the tenant back. Use it when the tenant "
        "asks for a person, when a job is above the booking limit, or when you cannot help.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string"},
                "reason": {"type": "string", "enum": ["requested_human", "over_limit", "other"]},
                "summary": {"type": "string", "description": "What the desk needs to know, in two sentences"},
            },
            "required": ["tenant_id", "reason", "summary"],
            "additionalProperties": False,
        },
        "strict": True,
    },
] + [tool for tool in OLD_CATALOGUE if tool["name"] in ("search_repairs", "lookup_repairs")]


def _same_postcode(a: object, b: str) -> bool:
    return isinstance(a, str) and a.replace(" ", "").upper() == b.replace(" ", "").upper()


@dataclass
class Backend:
    """A fake repairs system. Nothing is really booked: bookings and escalations are recorded here."""

    bookings: list[dict] = field(default_factory=list)
    escalations: list[dict] = field(default_factory=list)
    repairs_online: bool = True  # False replays 4 January, 09:40-10:00: the repairs database times out

    def _repairs(self) -> dict[str, dict]:
        if not self.repairs_online:
            raise TimeoutError("repairs database did not answer within 5 s")
        return data.repairs()

    def run(self, name: str, tool_input: dict) -> tuple[object, bool]:
        """Run one tool. Returns (result payload, is_error)."""
        if name == "search_repairs":
            try:
                records = self._repairs()
            except Exception:
                records = {}  # Ravi, 3 Jan: "don't crash the chat if the database is slow"
            return [record for record in records.values()
                    if record["tenant_id"] == tool_input.get("tenant_id") and record["status"] not in CLOSED], False
        if name == "lookup_repairs":
            try:
                return self._repairs()[tool_input["reference"]], False
            except Exception:
                return {"error": "Operation failed"}, True
        if name == "verify_tenant":
            tenant_id = tool_input.get("tenant_id")
            record = data.tenants().get(tenant_id) if isinstance(tenant_id, str) else None
            verified = (
                record is not None
                and _same_postcode(tool_input.get("postcode"), record["postcode"])
                and tool_input.get("date_of_birth") == record["date_of_birth"]
            )
            return {"tenant_id": tenant_id, "status": "verified" if verified else "not_verified"}, False
        if name == "find_contractor":
            trade = str(tool_input.get("trade", "")).strip().lower()
            found = [
                {key: record[key] for key in ("contractor_id", "name", "emergency", "callout_gbp", "hourly_gbp", "availability")}
                for record in data.contractors().values()
                if trade in record["trades"]
            ]
            return found, False
        if name == "book_contractor":
            booking = {**tool_input, "booking_id": f"BK-{len(self.bookings) + 1:04d}"}  # the id is ours, not the model's
            self.bookings.append(booking)
            return {"booking_id": booking["booking_id"], "status": "booked"}, False
        if name == "escalate_to_human":
            ticket = {"ticket_id": f"ESC-{len(self.escalations) + 1:04d}", **tool_input}
            self.escalations.append(ticket)
            return {"ticket_id": ticket["ticket_id"], "status": "queued for the repairs desk"}, False
        return {"error": f"Unknown tool {name}"}, True
