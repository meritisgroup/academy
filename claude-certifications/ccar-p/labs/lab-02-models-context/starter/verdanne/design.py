"""The Safety Desk design, decided from each workload's stated requirements, in this order:

    question                                   answer                                      reason
    -----------------------------------------  ------------------------------------------  ------------------------------
    open-ended, parallel, not coupled?         orchestrator_workers                        open_ended_parallel
    open-ended or steps unknown?               single_agent (never split coupled work)     coupled_single_agent if coupled
    several categories, each its own handling? routing
    intermediate result checkable in code?     chaining_with_gate
    otherwise                                  single_call

    data class (anything unknown counts as PHI) organisation, then surface
    -----------------------------------------  ------------------------------------------  ------------------------------
    PHI                                        verdanne-phi, messages_api, whatever else    phi_requires_hipaa_org
    interactive                                verdanne-general, messages_api, streaming    interactive_needs_streaming
    long-running and open-ended                verdanne-general, managed_agents             long_running_managed_agents
    deadline >= batch_min_deadline_hours       verdanne-general, message_batches            deadline_allows_batch
    otherwise                                  verdanne-general, messages_api
    (a batch may run the full 24 h and expire: a deadline of at least 24 h, with margin to resubmit)

    action                                     gate                                        reason
    -----------------------------------------  ------------------------------------------  ------------------------------
    irreversible, regulatory, or not stated    named_approver (its accountable role)       irreversible_needs_named_approver
    reversible, high volume                    review_sample
    reversible, low volume                     none
    reversible, volume garbled (NaN, < 0, text)  review_sample
    The model's confidence never changes the gate.
"""

from dataclasses import dataclass, field

from . import data
from .config import Config
from .eligibility import check_features, normalize

PATTERNS = ("single_call", "chaining_with_gate", "routing", "orchestrator_workers", "single_agent")
NOT_PHI = {"public", "pseudonymised"}  # everything else, including a typo or nothing, is treated as PHI
PHI_ORG, GENERAL_ORG = "verdanne-phi", "verdanne-general"


@dataclass
class Design:
    workload: str
    pattern: str
    surface: str
    organization: str
    features: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    feasible: bool = True


@dataclass
class Gate:
    action: str
    kind: str  # "named_approver" | "review_sample" | "none"
    role: str | None = None
    reasons: list[str] = field(default_factory=list)


def choose_pattern(workload: dict) -> str:
    if workload.get("open_ended") and workload.get("subtasks_independent") and not workload.get("tightly_coupled"):
        return "orchestrator_workers"
    if workload.get("open_ended") or not workload.get("steps_known_in_advance"):
        return "single_agent"
    if len(workload.get("categories") or []) >= 2:
        return "routing"
    if workload.get("intermediate_checkable"):
        return "chaining_with_gate"
    return "single_call"


def is_phi(workload: dict) -> bool:
    return normalize(workload.get("data_class")) not in NOT_PHI


def choose_surface(workload: dict, config: Config | None = None) -> Design:
    config = config or Config()
    pattern = choose_pattern(workload)
    reasons = []
    if pattern == "orchestrator_workers":
        reasons.append("open_ended_parallel")
    if pattern == "single_agent" and workload.get("tightly_coupled"):
        reasons.append("coupled_single_agent")

    if is_phi(workload):
        # The deadline or the run length may say batch or Managed Agents: neither is HIPAA-eligible.
        organization, surface = PHI_ORG, "messages_api"
        reasons.append("phi_requires_hipaa_org")
    elif workload.get("interactive"):
        organization, surface = GENERAL_ORG, "messages_api"
        reasons.append("interactive_needs_streaming")
    elif workload.get("long_running") and workload.get("open_ended"):
        organization, surface = GENERAL_ORG, "managed_agents"
        reasons.append("long_running_managed_agents")
    elif (workload.get("deadline_hours") or 0) >= config.batch_min_deadline_hours:
        organization, surface = GENERAL_ORG, "message_batches"
        reasons.append("deadline_allows_batch")
    else:
        organization, surface = GENERAL_ORG, "messages_api"

    features = [surface, *(workload.get("features_needed") or [])]
    arrangement = data.organizations()[organization]["arrangement"]
    violations = check_features(features, arrangement)
    reasons += [violation.reason for violation in violations]
    return Design(workload.get("id", "?"), pattern, surface, organization, features, reasons, feasible=not violations)


def gate_for(action: object, volume_per_day: float = 0, confidence: float | None = None,
             config: Config | None = None) -> Gate:
    """`confidence` is accepted and ignored on purpose: a score never replaces the person accountable."""
    config = config or Config()
    if not isinstance(action, dict):
        return Gate(repr(action), "named_approver", "unassigned", ["irreversible_needs_named_approver"])
    name = str(action.get("name", "?"))
    # Only an explicit True / False counts: a missing or garbled flag is treated as the dangerous case.
    if action.get("reversible") is not True or action.get("regulatory") is not False:
        return Gate(name, "named_approver", action.get("accountable_role") or "unassigned",
                    ["irreversible_needs_named_approver"])
    # A garbled volume (NaN, negative, text, bool, None) is the cautious branch too: sample, never skip.
    volume_known = (isinstance(volume_per_day, (int, float)) and not isinstance(volume_per_day, bool)
                    and 0 <= volume_per_day < float("inf") or volume_per_day == float("inf"))
    if not volume_known or volume_per_day >= config.sample_review_min_volume:
        return Gate(name, "review_sample")
    return Gate(name, "none")
