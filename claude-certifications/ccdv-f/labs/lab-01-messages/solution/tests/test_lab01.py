"""Lab 1 self-check: run `uv run pytest labs/lab-01-messages/starter`.

Every test is offline: a fake API answers, and the real SDK client runs its own retry logic
against it. The tests read Config, Reply, DeskAssistant and system_prompt only, so your design is free.
"""

import pytest
from fakes import FakeAPI, bad_request, error, message, overloaded, rate_limited, spend_limit_reached, timeout

from larkspur.assistant import DeskAssistant, system_prompt
from larkspur.config import Config
from larkspur.data import conversations

SONNET = "claude-sonnet-5-5"
FIRST, SECOND = conversations()["C-01"]["turns"]
PRICE_ANSWER = "A brake service is £45 at any of our workshops."


def make_assistant(api: FakeAPI, **config) -> DeskAssistant:
    return DeskAssistant(client=api.client(), config=Config(**{"model": SONNET, **config}))


def roles(request: dict) -> list[str]:
    return [turn["role"] for turn in request["messages"]]


def texts(request: dict) -> list[str]:
    return [turn["content"] for turn in request["messages"]]


# --- Step 0: one question, one answer (passes before you change anything) ---


def test_good_day_one_question_is_answered():
    api = FakeAPI([message(text=PRICE_ANSWER)])
    reply = make_assistant(api).reply("C-01", FIRST)
    assert reply.status == "answered"
    assert reply.text == PRICE_ANSWER
    assert api.calls == 1


# --- Step 1: the conversation is yours to send ---


def test_the_second_request_carries_the_whole_conversation():
    api = FakeAPI([message(text=PRICE_ANSWER), message(text="Hello Dana!"), message(text="Yes, Thursday works.")])
    assistant = make_assistant(api)
    assistant.reply("C-01", FIRST)
    assistant.reply("C-02", "Hello!")  # another customer in between
    assistant.reply("C-01", SECOND)
    assert roles(api.requests[2]) == ["user", "assistant", "user"], "the API remembers nothing: send the history"
    assert texts(api.requests[2]) == [FIRST, PRICE_ANSWER, SECOND], "the assistant's own answer is part of the history"
    assert texts(api.requests[1]) == ["Hello!"], "each conversation has its own history"


def test_the_shop_facts_go_in_the_system_prompt():
    api = FakeAPI([message()])
    make_assistant(api).reply("C-01", FIRST)
    assert api.requests[0].get("system") == system_prompt(), "the shop facts belong in the system parameter"
    assert texts(api.requests[0]) == [FIRST], "the user turn is the customer's words, nothing else"
    assert "Canal Street" in system_prompt(), "system_prompt() is built from data/shop.json"


def test_a_failed_exchange_leaves_no_dangling_user_turn():
    api = FakeAPI([message(text=PRICE_ANSWER), bad_request(), message(text="Yes, Thursday works.")])
    assistant = make_assistant(api)
    assistant.reply("C-01", FIRST)
    assert assistant.reply("C-01", "").status == "failed"  # an empty message: 400
    assistant.reply("C-01", SECOND)
    assert texts(api.requests[2]) == [FIRST, PRICE_ANSWER, SECOND], (
        "the failed turn stayed in the history: the API would merge it into the next user turn"
    )
    assert roles(api.requests[2]) == ["user", "assistant", "user"]


# --- Step 2: read how the call ended ---


def test_a_cut_reply_is_regenerated_once_with_more_room():
    api = FakeAPI([message(text="Our rental deposit is", stop_reason="max_tokens"), message(text="£100 per bike.")])
    assistant = make_assistant(api, max_tokens=300, retry_max_tokens=1500)  # not the defaults: they come from Config
    reply = assistant.reply("C-02", "Is there a deposit?")
    assert [request["max_tokens"] for request in api.requests] == [300, 1500]
    assert (reply.status, reply.text) == ("answered", "£100 per bike.")
    assert texts(api.requests[1]) == ["Is there a deposit?"], "the cut text is never sent back as a turn"


def test_a_reply_cut_twice_is_never_shown():
    api = FakeAPI(then=message(text="Our rental deposit is", stop_reason="max_tokens"))
    assistant = make_assistant(api)
    reply = assistant.reply("C-02", "Is there a deposit?")
    assert (reply.status, reply.reason) == ("cut_off", "max_tokens")
    assert reply.text == "", "a reply cut mid-sentence must not reach the customer"
    assert api.calls == 2
    assert assistant.history("C-02") == []


