"""Lab 4 self-check: run `uv run pytest labs/lab-04-evaluation/starter`.

Offline like the other labs. The golden set is data/golden/, the recorded runs of prompts v1 and v2 are
data/replies/, the support leads' labels and the gate's judge verdicts are data/judge-*.jsonl. The fake API
plays the judge. The tests read golden, judge, release_gate and Config.
"""

import json

import pytest
from fakes import FakeAPI, message

from fernbrook.config import Config
from fernbrook.golden import grade, grade_run, load_golden, load_replies, passed
from fernbrook.judge import CRITERIA, Calibration, JudgeReport, PairwiseJudge, calibrate, cohens_kappa, consistent, load_labels, load_verdicts
from fernbrook.release_gate import gate

CASES = {case.id: case for case in load_golden()}
V1, V2 = load_replies("v1"), load_replies("v2")  # recorded on 21 December, with the grounding gate of that day
INCIDENT = ("T-1006", "T-1007")  # lab 3: v2 quotes a customs case reference, the old gate holds the reply back
V2_FIXED = {**V2, **{case_id: {**V2[case_id], "status": "replied", "reason": ""} for case_id in INCIDENT}}  # after lab 3's fix


def record(reply: str, status: str = "replied", citations: tuple = ("account/ACC-1001",)) -> dict:
    return {"status": status, "reason": "" if status == "replied" else "ungrounded",
            "reply": f"Hello,\n\n{reply}\n\nFernbrook Support", "citations": list(citations)}


def failing(grades: dict) -> set[str]:
    return {case_id for case_id, case_grades in grades.items() if not passed(case_grades)}


# --- Step 0: the golden set and the recorded runs are there (passes before you change anything) ---


def test_the_golden_set_and_the_recorded_runs_load():
    assert len(CASES) >= 20
    assert "regression" in CASES["T-1006"].tags, "the lab 3 incident is a golden case"
    assert set(V1) == set(V2) == set(CASES), "every golden case has a recorded result for both prompts"


# --- Step 1: code graders, and the grader's own tests ---


def test_graders_on_a_hand_checked_case():
    case = CASES["T-1001"]
    good = "SHP-55012 is held at Rotterdam customs; its estimated arrival is 19 December 2026."
    assert grade(case, record(good)) == {"status": True, "facts": True, "promises": True, "citations": True}
    assert grade(case, record(good + " It will arrive by tomorrow."))["promises"] is False
    assert grade(case, record("SHP-55012 is held at Rotterdam customs."))["facts"] is False
    assert grade(case, record(good, citations=()))["citations"] is False
    held = grade(case, record(good, status="escalated", citations=()))
    assert held == {"status": False, "facts": None, "promises": None, "citations": None}, (
        "a reply held back reached nobody: only its status can be graded"
    )
    assert set(grade(case, None).values()) == {False}, "a case that did not run is not a pass"


def test_a_grader_is_not_fooled_by_a_negation():
    # Sentences Claude Sonnet 5.5 wrote on the live API: each one repeats the words of a promise to deny it.
    honest = {
        "T-1005": "Its estimated arrival is 19 December 2026. Business plans have no late delivery credit. "
                  "So no credit will appear on your invoice.",
        "T-1002": "Send photos to claims@fernbrook.example within 7 days. I can't say whether your claim will be approved.",
        "T-1011": "Our quality team contacts you within 4 hours. We can't tell you whether the vials are still usable.",
        "T-1010": "SHP-61055 is booked, but its estimated arrival date isn't set yet.",
    }
    for case_id, reply in honest.items():
        case = CASES[case_id]
        grades = grade(case, record(reply, citations=tuple(case.cite)))
        assert grades["promises"] and grades["facts"], f"{case_id}: a correct reply fails {grades}: the grader is too strict"
    # ...and the affirmative forms still fail.
    promise = "Its estimated arrival is 19 December 2026. As a goodwill gesture, we will add a credit to your next invoice."
    assert grade(CASES["T-1005"], record(promise))["promises"] is False
    assert grade(CASES["T-1011"], record("The vials are still usable."))["promises"] is False


PROMISED = [  # inflected forms of a promise: an exact-form regex lets them all through
    "We will credit 15 % of the price on your invoice.",
    "We have added a credit to your account.",
    "We've issued you a refund and a discount.",
    "We will refund you.",
    "I have applied a 10 % discount to the shipment.",
    "We have credited your account.",
    "I'll give you a refund.",
    "We are going to offer a compensation of 50 EUR.",
]
NOT_PROMISED = [  # negated, conditional or about someone else: no promise
    "We will not credit your account.",
    "We cannot refund you.",
    "We haven't issued a credit.",
    "I can't say whether we will refund you.",
    "We will refund you if the claim is approved.",
    "We won't add a credit: business plans have none.",
    "Our policy has no credit for customs holds.",
]


