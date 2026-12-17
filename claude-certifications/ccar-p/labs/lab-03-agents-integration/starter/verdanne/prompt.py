"""The intake request, laid out for the prompt cache: what never changes first, what changes after the breakpoint.

    render order   content                                   changes          cache
    ------------   ---------------------------------------   --------------   -----------------------------
    tools          sorted by name, keys sorted                never per case   in the prefix
    system         SYSTEM, no date, no case id                never per case   in the prefix
    user turn      long documents (VTERM guide) first         per quarter      breakpoint on the last one
    user turn      case id, date, report, then the question   per case         after the breakpoint
    output_config  effort + JSON schema, never a prefill      per workload     model, thinking, speed: own entry

A request whose last message is the assistant's is a prefill: Sonnet 5.5, Opus 5.5 and Haiku 5.5 answer 400.
"""

import copy
import json
from dataclasses import dataclass

import anthropic

from .config import Config
from .intake import SCHEMA, CaseFields

SYSTEM = """You are the intake assistant of the Verdanne Safety Desk. Extract the fields of the adverse-event
report exactly as the report states them. Dates as YYYY-MM-DD. Code each distinct event with its preferred term
from the VTERM coding guide in the user turn, never with the reporter's own words when a synonym matches. Decide
the outcome and the seriousness with the guide's definitions. Use "unknown" when the report does not say."""

BREAKPOINT = {"type": "ephemeral"}


@dataclass
class CachePlan:
    cacheable: bool
    minimum: int | None
    reason: str | None = None


def build_request(report: str, case_id: str, received: str, documents: list[str],
                  config: Config | None = None, model: str | None = None, tools: list[dict] | None = None) -> dict:
    config = config or Config()
    # Keys sorted and tools in name order: the same tools always render as the same bytes.
    stable_tools = sorted((json.loads(json.dumps(tool, sort_keys=True)) for tool in tools or []),
                          key=lambda tool: str(tool.get("name")))
    system = [{"type": "text", "text": SYSTEM}]  # no date, no case id
    stable = [{"type": "text", "text": document} for document in documents]
    (stable[-1] if stable else system[-1])["cache_control"] = dict(BREAKPOINT)  # the last block that never varies
    question = (f"Case {case_id}, received {received}.\n\n<report>\n{report}\n</report>\n\n"
                "Extract the fields of this report.")
    request = {
        "model": model or config.cheap_model,
        "max_tokens": config.max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": [*stable, {"type": "text", "text": question}]}],
        "output_config": {"effort": config.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
    }
    if stable_tools:
        request["tools"] = stable_tools
    check_request(request)
    return request


def check_request(request: dict) -> None:
    """Refuse a prefill before it costs a round trip: the last message must be the user's."""
    messages = request.get("messages") if isinstance(request, dict) else None
    if not isinstance(messages, list) or not messages or not isinstance(messages[-1], dict):
        raise ValueError("last_message_not_user: a request needs a final user message")
    role = messages[-1].get("role")
    role = role.strip().casefold() if isinstance(role, str) else role
    if role == "assistant":
        raise ValueError("prefill_not_supported: use output_config.format for the shape of the answer")
    if role != "user":
        raise ValueError(f"last_message_not_user: {role!r}")


def _blocks(request: dict) -> list:
    """Every cacheable block in render order: tools, then system, then each message's content."""
    blocks = [("tool", tool) for tool in request.get("tools") or []]
    system = request.get("system") or []
    blocks += [("system", block) for block in ([{"type": "text", "text": system}] if isinstance(system, str) else system)]
    for message in request.get("messages") or []:
        content = message.get("content")
        content = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        blocks += [(message.get("role"), block) for block in content]
    return blocks


def prefix_bytes(request: dict) -> bytes:
    """The bytes up to and including the last cache breakpoint; empty when nothing is marked."""
    blocks = _blocks(request)
    marked = [index for index, (_, block) in enumerate(blocks) if isinstance(block, dict) and "cache_control" in block]
    if not marked:
        return b""
    return json.dumps(blocks[: marked[-1] + 1], sort_keys=True, ensure_ascii=False).encode("utf-8")


def same_cache_entry(first: dict, second: dict) -> bool:
    """Would `second` read what `first` wrote? Same bytes is not enough: the cache is per model, toggling
    thinking invalidates the messages cache, fast and standard speed do not share prefixes, and a changed `tool_choice` invalidates the
    message blocks (prompt caching and fast mode docs). Effort is not compared: on single-turn requests an effort change kept the hit
    (measured on Haiku 5.5, 17 Dec 2026); in a multi-turn conversation the docs say it can invalidate earlier
    turns, so hold it constant there."""
    settings = [(request.get("model"), request.get("thinking"), request.get("speed"), request.get("tool_choice"))
                for request in (first, second)]
    prefix = prefix_bytes(first)
    return bool(prefix) and prefix == prefix_bytes(second) and settings[0] == settings[1]


def cacheable(prefix_tokens: object, model: object, config: Config | None = None) -> CachePlan:
    """A prefix below the model's minimum is not cached, silently. Unknown model or length: assume no cache."""
    config = config or Config()
    minimum = config.cache_min_tokens.get(model) if isinstance(model, str) else None
    if minimum is None:
        return CachePlan(False, None, "unknown_model")
    if isinstance(prefix_tokens, bool) or not isinstance(prefix_tokens, int) or prefix_tokens < 0:
        return CachePlan(False, minimum, "unknown_prefix_length")
    if prefix_tokens < minimum:
        return CachePlan(False, minimum, "below_cache_minimum")
    return CachePlan(True, minimum)


def send(client: anthropic.Anthropic, request: dict) -> CaseFields:
    check_request(request)  # a prefill never leaves the building
    response = client.messages.create(**copy.deepcopy(request))
    if response.stop_reason != "end_turn":
        raise ValueError(f"intake stopped on {response.stop_reason}: nothing to store")
    fields = json.loads(next(block.text for block in response.content if block.type == "text"))
    usage = response.usage
    return CaseFields(**fields, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                      cache_read_input_tokens=usage.cache_read_input_tokens or 0,
                      cache_creation_input_tokens=usage.cache_creation_input_tokens or 0)
