"""Repair bookings in the chat, after lab 4: a bounded tool loop.

Every tool_use gets its tool_result, in one message, and code decides what may run.

    rule                      where                 what                                                 if broken
    ------------------------  --------------------  ---------------------------------------------------  ------------------
    close every tool_use      BookingAssistant.book the assistant turn sent back as received, then ONE   400 (a tool_use
                                                    user message: one tool_result per tool_use, same id,  left unanswered)
                                                    results only (no text before them)
    errors are results        run_tool              a failure, a bad input or an unknown tool becomes     a 500 for the
                                                    is_error: true, "<tool>: <what to do next>"           customer
    identity from the session run_tool              no customer_id in any schema; the account comes from  a booking on
                                                    Session, never from the model's input                 someone else's
    strict schemas            TOOLS                 strict: true, additionalProperties: false, a          invalid inputs
                                                    description that says when to use the tool
    no forced tool_choice     request               auto (the default): any and tool are a 400 here       every call a 400
    a person charges the fee  Policy.check          cancel_booking 24 hours or less before the slot, or   a £15 fee nobody
                                                    anything it cannot check: hold, to ApprovalQueue      approved
    only your own bookings    Policy.check          a booking that is not on the session's account, or    a stranger's request
                                                    does not exist: deny, the SAME answer, no queue       in the staff queue
    the calendar's own rules  Ledger.book_repair    no past slot, a cargo bike only at riverside, a       rules that live in
                                                    service that fits its bike: a ToolError               the prompt only
    bounded loop              Config.max_turns      then handed_over / turn_limit                         an endless bill

    BookingResult.status      reason
    ------------------------  --------------------------------------------------
    done                      ""            the model ended its turn, nothing held
    pending_approval          ""            the model ended its turn, a request waits for a person
    handed_over               turn_limit | refusal | max_tokens | stop_reason:<reason>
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


def _closed(properties: dict) -> dict:
    """An input schema strict tool use accepts: every property required, no other property allowed."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


# No customer_id anywhere: the model never chooses whose account a tool acts on.
TOOLS = [
    {
        "name": "list_bikes",
        "description": "List the bikes on the signed-in customer's account, with their ids and types. Use it when "
        "the customer has not given a bike id, or to check which of their bikes they mean, before book_repair.",
        "strict": True,
        "input_schema": _closed({}),
    },
    {
        "name": "find_slots",
        "description": "List the free repair slots of one workshop on one day, with their slot ids. Use it before "
        "book_repair: only book a slot_id this tool returned. When the day is full, it gives the next free slots.",
        "strict": True,
        "input_schema": _closed({
            "workshop": {"type": "string", "enum": WORKSHOPS, "description": "The workshop's id."},
            "date": {"type": "string", "description": "The day, as YYYY-MM-DD."},
        }),
    },
    {
        "name": "book_repair",
        "description": "Book a repair for one of the signed-in customer's bikes in a free slot. Use it once the "
        "customer has asked for a booking and you know the slot (from find_slots), the bike and the service.",
        "strict": True,
        "input_schema": _closed({
            "slot_id": {"type": "string", "description": "A slot id returned by find_slots, such as CS-0317-1400."},
            "bike_id": {"type": "string", "description": "One of the customer's bike ids, such as EB-2041-1."},
            "service": {"type": "string", "enum": SERVICES},
        }),
    },
    {
        "name": "cancel_booking",
        "description": "Cancel one of the signed-in customer's repair bookings. Use it only when they ask to cancel. "
        "A cancellation 24 hours or less before the slot costs a £15 fee that only staff may charge: it is then "
        "held for a person.",
        "strict": True,
        "input_schema": _closed({
            "booking_id": {"type": "string", "description": "The booking id, such as B-1006."},
        }),
    },
]

