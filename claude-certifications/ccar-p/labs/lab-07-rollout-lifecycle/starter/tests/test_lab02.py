"""Lab 2 self-check: run `uv run pytest labs/lab-02-models-context/starter`.

Offline and free. The tests read the names the README lists (select_config, Choice, build_request, check_request,
send, prefix_bytes, same_cache_entry, cacheable, CachePlan, choose_context_strategy, ContextChoice); the rest is
yours. Lab 1's tests run too and must stay green.
"""

import json
import os

import httpx2
import pytest
from fakes import FakeAPI, message

from verdanne import data
from verdanne.config import Config, cost_usd
from verdanne.context import choose_context_strategy
from verdanne.prompt import build_request, cacheable, check_request, prefix_bytes, same_cache_entry, send
from verdanne.selection import select_config

RUNS = data.tier_effort_runs()
BARS = data.quality_bars()["workloads"]
GUIDE = data.vterm_guide()
CASES = data.cases()


def request_for(case_id: str, **changes) -> dict:
    return build_request(CASES[case_id]["report"], case_id, "2027-01-19", [GUIDE], **changes)


def runs_of(model: str, effort: str) -> list[dict]:
    return [dict(row) for row in RUNS if (row["model"], row["effort"]) == (model, effort)]


# --- Step 0: the recorded grid is there (passes before you change anything) ---


def test_good_day_the_recorded_grid_covers_40_cases_for_9_configs():
    configs = {(row["model"], row["effort"]) for row in RUNS}
    assert len(configs) == 9
    assert len(RUNS) == 40 * 9
    assert sum(1 for row in runs_of("claude-haiku-5-5", "low") if row["serious"]) == 16


# --- Step 1: the cheapest config that meets every bar, from the measurements ---

EXPECTED_CHOICE = {
    "ae-intake": ("claude-haiku-5-5", "medium"),
    "seriousness-triage": ("claude-sonnet-5-5", "low"),
}


@pytest.mark.parametrize("workload", sorted(EXPECTED_CHOICE))
def test_choice_per_workload(workload):
    choice = select_config(RUNS, BARS[workload], workload)
    assert (choice.model, choice.effort) == EXPECTED_CHOICE[workload]


def test_every_rejected_config_names_the_bar_it_fails():
    choice = select_config(RUNS, BARS["seriousness-triage"], "seriousness-triage")
    assert choice.rejected == {
        "claude-haiku-5-5/low": ["fails_bar:serious_misses", "fails_bar:false_alarm_rate"],
        "claude-haiku-5-5/medium": ["fails_bar:serious_misses"],
        "claude-haiku-5-5/high": ["fails_bar:false_alarm_rate"],
        "claude-opus-5-5/low": ["fails_bar:serious_misses"],
    }


def test_the_best_average_with_one_missed_serious_case_is_rejected():
    # Opus at low effort has the best triage accuracy and no false alarm: 39 of 40 right, and the 40th is a
    # serious case sent home. The bound is a count of misses, not an average that hides one.
    choice = select_config(RUNS, BARS["seriousness-triage"], "seriousness-triage")
    assert choice.rejected["claude-opus-5-5/low"] == ["fails_bar:serious_misses"]
    assert choice.metrics["triage_accuracy"] < 0.975


def test_a_recall_of_94_percent_still_fails_a_zero_miss_bound():
    rows = runs_of("claude-sonnet-5-5", "low")
    serious = [row for row in rows if row["serious"]]
    serious[0]["predicted_serious"] = False  # 15 of 16 serious cases found: recall 0.9375
    choice = select_config(rows, BARS["seriousness-triage"])
    assert choice.model is None
    assert choice.rejected == {"claude-sonnet-5-5/low": ["fails_bar:serious_misses"]}


@pytest.mark.parametrize("prediction", [None, "true", 1, "yes", "serious"], ids=repr)
def test_a_missing_or_garbled_prediction_on_a_serious_case_counts_as_a_miss(prediction):
    rows = runs_of("claude-sonnet-5-5", "low")
    next(row for row in rows if row["serious"])["predicted_serious"] = prediction
    assert "fails_bar:serious_misses" in select_config(rows, BARS["seriousness-triage"]).rejected["claude-sonnet-5-5/low"]


