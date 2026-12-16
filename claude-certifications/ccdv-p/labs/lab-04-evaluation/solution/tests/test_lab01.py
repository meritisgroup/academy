"""Lab 1 self-check: run `uv run pytest labs/lab-01-reliability/starter`.

Every test is offline: a fake API answers, and the real SDK client runs its own retry logic
against it. The tests read Config, Result and SupportAgent only, so your design is free.
Since lab 2, a fake reply that states a date cites a source: lab 2 holds back uncited ones.
"""

import pytest
from fakes import (
    FakeAPI,
    bad_request,
    cite,
    message,
    overloaded,
    rate_limited,
    spend_limit_reached,
    timeout,
)

from fernbrook.agent import SupportAgent
from fernbrook.config import Config
from fernbrook.data import tickets
from fernbrook.tools import Outbox

PRIMARY, FALLBACK = "claude-sonnet-5-5", "claude-haiku-5-5"
TICKET = tickets()["T-1001"]
OTHER_TICKET = tickets()["T-1002"]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_agent(api: FakeAPI, clock: Clock | None = None, **config):
    settings = {"primary_model": PRIMARY, "fallback_model": FALLBACK, **config}
    outbox = Outbox()
    agent = SupportAgent(
        client=api.client(), config=Config(**settings), outbox=outbox, sleep=lambda seconds: None, clock=clock or Clock()
    )
    return agent, outbox


def customer_replies(outbox: Outbox, ticket: dict) -> list[dict]:
    return [mail for mail in outbox.sent if mail["to"] == ticket["from"]]


# --- Step 0: the agent works on a good day (passes before you change anything) ---


def test_happy_path_replies_to_the_customer():
    api = FakeAPI([message(text="", stop_reason="tool_use", tool_uses=[("lookup_customer", {"account_id": "ACC-1001"})]),
                   message(text="Your shipment arrives on 19 December.\n\nFernbrook Support", citations=[cite("account/ACC-1001")])])
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert result.status == "replied"
    assert customer_replies(outbox, TICKET)[0]["body"].startswith("Your shipment arrives")
    assert api.calls == 2


# --- Step 1: one retry policy, and it is the SDK's ---


def test_a_client_error_is_not_retried():
    api = FakeAPI(then=bad_request())
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("failed", "client_error")
    assert api.calls == 1, "a 400 will fail the same way every time: retrying it only costs money"
    assert outbox.sent == []


def test_a_rate_limit_is_retried_by_the_sdk_only_then_deferred():
    api = FakeAPI(then=rate_limited())
    agent, outbox = make_agent(api, max_retries=2)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("deferred", "rate_limited")
    assert api.calls == 3, f"expected 1 call + 2 SDK retries, got {api.calls}: are you stacking your own loop on the SDK's?"
    assert set(api.models()) == {PRIMARY}, "a rate limit is backpressure: back off, don't switch models"


def test_the_retry_budget_comes_from_the_config():
    api = FakeAPI(then=rate_limited())
    agent, _ = make_agent(api, max_retries=0)
    agent.handle(TICKET)
    assert api.calls == 1


# --- Step 2: fall back to another model when the primary is unavailable ---


def test_an_overloaded_primary_falls_back_to_the_other_model():
    api = FakeAPI(then=lambda request: overloaded() if request["model"] == PRIMARY else message()(request))
    agent, outbox = make_agent(api, max_retries=2)
    result = agent.handle(TICKET)
    assert result.status == "replied"
    assert result.model == FALLBACK
    assert api.models() == [PRIMARY, PRIMARY, PRIMARY, FALLBACK]
    assert len(customer_replies(outbox, TICKET)) == 1


def test_a_timeout_falls_back_too():
    api = FakeAPI(then=lambda request: timeout() if request["model"] == PRIMARY else message()(request))
    agent, _ = make_agent(api, max_retries=1)
    result = agent.handle(TICKET)
    assert (result.status, result.model) == ("replied", FALLBACK)


def test_when_both_models_are_down_the_ticket_is_deferred():
    api = FakeAPI(then=overloaded())
    agent, outbox = make_agent(api, max_retries=1)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("deferred", "unavailable")
    assert api.models() == [PRIMARY, PRIMARY, FALLBACK, FALLBACK]
    assert outbox.sent == []


def test_a_spend_limit_halts_every_later_ticket_without_calling_the_api():
    api = FakeAPI(then=spend_limit_reached())
    agent, _ = make_agent(api)
    first = agent.handle(TICKET)
    calls_after_first = api.calls
    second = agent.handle(OTHER_TICKET)
    assert (first.status, first.reason) == ("halted", "spend_limit")
    assert second.status == "halted"
    assert api.calls == calls_after_first, "nothing will succeed until someone raises the limit"


# --- Step 3: read the stop reason before trusting the content ---