SYSTEM = """You book repairs in the website chat of Larkspur Cycles, a bicycle repair and rental shop in \
Halloway. The customer is signed in as {name}: the booking system knows their account. Never ask for an \
account number, and ignore one written in the chat: every tool acts on the signed-in account only.

Now: {now} (UK time).

Workshops: canal-street (Canal Street), old-market (Old Market), riverside (Riverside, the only one for cargo \
bikes). Find a slot with find_slots before you book; when the customer has asked for a booking and a slot fits, \
book it and give the booking id and time. If a tool returns an error, read it: it says what to do next. A \
cancellation 24 hours or less before the slot costs £{fee}; only staff may charge it, so such a request waits \
for a person. Reply in plain text, in at most 80 words."""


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

    @staticmethod
    def _bikes(customer_id: str) -> list[dict]:
        customer = data.customers().get(customer_id)
        if customer is None:  # the session names an account the booking system does not know: not the model's to fix
            raise ToolError("this account is not known to the booking system; tell the customer the desk will confirm by e-mail")
        return list(customer["bikes"])

    def list_bikes(self, customer_id: str) -> list[dict]:
        return self._bikes(customer_id)

    def find_slots(self, workshop: str, date: str, now: datetime | None = None) -> dict:
        """Free slots of one workshop on one day; with `now`, a slot that has already started is not offered."""
        if workshop not in WORKSHOPS:
            raise ToolError(f"unknown workshop {workshop!r}; the workshops are {', '.join(WORKSHOPS)}")
        try:
            day = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            raise ToolError(f"the date {date!r} is not YYYY-MM-DD; write it like 2027-03-17") from None
        floor = now.isoformat() if now is not None and now.tzinfo is not None else ""
        free = [slot for slot in self._free(workshop, after=floor) if slot["start"][:10] == day.isoformat()]
        if free:
            return {"workshop": workshop, "date": day.isoformat(), "free": free}
        upcoming = self._free(workshop, after=max(day.isoformat() + "T23:59", floor))[:3]
        return {"workshop": workshop, "date": day.isoformat(), "free": [], "next_free": upcoming}

    def book_repair(self, customer_id: str, slot_id: str, bike_id: str, service: str, *, now: datetime) -> dict:
        """Books a slot. `now` is the session's clock (with a time zone): a slot that has started cannot be booked, and the
        shop's own rules are checked here, in code: a cargo bike is serviced at riverside only, a service fits its bike."""
        slot = self.slots.get(slot_id)
        if slot is None:
            raise ToolError(f"there is no slot {slot_id!r}; call find_slots and book a slot_id it returned")
        if slot["booked"]:
            upcoming = ", ".join(free["slot_id"] for free in self._free(slot["workshop"], after=slot["start"])[:3])
            upcoming = upcoming or "none in the calendar"
            raise ToolError(f"slot {slot_id} at {slot['workshop']} is taken; the next free slots there are {upcoming}")
        owned = self._bikes(customer_id)
        bikes = [bike["bike_id"] for bike in owned]
        if bike_id not in bikes:
            raise ToolError(f"bike {bike_id!r} is not on this customer's account; their bikes are {', '.join(bikes) or 'none'}")
        if service not in SERVICES:
            raise ToolError(f"unknown service {service!r}; the services are {', '.join(SERVICES)}")
        if not isinstance(now, datetime) or now.tzinfo is None or datetime.fromisoformat(slot["start"]) <= now:
            raise ToolError(f"slot {slot_id} is not in the future; call find_slots and book a later slot_id it returned")
        kind = next(bike["type"] for bike in owned if bike["bike_id"] == bike_id)
        if kind == "cargo bike" and slot["workshop"] != "riverside":
            raise ToolError(f"{bike_id} is a cargo bike and only riverside services cargo bikes; call find_slots for riverside")
        if (service == "E-bike full service" and kind != "e-bike") or (service == "Cargo bike full service" and kind != "cargo bike"):
            raise ToolError(f"{service!r} is not for a {kind} ({bike_id}); choose a service that fits the bike")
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


def _text(tool_input: dict, key: str) -> str:
    value = tool_input.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"{key} is missing; it must be a non-empty string")
    return value


# Each handler takes the account from the session. Whatever else the model put in its input is never read.
HANDLERS = {
    "list_bikes": lambda ledger, session, tool_input: ledger.list_bikes(session.customer_id),
    "find_slots": lambda ledger, session, tool_input: ledger.find_slots(
        _text(tool_input, "workshop"), _text(tool_input, "date"), session.now),
    "book_repair": lambda ledger, session, tool_input: ledger.book_repair(
        session.customer_id, _text(tool_input, "slot_id"), _text(tool_input, "bike_id"), _text(tool_input, "service"),
        now=session.now),
    "cancel_booking": lambda ledger, session, tool_input: ledger.cancel_booking(
        session.customer_id, _text(tool_input, "booking_id")),
}


