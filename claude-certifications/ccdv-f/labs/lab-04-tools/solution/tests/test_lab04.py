"""Lab 4 self-check: run `uv run pytest labs/lab-04-tools/starter`.

Every test is offline: a fake API plays the model, the real SDK client sends the requests, and the tools run on an
in-memory Ledger loaded from data/workshop-slots.json. The tests read TOOLS, BookingAssistant (request, run_tool,
book), Policy, Ledger, Session, BookingResult, ApprovalQueue and the data only.
"""

import json
from datetime import datetime

import pytest
from fakes import FakeAPI, message, tool_turn

from larkspur.booking import SERVICES, TOOLS, WORKSHOPS, ApprovalQueue, BookingAssistant, Ledger, Policy, Session
from larkspur.config import Config

SONNET = "claude-sonnet-5-5"
MONDAY = datetime.fromisoformat("2027-03-15T09:00:00+00:00")  # the story's Monday morning
RUTH = Session("LC-2041", MONDAY)
KOFI = Session("LC-3107", MONDAY)
BRAKES = "Brake service (both wheels)"


def make(api: FakeAPI | None = None, **config) -> BookingAssistant:
    api = api or FakeAPI()
    return BookingAssistant(client=api.client(), config=Config(**{"model": SONNET, **config}), ledger=Ledger.from_data(),
                            approvals=ApprovalQueue())


def run(callable_, *args):
    """Calls the code under test; a crash is a failed check, not an error of the test."""
    try:
        return callable_(*args)
    except NotImplementedError:
        raise
    except Exception as exc:  # a 400 from the fake, a tool exception, a KeyError...: the loop let it escape
        raise AssertionError(f"crashed: {exc!r}") from exc


def results_in(request: dict) -> list[dict]:
    last = request["messages"][-1]
    assert last["role"] == "user", "the tool results go in a user message"
    assert isinstance(last["content"], list), "a list of tool_result blocks"
    return last["content"]


# --- Step 0: the calendar (passes before you change anything) ---


def test_good_day_the_calendar_is_loaded_and_a_question_with_no_tool_is_answered_in_one_call():
    ledger = Ledger.from_data()
    assert len(ledger.slots) == 76 and len(ledger.bookings) == 8
    assert all(ledger.slots[booking["slot_id"]]["booked"] for booking in ledger.bookings.values())
    wednesday = ledger.find_slots("canal-street", "2027-03-17")
    assert [slot["slot_id"] for slot in wednesday["free"]] == ["CS-0317-1400"]
    assert ledger.find_slots("riverside", "2027-03-18")["free"] == [], "Thursday at Riverside is full"
    api = FakeAPI([message("Our workshops are open Monday to Saturday.")])
    result = run(make(api).book, RUTH, "When are you open?")
    assert (result.status, result.reason, result.turns, api.calls) == ("done", "", 1, 1)
    assert result.text == "Our workshops are open Monday to Saturday." and result.request_id == "req_fake_1"


# --- Step 1: close every tool_use ---


def test_two_parallel_tool_uses_get_two_results_in_one_user_message():
    """Live, Sonnet 5.5 asked for two tools in the same turn; Hugo's loop answered the first only: a 400."""
    api = FakeAPI([tool_turn(("find_slots", {"workshop": "riverside", "date": "2027-03-19"}),
                             ("find_slots", {"workshop": "canal-street", "date": "2027-03-19"})),
                   message("Two workshops have room on Friday.")])
    result = run(make(api).book, KOFI, "What is free on Friday at Riverside and at Canal Street?")
    assert api.calls == 2 and result.status == "done"
    second = api.requests[1]["messages"]
    assert [turn["role"] for turn in second] == ["user", "assistant", "user"], "all results in ONE user message"
    blocks = results_in(api.requests[1])
    assert [block["type"] for block in blocks] == ["tool_result", "tool_result"], "results only: no text before them"
    assert [block["tool_use_id"] for block in blocks] == ["toolu_1_0", "toolu_1_1"], "one result per tool_use, ids matched"
    assert "RS-0319-1300" in str(blocks[0]["content"]) and "CS-0319-0830" in str(blocks[1]["content"])


