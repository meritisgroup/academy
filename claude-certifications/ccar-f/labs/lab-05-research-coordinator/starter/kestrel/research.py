"""The damp-and-mould research spike: Ravi's first multi-agent version, written in an afternoon.

It works on a good day. What it does, and what went wrong with it on Thursday 14 January:

    step               the spike                                           what happened
    -----------------  --------------------------------------------------  -----------------------------------------
    plan               every subagent for every question                   6 calls to count Eastmoor's open jobs
    briefs             the question, and the sources Ravi thought useful   two subagents read the repair logs
    run                one after the other; any failure -> no findings     a timeout: the inspections vanished unsaid
    synthesis          one figure per estate and metric: the last wins     Millbrook "31 %": the 18 % vanished

TODO steps 1 to 4 (README): plan, make_brief, check_briefs, check_findings, run_subagent, run_subagents,
synthesise, gap_check, and the coordinator that uses them. The data types below are ready: keep their fields.
"""

import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

import anthropic

from . import data
from .config import Config, cost_usd

SUBAGENTS = ("repair_logs", "inspections", "survey", "guidance")
SOURCES = {  # the partition: each source belongs to exactly one subagent
    "repair_logs": ("repair-logs",),
    "inspections": ("inspections-2024",),
    "survey": ("survey-2025",),
    "guidance": ("regulator-guidance",),
}
SOURCE_DATES = {"repair-logs": "2027-01-13", "survey-2025": "2025-06", "regulator-guidance": "2026"}  # as-of dates
ESTATES = ("Eastmoor", "Millbrook", "Stonefield")
PER_ESTATE = ("repair_logs", "inspections", "survey")  # sources whose records belong to an estate
FAILURE_TYPES = ("timeout", "unavailable", "permission", "not_found", "invalid_query", "bad_output")
TRANSIENT = ("timeout", "unavailable")  # retried locally; every other type goes straight back to the coordinator
METRICS = ("open_jobs", "share_of_homes_affected", "days_to_first_visit", "jobs_over_timescale", "timescale_days",
           "severe_cases", "tenant_comments", "other")
MAX_OBJECTIVE = 600

# plan(): TODO step 1, the rules that pick subagents from the question's words.

DEFAULT_OBJECTIVES = {
    "repair_logs": "From the repair logs, count and list the damp and mould jobs that answer the question: status, "
                   "dates opened and first visited, days to the first visit.",
    "inspections": "From the 2024 stock condition inspections, report the share of inspected homes with damp or "
                   "mould per estate, and the homes found with severe damp.",
    "survey": "From the 2025 tenant survey, report the share of respondents who had damp or mould per estate, and "
              "what tenants said in their comments.",
    "guidance": "From the regulator's guidance, report the rules that apply: timescales, and what the board must "
                "receive.",
}

OUTPUT_FORMAT = ("JSON with a list `findings`. Each finding: `claim` (one sentence), `source_id` (one of the "
                 "sources below), `locations` (the ids of the records that support it), `date` (when the data was "
                 "collected), `figure` (the number as the source writes it, or null), `estate` (Eastmoor, Millbrook, "
                 "Stonefield or all) and `metric` (a share_of_homes_affected figure is a percentage, never a "
                 "count).")

FINDINGS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["findings"],
    "properties": {"findings": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["claim", "source_id", "locations", "date", "figure", "estate", "metric"],
        "properties": {
            "claim": {"type": "string"},
            "source_id": {"type": "string"},
            "locations": {"type": "array", "items": {"type": "string"}},
            "date": {"type": ["string", "null"]},
            "figure": {"type": ["string", "null"]},
            "estate": {"type": "string", "enum": [*ESTATES, "all"]},
            "metric": {"type": "string", "enum": list(METRICS)},
        },
    }}},
}

SUBAGENT_PROMPT = """You are a research subagent for Kestrel Housing, a housing association.
You know only the brief and the records in this message. Answer the brief's objective from the records, within its
boundaries, in the output format it gives. Cite the id of every record a finding relies on. A figure is copied as the
record writes it; never estimate, extrapolate or average. If the records hold nothing on the objective, return an
empty list of findings."""

COORDINATOR_PROMPT = """You coordinate the research behind a report to Kestrel Housing's board on damp and mould.
You have one research tool per subagent this question needs. Call every one of them, all in this one response, each
with an objective written for this question: what to find, for which estates, which figures. A subagent knows nothing
but the objective you write and the brief the system adds to it. Do not answer the question yourself."""

NARRATIVE_PROMPT = """You write the answer to a question from Kestrel Housing's board, from the research report
below, in five sentences at most. Follow every figure with its source id and date in brackets. When the conflicts
list two figures, give both, each with its source and date, and say how they were measured; never average them or
pick one. A conflict of kind "internal" is one source contradicting itself: say that, not that two sources
disagree. Say what the coverage notes say is missing: a source that failed is not a source that found nothing."""


@dataclass(frozen=True)
class Brief:
    subagent: str
    objective: str
    output_format: str
    sources: tuple[str, ...]
    boundaries: str
    known_findings: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()  # the estates the subagent works on; empty = every estate


