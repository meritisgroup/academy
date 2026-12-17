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

    # Lab 3 settings.
    run_date: str = "2027-01-07"  # the night of the run (the story's calendar): an invoice dated later is misread
    extract_max_tokens: int = 2048  # Haiku 5.5 thinks by default, and thinking counts against max_tokens
    invoice_sla_hours: float = 30  # Priya: an invoice is matched to its order within 30 hours of arriving
    batch_max_hours: float = 24  # a batch may take up to 24 hours (most end within one)

    # Lab 4 settings.
    history_max_messages: int = 20  # above this, the older messages are compacted into one summary
    keep_last: int = 6  # the last messages stay word for word after a compaction
    compaction_max_tokens: int = 4096  # caps the summarisation call, thinking included
    no_progress_turns: int = 4  # tenant messages in a row with nothing recorded: a person looks at the case
    review_threshold: float = 0.95  # a segment's accuracy needed to stop reviewing its high-confidence decisions
    review_min_n: int = 20  # labels a segment needs before its accuracy means anything
    review_sample_per_segment: int = 5  # high-confidence decisions still checked in every segment, each week

    # Lab 5 settings.
    coordinator_max_tokens: int = 2048  # the dispatch call and the report's narrative, thinking included
    subagent_max_tokens: int = 4096  # one subagent's findings, thinking included
    local_retries: int = 1  # a transient failure (timeout, unavailable) is retried this many times, then reported
    max_parallel: int = 4  # subagents running at the same time


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
