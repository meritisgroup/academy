"""Signal investigation as orchestrator-workers: the orchestrator plans, each worker gets a brief, not a transcript.

Soren's review of the prototype: every worker received the orchestrator's whole 80-message history and all 14
tools. Rebuild it so that a worker is told its objective and its declared inputs, and holds only its allowlist.
"""

import json
from concurrent.futures import ThreadPoolExecutor  # noqa: F401  (workers run in parallel)
from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config
from .gateway import ToolGateway, tool_definitions, tools_for  # noqa: F401

ORCHESTRATOR_SYSTEM = """You plan the investigation of a possible safety signal for the Verdanne Safety Desk. You do
not investigate yourself: you hand each worker that the question needs one brief. A brief is a one-sentence
objective and the inputs that worker declares, with values taken from the signal's facts. Never copy history,
notes or other workers' tasks into a brief. Use each worker at most once."""


@dataclass(frozen=True)
class Brief:
    worker: str
    objective: str
    inputs: dict[str, str]
    output_schema: dict
    tools: tuple[str, ...]


@dataclass
class Plan:
    briefs: list[Brief]
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (worker, reason) of each brief refused
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Finding:
    worker: str
    answer: dict | None
    stop: str  # "end_turn", "max_turns", "answer_unparsable", or the stop reason that ended the worker early
    tool_calls: list[str] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


def render_brief(brief: Brief) -> str:
    """The whole of what a worker is told: its objective and its inputs. Nothing else travels."""
    return json.dumps({"objective": brief.objective, "inputs": brief.inputs}, ensure_ascii=False, sort_keys=True)


def make_brief(worker: object, objective: object, inputs: object, config: Config | None = None) -> Brief:
    """Build a brief the worker can act on alone, with its tools and output schema from the catalog. ValueError:
    unknown_worker, objective_missing, inputs_not_a_mapping, input_not_declared:<name>, brief_too_long[:<name>]."""
    raise NotImplementedError("TODO lab 3 step 1: declared inputs only, short values, tools from the allowlist")


def plan_schema() -> dict:
    agents = data.mcp_catalog()["agents"]
    workers = sorted(name for name, agent in agents.items() if agent["tools"])
    names = sorted({name for agent in agents.values() for name in agent["inputs"]})
    item = {"type": "object", "properties": {
        "worker": {"type": "string", "enum": workers}, "objective": {"type": "string"},
        "inputs": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string", "enum": names}, "value": {"type": "string"}},
            "required": ["name", "value"], "additionalProperties": False}}},
        "required": ["worker", "objective", "inputs"], "additionalProperties": False}
    return {"type": "object", "properties": {"briefs": {"type": "array", "items": item}},
            "required": ["briefs"], "additionalProperties": False}


def parse_plan(text: object, config: Config | None = None) -> Plan:
    """Turn the orchestrator's JSON into briefs. A brief that breaks a rule goes to `rejected` with its reason
    (plan_unparsable, input_duplicated, worker_duplicated, or make_brief's); it is never repaired."""
    raise NotImplementedError("TODO lab 3 step 1: refuse and report, do not fix")


def plan(client: anthropic.Anthropic, signal: dict, config: Config | None = None, model: str | None = None) -> Plan:
    """One structured-output call: the question, the signal's facts and the workers' catalog. No transcript."""
    config = config or Config()
    agents = data.mcp_catalog()["agents"]
    catalog = "\n".join(f"- {name}: {agent['role']} Inputs: {', '.join(agent['inputs'])}."
                        for name, agent in sorted(agents.items()) if agent["tools"])
    response = client.messages.create(
        model=model or config.cheap_model,
        max_tokens=config.max_tokens,
        system=ORCHESTRATOR_SYSTEM,
        output_config={"effort": config.effort, "format": {"type": "json_schema", "schema": plan_schema()}},
        messages=[{"role": "user", "content": f"Signal {signal['id']}: {signal['question']}\n"
                   f"Facts: {json.dumps(signal['facts'], sort_keys=True)}\n\nWorkers:\n{catalog}"}],
    )
    if response.stop_reason != "end_turn":
        result = Plan([], [("?", f"plan_stopped:{response.stop_reason}")])
    else:
        result = parse_plan(next((block.text for block in response.content if block.type == "text"), None), config)
    result.input_tokens, result.output_tokens = response.usage.input_tokens, response.usage.output_tokens
    return result


def worker_request(brief: Brief, config: Config | None = None, model: str | None = None) -> dict:
    """The worker's first request: a system prompt naming it ("You are the <worker> of ..."), its brief as the
    only user message, the definitions of its tools only, and its output schema in output_config.format."""
    raise NotImplementedError("TODO lab 3 step 1: the brief, the allowlist, the schema, nothing more")


def run_worker(client: anthropic.Anthropic, brief: Brief, gateway: ToolGateway, config: Config | None = None,
               model: str | None = None) -> Finding:
    """A tool loop bounded by Config.worker_max_turns; every tool call goes through gateway.call."""
    raise NotImplementedError("TODO lab 3 step 1: loop on tool_use, parse the final JSON into a Finding")


def investigate(client: anthropic.Anthropic, signal: dict, gateway: ToolGateway, config: Config | None = None,
                model: str | None = None) -> tuple[Plan, list[Finding]]:
    """Plan, then run every worker in parallel (Config.max_parallel_workers). Findings in the order of the briefs."""
    raise NotImplementedError("TODO lab 3 step 1: workers in parallel, each with its own brief")