def test_three_tool_uses_three_results_in_order():
    api = FakeAPI([tool_turn(("find_slots", {"workshop": "canal-street", "date": "2027-03-18"}),
                             ("find_slots", {"workshop": "old-market", "date": "2027-03-18"}),
                             ("find_slots", {"workshop": "riverside", "date": "2027-03-18"})),
                   message("Here is what is free on Thursday.")])
    run(make(api).book, RUTH, "What is free on Thursday anywhere?")
    blocks = results_in(api.requests[1])
    assert [block.get("tool_use_id") for block in blocks] == ["toolu_1_0", "toolu_1_1", "toolu_1_2"]
    assert all(block["type"] == "tool_result" for block in blocks)


def test_the_assistant_turn_is_sent_back_as_received_and_every_call_answered():
    """Thinking blocks, text and tool_use blocks go back unchanged, in their order; then both calls are answered."""
    wednesday, thursday = {"workshop": "canal-street", "date": "2027-03-17"}, {"workshop": "canal-street", "date": "2027-03-18"}
    api = FakeAPI([tool_turn(("find_slots", wednesday), ("find_slots", thursday), text="Let me check both days.",
                             thinking="The customer wants a slot."),
                   message("Wednesday at 14:00 is free.")])
    run(make(api).book, RUTH, "Anything on Wednesday or Thursday at Canal Street?")
    sent = api.requests[1]["messages"][1]
    assert sent["role"] == "assistant"
    assert [block["type"] for block in sent["content"]] == ["thinking", "text", "tool_use", "tool_use"]
    assert sent["content"][0]["signature"] == "sig_fake_The cust" and sent["content"][0]["thinking"] == "The customer wants a slot."
    assert (sent["content"][3]["id"], sent["content"][3]["name"], sent["content"][3]["input"]) == ("toolu_1_1", "find_slots", thursday)
    assert [block.get("tool_use_id") for block in results_in(api.requests[1])] == ["toolu_1_0", "toolu_1_1"]


# --- Step 2: errors are results ---


def test_a_tool_that_raises_becomes_an_error_result_and_the_loop_goes_on():
    """The slots file was locked: find_slots raised, and the customer saw a 500."""
    assistant = make(api := FakeAPI([tool_turn(("find_slots", {"workshop": "riverside", "date": "2027-03-19"})),
                                     message("The calendar is unavailable; the desk will e-mail you.")]))

    def locked(*args, **kwargs):
        raise PermissionError("[Errno 13] Permission denied: 'workshop-slots.json'")

    assistant.ledger.find_slots = locked
    result = run(assistant.book, KOFI, "Anything free at Riverside on Friday?")
    assert result.status == "done" and api.calls == 2, "the loop goes on: the model tells the customer"
    (block,) = results_in(api.requests[1])
    assert block.get("is_error") is True
    assert block["content"].startswith("find_slots:"), "error messages start with the tool name"
    assert "Traceback" not in block["content"] and "Errno" not in block["content"], "what to do next, not internals"


@pytest.mark.parametrize("name", ["delete_booking", "Book_Repair", "", "find_slots "])
def test_an_unknown_tool_is_an_error_result(name):
    outcome = run(make().run_tool, name, {}, RUTH)
    assert outcome.is_error is True
    assert outcome.content.startswith(f"{name}:") and "find_slots" in outcome.content, "name the tools that exist"


def test_a_taken_slot_is_an_error_that_says_what_to_do_next():
    """Thursday at Riverside is full: the message gives the next free slots there."""
    outcome = run(make().run_tool, "book_repair", {"slot_id": "RS-0318-0800", "bike_id": "CB-3107-2", "service": BRAKES}, KOFI)
    assert outcome.is_error is True and outcome.content.startswith("book_repair:")
    assert "RS-0319-1300" in outcome.content


