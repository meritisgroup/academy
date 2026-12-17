"""Settings of the Verdanne Safety Desk. Override the models with environment variables."""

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
    primary_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_MODEL", "claude-sonnet-5-5"))
    cheap_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_CHEAP_MODEL", "claude-haiku-5-5"))
    effort: str = "low"
    max_tokens: int = 1024

    # Lab 1 settings
    batch_min_deadline_hours: float = 24  # a batch may run the full 24 h and expire: a deadline of at least 24 h, keep margin to resubmit
    sample_review_min_volume: float = 100  # reversible actions at or above this daily volume get a sampled review


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model) if isinstance(model, str) else None
    if price is None:
        # A model with no price is an error, never a free call: a typo or a new id must not win on cost.
        raise ValueError(f"model_unknown: no price for {model!r}")
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
