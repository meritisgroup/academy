"""Repair bookings in the chat, first version: Hugo's prototype with four tools.

Lab 4 closes every tool_use with its tool_result in one message (step 1), turns failures into results the model can
act on (step 2), takes the customer from the session and makes the tools strict (step 3), and holds a late
cancellation for a person and bounds the loop (step 4). The Ledger (the workshop calendar) is given and correct.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import anthropic

from . import data
from .config import Config, cost_usd

WORKSHOPS = ["canal-street", "old-market", "riverside"]
SERVICES = [
    "Safety check",
    "Puncture repair",
    "Brake service (both wheels)",
    "Gear tune",
    "Full service",
    "E-bike full service",
    "Cargo bike full service",
]
FREE_CANCELLATION = timedelta(hours=24)  # Bram's rule: 24 hours or less before the slot costs a fee
CANCELLATION_FEE_GBP = 15

# TODO step 3: no customer_id in any schema (the account comes from the Session); "strict": True on every tool,
#   "additionalProperties": False and every property in "required"; a description that says when to use the tool
#   ("Use it when..."), and enums for the workshop and the service.
TOOLS = [
    {
        "name": "list_bikes",
        "description": "Lists bikes.",
        "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]},
    },
    {
        "name": "find_slots",
        "description": "Finds slots.",
        "input_schema": {"type": "object", "properties": {"workshop": {"type": "string"}, "date": {"type": "string"}},
                         "required": ["workshop", "date"]},
    },
    {
        "name": "book_repair",
        "description": "Books a repair.",
        "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string"}, "slot_id": {"type": "string"},
                                                          "bike_id": {"type": "string"}, "service": {"type": "string"}},
                         "required": ["customer_id", "slot_id", "bike_id", "service"]},
    },
    {
        "name": "cancel_booking",
        "description": "Cancels a booking.",
        "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string"}, "booking_id": {"type": "string"}},
                         "required": ["customer_id", "booking_id"]},
    },
]

SYSTEM = """You book repairs in the website chat of Larkspur Cycles. Ask the customer for their account number \
(LC-xxxx) and use it as customer_id. Now: {now} (UK time). Workshops: canal-street, old-market, riverside. \
Services: {services}."""


class ToolError(Exception):
    """A business error the model can act on: the message says what went wrong and what to do next."""


@dataclass
class Session:
    """Who is signed in, and when. Comes from the website's login, never from the chat."""

    customer_id: str
    now: datetime


@dataclass
class ToolResult:
    content: str
    is_error: bool = False


@dataclass
class Approval:
    tool: str
    tool_input: dict
    customer_id: str


@dataclass
class ApprovalQueue:
    """Requests a person must decide on (Bram's team at the counter)."""

    items: list[Approval] = field(default_factory=list)


@dataclass
class BookingResult:
    status: str  # "done" | "pending_approval" | "handed_over"
    reason: str = ""  # handed_over: "turn_limit" | "refusal" | "max_tokens" | "stop_reason:<reason>"
    text: str = ""  # shown to the customer when status is done or pending_approval
    turns: int = 0  # model calls made
    tool_calls: list[tuple[str, dict, ToolResult]] = field(default_factory=list)
    request_id: str | None = None
    cost_usd: float = 0.0


class Ledger:
    """The workshop calendar and its bookings, in memory. Its methods raise ToolError for what the model can fix."""

    def __init__(self, slots: list[dict], bookings: list[dict]):
        self.slots = {slot["slot_id"]: dict(slot) for slot in slots}
        self.bookings = {booking["booking_id"]: dict(booking) for booking in bookings}
        self._next_id = 2001

    @classmethod
    def from_data(cls) -> "Ledger":
        calendar = data.workshop_slots()
        return cls(calendar["slots"], calendar["bookings"])

    def _free(self, workshop: str, after: str = "") -> list[dict]:
        return [
            {"slot_id": slot["slot_id"], "start": slot["start"]}
            for slot in sorted(self.slots.values(), key=lambda slot: slot["start"])
            if slot["workshop"] == workshop and not slot["booked"] and slot["start"] > after
        ]

    def list_bikes(self, customer_id: str) -> list[dict]:
        return list(data.customers()[customer_id]["bikes"])

    def find_slots(self, workshop: str, date: str) -> dict:
        if workshop not in WORKSHOPS:
            raise ToolError(f"unknown workshop {workshop!r}; the workshops are {', '.join(WORKSHOPS)}")
        try:
            day = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            raise ToolError(f"the date {date!r} is not YYYY-MM-DD; write it like 2027-03-17") from None
        free = [slot for slot in self._free(workshop) if slot["start"][:10] == day.isoformat()]
        if free:
            return {"workshop": workshop, "date": date, "free": free}
        upcoming = self._free(workshop, after=day.isoformat() + "T23:59")[:3]
        return {"workshop": workshop, "date": date, "free": [], "next_free": upcoming}

    def book_repair(self, customer_id: str, slot_id: str, bike_id: str, service: str) -> dict:
        slot = self.slots.get(slot_id)
        if slot is None:
            raise ToolError(f"there is no slot {slot_id!r}; call find_slots and book a slot_id it returned")
        if slot["booked"]:
            upcoming = ", ".join(free["slot_id"] for free in self._free(slot["workshop"], after=slot["start"])[:3])
            upcoming = upcoming or "none in the calendar"
            raise ToolError(f"slot {slot_id} at {slot['workshop']} is taken; the next free slots there are {upcoming}")
        bikes = [bike["bike_id"] for bike in data.customers()[customer_id]["bikes"]]
        if bike_id not in bikes:
            raise ToolError(f"bike {bike_id!r} is not on this customer's account; their bikes are {', '.join(bikes) or 'none'}")
        if service not in SERVICES:
            raise ToolError(f"unknown service {service!r}; the services are {', '.join(SERVICES)}")
        booking_id = f"B-{self._next_id}"
        self._next_id += 1
        slot["booked"] = True
        self.bookings[booking_id] = {"booking_id": booking_id, "account_id": customer_id, "slot_id": slot_id,
                                     "bike_id": bike_id, "service": service}
        return {"booking_id": booking_id, "slot_id": slot_id, "start": slot["start"], "bike_id": bike_id, "service": service}

    def cancel_booking(self, customer_id: str, booking_id: str) -> dict:
        booking = self.bookings.get(booking_id)
        if booking is None or booking["account_id"] != customer_id:
            raise ToolError(f"there is no booking {booking_id!r} on this customer's account")
        del self.bookings[booking_id]
        self.slots[booking["slot_id"]]["booked"] = False
        return {"cancelled": booking_id, "slot_id": booking["slot_id"], "fee_gbp": 0}