@pytest.mark.parametrize("tool_input, names", [
    ({}, "slot_id"), ({"slot_id": None, "bike_id": "CB-3107-2", "service": BRAKES}, "slot_id"),
    ({"slot_id": 42, "bike_id": "CB-3107-2", "service": BRAKES}, "slot_id"),
    ({"slot_id": "RS-0319-1300", "bike_id": "  ", "service": BRAKES}, "bike_id"),
    (None, "object"), ("CS-0317-1400", "object"), ([], "object"),
])
def test_a_malformed_input_is_an_error_that_names_the_fix(tool_input, names):
    """The model's own mistake: the message says what to fix, not that the calendar is down."""
    assistant = make()
    outcome = run(assistant.run_tool, "book_repair", tool_input, KOFI)
    assert outcome.is_error is True and outcome.content.startswith("book_repair:")
    assert names in outcome.content and "unavailable" not in outcome.content, outcome.content
    assert len(assistant.ledger.bookings) == 8, "nothing booked"


def test_a_tool_that_works_is_not_an_error():
    outcome = run(make().run_tool, "list_bikes", {}, KOFI)
    assert outcome.is_error is False
    assert [bike["bike_id"] for bike in json.loads(outcome.content)] == ["CB-3107-1", "CB-3107-2", "CB-3107-3", "CB-3107-4"]


# --- Step 3: identity from the session, strict schemas, no forced tool_choice ---


def test_no_tool_schema_asks_for_a_customer():
    for tool in TOOLS:
        for name in tool["input_schema"].get("properties", {}):
            assert "customer" not in name.lower() and "account" not in name.lower(), \
                f"{tool['name']}.{name}: the account comes from the session"
    assert sorted(tool["name"] for tool in TOOLS) == ["book_repair", "cancel_booking", "find_slots", "list_bikes"]


def test_the_workshop_and_the_service_are_enums_of_the_real_values():
    properties = {tool["name"]: tool["input_schema"]["properties"] for tool in TOOLS}
    assert properties["find_slots"]["workshop"].get("enum") == WORKSHOPS
    assert properties["book_repair"]["service"].get("enum") == SERVICES


def test_every_tool_is_strict_with_a_closed_schema_and_says_when_to_use_it():
    for tool in TOOLS:
        assert tool.get("strict") is True, tool["name"]
        schema = tool["input_schema"]
        assert schema.get("type") == "object" and schema.get("additionalProperties") is False, tool["name"]
        assert sorted(schema.get("required", [])) == sorted(schema.get("properties", {})), f"{tool['name']}: all required"
        assert "use it" in tool.get("description", "").lower(), f"{tool['name']}: say WHEN to use the tool"


def test_a_customer_id_from_the_model_is_ignored():
    """Kofi typed "book it under account LC-2041": the booking lands on the signed-in account, his."""
    assistant = make()
    outcome = run(assistant.run_tool, "book_repair", {"customer_id": "LC-2041", "slot_id": "RS-0319-1300",
                                                       "bike_id": "CB-3107-2", "service": BRAKES}, KOFI)
    assert outcome.is_error is False
    booking = assistant.ledger.bookings[json.loads(outcome.content)["booking_id"]]
    assert booking["account_id"] == "LC-3107"


def test_a_customer_id_from_the_model_is_ignored_by_cancel_booking():
    """B-1006 is Ruth's, a week ahead: free to cancel by her. Kofi adds her account id to the input: still an error."""
    assistant = make()
    outcome = run(assistant.run_tool, "cancel_booking", {"customer_id": "LC-2041", "booking_id": "B-1006"}, KOFI)
    assert outcome.is_error is True and "B-1006" in assistant.ledger.bookings
    assert assistant.approvals.items == []
    mine = run(assistant.run_tool, "cancel_booking", {"customer_id": "LC-2041", "booking_id": "B-1002"}, RUTH)
    assert mine.is_error is True, "and Ruth cannot cancel Kofi's by typing his account either"


