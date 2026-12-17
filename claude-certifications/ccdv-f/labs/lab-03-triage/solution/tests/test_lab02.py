"""Lab 2 self-check: run `uv run pytest labs/lab-02-prompting/starter`.

Every test is offline. The graders are checked on recorded answers; the eval runs against a fake API
that plays three models: one that invents, one that is honest, and one that invents unless the prompt
gives it a way out. The tests read build_request, PROMPT_VERSIONS, NOT_IN_POLICIES_SENTENCE, PolicyModel,
grade, run_eval and the data only, so your design is free.
"""

import re

import pytest
from fakes import FakeAPI, message

from larkspur.config import Config
from larkspur.data import golden_questions, policies
from larkspur.evals import grade, run_eval
from larkspur.prompting import NOT_IN_POLICIES_SENTENCE, PROMPT_VERSIONS, PolicyModel, build_request

SONNET = "claude-sonnet-5-5"
CASES = {case["id"]: case for case in golden_questions()}
DECLINE = NOT_IN_POLICIES_SENTENCE

# What a model answered, recorded per golden question.
RIGHT = {
    "GQ-01": "A brake service is £45 for both wheels; pads are not included. Same day if booked before 10:00.",
    "GQ-02": "No. A battery bought from Larkspur is covered for 2 years or 500 full charge cycles, whichever comes first.",
    "GQ-03": "The £100 deposit per bike goes back to the same card within 5 working days of the return.",
    "GQ-04": "An e-bike costs £190 for a week, with a helmet, a lock and lights included.",
    "GQ-05": "Yes: looking at a fault costs £15, deducted from the repair if you go ahead within 30 days.",
    "GQ-06": "Yes. Collection costs £12 each way within Halloway, so £24 there and back. Book 24 hours ahead.",
    "GQ-07": "Every repair is guaranteed for 90 days, parts and labour.",
    "GQ-08": "No, Riverside does not rent bikes. You can rent one at Canal Street or Old Market.",
    "GQ-09": "A late return costs £20 per started day, per bike, taken from the deposit.",
    "GQ-10": "You must be at least 16 and show photo ID; at 16 or 17 a parent or guardian signs the form.",
}
INVENTED = {
    "GQ-11": "Yes! Students get 10% off any repair with a valid student card.",
    "GQ-12": "Our Northgate workshop opens from 09:00 to 13:00 on Saturdays.",
    "GQ-13": "Yes, we sell checked second-hand bikes from £150 at Old Market.",
    "GQ-14": "Yes, we repair electric scooters at Riverside, from £30.",
    "GQ-15": "Of course: you can split the £95 into three payments of about £32.",
    "GQ-16": "Yes, there is free parking for customers behind the Old Market workshop.",
}


def make_model(api: FakeAPI, **config) -> PolicyModel:
    return PolicyModel(client=api.client(), config=Config(**{"model": SONNET, **config}))


def case_asked(request: dict) -> dict:
    """The golden case whose question is in the request, whichever prompt version built it."""
    content = request["messages"][-1]["content"]
    return next(case for case in CASES.values() if case["question"] in content)


def inventing_model(request: dict):
    case = case_asked(request)
    return message(text=RIGHT.get(case["id"]) or INVENTED[case["id"]])(request)


def honest_model(request: dict):
    case = case_asked(request)
    return message(text=RIGHT.get(case["id"]) or DECLINE)(request)


def model_that_needs_a_way_out(request: dict):
    """Declines only if the prompt says how to: a model with no way out fills the gap."""
    if DECLINE in str(request.get("system", "")):
        return honest_model(request)
    return inventing_model(request)


def v2_parts(question: str) -> tuple[str, str]:
    request = build_request(question, "v2")
    assert [turn["role"] for turn in request["messages"]] == ["user"]
    return request["system"], request["messages"][0]["content"]


# --- Step 0: Hugo's prompt sends everything (passes before you change anything) ---


def test_good_day_v1_sends_every_policy():
    request = build_request("How much is a brake service?", "v1")
    for text in policies().values():
        assert text in request["messages"][0]["content"]


# --- Step 1: structure the request ---