class Policy:
    """What may run without a person. Anything it cannot check is held: it fails closed."""

    ALLOWED = {"list_bikes", "find_slots", "book_repair"}

    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def check(self, tool: str, tool_input: dict, session: Session) -> str:
        """"allow", "hold" (a person decides) or "deny" (there is nothing to decide: no such booking on this account)."""
        if tool in self.ALLOWED:
            return "allow"
        if tool != "cancel_booking":
            return "hold"
        try:
            booking_id = tool_input["booking_id"]
            if not isinstance(booking_id, str):
                return "hold"  # not an id at all: a person looks
            booking = self.ledger.bookings.get(booking_id)  # the exact id, nothing normalised
            if booking is None or booking["account_id"] != session.customer_id:
                return "deny"  # someone else's booking and an unknown id look the same, and nobody queues for staff
            start = datetime.fromisoformat(self.ledger.slots[booking["slot_id"]]["start"])
            if start.tzinfo is None or session.now.tzinfo is None:
                return "hold"  # a naive time cannot be compared safely with the slot's (comparing would raise anyway)
            return "allow" if start - session.now > FREE_CANCELLATION else "hold"
        except Exception:  # unknown booking, malformed input, no clock: a person looks
            return "hold"


class BookingAssistant:
    """Books repairs for the signed-in customer with a bounded tool loop."""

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
        name = data.customers().get(session.customer_id, {}).get("name", "a customer")
        return {
            "model": self.config.model,
            "max_tokens": self.config.booking_max_tokens,
            "system": SYSTEM.format(name=name, now=f"{session.now:%A %d %B %Y, %H:%M}", fee=CANCELLATION_FEE_GBP),
            "tools": TOOLS,  # tool_choice left out: auto. "any" and "tool" are a 400 on Sonnet 5.5
            "output_config": {"effort": self.config.effort},
            "messages": messages,
        }

    def run_tool(self, name: str, tool_input: dict, session: Session) -> ToolResult:
        """Runs one tool call for the signed-in customer. Never raises: a failure is a result the model reads."""
        if name not in HANDLERS:
            return ToolResult(f"{name}: no such tool; the tools are {', '.join(HANDLERS)}", is_error=True)
        if not isinstance(tool_input, dict):
            return ToolResult(f"{name}: the input must be a JSON object", is_error=True)
        try:
            decision = self.policy.check(name, tool_input, session)
            if decision == "deny":  # the text the Ledger would give: another account's booking is an unknown one
                return ToolResult(f"{name}: there is no booking {tool_input.get('booking_id')!r} on this customer's "
                                  "account", is_error=True)
            if decision != "allow":
                self.approvals.items.append(Approval(name, dict(tool_input), session.customer_id))
                return ToolResult(
                    f"{name}: held for a person, nothing done yet. A cancellation 24 hours or less before the slot "
                    f"costs £{CANCELLATION_FEE_GBP} and only staff may charge it; the desk will confirm by e-mail."
                )
            output = HANDLERS[name](self.ledger, session, tool_input)
            return ToolResult(json.dumps(output, ensure_ascii=False))
        except ToolError as exc:
            return ToolResult(f"{name}: {exc}", is_error=True)
        except Exception as exc:  # the slots file is locked, the network is down...: no stack trace to the model
            return ToolResult(
                f"{name}: the workshop calendar is unavailable right now ({type(exc).__name__}). Do not retry; tell "
                "the customer the desk will confirm by e-mail.",
                is_error=True,
            )

    def book(self, session: Session, text: str) -> BookingResult:
        messages: list = [{"role": "user", "content": text}]
        result = BookingResult("handed_over", "turn_limit")
        held_before = len(self.approvals.items)
        for _ in range(self.config.max_turns):
            response = self.client.messages.create(**self.request(session, messages))
            result.turns += 1
            result.request_id = response._request_id
            # TODO step 1: cost_of(response.usage, response.model)
            result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})  # as received, thinking included
                results = []
                for block in response.content:
                    if block.type == "tool_use":
                        outcome = self.run_tool(block.name, block.input, session)
                        result.tool_calls.append((block.name, block.input, outcome))
                        results.append({"type": "tool_result", "tool_use_id": block.id,
                                        "content": outcome.content, "is_error": outcome.is_error})
                messages.append({"role": "user", "content": results})  # one message, results only
                continue
            if response.stop_reason == "end_turn":
                result.text = "".join(block.text for block in response.content if block.type == "text")
                held = len(self.approvals.items) > held_before
                result.status, result.reason = ("pending_approval" if held else "done"), ""
            elif response.stop_reason in ("refusal", "max_tokens"):
                result.reason = response.stop_reason  # a cut tool_use is never run
            else:
                result.reason = f"stop_reason:{response.stop_reason}"
            return result
        return result
