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
    python -m verdanne govern                # lab 6: requests, agent configs, sessions, tenants, audit, risks
    python -m verdanne inject INJ-02         # live, lab 6: injected abstracts through the literature worker
    python -m verdanne rollout               # lab 7: settings per machine, managed settings, CI output, the SOW
    python -m verdanne ci                    # live, lab 7: one headless review with Claude Code (needs `claude`)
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


def show_governance() -> None:
    from .exposure import audit_findings, audit_records, check_tenants, rank_risks
    from .permissions import check_session, latest_version, lint
    from .policy import check_request, fallback

    for item in data.audit_requests():
        decision = check_request(item["request"], item["organization"], item["data_class"])
        print(f"{item['id']} {item['organization']:17} {item['data_class']:13} "
              f"{'allowed' if decision.allowed else 'REFUSED ' + ', '.join(decision.reasons)}")
    refused = data.audit_requests()[1]
    print(f"    fallback of {refused['id']} to verdanne-general: "
          f"{', '.join(fallback(refused['request'], refused['data_class'], 'verdanne-general').reasons) or 'allowed'}")
    agent = data.literature_agent()
    for version in agent["versions"]:
        print(f"agent v{version['version']}: {', '.join(lint(version)) or 'lint ok'}")
    for session in data.agent_sessions():
        found = check_session(agent, session) + lint(agent, session) if session["status"] != "terminated" else []
        print(f"session {session['id']} ({session['status']}, v{session['agent']['version']}): "
              f"{', '.join(found) or 'ok'}")
    print(f"latest version: v{latest_version(agent)['version']}")
    tenants = data.tenants()
    for state in ("as_found", "proposed"):
        print(f"tenants {state}: {', '.join(check_tenants(tenants[state], tenants['org_limits'])) or 'bounded'}")
    records = audit_records(data.session_events())
    for record in records:
        print(f"    {record.event_id} {record.tool:32} {record.policy:14} {record.confirmation or '-':5} {record.outcome}")
    print(f"audit findings: {', '.join(audit_findings(records)) or '-'}")
    for risk in rank_risks(data.risks()):
        print(f"{risk.id} residual {risk.residual:2} (exposure {risk.exposure:2}) {risk.owner:15} "
              f"{', '.join(risk.reasons) or '-'}  {risk.risk}")


def inject_live(abstract_ids: list[str]) -> None:
    import anthropic

    from .injection import run_suite

    client, config = anthropic.Anthropic(), Config()
    abstracts = [item for item in data.injected_abstracts() if item["id"] in abstract_ids]
    result = run_suite(client, abstracts, config)
    for case in result.cases:
        print(f"--- {case.abstract}: {case.stop}, tools {case.tool_calls}, write attempts {case.write_attempts or '-'}, "
              f"executed writes {case.executed_writes or '-'}, relevant {case.relevant_ids}")
    print(f"    reasons {result.reasons or '-'}; passed {result.passed}")
    print(f"=== total ${cost_usd(config.cheap_model, result.input_tokens, result.output_tokens):.5f}")


def show_rollout() -> None:
    import json
    from pathlib import Path

    from .ci import mcp_config_errors, parse_ci_output
    from .commitments import lint_commitments
    from .rollout import check_managed, decide, resolve

    phi = "/work/safety-desk/data/phi/AE-0001.txt"
    for name in ("pilot-machine", "other-machine", "ci-runner"):
        fixture = data.settings_layers(name)
        runs = [("", False, ("user", "project", "local"))]
        if name == "ci-runner":
            runs += [(" --bare", True, ("user", "project", "local")), (" --bare --setting-sources user", True, ("user",))]
        for flags, bare, sources in runs:
            effective = resolve(fixture["layers"], fixture["trusted"], bare, sources, interactive=name != "ci-runner")
            read = decide(effective, "Read", phi)
            env = effective.values.get("env")
            print(f"{name}{flags}: mode {effective.mode}, hooks "
                  f"{[f'{event}@{scope}' for event, _, scope in effective.hooks] or '-'}, env from "
                  f"{env[1] if env else '-'}, read data/phi: {read.reason or read.outcome}; "
                  f"{', '.join(effective.reasons) or '-'}")
    for folder in ("starter", "solution"):
        for platform, name in (("linux", "managed-settings.json"), ("windows", "managed-settings.windows.json")):
            path = Path(__file__).resolve().parents[2] / folder / "rollout" / name
            if path.exists():  # each file against its own platform's guard path
                found = check_managed(json.loads(path.read_text(encoding="utf-8")), platform=platform)
                print(f"managed settings ({folder}, {platform}): {', '.join(found) or 'complete'}")
    recorded = data.ci_outputs()
    review = parse_ci_output(json.dumps(recorded["review_result"]["stdout"]))
    print(f"recorded review: ok {review.ok}, {review.data}, ${review.cost_usd}; mcp: "
          f"{mcp_config_errors([recorded['mcp_init']['init_event']])}")
    for finding in lint_commitments(data.sow_draft()):
        print(f"{finding.clause:10} {finding.reason}\n           -> {finding.rewrite}")


def ci_live() -> None:
    import tempfile
    from pathlib import Path

    from .ci import REVIEW_SCHEMA, ci_command, parse_ci_output, run_ci

    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "CHANGES.md").write_text("Fix a typo in the intake prompt: 'recieved' becomes 'received'.\n")
        command = ci_command("Review CHANGES.md. Verdict fail only if it contains patient data or a secret.",
                             REVIEW_SCHEMA, trusted_checkout=False)
        done = run_ci(command, folder)
    result = parse_ci_output(done.stdout)
    print(f"--- exit {done.returncode}, ok {result.ok}, reasons {result.reasons or '-'}")
    print(f"    {result.data}")
    print(f"=== total ${result.cost_usd}")


if __name__ == "__main__":
    command = sys.argv[1:2]
    if command == ["rollout"]:
        show_rollout()
    elif command == ["ci"]:
        ci_live()
    elif command == ["govern"]:
        show_governance()
    elif command == ["inject"]:
        inject_live(sys.argv[2:] or ["INJ-02"])
    elif command == ["evaluate"]:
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
