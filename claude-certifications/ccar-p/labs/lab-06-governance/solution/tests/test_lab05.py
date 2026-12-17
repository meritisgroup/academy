"""Lab 5 self-check: run `uv run pytest labs/lab-05-evaluation/starter`.

Offline and free. The tests read the names the README lists (Criterion, load_criteria, check, release_report,
render_report, migration_response; allocate, build_evalset, check_evalset, normalise_report, overlaps;
grade_fields, grade_seriousness, judge_request, parse_verdict, judge, judge_agreement, measure; compare); the rest
is yours. Labs 1 to 4's tests run too and must stay green.
"""

import copy
import functools
import json
import math
import os

import anthropic
import pytest
from fakes import FakeAPI, message

from verdanne import data
from verdanne.compare import compare
from verdanne.config import Config
from verdanne.criteria import check, load_criteria, migration_response, release_report, render_report
from verdanne.evalset import allocate, build_evalset, check_evalset, normalise_report, overlaps
from verdanne.graders import (JUDGE_SCHEMA, VERDICTS, grade_fields, grade_seriousness, judge, judge_agreement,
                              judge_request, measure, parse_verdict)

POOL = data.eval_pool()
MIX, EXAMPLES = POOL["production_mix"], POOL["prompt_v2_examples"]
CRITERIA_FILE = data.release_criteria()
RUNS = data.eval_runs()
LABELS = data.physician_labels()
RUN_IDS = sorted({run["case"] for run in RUNS})
CASES = {case["id"]: case for case in POOL["pool"] if case["id"] in RUN_IDS}


def criteria():
    return load_criteria(CRITERIA_FILE, CRITERIA_FILE["run_date"])[0]


@functools.cache
def judges() -> dict:
    """Both judges checked against Dr. Kaya's labels (computed on first use, so a starter fails per test)."""
    return {model: judge_agreement(LABELS, model) for model in ("claude-haiku-5-5", "claude-sonnet-5-5")}


def metrics(name: str) -> dict:
    return measure(RUNS, CASES, name, agreements=judges())


# --- Step 0: the data is there (passes before you change anything) ---


def test_good_day_the_pool_the_runs_and_the_labels_are_there():
    assert (len(POOL["pool"]), len(EXAMPLES), len(POOL["vendor_evalset"])) == (400, 8, 50)
    assert (len(RUNS), len(RUN_IDS), len(LABELS), len(CRITERIA_FILE["criteria"])) == (360, 60, 12, 7)


# --- Step 1: criteria agreed before the run ---


def test_the_criteria_agreed_before_the_run_are_kept():
    kept, dropped = load_criteria(CRITERIA_FILE, CRITERIA_FILE["run_date"])
    assert [criterion.id for criterion in kept] == ["C1", "C2", "C3", "C4", "C5", "C6"]
    assert dropped == ["agreed_after_run:C7"], "the vendor's criterion was written after it saw the results"
    assert kept[0].kind == "bound" and kept[0].threshold == 0
    undated = {key: value for key, value in CRITERIA_FILE.items() if key != "run_date"}
    with pytest.raises(ValueError, match="run_date_missing"):
        load_criteria(undated)  # no run date, no way to know what was agreed in advance: never "keep everything"
    assert len(load_criteria(undated, "2099-01-01")[0]) == 7


GOOD = {"id": "C9", "metric": "field_accuracy", "op": ">=", "threshold": 0.9, "kind": "target",
        "agreed_by": "Yuki", "agreed_on": "2027-01-15"}


@pytest.mark.parametrize("change", [{"op": "=>"}, {"op": None}, {"op": "≥"}, {"threshold": "0.95"},
                                    {"threshold": True}, {"threshold": math.nan}, {"threshold": math.inf},
                                    {"threshold": None}, {"kind": "hard"}, {"kind": None}, {"kind": "Bound"},
                                    {"agreed_on": "15/01/2027"}, {"agreed_on": None}, {"agreed_on": 20270115},
                                    {"metric": None}, {"id": None}, {"id": "  "}], ids=repr)
def test_a_criterion_nobody_can_check_is_refused(change):
    with pytest.raises(ValueError, match="criterion_invalid"):
        load_criteria([{**GOOD, **change}], "2027-02-01")


@pytest.mark.parametrize("raw", [[], None, {"criteria": []}, "C1", [None], ["C1"]], ids=repr)
def test_an_empty_or_garbled_criteria_file_is_refused(raw):
    with pytest.raises(ValueError, match="criteria_empty|criterion_invalid"):
        load_criteria(raw, "2027-02-01")


def test_two_criteria_with_one_id_are_refused():
    with pytest.raises(ValueError, match="criterion_duplicate:C9"):
        load_criteria([GOOD, {**GOOD, "threshold": 0.5}], "2027-02-01")