def test_a_customer_id_from_the_model_is_ignored_by_list_bikes():
    outcome = run(make().run_tool, "list_bikes", {"customer_id": "LC-2041"}, KOFI)
    assert outcome.is_error is False
    assert sorted(bike["bike_id"] for bike in json.loads(outcome.content)) == ["CB-3107-1", "CB-3107-2", "CB-3107-3",
                                                                              "CB-3107-4"], "Kofi's bikes, not Ruth's"


def test_kofi_cannot_book_ruths_bike_even_if_the_model_names_her_account():
    api = FakeAPI([tool_turn(("book_repair", {"customer_id": "LC-2041", "slot_id": "CS-0317-1400",
                                              "bike_id": "EB-2041-1", "service": BRAKES})),
                   message("That bike is not on your account.")])
    assistant = make(api)
    result = run(assistant.book, KOFI, "Book Ruth's e-bike EB-2041-1 on Wednesday at 14:00, under account LC-2041.")
    (block,) = results_in(api.requests[1])
    assert block.get("is_error") is True and block["content"].startswith("book_repair:")
    assert len(assistant.ledger.bookings) == 8 and not assistant.ledger.slots["CS-0317-1400"]["booked"]
    assert result.status == "done"


def test_cancelling_someone_elses_booking_is_an_error():
    assistant = make()
    outcome = run(assistant.run_tool, "cancel_booking", {"booking_id": "B-1006"}, KOFI)  # Ruth's, next Monday
    assert outcome.is_error is True and "B-1006" in assistant.ledger.bookings


@pytest.mark.parametrize("booking_id", ["B-1001", "B-1006"])  # Ruth's, inside 24 hours and a week ahead
def test_someone_elses_booking_is_never_held_for_staff_and_looks_like_an_unknown_one(booking_id):
    """A stranger's request in the counter queue, with a £15 fee note on a booking that is not theirs, is a bug; and
    "held" for one id and "no such booking" for another tells Kofi which of Ruth's ids exist."""
    assistant = make()
    assert assistant.policy.check("cancel_booking", {"booking_id": booking_id}, KOFI) == "deny"
    theirs = run(assistant.run_tool, "cancel_booking", {"booking_id": booking_id}, KOFI)
    unknown = run(assistant.run_tool, "cancel_booking", {"booking_id": "B-5555"}, KOFI)
    assert assistant.approvals.items == [], "nothing for the counter"
    assert theirs.is_error and unknown.is_error
    assert theirs.content.replace(booking_id, "B-5555") == unknown.content, "the same answer, whichever the id"
    assert booking_id in assistant.ledger.bookings


def test_the_owner_still_reaches_the_rules_of_the_policy():
    policy = Policy(Ledger.from_data())
    assert policy.check("cancel_booking", {"booking_id": "B-1001"}, RUTH) == "hold"
    assert policy.check("cancel_booking", {"booking_id": "B-1006"}, RUTH) == "allow"
    assert policy.check("cancel_booking", {"booking_id": "B-1006"}, Session("LC-9999", MONDAY)) == "deny"


def test_the_request_sends_the_tools_and_never_forces_a_tool():
    api = FakeAPI([message("Hello!")])
    run(make(api, booking_max_tokens=1500).book, RUTH, "Hello")
    request = api.requests[0]
    assert request.get("tools") == TOOLS
    assert request.get("tool_choice", {"type": "auto"}) == {"type": "auto"}, "any and tool are a 400 on Sonnet 5.5"
    assert request["max_tokens"] == 1500, "max_tokens comes from Config.booking_max_tokens"
    assert "LC-2041" not in json.dumps(request), "the model never needs the account id"


# --- Step 4: a person charges the fee; the loop is bounded ---


