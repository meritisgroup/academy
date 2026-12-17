"""The Kestrel Repairs assistant, pilot version: it works on a good day.

It verifies the caller, finds a contractor and books it, with the rules written in the system prompt.
Lab 1 moves the rules that must hold every time into code, and drives the loop by stop_reason.
"""

import json
from dataclasses import dataclass, field

import anthropic

from .config import Config, cost_usd
from .tools import TOOLS, Backend

SYSTEM = """You are Kestrel Repairs, the repairs assistant of Kestrel Housing, a housing association.
A caller reports a repair in a home. Always verify the tenant with verify_tenant before booking anything.
Find a contractor for the trade and book the earliest suitable slot with an honest estimate_gbp.
Never book a job above GBP 1,500: escalate it to the repairs desk instead. If the caller asks for a person,
escalate at once. Then reply to the caller in three sentences at most."""

SAFETY_CAP = 25  # model calls per request, in case the model never says it is done


@dataclass
class Outcome:
    status: str  # booked | replied | escalated | not_booked
    reason: str = ""
    calls: int = 0  # model calls made for this request
    reply: str = ""
    model: str = ""
    cost_usd: float = 0.0
    trace: list[str] = field(default_factory=list)  # "call 1: verify_tenant", one per tool call

    @property
    def code(self) -> str:
        return f"{self.status}/{self.reason}" if self.reason else self.status


def render(request: dict) -> str:
    caller = request["caller"]
    return (
        f"Repair request {request['id']} by {request['channel']}, received {request['received']}.\n"
        f"The caller says they are tenant {request['claimed_tenant_id']}. Caller's details: name "
        f"{caller['name']}, postcode {caller['postcode']}, date of birth {caller['date_of_birth'] or 'not given'}.\n\n"
        f"{request['text']}"
    )


class Assistant:
    def __init__(
        self,
        client: anthropic.Anthropic | None = None,
        config: Config | None = None,
        backend: Backend | None = None,
    ):
        self.client = client or anthropic.Anthropic()
        self.config = config or Config()
        self.backend = backend or Backend()

    def run(self, request: dict) -> Outcome:
        outcome = Outcome(status="replied")
        first_booking = len(self.backend.bookings)
        messages = [{"role": "user", "content": render(request)}]

        while outcome.calls < SAFETY_CAP:
            response = self._call(messages, outcome)
            text = "".join(block.text for block in response.content if block.type == "text")
            if response.stop_reason != "tool_use" or "done" in text.lower() or "complete" in text.lower():
                outcome.reply = text
                break
            messages.append({"role": "assistant", "content": response.content})
            # One job at a time: take the tool call, run it, send its result.
            block = next(block for block in response.content if block.type == "tool_use")
            outcome.trace.append(f"call {outcome.calls}: {block.name}")
            payload, is_error = self.backend.run(block.name, block.input)
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(payload), "is_error": is_error}
            ]})

        if self.backend.bookings[first_booking:]:
            outcome.status = "booked"
        return outcome

    def _call(self, messages: list, outcome: Outcome) -> anthropic.types.Message:
        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            system=SYSTEM,
            tools=TOOLS,
            output_config={"effort": self.config.effort},
            messages=messages,
        )
        outcome.calls += 1
        outcome.model = response.model
        outcome.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return response
