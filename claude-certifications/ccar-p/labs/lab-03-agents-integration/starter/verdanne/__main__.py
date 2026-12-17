"""Print the Safety Desk design and choices, or run the intake on real reports.

    python -m verdanne                       # the design of every workload, offline and free
    python -m verdanne select                # lab 2: model and effort per workload, from the recorded runs
    python -m verdanne extract AE-0007       # live: extract one report with the cheap model
    python -m verdanne cache AE-0007 AE-0008 # live, lab 2: same stable prefix, the second call reads the cache
    python -m verdanne allowlists            # lab 3: tools per agent, integration per resource, offline
    python -m verdanne investigate           # live, lab 3: the orchestrator's plan, then every worker
"""

import sys

from . import data
from .config import Config, cost_usd
from .design import choose_surface, gate_for


def show_design() -> None:
    for workload in data.workloads().values():
        design = choose_surface(workload)
        gates = [gate_for(action, workload.get("volume_per_day", 0)) for action in workload.get("actions", [])]
        print(f"{design.workload:22} {design.pattern:20} {design.surface:16} {design.organization:17} "
              f"{','.join(design.reasons) or '-'}{'' if design.feasible else '  NOT FEASIBLE'}")
        for gate in gates:
            print(f"{'':22} gate {gate.action}: {gate.kind}{f' ({gate.role})' if gate.role else ''}")


def show_selection() -> None:
    from .context import choose_context_strategy
    from .selection import select_config

    runs = data.tier_effort_runs()
    for workload, bars in data.quality_bars()["workloads"].items():
        choice = select_config(runs, bars, workload)
        metrics = choice.metrics
        print(f"{workload}: {choice.model}/{choice.effort}  "
              f"${metrics.get('cost_per_case_usd', 0):.5f}/case  {', '.join(choice.reasons)}")
        for config, reasons in sorted(choice.rejected.items()):
            print(f"    rejected {config:26} {', '.join(reasons)}")
    for profile in data.agent_profiles().values():
        arrangement = data.organizations()[profile["organization"]]["arrangement"]
        choice = choose_context_strategy(profile, arrangement)
        print(f"{choice.profile:20} {arrangement:9} {choice.strategy:16} {', '.join(choice.reasons)}")


def extract(case_ids: list[str]) -> None:
    import anthropic

    from .intake import extract_case

    client, config, total = anthropic.Anthropic(), Config(), 0.0
    for case_id in case_ids:
        fields = extract_case(client, data.cases()[case_id]["report"], config)
        cost = cost_usd(config.cheap_model, fields.input_tokens, fields.output_tokens)
        total += cost
        print(f"--- {case_id} via {config.cheap_model}, {fields.input_tokens} in / {fields.output_tokens} out, ${cost:.5f}")
        print(fields)
    print(f"=== total ${total:.5f}")


def cached(case_ids: list[str]) -> None:
    import anthropic

    from .prompt import build_request, send

    client, config, total = anthropic.Anthropic(), Config(), 0.0
    for case_id in case_ids:
        request = build_request(data.cases()[case_id]["report"], case_id, "2027-01-19", [data.vterm_guide()], config)
        fields = send(client, request)
        cost = cost_usd(request["model"], fields.input_tokens, fields.output_tokens,
                        fields.cache_read_input_tokens, fields.cache_creation_input_tokens)
        total += cost
        print(f"--- {case_id}: {fields.input_tokens} in, {fields.cache_creation_input_tokens} cache write, "
              f"{fields.cache_read_input_tokens} cache read, {fields.output_tokens} out, ${cost:.5f}")
        print(fields)
    print(f"=== total ${total:.5f}")


def show_allowlists() -> None:
    from .gateway import integration_for, tools_for

    catalog = data.mcp_catalog()
    effects = {tool["name"]: tool["effect"] for tool in catalog["tools"]}
    for agent in catalog["agents"]:
        tools = tools_for(agent)
        print(f"{agent:20} {', '.join(f'{name} ({effects[name]})' for name in tools) or '-'}")
    for resource in catalog["resources"]:
        for organization, details in data.organizations().items():
            choice = integration_for(resource, details["arrangement"])
            print(f"{resource['id']:18} {organization:17} {choice.kind:7} {', '.join(choice.reasons)}")


def investigate_live(signal_id: str) -> None:
    import anthropic

    from .actions import SafetyDesk
    from .gateway import ToolGateway
    from .orchestrator import investigate

    client, config = anthropic.Anthropic(), Config()
    signal = data.signals()[signal_id]
    desk = SafetyDesk()
    gateway = ToolGateway(desk, signal["investigation_id"])
    the_plan, findings = investigate(client, signal, gateway, config)
    total = cost_usd(config.cheap_model, the_plan.input_tokens, the_plan.output_tokens)
    print(f"--- plan: {len(the_plan.briefs)} briefs, rejected {the_plan.rejected or '-'}, "
          f"{the_plan.input_tokens} in / {the_plan.output_tokens} out")
    for finding in findings:
        total += cost_usd(config.cheap_model, finding.input_tokens, finding.output_tokens)
        print(f"--- {finding.worker}: {finding.stop}, tools {finding.tool_calls}, refused {finding.refused or '-'}, "
              f"{finding.input_tokens} in / {finding.output_tokens} out")
        print(f"    {finding.answer}")
    print(f"=== {len(desk.queries)} queries opened, total ${total:.5f}")


if __name__ == "__main__":
    command = sys.argv[1:2]
    if command == ["allowlists"]:
        show_allowlists()
    elif command == ["investigate"]:
        investigate_live(sys.argv[2] if len(sys.argv) > 2 else "SIG-2027-003")
    elif command == ["extract"]:
        extract(sys.argv[2:] or ["AE-0007"])
    elif command == ["cache"]:
        cached(sys.argv[2:] or ["AE-0007", "AE-0008"])
    elif command == ["select"]:
        show_selection()
    else:
        show_design()
