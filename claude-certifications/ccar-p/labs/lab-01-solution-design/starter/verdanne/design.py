"""The Safety Desk design, decided from each workload's stated requirements (`data/workloads.json`).

The previous vendor's draft: one multi-agent system on Managed Agents for everything, the literature screening
and the intake backlog on the Message Batches API "for the 50 % discount", and automatic submission to the
authority above 0.95 confidence. Replace it with decisions the tests can check.
"""

from dataclasses import dataclass, field

from .config import Config

PATTERNS = ("single_call", "chaining_with_gate", "routing", "orchestrator_workers", "single_agent")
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
    """One of PATTERNS, from steps_known_in_advance, intermediate_checkable, subtasks_independent, categories,
    open_ended and tightly_coupled."""
    raise NotImplementedError("TODO lab 1 step 1: the simplest pattern that meets the stated requirement")


def choose_surface(workload: dict, config: Config | None = None) -> Design:
    """The full design of a workload: pattern, surface, organisation, features (surface + features_needed),
    reasons, and whether the organisation's arrangement covers every feature."""
    raise NotImplementedError("TODO lab 1 step 2: organisation from the data class, then the surface")


def gate_for(action: object, volume_per_day: float = 0, confidence: float | None = None,
             config: Config | None = None) -> Gate:
    """Who must look at an action before or after it happens."""
    raise NotImplementedError("TODO lab 1 step 3: a person decides what cannot be undone")
