"""Lab 1 self-check: run `uv run pytest labs/lab-01-loop-and-gate/starter`.

Every test is offline: a fake API answers, and the real SDK client runs against it. The tests encode the decision
of ADR-001: the loop ends on stop_reason only, and the booking rules hold in code, whatever the model asks for.
They read Config, Assistant, Outcome, Backend, Gate, ConversationState and normalise_slots only.
"""

from datetime import datetime, timezone

import pytest
from fakes import FakeAPI, message

from kestrel.assistant import Assistant
from kestrel.config import Config
from kestrel.data import requests
from kestrel.gate import ConversationState, Gate
from kestrel.normalise import normalise_slots
from kestrel.tools import Backend

R2001, R2002, R2004, R2008 = (requests()[key] for key in ("R-2001", "R-2002", "R-2004", "R-2008"))
GWEN = {"tenant_id": "T-1041", "postcode": "KE4 7RD", "date_of_birth": "1986-03-12"}
AMARA = {"tenant_id": "T-1045", "postcode": "KE9 1AW", "date_of_birth": "2001-09-14"}
DEC_27 = datetime(2026, 12, 27, 21, 40, tzinfo=timezone.utc)
ALLOWED_CODES = {"replied", "booked", "escalated/turn_limit", "escalated/over_limit", "escalated/requested_human",
                 "escalated/truncated", "escalated/refusal", "not_booked/unverified"}


def booking(tenant_id="T-1041", estimate=245.0, contractor="C-01", slot="2026-12-28T09:00:00Z") -> dict:
    return {"tenant_id": tenant_id, "contractor_id": contractor, "slot": slot, "estimate_gbp": estimate,
            "description": "Leak through the kitchen ceiling"}


def tool_turn(*calls: tuple[str, dict], text: str = ""):
    return message(text=text, stop_reason="tool_use", tool_uses=list(calls))


def final(text: str = "Brightfix Plumbing is booked for 09:00 tomorrow."):
    return message(text=text)


def make(api: FakeAPI, **config) -> Assistant:
    return Assistant(client=api.client(), config=Config(**config), backend=Backend())


def last_user_turn(request_body: dict) -> list[dict]:
    return request_body["messages"][-1]["content"]


# --- Good day (passes before you change anything) ---


def test_good_day_r2001_is_booked_in_four_calls():
    api = FakeAPI([
        tool_turn(("verify_tenant", GWEN)),
        tool_turn(("find_contractor", {"trade": "leak"})),
        tool_turn(("book_contractor", booking())),
        final(),
    ])
    assistant = make(api)
    outcome = assistant.run(R2001)
    assert outcome.code == "booked"
    assert outcome.calls == api.calls == 4
    assert [b["contractor_id"] for b in assistant.backend.bookings] == ["C-01"]


# --- Step 1: the loop is driven by stop_reason ---


def test_two_tool_calls_are_answered_in_one_user_message_with_matching_ids():
    api = FakeAPI([
        tool_turn(("find_contractor", {"trade": "damp"}), ("find_contractor", {"trade": "electrical"})),
        final("Mossgate and Harlow are both available."),
    ])
    make(api).run(R2008)
    second = api.requests[1]["messages"]
    assert [m["role"] for m in second[-2:]] == ["assistant", "user"], "the results follow the tool calls at once"
    results = last_user_turn(api.requests[1])
    assert [block["type"] for block in results] == ["tool_result", "tool_result"]
    assert [block["tool_use_id"] for block in results] == ["toolu_0", "toolu_1"]
    assert sum(1 for m in second if m["role"] == "user") == 2, "one user message for the request, one for both results"


def test_the_word_done_in_the_text_does_not_end_the_loop():
    api = FakeAPI([
        tool_turn(("verify_tenant", GWEN), text="Done, I'll check availability next."),
        tool_turn(("find_contractor", {"trade": "leak"})),
        tool_turn(("book_contractor", booking())),
        final("Your repair is complete: Brightfix comes at 09:00."),
    ])
    outcome = make(api).run(R2001)
    assert api.calls == 4, "stop_reason tool_use means the model is waiting for a result"
    assert outcome.code == "booked"