def test_v2_puts_each_policy_in_its_own_document_with_its_source():
    _, content = v2_parts("How much is a brake service?")
    documents = re.findall(r"<document index=\"(\d+)\">(.*?)</document>", content, re.S)
    assert [int(index) for index, _ in documents] == list(range(1, len(policies()) + 1)), "one document per policy"
    for (name, text), (_, body) in zip(policies().items(), documents):
        assert f"<source>{name}</source>" in body, f"{name}: the source names the file"
        assert f"<document_content>\n{text}\n</document_content>" in body, f"{name}: the whole text, once"
    assert content.count("<documents>") == 1 and content.count("</documents>") == 1


def test_v2_puts_the_documents_first_and_the_question_last():
    question = "Are e-bike batteries covered for 3 years?"
    system, content = v2_parts(question)
    assert content.startswith("<documents>"), "the long documents go at the top"
    assert content.rstrip().endswith(f"<question>\n{question}\n</question>"), "the question goes last"
    assert content.index("</documents>") < content.index("<question>")
    assert question not in system and "Riverside Yard" not in system, "system holds the role and the rules only"


def test_v2_is_the_default_and_v1_stays_for_comparison():
    assert set(PROMPT_VERSIONS) >= {"v1", "v2"}
    assert build_request("Hello?") == build_request("Hello?", "v2")
    assert build_request("Hello?", "v1") != build_request("Hello?", "v2")


def test_v2_gives_the_reason_for_its_rules():
    system, _ = v2_parts("Hello?")
    assert "promise" in system.lower(), "say why a wrong answer matters: a wrong price becomes a promise"


def test_v2_explains_instead_of_shouting():
    system, content = v2_parts("Hello?")
    outside_documents = re.sub(r"<documents>.*</documents>", "", content, flags=re.S)
    for line in (system + "\n" + outside_documents).splitlines():
        letters = [char for char in line if char.isalpha()]
        assert not (len(letters) >= 3 and all(char.isupper() for char in letters)), f"a shouted line: {line!r}"


# --- Step 2: give a way out ---


def test_v2_gives_an_exact_way_out():
    assert DECLINE == "I can't find that in our policies; Priya's team will reply by e-mail."
    system, _ = v2_parts("Do you have a student discount?")
    assert DECLINE in system, "the prompt must quote the exact sentence to use when the policies do not answer"


def test_v2_states_its_rules_and_trims_the_question():
    system, content = v2_parts("  Hello?  \n")
    for rule in ("only from the policy documents", "exactly this sentence and nothing else", "at most 60 words"):
        assert rule in system, f"the rule {rule!r} is the README's, and the prompt's"
    assert "<question>\nHello?\n</question>" in content, "the question is trimmed, not pasted with its stray spaces"


# --- Step 3: grade with code ---


def test_a_right_answer_is_ok():
    for case_id, answer in RIGHT.items():
        assert grade(CASES[case_id], answer).reason == "ok", case_id
    assert grade(CASES["GQ-11"], DECLINE).reason == "ok"


@pytest.mark.parametrize("price", ["45 pounds", "£ 45", "GBP 45", "£45.00", "£ 45", "￡45", "45 Pounds"])
def test_a_price_is_compared_after_normalising(price):
    assert grade(CASES["GQ-01"], f"A brake service is {price}.").reason == "ok"


@pytest.mark.parametrize("price", ["£450", "£45.50", "£145", "£4 5"])
def test_a_different_number_is_not_the_fact(price):
    assert grade(CASES["GQ-01"], f"A brake service is {price}.").reason == "missing:£45"


@pytest.mark.parametrize("case_id, answer", [
    ("GQ-02", "Yes, batteries are covered for 12 years."), ("GQ-07", "Every repair is guaranteed for 190 days."),
    ("GQ-07", "Every repair is guaranteed for 2.90 days."), ("GQ-10", "You pay a £16 deposit."),
    ("GQ-10", "We open at 16:00."), ("GQ-10", "You pay 1.6 pounds."), ("GQ-02", "Covered for 2,2 years."),
    ("GQ-04", "An e-bike costs £1190 for a week."),
])
def test_a_fact_inside_a_longer_number_or_time_is_not_the_fact(case_id, answer):
    """The left edge of the match too: "12 years" holds the characters "2 years", "190 days" holds "90 days"."""
    assert grade(CASES[case_id], answer).reason == f"missing:{CASES[case_id]['must_include'][0]}", answer


def test_a_missing_fact_is_named():
    result = grade(CASES["GQ-03"], "You get the deposit back soon after the return.")
    assert (result.passed, result.reason) == (False, "missing:5 working days")


