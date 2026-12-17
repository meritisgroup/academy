"""The intake request, laid out for the prompt cache.

Hamid's invoice shows a cache hit rate of 0 %: the old system prompt started with `Today is <date>, case <id>`.
A developer also added an assistant prefill `{"` to force JSON, and every call now returns 400. Lay the request
out so that what never changes comes first and what changes per case comes after the cache breakpoint.
"""

from dataclasses import dataclass

import anthropic

from .config import Config  # noqa: F401
from .intake import SCHEMA, CaseFields  # noqa: F401  (the schema and the result type of lab 1)

SYSTEM = """You are the intake assistant of the Verdanne Safety Desk. Extract the fields of the adverse-event
report exactly as the report states them. Dates as YYYY-MM-DD. Code each distinct event with its preferred term
from the VTERM coding guide in the user turn, never with the reporter's own words when a synonym matches. Decide
the outcome and the seriousness with the guide's definitions. Use "unknown" when the report does not say."""


@dataclass
class CachePlan:
    cacheable: bool
    minimum: int | None
    reason: str | None = None


def build_request(report: str, case_id: str, received: str, documents: list[str],
                  config: Config | None = None, model: str | None = None, tools: list[dict] | None = None) -> dict:
    """The keyword arguments of `client.messages.create`: tools, system, long documents, breakpoint, then the
    case and the question; the answer's shape from output_config.format."""
    raise NotImplementedError("TODO lab 2 step 2: stable content first, one breakpoint, the case after it")


def check_request(request: dict) -> None:
    """Raise ValueError (prefill_not_supported, last_message_not_user) unless the last message is the user's."""
    raise NotImplementedError("TODO lab 2 step 2: refuse a prefill before it costs a round trip")


def prefix_bytes(request: dict) -> bytes:
    """The bytes the cache compares: tools, system, messages, up to and including the last breakpoint."""
    raise NotImplementedError("TODO lab 2 step 2: what the cache key is made of")


def same_cache_entry(first: dict, second: dict) -> bool:
    """Would `second` read what `first` wrote?"""
    raise NotImplementedError("TODO lab 2 step 2: same bytes, and what else?")


def cacheable(prefix_tokens: object, model: object, config: Config | None = None) -> CachePlan:
    """Is this prefix long enough to be cached on this model (Config.cache_min_tokens)?"""
    raise NotImplementedError("TODO lab 2 step 2: the minimum cacheable length")


def send(client: anthropic.Anthropic, request: dict) -> CaseFields:
    """Check the request, call the API, parse the fields, report the cache usage."""
    raise NotImplementedError("TODO lab 2 step 2: check, send, read usage.cache_read_input_tokens")
