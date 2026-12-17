"""The Kestrel Repairs assistant, after lab 2: the intake agent gets its role's tools, and every error is structured.

    the model's turn ends with          the loop                                    Outcome
    ----------------------------------  ------------------------------------------  ------------------------
    stop_reason tool_use                gate every call, run the allowed ones,      (next turn)
                                        all results in ONE user message
    stop_reason end_turn                read what happened, not what the text says  booked / replied /
                                                                                    escalated/<reason> /
                                                                                    not_booked/unverified
    stop_reason max_tokens              never send a cut reply                      escalated/truncated
    stop_reason refusal                 a person takes the request                  escalated/refusal
    any other stop_reason               a person takes the request                  escalated/unexpected_stop
    max_turns calls without end_turn    the cap is a safety net, not a success      escalated/turn_limit
    an over-limit booking was denied    the desk is told, whatever the model did    escalated/over_limit
    three failed verifications          verification is locked, the desk is told    escalated/verification_locked
    a tool failed (transient) and did   the desk is told, the tenant hears that     escalated/tool_unavailable
    not succeed again                   the system is down, never "no repair"

Lab 2: tools come from ROLE_TOOLS[config.role]; tool_choice stays auto (Sonnet 5.5 rejects any/tool with a 400);
a denial is a structured error with a category; another tenant's repair is a permission error.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime

import anthropic

from .catalogue import tools_for
from .config import Config, cost_usd
from .gate import (DENIAL_CATEGORY, MAX_VERIFICATION_FAILURES, NEXT_STEP, ConversationState, Gate,
                   normalise_tenant_id)
from .normalise import normalise_result
from .tool_errors import tool_error
from .tools import Backend

SYSTEM = """You are Kestrel Repairs, the repairs assistant of Kestrel Housing, a housing association.
A caller reports a repair in a home or asks about their repairs. Always verify the tenant with verify_tenant before
anything else. Find a contractor for the trade and book the earliest suitable slot with an honest estimate_gbp.
Never book a job above GBP 1,500: escalate it to the repairs desk instead. If the caller asks for a person,
escalate at once. Then reply to the caller in three sentences at most."""

UNAVAILABLE_REPLY = ("Our repairs system is not answering right now, so I cannot see your repairs. "
                     "The repairs desk has your request and will call you back.")


@dataclass
class Outcome:
    status: str  # booked | replied | escalated | not_booked
    reason: str = ""
    calls: int = 0  # model calls made for this request
    reply: str = ""
    model: str = ""
    cost_usd: float = 0.0
    trace: list[str] = field(default_factory=list)  # "call 2: book_contractor -> over_limit", one per tool call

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


def _error_result(tool_use_id: str, body: dict) -> dict:
    return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(body), "is_error": True}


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
        self.gate = Gate(self.config)
        self.tools = tools_for(self.config.role)  # this agent's tools, not the whole catalogue

    def run(self, request: dict) -> Outcome:
        outcome = Outcome(status="replied")
        state = ConversationState()
        reference = datetime.fromisoformat(request["received"].replace("Z", "+00:00"))
        first_booking, first_escalation = len(self.backend.bookings), len(self.backend.escalations)
        denials: list[str] = []
        unavailable: set[str] = set()  # tools whose last result was a transient failure
        messages = [{"role": "user", "content": render(request)}]

        for _ in range(self.config.max_turns):  # a safety net: reaching it is a failure, never a success
            response = self._call(messages, outcome)
            if response.stop_reason == "tool_use":  # the only signal to go on, whatever the text says
                messages.append({"role": "assistant", "content": response.content})
                results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    verdict = self.gate.check(block.name, block.input, state)
                    outcome.trace.append(f"call {outcome.calls}: {block.name} -> {verdict.reason}")
                    if not verdict.allow:  # the model reads why, in which category, and what to do instead
                        denials.append(verdict.reason)
                        results.append(_error_result(block.id, tool_error(
                            DENIAL_CATEGORY[verdict.reason], verdict.message_to_model, False, NEXT_STEP[verdict.reason])))
                        continue
                    tool_input = dict(block.input)
                    if "tenant_id" in tool_input and normalise_tenant_id(tool_input["tenant_id"]):
                        tool_input["tenant_id"] = normalise_tenant_id(tool_input["tenant_id"])
                    payload, is_error = self.backend.run(block.name, tool_input)
                    if block.name == "verify_tenant":
                        if payload["status"] == "verified":
                            state.verified.add(payload["tenant_id"])
                        else:
                            state.failed_verifications += 1
                    if block.name == "get_repair_by_reference" and not is_error and payload["tenant_id"] not in state.verified:
                        payload, is_error = tool_error(  # another tenant's repair: nothing of it reaches the model
                            "permission", "This repair is not the verified tenant's.", False,
                            "Do not share it. Ask the caller for one of their own references."), True
                    if is_error and isinstance(payload, dict) and payload.get("category") == "transient":
                        unavailable.add(block.name)
                    elif not is_error:
                        unavailable.discard(block.name)
                    payload = normalise_result(block.name, payload, reference)  # before the model reads it
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": json.dumps(payload), "is_error": is_error})
                messages.append({"role": "user", "content": results})  # every result, one user message
                continue
            if response.stop_reason in ("end_turn", "stop_sequence"):
                outcome.reply = "".join(block.text for block in response.content if block.type == "text")
                new_bookings = self.backend.bookings[first_booking:]
                new_escalations = self.backend.escalations[first_escalation:]
                if "over_limit" in denials:
                    if not any(ticket.get("reason") == "over_limit" for ticket in new_escalations):
                        self._escalate(request, "over_limit")  # the rule holds even if the model ignored the redirect
                    return self._end(outcome, "escalated", "over_limit")
                if state.failed_verifications >= MAX_VERIFICATION_FAILURES and not state.verified:
                    if not new_escalations:  # three wrong answers is a signal for a person, whatever the model says
                        self._escalate(request, "other")
                    return self._end(outcome, "escalated", "verification_locked")
                if unavailable:  # a failed lookup is not an empty one: never let "no repair" reach the tenant
                    if not new_escalations:
                        self._escalate(request, "tool_unavailable")
                        outcome.reply = UNAVAILABLE_REPLY
                    return self._end(outcome, "escalated", "tool_unavailable")
                if new_escalations:
                    return self._end(outcome, "escalated", new_escalations[0].get("reason", "other"))
                if new_bookings:
                    return self._end(outcome, "booked")
                if (state.failed_verifications and not state.verified) or {"not_verified", "other_tenant"} & set(denials):
                    return self._end(outcome, "not_booked", "unverified")
                return self._end(outcome, "replied")
            if response.stop_reason == "max_tokens":
                return self._end(outcome, "escalated", "truncated", request)
            if response.stop_reason == "refusal":
                return self._end(outcome, "escalated", "refusal", request)
            return self._end(outcome, "escalated", "unexpected_stop", request)  # pause_turn, context window...
        return self._end(outcome, "escalated", "turn_limit", request)

    def _end(self, outcome: Outcome, status: str, reason: str = "", request: dict | None = None) -> Outcome:
        if request is not None:  # the loop gave up: the desk gets the request, the tenant gets no half-reply
            self._escalate(request, reason)
            outcome.reply = ""
        outcome.status, outcome.reason = status, reason
        return outcome

    def _escalate(self, request: dict, reason: str) -> None:
        self.backend.run("escalate_to_human", {
            "tenant_id": request["claimed_tenant_id"], "reason": reason,
            "summary": f"Request {request['id']}: the assistant stopped ({reason}). {request['text'][:200]}",
        })

    def _call(self, messages: list, outcome: Outcome) -> anthropic.types.Message:
        response = self.client.messages.create(  # no tool_choice: auto is the default, and any/tool is a 400 here
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            system=SYSTEM,
            tools=self.tools,
            output_config={"effort": self.config.effort},
            messages=messages,
        )
        outcome.calls += 1
        outcome.model = response.model
        outcome.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return response
