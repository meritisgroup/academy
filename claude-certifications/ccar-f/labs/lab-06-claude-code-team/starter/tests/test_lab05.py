"""Lab 5 self-check: run `uv run pytest labs/lab-05-research-coordinator/starter`.

Every test is offline: a fake API answers, the real SDK client runs against it, and a fake source store can time
out, refuse or crash. The tests encode the decision of ADR-005: the coordinator runs only the subagents a question
needs, briefs each one completely with its own sources, runs them at once, retries a transient failure once locally
and reports every other failure with its context, keeps each claim with its source and record ids, keeps conflicting
figures side by side, and sends one targeted follow-up per gap a retry can fill.
"""

import dataclasses
import json
import re
import threading

import pytest
from fakes import FakeAPI, message, overloaded

from kestrel import data
from kestrel.config import Config
from kestrel.research import (
    DEFAULT_OBJECTIVES, NARRATIVE_PROMPT, SOURCES, SUBAGENT_PROMPT, Brief, Coordinator, Finding, ResearchStore,
    SourceError, SubagentFailure, SubagentResult, check_briefs, check_findings, gap_check, make_brief, plan, synthesise,
)

QUESTIONS = {q["id"]: q for q in data.research_questions()}
NARRATIVE = "Millbrook: 31 % of survey respondents [survey-2025, 2025-06]; 18 % of inspected homes [inspections-2024]."


def finding(claim, source_id, locations, figure, estate, metric, date=None):
    return {"claim": claim, "source_id": source_id, "locations": locations, "date": date, "figure": figure,
            "estate": estate, "metric": metric}


FINDINGS = {  # what each fake subagent answers; it only cites records it was actually given
    "repair_logs": [
        finding("10 damp and mould jobs are open on Eastmoor.", "repair-logs", ["J-50427", "J-50435"], "10",
                "Eastmoor", "open_jobs"),
        finding("6 damp and mould jobs are open on Millbrook.", "repair-logs", ["J-50595"], "6", "Millbrook",
                "open_jobs"),
    ],
    "inspections": [
        finding("15 % of inspected Eastmoor homes had damp or mould.", "inspections-2024", ["INS-24-SUM-EM"], "15 %",
                "Eastmoor", "share_of_homes_affected"),
        finding("18 % of inspected Millbrook homes had damp or mould.", "inspections-2024", ["INS-24-SUM-MB"], "18 %",
                "Millbrook", "share_of_homes_affected"),
        finding("23 % of inspected Stonefield homes had damp or mould.", "inspections-2024", ["INS-24-SUM-SF"],
                "23 %", "Stonefield", "share_of_homes_affected"),
    ],
    "survey": [
        finding("24 % of Eastmoor respondents had damp or mould.", "survey-2025", ["S25-Q7-EM"], "24 %", "Eastmoor",
                "share_of_homes_affected"),
        finding("31 % of Millbrook respondents had damp or mould.", "survey-2025", ["S25-Q7-MB"], "31 %", "Millbrook",
                "share_of_homes_affected", date="2027-01-14"),
        finding("27 % of Stonefield respondents had damp or mould.", "survey-2025", ["S25-Q7-SF"], "27 %",
                "Stonefield", "share_of_homes_affected"),
        finding("Stonefield tenants say their bathrooms have no working extractor fan.", "survey-2025", ["S25-C-SF"],
                None, "Stonefield", "tenant_comments"),
    ],
    "guidance": [
        finding("A report of damp or mould must be investigated within 14 calendar days.", "regulator-guidance",
                ["2.1"], "14", "all", "timescale_days"),
    ],
}
OBJECTIVES = {name: f"Fake objective for {name}: the figures for this question." for name in FINDINGS}


def router(dispatch=None, findings=None, subagent_step=None):
    """The fake API: the coordinator's dispatch (a request with tools), a subagent (a brief), or the narrative."""
    findings = findings or FINDINGS

    def build(body):
        if body.get("tools"):
            offered = [tool["name"].removeprefix("research_") for tool in body["tools"]]
            calls = {name: {"objective": OBJECTIVES[name]} for name in offered} if dispatch is None else dispatch
            if not calls:
                return message(text="I will look into it.")(body)
            return message(text="", stop_reason="tool_use",
                           tool_uses=[(f"research_{name}", value) for name, value in calls.items()])(body)
        content = body["messages"][0]["content"]
        brief = re.search(r'<brief subagent="(\w+)">', content) if isinstance(content, str) else None
        if brief:
            name = brief.group(1)
            if subagent_step and name in subagent_step:
                return subagent_step[name](body)
            given = [f for f in findings[name] if all(loc in content for loc in f["locations"])]
            return message(text=json.dumps({"findings": given}))(body)
        return message(text=NARRATIVE)(body)

    return build


