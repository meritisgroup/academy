"""Settings of the Verdanne Safety Desk. Override the models with environment variables."""

import os
from dataclasses import dataclass, field

# USD per million tokens, Claude API first-party rates (checked 2026-12-16; cache rates checked 2026-12-17 on
# https://platform.claude.com/docs/en/about-claude/pricing). Haiku 5.5 rates are for prompts up to 100,000 tokens.
# Cache reads: 0.05x input on Sonnet 5.5 and Opus 5.5, 0.1x on Haiku 5.5 (pricing page, 2026-12-17).
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_write_5m": 2.50, "cache_read": 0.10},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_write_5m": 0.125, "cache_read": 0.01},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write_5m": 5.00, "cache_read": 0.20},
}

# Minimum cacheable prefix in tokens (prompt caching docs, checked 2026-12-17). A shorter prefix is not cached and
# the API says nothing: no error, cache_creation_input_tokens stays 0.
CACHE_MIN_TOKENS = {"claude-sonnet-5-5": 512, "claude-haiku-5-5": 512, "claude-opus-5-5": 512}


@dataclass
class Config:
    primary_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_MODEL", "claude-sonnet-5-5"))
    cheap_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_CHEAP_MODEL", "claude-haiku-5-5"))
    effort: str = "low"
    max_tokens: int = 1024

    # Lab 1 settings
    batch_min_deadline_hours: float = 24  # a batch may run the full 24 h and expire: a deadline of at least 24 h, keep margin to resubmit
    sample_review_min_volume: float = 100  # reversible actions at or above this daily volume get a sampled review

    # Lab 2 settings
    latency_percentile: float = 0.95  # the latency reported and used to break a cost tie (nearest rank)
    cache_min_tokens: dict[str, int] = field(default_factory=lambda: dict(CACHE_MIN_TOKENS))

    # Lab 3 settings
    worker_max_turns: int = 6  # model calls one worker may make before it stops, finished or not
    max_parallel_workers: int = 4  # workers run at the same time
    brief_max_chars: int = 1500  # a brief longer than this is a transcript in disguise
    brief_value_max_chars: int = 200  # one input value of a brief

    # Lab 4 settings
    headroom_target: float = 0.30  # spare capacity kept at the burst minute: limits are set to required / (1 - this)
    cache_ttl_minutes: float = 5  # default prompt-cache lifetime, refreshed each time the prefix is read
    batch_max_requests: int = 100_000  # requests per Message Batch (batch processing docs, checked 2026-12-17)
    max_retries: int = 2  # our own retries of a rate limit or a stream error; the SDK's are turned off
    retry_base_seconds: float = 0.5  # backoff when the response carries no retry-after header
    retry_max_seconds: float = 60  # never wait longer than this for one retry

    # Lab 5 settings
    judge_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_JUDGE_MODEL", "claude-haiku-5-5"))
    judge_effort: str = "medium"  # the judge thinks before its verdict; thinking counts against judge_max_tokens
    judge_max_tokens: int = 2048
    judge_min_agreement: float = 0.80  # share of Dr. Kaya's labels the judge must give before its verdicts count
    judge_min_labels: int = 10  # fewer labelled narratives than this: the agreement means nothing
    min_per_stratum: int = 1  # every production cell gets at least this many eval cases
    mix_tolerance: float = 0.10  # an eval set's share of a dimension value may differ from production by this much
    z_value: float = 1.96  # about 95 % two-sided: a difference smaller than z standard errors is not shown
    migration_lead_days: int = 60  # the minimum deprecation notice: less left than this, no time to wait

    # Lab 6 settings
    data_classes: tuple[str, ...] = ("phi", "pseudonymised", "public")  # anything else is treated as PHI
    phi_arrangements: tuple[str, ...] = ("hipaa",)  # arrangements under which PHI may be sent
    irreversible_policy: str = "always_ask"  # the only policy where a person approves each call (auto is not)
    risk_scale: int = 5  # likelihood and impact are scored 1 to this

    # Lab 7 settings
    phi_paths: tuple[str, ...] = ("data/phi",)  # no Claude Code tool call may reach these, under any spelling
    ci_model: str = field(default_factory=lambda: os.environ.get("VERDANNE_CI_MODEL", "claude-haiku-5-5"))
    ci_max_budget_usd: float = 0.05  # one headless review stops at this spend (--max-budget-usd)
    deprecation_notice_days: int = 60  # the least notice Anthropic gives before retiring a public model


def cost_usd(model: str, input_tokens: int, output_tokens: int,
             cache_read_tokens: int = 0, cache_write_tokens: int = 0) -> float:
    """`input_tokens` is the uncached remainder only, as the API's usage reports it."""
    price = PRICES.get(model) if isinstance(model, str) else None
    if price is None:
        # A model with no price is an error, never a free call: a typo or a new id must not win on cost.
        raise ValueError(f"model_unknown: no price for {model!r}")
    return (input_tokens * price["input"] + output_tokens * price["output"]
            + cache_read_tokens * price["cache_read"] + cache_write_tokens * price["cache_write_5m"]) / 1_000_000
