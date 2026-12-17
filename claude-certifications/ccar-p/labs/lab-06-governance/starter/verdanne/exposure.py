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
    agent.message                         nothing: what the agent says it did is not a record of what it did
    finding: an irreversible tool that ran without a confirmation   irreversible_without_approval:<event>:<tool>
"""

import math
from dataclasses import dataclass, field

from .config import Config
from .permissions import effect_of

METRICS = ("rpm", "itpm", "otpm")
TOOL_EVENTS = {"agent.tool_use": "agent", "agent.mcp_tool_use": "mcp", "agent.custom_tool_use": "custom"}
OUTCOMES_READ_AS = {"allow": "always_allow", "ask": "always_ask"}  # old events without `evaluation`


def check_tenants(state: object, org_limits: object) -> list[str]:
    """Empty when every sponsor is bounded by its own workspace and the bounds fit in the organisation's. A sponsor
    with no model named is `tenant_unbounded:<sponsor>:models`; no sponsors, or a state that is not made of
    mappings, is never clean (`tenant_unbounded:?:no_sponsors`, `tenant_unbounded:?:state_unreadable`)."""
    raise NotImplementedError("TODO lab 6 step 3: one bounded workspace per sponsor")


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
    """One record per tool call, from the platform's events only. A tool event of a type nobody knows
    (`agent.*tool*`) is an `unreadable` record, never skipped. A confirmation counts only if it comes after its
    call in the list, and when one call has both a deny and an allow its outcome is `unreadable`."""
    raise NotImplementedError("TODO lab 6 step 3: the audit from the platform's events")


def audit_findings(records: list[AuditRecord]) -> list[str]:
    raise NotImplementedError("TODO lab 6 step 3: irreversible calls that ran without a person")


@dataclass(frozen=True)
class RankedRisk:
    id: str
    risk: str
    owner: str
    exposure: int  # likelihood x impact, before controls
    residual: int  # after the controls that are enforced; equal to exposure when none is
    reasons: tuple[str, ...] = ()


def rank_risks(risks: object, config: Config | None = None) -> list[RankedRisk]:
    """Highest residual exposure first, then highest exposure, then id. ValueError risk_invalid:<id>,
    risk_duplicate:<id>. A claimed reduction without an enforced control does not count: control_not_enforced."""
    raise NotImplementedError("TODO lab 6 step 5: rank by what is left once only enforced controls count")
