"""How much damage one tenant, one agent or one claim can do: limits per sponsor, an audit built from the
platform's events, and the risk register ranked by what is left once only enforced controls count.

Workspaces (workspaces page, checked 2026-12-17): a workspace limit can keep a workspace below the organisation's
limits, never above; an unset limit matches the organisation's; organisation-wide limits always apply, even when
workspace limits add up to more; the default workspace's spend limit might not count or stop some usage.

    check                                                    reason
    -------------------------------------------------------  --------------------------------------------------
    a sponsor on the default workspace, or none               tenant_unbounded:<sponsor>:default_workspace
    a sponsor's workspace nobody defined                      tenant_unbounded:<sponsor>:workspace_unknown
    two sponsors in one workspace                             tenant_shared_workspace:<workspace>
    spend limit unset, not a number, or not below the org's   tenant_unbounded:<sponsor>:spend
    rpm, itpm or otpm unset, or not below the org's, for a    tenant_unbounded:<sponsor>:<metric>:<model>
      model the sponsor uses
    sponsors' limits adding up to more than the org's         tenants_oversubscribed:<metric>[:<model>]

    audit record from                     outcome
    ------------------------------------  ----------------------------------------------------------------------
    evaluated_permission allow            ran
    ask, then user.tool_confirmation      ran (allow) or denied (deny); waiting while no confirmation exists
    deny                                  denied; no `evaluation` means the tool was not enabled (not_enabled)
    anything unreadable                   unreadable, kept and reported, never skipped
    a tool event of a type nobody knows (agent.*tool*)   unreadable, reported: a new type is not a pass
    a confirmation before its call, or deny and allow     ignored (waiting); contradictory: unreadable
    agent.message                         nothing: what the agent says it did is not a record of what it did
    finding: an irreversible tool that ran without a confirmation   irreversible_without_approval:<event>:<tool>
"""

import math
import re
from dataclasses import dataclass, field

from .config import Config
from .permissions import effect_of

METRICS = ("rpm", "itpm", "otpm")
TOOL_EVENTS = {"agent.tool_use": "agent", "agent.mcp_tool_use": "mcp", "agent.custom_tool_use": "custom"}
OUTCOMES_READ_AS = {"allow": "always_allow", "ask": "always_ask"}  # old events without `evaluation`