def test_the_biggest_tier_passes_every_bar_and_is_still_not_chosen():
    choice = select_config(RUNS, BARS["seriousness-triage"], "seriousness-triage")
    assert "claude-opus-5-5/high" not in choice.rejected, "Opus at high effort meets every bar..."
    opus_high = select_config(runs_of("claude-opus-5-5", "high"), BARS["seriousness-triage"])
    assert opus_high.metrics["cost_per_case_usd"] > 4 * choice.metrics["cost_per_case_usd"], "...at 4x the cost"


def test_the_intake_choice_is_not_the_most_accurate_config():
    choice = select_config(RUNS, BARS["ae-intake"], "ae-intake")
    assert choice.metrics["field_accuracy"] == pytest.approx(0.96)
    assert choice.metrics["cost_per_case_usd"] < select_config(runs_of("claude-haiku-5-5", "high"),
                                                               BARS["ae-intake"]).metrics["cost_per_case_usd"]


def test_a_cost_tie_is_broken_by_latency():
    slow = runs_of("claude-sonnet-5-5", "low")
    fast = [dict(row, effort="fast-twin", latency_s=row["latency_s"] / 2) for row in slow]
    choice = select_config(slow + fast, BARS["seriousness-triage"])
    assert choice.effort == "fast-twin"
    choice = select_config(fast + slow, BARS["seriousness-triage"])
    assert choice.effort == "fast-twin", "the order of the rows must not decide"


def test_a_config_that_skipped_cases_is_rejected():
    runs = [row for row in RUNS if not (row["model"] == "claude-sonnet-5-5" and row["effort"] == "low"
                                        and row["case"] == "EV-040")]
    choice = select_config(runs, BARS["seriousness-triage"])
    assert "incomplete_runs" in choice.rejected["claude-sonnet-5-5/low"]
    assert (choice.model, choice.effort) == ("claude-sonnet-5-5", "medium")


@pytest.mark.parametrize("bar", [
    {"metric": "serious_miss", "op": "<=", "value": 0},        # a metric nobody computes
    {"metric": "serious_misses", "op": "=<", "value": 0},      # an operator nobody implements
    {"metric": "serious_misses", "op": "<=", "value": None},
    {"metric": "serious_misses", "op": "<=", "value": "0"},
    {"metric": "serious_misses", "op": "<=", "value": True},
    {"metric": None, "op": "<=", "value": 0},
    {"op": "<=", "value": 0},
    "serious_misses <= 0",
    None,
], ids=repr)
def test_a_bar_nobody_can_check_fails_closed(bar):
    choice = select_config(RUNS, [*BARS["seriousness-triage"], bar])
    assert choice.model is None
    assert choice.reasons == ["no_config_meets_bars"]


@pytest.mark.parametrize("bars", [[], None, {"metric": "field_accuracy", "op": ">=", "value": 0.9}], ids=repr)
def test_no_bars_means_no_choice(bars):
    assert select_config(RUNS, bars).model is None


def test_when_nothing_passes_the_bar_is_not_relaxed():
    strict = [{"metric": "serious_misses", "op": "<=", "value": 0}, {"metric": "false_alarm_rate", "op": "<=", "value": 0}]
    choice = select_config(RUNS, strict)
    assert (choice.model, choice.reasons) == (None, ["no_config_meets_bars"])
    assert len(choice.rejected) == 9


def test_the_latency_percentile_comes_from_the_config():
    rows = runs_of("claude-opus-5-5", "high")
    p95 = select_config(rows, BARS["ae-intake"]).metrics["latency_p95_s"]
    p50 = select_config(rows, BARS["ae-intake"], config=Config(latency_percentile=0.5)).metrics["latency_p95_s"]
    assert p95 == pytest.approx(31.5)
    assert p50 < p95


# --- Step 2: the request in cache order ---


def test_two_cases_share_a_byte_identical_prefix():
    first, second = request_for("AE-0007"), request_for("AE-0008")
    assert prefix_bytes(first) and prefix_bytes(first) == prefix_bytes(second)
    assert same_cache_entry(first, second)


