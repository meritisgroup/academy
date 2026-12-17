"""How a long-running agent keeps its context useful (`data/agent-profiles.json`).

The signal-investigation agent loses its early findings after about an hour. Pick, per agent, the context
strategy its growth calls for, on a feature its organisation's data arrangement covers (lab 1's check_features).
"""

from dataclasses import dataclass, field

from .eligibility import check_features  # noqa: F401  (lab 1: which features an arrangement covers)


@dataclass
class ContextChoice:
    profile: str
    strategy: str  # "memory_tool" | "context_editing" | "compaction" | "client_trim" | "none"
    feature: str | None = None
    reasons: list[str] = field(default_factory=list)


def choose_context_strategy(profile: object, arrangement: object) -> ContextChoice:
    """From state_across_windows, tool_heavy and grows; fall back to client_trim when the arrangement does not
    cover the feature."""
    raise NotImplementedError("TODO lab 2 step 3: a context strategy the arrangement covers")