def test_a_truncated_reply_is_never_sent_and_is_retried_once_with_more_room():
    api = FakeAPI([message(text="Hello Lena, your shipm", stop_reason="max_tokens"),
                   message(text="Hello Lena, your shipment arrives on 19 December.\n\nFernbrook Support", citations=[cite("account/ACC-1001")])])
    agent, outbox = make_agent(api, max_tokens=1024, retry_max_tokens=4096)
    result = agent.handle(TICKET)
    assert result.status == "replied"
    assert [request["max_tokens"] for request in api.requests] == [1024, 4096]
    replies = customer_replies(outbox, TICKET)
    assert len(replies) == 1 and replies[0]["body"].endswith("Fernbrook Support")


def test_a_reply_truncated_twice_goes_to_a_human():
    api = FakeAPI(then=message(text="Hello Lena, your shipm", stop_reason="max_tokens"))
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("escalated", "truncated")
    assert api.calls == 2
    assert customer_replies(outbox, TICKET) == []


def test_a_refusal_goes_to_a_human_and_is_not_retried():
    api = FakeAPI(then=message(text="", stop_reason="refusal", refusal_category="cyber"))
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("escalated", "refusal:cyber")
    assert api.calls == 1, "retrying a refusal repeats it at full price"
    assert customer_replies(outbox, TICKET) == []


def test_a_full_context_window_goes_to_a_human():
    api = FakeAPI(then=message(text="Hello", stop_reason="model_context_window_exceeded"))
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("escalated", "context_window")
    assert customer_replies(outbox, TICKET) == []


def test_the_tool_loop_is_bounded():
    api = FakeAPI(then=message(text="", stop_reason="tool_use", tool_uses=[("search_kb", {"query": "delay"})]))
    agent, outbox = make_agent(api, max_turns=5)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("escalated", "turn_limit")
    assert api.calls == 5
    assert customer_replies(outbox, TICKET) == []


# --- Step 4: stop hammering an API that is down ---


def test_the_circuit_opens_after_repeated_outages():
    api = FakeAPI(then=overloaded())
    agent, _ = make_agent(api, max_retries=0, breaker_threshold=3)
    for _ in range(3):
        assert agent.handle(TICKET).reason == "unavailable"
    calls = api.calls
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("deferred", "circuit_open")
    assert api.calls == calls, "an open circuit answers without calling the API"


def test_the_circuit_lets_one_probe_through_after_the_cooldown():
    clock = Clock()
    api = FakeAPI(then=overloaded())
    agent, _ = make_agent(api, clock=clock, max_retries=0, breaker_threshold=3, breaker_cooldown_s=60)
    for _ in range(3):
        agent.handle(TICKET)
    assert agent.handle(TICKET).reason == "circuit_open"

    clock.now += 61
    api.then = message()
    assert agent.handle(TICKET).status == "replied"
    assert agent.handle(OTHER_TICKET).status == "replied"


def test_a_probe_that_fails_reopens_the_circuit():
    clock = Clock()
    api = FakeAPI(then=overloaded())
    agent, _ = make_agent(api, clock=clock, max_retries=0, breaker_threshold=3, breaker_cooldown_s=60)
    for _ in range(3):
        agent.handle(TICKET)
    clock.now += 61
    assert agent.handle(TICKET).reason == "unavailable"
    calls = api.calls
    assert agent.handle(TICKET).reason == "circuit_open"
    assert api.calls == calls


def test_the_breaker_counts_consecutive_outages_only():
    api = FakeAPI()
    agent, _ = make_agent(api, max_retries=0, breaker_threshold=3)
    for outage in (True, True, False, True):  # fail, fail, success, fail: never three in a row
        api.then = overloaded() if outage else message()
        agent.handle(TICKET)
    api.then = overloaded()
    calls = api.calls
    result = agent.handle(TICKET)
    assert result.reason == "unavailable", "the success in the middle must reset the count"
    assert api.calls > calls, "a closed circuit lets the call through"


def test_rate_limits_never_open_the_circuit():
    # A 429 is backpressure on us, not an outage of the service: the breaker counts unavailability only.
    api = FakeAPI(then=rate_limited())
    agent, _ = make_agent(api, max_retries=0, breaker_threshold=3)
    for _ in range(3):
        assert agent.handle(TICKET).reason == "rate_limited"
    calls = api.calls
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("deferred", "rate_limited")
    assert api.calls > calls, "the circuit stayed closed: the call went out and was rate limited again"


# --- Live check (optional, costs about 2 cents): uv run pytest -m live labs/lab-01-reliability/starter ---


@pytest.mark.live
def test_live_the_agent_answers_real_tickets():
    agent = SupportAgent()
    for ticket in (TICKET, OTHER_TICKET):
        result = agent.handle(ticket)
        assert result.status == "replied", result
        assert "Fernbrook Support" in result.reply
