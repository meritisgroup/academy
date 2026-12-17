"""The damp-and-mould research coordinator: plan, brief, run in parallel, keep the sources, check the gaps.

    step                      what it does                                       what the tests check
    ------------------------  -------------------------------------------------  ------------------------------------
    plan(question)            only the subagents the question needs              Q-01 needs repair_logs and nothing else
    make_brief / check_briefs objective, output format, sources, boundaries,     five fields; source sets disjoint
                              known findings; sources partitioned                however the source id is spelt
    Coordinator.research      one coordinator response, one tool call per        two tool calls in one response,
                              planned subagent; the subagents run at once        both subagents running together
    run_subagent              a transient failure retried once locally; every    timeout -> retried once, then a
                              other failure reported with its context            SubagentFailure, never "none found"
    check_findings            no finding without a source and a record id        a citation must exist in the records
    synthesise                claim-source mapping kept; conflicting figures     31 % (survey 2025) and 18 %
                              side by side, dated; coverage notes                (inspections 2024), both attributed
    gap_check                 one targeted follow-up per gap a retry could fill  Millbrook after a partial timeout

A subagent here is one Messages API call on the cheap model: its harness fetches the records of its sources, and
the model reads only its brief and those records. It never sees the question's conversation or another source.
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

# plan(): which words in the question call for which subagent. A full board report needs all four.
FEATURES = {
    "repair_logs": ("job", "investigating", "wait"),
    "inspections": ("inspect", "share of homes", "affected"),
    "survey": ("survey", "tenants on", "tenants say", "share of homes", "affected"),
    "guidance": ("regulator", "guidance", "timescale"),
}
FULL_REPORT = ("board report", "report for the board")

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
    """The subagents this question needs, in SUBAGENTS order. A question no rule matches is a ValueError."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("a question is text")
    text = _norm(question)
    if any(words in text for words in FULL_REPORT):
        return list(SUBAGENTS)
    needed = [name for name in SUBAGENTS if any(word in text for word in FEATURES[name])]
    if not needed:
        raise ValueError(f"no subagent answers {question!r}: ask the board to rephrase, or add a rule")
    return needed


def make_brief(subagent: str, question: str, objective=None, scope=None, known_findings=()) -> Brief:
    """Everything the subagent will know. `objective` comes from the coordinator's tool call when it wrote one."""
    if subagent not in SUBAGENTS:
        raise ValueError(f"unknown subagent {subagent!r}")
    if scope is None:
        scope = estates_in(question) if subagent in PER_ESTATE else ()
    if objective is None:
        objective = f"{DEFAULT_OBJECTIVES[subagent]} The board asked: {question}"
    where = f"Estates in scope: {', '.join(scope)}." if scope else "Every estate is in scope."
    boundaries = (f"Use only the records in this message, from {', '.join(SOURCES[subagent])}. {where} Do not answer "
                  f"anything outside the objective. Return no finding rather than a guess.")
    return Brief(subagent, objective, OUTPUT_FORMAT, SOURCES[subagent], boundaries, tuple(known_findings), tuple(scope))