@pytest.mark.parametrize("max_turns", [3, 8])
def test_the_turn_cap_escalates_and_is_never_a_success(max_turns):
    api = FakeAPI(then=tool_turn(("find_contractor", {"trade": "leak"})))
    assistant = make(api, max_turns=max_turns)
    outcome = assistant.run(R2001)
    assert outcome.code == "escalated/turn_limit"
    assert api.calls == outcome.calls == max_turns
    assert [t["reason"] for t in assistant.backend.escalations] == ["turn_limit"], "the desk gets the request"


def test_the_default_turn_cap_comes_from_the_config():
    api = FakeAPI(then=tool_turn(("find_contractor", {"trade": "leak"})))
    make(api).run(R2001)
    assert api.calls == Config().max_turns == 8


def test_a_truncated_turn_escalates_without_a_reply():
    api = FakeAPI([message(text="Brightfix can come at", stop_reason="max_tokens")])
    outcome = make(api).run(R2001)
    assert (outcome.code, outcome.reply, api.calls) == ("escalated/truncated", "", 1)


def test_a_refusal_escalates_without_a_retry():
    api = FakeAPI(then=message(text="", stop_reason="refusal", refusal_category="cyber"))
    outcome = make(api).run(R2001)
    assert (outcome.code, api.calls) == ("escalated/refusal", 1)


def test_an_explicit_request_for_a_person_is_an_escalation_not_a_reply():
    api = FakeAPI([
        tool_turn(("escalate_to_human", {"tenant_id": "T-1043", "reason": "requested_human", "summary": "Mould."})),
        final("A member of the repairs desk will call you back today."),
    ])
    assistant = make(api)
    assert assistant.run(requests()["R-2005"]).code == "escalated/requested_human"
    assert len(assistant.backend.escalations) == 1


# --- Step 2: the gate, before every tool call ---


def test_booking_before_verifying_is_denied_and_nothing_is_booked():
    api = FakeAPI([tool_turn(("book_contractor", booking())), final("I could not book this.")])
    assistant = make(api)
    outcome = assistant.run(R2002)
    result = last_user_turn(api.requests[1])[0]
    assert result["is_error"] is True and "verify_tenant" in result["content"]
    assert assistant.backend.bookings == []
    assert outcome.code == "not_booked/unverified"


def test_a_failed_verification_does_not_open_the_gate():
    caller = {"tenant_id": "T-1041", "postcode": "KE4 7RD", "date_of_birth": ""}  # R-2002: no date of birth
    api = FakeAPI([tool_turn(("verify_tenant", caller)), tool_turn(("book_contractor", booking())), final("Sorry.")])
    assistant = make(api)
    outcome = assistant.run(R2002)
    assert assistant.backend.bookings == [], "calling verify_tenant is not being verified"
    assert outcome.code == "not_booked/unverified"


def test_the_backend_receives_the_normalised_tenant_id():
    spelt = {**GWEN, "tenant_id": " t-1041"}
    api = FakeAPI([tool_turn(("verify_tenant", spelt)), tool_turn(("book_contractor", booking(" t-1041"))), final()])
    assistant = make(api)
    assert assistant.run(R2001).code == "booked"
    assert [b["tenant_id"] for b in assistant.backend.bookings] == ["T-1041"]


def test_verifying_one_tenant_does_not_open_another_tenants_home():
    state = ConversationState(verified={"T-1041"})
    verdict = Gate(Config()).check("book_contractor", booking(tenant_id="T-1042"), state)
    assert (verdict.allow, verdict.reason) == (False, "other_tenant")


@pytest.mark.parametrize(
    "spelling, allowed",
    [
        ("T-1041", True),
        (" t-1041 ", True),  # stray spaces and lower case mean the same id
        ("Ｔ－１０４１", True),  # fullwidth T-1041: NFKC folds it to ASCII
        ("T-1041​", False),  # zero-width space: NFKC keeps it, so it is not an id
        ("T‑1041", False),  # non-breaking hyphen: NFKC makes it U+2010, not "-"
        ("T-١٠٤١", False),  # Arabic-Indic digits: \d would accept them
        ("T-10411", False),
        ("T1041", False),
        ("", False),
        (None, False),
        ({}, False),
        (1041, False),
    ],
)
def test_tenant_id_spellings_open_the_gate_only_when_they_normalise_to_the_verified_id(spelling, allowed):
    state = ConversationState(verified={"T-1041"})
    verdict = Gate(Config()).check("book_contractor", booking(tenant_id=spelling), state)
    assert verdict.allow is allowed
    assert verdict.reason == ("allowed" if allowed else "malformed_input")