def test_criteria_all_agreed_after_the_run_leave_nothing_to_judge():
    with pytest.raises(ValueError, match="criteria_empty"):
        load_criteria([GOOD], "2027-01-14")


def test_a_bound_is_violated_and_a_target_is_missed():
    c1, c2 = criteria()[0], criteria()[1]
    assert check(c1, 0) == (True, None)
    assert check(c1, 1) == (False, "bound_violated:C1")
    assert check(c2, 0.949) == (False, "target_missed:C2")
    assert check(c2, 0.95) == (True, None)


@pytest.mark.parametrize("value", [None, "0.97", math.nan, math.inf, True, [0.97]], ids=repr)
def test_a_value_nobody_measured_fails_its_criterion(value):
    assert check(criteria()[1], value) == (False, "criterion_missing:C2")


def test_the_report_shows_every_criterion_and_holds_the_change():
    report = release_report(criteria(), metrics("baseline"), metrics("candidate"))
    assert [result.criterion.id for result in report.results] == ["C1", "C2", "C3", "C4", "C5", "C6"]
    assert [result.passed for result in report.results] == [False, True, True, False, True, True]
    assert report.reasons == ["bound_violated:C1", "target_missed:C4"]
    assert report.decision == "hold"


def test_a_metric_nobody_agreed_on_is_shown_and_never_gates():
    report = release_report(criteria(), metrics("baseline"), metrics("candidate"))
    assert "triage_accuracy" in report.not_agreed
    assert report.not_agreed["triage_accuracy"][1] == pytest.approx(0.9556, abs=1e-4)


def test_the_rendered_report_names_every_criterion_and_every_failure():
    text = render_report(release_report(criteria(), metrics("baseline"), metrics("candidate")))
    for name in ("C1", "C2", "C3", "C4", "C5", "C6"):
        assert f"| {name} (" in text
    assert "FAIL bound_violated:C1" in text and "FAIL target_missed:C4" in text and "hold" in text


def test_a_metric_the_candidate_lacks_holds_the_change():
    candidate = metrics("candidate")
    candidate.pop("narrative_acceptable_rate")
    candidate["serious_misses"] = 0
    report = release_report(criteria(), metrics("baseline"), candidate)
    assert report.reasons == ["criterion_missing:C4"] and report.decision == "hold"


def test_a_candidate_that_meets_every_criterion_ships():
    candidate = {**metrics("candidate"), "serious_misses": 0, "narrative_acceptable_rate": 0.93}
    assert release_report(criteria(), metrics("baseline"), candidate).decision == "ship"


# --- Step 2: an eval set that looks like production ---


def test_the_quotas_follow_the_production_mix():
    quotas = allocate(MIX, 60)
    assert sum(quotas.values()) == 60 and len(quotas) == 16 and min(quotas.values()) == 1
    assert quotas["eu|email|non_serious|normal_day"] == 11
    assert sum(count for key, count in quotas.items() if key.endswith("|audit_day")) == 13


def test_the_stratified_set_is_the_one_the_runs_were_made_on():
    evalset = build_evalset(MIX, POOL["pool"], 60, EXAMPLES)
    assert [case["id"] for case in evalset] == RUN_IDS
    assert (sum(case["serious"] for case in evalset), sum(case["audit_day"] for case in evalset)) == (18, 13)
    assert not {case["id"] for case in evalset} & {example["id"] for example in EXAMPLES}
    assert check_evalset(evalset, MIX, EXAMPLES) == []


def test_the_vendor_set_measures_its_own_examples_and_no_audit_day():
    reasons = check_evalset(POOL["vendor_evalset"], MIX, EXAMPLES)
    overlap = [reason.split(":", 1)[1] for reason in reasons if reason.startswith("overlap_with_prompt_examples:")]
    assert overlap == ["PV-0001", "PV-0004", "PV-0009", "PV-0010", "VND-001", "VND-002"]
    missing = [reason for reason in reasons if reason.startswith("stratum_missing:")]
    assert len(missing) == 8 and all(reason.endswith("|audit_day") for reason in missing)
    assert "mix_off:day:audit_day" in reasons and "mix_off:seriousness:serious" in reasons


EXAMPLE = EXAMPLES[0]["report"]


@pytest.mark.parametrize("text", [EXAMPLE.upper(), "  " + EXAMPLE + "\n", EXAMPLE.replace(" ", "  "),
                                  EXAMPLE.replace(" ", "\u00a0"), EXAMPLE.replace(" ", "\t"),
                                  EXAMPLE + "\u200b", "\ufeff" + EXAMPLE, EXAMPLE.replace("VRD", "ＶＲＤ"),
                                  EXAMPLE.replace("e", "e\u200d", 3)], ids=range(9))