class Store(ResearchStore):
    """The real sources, with failures queued per source and a log of every fetch."""

    def __init__(self, failures=None, barrier=None):
        self.failures = {source: list(errors) for source, errors in (failures or {}).items()}
        self.log, self.barrier, self.lock = [], barrier, threading.Lock()

    def fetch(self, source_id, scope=()):
        with self.lock:
            self.log.append((source_id, tuple(scope)))
            pending = self.failures.get(source_id)
            error = pending.pop(0) if pending else None
        if self.barrier is not None:
            self.barrier.wait()  # passes only when every subagent of the round is fetching at the same time
        if error is not None:
            raise error
        return super().fetch(source_id, scope)

    def fetches(self, source_id):
        return [scope for source, scope in self.log if source == source_id]


def research(qid, store=None, **fake):
    api = FakeAPI(then=router(**fake))
    store = store or Store()
    report = Coordinator(api.client(), Config(), store).research(QUESTIONS[qid]["question"])
    return report, api, store


def subagent_requests(api, name=None):
    return [r for r in api.requests if isinstance(r["messages"][0]["content"], str)
            and f'<brief subagent="{name or ""}' in r["messages"][0]["content"]]


def narrative_request(api):
    return [r for r in api.requests if not r.get("tools") and r not in subagent_requests(api)][-1]


def by_source(report):
    return {(f.figure, f.source_id, f.date) for f in report.findings}


def one(items):
    assert len(items) == 1, f"expected exactly one, got {len(items)}: {items}"
    return items[0]


def note(report, name):
    return next(n for n in report.coverage_notes if n.subagent == name)


PARTIAL = [r for r in data.research_records("inspections-2024") if r["estate"] != "Millbrook"]


def partial_timeout():
    return SourceError("timeout", "the inspections system stopped answering", partial=PARTIAL)


# --- Good day (passes before you change anything) ---


def test_good_day_a_survey_question_gets_a_report():
    report, api, _ = research("Q-05")
    assert report.summary == NARRATIVE
    assert any(f.source_id == "survey-2025" and "extractor fan" in f.claim for f in report.findings)


# --- Step 1: the plan and the briefs ---


def test_each_question_gets_only_the_subagents_it_needs():
    assert {qid: plan(q["question"]) for qid, q in QUESTIONS.items()} == {qid: q["plan"] for qid, q in QUESTIONS.items()}


def test_the_plan_reads_the_question_however_it_is_typed():
    typed = {"HOW MANY   OPEN DAMP JOBS ARE THERE ON EASTMOOR?": ["repair_logs"],
             "What does the ＲＥＧＵＬＡＴＯＲ expect?": ["guidance"],
             "What did tenants on Stonefield say in the sur\u200bvey?": ["survey"],
             "Board report for Monday, please.": ["repair_logs", "inspections", "survey", "guidance"]}
    assert {question: plan(question) for question in typed} == typed


@pytest.mark.parametrize("question", [None, "", "   ", 42, ["survey"], "Will it rain on Monday?"])
def test_a_question_no_subagent_answers_is_refused(question):
    with pytest.raises(ValueError):
        plan(question)


def test_a_brief_carries_the_five_fields_and_only_its_own_sources():
    question = QUESTIONS["Q-04"]["question"]
    for name in QUESTIONS["Q-04"]["plan"]:
        brief = make_brief(name, question)
        assert brief.objective.strip() and question in brief.objective
        assert "source_id" in brief.output_format and "locations" in brief.output_format
        assert brief.sources == SOURCES[name] and brief.known_findings == ()
        assert brief.boundaries.strip() and SOURCES[name][0] in brief.boundaries
    survey = make_brief("survey", QUESTIONS["Q-02"]["question"])
    assert survey.scope == ("Millbrook",) and "Millbrook" in survey.boundaries
    assert make_brief("guidance", QUESTIONS["Q-04"]["question"]).scope == ()
    assert make_brief("inspections", QUESTIONS["Q-04"]["question"]).scope == ("Eastmoor", "Millbrook", "Stonefield")


