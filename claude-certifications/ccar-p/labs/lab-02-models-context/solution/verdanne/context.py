"""How a long-running agent keeps its context useful, on a feature its organisation's arrangement covers.

    question (first yes wins)                     strategy          feature checked against the table
    -------------------------------------------   ---------------   ---------------------------------
    findings must survive a new window?           memory_tool       memory_tool (client-side storage)
    old tool results dominate the context?        context_editing   context_editing
    one conversation outgrows the window?         compaction        threshold_compaction
    none of these                                 none              -
    the feature is not covered, or the            client_trim       reason: the eligibility violation
    arrangement is unknown                        (you trim and summarise in your own code)
"""

from dataclasses import dataclass, field

from .eligibility import check_features

FEATURES = {"memory_tool": "memory_tool", "context_editing": "context_editing", "compaction": "threshold_compaction"}


@dataclass
class ContextChoice:
    profile: str
    strategy: str  # "memory_tool" | "context_editing" | "compaction" | "client_trim" | "none"
    feature: str | None = None
    reasons: list[str] = field(default_factory=list)


def choose_context_strategy(profile: object, arrangement: object) -> ContextChoice:
    profile = profile if isinstance(profile, dict) else {}
    name = str(profile.get("id", "?"))
    if profile.get("state_across_windows") is True:
        strategy = "memory_tool"
    elif profile.get("tool_heavy") is True:
        strategy = "context_editing"
    elif profile.get("grows") is True:
        strategy = "compaction"
    else:
        return ContextChoice(name, "none")
    violations = check_features([FEATURES[strategy]], arrangement)
    if violations:
        # Never send a context_management edit the arrangement does not cover: do the work client-side.
        return ContextChoice(name, "client_trim", None, [violation.reason for violation in violations])
    return ContextChoice(name, strategy, FEATURES[strategy])