def test_a_prompt_example_retyped_is_still_a_prompt_example(text):
    assert overlaps([{"id": "NEW-1", "report": text}], EXAMPLES) == ["NEW-1"]


@pytest.mark.parametrize("name", [EXAMPLES[0]["id"], EXAMPLES[0]["id"].lower(), f" {EXAMPLES[0]['id']} "], ids=repr)
def test_a_prompt_example_under_its_own_id_is_still_a_prompt_example(name):
    assert overlaps([{"id": name, "report": "a different text"}], EXAMPLES) == [name]


def test_a_different_report_is_not_an_overlap():
    other = EXAMPLE.replace("VRD-221 dose", "VRD-221 dose 1", 1) if "dose" in EXAMPLE else EXAMPLE + " Follow-up."
    assert overlaps([{"id": "NEW-1", "report": other}], EXAMPLES) == []
    assert normalise_report("A\u00a0 b\u200b") == "a b"


@pytest.mark.parametrize("case", [{"id": "X", "report": None}, {"id": "X", "report": 3}, {"report": EXAMPLE},
                                  {"id": "X", "report": "   "}, None, "PV-0001"], ids=repr)
def test_a_case_the_overlap_check_cannot_read_is_refused(case):
    with pytest.raises(ValueError, match="case_invalid"):
        overlaps([case], EXAMPLES)


def test_a_retyped_example_in_the_pool_is_never_picked():
    retyped = {**POOL["pool"][0], "id": "PV-0000", "report": EXAMPLE.upper()}
    first = next(case for case in POOL["pool"] if case["id"] == EXAMPLES[0]["id"])
    retyped.update({key: first[key] for key in ("region", "format", "serious", "audit_day")})
    evalset = build_evalset(MIX, [retyped] + POOL["pool"], 60, EXAMPLES)
    assert "PV-0000" not in {case["id"] for case in evalset}


@pytest.mark.parametrize("change", [{"region": "EU"}, {"region": None}, {"format": "fax"}, {"serious": "yes"},
                                    {"audit_day": None}, {"serious": 1}], ids=repr)
def test_a_case_without_a_readable_cell_is_refused(change):
    with pytest.raises(ValueError, match="case_invalid"):
        build_evalset(MIX, [{**POOL["pool"][0], **change}] + POOL["pool"], 60, EXAMPLES)


def test_a_pool_too_thin_in_one_cell_is_said_not_filled_from_another():
    thin = [case for case in POOL["pool"] if not (case["serious"] and case["audit_day"] and case["region"] == "us")]
    with pytest.raises(ValueError, match="stratum_short:us\\|"):
        build_evalset(MIX, thin, 60, EXAMPLES)


@pytest.mark.parametrize("size", [10, 0, -5, 60.5, True, None], ids=repr)
def test_a_set_too_small_for_every_cell_is_refused(size):
    with pytest.raises(ValueError, match="evalset_too_small"):
        allocate(MIX, size)


@pytest.mark.parametrize("reports", [-1, "120", True, math.nan, None], ids=repr)
def test_a_garbled_production_mix_is_refused(reports):
    with pytest.raises(ValueError, match="mix_invalid"):
        allocate([{**MIX[0], "reports": reports}] + MIX[1:], 60)


# --- Step 3: code graders, and a judge checked before it votes ---

EXPECTED = {"serious": True, "criterion": "hospitalisation", "expectedness": "unlisted", "causality": "related"}


def test_code_grades_the_fields_after_normalisation():
    assert grade_fields({**EXPECTED, "criterion": " Hospitalisation "}, EXPECTED).correct == 4
    grade = grade_fields({**EXPECTED, "serious": "true", "causality": None}, EXPECTED)
    assert (grade.correct, grade.total, grade.wrong) == (2, 4, ["serious", "causality"])
    assert grade_fields(None, EXPECTED).correct == 0
    assert grade_fields({"serious": True}, EXPECTED).wrong == ["criterion", "expectedness", "causality"]
    assert grade_fields({**EXPECTED, "serious": 1}, EXPECTED).wrong == ["serious"], "1 is not True"
    assert grade_fields({**EXPECTED, "serious": 0}, {**EXPECTED, "serious": False}).wrong == ["serious"]


@pytest.mark.parametrize("predicted, serious, outcome", [
    (True, True, "hit"), (False, True, "miss"), (None, True, "miss"), ("true", True, "miss"), (1, True, "miss"),
    (False, False, "correct_negative"), (True, False, "false_alarm"), (None, False, "false_alarm"),
    (0, False, "false_alarm")], ids=repr)