class Policy:
    """What may run without a person."""

    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def check(self, tool: str, tool_input: dict, session: Session) -> str:
        # TODO step 4: "allow" for list_bikes, find_slots and book_repair. cancel_booking: "allow" only when the
        #   booking (its exact id in self.ledger.bookings) starts MORE than FREE_CANCELLATION after session.now,
        #   both times with a time zone. Anything else, or anything you cannot check (unknown tool, unknown or
        #   misspelled booking id, malformed input, a naive or missing time): "hold". Fail closed.
        raise NotImplementedError("Policy.check: step 4")


class BookingAssistant:
    """Books repairs for the signed-in customer with a tool loop."""

    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None,
                 ledger: Ledger | None = None, approvals: ApprovalQueue | None = None):
        self.config = config or Config()
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.ledger = ledger or Ledger.from_data()
        self.approvals = approvals or ApprovalQueue()
        self.policy = Policy(self.ledger)

    def request(self, session: Session, messages: list) -> dict:
        # TODO step 3: max_tokens from Config.booking_max_tokens; no tool_choice (any and tool are a 400 on
        #   Sonnet 5.5); a system prompt that never asks for an account number.
        return {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "system": SYSTEM.format(now=f"{session.now:%A %d %B %Y, %H:%M}", services=", ".join(SERVICES)),
            "tools": TOOLS,
            "tool_choice": {"type": "any"},  # Hugo: "so that it always checks the calendar"
            "output_config": {"effort": self.config.effort},
            "messages": messages,
        }

    def run_tool(self, name: str, tool_input: dict, session: Session) -> ToolResult:
        # TODO step 2: never raise. An unknown tool, an input that is not a dict or misses a field, a ToolError
        #   from the Ledger, any other exception: ToolResult("<name>: <what went wrong and what to do next>",
        #   is_error=True), no stack trace. A tool that works: ToolResult(json.dumps(output)).
        # TODO step 3: the account is session.customer_id; never read a customer_id from tool_input.
        # TODO step 4: ask self.policy.check first; "hold" -> append an Approval to self.approvals.items and return
        #   a result (not an error) saying a person will confirm; nothing is done.
        output = getattr(self.ledger, name)(**tool_input)  # Hugo's: customer_id comes from the model's input
        return ToolResult(json.dumps(output))

    def book(self, session: Session, text: str) -> BookingResult:
        # TODO step 1: send back the assistant turn as received, then ONE user message with one tool_result per
        #   tool_use (same tool_use_id, is_error from run_tool), results only, no text before them.
        # TODO step 4: at most Config.max_turns model calls, then BookingResult("handed_over", "turn_limit");
        #   refusal and max_tokens hand over too, without running any tool; end_turn is "done", or
        #   "pending_approval" if a request was held during this message.
        messages: list = [{"role": "user", "content": text}]
        result = BookingResult("done")
        while True:
            response = self.client.messages.create(**self.request(session, messages))
            result.turns += 1
            result.request_id = response._request_id
            result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
            if response.stop_reason != "tool_use":
                result.text = "".join(block.text for block in response.content if block.type == "text")
                return result
            block = next(block for block in response.content if block.type == "tool_use")  # the first one
            outcome = self.run_tool(block.name, block.input, session)
            result.tool_calls.append((block.name, block.input, outcome))
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": block.id, "content": outcome.content}]})
