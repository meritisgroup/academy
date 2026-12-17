"""How much the Safety Desk asks of the API at its busiest minute, and which limit stops it first.

    limiter   counts (rate limits docs, checked 2026-12-17)                       never counts
    -------   -----------------------------------------------------------------   -----------------------------
    rpm       every request                                                        -
    itpm      input_tokens (after the breakpoint) + cache_creation_input_tokens    cache_read_input_tokens
    otpm      tokens generated (thinking tokens are generated and billed as output)  max_tokens

    the limit that applies   min(workspace limit, organisation tier limit), per model and per limiter;
                             a workspace limit that is not set is the organisation's
    binding limit            the limiter with the highest required / limit; headroom = 1 - that ratio
    a limit missing, zero or garbled: utilisation infinite, so it binds (fail closed)

Cache writes at the burst minute: each workspace that sends the prefix builds its own cache entry (caches are
isolated per workspace on the Claude API), so a burst writes the prefix once per workspace and reads it for
every other request. That is the best case, and it assumes each workspace's first request has started to answer
before its others are sent: "a cache entry only becomes available after the first response starts" (prompt caching
docs). Requests sent in parallel while the cache is cold each write the prefix: `parallel_writes` sets that worst
case (up to one write per request, which is the uncached ITPM figure). Between requests the entry lives `cache_ttl_minutes`, refreshed on each read: with requests
arriving at random (a Poisson process), the share that finds the entry warm is 1 - exp(-rate x ttl / workspaces).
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
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def shape_from(record: object) -> RequestShape:
    """Build a shape from a `request_shapes` entry of traffic-profile.json. ValueError (shape_invalid) on any
    missing, negative, boolean or non-numeric count: a guessed shape is a wrong capacity plan."""
    if not isinstance(record, dict) or not isinstance(record.get("model"), str) or not isinstance(
            record.get("cached"), bool):
        raise ValueError("shape_invalid: model and cached are required")
    counts = ("cached_prefix_tokens", "uncached_input_tokens", "expected_output_tokens", "max_tokens")
    if not all(_count(record.get(name)) for name in counts):
        raise ValueError("shape_invalid: every token count must be a non-negative number")
    return RequestShape(record["model"], record["cached"], *(record[name] for name in counts))


def burst_requests_per_minute(profile: dict) -> int:
    """The busiest minute: the day's average rate times the burst factor, rounded up to whole requests."""
    reports, hours, factor = profile.get("reports"), profile.get("window_hours"), profile.get("burst_factor", 1)
    if not (_count(reports) and _count(hours) and hours > 0 and _count(factor) and factor >= 1):
        raise ValueError("profile_invalid: reports, window_hours > 0 and burst_factor >= 1 are required")
    try:
        return math.ceil(round(reports / (hours * 60) * factor, 9))
    except OverflowError as error:
        raise ValueError("profile_invalid: the rate is not a finite number") from error


def required_rates(profile: dict, shape: RequestShape, workspaces: int = 1, config: Config | None = None,
                   parallel_writes: int | None = None) -> Rates:
    """What the burst minute asks of the API, for one model. `workspaces`: how many workspaces send this same
    prefix (each writes its own cache entry). `parallel_writes`: how many requests write the prefix in that
    minute; the default is `workspaces` (each first request answers before the others are sent), the worst case
    is every request of a cold, concurrent burst."""
    if not isinstance(shape, RequestShape):
        raise ValueError("shape_invalid: build it with shape_from")
    if isinstance(workspaces, bool) or not isinstance(workspaces, int) or workspaces < 1:
        raise ValueError("workspaces_invalid: at least one workspace sends the traffic")
    if parallel_writes is not None and (isinstance(parallel_writes, bool) or not isinstance(parallel_writes, int)
                                        or parallel_writes < 1):
        raise ValueError("parallel_writes_invalid: at least one request writes the prefix")
    requests = burst_requests_per_minute(profile)
    if shape.cached:
        writes = min(requests, workspaces if parallel_writes is None else max(workspaces, parallel_writes))
        itpm = requests * shape.uncached_input_tokens + writes * shape.cached_prefix_tokens
        cache_reads = (requests - writes) * shape.cached_prefix_tokens  # not counted against ITPM
    else:
        itpm = requests * (shape.cached_prefix_tokens + shape.uncached_input_tokens)
        cache_reads = 0
    otpm = requests * shape.expected_output_tokens  # what is generated, never max_tokens
    return Rates(requests, itpm, otpm, cache_reads)


def effective_limits(tier_limits: object, workspace_limits: object = None) -> dict[str, float]:
    """Per limiter, the lower of the workspace's limit and the organisation's: the organisation's always applies,
    and a workspace limit that is not set is the organisation's. Anything that is not a positive number is 0."""
    tier = tier_limits if isinstance(tier_limits, dict) else {}
    workspace = workspace_limits if isinstance(workspace_limits, dict) else {}
    limits = {}
    for name in LIMITERS:
        values = [tier.get(name)] + ([workspace[name]] if name in workspace else [])
        limits[name] = min(value if _count(value) else 0 for value in values)
    return limits


def binding_limit(rates: Rates, limits: object) -> Binding:
    """The limiter the burst minute uses the largest share of. A missing or zero limit binds at once."""
    limits = limits if isinstance(limits, dict) else {}
    utilisation, unknown = {}, []
    for name in LIMITERS:
        limit = limits.get(name)
        if _count(limit) and limit > 0:
            utilisation[name] = getattr(rates, name) / limit
        else:
            utilisation[name] = math.inf
            unknown.append(f"limit_unknown:{name}")
    limiter = max(LIMITERS, key=lambda name: utilisation[name])
    return Binding(limiter, utilisation, 1 - utilisation[limiter], [f"binding:{limiter}", *unknown])


def recommended_limits(rates: Rates, config: Config | None = None) -> dict[str, int]:
    """The workspace limits that leave `headroom_target` spare at the burst minute."""
    config = config or Config()
    target = config.headroom_target
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not 0 <= target < 1:
        raise ValueError("headroom_invalid: headroom_target must be a number from 0 up to, not including, 1")
    share = 1 - target
    return {name: math.ceil(round(getattr(rates, name) / share, 9)) for name in LIMITERS}


def cache_hit_rate(requests_per_minute: float, workspaces: int = 1, config: Config | None = None) -> float:
    """The share of requests that find the prefix still cached, when requests arrive at random and are spread
    evenly over `workspaces` that each keep their own cache entry."""
    config = config or Config()
    if not _count(requests_per_minute) or isinstance(workspaces, bool) or not isinstance(workspaces, int) \
            or workspaces < 1:
        raise ValueError("rate_invalid: a non-negative rate and at least one workspace")
    return 1 - math.exp(-requests_per_minute / workspaces * config.cache_ttl_minutes)