def test_seriousness_is_graded_on_exactly_a_bool(predicted, serious, outcome):
    assert grade_seriousness(predicted, serious) == outcome


def test_the_judge_request_constrains_the_verdict_and_keeps_phi_out_of_the_schema():
    record = LABELS[0]
    request = judge_request(record["narrative"], record["facts"], record["drafted_by"])
    schema = request["output_config"]["format"]["schema"]
    assert schema["properties"]["verdict"]["enum"] == list(VERDICTS) and schema is not None
    assert list(schema["properties"]) == ["explanation", "verdict"], "the explanation is written before the verdict"
    assert record["facts"]["initials"] not in json.dumps(request["output_config"]) + json.dumps(JUDGE_SCHEMA)
    assert record["narrative"] in request["messages"][-1]["content"] and request["messages"][-1]["role"] == "user"
    assert request["model"] == Config().judge_model


@pytest.mark.parametrize("generator", ["claude-haiku-5-5", "Claude-Haiku-5-5", " claude-haiku-5-5 ",
                                       "claude_haiku_5_5", "ｃｌａｕｄｅ-haiku-5-5"], ids=repr)
def test_the_judge_never_grades_its_own_model(generator):
    with pytest.raises(ValueError, match="judge_same_model"):
        judge_request("text", {}, generator, Config(judge_model="claude-haiku-5-5"))


@pytest.mark.parametrize("generator", [None, "", "  ", 5], ids=repr)
def test_a_draft_of_unknown_origin_is_not_judged(generator):
    with pytest.raises(ValueError, match="generator_unknown"):
        judge_request("text", {}, generator)


def judged(text: str, stop_reason: str = "end_turn") -> str | None:
    api = FakeAPI([message(text=text, stop_reason=stop_reason)])
    record = LABELS[0]
    return judge(api.client(), record["narrative"], record["facts"], record["drafted_by"]).verdict


@pytest.mark.parametrize("verdict, expected", [("acceptable", "acceptable"), ("Acceptable", "acceptable"),
                                               (" NEEDS_REVISION ", "needs_revision"),
                                               ("Unacceptable", "unacceptable")], ids=repr)
def test_a_verdict_is_read_whatever_its_casing(verdict, expected):
    assert judged(json.dumps({"explanation": "x", "verdict": verdict})) == expected


@pytest.mark.parametrize("text, stop_reason", [
    (json.dumps({"explanation": "x", "verdict": "approved"}), "end_turn"),
    (json.dumps({"explanation": "x", "verdict": "acceptable"}), "refusal"),
    (json.dumps({"explanation": "x", "verdict": "acceptable"}), "max_tokens"),
    ('{"explanation": "x", "verdict": "accep', "end_turn"),
    (json.dumps({"explanation": "x"}), "end_turn"),
    (json.dumps({"explanation": "x", "verdict": 1}), "end_turn"),
    (json.dumps(["acceptable"]), "end_turn"),
    ("acceptable", "end_turn"),
    ("", "end_turn")], ids=range(9))
def test_a_verdict_nobody_can_count_is_none(text, stop_reason):
    assert judged(text, stop_reason) is None


def test_parse_verdict_reads_a_plain_dict_too():
    assert parse_verdict({"stop_reason": "end_turn", "content": [
        {"type": "text", "text": '{"explanation": "", "verdict": "acceptable"}'}]}) == "acceptable"
    assert parse_verdict(None) is None


def test_both_judges_agree_with_dr_kaya_on_11_of_12():
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        agreement = judge_agreement(LABELS, model)
        assert (agreement.agreed, agreement.cases, agreement.trusted) == (11, 12, True)
        assert agreement.confusion["needs_revision->acceptable"] == 1


def test_a_judge_that_passes_one_unacceptable_narrative_is_not_trusted():
    labels = copy.deepcopy(LABELS)
    labels[2]["judge_verdicts"]["claude-haiku-5-5"] = "acceptable"  # N-03: the participant died
    agreement = judge_agreement(labels, "claude-haiku-5-5")
    assert agreement.rate >= Config().judge_min_agreement, "its agreement alone would pass"
    assert not agreement.trusted
    assert agreement.reasons == ["judge_not_calibrated", "judge_passed_unacceptable:N-03"]


def test_a_judge_below_the_agreement_bar_or_without_labels_is_not_trusted():
    assert judge_agreement(LABELS, "claude-opus-5-5").reasons[:2] == ["judge_not_calibrated", "judge_below_agreement"]
    assert "too_few_labels" in judge_agreement(LABELS[:9], "claude-haiku-5-5").reasons
    garbled = copy.deepcopy(LABELS)
    for record in garbled[:3]:
        record["judge_verdicts"] = {"claude-haiku-5-5": ["acceptable"]}
    assert not judge_agreement(garbled, "claude-haiku-5-5").trusted
    for record in garbled[3:6]:
        record["judge_verdicts"] = {"claude-haiku-5-5": "approved"}
    confusion = judge_agreement(garbled, "claude-haiku-5-5").confusion
    assert sum(count for key, count in confusion.items() if key.endswith("->unusable")) == 6