def test_the_board_report_briefs_partition_the_sources():
    briefs = [make_brief(name, QUESTIONS["Q-04"]["question"]) for name in QUESTIONS["Q-04"]["plan"]]
    check_briefs(briefs)
    sources = [source for brief in briefs for source in brief.sources]
    assert len(sources) == len(set(sources)) == 4


INSPECTIONS = make_brief("inspections", QUESTIONS["Q-04"]["question"])


@pytest.mark.parametrize("change", [
    {"sources": ("inspections-2024", "repair-logs")},  # Ravi's cross-check: two subagents on the repair logs
    {"sources": (" Inspections-2024",)}, {"sources": ("inspections\u20112024",)}, {"sources": ("ｉnspections-2024",)},
    {"sources": ("inspections-2024\u200b",)}, {"sources": ()}, {"sources": "inspections-2024"}, {"sources": None},
    {"sources": (None,)}, {"output_format": ""}, {"boundaries": "   "}, {"boundaries": None},
    {"known_findings": None}, {"subagent": "everything"},
])
def test_a_brief_that_breaks_the_partition_or_lacks_a_field_is_refused(change):
    with pytest.raises(ValueError):
        check_briefs([dataclasses.replace(INSPECTIONS, **change)])


def test_two_briefs_on_the_same_source_in_one_round_are_refused():
    with pytest.raises(ValueError):
        check_briefs([INSPECTIONS, make_brief("inspections", "Which homes had severe damp?")])
    with pytest.raises(ValueError):
        check_briefs([INSPECTIONS, "not a brief"])


def test_a_subagent_sees_only_its_brief_and_its_own_records():
    report, api, _ = research("Q-02")
    survey = one(subagent_requests(api, "survey"))
    content = survey["messages"][0]["content"]
    assert len(survey["messages"]) == 1 and survey["system"] == SUBAGENT_PROMPT and not survey.get("tools")
    assert OBJECTIVES["survey"] in content and "Estates in scope: Millbrook" in content and "locations" in content
    assert "S25-Q7-MB" in content and "S25-Q7-EM" not in content, "only the estates in scope"
    assert "INS-24-" not in content and "J-50" not in content, "no other subagent's source"


# --- Step 2: in parallel, with local recovery ---


def test_independent_subagents_are_dispatched_in_one_response_and_run_at_the_same_time():
    store = Store(barrier=threading.Barrier(2, timeout=3))
    report, api, _ = research("Q-02", store=store)
    dispatches = [r for r in api.requests if r.get("tools")]
    assert len(dispatches) == 1 and [t["name"] for t in dispatches[0]["tools"]] == \
        ["research_inspections", "research_survey"]
    assert {("18 %", "inspections-2024", "2024-06-17"), ("31 %", "survey-2025", "2025-06")} <= by_source(report), \
        "both subagents ran, at the same time: the barrier lets two fetches through only together"
    assert report.failures == []


def test_a_question_that_needs_one_subagent_runs_one():
    report, api, store = research("Q-01")
    assert [t["name"] for t in api.requests[0]["tools"]] == ["research_repair_logs"]
    assert len(subagent_requests(api)) == 1 and report.calls == 3 and [s for s, _ in store.log] == ["repair-logs"]


@pytest.mark.parametrize("dispatch", [{}, {"inspections": {}, "survey": {"objective": "Fake objective for survey."}}])
def test_a_planned_subagent_the_model_did_not_brief_still_runs_with_the_default_objective(dispatch):
    report, api, _ = research("Q-02", dispatch=dispatch)
    contents = [r["messages"][0]["content"] for r in subagent_requests(api)]
    assert len(contents) == 2 and any(DEFAULT_OBJECTIVES["inspections"] in c for c in contents)
    assert {"inspections", "survey"} == {f.subagent for f in report.findings} and report.failures == []


def test_a_timeout_is_retried_once_locally_then_succeeds():
    store = Store({"inspections-2024": [SourceError("timeout")]})
    report, _, _ = research("Q-02", store=store)
    assert len(store.fetches("inspections-2024")) == 2 and report.failures == []
    assert ("18 %", "inspections-2024", "2024-06-17") in by_source(report)
    assert note(report, "inspections").status == "covered"