@dataclass(frozen=True)
class Finding:
    claim: str
    source_id: str
    locations: tuple[str, ...]
    date: str | None
    figure: str | None
    estate: str = "all"
    metric: str = "other"
    subagent: str = ""


@dataclass
class SubagentFailure:
    subagent: str
    type: str  # FAILURE_TYPES
    query: str  # what was asked, so the coordinator can decide what to do next
    attempts: int
    partial_results: list[Finding] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)


@dataclass
class SubagentResult:
    brief: Brief
    findings: list[Finding] = field(default_factory=list)
    failure: SubagentFailure | None = None
    dropped: list[str] = field(default_factory=list)  # findings refused by check_findings, with the reason
    calls: int = 0
    cost_usd: float = 0.0


@dataclass
class Conflict:
    metric: str
    estate: str
    values: list[dict]  # one per source: figure, source_id, locations, date
    kind: str = "cross_source"  # "internal": one source gives two different figures for the same thing


@dataclass
class CoverageNote:
    subagent: str
    status: str  # covered | no_findings | failed/<type> | partial/<type>
    detail: str = ""


@dataclass
class Report:
    question: str
    plan: list[str]
    findings: list[Finding]
    conflicts: list[Conflict]
    coverage_notes: list[CoverageNote]
    failures: list[SubagentFailure] = field(default_factory=list)
    follow_ups: list[Brief] = field(default_factory=list)
    summary: str = ""
    calls: int = 0
    cost_usd: float = 0.0

    def to_dict(self) -> dict:
        body = asdict(self)
        body.pop("summary"), body.pop("calls"), body.pop("cost_usd")
        return body


class SourceError(Exception):
    """A source system failed: `type` is one of FAILURE_TYPES; `partial` holds the records it returned first."""

    def __init__(self, type: str, message: str = "", partial: list[dict] | None = None):
        super().__init__(message or type)
        self.type, self.partial = type, list(partial or [])


class ResearchStore:
    """Kestrel's research sources, read from ccar-f/data/research/. Tests swap it for one that fails."""

    def fetch(self, source_id: str, scope: tuple[str, ...] = ()) -> list[dict]:
        try:
            records = data.research_records(source_id)
        except (KeyError, FileNotFoundError):
            raise SourceError("not_found", f"no source {source_id!r}") from None
        return [r for r in records if not scope or "estate" not in r or r["estate"] in scope]


class BadOutput(Exception):
    pass


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return " ".join("".join(ch for ch in text if unicodedata.category(ch) != "Cf").casefold().split())


def estates_in(question: str) -> tuple[str, ...]:
    """The estates a question names; "the three estates" or "every estate" names them all."""
    text = _norm(question)
    if re.search(r"\b(three|all|every|each) estates?\b", text):
        return ESTATES
    return tuple(estate for estate in ESTATES if estate.casefold() in text)


# --- Step 1: plan and briefs ---


def plan(question) -> list[str]:
    """Ravi's spike: every subagent, for every question. TODO step 1: only the subagents the question needs."""
    return list(SUBAGENTS)


SPIKE_SOURCES = {  # Ravi: "the inspections agent should cross-check against the repair logs"
    "repair_logs": ("repair-logs",),
    "inspections": ("inspections-2024", "repair-logs"),
    "survey": ("survey-2025",),
    "guidance": ("regulator-guidance",),
}


def make_brief(subagent: str, question: str, objective=None, scope=None, known_findings=()) -> Brief:
    """Ravi's spike: the question is the brief. TODO step 1: objective, output format, sources, boundaries,
    known findings, and the estates in scope."""
    return Brief(subagent, question, "", SPIKE_SOURCES[subagent], "", (), ())


def check_briefs(briefs) -> None:
    """TODO step 1: fail closed (ValueError) on an empty output format or boundaries, a source not spelt exactly as
    in its subagent's partition (SOURCES), or a source read twice in one round."""
    raise NotImplementedError("TODO step 1: check the briefs before anything runs")


def render_brief(brief: Brief, records: dict[str, list[dict]]) -> str:
    known = "\n".join(f"- {claim}" for claim in brief.known_findings) or "- none"
    parts = [f'<brief subagent="{brief.subagent}">', f"Objective: {brief.objective}",
             f"Output format: {brief.output_format}", f"Boundaries: {brief.boundaries}",
             f"Already known (do not repeat):\n{known}", "</brief>"]
    for source, rows in records.items():
        parts += [f'<records source="{source}">', *(json.dumps(row, ensure_ascii=False) for row in rows), "</records>"]
    return "\n".join(parts)


# --- Step 2: run the subagents, in parallel, with local recovery ---


def check_findings(items, brief: Brief, records: dict[str, list[dict]]) -> tuple[list[Finding], list[str]]:
    """TODO step 3: keep a finding only if it names a source of the brief and record ids that exist in the records
    it was given; the date comes from the record. Return (findings, reasons for the dropped ones)."""
    raise NotImplementedError("TODO step 3: no finding without a source, a record it was given, the record's own estate, and only numbers the record states")