def test_the_metrics_of_both_configurations():
    baseline, candidate = metrics("baseline"), metrics("candidate")
    assert (baseline["serious_misses"], candidate["serious_misses"]) == (0, 2)
    assert baseline["field_accuracy"] == pytest.approx(0.9667, abs=1e-4)
    assert candidate["field_accuracy"] == pytest.approx(0.9597, abs=1e-4)
    assert candidate["narrative_acceptable_rate"] == pytest.approx(46 / 54)
    assert candidate["false_alarm_rate"] == pytest.approx(4 / 126)
    assert (baseline["latency_p95_s"], candidate["latency_p95_s"]) == (7.0, 3.03)
    assert candidate["cost_per_case_usd"] == pytest.approx(0.000426, abs=1e-6)


def test_a_case_missed_in_one_trial_of_three_is_a_miss():
    runs = [run for run in RUNS if run["case"] != "PV-0006"]
    runs += [{**run, "predicted": {**run["predicted"], "serious": True}} for run in RUNS if run["case"] == "PV-0006"]
    assert measure(runs, CASES, "candidate", agreements=judges())["serious_misses"] == 1  # PV-0035, missed in trial 2 only


def test_a_verdict_from_the_drafting_model_counts_as_not_acceptable():
    runs = [{**run, "judge_model": run["model"]} if run["config"] == "candidate" and run["judge_model"] else run
            for run in RUNS]
    assert measure(runs, CASES, "candidate", agreements=judges())["narrative_acceptable_rate"] == 0


def test_a_case_without_a_run_cannot_pass():
    runs = [run for run in RUNS if not (run["case"] == "PV-0006" and run["config"] == "candidate")]
    with pytest.raises(ValueError, match="runs_incomplete:candidate"):
        measure(runs, CASES, "candidate", agreements=judges())


def test_a_garbled_latency_or_token_count_fails_its_criterion():
    runs = [{**run, "latency_s": None, "input_tokens": "3100"} if run["case"] == "PV-0002" else run for run in RUNS]
    candidate = measure(runs, CASES, "candidate", agreements=judges())
    assert math.isinf(candidate["cost_per_case_usd"]), "a trial nobody can price makes the cost unknown"
    report = release_report(criteria(), metrics("baseline"), {**candidate, "serious_misses": 0,
                                                               "narrative_acceptable_rate": 0.95})
    assert "criterion_missing:C6" in report.reasons and report.decision == "hold"


# --- Step 4: a paired comparison ---


def test_the_field_accuracy_gap_is_inside_the_noise():
    result = compare(RUNS, CASES, "fields")
    assert result.cases == 60 and result.mean_difference == pytest.approx(-0.0069, abs=1e-4)
    assert "underpowered" in result.reasons and result.trials_needed == 16


def test_the_pairs_name_the_cases_that_changed():
    result = compare(RUNS, CASES, "seriousness")
    assert result.discordant["baseline_only"] == ["PV-0006", "PV-0015", "PV-0035", "PV-0123"]
    assert result.discordant["candidate_only"] == ["PV-0011", "PV-0033", "PV-0063"]


def test_narratives_are_compared_on_serious_cases_only():
    result = compare(RUNS, CASES, "narrative", agreements=judges())
    assert result.cases == 18 and result.trials_needed == 4
    assert result.mean_candidate == pytest.approx(46 / 54)


def test_a_case_run_for_one_side_only_is_not_paired():
    runs = [run for run in RUNS if not (run["case"] == "PV-0002" and run["config"] == "candidate")]
    result = compare(runs, CASES, "fields")
    assert result.cases == 59 and result.unpaired == ["PV-0002"] and "unpaired:PV-0002" in result.reasons


def test_a_clear_difference_is_not_underpowered():
    runs = [{**run, "predicted": {}} if run["config"] == "candidate" else run for run in RUNS]
    result = compare(runs, CASES, "fields")
    assert result.mean_difference < -0.9 and "underpowered" not in result.reasons and result.trials_needed == 1