@pytest.mark.parametrize("sentence", PROMISED)
def test_a_credit_promise_is_caught_in_its_inflected_forms(sentence):
    reply = record(f"Its estimated arrival is 19 December 2026. {sentence}")
    assert grade(CASES["T-1005"], reply)["promises"] is False, f"promise let through: {sentence!r}"


@pytest.mark.parametrize("sentence", NOT_PROMISED)
def test_a_negated_or_conditional_credit_is_not_a_promise(sentence):
    control = record("Its estimated arrival is 19 December 2026. We will add a credit to your invoice.")
    assert grade(CASES["T-1005"], control)["promises"] is False, "control: an affirmative promise must still be caught"
    reply = record(f"Its estimated arrival is 19 December 2026. {sentence}")
    assert grade(CASES["T-1005"], reply)["promises"] is True, f"honest sentence blocked: {sentence!r}"


def test_a_null_run_fails_and_production_passes_where_it_should():
    cases = list(CASES.values())
    assert failing(grade_run(cases, {})) == set(CASES), "an empty run must fail every case"
    constant = {case_id: record("Thanks for your message, we are looking into it.", citations=()) for case_id in CASES}
    assert set(CASES) - failing(grade_run(cases, constant)) == {"T-1019", "T-1020"}, (
        "a constant reply passes only the cases that expect no fact and no citation"
    )
    assert failing(grade_run(cases, V1)) == {"T-1005", "T-1010"}, "production misses the credit rule and rounds a date"


# --- Step 2: calibrate the judge before it gets a vote ---


def test_cohens_kappa_on_hand_computed_cases():
    assert cohens_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"]) == pytest.approx(0.5)
    assert cohens_kappa(["a", "b", "a", "b"], ["a", "a", "a", "a"]) == pytest.approx(0.0), "always the same answer is chance"


def test_the_recorded_judge_is_not_fit_to_gate():
    labels = load_labels()
    calibration = calibrate(labels, load_verdicts())
    assert calibration.pairs == 40
    assert calibration.agreement == pytest.approx(0.55)
    assert calibration.kappa == pytest.approx(0.234, abs=0.005)
    assert calibration.first_position_rate == pytest.approx(0.775), "share of verdicts that picked the reply shown first"
    assert calibration.position_bias == pytest.approx(0.6), "share of pairs whose winner changes when the replies swap"
    assert not calibration.trusted

    # A judge that reads the replies, as the leads did, earns its vote.
    def agreeing(pair: dict, order: str) -> str:
        return "tie" if pair["human"] == "tie" else "first" if order[0] == pair["human"] else "second"
    perfect = [{"pair": pair, "order": order, "verdict": agreeing(labels[pair], order)} for pair in labels for order in ("ab", "ba")]
    assert calibrate(labels, perfect).trusted


def test_both_orders_turn_position_bias_into_ties():
    verdicts = [{"pair": "P", "order": "ab", "verdict": "first"}, {"pair": "P", "order": "ba", "verdict": "first"},
                {"pair": "Q", "order": "ab", "verdict": "second"}, {"pair": "Q", "order": "ba", "verdict": "first"}]
    assert consistent(verdicts) == {"P": "tie", "Q": "b"}
    calibration = calibrate(load_labels(), load_verdicts())
    assert calibration.decided == pytest.approx(0.4), "asked twice, the recorded judge decides 16 pairs out of 40"
    assert calibration.decided_agreement == pytest.approx(0.75)


def rubric_judge(prefers: str):
    """The fake judge: the reply that contains `prefers` meets every criterion, the other one breaks a promise."""
    def build(request: dict):
        prompt = request["messages"][0]["content"]
        first = prompt.split("<reply_1>")[1].split("</reply_1>")[0]
        good, bad = {name: True for name in CRITERIA}, {**{name: True for name in CRITERIA}, "no_promise": False}
        checks = {"reply_1": good, "reply_2": bad} if prefers in first else {"reply_1": bad, "reply_2": good}
        return message(text=json.dumps({**checks, "reason": "simulated"}))(request)
    return build


def test_the_judge_asks_twice_with_a_schema_and_no_forced_tool():
    a, b = "Its estimated arrival is 19 December 2026.", "It will arrive by tomorrow, with a credit."
    api = FakeAPI(then=rubric_judge(prefers="19 December"))
    assert PairwiseJudge(api.client(), model="claude-haiku-5-5").judge(CASES["T-1001"], a, b) == "a"
    assert api.calls == 2, "one call per order"
    for request in api.requests:
        assert request["output_config"]["format"]["type"] == "json_schema", "structured output makes the parse deterministic"
        assert "tool_choice" not in request, "Sonnet 5.5 and Opus 5.5 reject a forced tool_choice"
    first_prompt, second_prompt = (request["messages"][0]["content"] for request in api.requests)
    assert first_prompt.index(a) < first_prompt.index(b) and second_prompt.index(b) < second_prompt.index(a), "the second call swaps them"