def check_briefs(briefs) -> None:
    """Fail closed before anything runs: the fields the code writes are filled, each source is spelt exactly as in
    its subagent's partition, and no source is read twice in one round. The objective comes from the model:
    run_subagent checks it, and an unusable one fails that subagent only (invalid_query)."""
    seen: set[str] = set()
    for brief in briefs:
        if not isinstance(brief, Brief) or brief.subagent not in SUBAGENTS:
            raise ValueError(f"not a brief: {brief!r}")
        for name in ("output_format", "boundaries"):
            value = getattr(brief, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{brief.subagent}: {name} is empty")
        if not isinstance(brief.known_findings, (tuple, list)):
            raise ValueError(f"{brief.subagent}: known_findings is a list")
        if not isinstance(brief.sources, (tuple, list)) or not brief.sources:
            raise ValueError(f"{brief.subagent}: sources is a non-empty list")
        for source in brief.sources:
            if source not in SOURCES[brief.subagent]:  # exact: " Repair-Logs" is not a spelling we accept
                raise ValueError(f"{brief.subagent} may not read {source!r}")
            if source in seen:
                raise ValueError(f"{source!r} is read twice in this round")
            seen.add(source)


def render_brief(brief: Brief, records: dict[str, list[dict]]) -> str:
    known = "\n".join(f"- {claim}" for claim in brief.known_findings) or "- none"
    parts = [f'<brief subagent="{brief.subagent}">', f"Objective: {brief.objective}",
             f"Output format: {brief.output_format}", f"Boundaries: {brief.boundaries}",
             f"Already known (do not repeat):\n{known}", "</brief>"]
    for source, rows in records.items():
        parts += [f'<records source="{source}">', *(json.dumps(row, ensure_ascii=False) for row in rows), "</records>"]
    return "\n".join(parts)


# --- Step 2: run the subagents, in parallel, with local recovery ---


STATED_FIGURE_KEYS = ("share", "homes_inspected", "homes_with_damp_or_mould", "respondents", "answered_yes", "comments")


def _numbers(text: str) -> set[str]:
    """The numbers in a text, 31.0 and 31 alike: a figure may be written two ways, never two values."""
    return {str(float(n)).removesuffix(".0") for n in re.findall(r"[0-9]+(?:\.[0-9]+)?", text)}


def check_findings(items, brief: Brief, records: dict[str, list[dict]]) -> tuple[list[Finding], list[str]]:
    """Keep a finding only if it names a source of the brief and record ids that exist in what it was given."""
    findings, dropped = [], []
    canonical = {source.casefold(): source for source in brief.sources}  # case and outer spaces only
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"].strip():
            dropped.append("malformed finding")
            continue
        source_id = item.get("source_id")
        source = canonical.get(source_id.strip().casefold()) if isinstance(source_id, str) else None
        if source is None:
            dropped.append(f"no source of this brief: {item.get('source_id')!r}")
            continue
        ids = {row["id"]: row for row in records.get(source, [])}
        locations = item.get("locations")
        if not isinstance(locations, list) or not locations or \
                not all(isinstance(loc, str) and loc.strip() in ids for loc in locations):
            dropped.append(f"locations not in the records: {locations!r}")
            continue
        cited = [ids[loc.strip()] for loc in locations]
        first = cited[0]
        claimed_estate = item.get("estate")
        record_estates = {row["estate"] for row in cited if "estate" in row}
        if claimed_estate in ESTATES and record_estates and record_estates != {claimed_estate}:
            dropped.append(f"estate {claimed_estate!r} is not the record's: {sorted(record_estates)}")
            continue
        stated = [row for row in cited if any(key in row for key in STATED_FIGURE_KEYS)]
        if stated and isinstance(item.get("figure"), str) and item["figure"].strip():
            allowed = {number for row in stated for key in STATED_FIGURE_KEYS for number in _numbers(str(row.get(key, "")))}
            if not _numbers(item["figure"]) <= allowed:
                dropped.append(f"figure {item['figure']!r} is not in the cited record")
                continue
        date = first.get("date") or first.get("fieldwork") or SOURCE_DATES.get(source)  # the record's, not the model's
        metric = item.get("metric") if item.get("metric") in METRICS else "other"
        estate = next(iter(record_estates)) if len(record_estates) == 1 else \
            claimed_estate if claimed_estate in (*ESTATES, "all") else "all"  # the record's estate, not the model's
        figure = item.get("figure") if isinstance(item.get("figure"), str) and item["figure"].strip() else None
        findings.append(Finding(item["claim"].strip(), source, tuple(loc.strip() for loc in locations), date, figure,
                                estate, metric, brief.subagent))
    return findings, dropped


def _ask(brief: Brief, records: dict, client: anthropic.Anthropic, config: Config, result: SubagentResult):
    response = client.messages.create(
        model=config.cheap_model,
        max_tokens=config.subagent_max_tokens,
        system=SUBAGENT_PROMPT,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": FINDINGS_SCHEMA}},
        messages=[{"role": "user", "content": render_brief(brief, records)}],  # the brief and its records, nothing else
    )
    result.calls += 1
    result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
    text = "".join(block.text for block in response.content if block.type == "text")
    try:
        if response.stop_reason != "end_turn":
            raise ValueError(response.stop_reason)
        items = json.loads(text)["findings"]
    except (ValueError, KeyError, TypeError):
        raise BadOutput(f"stop_reason {response.stop_reason}, {len(text)} characters") from None
    findings, dropped = check_findings(items, brief, records)
    result.dropped += dropped
    return findings


ALTERNATIVES = {
    "timeout": ["query one estate at a time", "try again after the nightly load"],
    "unavailable": ["try again later", "use the last export of the source"],
    "permission": ["ask the source's owner for access"],
    "not_found": ["check the source id", "ask which system holds the data"],
    "invalid_query": ["rewrite the objective: one sentence, under 600 characters"],
    "bad_output": ["narrow the objective", "raise subagent_max_tokens"],
}


def run_subagent(brief: Brief, client: anthropic.Anthropic, config: Config, store) -> SubagentResult:
    result = SubagentResult(brief)
    objective = brief.objective
    if not isinstance(objective, str) or not objective.strip() or len(objective) > MAX_OBJECTIVE:
        result.failure = SubagentFailure(brief.subagent, "invalid_query", repr(objective)[:200], 0, [],
                                         ALTERNATIVES["invalid_query"])
        return result
    attempts, partial = 0, []
    while True:
        attempts += 1
        try:
            records = {source: store.fetch(source, brief.scope) for source in brief.sources}
            result.findings = _ask(brief, records, client, config, result)
            return result
        except SourceError as error:
            kind, partial = (error.type if error.type in FAILURE_TYPES else "unavailable"), error.partial
        except (anthropic.APITimeoutError, anthropic.APIConnectionError):
            kind, partial = "timeout", []
        except (anthropic.PermissionDeniedError, anthropic.AuthenticationError):
            kind, partial = "permission", []
        except anthropic.NotFoundError:
            kind, partial = "not_found", []
        except anthropic.BadRequestError:
            kind, partial = "invalid_query", []
        except anthropic.APIStatusError:  # 429, 500, 529 after the SDK's own retries
            kind, partial = "unavailable", []
        except BadOutput:
            kind, partial = "bad_output", []
        except Exception:  # a source that fails in a way nobody planned is still a failure, never an empty result
            kind, partial = "unavailable", []
        if kind in TRANSIENT and attempts <= config.local_retries:
            continue
        found = []
        if partial:  # what the source returned before it failed is still evidence: read it
            try:
                found = _ask(brief, {brief.sources[0]: partial}, client, config, result)
            except (BadOutput, anthropic.APIError):
                found = []
        result.findings = found
        result.failure = SubagentFailure(brief.subagent, kind, f"{brief.subagent}: {objective}"[:300], attempts,
                                         found, ALTERNATIVES[kind])
        return result


def run_subagents(briefs, client: anthropic.Anthropic, config: Config, store) -> list[SubagentResult]:
    """Every brief at once (they are independent), results in the briefs' order."""
    briefs = list(briefs)
    check_briefs(briefs)
    if not briefs:
        return []
    with ThreadPoolExecutor(max_workers=min(config.max_parallel, len(briefs))) as pool:
        return list(pool.map(lambda brief: run_subagent(brief, client, config, store), briefs))


# --- Step 3: synthesis that keeps the sources ---


def _figure_key(figure: str) -> str:
    text = "".join(_norm(figure).split())
    return re.sub(r"[0-9]+(?:\.[0-9]+)?", lambda m: next(iter(_numbers(m.group()))), text)


def _shape(figure: str) -> str:
    """Figures of one shape are compared inside a source: '24 %' and '55 of 230' say the same thing differently."""
    return "percent" if re.fullmatch(r"[0-9.]+%", "".join(_norm(figure).split())) else "other"


def synthesise(results: list[SubagentResult], question: str = "", plan_names=None) -> Report:
    findings, seen = [], set()
    for result in results:
        for finding in result.findings:
            key = (finding.source_id, finding.locations, finding.metric, finding.figure, finding.claim)
            if key not in seen:
                seen.add(key)
                findings.append(finding)

    groups: dict[tuple[str, str], dict[tuple[str, str], Finding]] = {}
    for finding in findings:
        if finding.figure is not None and finding.metric != "other":
            groups.setdefault((finding.metric, finding.estate), {}).setdefault(
                (_figure_key(finding.figure), finding.source_id), finding)
    conflicts = []
    for (metric, estate), by_value in groups.items():
        figures, sources = {figure for figure, _ in by_value}, {source for _, source in by_value}
        if len(figures) > 1 and len(sources) > 1:  # two sources disagree: both figures stay, each with its source
            conflicts.append(Conflict(metric, estate, [
                {"figure": f.figure, "source_id": f.source_id, "locations": list(f.locations), "date": f.date}
                for f in by_value.values()]))
        elif len(figures) > 1:  # one source, two figures: not a disagreement between sources, a fault in the source
            same = [f for (_, _), f in by_value.items() if _shape(f.figure) == "percent"]
            if len({_figure_key(f.figure) for f in same}) > 1:
                conflicts.append(Conflict(metric, estate, [
                    {"figure": f.figure, "source_id": f.source_id, "locations": list(f.locations), "date": f.date}
                    for f in same], kind="internal"))

    notes = []
    names = list(dict.fromkeys(list(plan_names or []) + [r.brief.subagent for r in results]))
    for name in names:
        mine = [r for r in results if r.brief.subagent == name]
        if not mine:
            notes.append(CoverageNote(name, "failed/not_run", "planned but never dispatched"))
            continue
        found = any(r.findings for r in mine)
        last = mine[-1]
        earlier = [f"{r.failure.type} after {r.failure.attempts} attempt(s)" for r in mine[:-1] if r.failure]
        dropped = [reason for r in mine for reason in r.dropped]
        if last.failure is None:
            status = "covered" if found else "no_findings"
            detail = "searched, nothing relevant found" if not found else ""
            if earlier:
                detail = f"after a follow-up for {', '.join(last.brief.scope) or 'every estate'} ({'; '.join(earlier)})"
        else:
            failure = last.failure
            status = f"{'partial' if found else 'failed'}/{failure.type}"
            covered = sorted({f.estate for r in mine for f in r.findings})
            detail = (f"{failure.type} after {failure.attempts} attempt(s); "
                      f"{'covered: ' + ', '.join(covered) if covered else 'nothing came back'}; "
                      f"not the same as finding nothing")
        if dropped:
            detail = f"{detail}; {len(dropped)} finding(s) dropped: {'; '.join(dropped)}".lstrip("; ")
        notes.append(CoverageNote(name, status, detail))

    failures = [r.failure for r in results if r.failure]
    return Report(question, list(plan_names or names), findings, conflicts, notes, failures,
                  calls=sum(r.calls for r in results), cost_usd=sum(r.cost_usd for r in results))


# --- Step 4: one targeted follow-up per gap ---


def gap_check(report: Report, question: str) -> list[Brief]:
    """A gap is an estate the question asks about that a per-estate subagent did not cover because of a transient
    failure. One follow-up brief per gap, narrower than the query that failed; none when narrowing cannot help."""
    asked = estates_in(question) or ESTATES
    follow_ups = []
    for name in PER_ESTATE:
        failures = [f for f in report.failures if f.subagent == name]
        if not failures or failures[-1].type not in TRANSIENT:
            continue  # nothing failed, or a retry cannot fix it (permission, not_found ...): the notes say so
        covered = {f.estate for f in report.findings if f.subagent == name}
        missing = tuple(estate for estate in asked if estate not in covered)
        if not missing or set(missing) >= set(asked):
            continue  # nothing missing, or the follow-up would repeat the query that already failed twice
        known = tuple(f.claim for f in report.findings if f.subagent == name)
        objective = f"Follow-up, {', '.join(missing)} only. {DEFAULT_OBJECTIVES[name]} The board asked: {question}"
        follow_ups.append(make_brief(name, question, objective=objective, scope=missing, known_findings=known))
    return follow_ups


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


@dataclass
class Coordinator:
    client: anthropic.Anthropic
    config: Config = field(default_factory=Config)
    store: ResearchStore = field(default_factory=ResearchStore)

    def research(self, question: str) -> Report:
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
        objectives = {}
        for block in response.content:
            name = block.name.removeprefix("research_") if block.type == "tool_use" else None
            if name in names and name not in objectives:
                objectives[name] = block.input.get("objective") if isinstance(block.input, dict) else block.input
        # a planned subagent the model did not call still runs: the plan is code, the model writes objectives
        briefs = [make_brief(name, question, objective=objectives.get(name)) for name in names]
        results = run_subagents(briefs, self.client, self.config, self.store)
        report = synthesise(results, question, names)
        follow_ups = gap_check(report, question)
        if follow_ups:
            results += run_subagents(follow_ups, self.client, self.config, self.store)
            report = synthesise(results, question, names)
            report.follow_ups = follow_ups

        narrative = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.coordinator_max_tokens,
            system=NARRATIVE_PROMPT,
            output_config={"effort": self.config.effort},
            messages=[{"role": "user", "content": f"Question: {question}\n\n<report>\n"
                                                  f"{json.dumps(report.to_dict(), ensure_ascii=False)}\n</report>"}],
        )
        calls += 1
        spent += cost_usd(narrative.model, narrative.usage.input_tokens, narrative.usage.output_tokens)
        report.summary = "".join(block.text for block in narrative.content if block.type == "text")
        report.calls, report.cost_usd = report.calls + calls, report.cost_usd + spent
        return report
