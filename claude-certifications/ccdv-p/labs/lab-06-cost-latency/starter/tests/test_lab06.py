"""Lab 6 self-check: run `uv run pytest labs/lab-06-cost-latency/starter`.

Offline like the other labs. The fake API now also answers streamed requests (server-sent events) and plays the
Message Batches API. The tests read the requests your agent sends, the Result, config.cost_usd and usage_cost,
routing, economics and nightly; how you build them is up to you.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest
from fakes import FakeAPI, FakeBatches, batch_message, cite, message, overloaded, spend_limit_reached

from fernbrook.agent import SupportAgent
from fernbrook.config import Config, cost_usd, usage_cost
from fernbrook.data import thread, tickets
from fernbrook.economics import forecast, spend
from fernbrook.nightly import batch_requests, collect, load_escalations, submit, wait
from fernbrook.tools import Outbox

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
CITED = "Your shipment arrives on 19 December.\n\nFernbrook Support"


class Now:
    """A wall clock that moves a minute every time someone reads it."""

    def __init__(self):
        self.time = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.time += timedelta(minutes=1)
        return self.time


class Ticks:
    """A monotonic clock that moves half a second every time someone reads it."""

    def __init__(self):
        self.seconds = 0.0

    def __call__(self) -> float:
        self.seconds += 0.5
        return self.seconds


def make_agent(api: FakeAPI, screen: list | None = None, **config) -> SupportAgent:
    settings = {"primary_model": SONNET, "fallback_model": HAIKU, "rollout_percent": 100, "rollout_file": None, **config}
    return SupportAgent(client=api.client(), config=Config(**settings), outbox=Outbox(), now=Now(), clock=Ticks(),
                        on_text=screen.append if screen is not None else None)


def answer(text: str = CITED, source: str = "account/ACC-1001", **kwargs):
    return message(text=text, citations=[cite(source)], **kwargs)


def triage(route: str):
    return message(text=json.dumps({"route": route, "why": "simulated"}), model=HAIKU)


def prefix(request: dict) -> str:
    """The bytes that come before the first message, cache markers removed: what every ticket should share."""
    system = request["system"] if isinstance(request["system"], list) else [{"type": "text", "text": request["system"]}]
    system = [{key: value for key, value in block.items() if key != "cache_control"} for block in system]
    tools = [{key: value for key, value in tool.items() if key != "cache_control"} for tool in request["tools"]]
    return json.dumps({"model": request["model"], "tools": tools, "system": system}, sort_keys=True)


def markers(request: dict) -> int:
    return json.dumps(request).count('"cache_control"')


# --- Step 0: a ticket without cache activity costs what it did (passes before you change anything) ---


def test_a_ticket_without_cache_activity_costs_what_it_did():
    api = FakeAPI([answer(usage={"input_tokens": 1000, "output_tokens": 200})])
    result = make_agent(api).handle(tickets()["T-1001"])
    assert result.status == "replied"
    assert result.cost_usd == pytest.approx((1000 * 2.00 + 200 * 10.00) / 1e6)


# --- Step 1: a prompt cache that hits ---


def test_two_tickets_send_a_byte_identical_prefix():
    api = FakeAPI(then=answer())
    agent = make_agent(api)
    agent.handle(tickets()["T-1001"])
    agent.handle(tickets()["T-1002"])
    first, second = api.requests
    assert prefix(first) == prefix(second), (
        "tools and system must be the same bytes for every ticket of a prompt version: look for what changes per request")


def test_the_breakpoint_closes_the_stable_prefix_and_the_volatile_part_comes_after():
    api = FakeAPI(then=answer())
    make_agent(api).handle(tickets()["T-1001"])
    request = api.requests[0]
    assert isinstance(request["system"], list) and request["system"][-1].get("cache_control", {}).get("type") == "ephemeral", (
        "a breakpoint on the last system block caches tools + system for every ticket")
    assert request.get("cache_control", {}).get("type") == "ephemeral", "automatic caching for the growing conversation"
    assert markers(request) <= 4, "at most 4 breakpoints per request"
    assert "Current time" in json.dumps(request["messages"]), "the model still needs to know the time"
    assert "Current time" not in json.dumps(request["system"])


def test_cache_reads_and_writes_are_priced_per_model():
    # Sonnet 5.5: reads 0.05x input ($0.10/MTok), 5-minute writes 1.25x ($2.50/MTok)
    assert cost_usd(SONNET, 100, 200, cache_read=900, cache_write_5m=1000) == pytest.approx(
        (100 * 2.00 + 900 * 0.10 + 1000 * 2.50 + 200 * 10.00) / 1e6)
    # Haiku 5.5: reads 0.1x input, 1-hour writes 2x
    assert cost_usd(HAIKU, 100, 200, cache_read=900, cache_write_1h=1000) == pytest.approx(
        (100 * 0.10 + 900 * 0.01 + 1000 * 0.20 + 200 * 0.50) / 1e6)
    # Haiku 5.5 above 100K prompt tokens, cache included: the second rate card, on every token
    assert cost_usd(HAIKU, 1000, 200, cache_read=120_000) == pytest.approx(
        (1000 * 0.50 + 120_000 * 0.05 + 200 * 2.50) / 1e6)
    # The Batches API halves everything, cache included
    assert cost_usd(SONNET, 100, 200, cache_read=900, batch=True) == pytest.approx(
        (100 * 2.00 + 900 * 0.10 + 200 * 10.00) / 2e6)


def test_a_model_with_no_price_is_counted_at_zero_out_loud(caplog):
    with caplog.at_level("WARNING", logger="fernbrook"):
        assert cost_usd("claude-sonnet-9-9", 1000, 100) == 0.0
    assert "claude-sonnet-9-9" in caplog.text, "a typo in FERNBROOK_MODEL must not zero the bill in silence"


def test_the_agent_prices_the_cache_from_the_usage_it_receives():
    usage = {"input_tokens": 50, "output_tokens": 200, "cache_read_input_tokens": 850, "cache_creation_input_tokens": 300,
             "cache_creation": {"ephemeral_5m_input_tokens": 300, "ephemeral_1h_input_tokens": 0}}
    api = FakeAPI([answer(usage=usage)])
    result = make_agent(api).handle(tickets()["T-1001"])
    assert result.cache_read_input_tokens == 850
    assert result.cost_usd == pytest.approx((50 * 2.00 + 850 * 0.10 + 300 * 2.50 + 200 * 10.00) / 1e6)


# --- Step 2: route by complexity, cascade what fails, price per resolved ticket, batch what nobody waits for ---


def test_a_cheap_model_triages_with_structured_output_and_the_route_pins_model_and_effort():
    api = FakeAPI([triage("simple"), message(text="", stop_reason="tool_use", tool_uses=[("lookup_customer", {"account_id": "ACC-1001"})]),
                   answer()])
    result = make_agent(api, route_by_complexity=True, simple_route=(HAIKU, "low"), effort="medium").handle(tickets()["T-1001"])
    triage_request, *ticket_requests = api.requests
    assert triage_request["model"] == HAIKU
    assert triage_request["output_config"]["format"]["type"] == "json_schema", "a schema, not a forced tool call"
    assert (result.status, result.route) == ("replied", "simple")
    assert [(r["model"], r["output_config"]["effort"]) for r in ticket_requests] == [(HAIKU, "low")] * 2, (
        "every call of a simple ticket: the simple route's model and effort")


@pytest.mark.parametrize("verdict", [
    message(text="", stop_reason="refusal", refusal_category="cyber", model=HAIKU),
    message(text="simple, I think", model=HAIKU),
    overloaded(),
], ids=["refused", "not json", "overloaded"])
def test_a_triage_that_does_not_answer_cleanly_sends_the_ticket_to_the_strong_model(verdict):
    api = FakeAPI([verdict, answer()])
    result = make_agent(api, route_by_complexity=True, max_retries=0).handle(tickets()["T-1001"])
    assert (result.status, result.route) == ("replied", "complex")
    assert api.requests[-1]["model"] == SONNET


def test_a_failed_cheap_answer_cascades_and_the_ticket_pays_for_every_attempt():
    usage = {"input_tokens": 1000, "output_tokens": 100}
    api = FakeAPI([triage("simple"),
                   message(text="It arrives on 19 December.\n\nFernbrook Support", model=HAIKU, usage=usage),  # cites nothing
                   answer(usage=usage)])
    agent = make_agent(api, route_by_complexity=True)
    result = agent.handle(tickets()["T-1001"])
    assert (result.status, result.cascaded, result.model) == ("replied", True, SONNET)
    assert [request["model"] for request in api.requests] == [HAIKU, HAIKU, SONNET]
    triage_cost, cheap_attempt, strong_attempt = (1000 * 0.10 + 200 * 0.50) / 1e6, (1000 * 0.10 + 100 * 0.50) / 1e6, (1000 * 2.00 + 100 * 10.00) / 1e6
    assert result.cost_usd == pytest.approx(triage_cost + cheap_attempt + strong_attempt), (
        "triage, the failed attempt and the one that resolved it: all three are the ticket's cost")
    assert len(agent.outbox.sent) == 1, "the customer gets one reply"


def test_a_refusal_or_an_attempt_that_already_sent_something_is_not_cascaded():
    refused = FakeAPI([triage("simple"), message(text="", stop_reason="refusal", refusal_category="cyber", model=HAIKU)])
    result = make_agent(refused, route_by_complexity=True).handle(tickets()["T-1001"])
    assert (result.status, result.reason, refused.calls) == ("escalated", "refusal:cyber", 2), "a refusal is not a capability problem"

    mail = {"to": "claims@fernbrook.example", "subject": "Claim SHP-56100", "body": "Account ACC-1002, two boxes crushed."}
    sent = FakeAPI([triage("simple"), message(text="", stop_reason="tool_use", tool_uses=[("send_email", mail)], model=HAIKU),
                    message(text="A claim was opened on 16 December.\n\nFernbrook Support", model=HAIKU)])
    agent = make_agent(sent, route_by_complexity=True)
    result = agent.handle(tickets()["T-1002"])
    assert (result.status, result.reason, result.cascaded) == ("escalated", "ungrounded", False), (
        "a second attempt would send the claims team the same e-mail again")
    assert len(agent.outbox.sent) == 1


def test_the_strong_model_after_a_cascade_gets_its_own_tool_caps():
    lookup = ("lookup_customer", {"account_id": "ACC-1001"})
    api = FakeAPI([triage("simple"),
                   message(text="", stop_reason="tool_use", tool_uses=[lookup], model=HAIKU),
                   message(text="It arrives on 19 December.\n\nFernbrook Support", model=HAIKU),  # cites nothing: cascade
                   message(text="", stop_reason="tool_use", tool_uses=[lookup]),
                   answer()])
    agent = make_agent(api, route_by_complexity=True, prefetch=False,
                       tool_caps={"lookup_customer": 1, "search_kb": 4, "send_email": 2})
    result = agent.handle(tickets()["T-1001"])
    assert (result.status, result.cascaded) == ("replied", True)
    strong_lookup = api.requests[4]["messages"][-1]["content"][0]
    assert strong_lookup["is_error"] is False, f"the strong model was refused its lookup: {strong_lookup['content']}"
    assert [event["rule"] for event in agent.audit.events if event["tool"] == "lookup_customer"] == ["ok", "ok"]


def test_an_open_circuit_stops_the_triage_too():
    api = FakeAPI(then=overloaded())
    agent = make_agent(api, route_by_complexity=True, max_retries=0, breaker_threshold=1)
    assert agent.handle(tickets()["T-1001"]).reason == "unavailable"
    assert "json_schema" in json.dumps(api.requests[0]), "control: the triage is on, and its call opens the ticket"
    calls = api.calls
    result = agent.handle(tickets()["T-1001"])
    assert (result.status, result.reason) == ("deferred", "circuit_open")
    assert api.calls == calls, "an open circuit answers without calling the API, the triage included"


def test_a_spend_limit_reached_by_the_triage_halts_everything():
    api = FakeAPI(then=spend_limit_reached())
    agent = make_agent(api, route_by_complexity=True, max_retries=0)
    first = agent.handle(tickets()["T-1001"])
    assert (first.status, first.reason) == ("halted", "spend_limit")
    assert api.requests[0]["model"] == HAIKU, "control: the first call of the ticket is the triage"
    assert api.calls == 1, "the triage was the call that hit the limit: no second call for the ticket itself"
    second = agent.handle(tickets()["T-1002"])
    assert second.status == "halted" and api.calls == 1, "nothing will succeed until someone raises the limit"


def test_cost_per_resolved_ticket_and_the_monthly_forecast():
    week = spend([0.010, 0.012, 0.004, 0.030], resolved=3)  # the fourth was escalated: it is paid for all the same
    assert week.per_ticket == pytest.approx(0.014)
    assert week.per_resolved == pytest.approx(0.056 / 3)
    assert forecast(0.011, tickets_per_day=4000, days=30) == pytest.approx(1320.0)
    assert forecast(0.011, tickets_per_day=4000, days=30, nightly_usd=0.05) == pytest.approx(1321.5)


def summary_for(custom_id: str, params: dict) -> dict:
    return {"type": "succeeded", "message": batch_message(f"Summary of {custom_id}.\nNext step: call back.")}


def test_the_nightly_batch_matches_each_result_by_its_custom_id():
    escalations = load_escalations()
    batches = FakeBatches(summary_for, polls=3)
    client = batches.client()
    batch_id = submit(client, batch_requests(escalations, Config()))
    assert [item["custom_id"] for item in batches.submitted] == [item["ticket"]["id"] for item in escalations]
    assert all(item["params"]["model"] == HAIKU for item in batches.submitted)

    naps = []
    assert wait(client, batch_id, sleep=naps.append, interval_s=30) is True
    assert batches.retrievals >= 3 and len(naps) >= 2, "poll, sleeping between polls, until the batch has ended"

    digest = collect(client, batch_id, [item["ticket"]["id"] for item in escalations])
    assert set(digest.summaries) == {item["ticket"]["id"] for item in escalations}
    for ticket_id, summary in digest.summaries.items():
        assert summary.startswith(f"Summary of {ticket_id}."), "results arrive in any order: match them by custom_id"
    assert digest.cost_usd == pytest.approx(len(escalations) * (600 * 0.10 + 120 * 0.50) / 2e6), "batch prices: half"


def test_a_refusal_is_a_succeeded_result_and_failed_requests_are_resubmitted():
    outcomes = {
        "T-2104": {"type": "succeeded", "message": batch_message("", stop_reason="refusal")},
        "T-2105": {"type": "errored", "error": {"type": "error", "error": {"type": "api_error", "message": "simulated"}}},
        "T-2106": {"type": "expired"},
    }
    batches = FakeBatches(lambda custom_id, params: outcomes.get(custom_id) or summary_for(custom_id, params), polls=0)
    client = batches.client()
    escalations = load_escalations()
    batch_id = submit(client, batch_requests(escalations, Config()))
    digest = collect(client, batch_id, [item["ticket"]["id"] for item in escalations] + ["T-2199"])
    assert digest.for_human == {"T-2104": "refusal"}, "succeeded means the request ran, not that it summarised anything"
    assert sorted(digest.resubmit) == ["T-2105", "T-2106", "T-2199"], "errored, expired, and missing from the results"
    assert set(digest.summaries) == {"T-2101", "T-2102", "T-2103"}


def test_waiting_gives_up_without_cancelling():
    batches = FakeBatches(summary_for, polls=100)
    client = batches.client()
    batch_id = submit(client, batch_requests(load_escalations(), Config()))
    assert wait(client, batch_id, sleep=lambda seconds: None, interval_s=60, timeout_s=300) is False


# --- Step 3: stream to the screen, measure the first word ---


def test_the_reply_streams_to_the_agent_assist_screen_and_the_first_word_is_timed():
    screen: list[str] = []
    api = FakeAPI([message(text="", stop_reason="tool_use", tool_uses=[("lookup_customer", {"account_id": "ACC-1001"})]), answer()])
    result = make_agent(api, screen=screen).handle(tickets()["T-1001"])
    assert all(request.get("stream") is True for request in api.requests)
    assert "".join(screen) == result.reply == CITED
    assert len(screen) >= 2, "the screen gets the words as they come, not the reply at the end"
    assert 0 < result.first_text_s < result.latency_s


def test_the_first_call_already_has_the_account_record_and_the_matching_sections():
    api = FakeAPI([answer()])
    result = make_agent(api).handle(tickets()["T-1006"])
    first_message = api.requests[0]["messages"][0]["content"]
    first_message = first_message if isinstance(first_message, list) else [{"type": "text", "text": first_message}]
    sources = [block["source"] for block in first_message if block["type"] == "search_result"]
    assert "account/ACC-1005" in sources, "the application knows the account: no round trip to look it up"
    assert any(source.startswith("kb/customs-holds") for source in sources), "nor to search for the obvious section"
    assert all(block.get("citations") == {"enabled": True} for block in first_message if block["type"] == "search_result"), (
        "prefetched sources stay citable: lab 2's gate still needs citations")
    assert (result.status, api.calls) == ("replied", 1)
    assert "customs-holds" in result.kb_articles


def test_the_prefetch_goes_through_the_policy_and_counts_against_the_caps():
    agent = make_agent(FakeAPI([answer()]))
    agent.handle(tickets()["T-1001"])
    assert [(event["tool"], event["decision"]) for event in agent.audit.events if event["tool"] != "reply"] == [
        ("lookup_customer", "allow"), ("search_kb", "allow")], "reading an account is an audit event, whoever asks"

    api = FakeAPI([message(text="", stop_reason="tool_use", tool_uses=[("lookup_customer", {"account_id": "ACC-1001"})]), answer()])
    make_agent(api, tool_caps={"lookup_customer": 1, "search_kb": 4, "send_email": 2}).handle(tickets()["T-1001"])
    assert api.requests[1]["messages"][-1]["content"][0]["is_error"] is True, "the prefetch used the ticket's one lookup"


def test_a_streamed_draft_that_the_gate_holds_back_never_reaches_the_customer():
    screen: list[str] = []
    api = FakeAPI([message(text="It arrives tomorrow and we will add a credit.\n\nFernbrook Support")])
    agent = make_agent(api, screen=screen)
    result = agent.handle(tickets()["T-1001"])
    assert "".join(screen).startswith("It arrives tomorrow"), "the support agent saw the draft being written"
    assert (result.status, result.reason) == ("escalated", "ungrounded")
    assert agent.outbox.sent == [], "the screen is internal; the customer only gets what the gates let through"


# --- Step 4: long threads, server-side context editing ---


def test_a_follow_up_clears_old_tool_results_on_the_server_and_keeps_the_cached_prefix():
    first, second = thread("TH-3001")[:2]
    api = FakeAPI([message(text="", stop_reason="tool_use", tool_uses=[("search_kb", {"query": "customs hold"})]), answer(),
                   answer(context_management={"applied_edits": [
                       {"type": "clear_tool_uses_20250919", "cleared_tool_uses": 1, "cleared_input_tokens": 1200}]})])
    agent = make_agent(api, clear_tool_results_at=20_000, keep_tool_uses=2, clear_at_least=4_000)
    opening = agent.handle(first)
    follow_up = agent.handle(second, opening.transcript)

    request = api.requests[-1]
    assert len(request["messages"]) == len(opening.transcript) + 1 == 5, "the thread so far, then the new message"
    assert request["messages"][0] == api.requests[0]["messages"][0] and second["body"] in json.dumps(request["messages"][-1])
    assert '"search_result"' not in json.dumps(request["messages"][-1]), (
        "no prefetch on a follow-up: context editing clears tool results, not sources pasted into user messages")
    assert "context_management" in request, "long threads: let the server clear old tool results"
    edit = request["context_management"]["edits"][0]
    assert edit["type"] == "clear_tool_uses_20250919"
    assert (edit["trigger"]["value"], edit["keep"]["value"], edit["clear_at_least"]["value"]) == (20_000, 2, 4_000)
    assert "context-management-2025-06-27" in api.headers[-1].get("anthropic-beta", "")
    assert request["system"][-1]["cache_control"], "edits touch messages only: the tools + system cache survives them"
    assert follow_up.cleared_input_tokens == 1200


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-06-cost-latency/starter ---


@pytest.mark.live
def test_live_the_second_ticket_reads_the_cache_and_the_reply_streams():
    screen: list[str] = []
    agent = SupportAgent(config=Config(rollout_percent=100, rollout_file=None), on_text=screen.append)
    first, second = agent.handle(tickets()["T-1003"]), agent.handle(tickets()["T-1001"])
    for result in (first, second):
        print(result.status, result.llm_calls, result.cache_read_input_tokens, result.cache_creation_input_tokens,
              result.input_tokens, f"${result.cost_usd:.4f}", f"{result.first_text_s:.1f} s / {result.latency_s:.1f} s")
    assert second.cache_read_input_tokens > 0, "a silent invalidator is still at work"
    assert screen and 0 < second.first_text_s < second.latency_s
