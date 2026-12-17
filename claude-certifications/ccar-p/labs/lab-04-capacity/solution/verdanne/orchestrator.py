"""Signal investigation as orchestrator-workers: the orchestrator plans, each worker gets a brief, not a transcript.

    step                    who decides                     rule                                     reason when refused
    ----------------------  ------------------------------  ---------------------------------------  ---------------------
    which workers, why      the orchestrator model          structured output, one brief per worker
    the brief's inputs      your code, from the plan        only the inputs the worker declares,     input_not_declared:<x>
                                                            short values, never the transcript       brief_too_long
    the worker's tools      your code, never the model      exactly tools_for(worker)                unknown_worker
    each tool call          the gateway                     exact name in the allowlist              tool_not_allowed
    the worker's answer     structured output               parsed into a typed Finding
    running the workers     your code                       in parallel; each sees only its brief
"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config
from .gateway import ToolGateway, tool_definitions, tools_for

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
    stop: str  # "end_turn", "max_turns", or the stop reason that ended the worker early
    tool_calls: list[str] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


def render_brief(brief: Brief) -> str:
    """The whole of what a worker is told: its objective and its inputs. Nothing else travels."""
    return json.dumps({"objective": brief.objective, "inputs": brief.inputs}, ensure_ascii=False, sort_keys=True)


def make_brief(worker: object, objective: object, inputs: object, config: Config | None = None) -> Brief:
    """Build a brief the worker can act on alone. Raises ValueError with the reason when it cannot."""
    config = config or Config()
    agents = data.mcp_catalog()["agents"]
    if not isinstance(worker, str) or worker not in agents or not agents[worker]["tools"]:
        raise ValueError(f"unknown_worker: {worker!r}")
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("objective_missing")
    if not isinstance(inputs, dict):
        raise ValueError("inputs_not_a_mapping")
    declared = agents[worker]["inputs"]
    for name, value in inputs.items():
        if name not in declared:
            raise ValueError(f"input_not_declared:{name}")
        if not isinstance(value, str) or len(value) > config.brief_value_max_chars:
            raise ValueError(f"brief_too_long:{name}")
    for name in declared:  # every input the worker declares is needed: a worker with no `product` would guess
        if name not in inputs:
            raise ValueError(f"input_missing:{name}")
    brief = Brief(worker, objective.strip(), {name: inputs[name] for name in sorted(inputs)},
                  agents[worker]["output_schema"], tuple(tools_for(worker)))  # tools from the allowlist, always
    if len(render_brief(brief)) > config.brief_max_chars:
        raise ValueError("brief_too_long")
    return brief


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
    """Turn the orchestrator's JSON into briefs. A brief that breaks a rule is refused and reported, not fixed."""
    try:
        raw = json.loads(text) if isinstance(text, str) else None
    except (json.JSONDecodeError, RecursionError):
        raw = None
    if not isinstance(raw, dict) or not isinstance(raw.get("briefs"), list):
        return Plan([], [("?", "plan_unparsable")])
    briefs, rejected, seen = [], [], set()
    for item in raw["briefs"]:
        worker = item.get("worker") if isinstance(item, dict) else None
        try:
            pairs = item.get("inputs") if isinstance(item, dict) else None
            if not isinstance(pairs, list) or not all(isinstance(pair, dict) for pair in pairs):
                raise ValueError("inputs_not_a_mapping")
            names = [pair.get("name") for pair in pairs]
            if not all(isinstance(name, str) for name in names):
                raise ValueError("input_not_declared")
            if len(names) != len(set(names)):
                raise ValueError("input_duplicated")
            if not isinstance(worker, str):
                raise ValueError("unknown_worker")
            if worker in seen:
                raise ValueError("worker_duplicated")
            brief = make_brief(worker, item.get("objective"), {pair.get("name"): pair.get("value") for pair in pairs},
                               config)
        except ValueError as error:
            rejected.append((str(worker), str(error).split(": ")[0]))
            continue
        seen.add(worker)
        briefs.append(brief)
    return Plan(briefs, rejected)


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
    """The worker's first request: its role, its brief, its tools, the shape of its answer. Nothing more."""
    config = config or Config()
    role = data.mcp_catalog()["agents"][brief.worker]["role"]
    return {
        "model": model or config.cheap_model,
        "max_tokens": config.max_tokens,
        "system": f"You are the {brief.worker} of the Verdanne Safety Desk. {role} Use the tools you are given to "
                  "find the answer; when you have it, reply with the JSON the output format asks for.",
        "tools": tool_definitions(list(brief.tools)),
        "output_config": {"effort": config.effort, "format": {"type": "json_schema", "schema": brief.output_schema}},
        "messages": [{"role": "user", "content": render_brief(brief)}],
    }


def run_worker(client: anthropic.Anthropic, brief: Brief, gateway: ToolGateway, config: Config | None = None,
               model: str | None = None) -> Finding:
    """A tool loop bounded by Config.worker_max_turns. Every call goes through the gateway's allowlist."""
    config = config or Config()
    request = worker_request(brief, config, model)
    finding = Finding(brief.worker, None, "max_turns")
    for _ in range(config.worker_max_turns):
        response = client.messages.create(**request)
        finding.input_tokens += response.usage.input_tokens
        finding.output_tokens += response.usage.output_tokens
        if response.stop_reason == "tool_use":
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                outcome = gateway.call(brief.worker, list(brief.tools), block.name, block.input)
                finding.tool_calls.append(block.name)
                if outcome.reason == "tool_not_allowed":
                    finding.refused.append(block.name)
                content = outcome.content if isinstance(outcome.content, str) else json.dumps(outcome.content)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": content,
                                "is_error": outcome.is_error})
            request["messages"] = [*request["messages"], {"role": "assistant", "content": response.content},
                                   {"role": "user", "content": results}]
            continue
        finding.stop = response.stop_reason or "unknown"
        if response.stop_reason == "end_turn":
            text = next((block.text for block in response.content if block.type == "text"), "")
            try:
                answer = json.loads(text)
            except json.JSONDecodeError:
                answer = None
            finding.answer = answer if isinstance(answer, dict) else None
            if finding.answer is None:
                finding.stop = "answer_unparsable"
        return finding
    return finding


def investigate(client: anthropic.Anthropic, signal: dict, gateway: ToolGateway, config: Config | None = None,
                model: str | None = None) -> tuple[Plan, list[Finding]]:
    """Plan, then run every worker in parallel. Findings come back in the order of the briefs."""
    config = config or Config()
    the_plan = plan(client, signal, config, model)
    with ThreadPoolExecutor(max_workers=max(1, config.max_parallel_workers)) as pool:
        findings = list(pool.map(lambda brief: run_worker(client, brief, gateway, config, model), the_plan.briefs))
    return the_plan, findings
