"""Lab 3 self-check: run `uv run pytest labs/lab-03-triage/starter`.

Every test is offline: a fake API plays the model, the real SDK client sends the requests. The tests read
TRIAGE_SCHEMA, Triager (request, triage, process), Triage, validate, route, accuracy and the data only.
"""

import json

import pytest
from fakes import FakeAPI, message

from larkspur.config import Config
from larkspur.data import customers, inbox
from larkspur.triage import CATEGORIES, TRIAGE_SCHEMA, URGENCIES, Triage, Triager, accuracy, route, validate

SONNET = "claude-sonnet-5-5"
EMAILS = {email["id"]: email for email in inbox()}
RUTH, KOFI, DANA = customers()["LC-2041"], customers()["LC-3107"], customers()["LC-5520"]


def answer(category="repair", urgency="this_week", bike_id=None, summary="A customer needs help.", **extra):
    """What the model returns under the schema: one JSON object, nothing around it."""
    return message(text=json.dumps({"category": category, "urgency": urgency, "bike_id": bike_id, "summary": summary, **extra}))


def make_triager(api: FakeAPI, **config) -> Triager:
    return Triager(client=api.client(), config=Config(**{"model": SONNET, **config}))


def run(triager: Triager, email: dict, method: str = "triage"):
    """Calls the triager; a crash on the model's text is a failed check, not an error of the test."""
    try:
        return getattr(triager, method)(email)
    except NotImplementedError:
        raise
    except Exception as exc:  # json.JSONDecodeError, TypeError... : the code trusted text it should have checked
        raise AssertionError(f"{method} crashed on the model's reply: {exc!r}") from exc


def parsed(category="repair", urgency="this_week", bike_id=None, summary="A customer needs help.") -> Triage:
    return Triage("parsed", category=category, urgency=urgency, bike_id=bike_id, summary=summary)


# --- Step 0: the inbox and the accounts (passes before you change anything) ---


def test_good_day_every_email_is_labelled_and_every_sender_is_known_or_none():
    assert len(EMAILS) == 30
    for email in EMAILS.values():
        assert email["label"]["category"] in CATEGORIES and email["label"]["urgency"] in URGENCIES
        assert email["account_id"] is None or email["account_id"] in customers()
    assert len(KOFI["bikes"]) == 4 and len(RUTH["bikes"]) == 1 and DANA["bikes"] == []


# --- Step 1: ask for the shape with output_config.format ---


def test_the_schema_fixes_every_field():
    assert TRIAGE_SCHEMA.get("type") == "object"
    assert TRIAGE_SCHEMA.get("additionalProperties") is False, "required on every object under structured outputs"
    assert sorted(TRIAGE_SCHEMA.get("required", [])) == ["bike_id", "category", "summary", "urgency"]
    properties = TRIAGE_SCHEMA.get("properties", {})
    assert set(properties) == {"category", "urgency", "bike_id", "summary"}
    assert properties["category"].get("enum") == CATEGORIES
    assert properties["urgency"].get("enum") == URGENCIES
    assert sorted(properties["bike_id"].get("type", [])) == ["null", "string"], "a bike id, or null"
    assert properties["summary"].get("type") == "string"


def test_the_request_asks_for_the_schema_and_does_not_prefill():
    api = FakeAPI(then=answer())
    run(make_triager(api, triage_max_tokens=700), EMAILS["IM-03"])
    request = api.requests[0]
    assert request.get("output_config", {}).get("format") == {"type": "json_schema", "schema": TRIAGE_SCHEMA}
    assert request["output_config"].get("effort") == "low", "keep the effort next to the format"
    assert [turn["role"] for turn in request["messages"]] == ["user"], "no assistant prefill: 400 on Claude 5.5 models"
    assert request["max_tokens"] == 700, "max_tokens comes from Config.triage_max_tokens"


def test_the_email_is_the_user_turn_and_the_instructions_are_system():
    api = FakeAPI(then=answer())
    run(make_triager(api), EMAILS["IM-03"])
    request = api.requests[0]
    assert EMAILS["IM-03"]["body"] in request["messages"][0]["content"]
    assert EMAILS["IM-03"]["body"] not in request["system"], "the customer's text never goes in system"


def test_a_structured_reply_becomes_a_triage():
    api = FakeAPI(then=answer("repair", "today", "CB-3107-4", "Front brake failed on CB-3107-4."))
    result = run(make_triager(api), EMAILS["IM-03"])
    assert (result.status, result.category, result.urgency, result.bike_id) == ("parsed", "repair", "today", "CB-3107-4")
    assert result.summary == "Front brake failed on CB-3107-4."
    assert result.request_id == "req_fake_1"