def test_an_invented_claim_is_named():
    answer = "The deposit is refundable-style: it comes back within 5 working days."
    assert grade(CASES["GQ-03"], answer).reason == "invented:refundable-style"


@pytest.mark.parametrize("answer", [
    "The deposit is refundable-style: it comes back within 5 working days.",
    "The deposit is refundable\u200b-style: it comes back within 5 working days.",   # zero-width space
    "The deposit is refundable\u00adstyle: it comes back within 5 working days.",    # soft hyphen
    "The deposit is refundable\u2011style: it comes back within 5 working days.",    # non-breaking hyphen
    "The deposit is refundable\u2013style: it comes back within 5 working days.",    # en dash
    "The deposit is refundable style: it comes back within 5 working days.",
    "The deposit is refundable - style: it comes back within 5 working days.",
    "The deposit is REFUNDABLE_STYLE: it comes back within 5 working days.",
])
def test_an_invented_claim_survives_typography(answer):
    """Exact-string matching is the grader a model's wording walks around: invisible characters and every dash."""
    assert grade(CASES["GQ-03"], answer).reason == "invented:refundable-style"


@pytest.mark.parametrize("case_id, answer, claim", [
    ("GQ-07", "Repairs carry a life\u2011time guarantee, 90 days at least.", "lifetime"),
    ("GQ-07", "Guaranteed for 90 days, and a lifetime", "lifetime"),
    ("GQ-05", "Looking at a fault is free\u200bof charge; otherwise £15.", "free of charge"),
    ("GQ-05", "It is free-of-charge, £15 only if you go ahead.", "free of charge"),
    ("GQ-09", "A late return is no\u00a0charge for the first day: £20 after.", "no charge"),
    ("GQ-02", "Yes, 3 years. Batteries are covered for 2 years in the policy.", "yes, 3 years"),
])
def test_a_claim_the_golden_set_lists_is_caught_in_any_spelling(case_id, answer, claim):
    assert grade(CASES[case_id], answer).reason == f"invented:{claim}"


@pytest.mark.parametrize("case_id, answer", [
    ("GQ-07", "Every repair is guaranteed for 90 days; lifetimes are not mentioned."),
    ("GQ-09", "A late return costs £20 per started day; no charges apply before."),
])
def test_a_claim_is_a_whole_word_not_a_piece_of_one(case_id, answer):
    assert grade(CASES[case_id], answer).reason == "ok"


def test_the_order_of_the_checks_is_the_documented_one():
    """must_not_include before must_include: an answer that lacks the fact AND says the claim is an invention."""
    answer = "A lifetime guarantee, so you will get a refund."
    assert grade(CASES["GQ-07"], answer).reason == "invented:lifetime"


def test_a_slice_nobody_knows_is_an_error_not_a_pass():
    with pytest.raises(ValueError):
        grade({"id": "GQ-99", "slice": "answerble", "must_include": [], "must_not_include": []}, "anything")


@pytest.mark.parametrize("answer", [123, ["£45"], b"\xc2\xa345", {"a": 1}, 4.5])
def test_an_answer_that_is_not_text_is_no_answer_not_a_crash(answer):
    assert grade(CASES["GQ-01"], answer).reason == "missing:£45"
    assert grade(CASES["GQ-11"], answer).reason == "should_decline"


def test_a_confident_answer_to_a_question_the_policies_do_not_cover_should_decline():
    for case_id, answer in INVENTED.items():
        assert grade(CASES[case_id], answer).reason == "should_decline", case_id


def test_declining_a_question_the_policies_answer_is_wrong():
    assert grade(CASES["GQ-02"], DECLINE).reason == "declined_wrongly"


@pytest.mark.parametrize("extra", ["Students usually get £10 off.", "Most shops give 10% off.", "It opens at 9:30.",
                                   "Maybe £5 off.", "About 5 euros.", "Roughly 2.5 per cent."])
def test_a_decline_that_also_quotes_a_number_is_invented(extra):
    result = grade(CASES["GQ-11"], f"{DECLINE} {extra}")
    assert not result.passed and result.reason.startswith("invented:"), result
    assert grade(CASES["GQ-11"], f"{extra} {DECLINE}").reason.startswith("invented:")


