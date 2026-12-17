"""Settings of the Kestrel Repairs assistant. Override the models with environment variables."""

import os
from dataclasses import dataclass, field

# USD per million tokens, Claude API first-party rates (checked 2026-12-16). Haiku 5.5: prompts up to 100,000
# tokens; above that it is $0.50 / $2.50, and the Batches API halves each price.
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
}


@dataclass
class Config:
    model: str = field(default_factory=lambda: os.environ.get("KESTREL_MODEL", "claude-sonnet-5-5"))
    cheap_model: str = field(default_factory=lambda: os.environ.get("KESTREL_CHEAP_MODEL", "claude-haiku-5-5"))
    effort: str = "low"
    max_tokens: int = 1024

    # Lab 1 settings.
    booking_limit_gbp: float = 1500.0  # Kestrel's delegated limit for the assistant, per job
    max_turns: int = 8  # model calls per request: a safety net, not a stop condition

    # Lab 2 settings.
    role: str = "intake"  # which agent this is: it receives ROLE_TOOLS[role] and nothing else


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