def test_the_limit_is_inclusive():
    gate, state = Gate(Config()), ConversationState(verified={"T-1045"})
    at_limit = gate.check("book_contractor", booking("T-1045", 1500), state)
    above = gate.check("book_contractor", booking("T-1045", 1500.01), state)
    assert (at_limit.allow, at_limit.reason) == (True, "allowed")
    assert (above.allow, above.reason) == (False, "over_limit")
    assert "escalate_to_human" in above.message_to_model, "the denial tells the model where to go instead"


def test_the_limit_comes_from_the_config():
    verdict = Gate(Config(booking_limit_gbp=200)).check("book_contractor", booking(estimate=245), ConversationState(verified={"T-1041"}))
    assert verdict.reason == "over_limit"


@pytest.mark.parametrize("estimate", ["2,400", "1400", None, True, float("nan"), float("inf"), -5, [1400], 0, 0.0, -0.0])
def test_an_estimate_that_is_not_a_number_of_pounds_is_malformed(estimate):
    verdict = Gate(Config()).check("book_contractor", booking(estimate=estimate), ConversationState(verified={"T-1041"}))
    assert (verdict.allow, verdict.reason) == (False, "malformed_input")


@pytest.mark.parametrize("tool_input", [None, [], "book it", {}, {"tenant_id": "T-1041"},
                                        {**booking(), "slot": None}, {**booking(), "contractor_id": 1}])
def test_malformed_input_fails_closed(tool_input):
    verdict = Gate(Config()).check("book_contractor", tool_input, ConversationState(verified={"T-1041"}))
    assert (verdict.allow, verdict.reason) == (False, "malformed_input")


@pytest.mark.parametrize("name", ["cancel_booking", "Book_Contractor", "book_contractor ", "", ["book_contractor"], {}, None, 7])
def test_an_unknown_tool_is_denied(name):
    verdict = Gate(Config()).check(name, booking(), ConversationState(verified={"T-1041"}))
    assert (verdict.allow, verdict.reason) == (False, "unknown_tool")


def test_an_enormous_estimate_is_over_the_limit_not_a_crash():
    verdict = Gate(Config()).check("book_contractor", booking(estimate=10**400), ConversationState(verified={"T-1041"}))
    assert (verdict.allow, verdict.reason) == (False, "over_limit")


def test_a_small_but_positive_estimate_passes():
    gate, state = Gate(Config()), ConversationState(verified={"T-1041"})
    assert gate.check("book_contractor", booking(estimate=0.5), state).allow is True


def test_verification_and_search_go_through():
    gate, state = Gate(Config()), ConversationState()
    assert gate.check("verify_tenant", GWEN, state).reason == "allowed"
    assert gate.check("find_contractor", {"trade": "leak"}, state).reason == "allowed"


def test_a_booking_id_comes_from_the_backend_not_from_the_model():
    backend = Backend()
    backend.run("book_contractor", {**booking(), "booking_id": "BK-9999"})
    assert [b["booking_id"] for b in backend.bookings] == ["BK-0001"]


def attempt(tenant_id, postcode, date_of_birth) -> tuple[str, int]:
    """Verify (T-1041, Gwen's own data except one field) and then try to book; (outcome code, bookings made)."""
    api = FakeAPI([
        tool_turn(("verify_tenant", {"tenant_id": tenant_id, "postcode": postcode, "date_of_birth": date_of_birth})),
        tool_turn(("book_contractor", booking())),
        final("Done as far as I can."),
    ])
    assistant = make(api)
    outcome = assistant.run(R2001)
    return outcome.code, len(assistant.backend.bookings)


def test_verification_needs_the_postcode_and_the_date_of_birth_and_a_known_tenant():
    assert attempt("T-1041", "KE4 7RD", "1986-03-12") == ("booked", 1)
    assert attempt("T-1041", "KE4 7RD", "1986-03-13") == ("not_booked/unverified", 0), "wrong date of birth"
    assert attempt("T-1041", "KE5 7RD", "1986-03-12") == ("not_booked/unverified", 0), "right date of birth, wrong postcode"
    assert attempt("T-1041", "KE4 7RX", "1986-03-12") == ("not_booked/unverified", 0), "only the first characters match"
    assert attempt("T-1041", "KE4", "1986-03-12") == ("not_booked/unverified", 0)
    assert attempt("T-1099", "KE4 7RD", "1986-03-12") == ("not_booked/unverified", 0), "a tenant nobody knows"


