"""Settings of the Fernbrook support agent. Override the models with environment variables."""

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
    primary_model: str = field(default_factory=lambda: os.environ.get("FERNBROOK_MODEL", "claude-sonnet-5-5"))
    fallback_model: str = field(default_factory=lambda: os.environ.get("FERNBROOK_FALLBACK_MODEL", "claude-haiku-5-5"))
    effort: str = "low"
    max_tokens: int = 1024

    # Lab 1 settings: declared, but the agent does not use them yet.
    max_retries: int = 2  # SDK retries per model
    timeout_s: float = 60.0  # per HTTP request
    retry_max_tokens: int = 4096  # budget for the one retry of a truncated reply
    max_turns: int = 8  # model calls per ticket
    breaker_threshold: int = 3  # consecutive unavailable tickets before the circuit opens
    breaker_cooldown_s: float = 60.0  # time the circuit stays open before a probe


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
