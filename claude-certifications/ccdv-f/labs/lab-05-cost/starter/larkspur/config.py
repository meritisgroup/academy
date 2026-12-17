"""Settings of the Larkspur desk assistant. Override the models with environment variables."""

import os
from dataclasses import dataclass, field

# USD per million tokens, Claude API first-party rates (https://platform.claude.com/docs/en/about-claude/pricing,
# checked 2026-12-17). "cache_read" is the price of a cache hit: 0.05x the input price on Sonnet 5.5 and Opus 5.5,
# 0.1x on Haiku 5.5. Haiku 5.5 prompts over 100,000 tokens are priced higher; no Larkspur request comes near that.
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20},
}
CACHE_WRITE_5M = 1.25  # a write to the 5-minute cache costs 1.25x the input price
CACHE_WRITE_1H = 2.0  # a write to the 1-hour cache costs 2x the input price
BATCH_DISCOUNT = 0.5  # the Batches API bills every token at half price; it stacks with the cache multipliers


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

    # Lab 5 settings
    pass_threshold: float = 0.8  # step 2, unused so far: a model is good enough when EVERY slice scores at least this


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Lab 1's cost: the input_tokens field and the output. It misses every cache field (lab 5, step 1)."""
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