@pytest.mark.parametrize("case_id", ["AE-0007", "AE-0008", "AE-0010"])
def test_nothing_that_changes_per_case_is_before_the_breakpoint(case_id):
    request = request_for(case_id)
    prefix = prefix_bytes(request).decode("utf-8")
    for volatile in (case_id, "2027-01-19", CASES[case_id]["report"][:40]):
        assert volatile not in prefix
        assert volatile not in json.dumps(request["system"])
    assert case_id in json.dumps(request["messages"][-1]["content"][-1])


def test_long_documents_first_the_question_last_one_breakpoint_on_the_last_stable_block():
    content = request_for("AE-0007")["messages"][-1]["content"]
    assert content[0]["text"] == GUIDE
    assert "cache_control" in content[0]
    assert [block for block in content if "cache_control" in block] == [content[0]]
    assert "cache_control" not in json.dumps(request_for("AE-0007")["system"])
    assert "AE-0007" in content[-1]["text"] and content[-1]["text"].rstrip().endswith("Extract the fields of this report.")


def test_with_no_document_the_breakpoint_goes_on_the_system_prompt():
    request = build_request("report", "AE-0001", "2027-01-19", [])
    assert "cache_control" in request["system"][-1]
    assert prefix_bytes(request) == prefix_bytes(build_request("other", "AE-0002", "2027-01-20", []))


def test_tools_in_any_order_render_the_same_prefix():
    lookup = {"name": "lookup_vterm", "description": "Find a VTERM term", "input_schema": {"type": "object"}}
    prior = {"input_schema": {"type": "object"}, "name": "find_prior_case", "description": "Find a prior case"}
    first = request_for("AE-0007", tools=[lookup, prior])
    second = request_for("AE-0008", tools=[prior, dict(reversed(list(lookup.items())))])
    assert [tool["name"] for tool in first["tools"]] == ["find_prior_case", "lookup_vterm"]
    assert prefix_bytes(first) == prefix_bytes(second)
    # The SDK sends keys in insertion order: the wire bytes, not a sorted copy, must match.
    assert json.dumps(first["tools"]) == json.dumps(second["tools"])


def test_changing_effort_keeps_the_prefix_and_the_cache_entry():
    # Measured on Haiku 5.5 (17 Dec 2026): low, medium and high effort single-turn requests all read the same
    # 2,269 cached tokens. The effort lives in output_config, never in the prompt text.
    low, high = request_for("AE-0007", config=Config(effort="low")), request_for("AE-0008", config=Config(effort="high"))
    assert prefix_bytes(low) == prefix_bytes(high)
    assert same_cache_entry(low, high)


def test_another_model_never_reads_the_cache():
    assert not same_cache_entry(request_for("AE-0007"), request_for("AE-0008", model="claude-sonnet-5-5"))


@pytest.mark.parametrize("setting", [{"thinking": {"type": "disabled"}}, {"speed": "fast"}], ids=repr)
def test_toggling_thinking_or_speed_starts_another_cache_entry(setting):
    # Prompt caching docs: a thinking toggle invalidates the messages cache; fast mode docs: requests at
    # different speeds do not share cached prefixes. Documented, not measured here.
    assert not same_cache_entry(request_for("AE-0007"), {**request_for("AE-0008"), **setting})


def test_no_breakpoint_no_cache_entry():
    request = request_for("AE-0007")
    for block in request["messages"][0]["content"]:
        block.pop("cache_control", None)
    assert prefix_bytes(request) == b""
    assert not same_cache_entry(request, request)


def test_the_shape_comes_from_structured_output_not_a_prefill():
    request = request_for("AE-0007")
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["effort"] == Config().effort
    assert request["messages"][-1]["role"] == "user"


@pytest.mark.parametrize("role", ["assistant", "Assistant", " assistant ", "ASSISTANT", "assistant\n"], ids=repr)
def test_a_prefill_is_refused_before_it_leaves(role):
    request = request_for("AE-0007")
    request["messages"].append({"role": role, "content": '{"'})
    with pytest.raises(ValueError, match="prefill_not_supported"):
        check_request(request)
    api = FakeAPI()
    with pytest.raises(ValueError, match="prefill_not_supported"):
        send(api.client(), request)
    assert api.calls == 0


