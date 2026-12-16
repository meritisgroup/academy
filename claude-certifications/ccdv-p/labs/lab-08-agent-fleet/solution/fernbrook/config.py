"""Settings of the Fernbrook support agent. Override the models with environment variables."""

import logging
import os
from dataclasses import dataclass, field
from functools import cache

# USD per million tokens, Claude API first-party rates (checked 2026-12-16). Source: the Claude API skill's
# model notes (shared/models.md, shared/model-migration.md) and shared/prompt-caching.md, "Economics".
# A cache read is a fraction of the input rate that differs by model: 0.05x on Sonnet 5.5 and Opus 5.5,
# 0.1x on Haiku 5.5. A cache write is the same multiple on every model: 1.25x for 5 minutes, 2x for 1 hour.
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20},
}
# Haiku 5.5 has a second rate card when the prompt (input + cache reads + cache writes) exceeds 100K tokens.
LONG_PROMPT = {"claude-haiku-5-5": (100_000, {"input": 0.50, "output": 2.50, "cache_read": 0.05})}
CACHE_WRITE = {"5m": 1.25, "1h": 2.0}  # multiples of the input rate
BATCH_DISCOUNT = 0.5  # the Message Batches API halves every token, cache reads and writes included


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

    # Lab 4 settings
    # Not the model under test: a judge tends to prefer replies that read like its own.
    judge_model: str = field(default_factory=lambda: os.environ.get("FERNBROOK_JUDGE_MODEL", "claude-haiku-5-5"))
    judge_min_kappa: float = 0.6  # agreement with human labels, beyond chance, before the judge may block a release
    judge_max_position_bias: float = 0.1  # share of pairs whose winner changes when the two replies swap places

    # Lab 5 settings
    # send_email goes out on its own only to these domains, matched exactly; any other recipient waits for a person.
    internal_domains: tuple[str, ...] = ("fernbrook.example",)
    # Tool calls allowed per ticket, by tool; a tool missing here is refused.
    tool_caps: dict[str, int] = field(default_factory=lambda: {"lookup_customer": 2, "search_kb": 4, "send_email": 2})
    # One JSON line per policy decision, appended; None keeps the audit events in memory only.
    audit_file: str | None = field(default_factory=lambda: os.environ.get("FERNBROOK_AUDIT_FILE"))

    # Lab 6 settings
    cache_ttl: str | None = "5m"  # "5m", "1h", or None for no cache breakpoint at all
    # True: the ticket's own account record and the matching knowledge base sections go into the first message.
    prefetch: bool = True
    # True: a cheap model triages each ticket; simple ones go to simple_route, the rest to the primary model.
    route_by_complexity: bool = False
    triage_model: str = "claude-haiku-5-5"
    simple_route: tuple[str, str] = ("claude-haiku-5-5", "low")  # (model, effort), pinned per route
    # Server-side context editing: clear old tool results once a request's input reaches this many tokens.
    clear_tool_results_at: int | None = 30_000  # None: off
    keep_tool_uses: int = 3  # the most recent tool uses are never cleared
    clear_at_least: int = 5_000  # skip a clear that would free less: each clear costs a cache write
    summary_model: str = "claude-haiku-5-5"  # the nightly digest of escalated tickets, on the Batches API

    # Lab 7 settings: damage claims. The supervisor and the reply writer run on primary_model.
    # SQLite file of the claim runs: checkpoints, pending approvals, the outbox. Shared by every worker pod.
    state_file: str = field(default_factory=lambda: os.environ.get("FERNBROOK_STATE_FILE", "fernbrook-claims.sqlite"))
    checker_model: str = "claude-haiku-5-5"  # the shipment checker: reads one account record
    drafter_model: str = "claude-sonnet-5-5"  # the claim drafter: reads the knowledge base, writes for the claims team
    worker_turns: int = 4  # model calls per worker before it gives up

    # Lab 8 settings: coding agents working on this code base, Claude Code run headless (`claude -p`).
    claude_bin: str = "claude"  # looked up on PATH
    fleet_model: str = "claude-haiku-5-5"  # --model: small maintenance tasks
    fleet_max_turns: int = 8  # --max-turns, per agent
    fleet_budget_usd: float = 0.10  # --max-budget-usd, per agent
    fleet_parallel: int = 3  # agents at work at the same time
    fleet_timeout_s: float = 600.0  # per agent, and per test run
    # --allowedTools of a fleet agent. A bare `Read` or `Edit` reaches every path the user can; `./**` is the worktree.
    fleet_tools: tuple[str, ...] = ("Read(./**)", "Edit(./**)", "Write(./**)", "Glob", "Grep")
    # The CI first responder may also run the failing tests.
    responder_tools: tuple[str, ...] = ("Read(./**)", "Edit(./**)", "Glob", "Grep", "Bash(python -m pytest *)")
    responder_max_turns: int = 15
    responder_budget_usd: float = 0.25
    oncall_address: str = "oncall@fernbrook.example"  # who hears from the responder
    # The AI code reviewer: findings of these severities would block a merge. Day one: any finding blocked, 12 of the
    # 30 PRs humans approved. On high findings only, 1 of 30 (`python -m fernbrook.review`); the rest stay comments.
    review_block_on: tuple[str, ...] = ("high",)
    review_min_prs: int = 30  # PRs compared with the human verdict before the AI reviewer may block anything
    review_min_precision: float = 0.8  # of the PRs it would block, the share humans also sent back
    review_min_recall: float = 0.6  # of the PRs humans sent back, the share it would block
    review_max_false_block: float = 0.05  # of the PRs humans approved, the share it would block


@cache
def _warn_unpriced(model: str) -> None:
    """Once per model: a typo in FERNBROOK_MODEL must not turn the whole bill into zeros without a word."""
    logging.getLogger("fernbrook").warning("no price for model %r: its calls are counted at $0.00", model)


def cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read: int = 0,
    cache_write_5m: int = 0,
    cache_write_1h: int = 0,
    batch: bool = False,
) -> float:
    """Price of one call. `input_tokens` is the uncached remainder, as the API reports it."""
    price = PRICES.get(model)
    if price is None:
        _warn_unpriced(model)
        return 0.0
    threshold, long_price = LONG_PROMPT.get(model, (None, None))
    if threshold is not None and input_tokens + cache_read + cache_write_5m + cache_write_1h > threshold:
        price = long_price
    total = (
        input_tokens * price["input"]
        + (cache_write_5m * CACHE_WRITE["5m"] + cache_write_1h * CACHE_WRITE["1h"]) * price["input"]
        + cache_read * price["cache_read"]
        + output_tokens * price["output"]
    ) / 1_000_000
    return total * BATCH_DISCOUNT if batch else total


def usage_cost(model: str, usage, batch: bool = False) -> float:
    """Price of one response's `usage`. Cache writes are split by TTL when the API says how."""
    written = usage.cache_creation_input_tokens or 0
    split = usage.cache_creation
    write_1h = split.ephemeral_1h_input_tokens if split else 0
    return cost_usd(model, usage.input_tokens, usage.output_tokens, usage.cache_read_input_tokens or 0,
                    written - write_1h, write_1h, batch)