def _ask(brief: Brief, records: dict, client: anthropic.Anthropic, config: Config, result: SubagentResult):
    response = client.messages.create(
        model=config.cheap_model,
        max_tokens=config.subagent_max_tokens,
        system=SUBAGENT_PROMPT,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": FINDINGS_SCHEMA}},
        messages=[{"role": "user", "content": render_brief(brief, records)}],
    )
    result.calls += 1
    result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
    text = "".join(block.text for block in response.content if block.type == "text")
    items = json.loads(text)["findings"]
    return [Finding(item.get("claim"), item.get("source_id"), tuple(item.get("locations") or ()), item.get("date"),
                    item.get("figure"), item.get("estate", "all"), item.get("metric", "other"), brief.subagent)
            for item in items]


ALTERNATIVES = {
    "timeout": ["query one estate at a time", "try again after the nightly load"],
    "unavailable": ["try again later", "use the last export of the source"],
    "permission": ["ask the source's owner for access"],
    "not_found": ["check the source id", "ask which system holds the data"],
    "invalid_query": ["rewrite the objective: one sentence, under 600 characters"],
    "bad_output": ["narrow the objective", "raise subagent_max_tokens"],
}


def run_subagent(brief: Brief, client: anthropic.Anthropic, config: Config, store) -> SubagentResult:
    """Ravi's spike: anything that goes wrong becomes "no findings". TODO step 2: retry a transient failure
    (timeout, unavailable) config.local_retries times, then return a SubagentFailure with its type, query, attempts,
    partial results and alternatives; never retry the others."""
    result = SubagentResult(brief)
    try:
        records = {source: store.fetch(source, brief.scope) for source in brief.sources}
        result.findings = _ask(brief, records, client, config, result)
    except Exception:
        result.findings = []
    return result


def run_subagents(briefs, client: anthropic.Anthropic, config: Config, store) -> list[SubagentResult]:
    """Ravi's spike: one after the other. TODO step 2: check the briefs, then run them at the same time."""
    return [run_subagent(brief, client, config, store) for brief in briefs]


# --- Step 3: synthesis that keeps the sources ---


def synthesise(results: list[SubagentResult], question: str = "", plan_names=None) -> Report:
    """Ravi's spike: one figure per (metric, estate), the last one read. TODO step 3: keep every finding with its
    source, list conflicting figures side by side, and write a coverage note for every planned subagent."""
    merged: dict[tuple[str, str], Finding] = {}
    rest = []
    for result in results:
        for finding in result.findings:
            if finding.figure is not None and finding.metric != "other":
                merged[(finding.metric, finding.estate)] = finding
            else:
                rest.append(finding)
    notes = [CoverageNote(r.brief.subagent, "covered") for r in results if r.findings]
    return Report(question, list(plan_names or []), rest + list(merged.values()), [], notes,
                  calls=sum(r.calls for r in results), cost_usd=sum(r.cost_usd for r in results))


# --- Step 4: one targeted follow-up per gap ---


def gap_check(report: Report, question: str) -> list[Brief]:
    """TODO step 4: one follow-up brief per gap a retry could fill, narrower than the query that failed."""
    raise NotImplementedError("TODO step 4: gap_check")


# --- The coordinator ---


def dispatch_tool(name: str) -> dict:
    return {
        "name": f"research_{name}",
        "description": f"Starts the {name} research subagent, which reads only {', '.join(SOURCES[name])}. "
                       f"{DEFAULT_OBJECTIVES[name]} Write an objective specific to the question.",
        "strict": True,
        "input_schema": {"type": "object", "additionalProperties": False, "required": ["objective"],
                         "properties": {"objective": {"type": "string", "description":
                                        "What this subagent must find for this question, in one or two sentences."}}},
    }


SPIKE_NARRATIVE = "Write the answer to the board's question from the findings below, in five sentences at most."


@dataclass
class Coordinator:
    client: anthropic.Anthropic
    config: Config = field(default_factory=Config)
    store: ResearchStore = field(default_factory=ResearchStore)

    def research(self, question: str) -> Report:
        """Ravi's spike. TODO: the plan, the model's objectives, parallel runs, synthesis, one gap check, and the
        narrative from the whole report (NARRATIVE_PROMPT)."""
        names = plan(question)
        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.coordinator_max_tokens,
            system=COORDINATOR_PROMPT,
            tools=[dispatch_tool(name) for name in names],
            output_config={"effort": self.config.effort},
            messages=[{"role": "user", "content": question}],
        )
        calls, spent = 1, cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        results = run_subagents([make_brief(name, question) for name in names], self.client, self.config, self.store)
        report = synthesise(results, question, names)
        findings = "\n".join(f"- {f.claim}" for f in report.findings)
        narrative = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.coordinator_max_tokens,
            system=SPIKE_NARRATIVE,
            output_config={"effort": self.config.effort},
            messages=[{"role": "user", "content": f"Question: {question}\n\nFindings:\n{findings}"}],
        )
        calls += 1
        spent += cost_usd(narrative.model, narrative.usage.input_tokens, narrative.usage.output_tokens)
        report.summary = "".join(block.text for block in narrative.content if block.type == "text")
        report.calls, report.cost_usd = report.calls + calls, report.cost_usd + spent
        return report