def test_a_second_timeout_is_reported_with_its_context_never_as_nothing_found():
    store = Store({"inspections-2024": [SourceError("timeout"), SourceError("timeout")]})
    report, api, _ = research("Q-02", store=store)
    failure = one(report.failures)
    assert (failure.subagent, failure.type, failure.attempts) == ("inspections", "timeout", 2)
    assert OBJECTIVES["inspections"] in failure.query and failure.alternatives
    assert len(store.fetches("inspections-2024")) == 2, "retried once, not forever"
    assert note(report, "inspections").status == "failed/timeout"
    assert not any(f.subagent == "inspections" for f in report.findings)
    assert "failed/timeout" in narrative_request(api)["messages"][0]["content"], "the narrative is told it failed"


@pytest.mark.parametrize("kind", ["permission", "not_found", "invalid_query", "bad_output"])
def test_a_failure_a_retry_cannot_fix_is_not_retried(kind):
    store = Store({"survey-2025": [SourceError(kind)]})
    report, _, _ = research("Q-02", store=store)
    assert len(store.fetches("survey-2025")) == 1
    assert [(f.type, f.attempts) for f in report.failures] == [(kind, 1)]
    assert note(report, "survey").status == f"failed/{kind}"


@pytest.mark.parametrize("error", [RuntimeError("the store crashed"), SourceError("weird"), KeyError("x")])
def test_a_failure_nobody_planned_is_still_a_failure(error):
    store = Store({"survey-2025": [error, error]})
    report, _, _ = research("Q-02", store=store)
    assert [(f.type, f.attempts) for f in report.failures] == [("unavailable", 2)]
    assert note(report, "survey").status == "failed/unavailable"


def test_an_api_failure_inside_a_subagent_is_a_failure_after_the_local_retry():
    report, api, _ = research("Q-02", subagent_step={"survey": lambda body: overloaded()})
    assert [(f.subagent, f.type, f.attempts) for f in report.failures] == [("survey", "unavailable", 2)]
    assert len(subagent_requests(api, "survey")) == 6, "the SDK retries twice, then our one local retry"


@pytest.mark.parametrize("objective", ["", "   ", 42, ["inspections"], "x" * 601])
def test_an_objective_that_cannot_be_run_fails_that_subagent_only(objective):
    dispatch = {"inspections": {"objective": objective}, "survey": {"objective": OBJECTIVES["survey"]}}
    store = Store()
    report, _, _ = research("Q-02", store=store, dispatch=dispatch)
    assert [(f.subagent, f.type, f.attempts) for f in report.failures] == [("inspections", "invalid_query", 0)]
    assert store.fetches("inspections-2024") == [] and ("31 %", "survey-2025", "2025-06") in by_source(report)


@pytest.mark.parametrize("step", [message(text="Here are the findings: 31 % on Millbrook."),
                                  message(text='{"findings": []}', stop_reason="max_tokens"),
                                  message(text='{"results": []}')])
def test_unreadable_subagent_output_is_bad_output(step):
    report, api, _ = research("Q-02", subagent_step={"survey": step})
    assert [(f.subagent, f.type) for f in report.failures] == [("survey", "bad_output")]
    assert len(subagent_requests(api, "survey")) == 1


# --- Step 3: claims keep their sources ---


SURVEY = make_brief("survey", QUESTIONS["Q-02"]["question"])
RECORDS = {"survey-2025": ResearchStore().fetch("survey-2025", ("Millbrook",))}
GOOD = FINDINGS["survey"][1]


@pytest.mark.parametrize("change", [
    {"source_id": None}, {"source_id": ""}, {"source_id": "inspections-2024"}, {"source_id": "survey 2025"},
    {"source_id": "survey-2025\u200b"}, {"locations": []}, {"locations": None}, {"locations": "S25-Q7-MB"},
    {"locations": ["S25-Q7-XX"]}, {"locations": ["S25-Q7-EM"]}, {"locations": ["S25-Q7-MB", "J-50427"]},
    {"claim": ""}, {"claim": None},
])
def test_no_finding_without_a_source_and_a_record_it_was_given(change):
    findings, dropped = check_findings([{**GOOD, **change}], SURVEY, RECORDS)
    assert findings == [] and len(dropped) == 1


def test_a_finding_that_is_not_an_object_is_dropped():
    assert check_findings(["31 %", None], SURVEY, RECORDS)[0] == []
    assert check_findings({"findings": [GOOD]}, SURVEY, RECORDS)[0] == []