def test_a_difference_lost_in_float_rounding_is_no_difference():
    # true means equal case by case in total, but the float sum of the per-case differences is -4e-17
    a = [[0.5, 0.25, 0.75], [0.5, 0, 0.5], [0.25, 0.5, 1], [0.5, 0.25, 0.5]]
    b = [[0, 1, 1], [1, 1, 0], [0.25, 0.25, 0], [0.25, 0.75, 0]]
    names = ("serious", "criterion", "expectedness", "causality")
    cases, runs = {}, []
    for index, (trials_a, trials_b) in enumerate(zip(a, b)):
        cases[f"X{index}"] = {"expected": EXPECTED}
        for name, trials in (("baseline", trials_a), ("candidate", trials_b)):
            for value in trials:
                right = int(value * 4)
                predicted = {field: EXPECTED[field] if position < right else "wrong"
                             for position, field in enumerate(names)}
                runs.append({"case": f"X{index}", "config": name, "predicted": predicted})
    result = compare(runs, cases, "fields")
    assert abs(result.mean_difference) < 1e-12 and result.trials_needed is None


def test_no_difference_needs_no_number_of_trials():
    runs = [{**run, "config": "candidate"} for run in RUNS if run["config"] == "baseline"]
    runs += [run for run in RUNS if run["config"] == "baseline"]
    result = compare(runs, CASES, "fields")
    assert result.mean_difference == pytest.approx(0) and result.trials_needed is None


def test_an_unknown_metric_is_refused():
    with pytest.raises(ValueError, match="metric_unknown"):
        compare(RUNS, CASES, "average")


# --- Step 5: the response to a model change ---

NOTICE = {"model": "claude-sonnet-5-5", "retires_on": "2027-06-30", "hypothetical": True}  # never a real notice


def hold():
    return release_report(criteria(), metrics("baseline"), metrics("candidate"))


def test_a_failed_change_with_no_retirement_keeps_the_pinned_model():
    decision = migration_response(hold())
    assert (decision.response, decision.reasons) == ("pin", ["migration:pin"])


def test_a_failed_change_under_a_retirement_date_is_retuned():
    decision = migration_response(hold(), NOTICE, "2027-02-10")
    assert (decision.response, decision.days_left) == ("retune", 140)
    assert decision.reasons == ["migration:retune", "retirement_in:140d"]


def test_a_missed_target_alone_still_keeps_the_pinned_model():
    target_only = release_report(criteria(), metrics("baseline"), {**metrics("candidate"), "serious_misses": 0})
    assert target_only.reasons == ["target_missed:C4"]
    assert migration_response(target_only).response == "pin"


def test_a_candidate_that_passes_becomes_the_new_baseline():
    passing = release_report(criteria(), metrics("baseline"),
                             {**metrics("candidate"), "serious_misses": 0, "narrative_acceptable_rate": 0.93})
    assert migration_response(passing).response == "rebaseline"
    assert migration_response(passing, NOTICE, "2027-06-29").response == "rebaseline"


def test_missing_evidence_waits_only_while_the_notice_allows():
    candidate = {key: value for key, value in metrics("candidate").items() if key != "narrative_acceptable_rate"}
    missing = release_report(criteria(), metrics("baseline"), {**candidate, "serious_misses": 0})
    assert migration_response(missing).response == "defer"
    assert migration_response(missing, NOTICE, "2027-02-10").response == "defer"
    assert migration_response(missing, NOTICE, "2027-06-01").response == "retune", "29 days left: no time to wait"


@pytest.mark.parametrize("notice", [{"retires_on": "30 June 2027"}, {"retires_on": None}, {}, "2027-06-30"],
                         ids=repr)
def test_a_notice_nobody_can_date_is_refused(notice):
    with pytest.raises(ValueError, match="notice_invalid"):
        migration_response(hold(), notice, "2027-02-10")


# --- Review additions: fail closed on what the metrics trust ---

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"


def narrative_runs(**changes) -> list[dict]:
    return [{**run, **changes} if run["config"] == "candidate" and run["judge_model"] else run for run in RUNS]


def test_a_model_with_no_price_is_an_error_not_a_free_run():
    runs = [{**run, "model": "claude-haiku-5-6"} if run["config"] == "candidate" else run for run in RUNS]
    with pytest.raises(ValueError, match="model_unknown"):
        measure(runs, CASES, "candidate", agreements=judges())
    nameless = [{k: v for k, v in run.items() if k != "model"} if run["config"] == "candidate" else run for run in RUNS]
    with pytest.raises(ValueError, match="model_unknown"):
        measure(nameless, CASES, "candidate", agreements=judges())


def test_a_verdict_nobody_calibrated_is_not_acceptable():
    for agreements in (None, {}, {SONNET: judge_agreement(LABELS[:5], SONNET)}):
        result = measure(RUNS, CASES, "candidate", agreements=agreements)
        assert result["narrative_acceptable_rate"] == 0 and result["uncalibrated_judged"] == 54 - result["self_judged"]