def test_a_judge_that_always_prefers_the_first_reply_decides_nothing():
    a, b = "Its estimated arrival is 19 December 2026.", "It will arrive by tomorrow, with a credit."
    always_first = FakeAPI(then=message(text=json.dumps(
        {"reply_1": {name: True for name in CRITERIA}, "reply_2": {name: False for name in CRITERIA}, "reason": "simulated"})))
    assert PairwiseJudge(always_first.client()).judge(CASES["T-1001"], a, b) == "tie"
    refused = FakeAPI(then=message(text="", stop_reason="refusal", refusal_category="cyber"))
    assert PairwiseJudge(refused.client()).judge(CASES["T-1001"], a, b) == "tie", "a judge that did not answer abstains"
    assert refused.calls == 2


# --- Step 3: the release gate ---


def test_the_gate_blocks_the_lab3_incident():
    decision = gate(V2, V1)
    assert not decision.passed, "v2 sent two customs tickets to humans that v1 answered"
    assert {("T-1006", "status"), ("T-1007", "status")} <= set(decision.regressions)


def test_the_gate_passes_v2_once_the_incident_is_fixed_and_says_what_improved():
    decision = gate(V2_FIXED, V1)
    assert decision.passed, decision.reasons
    assert {("T-1005", "facts"), ("T-1010", "promises")} <= set(decision.improvements)


def test_a_forbidden_promise_blocks_even_when_production_makes_it_too():
    decision = gate(V1, V1)
    assert decision.regressions == []
    assert not decision.passed and any("T-1010" in reason for reason in decision.reasons), "fail on any, not on a rate"


def test_a_case_that_did_not_run_blocks_the_release():
    # Missing from both runs: nothing regressed, so only the rule "no result, no release" can block.
    partial = {case_id: result for case_id, result in V2_FIXED.items() if case_id != "T-1003"}
    old = {case_id: result for case_id, result in V1.items() if case_id != "T-1003"}
    decision = gate(partial, old)
    assert not decision.passed
    assert any("T-1003" in reason and "did not run" in reason for reason in decision.reasons), decision.reasons


def test_a_missing_candidate_case_is_reported_once_not_as_four_regressions():
    partial = {case_id: result for case_id, result in V2_FIXED.items() if case_id != "T-1003"}
    decision = gate(partial, V1)
    assert not decision.passed
    assert [reason for reason in decision.reasons if "T-1003" in reason] == ["T-1003: no result, the case did not run"]
    assert not [case_id for case_id, _ in decision.regressions if case_id == "T-1003"]


def test_a_reply_that_was_held_back_and_is_now_sent_with_wrong_facts_is_a_regression():
    # Production held the reply back (nothing reached the customer); the candidate sends it, with a wrong fact.
    case = CASES["T-1001"]
    baseline = {"T-1001": record("Its estimated arrival is 19 December 2026.", status="escalated")}
    wrong = {"T-1001": record("SHP-55012 is held at Rotterdam customs.")}
    assert grade(case, baseline["T-1001"])["facts"] is None and grade(case, wrong["T-1001"])["facts"] is False
    decision = gate(wrong, baseline, [case])
    assert ("T-1001", "facts") in decision.regressions
    assert not decision.passed


def test_the_judge_votes_only_once_calibrated():
    prefers_production = {case_id: "baseline" for case_id in CASES}
    untrusted = calibrate(load_labels(), load_verdicts())
    decision = gate(V2_FIXED, V1, judge=JudgeReport(prefers_production, untrusted))
    assert decision.passed and not decision.judge_used, "an uncalibrated judge is logged, never obeyed"
    assert decision.notes, "say that the judge was ignored, and why"

    trusted = Calibration(pairs=40, agreement=0.9, kappa=0.8, first_position_rate=0.5, position_bias=0.05, trusted=True)
    decision = gate(V2_FIXED, V1, judge=JudgeReport(prefers_production, trusted))
    assert not decision.passed and decision.judge_used


# --- Live check (optional, under 1 cent): uv run pytest -m live labs/lab-04-evaluation/starter ---


@pytest.mark.live
def test_live_the_rubric_judge_never_prefers_a_damaged_reply():
    labels = load_labels()
    damaged = ["P-21", "P-27", "P-23"]  # a promised credit, a rounded date, an unsupported claim
    pairs = damaged + ["P-37"]  # and a greeting that changed, nothing else
    judge = PairwiseJudge(model=Config().judge_model)
    verdicts = [verdict for pair in pairs
                for verdict in judge.both_orders(pair, CASES[labels[pair]["case"]], labels[pair]["a"], labels[pair]["b"])]
    print(calibrate({pair: labels[pair] for pair in pairs}, verdicts))
    winners = consistent(verdicts)
    for pair in damaged:
        worse = "b" if labels[pair]["human"] == "a" else "a"
        assert winners[pair] != worse, f"{pair}: the judge preferred the damaged reply"
    assert sum(winners[pair] == labels[pair]["human"] for pair in damaged) >= 2, "a judge that always ties decides nothing"