def test_a_good_finding_keeps_its_source_its_records_and_the_records_date():
    kept, dropped = check_findings([{**GOOD, "source_id": " Survey-2025 "}], SURVEY, RECORDS)
    kept = one(kept)
    assert dropped == [] and (kept.source_id, kept.locations, kept.figure) == ("survey-2025", ("S25-Q7-MB",), "31 %")
    assert kept.date == "2025-06", "the date comes from the record (fieldwork June 2025), not the model's 2027-01-14"
    inspections = make_brief("inspections", QUESTIONS["Q-02"]["question"])
    kept = one(check_findings(FINDINGS["inspections"][1:2], inspections,
                              {"inspections-2024": ResearchStore().fetch("inspections-2024", ("Millbrook",))})[0])
    assert kept.date == "2024-06-17"


INSPECTIONS = make_brief("inspections", "Damp and mould on Eastmoor and Millbrook: inspections.")
INSPECTION_RECORDS = {"inspections-2024": ResearchStore().fetch("inspections-2024", ("Eastmoor", "Millbrook"))}


def inspection(**change):
    return {**FINDINGS["inspections"][0], **change}


@pytest.mark.parametrize("change", [
    {"figure": "99 %"}, {"figure": "16 %"}, {"estate": "Millbrook"}, {"estate": "Stonefield"},
    {"figure": "15 % and 41"}, {"figure": "150 %"},
])
def test_a_figure_or_an_estate_the_cited_record_does_not_state_is_dropped(change):
    findings, dropped = check_findings([inspection(**change)], INSPECTIONS, INSPECTION_RECORDS)
    assert findings == [] and len(dropped) == 1


@pytest.mark.parametrize("change, estate", [
    ({}, "Eastmoor"), ({"figure": "15%"}, "Eastmoor"), ({"figure": "15.0 %"}, "Eastmoor"), ({"figure": "6 of 40"}, "Eastmoor"),
    ({"estate": "all"}, "Eastmoor"), ({"estate": "nowhere"}, "Eastmoor"), ({"figure": None}, "Eastmoor"),
])
def test_a_figure_the_record_states_is_kept_and_the_estate_is_the_records(change, estate):
    kept = one(check_findings([inspection(**change)], INSPECTIONS, INSPECTION_RECORDS)[0])
    assert kept.estate == estate


SURVEY_ALL = {"survey-2025": ResearchStore().fetch("survey-2025", ("Eastmoor", "Millbrook", "Stonefield"))}


@pytest.mark.parametrize("location, figure, kept", [
    ("S25-Q7-EM", "55 of 230", True), ("S25-Q7-EM", "55 of 231", False), ("S25-Q7-EM", "230", True),
    ("S25-C-SF", "17", True), ("S25-C-SF", "18", False), ("S25-Q7-SF", "43", True), ("S25-Q7-SF", "44", False),
])
def test_survey_counts_and_comment_tallies_are_checked_against_their_record(location, figure, kept):
    estate = {"EM": "Eastmoor", "SF": "Stonefield"}[location[-2:]]
    brief = make_brief("survey", "Damp and mould on the three estates: the survey.")
    item = finding("x", "survey-2025", [location], figure, estate, "other")
    assert bool(check_findings([item], brief, SURVEY_ALL)[0]) is kept


def test_a_count_derived_from_job_rows_is_not_a_stated_figure():
    brief = make_brief("repair_logs", "Open damp jobs on Eastmoor.")
    records = {"repair-logs": ResearchStore().fetch("repair-logs", ("Eastmoor",))}
    assert len(check_findings([FINDINGS["repair_logs"][0]], brief, records)[0]) == 1


def test_a_guidance_finding_keeps_all_estates():
    brief = make_brief("guidance", "How fast must a report be investigated?")
    records = {"regulator-guidance": ResearchStore().fetch("regulator-guidance")}
    assert one(check_findings(FINDINGS["guidance"], brief, records)[0]).estate == "all"


def test_dropped_findings_are_counted_in_the_coverage_notes():
    stray = {**GOOD, "claim": "Millbrook inspections found 31 %.", "source_id": "inspections-2024"}
    report, _, _ = research("Q-02", findings={**FINDINGS, "survey": FINDINGS["survey"] + [stray]})
    assert "1 finding(s) dropped" in note(report, "survey").detail and note(report, "survey").status == "covered"
    assert not any(f.claim == stray["claim"] for f in report.findings)


