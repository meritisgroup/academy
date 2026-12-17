"""Print the Safety Desk design and choices, or run the intake on real reports.

    python -m verdanne                       # the design of every workload, offline and free
    python -m verdanne select                # lab 2: model and effort per workload, from the recorded runs
    python -m verdanne extract AE-0007       # live: extract one report with the cheap model
    python -m verdanne cache AE-0007 AE-0008 # live, lab 2: same stable prefix, the second call reads the cache
    python -m verdanne allowlists            # lab 3: tools per agent, integration per resource, offline
    python -m verdanne investigate           # live, lab 3: the orchestrator's plan, then every worker
    python -m verdanne capacity              # lab 4: the audit day's binding limit, routes, the batch join, offline
    python -m verdanne batch                 # live, lab 4: a 2-request screening batch, polled until it ends
    python -m verdanne evaluate              # lab 5: eval sets, judge agreement, paired comparison, release report
    python -m verdanne judge                 # live, lab 5: the rubric judge on three labelled narratives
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


def show_capacity() -> None:
    from .batches import join_results
    from .capacity import (binding_limit, burst_requests_per_minute, cache_hit_rate, effective_limits,
                           recommended_limits, required_rates, shape_from)
    from .router import route

    profile = data.traffic_profile()
    day = profile["audit_day"]
    workspace = profile["workspaces"][day["workspace"]]
    for name in ("ae-intake", "ae-intake-uncached"):
        shape = shape_from(profile["request_shapes"][name])
        tier = profile["organizations"][workspace["organization"]]["tier"]
        limits = effective_limits(profile["tier_limits"][tier][shape.model], workspace["limits"].get(shape.model))
        rates = required_rates(day, shape)
        binding = binding_limit(rates, limits)
        print(f"{name}: {rates.rpm:.0f} RPM, {rates.itpm:,.0f} ITPM, {rates.otpm:,.0f} OTPM "
              f"({rates.cache_read_tpm:,.0f} cache reads not counted) against {limits}")
        print(f"    {', '.join(binding.reasons)}, utilisation "
              f"{', '.join(f'{key} {value:.0%}' for key, value in binding.utilisation.items())}, "
              f"headroom {binding.headroom:.0%}; limits to set {recommended_limits(rates)}")
    night = profile["night"]
    rate = night["reports"] / (night["window_hours"] * 60)
    print(f"night backlog, {rate:.3f} requests/min: cache hit rate {cache_hit_rate(rate, 1):.0%} in one workspace, "
          f"{cache_hit_rate(rate, 3):.0%} split over three; burst {burst_requests_per_minute(day)} requests/min")
    for job in [{"id": "ae-intake-backlog", "data_class": "phi", "deadline_hours": 10},
                profile["literature_batch_w05"]["job"],
                {"id": "site-query", "data_class": "public", "deadline_hours": 0}]:
        decision = route(job)
        print(f"{decision.job:26} {decision.surface:16} {decision.organization:17} {', '.join(decision.reasons)}")
    batch = profile["literature_batch_w05"]
    joined = join_results([{"custom_id": custom_id, "params": {}} for custom_id in batch["custom_ids"]],
                          data.batch_results_text())
    print(f"week-5 batch: {len(joined.succeeded)} succeeded, resubmit "
          f"{[request['custom_id'] for request in joined.resubmit]}")
    for custom_id, reason in sorted(joined.reasons.items()):
        print(f"    {custom_id:12} {reason}")
    print(f"    notes: {', '.join(joined.notes)}")


def batch_live() -> None:
    import anthropic

    from .batches import build_batch, screening_params, submit_and_join, verdict

    client, config = anthropic.Anthropic(), Config()
    abstracts = data.signal_data()["abstracts"][:2]
    job = {"id": "literature-screening-live", "data_class": "public", "deadline_hours": 168, "requests": 2}
    batch = build_batch(job, [(abstract["id"], screening_params(abstract, config)) for abstract in abstracts], config)
    batch_id, joined, seconds = submit_and_join(client, batch)
    print(f"--- {batch_id} ended in {seconds:.0f} s")
    total = 0.0
    for custom_id, message in joined.succeeded.items():
        usage = message["usage"]
        total += cost_usd(config.cheap_model, usage["input_tokens"], usage["output_tokens"]) / 2  # batch: half price
        print(f"    {custom_id}: {verdict(message)}  ({usage['input_tokens']} in / {usage['output_tokens']} out)")
    print(f"    reasons {joined.reasons}; resubmit {[request['custom_id'] for request in joined.resubmit]}")
    print(f"=== total ${total:.6f} at the batch price")


def show_evaluation() -> None:
    from .compare import compare
    from .criteria import load_criteria, migration_response, release_report, render_report
    from .evalset import build_evalset, check_evalset
    from .graders import judge_agreement, measure

    pool = data.eval_pool()
    mix, examples = pool["production_mix"], pool["prompt_v2_examples"]
    print(f"vendor set: {', '.join(check_evalset(pool['vendor_evalset'], mix, examples)) or 'ok'}")
    evalset = build_evalset(mix, pool["pool"], 60, examples)
    print(f"stratified set: {len(evalset)} cases, {sum(case['serious'] for case in evalset)} serious, "
          f"{sum(case['audit_day'] for case in evalset)} on audit days; "
          f"{', '.join(check_evalset(evalset, mix, examples)) or 'no reason to doubt it'}")
    agreements = {}
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        agreement = agreements[model] = judge_agreement(data.physician_labels(), model)
        print(f"judge {model}: {agreement.agreed}/{agreement.cases} of Dr. Kaya's labels, "
              f"{'trusted' if agreement.trusted else ', '.join(agreement.reasons)}")
    cases, runs = {case["id"]: case for case in evalset}, data.eval_runs()
    for metric in ("fields", "seriousness", "narrative"):
        result = compare(runs, cases, metric, agreements=agreements)
        print(f"paired {metric:11} {result.cases} cases, {result.mean_baseline:.3f} -> {result.mean_candidate:.3f} "
              f"({result.mean_difference:+.3f} +/- {result.standard_error:.3f}), noise {result.noise_sd:.3f}, "
              f"trials needed {result.trials_needed}, baseline only {result.discordant['baseline_only']}, "
              f"{', '.join(result.reasons) or '-'}")
    criteria_file = data.release_criteria()
    criteria, dropped = load_criteria(criteria_file, criteria_file["run_date"])
    report = release_report(criteria, measure(runs, cases, "baseline", agreements=agreements),
                            measure(runs, cases, "candidate", agreements=agreements))
    print(f"dropped: {', '.join(dropped) or '-'}")
    print(render_report(report, "Seriousness triage and narratives: Sonnet 5.5 (v1) -> Haiku 5.5 (v2)"))
    print(f"migration: {migration_response(report).reasons}")


def judge_live() -> None:
    import anthropic

    from .graders import judge

    client, config, total = anthropic.Anthropic(), Config(), 0.0
    for record in [record for record in data.physician_labels() if record["id"] in ("N-01", "N-03", "N-04")]:
        result = judge(client, record["narrative"], record["facts"], record["drafted_by"], config)
        cost = cost_usd(config.judge_model, result.input_tokens, result.output_tokens)
        total += cost
        print(f"--- {record['id']}: Dr. Kaya {record['physician_label']}, judge {result.verdict} "
              f"({result.stop_reason}, {result.input_tokens} in / {result.output_tokens} out, ${cost:.5f})")
        print(f"    {result.explanation}")
    print(f"=== total ${total:.5f}")


if __name__ == "__main__":
    command = sys.argv[1:2]
    if command == ["evaluate"]:
        show_evaluation()
    elif command == ["judge"]:
        judge_live()
    elif command == ["capacity"]:
        show_capacity()
    elif command == ["batch"]:
        batch_live()
    elif command == ["allowlists"]:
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
