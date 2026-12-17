"""Promise only what you can test: a linter for the commitments in a statement of work.

Oren's draft promises "deterministic answers (temperature set to 0)", "Claude Sonnet 5.5 for the five-year term",
narratives that "always cite" their sources, a triage that "never misses", no data retained, and a launch checklist
without a spend limit. Each is a sentence the platform does not let Verdanne keep, or one nobody can check.

    kind                          what the clause promises                         why Verdanne cannot keep it as written
    ----------------------------  -----------------------------------------------  ---------------------------------------
    determinism                   identical, reproducible or deterministic          not deterministic even at temperature 0
                                  outputs; temperature 0                            (glossary); temperature removed in 2026-10-21 (400)
    model_for_term                a named model for a term, a period or a date     a retirement date that is "not sooner
                                                                                    than", 60 days' notice (deprecations)
    absolute_behaviour            always, never, every, 100 %, guaranteed, about   a measured rate on an agreed set, and
                                  what the model produces (not what a person does)  the human review that covers the rest
    retention_without_exceptions  nothing retained, without the exceptions         kept where the law requires it (no period),
                                                                                    flagged sessions up to 2 years (retention page)
    missing_spend_cap             a launch checklist without a spend limit         a looping job spends until a limit stops
                                                                                    it (labs 4 and 6)
    unreadable                    a statement of work that is not text             nothing proves the absence of the rest

The linter reads the text as a reviewer would: compatibility form, invisible characters and soft hyphens removed,
words cut at a line end joined, markdown emphasis dropped, case folded. Each finding carries the clause, the reason
`commitment:<kind>` and a rewrite Verdanne can test. A linter is a reviewer's aid: it finds the phrasings it knows,
so a clean result means "none of these", not "no unsafe commitment".
"""

import re
import unicodedata
from dataclasses import dataclass

from . import data
from .config import Config

REWRITES = {
    "determinism": "Verdanne reruns the agreed evaluation set at each release and reports every criterion against the "
                   "tolerance bands of Annex B. Identical wording from one run to the next is not promised: the API is "
                   "not fully deterministic even at temperature 0, and temperature, top_p and top_k are removed in API "
                   "version 2026-10-21 (a request that sets one is refused with a 400, whatever the value; before "
                   "that version Claude 4.7 and later already refused a non-default value).",
    "model_for_term": "Verdanne runs {name} ({model_id}) at launch. When Anthropic announces its retirement (at least "
                      "{notice} days' notice for a public model; the tentative date is {date}), Verdanne moves to the "
                      "recommended replacement within the notice period, after a paired evaluation against every "
                      "agreed criterion, and gives the Sponsor the results before the switch.",
    "absolute_behaviour": "Verdanne reports the rate measured on the agreed evaluation set at each release, the bound it "
                          "must meet, and the human review that covers what the measurement leaves.",
    "retention_without_exceptions": "Sponsor data is processed in Verdanne's HIPAA-ready organisation and retained only "
                                    "as that arrangement documents, except where the law requires retention (no period is stated) or "
                                    "Anthropic's trust and safety systems flag a session (inputs and outputs of a "
                                    "flagged session may be kept up to 2 years).",
    "missing_spend_cap": "Add to the launch checklist: a monthly spend limit on the organisation and on each sponsor "
                         "workspace, below the organisation's cap, with the halt procedure of ADR-004.",
    "unreadable": "Lint the statement of work as text; until then, treat every commitment in it as unchecked.",
}

DETERMINISM = re.compile(
    r"determinis|reproducib|\bidentical\s+(answer|output|result|response|extraction|narrative)"
    r"|\bsame\s+(answer|output|result|response|extraction|narrative)\w*\b.{0,60}\b(every|each|always|every time)\b"
    r"|\b(every|each|always)\b.{0,60}\bsame\s+(answer|output|result|response|extraction|narrative)"
    r"|\btemp(erature)?\b\s*(=|:|of|at|to|set to|is)?\s*(0|0\.0|zero)\b")
DETERMINISM_DENIED = re.compile(r"\b(not|never|no|non)[\s-]+(fully\s+|always\s+)?(determinis|reproducib|identical)")
MODEL = re.compile(r"\b(?:claude[\s-]+)?(sonnet|haiku|opus)[\s-]+(\d+)(?:[.\-](\d+))?\b")
TERM = re.compile(r"\b(term|terms|years?|months?|until|through|throughout|lifetime|life of|duration|guarantee\w*|"
                  r"remains?|always|whole|entire|\d{4})\b")
MIGRATION = re.compile(r"\bmigrat\w*\b")
NO_MIGRATION = re.compile(r"\b(no|not|never|without)\b[^.]{0,30}\bmigrat")
ABSOLUTE = re.compile(r"\b(always|never|every|all|guarantee[sd]?|without (fail|exception)|zero (errors?|miss\w*))\b"
                      r"|\b100\s*%")
MODEL_SUBJECT = re.compile(r"\b(claude|model|ai|assistant|llm|system|safety desk|drafts?|extractions?|outputs?|"
                           r"answers?|narratives?|triage|cites?|citations?|hallucinat\w*|classif\w*)\b")