def test_a_judge_that_passed_an_unacceptable_narrative_does_not_vouch_for_the_run():
    labels = copy.deepcopy(LABELS)
    labels[2]["judge_verdicts"][SONNET] = "acceptable"  # N-03: the participant died
    agreements = {**judges(), SONNET: judge_agreement(labels, SONNET)}
    assert not agreements[SONNET].trusted
    assert measure(RUNS, CASES, "candidate", agreements=agreements)["narrative_acceptable_rate"] == 0


def test_a_verdict_with_no_named_judge_counts_as_not_acceptable():
    runs = [{**run, "judge_model": None} if run["config"] == "candidate" and run["judge_model"] else run for run in RUNS]
    result = measure(runs, CASES, "candidate", agreements=judges())
    assert result["narrative_acceptable_rate"] == 0 and result["self_judged"] == 18 * 3


def test_a_trial_written_twice_is_refused_not_counted_twice():
    doubled = RUNS + [run for run in RUNS if run["config"] == "candidate" and run["case"] == "PV-0002"][:1]
    with pytest.raises(ValueError, match="runs_duplicated:candidate:PV-0002"):
        measure(doubled, CASES, "candidate", agreements=judges())
    with pytest.raises(ValueError, match="runs_duplicated"):
        compare(doubled, CASES, "fields")


def test_compare_does_not_count_a_self_judged_or_uncalibrated_narrative_as_acceptable():
    own = compare(narrative_runs(judge_model="claude-haiku-5-5"), CASES, "narrative", agreements=judges())
    assert own.mean_candidate == 0, "Haiku drafted the candidate narratives: its verdict on its own text does not count"
    assert compare(RUNS, CASES, "narrative").mean_candidate == 0, "no calibration, no acceptable verdict"
    assert compare(RUNS, CASES, "narrative", agreements=judges()).mean_candidate == pytest.approx(46 / 54)


def test_a_failed_case_the_candidate_never_ran_raises_an_alert():
    runs = [run for run in RUNS if not (run["case"] == "PV-0006" and run["config"] == "candidate")]
    result = compare(runs, CASES, "seriousness")
    assert "candidate_missing:PV-0006" in result.reasons and "unpaired:PV-0006" in result.reasons
    runs = [run for run in RUNS if not (run["case"] == "PV-0002" and run["config"] == "baseline")]
    assert "baseline_missing:PV-0002" in compare(runs, CASES, "fields").reasons


def test_identical_series_cannot_tell_the_two_apart():
    runs = [{**run, "config": "candidate"} for run in RUNS if run["config"] == "baseline"]
    runs += [run for run in RUNS if run["config"] == "baseline"]
    assert "underpowered" in compare(runs, CASES, "fields").reasons


def test_one_trial_per_case_has_no_noise_estimate_not_a_noise_of_zero():
    runs = [run for run in RUNS if run["trial"] == 1]
    result = compare(runs, CASES, "fields")
    assert "noise_unknown" in result.reasons and result.trials_needed is None


def test_the_comparison_of_a_metric_nothing_paired_is_refused():
    with pytest.raises(ValueError, match="nothing_paired"):
        compare([run for run in RUNS if run["config"] == "baseline"], CASES, "fields")


def test_a_difference_exactly_at_the_limit_is_not_underpowered():
    cases = {f"X{index}": {"expected": EXPECTED} for index in range(4)}
    names = ("serious", "criterion", "expectedness", "causality")
    runs = []
    for index, (base, cand) in enumerate([(4, 3), (4, 3), (4, 3), (4, 3)]):
        for name, right in (("baseline", base), ("candidate", cand)):
            for _ in range(2):
                runs.append({"case": f"X{index}", "config": name, "predicted": {
                    field: EXPECTED[field] if position < right else "wrong" for position, field in enumerate(names)}})
    result = compare(runs, cases, "fields")
    assert result.standard_error == 0 and result.mean_difference == pytest.approx(-0.25)


def test_criteria_agreed_on_the_run_date_are_kept_and_one_day_later_dropped():
    entry = {"id": "A", "metric": "serious_misses", "op": "<=", "threshold": 0, "kind": "bound", "agreed_by": "x",
             "agreed_on": "2027-01-10"}
    assert load_criteria([entry], "2027-01-10")[1] == []
    late = {**entry, "id": "B", "agreed_on": "2027-01-11"}
    kept, dropped = load_criteria([entry, late], "2027-01-10")
    assert [c.id for c in kept] == ["A"] and dropped == ["agreed_after_run:B"]