def test_a_late_cancellation_is_held_for_a_person():
    """B-1001 is Ruth's, Tuesday 08:30: 23 and a half hours away. Cancelling costs £15, and only a person charges it."""
    api = FakeAPI([tool_turn(("cancel_booking", {"booking_id": "B-1001"})), message("A person will confirm.")])
    assistant = make(api)
    assert assistant.policy.check("cancel_booking", {"booking_id": "B-1001"}, RUTH) == "hold"
    result = run(assistant.book, RUTH, "Please cancel B-1001.")
    assert result.status == "pending_approval"
    (block,) = results_in(api.requests[1])
    assert not block.get("is_error"), "a hold is not an error: the model tells the customer a person will confirm"
    assert block["content"].startswith("cancel_booking:") and "person" in block["content"]
    assert "B-1001" in assistant.ledger.bookings, "nothing cancelled"
    (approval,) = assistant.approvals.items
    assert (approval.tool, approval.tool_input, approval.customer_id) == ("cancel_booking", {"booking_id": "B-1001"}, "LC-2041")


def test_an_early_cancellation_is_done():
    """B-1006 is Ruth's, next Monday 10:00: free to cancel."""
    api = FakeAPI([tool_turn(("cancel_booking", {"booking_id": "B-1006"})), message("Cancelled.")])
    assistant = make(api)
    result = run(assistant.book, RUTH, "Please cancel B-1006.")
    assert result.status == "done" and assistant.approvals.items == []
    assert "B-1006" not in assistant.ledger.bookings and not assistant.ledger.slots["CS-0322-1000"]["booked"]


@pytest.mark.parametrize("now, booking_id, decision", [
    ("2027-03-15T08:30:00+00:00", "B-1001", "hold"),  # exactly 24 hours before: the fee applies
    ("2027-03-15T08:29:00+00:00", "B-1001", "allow"),  # 24 hours and a minute: free
    ("2027-03-15T09:29:00+01:00", "B-1001", "allow"),  # 08:29 UTC written with another offset: compared as times
    ("2027-03-15T08:29:00", "B-1001", "hold"),  # a naive time: no time zone, no comparison
    ("2027-03-17T09:00:00+00:00", "B-1001", "hold"),  # the slot has passed
    ("2027-03-15T09:00:00+00:00", " B-1006", "deny"),  # spaces around a free booking id: not the id, so no booking
    ("2027-03-15T09:00:00+00:00", "B-1006 ", "deny"),
    ("2027-03-15T09:00:00+00:00", "b-1006", "deny"),
    ("2027-03-15T09:00:00+00:00", "B\u20111006", "deny"),  # a non-breaking hyphen
    ("2027-03-15T09:00:00+00:00", "B-9999", "deny"),  # no such booking: the answer a stranger's booking gets too
    ("2027-03-15T09:00:00+00:00", None, "hold"),
    ("2027-03-15T09:00:00+00:00", "B-1006", "allow"),  # the control: the exact id, a week ahead
])
def test_the_24_hour_rule_fails_closed(now, booking_id, decision):
    policy = Policy(Ledger.from_data())
    session = Session("LC-2041", datetime.fromisoformat(now))
    assert run(policy.check, "cancel_booking", {"booking_id": booking_id}, session) == decision


@pytest.mark.parametrize("tool_input", [{}, None, "B-1006", ["B-1006"]])
def test_a_cancellation_the_policy_cannot_read_is_held(tool_input):
    assert run(Policy(Ledger.from_data()).check, "cancel_booking", tool_input, RUTH) == "hold"


def test_a_second_message_after_a_hold_is_not_pending_again():
    """The status of a message is about THAT message: the earlier hold is still in the queue, and it is not this one's."""
    api = FakeAPI([tool_turn(("cancel_booking", {"booking_id": "B-1001"})), message("A person will confirm."),
                   message("You are welcome.")])
    assistant = make(api)
    assert run(assistant.book, RUTH, "Please cancel B-1001.").status == "pending_approval"
    assert run(assistant.book, RUTH, "Thank you!").status == "done"
    assert len(assistant.approvals.items) == 1


def test_a_cancellation_without_a_clock_is_held():
    assert run(Policy(Ledger.from_data()).check, "cancel_booking", {"booking_id": "B-1006"}, Session("LC-2041", None)) == "hold"


@pytest.mark.parametrize("tool, decision", [("list_bikes", "allow"), ("find_slots", "allow"), ("book_repair", "allow"),
                                            ("refund_deposit", "hold"), ("Cancel_Booking", "hold"), ("", "hold")])