def test_a_refusal_is_declined_and_not_retried():
    api = FakeAPI(then=message(text="", stop_reason="refusal", refusal_category="cyber"))
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("declined", "refusal:cyber")
    assert api.calls == 1, "the same request gets the same refusal, at full price"


def test_a_refusal_without_a_category_is_unspecified():
    api = FakeAPI(then=message(text="", stop_reason="refusal", refusal_category=None))
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("declined", "refusal:unspecified")


def test_a_refusal_with_no_stop_details_at_all_is_unspecified():
    """The docs: stop_details can be absent. Reading `.category` on None would crash a reply the customer is waiting for."""
    api = FakeAPI(then=message(text="", stop_reason="refusal", refusal_details=False))
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("declined", "refusal:unspecified")
    assert api.calls == 1


@pytest.mark.parametrize("stop_reason", ["end_turn", "stop_sequence"])
def test_both_endings_that_carry_a_finished_text_are_answers(stop_reason):
    api = FakeAPI([message(text=PRICE_ANSWER, stop_reason=stop_reason)])
    assistant = make_assistant(api)
    assert assistant.reply("C-01", FIRST).status == "answered"
    assert assistant.history("C-01")[-1] == {"role": "assistant", "content": PRICE_ANSWER}


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_an_end_turn_with_no_text_is_not_a_blank_answer(text):
    """The API accepts it and the customer would see an empty bubble: a failure, kept out of the history."""
    api = FakeAPI(then=message(text=text))
    assistant = make_assistant(api)
    reply = assistant.reply("C-01", FIRST)
    assert (reply.status, reply.reason, reply.text) == ("failed", "empty_reply", "")
    assert assistant.history("C-01") == []


def test_history_returns_a_copy():
    api = FakeAPI([message(text=PRICE_ANSWER)])
    assistant = make_assistant(api)
    assistant.reply("C-01", FIRST)
    assistant.history("C-01").clear()
    assert len(assistant.history("C-01")) == 2, "the stored conversation is the assistant's, not the caller's"


def test_an_unexpected_stop_reason_is_never_shown():
    api = FakeAPI(then=message(text="Our deposit", stop_reason="model_context_window_exceeded"))
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("failed", "stop_reason:model_context_window_exceeded")
    assert reply.text == ""


# --- Step 3: one retry policy, the SDK's ---


def test_a_bad_request_is_not_retried():
    api = FakeAPI(then=bad_request())
    reply = make_assistant(api).reply("C-01", "")
    assert (reply.status, reply.reason) == ("failed", "bad_request")
    assert api.calls == 1, "a 400 fails the same way every time: retrying it only costs time"


def test_a_rate_limit_is_retried_by_the_sdk_only():
    api = FakeAPI(then=rate_limited())
    reply = make_assistant(api, max_retries=2).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("retry_later", "rate_limited")
    assert api.calls == 3, f"expected 1 call + 2 SDK retries, got {api.calls}: is your own loop stacked on the SDK's?"


def test_the_retry_budget_comes_from_the_config():
    api = FakeAPI(then=rate_limited())
    make_assistant(api, max_retries=0).reply("C-01", FIRST)
    assert api.calls == 1


def test_the_timeout_comes_from_the_config():
    assistant = make_assistant(FakeAPI(), timeout_s=12.5)
    assert assistant.client.timeout == 12.5, "the SDK's default is 10 minutes: far too long for a chat"


def test_an_overloaded_api_is_unavailable_after_the_sdk_retries():
    api = FakeAPI(then=overloaded())
    reply = make_assistant(api, max_retries=1).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("retry_later", "unavailable")
    assert api.calls == 2


def test_a_timeout_is_unavailable_too():
    api = FakeAPI(then=timeout())
    reply = make_assistant(api, max_retries=1).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("retry_later", "unavailable")
    assert api.calls == 2


@pytest.mark.parametrize("status", [408, 409])
def test_a_timeout_or_a_conflict_is_unavailable_not_a_bad_request(status):
    """The SDK retries these two; once it gives up, the request was not the problem."""
    api = FakeAPI(then=error(status, "request_timeout" if status == 408 else "conflict_error"))
    reply = make_assistant(api, max_retries=1).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("retry_later", "unavailable")
    assert api.calls == 2