def test_conflicting_figures_stay_side_by_side_with_their_sources_and_dates():
    report, api, _ = research("Q-02")
    assert {("31 %", "survey-2025", "2025-06"), ("18 %", "inspections-2024", "2024-06-17")} <= by_source(report)
    conflict = one(report.conflicts)
    assert (conflict.metric, conflict.estate) == ("share_of_homes_affected", "Millbrook")
    assert sorted((v["figure"], v["source_id"], v["date"]) for v in conflict.values) == \
        [("18 %", "inspections-2024", "2024-06-17"), ("31 %", "survey-2025", "2025-06")]
    sent = narrative_request(api)
    assert sent["system"] == NARRATIVE_PROMPT
    assert all(text in sent["messages"][0]["content"] for text in ("31 %", "18 %", "2025-06", "2024-06-17", "conflicts"))


def result(name, *items, failure=None):
    brief = make_brief(name, "Damp and mould on the three estates: the board report for Monday.")
    return SubagentResult(brief, [Finding(claim, source, (loc,), date, figure, estate, metric, name)
                                  for claim, source, loc, date, figure, estate, metric in items], failure)


def two_sources_say(*figures):
    rows = [(f"c{k}", source, loc, "2025-06", figure, "Eastmoor", "share_of_homes_affected")
            for k, (source, loc, figure) in enumerate(figures)]
    return synthesise([result("inspections", *rows)]).conflicts


def test_one_source_giving_two_different_figures_is_an_internal_inconsistency():
    conflict = one(two_sources_say(("inspections-2024", "INS-24-SUM-EM", "22 %"), ("inspections-2024", "INS-24-SUM-EM", "25 %")))
    assert conflict.kind == "internal" and (conflict.metric, conflict.estate) == ("share_of_homes_affected", "Eastmoor")
    assert sorted(v["figure"] for v in conflict.values) == ["22 %", "25 %"]
    assert {v["source_id"] for v in conflict.values} == {"inspections-2024"}


def test_a_conflict_between_two_sources_is_cross_source():
    conflict = one(two_sources_say(("inspections-2024", "INS-24-SUM-EM", "15 %"), ("survey-2025", "S25-Q7-EM", "24 %")))
    assert conflict.kind == "cross_source"


@pytest.mark.parametrize("figures", [
    [("survey-2025", "S25-Q7-EM", "24 %"), ("survey-2025", "S25-Q7-EM", "24%")],
    [("survey-2025", "S25-Q7-EM", "24 %"), ("survey-2025", "S25-Q7-EM", "55 of 230")],
    [("inspections-2024", "INS-24-SUM-EM", "31 %"), ("survey-2025", "S25-Q7-EM", "31.0 %")],
    [("inspections-2024", "INS-24-SUM-EM", "31 %"), ("survey-2025", "S25-Q7-EM", "31.00%")],
])
def test_the_same_figure_written_two_ways_is_no_conflict_of_either_kind(figures):
    assert two_sources_say(*figures) == []


def test_the_same_figure_twice_is_corroboration_not_a_conflict():
    report = synthesise([
        result("survey", ("a", "survey-2025", "S25-Q7-MB", "2025-06", "31 %", "Millbrook", "share_of_homes_affected"),
               ("b", "survey-2025", "S25-C-MB", "2025-06", "34", "Millbrook", "other"),
               ("f", "survey-2025", "S25-Q7-EM", "2025-06", "55 of 230", "Eastmoor", "share_of_homes_affected"),
               ("g", "survey-2025", "S25-Q7-EM", "2025-06", "24 %", "Eastmoor", "share_of_homes_affected")),
        result("inspections", ("c", "inspections-2024", "INS-24-SUM-MB", "2024-06", "31%", "Millbrook",
                               "share_of_homes_affected"),
               ("d", "inspections-2024", "INS-24-SUM-SF", "2024-07", "23 %", "Stonefield", "share_of_homes_affected"),
               ("e", "inspections-2024", "INS-24-3147", "2024-06", "1", "Millbrook", "other")),
    ])
    assert report.conflicts == [] and len(report.findings) == 7, \
        "31 % twice is corroboration; one source's count and share is not a disagreement between sources"


