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

    # Lab 1 settings
    max_retries: int = 2  # SDK retries per model
    timeout_s: float = 60.0  # per HTTP request
    retry_max_tokens: int = 4096  # budget for the one retry of a truncated reply
    max_turns: int = 8  # model calls per ticket
    breaker_threshold: int = 3  # consecutive unavailable tickets before the circuit opens
    breaker_cooldown_s: float = 60.0  # time the circuit stays open before a probe

    # Lab 2 settings
    prompt_stable: str = "v1"  # file in fernbrook/prompts/, the version everyone falls back to
    prompt_candidate: str = "v2"  # the version being rolled out
    rollout_percent: int = 10  # share of accounts on the candidate, 0-100
    kill_switch: bool = False  # True: everyone on the stable version
    # JSON file {"rollout_percent": .., "kill_switch": ..} read for every ticket; overrides the two above
    rollout_file: str | None = field(default_factory=lambda: os.environ.get("FERNBROOK_ROLLOUT_FILE"))

    # Lab 3 settings
    # True: the ticket span also carries the subject, body and reply, e-mail addresses redacted. Off by default.
    trace_content: bool = field(default_factory=lambda: os.environ.get("FERNBROOK_TRACE_CONTENT") == "1")

    # Lab 4 settings (not used yet)
    # Not the model under test: a judge tends to prefer replies that read like its own.
    judge_model: str = field(default_factory=lambda: os.environ.get("FERNBROOK_JUDGE_MODEL", "claude-haiku-5-5"))
    judge_min_kappa: float = 0.6  # agreement with human labels, beyond chance, before the judge may block a release
    judge_max_position_bias: float = 0.1  # share of pairs whose winner changes when the two replies swap places


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