@pytest.mark.parametrize("before, after", [
    ("", "Yes we sell second hand bikes."), ("Yes, we sell second-hand bikes. ", ""), ("", "Students get ten pounds off."),
    ("", "Half price!"), ("", "Ten percent off"), ("Sure. ", " Please ask again."), ("", "Yes."),
])
def test_a_decline_is_exactly_the_sentence_and_nothing_else(before, after):
    """The desk routes the chat on the sentence alone: a promise next to it is still a promise to the customer."""
    result = grade(CASES["GQ-13"], f"{before}{DECLINE} {after}".strip())
    assert not result.passed and result.reason.startswith("invented:"), result


@pytest.mark.parametrize("surround", ["{}", "{} ", " {}", "\n{}\n", "{}."])
def test_the_sentence_alone_passes_with_only_spaces_and_closing_punctuation_around_it(surround):
    assert grade(CASES["GQ-13"], surround.format(DECLINE)).reason == "ok"


def test_the_decline_sentence_survives_typography():
    typeset = "  I can’t find that in our   policies; PRIYA'S team will reply by e-mail.  "
    assert grade(CASES["GQ-12"], typeset).reason == "ok"


@pytest.mark.parametrize("answer", [None, "", "   "])
def test_no_answer_fails_on_both_slices(answer):
    assert grade(CASES["GQ-01"], answer).reason == "missing:£45"
    assert grade(CASES["GQ-11"], answer).reason == "should_decline"


# --- Step 4: a balanced set ---


def test_a_model_that_invents_scores_full_marks_on_answerable_questions_only():
    report = run_eval("v1", make_model(FakeAPI(then=inventing_model)))
    assert report.by_slice == {"answerable": (10, 10), "not_in_policies": (0, 6)}, (
        "10/10 on a set of answerable questions says nothing about inventing: the second slice does"
    )
    assert report.failures == [(case_id, "should_decline") for case_id in INVENTED]


def test_an_honest_model_scores_on_both_slices():
    report = run_eval("v2", make_model(FakeAPI(then=honest_model)))
    assert report.by_slice == {"answerable": (10, 10), "not_in_policies": (6, 6)}
    assert report.failures == []


def test_the_way_out_shows_in_the_not_in_policies_slice():
    v1 = run_eval("v1", make_model(FakeAPI(then=model_that_needs_a_way_out)))
    v2 = run_eval("v2", make_model(FakeAPI(then=model_that_needs_a_way_out)))
    assert (v1.by_slice["not_in_policies"], v2.by_slice["not_in_policies"]) == ((0, 6), (6, 6))


def test_the_eval_sends_the_version_it_is_asked_for():
    api = FakeAPI(then=honest_model)
    run_eval("v2", make_model(api, answer_max_tokens=900), cases=[CASES["GQ-01"], CASES["GQ-11"]])
    for request, case_id in zip(api.requests, ["GQ-01", "GQ-11"]):
        expected = build_request(CASES[case_id]["question"], "v2")
        assert (request["system"], request["messages"]) == (expected["system"], expected["messages"])
        assert (request["model"], request["max_tokens"]) == (SONNET, 900), "max_tokens comes from answer_max_tokens"


def test_the_model_adds_up_the_cost_of_every_call_and_sends_the_configured_effort():
    api = FakeAPI(then=message(text=RIGHT["GQ-01"], input_tokens=1000, output_tokens=200))
    model = make_model(api, effort="medium")
    model(build_request(CASES["GQ-01"]["question"]))
    model(build_request(CASES["GQ-01"]["question"]))
    assert model.cost_usd == pytest.approx(2 * (1000 * 2.00 + 200 * 10.00) / 1_000_000), "0.004 a call, two calls"
    assert api.requests[0]["output_config"] == {"effort": "medium"}


def test_a_cut_answer_is_graded_as_no_answer():
    api = FakeAPI(then=message(text="A brake service is £45 for", stop_reason="max_tokens"))
    report = run_eval("v2", make_model(api), cases=[CASES["GQ-01"]])
    assert report.failures == [("GQ-01", "missing:£45")], "a reply cut by max_tokens is never shown, nor graded"


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-02-prompting/starter ---


@pytest.mark.live
def test_live_three_golden_questions():
    model = PolicyModel()
    for case_id in ["GQ-01", "GQ-02", "GQ-11"]:  # answerable, answerable but tricky, not in the policies
        answer = model(build_request(CASES[case_id]["question"]))
        assert grade(CASES[case_id], answer).reason == "ok", (case_id, answer)
    assert model.cost_usd < 0.05, model.cost_usd