def test_coverage_tells_a_search_that_found_nothing_from_a_source_that_failed():
    report = synthesise([result("survey"), result("inspections", failure=SubagentFailure(
        "inspections", "timeout", "inspections: ...", 2, [], ["query one estate at a time"]))],
        plan_names=["inspections", "survey", "guidance"])
    status = {n.subagent: n.status for n in report.coverage_notes}
    assert status == {"inspections": "failed/timeout", "survey": "no_findings", "guidance": "failed/not_run"}
    assert "not the same as finding nothing" in note(report, "inspections").detail


# --- Step 4: one targeted follow-up per gap ---


def test_a_partial_timeout_gets_one_follow_up_for_the_missing_estate():
    store = Store({"inspections-2024": [partial_timeout(), partial_timeout()]})
    report, api, _ = research("Q-04", store=store)
    follow_up = one(report.follow_ups)
    assert (follow_up.subagent, follow_up.scope, follow_up.sources) == ("inspections", ("Millbrook",),
                                                                        ("inspections-2024",))
    assert any("Eastmoor" in claim for claim in follow_up.known_findings), "it is told what is already known"
    assert store.fetches("inspections-2024") == [("Eastmoor", "Millbrook", "Stonefield")] * 2 + [("Millbrook",)]
    assert ("18 %", "inspections-2024", "2024-06-17") in by_source(report)
    assert ("15 %", "inspections-2024", "2024-05-20") in by_source(report), "the partial results are kept"
    assert note(report, "inspections").status == "covered" and "follow-up" in note(report, "inspections").detail


def test_a_follow_up_is_sent_once():
    store = Store({"inspections-2024": [partial_timeout(), partial_timeout(), SourceError("timeout"),
                                        SourceError("timeout")]})
    report, _, _ = research("Q-04", store=store)
    assert len(report.follow_ups) == 1 and len(store.fetches("inspections-2024")) == 4
    assert note(report, "inspections").status == "partial/timeout"


def failed(name, kind, *items):
    return result(name, *items, failure=SubagentFailure(name, kind, f"{name}: ...", 2, [], []))


EASTMOOR = ("15 %", "inspections-2024", "INS-24-SUM-EM", "2024-05-20", "15 %", "Eastmoor", "share_of_homes_affected")


@pytest.mark.parametrize("qid, results", [
    ("Q-04", [failed("inspections", "permission", EASTMOOR)]),  # access: a person, not a retry
    ("Q-04", [failed("inspections", "bad_output", EASTMOOR)]),
    ("Q-02", [failed("inspections", "timeout")]),  # Millbrook only, nothing came back: the same query again
    ("Q-04", [failed("inspections", "timeout")]),  # every estate missing: narrowing is not possible
    ("Q-04", [failed("guidance", "timeout")]),  # no estate to narrow to
    ("Q-04", [result("inspections", EASTMOOR)]),  # no failure: an estate without findings is an answer
])
def test_no_follow_up_when_a_retry_cannot_help(qid, results):
    question = QUESTIONS[qid]["question"]
    assert gap_check(synthesise(results, question), question) == []


def test_gap_check_narrows_to_the_estates_asked_about():
    question = "What share of homes on Millbrook and Stonefield are affected by damp or mould?"
    report = synthesise([failed("inspections", "timeout", EASTMOOR,
                                ("s", "inspections-2024", "INS-24-SUM-SF", "2024-07-08", "23 %", "Stonefield",
                                 "share_of_homes_affected"))], question)
    follow_up = one(gap_check(report, question))
    assert follow_up.scope == ("Millbrook",) and isinstance(follow_up, Brief)


# --- Live check (optional, about 1 cent): uv run pytest -m live -s labs/lab-05-research-coordinator/starter ---


@pytest.mark.live
def test_live_one_subagent_and_the_synthesis_on_haiku():
    import anthropic

    config = Config()
    config.model = config.cheap_model  # the coordinator on Haiku 5.5 too: the test checks the sources, not the prose
    report = Coordinator(anthropic.Anthropic(), config).research(QUESTIONS["Q-05"]["question"])
    print(f"\n{report.calls} calls, ${report.cost_usd:.4f}, {len(report.findings)} findings")
    for f in report.findings:
        print(f"  [{f.source_id} {','.join(f.locations)} {f.date}] {f.claim}")
    print(report.summary)
    records = {r["id"] for r in data.research_records("survey-2025")}
    assert report.calls == 3 and report.findings and report.failures == []
    assert all(f.source_id == "survey-2025" and set(f.locations) <= records for f in report.findings)
    assert report.summary and report.cost_usd < 0.02