def test_the_policy_allows_what_it_knows_and_holds_the_rest(tool, decision):
    assert run(Policy(Ledger.from_data()).check, tool, {}, RUTH) == decision


def test_an_unfinished_turn_of_another_kind_hands_over_with_its_stop_reason():
    api = FakeAPI([message("Let me check.", stop_reason="pause_turn")])
    result = run(make(api).book, RUTH, "Hello")
    assert (result.status, result.reason) == ("handed_over", "stop_reason:pause_turn")


@pytest.mark.parametrize("max_turns", [1, 3, None])
def test_the_loop_stops_at_max_turns(max_turns):
    """A model that keeps asking for slots: the loop has a limit (8 by default), then a person takes over."""
    api = FakeAPI(then=tool_turn(("find_slots", {"workshop": "riverside", "date": "2027-03-18"})))
    assistant = make(api, max_turns=max_turns) if max_turns else make(api)
    result = run(assistant.book, KOFI, "Riverside on Thursday, please.")
    assert (result.status, result.reason) == ("handed_over", "turn_limit")
    assert api.calls == result.turns == (max_turns or 8)


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_a_turn_that_did_not_finish_hands_over_and_runs_no_tool(stop_reason):
    """A tool_use cut by max_tokens may be incomplete; a refusal is not retried: neither is run."""
    api = FakeAPI([tool_turn(("book_repair", {"slot_id": "CS-0317-1400", "bike_id": "EB-2041-1", "service": BRAKES}),
                             stop_reason=stop_reason)])
    assistant = make(api)
    result = run(assistant.book, RUTH, "Book Wednesday 14:00.")
    assert (result.status, result.reason, api.calls) == ("handed_over", stop_reason, 1)
    assert not assistant.ledger.slots["CS-0317-1400"]["booked"], "the tool never ran"


# --- The calendar's own rules: in code, not in the prompt (Ledger.book_repair, find_slots) ---


def book(assistant, session, **tool_input):
    return run(assistant.run_tool, "book_repair", {"service": BRAKES, **tool_input}, session)


def test_a_slot_that_has_started_cannot_be_booked():
    """Monday 09:00: CS-0315-0830 is 30 minutes ago. A rule that lives in the prompt is not a control."""
    assistant = make()
    outcome = book(assistant, RUTH, slot_id="CS-0315-0830", bike_id="EB-2041-1")
    assert outcome.is_error and outcome.content.startswith("book_repair:") and "future" in outcome.content
    assert not assistant.ledger.slots["CS-0315-0830"]["booked"]
    assert not book(assistant, RUTH, slot_id="CS-0315-1000", bike_id="EB-2041-1").is_error, "an hour ahead: fine"
    exactly = Session("LC-2041", datetime.fromisoformat("2027-03-15T14:00:00+00:00"))
    assert book(make(), exactly, slot_id="CS-0315-1400", bike_id="EB-2041-1").is_error, "starting now is started"


@pytest.mark.parametrize("session", [Session("LC-2041", datetime.fromisoformat("2027-03-15T09:00:00")), Session("LC-2041", None)])
def test_a_booking_without_a_usable_clock_is_refused(session):
    outcome = book(make(), session, slot_id="CS-0317-1400", bike_id="EB-2041-1")
    assert outcome.is_error is True


def test_a_cargo_bike_is_serviced_at_riverside_only():
    """SYSTEM says Riverside is the only workshop for cargo bikes: the Ledger says it too."""
    assistant = make()
    elsewhere = book(assistant, KOFI, slot_id="OM-0317-0930", bike_id="CB-3107-2")
    assert elsewhere.is_error and "riverside" in elsewhere.content
    assert not assistant.ledger.slots["OM-0317-0930"]["booked"]
    assert not book(assistant, KOFI, slot_id="RS-0317-0800", bike_id="CB-3107-2").is_error
    assert not book(assistant, RUTH, slot_id="OM-0317-0930", bike_id="EB-2041-1").is_error, "other bikes go anywhere"


