"""The Fernbrook support agent, first version: it works on a good day.

It reads a ticket, looks things up with its tools, and replies to the customer.
Lab 1 makes it survive a bad day.
"""

import time
from dataclasses import dataclass
from typing import Callable

import anthropic

from .config import Config, cost_usd
from .tools import TOOLS, Outbox, run_tool

SYSTEM = """You are the customer support agent of Fernbrook Logistics, a freight company.
Answer the customer's ticket. Look up their account and the knowledge base before answering;
never invent a date, a price or a policy. Write a short plain-text reply (150 words at most),
then sign "Fernbrook Support"."""


@dataclass
class Result:
    status: str  # "replied" | "escalated" | "deferred" | "failed" | "halted"
    reason: str = ""
    reply: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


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
        self.client = client or anthropic.Anthropic()
        self.config = config or Config()
        self.outbox = outbox or Outbox()
        self.sleep = sleep
        self.clock = clock  # not used yet

    def handle(self, ticket: dict) -> Result:
        result = Result(status="replied")
        messages = [{"role": "user", "content": render(ticket)}]
        while True:
            response = self._call_model(messages)
            result.model = response.model
            result.input_tokens += response.usage.input_tokens
            result.output_tokens += response.usage.output_tokens
            result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        output, is_error = run_tool(block.name, block.input, self.outbox)
                        tool_results.append(
                            {"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error}
                        )
                messages.append({"role": "user", "content": tool_results})
                continue

            result.reply = "".join(block.text for block in response.content if block.type == "text")
            self.outbox.send(ticket["from"], f"Re: {ticket['subject']}", result.reply)
            return result

    def _call_model(self, messages: list) -> anthropic.types.Message:
        # Be robust: if anything goes wrong, wait and try again.
        for attempt in range(5):
            try:
                return self.client.messages.create(
                    model=self.config.primary_model,
                    max_tokens=self.config.max_tokens,
                    system=SYSTEM,
                    tools=TOOLS,
                    output_config={"effort": self.config.effort},
                    messages=messages,
                )
            except Exception as exc:
                print(f"attempt {attempt + 1} failed: {exc!r}; retrying")
                self.sleep(2)
        raise RuntimeError("model unavailable")