HUMAN_ACT = re.compile(r"\b(signed|reviewed|approved|confirmed|checked|read) by\b|\bphysicians?\b|\bdr\.|"
                       r"\bperson\b|\bhuman\b|\breviewers?\b")
RETENTION = re.compile(r"\b(no|not|never|zero|nothing)\b.{0,50}\b(retain\w*|retention|stored?|kept|logged|persist\w*)\b"
                       r"|\b(deleted|purged|erased|discarded)\s+(immediately|at once|after (processing|use))")
RETENTION_EXCEPTION = re.compile(r"\b(except|unless|other than|save where|flagged|required by law|legal hold)\b")
CHECKLIST = re.compile(r"\b(launch|go-live|go live|checklist|readiness)\b")
SPEND_CAP = re.compile(r"\b(spend|spending|budget|cost)\s+(limit|cap|ceiling)s?\b|\bmonthly\s+(limit|cap)\b")
CLAUSE_ID = re.compile(r"^\s*(?:[-*+]\s*)?(?:\*\*)?(\d+(?:\.\d+)+)")


@dataclass(frozen=True)
class Finding:
    kind: str
    clause: str
    text: str
    rewrite: str

    @property
    def reason(self) -> str:
        return f"commitment:{self.kind}"


def normalize(text: str) -> str:
    """What a reviewer reads: no soft hyphen, zero-width or full-width trick, no markdown emphasis, one case."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"[*_`]+", "", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def clauses(text: str) -> list[tuple[str, str, str]]:
    """(clause id, section title, clause text), with lines that wrap joined and words cut at a line end rejoined."""
    items, section, current, number = [], "", [], 0

    def close() -> None:
        nonlocal current, number
        if current:
            joined = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", "\n".join(current))
            number += 1
            found = CLAUSE_ID.match(joined)
            items.append((found.group(1) if found else f"{section.split(' ')[0] or '§'}#{number}", section,
                          re.sub(r"\s+", " ", joined).strip()))
            current = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            close()
            section = stripped.lstrip("#").strip()
            section = re.sub(r"^(\d+)\.", r"\1", section)
        elif not stripped:
            close()
        elif re.match(r"^([-*+]\s|\d+(\.\d+)+\s)", stripped):
            close()
            current.append(stripped)
        else:
            current.append(stripped)
    close()
    return items


def _parts(text: str) -> list[str]:
    """A sentence's clauses: an absolute that a person keeps does not excuse one the model must keep."""
    return [part for part in re.split(r"[;:]|,\s+(?:and|but|while|whereas)\s+|\s+but\s+|\.\s", text) if part.strip()]


def _model_rewrite(found: re.Match, config: Config) -> str:
    tier, major, minor = found.group(1), found.group(2), found.group(3)
    model_id = f"claude-{tier}-{major}" + (f"-{minor}" if minor else "")
    known = data.model_lifecycle()["models"].get(model_id)
    name = known["name"] if known else f"Claude {tier.title()} {major}" + (f".{minor}" if minor else "")
    date = f"not sooner than {known['retirement_not_sooner_than']}" if known else "not published"
    return REWRITES["model_for_term"].format(name=name, model_id=model_id, date=date,
                                             notice=config.deprecation_notice_days)


def lint_commitments(sow: object, config: Config | None = None) -> list[Finding]:
    config = config or Config()
    if not isinstance(sow, str) or not sow.strip():
        return [Finding("unreadable", "-", repr(sow)[:80], REWRITES["unreadable"])]
    findings = []
    checklist_seen = checklist_capped = False
    for clause_id, section, text in clauses(sow):
        plain = normalize(text)
        in_checklist = bool(CHECKLIST.search(normalize(section)))
        checklist_seen |= in_checklist
        if in_checklist and SPEND_CAP.search(plain):
            checklist_capped = True
        if DETERMINISM.search(plain) and not DETERMINISM_DENIED.search(plain):
            findings.append(Finding("determinism", clause_id, text, REWRITES["determinism"]))
        model = MODEL.search(plain)
        if model and TERM.search(plain) and (not MIGRATION.search(plain) or NO_MIGRATION.search(plain)):
            findings.append(Finding("model_for_term", clause_id, text, _model_rewrite(model, config)))
        already = any(finding.clause == clause_id and finding.kind in ("determinism", "model_for_term")
                      for finding in findings)  # one rewrite per clause about what the model does
        if not already and any(
                ABSOLUTE.search(part) and MODEL_SUBJECT.search(part) and not HUMAN_ACT.search(part)
                for part in _parts(plain)):
            findings.append(Finding("absolute_behaviour", clause_id, text, REWRITES["absolute_behaviour"]))
        if RETENTION.search(plain) and not RETENTION_EXCEPTION.search(plain):
            findings.append(Finding("retention_without_exceptions", clause_id, text,
                                    REWRITES["retention_without_exceptions"]))
    if not checklist_capped:
        findings.append(Finding("missing_spend_cap", "checklist" if checklist_seen else "-",
                                "launch checklist" if checklist_seen else "no launch checklist",
                                REWRITES["missing_spend_cap"]))
    return findings