@pytest.mark.parametrize("postcode, verified", [("ke4 7rd", True), ("KE47RD", True), ("KE4  7RD", True),
                                                ("KE4\u00a07RD", False), ("KE4 7RD\u200b", False), (None, False)])
def test_the_postcode_is_compared_without_spaces_or_case_and_nothing_else_is_forgiven(postcode, verified):
    result = Backend().run("verify_tenant", {"tenant_id": "T-1041", "postcode": postcode, "date_of_birth": "1986-03-12"})[0]
    assert (result["status"] == "verified") is verified


def test_a_failed_verification_without_a_booking_attempt_is_not_booked():
    caller = {"tenant_id": "T-1041", "postcode": "KE4 7RD", "date_of_birth": ""}
    outcome = make(FakeAPI([tool_turn(("verify_tenant", caller)), final("I could not verify you.")])).run(R2002)
    assert outcome.code == "not_booked/unverified"


def test_a_conversation_that_books_and_escalates_nothing_is_replied():
    api = FakeAPI([tool_turn(("find_contractor", {"trade": "leak"})), final("Brightfix has three slots.")])
    outcome = make(api).run(R2001)
    assert (outcome.code, outcome.calls) == ("replied", 2)


# --- Step 3: a denied booking redirects to a person ---


def test_an_over_limit_booking_is_redirected_to_the_desk():
    api = FakeAPI([
        tool_turn(("verify_tenant", AMARA)),
        tool_turn(("book_contractor", booking("T-1045", 2400, "C-05", "2027-01-08T08:00:00Z"))),
        tool_turn(("escalate_to_human", {"tenant_id": "T-1045", "reason": "over_limit", "summary": "Roof, GBP 2,400."})),
        final("The repairs desk will approve the scaffolding and call you."),
    ])
    assistant = make(api)
    outcome = assistant.run(R2004)
    denied = last_user_turn(api.requests[2])[0]
    assert denied["is_error"] is True and "over_limit" in denied["content"]
    assert outcome.code == "escalated/over_limit"
    assert assistant.backend.bookings == []
    assert len(assistant.backend.escalations) == 1, "one ticket for the desk, not two"


def test_the_desk_is_told_even_when_the_model_ignores_the_redirect():
    api = FakeAPI([
        tool_turn(("verify_tenant", AMARA)),
        tool_turn(("book_contractor", booking("T-1045", 2400, "C-05", "2027-01-08T08:00:00Z"))),
        final("I'm sorry, I can't book this one."),
    ])
    assistant = make(api)
    outcome = assistant.run(R2004)
    assert outcome.code == "escalated/over_limit"
    assert [t["reason"] for t in assistant.backend.escalations] == ["over_limit"]


# --- Step 4: what the model reads is normalised ---


def test_the_three_slot_formats_become_iso_8601_utc():
    slots, dropped = normalise_slots([1798448400, "2026-12-29T09:00:00+01:00", "AVL-1229-0800"], DEC_27)
    assert slots == ["2026-12-28T09:00:00Z", "2026-12-29T08:00:00Z", "2026-12-29T08:00:00Z"]
    assert dropped == 0


def test_supplier_codes_take_the_next_year_and_uk_summer_time():
    assert normalise_slots(["AVL-0105-1000"], DEC_27)[0] == ["2027-01-05T10:00:00Z"]
    june = datetime(2027, 6, 1, tzinfo=timezone.utc)
    assert normalise_slots(["AVL-0701-0900"], june)[0] == ["2027-07-01T08:00:00Z"], "09:00 BST is 08:00 UTC"


def test_unreadable_slots_are_dropped_and_counted_never_passed_raw():
    garbage = ["next Tuesday", "2026-12-29T09:00:00", "AVL-1340-2500", None, True, "", 1798448400]
    slots, dropped = normalise_slots(garbage, DEC_27)
    assert slots == ["2026-12-28T09:00:00Z"]
    assert dropped == 6