@pytest.mark.parametrize("status", [401, 402, 403])
def test_a_key_a_bill_or_a_permission_is_not_a_bad_request(status):
    """Rewording the message will not fix a key, a bill or a permission: support needs to hear a different word."""
    api = FakeAPI(then=error(status, "authentication_error"))
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.reason) == ("failed", "auth_or_billing")
    assert api.calls == 1 and reply.request_id == "req_fake_1"


def test_the_sdk_retries_a_spend_limit_like_any_429_unless_the_api_says_otherwise():
    """What the SDK does by default (2.22.0, _should_retry: every 429 unless `x-should-retry: false`): the first message
    can cost 1 + max_retries calls. The assistant halts after that, and every later message makes no call at all."""
    api = FakeAPI(then=spend_limit_reached())
    assistant = make_assistant(api)  # the default Config: max_retries=2
    assert assistant.reply("C-01", FIRST).status == "halted"
    assert api.calls == 3
    assert assistant.reply("C-02", "Hello!").status == "halted"
    assert api.calls == 3, "halted: no call"


def test_a_spend_limit_halts_every_later_message_without_a_call():
    api = FakeAPI(then=spend_limit_reached())
    assistant = make_assistant(api, max_retries=0)
    first = assistant.reply("C-01", FIRST)
    second = assistant.reply("C-02", "Hello!")
    assert (first.status, first.reason) == ("halted", "spend_limit")
    assert (second.status, second.reason) == ("halted", "spend_limit")
    assert api.calls == 1, "nothing succeeds until someone raises the limit: stop calling"


# --- Step 4: leave a trace support can use ---


def test_the_request_id_is_kept_on_success_and_on_error():
    api = FakeAPI([message(), bad_request()])
    assistant = make_assistant(api)
    assert assistant.reply("C-01", FIRST).request_id == "req_fake_1"
    assert assistant.reply("C-01", "").request_id == "req_fake_2", "a failed call is the one support needs"


@pytest.mark.parametrize("failure, status", [
    (rate_limited(), "retry_later"), (overloaded(), "retry_later"), (spend_limit_reached(), "halted"),
    (bad_request(), "failed"),
])
def test_every_http_error_keeps_the_request_id(failure, status):
    api = FakeAPI(then=failure)
    reply = make_assistant(api, max_retries=0).reply("C-01", FIRST)
    assert reply.status == status and reply.request_id == "req_fake_1", reply


def test_the_id_of_the_call_that_failed_wins_over_the_one_before():
    """A reply cut by max_tokens and then met by an error: support needs the id of the error."""
    api = FakeAPI([message(stop_reason="max_tokens"), bad_request()])
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.status, reply.request_id) == ("failed", "req_fake_2")


def test_the_reply_names_the_model_and_every_request_carries_the_configured_effort():
    api = FakeAPI([message(text=PRICE_ANSWER)])
    reply = make_assistant(api, effort="medium").reply("C-01", FIRST)
    assert reply.model == SONNET
    assert api.requests[0]["output_config"] == {"effort": "medium"}


def test_tokens_and_cost_count_every_call_of_a_reply():
    api = FakeAPI([message(stop_reason="max_tokens", input_tokens=900, output_tokens=512),
                   message(input_tokens=900, output_tokens=180)])
    reply = make_assistant(api).reply("C-01", FIRST)
    assert (reply.input_tokens, reply.output_tokens) == (1800, 692), "the cut reply was paid for too"
    assert reply.cost_usd == pytest.approx((1800 * 2.00 + 692 * 10.00) / 1_000_000)


# --- Live check (optional, about 1 cent): uv run pytest -m live labs/lab-01-messages/starter ---


@pytest.mark.live
def test_live_the_assistant_remembers():
    assistant = DeskAssistant()
    first = assistant.reply("C-01", FIRST)
    second = assistant.reply("C-01", SECOND)
    assert first.status == "answered" and "45" in first.text, first
    assert second.status == "answered", second
    assert "brake" in second.text.lower() or "thursday" in second.text.lower(), second.text
    assert second.request_id and second.request_id.startswith("req_"), second