@pytest.mark.parametrize("category, urgency", [("Repair", "Today"), (" REPAIR ", "today"), ("repair", "TODAY")])
def test_enum_values_are_compared_without_case(category, urgency):
    """The docs: structured outputs do not guarantee the capitalisation of enum values."""
    result = run(make_triager(FakeAPI(then=answer(category, urgency))), EMAILS["IM-03"])
    assert (result.status, result.category, result.urgency) == ("parsed", "repair", "today")


# --- Step 2: do not parse what did not finish ---


@pytest.mark.parametrize("text", ['{"category": "repair", "urgency": "today", "bike_id": null, "summary": "x"}',
                                  "I can't help with sorting this message."])
def test_a_refusal_is_never_parsed(text):
    api = FakeAPI(then=message(text=text, stop_reason="refusal"))
    result = run(make_triager(api), EMAILS["IM-03"])
    assert (result.status, result.reason) == ("unparsed", "refusal"), "even valid JSON is not trusted after a refusal"
    assert api.calls == 1, "a refusal is not retried"


@pytest.mark.parametrize("text", ['{"category": "repair", "urgency": "tod', '{"category": "repair"}'])
def test_a_cut_reply_is_never_parsed(text):
    result = run(make_triager(FakeAPI(then=message(text=text, stop_reason="max_tokens"))), EMAILS["IM-03"])
    assert (result.status, result.reason) == ("unparsed", "max_tokens")


@pytest.mark.parametrize("text", ["Sure! Here is the JSON you asked for.", '```json\n{"category": "repair"}\n```',
                                  "[]", "null", '{"category": "maintenance", "urgency": "today", "bike_id": null, "summary": "x"}',
                                  '{"category": "repair", "urgency": "soon", "bike_id": null, "summary": "x"}',
                                  '{"category": null, "urgency": "today", "bike_id": null, "summary": "x"}'])
def test_text_that_is_not_the_schema_is_unparsed_not_a_crash(text):
    result = run(make_triager(FakeAPI(then=message(text=text))), EMAILS["IM-03"])
    assert (result.status, result.reason) == ("unparsed", "invalid_output")


def test_an_unparsed_email_goes_to_a_person_after_one_call():
    api = FakeAPI(then=message(text="I can't help with that.", stop_reason="refusal"))
    routed = run(make_triager(api), EMAILS["IM-03"], "process")
    assert (routed.email_id, routed.queue, routed.problems) == ("IM-03", "human", [])
    assert api.calls == 1


# --- Step 3: check the meaning ---


def test_a_bike_on_another_account_is_unknown():
    """IM-07: Ruth writes about Kofi's CB-3107-2. Valid JSON, valid shape, wrong customer."""
    assert validate(parsed(bike_id="CB-3107-2"), RUTH) == ["unknown_bike"]


@pytest.mark.parametrize("bike_id", ["CB-3107-2", "cb-3107-2", " CB-3107-2 ", "CB-3107-2\u00a0"])
def test_an_owned_bike_is_accepted_in_any_case_and_with_outer_spaces(bike_id):
    assert validate(parsed(bike_id=bike_id), KOFI) == []


@pytest.mark.parametrize("bike_id, owner", [
    ("CB-3107-2 ", "LC-2041"), ("cb-3107-2", "LC-2041"),  # Kofi's bike, spelled loosely, on Ruth's account
    ("CB\u20113107\u20112", "LC-3107"),  # non-breaking hyphens
    ("CB-3107-2, CB-3107-3", "LC-3107"), ("CB 3107 2", "LC-3107"), ("C B-3107-2", "LC-3107"), ("ＣＢ-3107-2", "LC-3107"),  # full-width letters
    ("CB-3107-2\u200b", "LC-3107"), ("CB-3107-9", "LC-3107"),  # zero-width space; a bike Kofi does not have
])
def test_anything_else_is_an_unknown_bike(bike_id, owner):
    customer = customers()[owner]
    assert validate(parsed(bike_id=bike_id), customer) == ["unknown_bike"], f"{bike_id!r} is not a bike of {customer['name']}"


@pytest.mark.parametrize("bike_id", [None, "", "   "])
def test_a_repair_needs_a_bike_when_the_customer_has_several(bike_id):
    assert validate(parsed("repair", bike_id=bike_id), KOFI) == ["bike_required"]
    assert validate(parsed("repair", bike_id=bike_id), RUTH) == [], "one bike: no doubt which"
    assert validate(parsed("rental", bike_id=bike_id), KOFI) == [], "a rental is not about the customer's bike"