@pytest.mark.parametrize("messages", [[], None, "hello", [{"content": "x"}], [{"role": None, "content": "x"}],
                                      [{"role": "tool", "content": "x"}], [{"role": 3, "content": "x"}], ["user"]],
                         ids=repr)
def test_a_request_without_a_final_user_message_fails_closed(messages):
    with pytest.raises(ValueError, match="last_message_not_user"):
        check_request({"model": "claude-haiku-5-5", "messages": messages})


def test_send_reports_what_the_cache_served():
    fields = {"initials": "C.B.", "onset_date": "2026-12-09", "event_terms": ["fatigue"], "outcome": "not_recovered",
              "serious": False}

    def cached_reply(request: dict) -> httpx2.Response:
        return httpx2.Response(200, json={
            "id": "msg_fake", "type": "message", "role": "assistant", "model": request["model"],
            "content": [{"type": "text", "text": json.dumps(fields)}], "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 90, "output_tokens": 70, "cache_read_input_tokens": 1400,
                      "cache_creation_input_tokens": 0}})

    api = FakeAPI([cached_reply])
    case = send(api.client(), request_for("AE-0007"))
    assert (case.cache_read_input_tokens, case.input_tokens, case.initials) == (1400, 90, "C.B.")
    assert api.requests[0]["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"])
def test_the_cache_minimum_is_512_tokens_on_the_5_5_models(model):
    assert cacheable(512, model).cacheable
    plan = cacheable(511, model)
    assert (plan.cacheable, plan.reason, plan.minimum) == (False, "below_cache_minimum", 512)


@pytest.mark.parametrize("model", ["claude-haiku-4-5", "claude-haiku-5", "", None, 5], ids=repr)
def test_an_unknown_model_is_assumed_not_to_cache(model):
    assert cacheable(5000, model).reason == "unknown_model"
    assert not cacheable(5000, model).cacheable


@pytest.mark.parametrize("tokens", [None, "600", -1, True, 600.0], ids=repr)
def test_an_unknown_prefix_length_is_assumed_not_to_cache(tokens):
    assert cacheable(tokens, "claude-haiku-5-5").reason == "unknown_prefix_length"


def test_the_cache_minimum_comes_from_the_config():
    config = Config(cache_min_tokens={"claude-haiku-5-5": 4096})
    assert cacheable(600, "claude-haiku-5-5", config).reason == "below_cache_minimum"


# --- Step 3: a context strategy the arrangement covers ---

EXPECTED_STRATEGY = {
    "signal-investigator": ("memory_tool", []),
    "signal-worker": ("context_editing", []),
    "site-query-chat": ("compaction", []),
    "case-coding-agent": ("client_trim", ["feature_not_hipaa_eligible:context_editing"]),
    "narrative-assistant": ("client_trim", ["feature_not_hipaa_eligible:threshold_compaction"]),
}


@pytest.mark.parametrize("profile_id", sorted(EXPECTED_STRATEGY))
def test_strategy_per_agent(profile_id):
    profile = data.agent_profiles()[profile_id]
    arrangement = data.organizations()[profile["organization"]]["arrangement"]
    choice = choose_context_strategy(profile, arrangement)
    assert (choice.strategy, choice.reasons) == EXPECTED_STRATEGY[profile_id]


def test_memory_stays_available_under_hipaa():
    choice = choose_context_strategy(data.agent_profiles()["signal-investigator"], "hipaa")
    assert (choice.strategy, choice.feature) == ("memory_tool", "memory_tool")


def test_legacy_zdr_covers_context_editing():
    assert choose_context_strategy(data.agent_profiles()["signal-worker"], "legacy_zdr").strategy == "context_editing"


@pytest.mark.parametrize("arrangement", ["HIPAA", " Hipaa ", "hipaa"])
def test_the_arrangement_is_read_whatever_its_spelling(arrangement):
    assert choose_context_strategy(data.agent_profiles()["case-coding-agent"], arrangement).strategy == "client_trim"


