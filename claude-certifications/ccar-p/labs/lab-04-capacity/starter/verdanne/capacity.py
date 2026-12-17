"""How much the Safety Desk asks of the API at its busiest minute, and which limit stops it first.

Hamid's sheet of 4 January counted cache reads as input tokens and `max_tokens` as output, on the average minute;
`pv-intake` answered 429 for two hours on the audit day. Read what each limiter counts on the rate limits page
(the facts are copied in data/traffic-profile.json), then write the functions below.

    limiter   counts                                                               never counts
    -------   -----------------------------------------------------------------   -----------------------------
    rpm       every request                                                        -
    itpm      input_tokens (after the breakpoint) + cache_creation_input_tokens    ?
    otpm      tokens generated (thinking tokens are generated and billed as output)  ?
"""

import math
from dataclasses import dataclass, field

from .config import Config

LIMITERS = ("rpm", "itpm", "otpm")


@dataclass(frozen=True)
class RequestShape:
    model: str
    cached: bool  # False: the prefix is never read from the cache (a date in the system prompt, no breakpoint)
    cached_prefix_tokens: int  # tools + system + stable documents, up to the breakpoint
    uncached_input_tokens: int  # after the breakpoint: case id, report, question
    expected_output_tokens: int  # measured, thinking included
    max_tokens: int  # a ceiling on one answer, never a forecast


@dataclass(frozen=True)
class Rates:
    rpm: float
    itpm: float
    otpm: float
    cache_read_tpm: float  # reported for cost, never counted against ITPM


@dataclass
class Binding:
    limiter: str | None
    utilisation: dict[str, float] = field(default_factory=dict)  # required / limit, per limiter
    headroom: float = -math.inf  # 1 - utilisation of the binding limiter; negative: over the limit
    reasons: list[str] = field(default_factory=list)


def _count(value: object) -> bool:
    """A usable count: a finite, non-negative int or float, and not a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def shape_from(record: object) -> RequestShape:
    """Build a shape from a `request_shapes` entry of traffic-profile.json. ValueError (shape_invalid) on any
    missing, negative, boolean or non-numeric count, a model that is not a string, `cached` that is not a bool."""
    raise NotImplementedError("TODO lab 4 step 1: a shape from the measured record, refused when garbled")


def burst_requests_per_minute(profile: dict) -> int:
    """reports / (window_hours x 60) x burst_factor (default 1), rounded up. ValueError (profile_invalid)."""
    raise NotImplementedError("TODO lab 4 step 1: the busiest minute, not the average one")


def required_rates(profile: dict, shape: RequestShape, workspaces: int = 1, config: Config | None = None,
                   parallel_writes: int | None = None) -> Rates:
    """What the burst minute asks of the API, for one model. `workspaces`: how many workspaces send this same
    prefix (each writes its own cache entry). `parallel_writes`: how many requests write the prefix in that
    minute; the default is `workspaces` (each first request answers before the others are sent), the worst case
    is every request of a cold, concurrent burst. ValueError: shape_invalid, workspaces_invalid,
    parallel_writes_invalid."""
    raise NotImplementedError("TODO lab 4 step 1: count each limiter as the rate limits page counts it")


def effective_limits(tier_limits: object, workspace_limits: object = None) -> dict[str, float]:
    """Per limiter, the lower of the workspace's limit and the organisation's; a workspace limit that is not set is
    the organisation's; anything that is not a positive number is 0."""
    raise NotImplementedError("TODO lab 4 step 1: the limit that applies")


def binding_limit(rates: Rates, limits: object) -> Binding:
    """The limiter the burst minute uses the largest share of; reasons ["binding:<limiter>", and
    "limit_unknown:<limiter>" for each limit missing or zero, whose utilisation is infinite]."""
    raise NotImplementedError("TODO lab 4 step 1: the limit that binds first, and its headroom")


def recommended_limits(rates: Rates, config: Config | None = None) -> dict[str, int]:
    """The workspace limits that leave `headroom_target` spare at the burst minute, rounded up."""
    raise NotImplementedError("TODO lab 4 step 1: required / (1 - headroom_target)")


def cache_hit_rate(requests_per_minute: float, workspaces: int = 1, config: Config | None = None) -> float:
    """1 - exp(-rate / workspaces x cache_ttl_minutes). ValueError (rate_invalid)."""
    raise NotImplementedError("TODO lab 4 step 1: what one workspace per team does to the cache")
