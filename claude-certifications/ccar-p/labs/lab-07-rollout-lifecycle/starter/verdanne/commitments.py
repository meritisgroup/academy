"""Promise only what you can test: a linter for the commitments in a statement of work.

Oren's draft (`data/sow-draft.md`) promises deterministic answers, a model for five years, narratives that always
cite their sources, a triage that never misses, no data retained, and a launch checklist without a spend limit.

    kind                          what the clause promises                         the fact that rules it out
    ----------------------------  -----------------------------------------------  ---------------------------------------
    determinism                   identical, reproducible or deterministic          glossary; temperature removed
                                  outputs; temperature 0
    model_for_term                a named model for a term, a period or a date     model deprecations page
    absolute_behaviour            always, never, every, 100 %, guaranteed, about   a measured rate on an agreed set
                                  what the model produces (not what a person does)
    retention_without_exceptions  nothing retained, without the exceptions         API and data retention page
    missing_spend_cap             a launch checklist without a spend limit         labs 4 and 6
    unreadable                    a statement of work that is not text             -

Each finding carries the clause, the reason `commitment:<kind>` and a rewrite Verdanne can test. The facts and their
dates are in `data/model-lifecycle.json`.
"""

from dataclasses import dataclass

from .config import Config


@dataclass(frozen=True)
class Finding:
    kind: str
    clause: str
    text: str
    rewrite: str

    @property
    def reason(self) -> str:
        return f"commitment:{self.kind}"


def lint_commitments(sow: object, config: Config | None = None) -> list[Finding]:
    raise NotImplementedError("TODO lab 7 step 4: one finding per commitment Verdanne cannot keep, with its rewrite")