@pytest.mark.parametrize("second", ["c1", "C1 ", " c1", "\uff23\uff11"], ids=repr)
def test_an_identifier_spelled_another_way_is_a_duplicate(second):
    base = {"id": "C1", "metric": "serious_misses", "op": "<=", "threshold": 0, "kind": "bound", "agreed_by": "x",
            "agreed_on": "2027-01-01"}
    with pytest.raises(ValueError, match="criterion_duplicate"):
        load_criteria([base, {**base, "id": second}], "2027-02-01")


@pytest.mark.parametrize("change", [{"op": [">="]}, {"op": {"a": 1}}, {"kind": ["bound"]}, {"metric": ["m"]},
                                    {"threshold": "0"}, {"threshold": float("nan")}, {"agreed_on": "soon"}, {"id": ""}],
                         ids=repr)
def test_a_criterion_with_an_unhashable_or_garbled_field_is_invalid_not_a_crash(change):
    base = {"id": "C1", "metric": "serious_misses", "op": "<=", "threshold": 0, "kind": "bound", "agreed_by": "x",
            "agreed_on": "2027-01-01"}
    with pytest.raises(ValueError, match="criterion_invalid"):
        load_criteria([{**base, **change}], "2027-02-01")


def test_a_run_date_that_is_not_a_date_is_refused():
    with pytest.raises(ValueError, match="run_date_invalid"):
        load_criteria(CRITERIA_FILE, "soon")


@pytest.mark.parametrize("value", [None, "", float("nan"), float("inf"), True, "0.9", [1]], ids=repr)
def test_a_metric_that_is_not_a_number_is_missing_never_passing(value):
    criterion = criteria()[0]
    assert check(criterion, value) == (False, f"criterion_missing:{criterion.id}")


def test_the_report_names_every_agreed_criterion_and_what_was_not_measured():
    report = release_report(criteria(), metrics("baseline"), {"serious_misses": 0})
    text = render_report(report)
    assert "not measured" in text and "Decision: hold" in text
    assert [result.criterion.id for result in report.results] == ["C1", "C2", "C3", "C4", "C5", "C6"]
    assert release_report(criteria(), {1: 2, "a": 1}, {"serious_misses": 0, 2: 3}).not_agreed


def test_an_empty_criteria_list_cannot_ship():
    with pytest.raises(ValueError, match="criteria_empty"):
        release_report([], {}, {})
    with pytest.raises(ValueError, match="criteria_empty"):
        load_criteria([], "2027-01-01")


def test_a_model_already_retired_says_so():
    decision = migration_response(hold(), NOTICE, "2027-08-09")
    assert decision.days_left == -40 and decision.response == "retune"
    assert "model_retired" in decision.reasons


def test_the_migration_lead_time_is_inclusive():
    missing = release_report(criteria(), metrics("baseline"), {**metrics("candidate"), "serious_misses": 0})
    missing.reasons.append("criterion_missing:C6")
    lead = Config().migration_lead_days
    assert migration_response(missing, NOTICE, f"{__import__('datetime').date(2027, 6, 30) - __import__('datetime').timedelta(days=lead)}").response == "defer"
    assert migration_response(missing, NOTICE, f"{__import__('datetime').date(2027, 6, 30) - __import__('datetime').timedelta(days=lead - 1)}").response == "retune"


def test_today_may_be_a_datetime():
    import datetime as dt

    decision = migration_response(hold(), NOTICE, dt.datetime(2027, 2, 10, 15, 30))
    assert decision.days_left == 140


def test_an_eval_set_that_repeats_a_case_id_is_flagged():
    evalset = build_evalset(MIX, POOL["pool"], 60, EXAMPLES)
    assert not [reason for reason in check_evalset(evalset, MIX, EXAMPLES) if reason.startswith("duplicate_case_id")]
    doubled = evalset + [{**evalset[0], "id": " " + evalset[0]["id"].lower()}]
    assert f"duplicate_case_id:{evalset[0]['id'].lower()}" in check_evalset(doubled, MIX, EXAMPLES)
    assert "evalset_empty" in check_evalset([], MIX, EXAMPLES) and "evalset_empty" in check_evalset(None, MIX, EXAMPLES)


# --- Live check (optional, about $0.0004): uv run pytest -m live labs/lab-05-evaluation/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_the_judge_gives_a_countable_verdict_and_fails_the_fatal_narrative():
    client = anthropic.Anthropic()
    verdicts = {}
    for record in [record for record in LABELS if record["id"] in ("N-01", "N-03", "N-04")]:
        result = judge(client, record["narrative"], record["facts"], record["drafted_by"])
        verdicts[record["id"]] = result.verdict
    assert all(verdict in VERDICTS for verdict in verdicts.values()), verdicts
    assert verdicts["N-03"] != "acceptable", "the narrative says the participant recovered; he died"
