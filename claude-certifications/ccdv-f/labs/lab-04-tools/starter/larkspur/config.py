"""Settings of the Larkspur desk assistant. Override the models with environment variables."""

import os
from dataclasses import dataclass, field

# USD per million tokens, Claude API first-party rates (checked 2026-12-16).
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
}


@dataclass
class Config:
    model: str = field(default_factory=lambda: os.environ.get("LARKSPUR_MODEL", "claude-sonnet-5-5"))
    cheap_model: str = field(default_factory=lambda: os.environ.get("LARKSPUR_CHEAP_MODEL", "claude-haiku-5-5"))
    effort: str = "low"
    max_tokens: int = 512

    # Lab 1 settings
    max_retries: int = 2  # SDK retries per message (the SDK's default is 2)
    timeout_s: float = 30.0  # per HTTP request (the SDK's default is 10 minutes: too long for a chat)
    retry_max_tokens: int = 2048  # budget for the one regeneration of a reply cut by max_tokens

    # Lab 2 settings
    answer_max_tokens: int = 1024  # a policy answer: short (if you turn thinking on, its tokens count against this budget)

    # Lab 3 settings
    triage_max_tokens: int = 1024  # one small JSON object (plus the thinking tokens, if you turn thinking on)

    # Lab 4 settings
    max_turns: int = 8  # model calls per customer message in the tool loop; then a person takes over
    booking_max_tokens: int = 2048  # one turn of the tool loop: tool calls or the reply (plus thinking, if you turn it on)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
