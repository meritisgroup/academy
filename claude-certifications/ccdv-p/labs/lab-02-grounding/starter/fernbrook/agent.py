"""The Fernbrook support agent, after lab 1: it survives a bad day.

Every way a call can end is classified, and each class has its own handling:

    outcome                         handling                                  Result
    ------------------------------  ----------------------------------------  ----------------------------
    end_turn                        send the reply                            replied
    tool_use                        run the tools, call again (bounded)       ... / escalated:turn_limit
    max_tokens                      never send; regenerate once, bigger       ... / escalated:truncated
    refusal                         never retry; a human takes the ticket     escalated:refusal:<category>
    model_context_window_exceeded   a human takes the ticket                  escalated:context_window
    429 spend limit                 stop everything until someone acts        halted:spend_limit
    429 rate limit                  SDK backs off; then defer the ticket      deferred:rate_limited
    529 / 5xx / timeout / network   SDK retries; then the fallback model      ... / deferred:unavailable
    other 4xx                       our request is wrong: no retry, alert     failed:client_error
    repeated outages                circuit opens: no call at all             deferred:circuit_open
"""

import time
from dataclasses import dataclass, field
from typing import Callable

import anthropic

from .config import Config, cost_usd
from .resilience import CircuitBreaker
from .tools import TOOLS, Outbox, run_tool

SYSTEM = """You are the customer support agent of Fernbrook Logistics, a freight company.
Answer the customer's ticket. Look up their account and the knowledge base before answering;
never invent a date, a price or a policy. Write a short plain-text reply (150 words at most),
then sign "Fernbrook Support"."""

# Worth retrying on the other model: the service, not the request, is the problem.
UNAVAILABLE = (anthropic.InternalServerError, anthropic.APIConnectionError)  # 5xx incl. 529; timeouts


@dataclass
class Result:
    status: str  # "replied" | "escalated" | "deferred" | "failed" | "halted"
    reason: str = ""
    reply: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    prompt_version: str = ""  # lab 2: which prompt produced this result
    citations: list[str] = field(default_factory=list)  # lab 2: sources the reply cites, e.g. "kb/delays"


class Outcome(Exception):
    """Ends the handling of a ticket without a reply."""

    def __init__(self, status: str, reason: str):
        super().__init__(f"{status}:{reason}")
        self.status = status
        self.reason = reason


class Unavailable(Exception):
    """Both models failed for a reason the SDK already retried."""


def render(ticket: dict) -> str:
    return (
        f"Ticket {ticket['id']} from {ticket['from']} (account {ticket['account_id']})\n"
        f"Subject: {ticket['subject']}\n\n{ticket['body']}"
    )


class SupportAgent:
    def __init__(
        self,
        client: anthropic.Anthropic | None = None,
        config: Config | None = None,
        outbox: Outbox | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.config = config or Config()
        # One retry policy, the SDK's: it honours retry-after and backs off with jitter.
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.outbox = outbox or Outbox()
        self.sleep = sleep  # no longer needed: the SDK waits between retries
        self.breaker = CircuitBreaker(self.config.breaker_threshold, self.config.breaker_cooldown_s, clock)
        self.halted = False

    def handle(self, ticket: dict) -> Result:
        result = Result(status="replied")
        try:
            result.reply = self._converse(ticket, result)
        except Outcome as outcome:
            result.status, result.reason = outcome.status, outcome.reason
            return result
        self.outbox.send(ticket["from"], f"Re: {ticket['subject']}", result.reply)
        return result

    def _converse(self, ticket: dict, result: Result) -> str:
        messages = [{"role": "user", "content": render(ticket)}]
        max_tokens = self.config.max_tokens
        for _ in range(self.config.max_turns):
            response = self._call(messages, max_tokens, result)

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": self._run_tools(response)})
                continue
            if response.stop_reason == "max_tokens":
                # The content is cut mid-sentence: never send it. Regenerate once with more room.
                if max_tokens >= self.config.retry_max_tokens:
                    raise Outcome("escalated", "truncated")
                max_tokens = self.config.retry_max_tokens
                continue
            if response.stop_reason == "refusal":
                # Retrying repeats the refusal at full price: a human decides.
                category = response.stop_details.category if response.stop_details else None
                raise Outcome("escalated", f"refusal:{category or 'unspecified'}")
            if response.stop_reason == "model_context_window_exceeded":
                raise Outcome("escalated", "context_window")
            if response.stop_reason in ("end_turn", "stop_sequence"):
                return "".join(block.text for block in response.content if block.type == "text")
            raise Outcome("escalated", f"stop_reason:{response.stop_reason}")
        raise Outcome("escalated", "turn_limit")

    def _run_tools(self, response: anthropic.types.Message) -> list[dict]:
        results = []
        for block in response.content:
            if block.type == "tool_use":
                output, is_error = run_tool(block.name, block.input, self.outbox)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error})
        return results  # all results in one user message, so parallel tool calls keep working

    def _call(self, messages: list, max_tokens: int, result: Result) -> anthropic.types.Message:
        if self.halted:
            raise Outcome("halted", "spend_limit")
        if not self.breaker.allow():
            raise Outcome("deferred", "circuit_open")
        try:
            response = self._call_with_fallback(messages, max_tokens)
        except anthropic.EnforcedSpendLimitReachedError:  # a subclass of RateLimitError: catch it first
            self.halted = True
            raise Outcome("halted", "spend_limit")
        except anthropic.RateLimitError:  # backpressure on us, not an outage: the breaker does not count it
            raise Outcome("deferred", "rate_limited")
        except Unavailable:
            self.breaker.record_failure()
            raise Outcome("deferred", "unavailable")
        except anthropic.APIStatusError:  # remaining 4xx: the request itself is wrong
            raise Outcome("failed", "client_error")
        self.breaker.record_success()

        result.model = response.model
        result.input_tokens += response.usage.input_tokens
        result.output_tokens += response.usage.output_tokens
        result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return response

    def _call_with_fallback(self, messages: list, max_tokens: int) -> anthropic.types.Message:
        error = None
        for model in (self.config.primary_model, self.config.fallback_model):
            try:
                return self.client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=SYSTEM,
                    tools=TOOLS,
                    output_config={"effort": self.config.effort},
                    messages=messages,
                )
            except UNAVAILABLE as exc:
                error = exc
        raise Unavailable() from error