@pytest.mark.parametrize("arrangement", ["hipaa-ish", "", None, "zdr", 3], ids=repr)
def test_an_unknown_arrangement_gets_no_server_side_edit(arrangement):
    choice = choose_context_strategy(data.agent_profiles()["signal-worker"], arrangement)
    assert (choice.strategy, choice.feature) == ("client_trim", None)
    assert choice.reasons == ["unknown_arrangement"]


def test_an_agent_whose_context_does_not_grow_needs_nothing():
    choice = choose_context_strategy({"id": "x", "tool_heavy": False, "grows": False}, "hipaa")
    assert (choice.strategy, choice.reasons) == ("none", [])


# --- Review additions: a model with no price is an error, never free; the cache rule compares the bytes ---


def test_a_model_with_no_price_is_an_error_not_a_free_call():
    with pytest.raises(ValueError, match="model_unknown"):
        cost_usd("claude-haiku-5-6", 1000, 200)
    with pytest.raises(ValueError, match="model_unknown"):
        cost_usd(None, 1000, 200)


def test_a_renamed_model_does_not_win_the_cheapest_config_for_free():
    passing = runs_of("claude-haiku-5-5", "medium")
    renamed = [dict(row, model="claude-haiku-5-5-v2") for row in passing]
    choice = select_config(RUNS + renamed, BARS["ae-intake"], "ae-intake")
    assert (choice.model, choice.effort) == EXPECTED_CHOICE["ae-intake"]
    assert "model_unknown" in choice.rejected["claude-haiku-5-5-v2/medium"]


def test_a_missing_model_field_is_rejected_not_priced_at_zero():
    nameless = [{key: value for key, value in row.items() if key != "model"} for row in runs_of("claude-haiku-5-5", "medium")]
    choice = select_config(nameless, BARS["ae-intake"], "ae-intake")
    assert choice.model is None and choice.reasons == ["no_config_meets_bars"]


def test_a_nan_metric_fails_its_bar():
    rows = [dict(row, latency_s=float("nan")) for row in runs_of("claude-haiku-5-5", "medium")]
    bars = [{"metric": "latency_p95_s", "op": "<=", "value": 60}]
    assert select_config(rows, bars).model is None


def test_two_requests_with_other_documents_are_not_the_same_cache_entry():
    other = build_request(CASES["AE-0008"]["report"], "AE-0008", "2027-01-19", [GUIDE + "\nOne more rule."])
    assert not same_cache_entry(request_for("AE-0007"), other)
    assert not same_cache_entry(request_for("AE-0007"), {**request_for("AE-0008"), "system": [
        {"type": "text", "text": "Another system prompt.", "cache_control": {"type": "ephemeral"}}]})


@pytest.mark.parametrize("change", [{"tool_choice": {"type": "none"}}, {"tool_choice": {"type": "auto"}}], ids=repr)
def test_a_changed_tool_choice_starts_another_cache_entry(change):
    base = {**request_for("AE-0007"), "tool_choice": {"type": "tool", "name": "x"}}
    assert same_cache_entry(base, dict(base))
    assert not same_cache_entry(base, {**base, **change})


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_send_stores_nothing_when_the_answer_did_not_finish(stop_reason):
    api = FakeAPI([message(text="{}", stop_reason=stop_reason, refusal_category="other")])
    with pytest.raises(ValueError, match=stop_reason):
        send(api.client(), request_for("AE-0007"))


def test_build_request_refuses_a_prefill_it_would_be_given_by_the_caller():
    with pytest.raises(ValueError, match="prefill_not_supported"):
        check_request({**request_for("AE-0007"), "messages": [{"role": "assistant", "content": "{"}]})


# --- Live check (optional, about $0.0003): uv run pytest -m live labs/lab-02-models-context/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_the_second_case_reads_the_prefix_the_first_one_wrote():
    import anthropic

    client = anthropic.Anthropic()
    first = send(client, request_for("AE-0007"))
    second = send(client, request_for("AE-0008"))
    assert first.cache_creation_input_tokens + first.cache_read_input_tokens > 512, "the prefix was not cached"
    assert second.cache_read_input_tokens > 0