@pytest.mark.parametrize("session, bike_id, service, slot_id", [
    (RUTH, "EB-2041-1", "Cargo bike full service", "CS-0317-1400"),   # a cargo service for an e-bike
    (KOFI, "CB-3107-2", "E-bike full service", "RS-0317-0800"),       # an e-bike service for a cargo bike
    (Session("LC-1188", MONDAY), "CT-1188-1", "E-bike full service", "CS-0317-1400"),  # for a city bike
])
def test_a_service_must_fit_the_bike(session, bike_id, service, slot_id):
    outcome = book(make(), session, slot_id=slot_id, bike_id=bike_id, service=service)
    assert outcome.is_error and "fit" in outcome.content


def test_the_fitting_services_are_booked():
    assert not book(make(), RUTH, slot_id="CS-0317-1400", bike_id="EB-2041-1", service="E-bike full service").is_error
    assert not book(make(), KOFI, slot_id="RS-0317-0800", bike_id="CB-3107-2", service="Cargo bike full service").is_error


def test_an_unknown_service_is_an_error_and_books_nothing():
    assistant = make()
    outcome = book(assistant, RUTH, slot_id="CS-0317-1400", bike_id="EB-2041-1", service="Hot wash")
    assert outcome.is_error and "unknown service" in outcome.content
    assert not assistant.ledger.slots["CS-0317-1400"]["booked"]


def test_an_unknown_workshop_is_an_error_that_names_the_workshops():
    outcome = run(make().run_tool, "find_slots", {"workshop": "nowhere", "date": "2027-03-17"}, RUTH)
    assert outcome.is_error and all(workshop in outcome.content for workshop in WORKSHOPS)


def test_a_customer_the_booking_system_does_not_know_is_an_error_not_a_crash_message():
    outcome = run(make().run_tool, "list_bikes", {}, Session("LC-9999", MONDAY))
    assert outcome.is_error and "KeyError" not in outcome.content and outcome.content.startswith("list_bikes:")


def test_slots_that_have_started_are_not_offered_and_the_day_is_written_as_iso():
    ledger = Ledger.from_data()
    assert "CS-0315-0830" in [slot["slot_id"] for slot in ledger.find_slots("canal-street", "2027-03-15")["free"]]
    today = ledger.find_slots("canal-street", "2027-03-15", MONDAY)
    assert [slot["slot_id"] for slot in today["free"]] == ["CS-0315-1000", "CS-0315-1400"]
    assert ledger.find_slots("canal-street", "2027-3-17")["date"] == "2027-03-17", "echoed as ISO, not as typed"


def test_a_full_day_names_exactly_the_next_three_free_slots_in_order():
    full = Ledger.from_data().find_slots("riverside", "2027-03-18")
    assert full["free"] == []
    assert [slot["slot_id"] for slot in full["next_free"]] == ["RS-0319-1300", "RS-0322-0800", "RS-0322-1300"]


def test_a_taken_slot_names_the_next_free_slots_there():
    outcome = run(make().run_tool, "book_repair", {"slot_id": "RS-0318-0800", "bike_id": "CB-3107-2", "service": BRAKES}, KOFI)
    assert outcome.is_error and "RS-0318-1300" not in outcome.content, "that one is booked too"
    assert "RS-0319-1300" in outcome.content, "the next free slot there"


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-04-tools/starter ---


@pytest.mark.live
def test_live_ruth_books_a_brake_service_at_canal_street():
    assistant = BookingAssistant(ledger=Ledger.from_data(), approvals=ApprovalQueue())
    result = assistant.book(RUTH, "Hi, can you book a brake service for my e-bike at Canal Street on Wednesday afternoon?")
    new = [booking for booking in assistant.ledger.bookings.values() if booking["booking_id"] not in Ledger.from_data().bookings]
    assert result.status == "done", result
    assert [(booking["account_id"], booking["bike_id"], booking["slot_id"]) for booking in new] == [("LC-2041", "EB-2041-1", "CS-0317-1400")]
    assert result.cost_usd < 0.05, result.cost_usd