@pytest.mark.parametrize("summary", ["", "   ", None])
def test_a_summary_is_required(summary):
    assert validate(parsed(bike_id="EB-2041-1", summary=summary), RUTH) == ["empty_summary"]


def test_an_unknown_sender_is_a_problem_and_problems_come_in_order():
    assert validate(parsed("other"), None) == ["unknown_customer"]
    assert validate(parsed("repair", bike_id="CB-3107-2", summary=" "), None) == ["unknown_customer", "unknown_bike", "empty_summary"]
    assert validate(parsed("repair", summary=""), KOFI) == ["bike_required", "empty_summary"]


# --- Step 4: route in code ---


@pytest.mark.parametrize("category, urgency, queue", [
    ("repair", "today", "workshop_today"), ("repair", "this_week", "workshop"), ("repair", "whenever", "workshop"),
    ("rental", "today", "rentals"), ("rental", "whenever", "rentals"),
    ("billing", "today", "front_desk"), ("complaint", "today", "front_desk"), ("complaint", "whenever", "front_desk"),
    ("other", "this_week", "front_desk"),
])
def test_the_route_table(category, urgency, queue):
    assert route(parsed(category, urgency), []) == queue


@pytest.mark.parametrize("problems", [["unknown_bike"], ["bike_required"], ["empty_summary"], ["unknown_customer"]])
def test_any_problem_goes_to_a_person(problems):
    assert route(parsed("repair", "today"), problems) == "human"
    assert route(parsed("billing", "whenever"), problems) == "human"


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "invalid_output", "stop_reason:pause_turn"])
def test_an_unparsed_triage_goes_to_a_person(reason):
    assert route(Triage("unparsed", reason, category="repair", urgency="today", summary="x"), []) == "human"


def test_ruths_email_about_kofis_bike_reaches_a_person_with_one_call():
    api = FakeAPI(then=answer("repair", "this_week", "CB-3107-2", "Soft back brake on CB-3107-2."))
    routed = run(make_triager(api), EMAILS["IM-07"], "process")
    assert (routed.queue, routed.problems) == ("human", ["unknown_bike"])
    assert api.calls == 1, "one model call per e-mail: the rest is code"


def test_kofis_brake_failure_reaches_the_workshop_today():
    api = FakeAPI(then=answer("repair", "today", "CB-3107-4", "Front brake failed on CB-3107-4."))
    assert run(make_triager(api), EMAILS["IM-03"], "process").queue == "workshop_today"


# --- Step 5: measure ---


def test_accuracy_per_category_and_urgency():
    labels = {
        "A": {"category": "repair", "urgency": "today"},
        "B": {"category": "repair", "urgency": "whenever"},
        "C": {"category": "billing", "urgency": "whenever"},
        "D": {"category": "complaint", "urgency": "this_week"},
        "E": {"category": "other", "urgency": "whenever"},
    }
    results = {
        "A": parsed("repair", "today"),
        "B": parsed("repair", "this_week"),  # right category, wrong urgency
        "C": parsed("complaint", "whenever"),  # wrong category, right urgency
        "D": Triage("unparsed", "refusal", category="complaint", urgency="this_week"),  # unparsed: wrong on both
        # E: missing, wrong on both
        "Z": parsed("other", "whenever"),  # not labelled: not counted
    }
    report = accuracy(results, labels)
    assert report.overall == (2, 5)
    assert report.by_category == {"repair": (2, 2), "billing": (0, 1), "complaint": (0, 1), "other": (0, 1)}
    assert report.urgency == (2, 5)


def test_accuracy_of_nothing_is_zero_of_zero():
    report = accuracy({}, {})
    assert (report.overall, report.by_category, report.urgency) == ((0, 0), {}, (0, 0))


# --- Live check (optional, about 1 cent): uv run pytest -m live labs/lab-03-triage/starter ---


@pytest.mark.live
def test_live_three_emails_with_structured_outputs():
    triager = Triager()
    cost = 0.0
    for email_id in ["IM-03", "IM-10", "IM-17"]:  # a repair, a rental, a billing question
        result = triager.triage(EMAILS[email_id])
        cost += result.cost_usd
        assert result.status == "parsed", (email_id, result)
        assert result.category == EMAILS[email_id]["label"]["category"], (email_id, result)
    assert cost < 0.05, cost