def _limit(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return None
    return float(value)


def check_tenants(state: object, org_limits: object) -> list[str]:
    """Empty when every sponsor is bounded by its own workspace and the bounds fit in the organisation's."""
    if not isinstance(state, dict) or not isinstance(org_limits, dict):
        return ["tenant_unbounded:?:state_unreadable"]
    sponsors, workspaces = state.get("sponsors") or {}, state.get("workspaces") or {}
    org_spend, org_rate = _limit(org_limits.get("monthly_spend_usd")), org_limits.get("rate") or {}
    if not isinstance(sponsors, dict) or not isinstance(workspaces, dict) or not isinstance(org_rate, dict):
        return ["tenant_unbounded:?:state_unreadable"]
    if not sponsors:
        return ["tenant_unbounded:?:no_sponsors"]  # nothing to check is not a clean bill
    reasons: list[str] = []
    owners: dict[str, str] = {}
    totals: dict[tuple[str, str], float] = {}
    for sponsor, details in sponsors.items():
        workspace = details.get("workspace") if isinstance(details, dict) else None
        if not isinstance(workspace, str) or workspace.strip().casefold() in ("", "default"):
            reasons.append(f"tenant_unbounded:{sponsor}:default_workspace")
            continue
        if workspace in owners:
            reasons.append(f"tenant_shared_workspace:{workspace}")
            continue
        owners[workspace] = sponsor
        limits = workspaces.get(workspace)
        if not isinstance(limits, dict):
            reasons.append(f"tenant_unbounded:{sponsor}:workspace_unknown")
            continue
        spend = _limit(limits.get("monthly_spend_usd"))
        if spend is None or org_spend is None or spend >= org_spend:
            reasons.append(f"tenant_unbounded:{sponsor}:spend")
        else:
            totals[("spend", "")] = totals.get(("spend", ""), 0) + spend
        models = details.get("models")
        if not isinstance(models, list) or not models:
            reasons.append(f"tenant_unbounded:{sponsor}:models")  # no model named: no rate bound was checked
            models = []
        for model in models:
            rate = (limits.get("rate") or {}).get(model) if isinstance(limits.get("rate"), dict) else None
            ceiling = org_rate.get(model) if isinstance(model, str) else None
            for metric in METRICS:
                value = _limit(rate.get(metric)) if isinstance(rate, dict) else None
                top = _limit(ceiling.get(metric)) if isinstance(ceiling, dict) else None
                if value is None or top is None or value >= top:
                    reasons.append(f"tenant_unbounded:{sponsor}:{metric}:{model}")
                else:
                    totals[(metric, model)] = totals.get((metric, model), 0) + value
    for (metric, model), total in sorted(totals.items()):
        top = org_spend if metric == "spend" else _limit((org_rate.get(model) or {}).get(metric))
        if top is not None and total > top:
            reasons.append("tenants_oversubscribed:spend" if metric == "spend"
                           else f"tenants_oversubscribed:{metric}:{model}")
    return reasons


@dataclass(frozen=True)
class AuditRecord:
    event_id: str
    tool: str
    server: str | None
    permission: str | None  # allow | ask | deny, as the event says
    policy: str  # always_allow | always_ask | auto | not_enabled | unknown:<type> | unreadable
    reason_code: str | None
    confirmation: str | None  # allow | deny, from user.tool_confirmation
    outcome: str  # ran | denied | waiting | unreadable
    at: str | None


def audit_records(events: object) -> list[AuditRecord]:
    """One record per tool call, from the platform's events only."""
    if not isinstance(events, list):
        return [AuditRecord("?", "?", None, None, "unreadable", None, None, "unreadable", None)]
    confirmations: dict[str, list[tuple[int, str]]] = {}  # tool_use_id -> [(position, result)]
    for position, event in enumerate(events):
        if isinstance(event, dict) and event.get("type") == "user.tool_confirmation" \
                and isinstance(event.get("tool_use_id"), str) and event.get("result") in ("allow", "deny"):
            confirmations.setdefault(event["tool_use_id"], []).append((position, event["result"]))
    records = []
    for index, event in enumerate(events):
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            records.append(AuditRecord(f"#{index}", "?", None, None, "unreadable", None, None, "unreadable", None))
            continue
        if event["type"] not in TOOL_EVENTS:
            if re.fullmatch(r"agent\..*tool.*", event["type"]):  # agent.tool_use_v2, agent.thread_tool_use, ...
                records.append(AuditRecord(event["id"] if isinstance(event.get("id"), str) else f"#{index}", "?", None,
                                           None, f"unknown:{event['type']}", None, None, "unreadable",
                                           event.get("processed_at")))
            continue
        event_id = event.get("id") if isinstance(event.get("id"), str) else f"#{index}"
        name = event.get("name") if isinstance(event.get("name"), str) else "?"
        server = event.get("mcp_server_name") if TOOL_EVENTS[event["type"]] == "mcp" else None
        tool = f"{server}.{name}" if server else name
        permission = event.get("evaluated_permission")
        evaluation = event.get("evaluation")
        reason_code = None
        if permission not in ("allow", "ask", "deny") or not isinstance(event.get("id"), str) or name == "?":
            records.append(AuditRecord(event_id, tool, server, None, "unreadable", None, None, "unreadable",
                                       event.get("processed_at")))
            continue
        if evaluation is None:
            policy = OUTCOMES_READ_AS.get(permission, "not_enabled")
        elif isinstance(evaluation, dict) and isinstance(evaluation.get("type"), str):
            kind = evaluation["type"]
            policy = kind if kind in ("always_allow", "always_ask", "auto") else f"unknown:{kind}"  # tolerated
            nested = evaluation.get("evaluated_permission")
            if isinstance(nested, dict) and isinstance(nested.get("reason_code"), str):
                reason_code = nested["reason_code"]
        else:
            policy = "unreadable"
        later = {result for position, result in confirmations.get(event_id, []) if position > index}
        confirmation = next(iter(later)) if len(later) == 1 else None
        if len(later) > 1:  # deny and allow for one call: nobody can say what ran
            records.append(AuditRecord(event_id, tool, server, permission, policy, reason_code, None, "unreadable",
                                       event.get("processed_at")))
            continue
        if permission == "allow":
            outcome = "ran"
        elif permission == "deny":
            outcome = "denied"
        else:
            outcome = {"allow": "ran", "deny": "denied"}.get(confirmation, "waiting")
        records.append(AuditRecord(event_id, tool, server, permission, policy, reason_code, confirmation, outcome,
                                   event.get("processed_at")))
    return records


def audit_findings(records: list[AuditRecord]) -> list[str]:
    reasons = []
    for record in records:
        if record.outcome == "unreadable":
            reasons.append(f"event_unreadable:{record.event_id}")
        elif record.outcome == "ran" and record.confirmation != "allow" and effect_of(record.tool) == "irreversible":
            reasons.append(f"irreversible_without_approval:{record.event_id}:{record.tool}")
    return reasons


@dataclass(frozen=True)
class RankedRisk:
    id: str
    risk: str
    owner: str
    exposure: int  # likelihood x impact, before controls
    residual: int  # after the controls that are enforced; equal to exposure when none is
    reasons: tuple[str, ...] = ()


def _score(value: object, scale: int) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= scale else None


def rank_risks(risks: object, config: Config | None = None) -> list[RankedRisk]:
    """Highest residual exposure first, then highest exposure, then id. ValueError risk_invalid:<id>,
    risk_duplicate:<id>. A claimed reduction without an enforced control does not count: control_not_enforced."""
    config = config or Config()
    if not isinstance(risks, list) or not risks:
        raise ValueError("risk_invalid:register")
    ranked, seen = [], set()
    for risk in risks:
        rid = risk.get("id") if isinstance(risk, dict) else None
        if not isinstance(rid, str) or not rid:
            raise ValueError(f"risk_invalid:{rid!r}")
        if rid in seen:
            raise ValueError(f"risk_duplicate:{rid}")
        seen.add(rid)
        likelihood = _score(risk.get("likelihood"), config.risk_scale)
        impact = _score(risk.get("impact"), config.risk_scale)
        claimed = _score(risk.get("residual_likelihood", risk.get("likelihood")), config.risk_scale)
        controls = risk.get("controls", [])
        if None in (likelihood, impact, claimed) or claimed > likelihood or not isinstance(controls, list):
            raise ValueError(f"risk_invalid:{rid}")
        enforced = any(isinstance(c, dict) and c.get("kind") == "enforced" for c in controls)
        reasons = []
        if claimed < likelihood and not enforced:
            reasons.append(f"control_not_enforced:{rid}")
        residual = (claimed if enforced else likelihood) * impact
        ranked.append(RankedRisk(rid, str(risk.get("risk", "")), str(risk.get("owner", "")), likelihood * impact,
                                 residual, tuple(reasons)))
    return sorted(ranked, key=lambda r: (-r.residual, -r.exposure, r.id))