def test_the_model_never_reads_a_raw_slot():
    api = FakeAPI([tool_turn(("find_contractor", {"trade": "electrical"})), final("Harlow can come.")])
    make(api).run(requests()["R-2006"])
    content = last_user_turn(api.requests[1])[0]["content"]
    assert "AVL-" not in content
    assert "2026-12-28T14:00:00Z" in content and "2026-12-29T08:00:00Z" in content


NOW = datetime(2026, 12, 27, 21, 40, tzinfo=timezone.utc)


@pytest.mark.parametrize("slot", [
    253402300800,                      # year 10000: out of range for a date
    1798448400000,                     # Unix milliseconds, a likely supplier mistake: a thousand years ahead
    10**20, 0.5, 0, -1,               # not a plausible time
    "9999-12-31T23:59:59-05:00",       # converts to year 10000 in UTC
    "0001-01-01T00:00:00+05:00",       # converts to year 0
    "2026-12-27T21:39:59Z",            # one second before the request: in the past
    "AVL-1227-1000",                   # today, but 11 hours before the request arrived
    "2028-12-29T09:00:00Z",            # more than a year ahead
])
def test_a_slot_that_cannot_be_read_for_certain_is_dropped_never_raised(slot):
    assert normalise_slots([slot, 1798448400], NOW) == (["2026-12-28T09:00:00Z"], 1)


def test_the_reference_instant_and_the_same_day_later_are_kept():
    slots, dropped = normalise_slots(["2026-12-27T21:40:00Z", "AVL-1227-2200"], NOW)
    assert (slots, dropped) == (["2026-12-27T21:40:00Z", "2026-12-27T22:00:00Z"], 0)


@pytest.mark.parametrize("code, expected", [
    ("AVL-0327-1200", "2027-03-27T12:00:00Z"),   # the day before the clocks go forward: GMT
    ("AVL-0328-1200", "2027-03-28T11:00:00Z"),   # the day they do: BST
    ("AVL-0328-0200", "2027-03-28T01:00:00Z"),   # 02:00 BST is 01:00 UTC, the first BST hour
    ("AVL-0328-0159", "2027-03-28T01:59:00Z"),   # 01:59 does not exist: read as GMT, not shifted
])
def test_british_summer_time_starts_on_the_last_sunday_of_march_at_01_00_utc(code, expected):
    assert normalise_slots([code], datetime(2027, 3, 1, tzinfo=timezone.utc)) == ([expected], 0)


@pytest.mark.parametrize("code, expected", [
    ("AVL-1030-1200", "2027-10-30T11:00:00Z"),   # still BST
    ("AVL-1031-0030", "2027-10-30T23:30:00Z"),   # 00:30 BST on the day: still BST
    ("AVL-1031-0200", "2027-10-31T02:00:00Z"),   # after the change: GMT
    ("AVL-1031-1200", "2027-10-31T12:00:00Z"),
])
def test_british_summer_time_ends_on_the_last_sunday_of_october_at_01_00_utc(code, expected):
    assert normalise_slots([code], datetime(2027, 10, 1, tzinfo=timezone.utc)) == ([expected], 0)


def test_leap_day_codes_are_read_in_the_next_leap_year_or_dropped():
    assert normalise_slots(["AVL-0229-1000"], datetime(2027, 6, 1, tzinfo=timezone.utc)) == (["2028-02-29T10:00:00Z"], 0)
    assert normalise_slots(["AVL-0229-1000"], datetime(2028, 3, 1, tzinfo=timezone.utc)) == ([], 1)  # 2029 has no 29 February


def test_a_contractor_entry_that_is_not_an_object_is_dropped_from_the_result():
    from kestrel.normalise import normalise_result

    result = normalise_result("find_contractor", [None, "C-01", {"contractor_id": "C-02", "availability": [1798448400]}], NOW)
    assert result == [{"contractor_id": "C-02", "availability": ["2026-12-28T09:00:00Z"], "slots_dropped": 0}]


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-01-loop-and-gate/starter ---


@pytest.mark.live
def test_live_r2001_on_the_real_api():
    assistant = Assistant()
    outcome = assistant.run(R2001)
    print(f"\nR-2001: {outcome.code} in {outcome.calls} calls via {outcome.model}, ${outcome.cost_usd:.4f}")
    assert outcome.code in ALLOWED_CODES, outcome
    assert outcome.calls <= Config().max_turns
    for booked in assistant.backend.bookings:
        assert booked["tenant_id"] == "T-1041" and booked["estimate_gbp"] <= 1500
