"""The intake agent's tools, on a fake repairs backend: bookings and escalations land in lists.

    tool                           the backend answers                     when it cannot
    -----------------------------  --------------------------------------  -----------------------------------------
    find_open_repairs_for_tenant   {"open_repairs": [...]}, maybe empty    transient, retryable (never an empty list)
    get_repair_by_reference        one repair, useful fields only          validation (unknown or malformed reference),
                                                                           transient (database down)
"""

import re
import unicodedata
from dataclasses import dataclass, field

from . import data
from .catalogue import tools_for
from .tool_errors import tool_error

TOOLS = tools_for("intake")
CLOSED = {"completed", "cancelled"}
OPEN_FIELDS = ("reference", "trade", "status", "appointment", "summary")  # what the next step needs, nothing internal
REFERENCE_FIELDS = ("reference", "tenant_id", "trade", "status", "contractor_id", "appointment", "summary")
REFERENCE = re.compile(r"RR-[0-9]{5}")


def normalise_reference(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = unicodedata.normalize("NFKC", value).strip().upper()
    return text if REFERENCE.fullmatch(text) else None


def _same_postcode(a: object, b: str) -> bool:
    return isinstance(a, str) and a.replace(" ", "").upper() == b.replace(" ", "").upper()


def _unavailable() -> dict:
    return tool_error("transient", "The repairs system did not answer: the tenant's repairs are unknown, not empty.", True,
                      "Try once more. If it fails again, call escalate_to_human with reason tool_unavailable, and "
                      "never tell the tenant that they have no repair.")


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
        if name == "verify_tenant":
            tenant_id = tool_input.get("tenant_id")
            record = data.tenants().get(tenant_id) if isinstance(tenant_id, str) else None
            verified = (
                record is not None
                and _same_postcode(tool_input.get("postcode"), record["postcode"])
                and tool_input.get("date_of_birth") == record["date_of_birth"]
            )
            return {"tenant_id": tenant_id, "status": "verified" if verified else "not_verified"}, False
        if name == "find_open_repairs_for_tenant":
            try:
                records = self._repairs()
            except TimeoutError:
                return _unavailable(), True
            found = [{key: record[key] for key in OPEN_FIELDS} for record in records.values()
                     if record["tenant_id"] == tool_input.get("tenant_id") and record["status"] not in CLOSED]
            return {"tenant_id": tool_input.get("tenant_id"), "open_repairs": found}, False  # [] is an answer
        if name == "get_repair_by_reference":
            reference = normalise_reference(tool_input.get("reference"))
            if reference is None:
                return tool_error("validation", "A reference is RR- and five digits, for example RR-30418.", False,
                                  "Ask the tenant to read the reference from their letter or text message."), True
            try:
                record = self._repairs().get(reference)
            except TimeoutError:
                return _unavailable(), True
            if record is None:
                return tool_error("validation", f"There is no repair {reference}.", False,
                                  "Check the reference with the tenant, or use find_open_repairs_for_tenant."), True
            return {key: record[key] for key in REFERENCE_FIELDS}, False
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
        return tool_error("validation", f"Unknown tool {name}.", False, "Use one of the tools you were given."), True
