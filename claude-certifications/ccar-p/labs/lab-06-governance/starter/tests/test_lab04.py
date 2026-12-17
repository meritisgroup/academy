"""Lab 4 self-check: run `uv run pytest labs/lab-04-capacity/starter`.

Offline and free. The tests read the names the README lists (RequestShape, Rates, shape_from,
burst_requests_per_minute, required_rates, effective_limits, binding_limit, recommended_limits, cache_hit_rate;
route, check_route, classify_error, Traffic, Halted; build_batch, join_results, screening_params, verdict); the
rest is yours. Labs 1 to 3's tests run too and must stay green.
"""

import json
import math
import os

import anthropic
import httpx2
import pytest
from fakes import (FakeAPI, bad_request, limit_error, org_spend_limit, overloaded, rate_limit, streamed, timeout,
                   tier_spend_cap, workspace_spend_limit)

from verdanne import data
from verdanne import batches
from verdanne.batches import build_batch, join_results, screening_params, submit_and_join, verdict
from verdanne.capacity import (RequestShape, binding_limit, burst_requests_per_minute, cache_hit_rate,
                               effective_limits, recommended_limits, required_rates, shape_from)
from verdanne.config import Config
from verdanne.router import Halted, Traffic, check_route, classify_error, route

PROFILE = data.traffic_profile()
DAY = PROFILE["audit_day"]
INTAKE = PROFILE["workspaces"]["pv-intake"]
TIER = PROFILE["tier_limits"]["build"]["claude-haiku-5-5"]
BATCH = PROFILE["literature_batch_w05"]


def shape(name: str = "ae-intake", **changes) -> RequestShape:
    return shape_from({**PROFILE["request_shapes"][name], **changes})


def intake_limits() -> dict:
    return effective_limits(TIER, INTAKE["limits"]["claude-haiku-5-5"])


# --- Step 0: the data is there (passes before you change anything) ---


def test_good_day_the_profile_and_the_batch_results_are_there():
    assert (DAY["reports"], DAY["window_hours"], DAY["burst_factor"]) == (2400, 8, 3)
    assert TIER == {"rpm": 10000, "itpm": 5000000, "otpm": 1000000}
    assert len(BATCH["custom_ids"]) == 12
    assert len(data.batch_results_text().splitlines()) == 13


# --- Step 1: the limit that binds first ---


def test_the_burst_minute_of_the_audit_day():
    assert burst_requests_per_minute(DAY) == 15
    assert burst_requests_per_minute({"reports": 70, "window_hours": 1}) == 2, "a part of a request is a request"


def test_what_the_burst_minute_asks_of_the_api():
    rates = required_rates(DAY, shape())
    assert (rates.rpm, rates.itpm, rates.otpm, rates.cache_read_tpm) == (15, 3901, 1500, 31514)


def test_cache_reads_do_not_count_against_itpm():
    rates = required_rates(DAY, shape())
    assert rates.itpm == 15 * 110 + 2251, "one cache write, then fourteen reads that ITPM does not count"
    assert rates.itpm < 15 * (2251 + 110) / 9


def test_output_is_sized_on_what_is_generated_not_on_max_tokens():
    assert required_rates(DAY, shape(max_tokens=64000)).otpm == required_rates(DAY, shape(max_tokens=256)).otpm == 1500


def test_requests_per_minute_bind_first_on_the_audit_day():
    binding = binding_limit(required_rates(DAY, shape()), intake_limits())
    assert binding.limiter == "rpm" and binding.reasons == ["binding:rpm"]
    assert binding.utilisation == pytest.approx({"rpm": 1.5, "itpm": 0.325, "otpm": 0.25}, abs=1e-3)
    assert binding.headroom == pytest.approx(-0.5)


def test_without_the_cache_input_tokens_bind_first():
    binding = binding_limit(required_rates(DAY, shape("ae-intake-uncached")), intake_limits())
    assert binding.limiter == "itpm"
    assert binding.utilisation["itpm"] == pytest.approx(35415 / 12000)


def test_hamids_sheet_is_what_you_get_by_counting_cache_reads_and_max_tokens():
    sheet = PROFILE["hamid_sheet"]
    average = {"reports": DAY["reports"], "window_hours": DAY["window_hours"], "burst_factor": 1}
    honest = required_rates(average, shape())
    assert sheet["itpm"] == 5 * (2251 + 110) and sheet["otpm"] == 5 * 1024
    assert honest.itpm < sheet["itpm"] / 3 and honest.otpm < sheet["otpm"] / 10


def test_each_workspace_builds_its_own_cache():
    one, three = required_rates(DAY, shape(), workspaces=1), required_rates(DAY, shape(), workspaces=3)
    assert three.itpm - one.itpm == 2 * 2251
    assert one.cache_read_tpm - three.cache_read_tpm == 2 * 2251


def test_a_prefix_that_is_never_read_counts_in_full():
    rates = required_rates(DAY, shape("ae-intake-uncached"))
    assert (rates.itpm, rates.cache_read_tpm) == (15 * 2361, 0)


def test_the_limit_that_applies_is_the_lower_of_workspace_and_organisation():
    assert intake_limits() == {"rpm": 10, "itpm": 12000, "otpm": 6000}
    assert effective_limits(TIER, {}) == TIER, "a workspace limit that is not set is the organisation's"
    assert effective_limits(TIER, {"rpm": 50000})["rpm"] == 10000, "the organisation's limit always applies"


@pytest.mark.parametrize("workspace", [{"rpm": None}, {"rpm": "50"}, {"rpm": -1}, {"rpm": True}, {"rpm": math.nan}],
                         ids=repr)
def test_a_garbled_workspace_limit_is_no_capacity(workspace):
    assert effective_limits(TIER, workspace)["rpm"] == 0


@pytest.mark.parametrize("limits", [{}, None, {"rpm": 10, "itpm": 12000}, {"rpm": 10, "itpm": 12000, "otpm": 0}],
                         ids=repr)
def test_a_missing_limit_binds_at_once(limits):
    binding = binding_limit(required_rates(DAY, shape()), limits)
    assert math.isinf(max(binding.utilisation.values())) and binding.headroom == -math.inf
    assert any(reason.startswith("limit_unknown:") for reason in binding.reasons)


def test_limits_to_set_leave_the_target_headroom():
    rates = required_rates(DAY, shape())
    assert recommended_limits(rates) == {"rpm": 22, "itpm": 5573, "otpm": 2143}
    assert recommended_limits(rates, Config(headroom_target=0.5)) == {"rpm": 30, "itpm": 7802, "otpm": 3000}


def test_the_night_backlog_loses_its_cache_when_split_over_three_workspaces():
    rate = PROFILE["night"]["reports"] / (PROFILE["night"]["window_hours"] * 60)
    assert cache_hit_rate(rate, 1) == pytest.approx(0.832, abs=1e-3)
    assert cache_hit_rate(rate, 3) == pytest.approx(0.449, abs=1e-3)
    assert cache_hit_rate(rate, 1, Config(cache_ttl_minutes=60)) > 0.999


@pytest.mark.parametrize("change", [{"uncached_input_tokens": -1}, {"expected_output_tokens": None},
                                    {"cached_prefix_tokens": "2251"}, {"max_tokens": True}, {"cached": "yes"},
                                    {"model": None}, {"uncached_input_tokens": math.inf}], ids=repr)
def test_a_garbled_shape_is_refused(change):
    with pytest.raises(ValueError, match="shape_invalid"):
        shape(**change)


@pytest.mark.parametrize("profile", [{"reports": 2400, "window_hours": 0, "burst_factor": 3},
                                     {"reports": None, "window_hours": 8}, {"reports": 2400, "window_hours": "8"},
                                     {"reports": 2400, "window_hours": 8, "burst_factor": 0.5}], ids=repr)
def test_a_garbled_profile_is_refused(profile):
    with pytest.raises(ValueError, match="profile_invalid"):
        burst_requests_per_minute(profile)


# --- Step 2: real-time or batch ---

EXPECTED_ROUTES = [
    ({"id": "ae-intake-backlog", "data_class": "phi", "deadline_hours": 10}, "messages_api", "verdanne-phi",
     ["phi_not_batchable"]),
    ({"id": "narrative-draft", "data_class": "phi", "deadline_hours": 48}, "messages_api", "verdanne-phi",
     ["phi_not_batchable"]),
    ({"id": "literature-screening-w05", "data_class": "public", "deadline_hours": 168, "requests": 12},
     "message_batches", "verdanne-general", ["deadline_allows_batch"]),
    ({"id": "signal-counts", "data_class": "pseudonymised", "deadline_hours": 24}, "message_batches",
     "verdanne-general", ["deadline_allows_batch"]),
    ({"id": "site-query", "data_class": "public", "deadline_hours": 0}, "messages_api", "verdanne-general",
     ["deadline_needs_realtime"]),
    ({"id": "lit-urgent", "data_class": "public", "deadline_hours": 23.5}, "messages_api", "verdanne-general",
     ["deadline_needs_realtime"]),
]


@pytest.mark.parametrize("job, surface, organization, reasons", EXPECTED_ROUTES, ids=lambda value: str(value)[:40])
def test_each_job_goes_where_its_data_and_deadline_allow(job, surface, organization, reasons):
    decision = route(job)
    assert (decision.surface, decision.organization, decision.reasons) == (surface, organization, reasons)


@pytest.mark.parametrize("data_class", ["PHI", " phi ", "Phi", "protected", "", None, 3, "public health"], ids=repr)
def test_anything_not_plainly_public_or_pseudonymised_is_phi_and_never_batched(data_class):
    decision = route({"id": "backlog", "data_class": data_class, "deadline_hours": 720})
    assert (decision.surface, decision.organization) == ("messages_api", "verdanne-phi")
    assert "phi_not_batchable" in decision.reasons


@pytest.mark.parametrize("deadline", [None, "168", -1, True, math.nan, math.inf, [168]], ids=repr)
def test_an_unknown_deadline_runs_now(deadline):
    decision = route({"id": "x", "data_class": "public", "deadline_hours": deadline})
    assert (decision.surface, decision.reasons) == ("messages_api", ["deadline_unknown"])


def test_a_job_that_is_not_a_job_is_treated_as_phi():
    for job in (None, "literature", []):
        assert route(job).organization == "verdanne-phi"


def test_a_large_job_needs_several_batches():
    job = {"id": "lit-archive", "data_class": "public", "deadline_hours": 168, "requests": 250_000}
    assert route(job).batches == 3
    assert route({**job, "requests": 100_000}).batches == 1


def test_batches_in_the_phi_organisation_are_refused_by_its_arrangement():
    assert check_route("message_batches", "verdanne-phi") == ["feature_not_hipaa_eligible:message_batches"]
    assert check_route("message_batches", "verdanne-general") == []
    assert check_route("messages_api", "verdanne-phi") == []
    assert check_route("message_batches", "verdanne-phi-2") == ["unknown_organization"]


# --- Step 3: the batch and its results ---


def sent_requests() -> list[dict]:
    return [{"custom_id": custom_id, "params": {"custom": custom_id}} for custom_id in BATCH["custom_ids"]]


def test_results_are_joined_by_custom_id_whatever_their_order():
    joined = join_results(sent_requests(), data.batch_results_text())
    assert sorted(joined.succeeded) == ["lit-w05-001", "lit-w05-002", "lit-w05-004", "lit-w05-006", "lit-w05-009",
                                        "lit-w05-010"]
    assert joined.succeeded["lit-w05-001"]["id"] == "msg_w05_001"
    assert verdict(joined.succeeded["lit-w05-010"]) == {
        "relevant": True, "reason": "Hepatic enzyme elevation in three patients on VRD-221."}


def test_only_what_can_succeed_on_a_second_try_is_resubmitted():
    joined = join_results(sent_requests(), data.batch_results_text())
    assert [request["custom_id"] for request in joined.resubmit] == [
        "lit-w05-003", "lit-w05-005", "lit-w05-008", "lit-w05-011", "lit-w05-012"]
    assert joined.resubmit[0] == {"custom_id": "lit-w05-003", "params": {"custom": "lit-w05-003"}}


def test_every_request_gets_a_reason():
    reasons = join_results(sent_requests(), data.batch_results_text()).reasons
    assert {custom_id: reasons[custom_id] for custom_id in ("lit-w05-003", "lit-w05-005", "lit-w05-007",
                                                             "lit-w05-011", "lit-w05-012")} == {
        "lit-w05-003": "resubmit:errored", "lit-w05-005": "resubmit:expired", "lit-w05-007": "fix_request",
        "lit-w05-011": "resubmit:missing", "lit-w05-012": "resubmit:missing"}
    assert reasons["lit-w04-019"] == "unexpected_result"


def test_a_duplicate_and_a_cut_line_are_noted():
    notes = join_results(sent_requests(), data.batch_results_text()).notes
    assert notes == ["duplicate_result:lit-w05-009", "unparsable_line:13"]


def line(custom_id: str, kind: str, **extra) -> dict:
    return {"custom_id": custom_id, "result": {"type": kind, **extra}}


SUCCESS = {"message": {"content": [{"type": "text", "text": '{"relevant": false, "reason": "-"}'}]}}


def test_a_canceled_request_is_reported_not_resubmitted():
    requests = [{"custom_id": "a", "params": {}}, {"custom_id": "b", "params": {}}]
    joined = join_results(requests, [line("a", "succeeded", **SUCCESS), line("b", "canceled")])
    assert (joined.reasons["b"], joined.resubmit) == ("canceled", [])


def test_a_success_is_never_resubmitted_even_when_a_failure_follows_it():
    requests = [{"custom_id": "a", "params": {}}]
    joined = join_results(requests, [line("a", "succeeded", **SUCCESS), line("a", "expired")])
    assert (joined.reasons["a"], joined.resubmit) == ("succeeded", [])
    joined = join_results(requests, [line("a", "expired"), line("a", "succeeded", **SUCCESS)])
    assert (joined.reasons["a"], joined.resubmit) == ("succeeded", [])


@pytest.mark.parametrize("result", [{"type": "succeeded"}, {"type": "succeeded", "message": "ok"},
                                    {"type": "pending"}, {"type": None}, None, "succeeded",
                                    {"type": "errored", "error": None}], ids=repr)
def test_a_result_nobody_can_use_is_resubmitted(result):
    joined = join_results([{"custom_id": "a", "params": {}}], [{"custom_id": "a", "result": result}])
    assert joined.reasons["a"].startswith("resubmit:") and joined.succeeded == {}


def test_a_server_error_is_resubmitted_and_an_invalid_request_is_fixed_first():
    errored = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    invalid = {"type": "error", "error": {"type": "invalid_request_error", "message": "bad"}}
    joined = join_results([{"custom_id": "a", "params": {}}, {"custom_id": "b", "params": {}}],
                          [line("a", "errored", error=errored), line("b", "errored", error=invalid)])
    assert joined.reasons == {"a": "resubmit:errored", "b": "fix_request"}


def screening_items(count: int = 2) -> list:
    return [(abstract["id"], screening_params(abstract)) for abstract in data.signal_data()["abstracts"][:count]]


def test_a_batch_carries_one_request_per_custom_id():
    batch = build_batch(BATCH["job"], screening_items())
    assert [request["custom_id"] for request in batch] == ["LIT-2026-041", "LIT-2026-057"]
    params = batch[0]["params"]
    assert params["output_config"]["format"]["type"] == "json_schema" and params["messages"][-1]["role"] == "user"


def test_a_phi_job_is_never_batched():
    with pytest.raises(ValueError, match="phi_not_batchable"):
        build_batch({"id": "ae-intake-backlog", "data_class": "phi", "deadline_hours": 30}, screening_items())
    with pytest.raises(ValueError, match="deadline_needs_realtime"):
        build_batch({"id": "x", "data_class": "public", "deadline_hours": 4}, screening_items())


@pytest.mark.parametrize("custom_id", ["AE 0007", "lit.w05.001", "lit/w05", "", "x" * 65, None, 7, "lit-w05-001\n",
                                       "lit\u2010w05", "\uff4c\uff49\uff54"], ids=repr)
def test_a_custom_id_the_api_would_refuse_is_refused_here(custom_id):
    params = screening_items(1)[0][1]
    with pytest.raises(ValueError, match="custom_id_invalid"):
        build_batch(BATCH["job"], [(custom_id, params)])


def test_a_custom_id_used_twice_is_refused():
    params = screening_items(1)[0][1]
    with pytest.raises(ValueError, match="custom_id_duplicate"):
        build_batch(BATCH["job"], [("lit-1", params), ("lit-1", params)])


@pytest.mark.parametrize("change, reason", [({"stream": True}, "param_not_batchable:stream"),
                                            ({"speed": "fast"}, "param_not_batchable:speed"),
                                            ({"messages": [{"role": "user", "content": "x"},
                                                           {"role": "assistant", "content": "{"}]},
                                             "prefill_not_supported")], ids=repr)
def test_a_request_the_batch_would_only_reject_at_the_end_is_refused_now(change, reason):
    params = {**screening_items(1)[0][1], **change}
    with pytest.raises(ValueError, match=reason):
        build_batch(BATCH["job"], [("lit-1", params)])


def test_a_batch_has_a_size_limit():
    params = screening_items(1)[0][1]
    with pytest.raises(ValueError, match="batch_too_large"):
        build_batch(BATCH["job"], [(f"lit-{index}", params) for index in range(4)], Config(batch_max_requests=3))
    with pytest.raises(ValueError, match="batch_empty"):
        build_batch(BATCH["job"], [])


# --- Step 4: errors that stop, errors that retry ---

REQUEST = {"model": "claude-haiku-5-5", "max_tokens": 256, "messages": [{"role": "user", "content": "Extract."}]}
QUICK = Config(retry_base_seconds=0)


def traffic(**apis: FakeAPI) -> tuple[Traffic, list]:
    waits = []
    organizations = {"pv-intake": "verdanne-phi", "pv-audit": "verdanne-phi", "lit-screening": "verdanne-general"}
    clients = {name.replace("_", "-"): api.client() for name, api in apis.items()}
    return Traffic(clients, organizations, QUICK, sleep=waits.append), waits


def test_a_good_day_stream_returns_the_message():
    api = FakeAPI([streamed('{"serious": false}')])
    sender, _ = traffic(pv_intake=api)
    message = sender.send("pv-intake", REQUEST)
    assert message.content[0].text == '{"serious": false}' and api.calls == 1
    assert api.requests[0]["stream"] is True


def test_the_tier_spend_cap_halts_the_organisation_after_one_call():
    intake, audit = FakeAPI(then=tier_spend_cap()), FakeAPI(then=streamed())
    sender, waits = traffic(pv_intake=intake, pv_audit=audit)
    with pytest.raises(Halted) as stopped:
        sender.send("pv-intake", REQUEST)
    assert (stopped.value.scope, stopped.value.reason) == ("organization", "spend_limit_halt")
    assert intake.calls == 1 and waits == [], "a spend cap is not retried, by us or by the SDK"
    with pytest.raises(Halted):
        sender.send("pv-audit", REQUEST)  # same organisation: nothing is sent
    assert audit.calls == 0


def test_a_spend_limit_you_set_on_the_organisation_halts_it():
    intake = FakeAPI(then=org_spend_limit())
    sender, _ = traffic(pv_intake=intake, pv_audit=FakeAPI(then=streamed()))
    with pytest.raises(Halted, match="spend_limit_halt"):
        sender.send("pv-intake", REQUEST)
    with pytest.raises(Halted):
        sender.send("pv-audit", REQUEST)
    assert intake.calls == 1


def test_a_workspace_spend_limit_halts_that_workspace_only():
    audit, intake = FakeAPI(then=workspace_spend_limit()), FakeAPI(then=streamed())
    sender, _ = traffic(pv_intake=intake, pv_audit=audit)
    with pytest.raises(Halted) as stopped:
        sender.send("pv-audit", REQUEST)
    assert (stopped.value.scope, stopped.value.reason) == ("workspace", "workspace_limit_halt")
    assert sender.send("pv-intake", REQUEST).content[0].text == '{"ok": true}'
    with pytest.raises(Halted):
        sender.send("pv-audit", REQUEST)
    assert (audit.calls, intake.calls) == (1, 1)


def test_another_organisation_keeps_running_after_a_spend_cap():
    sender, _ = traffic(pv_intake=FakeAPI(then=tier_spend_cap()), lit_screening=FakeAPI(then=streamed()))
    with pytest.raises(Halted):
        sender.send("pv-intake", REQUEST)
    assert sender.send("lit-screening", REQUEST).stop_reason == "end_turn"


def test_a_rate_limit_waits_what_retry_after_says_then_retries():
    api = FakeAPI([rate_limit("7"), streamed()])
    sender, waits = traffic(pv_intake=api)
    assert sender.send("pv-intake", REQUEST).stop_reason == "end_turn"
    assert api.calls == 2 and waits == [7.0]


def test_a_ramp_limit_is_retried_like_a_rate_limit():
    api = FakeAPI([rate_limit("2", "ramp_limit_exceeded"), streamed()])
    sender, waits = traffic(pv_intake=api)
    sender.send("pv-intake", REQUEST)
    assert api.calls == 2 and sender.events[0]["reason"] == "ramp_limit_retry"


def test_retries_stop_at_max_retries():
    api = FakeAPI(then=rate_limit("1"))
    sender, waits = traffic(pv_intake=api)
    with pytest.raises(anthropic.RateLimitError):
        sender.send("pv-intake", REQUEST)
    assert api.calls == 1 + QUICK.max_retries and len(waits) == QUICK.max_retries


def test_an_error_after_the_200_retries_the_whole_request():
    api = FakeAPI([streamed('{"serious": true}', error_type="overloaded_error"), streamed('{"serious": true}')])
    sender, _ = traffic(pv_intake=api)
    message = sender.send("pv-intake", REQUEST)
    assert message.content[0].text == '{"serious": true}' and api.calls == 2
    assert api.requests[1] == api.requests[0], "the same request again, not a continuation of half an answer"
    assert sender.events[0]["reason"] == "stream_error_retry"


def test_a_stream_that_keeps_failing_stops():
    api = FakeAPI(then=streamed(error_type="overloaded_error"))
    sender, _ = traffic(pv_intake=api)
    with pytest.raises(anthropic.APIStatusError):
        sender.send("pv-intake", REQUEST)
    assert api.calls == 1 + QUICK.max_retries


def test_an_invalid_request_is_not_retried():
    api = FakeAPI(then=bad_request())
    sender, _ = traffic(pv_intake=api)
    with pytest.raises(anthropic.BadRequestError):
        sender.send("pv-intake", REQUEST)
    assert api.calls == 1 and sender.halted_organizations == {} and sender.halted_workspaces == {}


def test_an_unknown_workspace_sends_nothing():
    api = FakeAPI(then=streamed())
    sender, _ = traffic(pv_intake=api)
    for workspace in ("pv-Intake", "pv-unknown", None, "lit-screening"):
        with pytest.raises(ValueError, match="unknown_workspace"):
            sender.send(workspace, REQUEST)
    assert api.calls == 0


def test_a_workspace_in_no_organisation_sends_nothing():
    api = FakeAPI(then=streamed())
    sender = Traffic({"pv-rogue": api.client()}, {"pv-intake": "verdanne-phi"}, QUICK, sleep=lambda _: None)
    with pytest.raises(ValueError, match="unknown_workspace"):
        sender.send("pv-rogue", REQUEST)
    assert api.calls == 0


def status_error(response: httpx2.Response) -> anthropic.APIStatusError:
    response.request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return FakeAPI().client()._make_status_error_from_response(response)


@pytest.mark.parametrize("response, expected", [
    (tier_spend_cap(), ("halt", "organization", "spend_limit_halt")),
    (org_spend_limit(), ("halt", "organization", "spend_limit_halt")),
    (workspace_spend_limit(), ("halt", "workspace", "workspace_limit_halt")),
    (rate_limit("3"), ("retry", "request", "rate_limit_retry")),
    (rate_limit("3", "ramp_limit_exceeded"), ("retry", "request", "ramp_limit_retry")),
    (rate_limit("3", "a_code_from_next_year"), ("retry", "request", "rate_limit_retry")),
    (overloaded(), ("retry", "request", "server_error_retry")),
    (bad_request(), ("fail", "request", "request_invalid")),
], ids=["tier cap", "org limit", "workspace limit", "rate", "ramp", "unknown code", "529", "400"])
def test_each_error_gets_its_action(response, expected):
    action = classify_error(status_error(response))
    assert (action.action, action.scope, action.reason) == expected


@pytest.mark.parametrize("message", ["you have reached your specified workspace API usage limits",
                                     "Invalid request: You have reached your specified workspace API usage limits",
                                     "max_tokens: You have reached your specified"], ids=repr)
def test_a_400_that_does_not_start_with_the_documented_words_is_not_a_limit(message):
    from fakes import limit_error
    action = classify_error(status_error(limit_error(400, "invalid_request_error", message)))
    assert (action.action, action.reason) == ("fail", "request_invalid")


@pytest.mark.parametrize("error", [None, ValueError("x"), "429", RuntimeError("enforced_spend_limit_reached")],
                         ids=repr)
def test_an_error_nobody_recognises_is_not_retried(error):
    assert (classify_error(error).action, classify_error(error).reason) == ("fail", "unknown_error")


def test_a_dropped_stream_is_retried():
    assert classify_error(httpx2.ReadError("connection reset")).reason == "stream_error_retry"


def test_the_retry_after_header_is_capped():
    api = FakeAPI([rate_limit("86400"), streamed()])
    sender, waits = traffic(pv_intake=api)
    sender.send("pv-intake", REQUEST)
    assert waits == [QUICK.retry_max_seconds]


# --- Review additions ---


@pytest.mark.parametrize("failure", [timeout, lambda: httpx2.ConnectError("refused"),
                                     lambda: httpx2.RemoteProtocolError("peer closed")], ids=["timeout", "connect", "protocol"])
def test_a_timeout_or_a_connection_error_is_retried_once_the_sdk_retries_are_off(failure):
    api = FakeAPI([failure(), streamed()])
    sender, waits = traffic(pv_intake=api)
    assert sender.send("pv-intake", REQUEST).stop_reason == "end_turn"
    assert api.calls == 2 and sender.events[0]["reason"] == "connection_error_retry" and len(waits) == 1


def test_a_connection_that_never_comes_back_stops_at_max_retries():
    api = FakeAPI(then=timeout())
    sender, waits = traffic(pv_intake=api)
    with pytest.raises(anthropic.APIConnectionError):
        sender.send("pv-intake", REQUEST)
    assert api.calls == 1 + QUICK.max_retries


@pytest.mark.parametrize("header", ["nan", "inf", "-5", "soon", ""], ids=repr)
def test_a_retry_after_that_is_not_a_usable_number_falls_back_to_the_backoff(header):
    api = FakeAPI([rate_limit(header), streamed()])
    sender, waits = traffic(pv_intake=api)
    sender.send("pv-intake", REQUEST)
    assert waits == [0.0] and api.calls == 2  # retry_base_seconds is 0 in QUICK


def test_without_a_retry_after_the_wait_doubles():
    no_header = limit_error(429, "rate_limit_error", "slow down")
    api = FakeAPI([no_header, no_header, streamed()])
    waits = []
    sender = Traffic({"pv-intake": api.client()}, {"pv-intake": "verdanne-phi"}, Config(retry_base_seconds=0.5),
                     sleep=waits.append)
    sender.send("pv-intake", REQUEST)
    assert waits == [0.5, 1.0]


def test_a_429_with_the_workspace_words_but_no_spend_code_is_retried_not_halted():
    response = limit_error(429, "rate_limit_error", "You have reached your specified workspace API usage limits",
                           headers={"retry-after": "3"})
    action = classify_error(status_error(response))
    assert (action.action, action.reason) == ("retry", "rate_limit_retry")


def test_a_400_carrying_the_spend_cap_code_is_a_bad_request_not_a_halt():
    response = limit_error(400, "invalid_request_error", "max_tokens is too large", "enforced_spend_limit_reached")
    assert classify_error(status_error(response)).reason == "request_invalid"


@pytest.mark.parametrize("status", [500, 502, 503, 529, 599])
def test_every_server_status_is_retried_including_a_plain_500(status):
    response = limit_error(status, "api_error", "Internal server error")
    assert classify_error(status_error(response)).reason == "server_error_retry"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413, 422, 499])
def test_every_other_client_status_fails(status):
    response = limit_error(status, "invalid_request_error", "no")
    assert classify_error(status_error(response)).reason == "request_invalid"


def test_the_halt_names_the_organisation_or_the_workspace():
    org_api, ws_api = FakeAPI([tier_spend_cap()]), FakeAPI([workspace_spend_limit()])
    sender, _ = traffic(pv_intake=org_api, lit_screening=ws_api)
    with pytest.raises(Halted) as organisation:
        sender.send("pv-intake", REQUEST)
    assert (organisation.value.scope, organisation.value.name) == ("organization", "verdanne-phi")
    with pytest.raises(Halted) as workspace:
        sender.send("lit-screening", REQUEST)
    assert (workspace.value.scope, workspace.value.name) == ("workspace", "lit-screening")


def test_a_phi_job_with_a_garbled_deadline_says_so_and_stays_in_the_phi_organisation():
    decision = route({"id": "x", "data_class": "phi", "deadline_hours": "soon"})
    assert (decision.organization, decision.reasons) == ("verdanne-phi", ["phi_not_batchable", "deadline_unknown"])


@pytest.mark.parametrize("requests_", ["250000", 0, -5, 2.5, True, None, float("nan")], ids=repr)
def test_a_garbled_request_count_is_flagged_not_silently_one_batch(requests_):
    decision = route({"id": "x", "data_class": "public", "deadline_hours": 48, "requests": requests_})
    assert "requests_unknown" in decision.reasons and decision.surface == "message_batches"


def test_an_absurd_deadline_does_not_crash_the_router():
    assert route({"id": "x", "data_class": "public", "deadline_hours": 10 ** 400}).reasons == ["deadline_unknown"]


def test_the_cold_burst_worst_case_writes_the_prefix_once_per_parallel_first_request():
    # 3,901 holds only if each workspace's first answer starts before the other requests are sent: a cache entry
    # is available after the first response begins. Fifteen parallel first requests each pay the write.
    best = required_rates(DAY, shape())
    worst = required_rates(DAY, shape(), parallel_writes=15)
    assert best.itpm == 3901 and worst.itpm == 15 * (2251 + 110) == 35415
    assert worst.cache_read_tpm == 0
    assert required_rates(DAY, shape(), parallel_writes=99).itpm == worst.itpm, "never more writes than requests"
    assert required_rates(DAY, shape(), workspaces=3).itpm == 15 * 110 + 3 * 2251


@pytest.mark.parametrize("workspaces", [0, -1, True, 1.5, "1", None], ids=repr)
def test_a_garbled_workspace_count_is_refused(workspaces):
    with pytest.raises(ValueError, match="workspaces_invalid"):
        required_rates(DAY, shape(), workspaces)
    with pytest.raises(ValueError, match="rate_invalid"):
        cache_hit_rate(1.0, workspaces)


@pytest.mark.parametrize("writes", [0, -1, True, 1.5, "1"], ids=repr)
def test_a_garbled_parallel_writes_is_refused(writes):
    with pytest.raises(ValueError, match="parallel_writes_invalid"):
        required_rates(DAY, shape(), parallel_writes=writes)


@pytest.mark.parametrize("rate", [-1, None, "1", True, math.nan, math.inf], ids=repr)
def test_a_garbled_arrival_rate_is_refused(rate):
    with pytest.raises(ValueError, match="rate_invalid"):
        cache_hit_rate(rate, 1)


@pytest.mark.parametrize("bad", [1.0, 1.5, -0.1, math.nan, math.inf, "0.3", None], ids=repr)
def test_a_headroom_target_that_cannot_be_met_is_refused(bad):
    with pytest.raises(ValueError, match="headroom_invalid"):
        recommended_limits(required_rates(DAY, shape()), Config(headroom_target=bad))


def test_the_burst_minute_is_not_rounded_the_wrong_way_on_a_huge_profile():
    with pytest.raises(ValueError, match="profile_invalid"):
        burst_requests_per_minute({"reports": 1e308, "window_hours": 1e-300})


# batches


def test_exactly_the_maximum_number_of_requests_is_accepted():
    params = screening_items(1)[0][1]
    assert len(build_batch(BATCH["job"], [(f"lit-{index}", params) for index in range(3)],
                           Config(batch_max_requests=3))) == 3


@pytest.mark.parametrize("params", [None, "x", [], 7], ids=repr)
def test_a_request_without_params_is_refused(params):
    with pytest.raises(ValueError, match="params_invalid:lit-1"):
        build_batch(BATCH["job"], [("lit-1", params)])


@pytest.mark.parametrize("max_tokens", [0, -1, True, None, "512", 1.5], ids=repr)
def test_a_max_tokens_the_batch_would_reject_is_refused_now(max_tokens):
    params = {**screening_items(1)[0][1], "max_tokens": max_tokens}
    with pytest.raises(ValueError, match="max_tokens_invalid:lit-1"):
        build_batch(BATCH["job"], [("lit-1", params)])


def test_a_batch_over_the_size_limit_is_refused(monkeypatch):
    monkeypatch.setattr(batches, "BATCH_MAX_BYTES", 500)
    with pytest.raises(ValueError, match="batch_too_large:bytes"):
        build_batch(BATCH["job"], screening_items(2))


def test_the_size_limit_is_256_megabytes():
    assert batches.BATCH_MAX_BYTES == 256 * 1024 * 1024


@pytest.mark.parametrize("requests_", ["x", None, {"params": {}}, [None], [{"params": {}}], [{"custom_id": 7}]], ids=repr)
def test_a_join_over_requests_nobody_could_have_sent_is_refused(requests_):
    with pytest.raises(ValueError):
        join_results(requests_, [])


def test_the_same_custom_id_twice_in_the_requests_is_refused():
    with pytest.raises(ValueError, match="requests_invalid"):
        join_results([{"custom_id": "a"}, {"custom_id": "a"}], [])


def test_a_result_line_with_no_custom_id_is_noted_not_filed_under_none():
    joined = join_results([{"custom_id": "a", "params": {}}], [{"result": {"type": "canceled"}}])
    assert joined.notes == ["unparsable_line:1"] and None not in joined.reasons and joined.reasons == {"a": "resubmit:missing"}


@pytest.mark.parametrize("text", ['{"relevant": "false", "reason": "-"}', '{"relevant": 0, "reason": "-"}',
                                  '{"relevant": null}', "[true]", "not json"], ids=repr)
def test_a_verdict_needs_a_real_boolean(text):
    assert verdict({"content": [{"type": "text", "text": text}]}) is None


@pytest.mark.parametrize("stop_reason, reason", [("max_tokens", "unusable:max_tokens"), ("refusal", "unusable:refusal")])
def test_a_succeeded_result_that_is_cut_or_refused_is_reported_not_lost(stop_reason, reason):
    cut = {"type": "succeeded", "message": {"stop_reason": stop_reason,
                                            "content": [{"type": "text", "text": '{"relevant": tr'}]}}
    requests = [{"custom_id": "a", "params": {}}, {"custom_id": "b", "params": {}}]
    joined = join_results(requests, [{"custom_id": "a", "result": cut}, line("b", "succeeded", **SUCCESS)])
    assert joined.reasons == {"a": reason, "b": "succeeded"}
    assert list(joined.succeeded) == ["b"] and list(joined.unusable) == ["a"] and joined.resubmit == []


def test_a_succeeded_result_with_no_text_is_unusable():
    empty = {"type": "succeeded", "message": {"stop_reason": "end_turn", "content": []}}
    joined = join_results([{"custom_id": "a", "params": {}}], [{"custom_id": "a", "result": empty}])
    assert joined.reasons == {"a": "unusable:no_answer"} and joined.succeeded == {}


def batch_api(statuses: list[str], result_lines: list[dict]) -> tuple[anthropic.Anthropic, list[str]]:
    seen, remaining = [], list(statuses)

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(f"{request.method} {request.url.path}")
        if request.url.path.endswith("/results"):
            body = "\n".join(json.dumps(item) for item in result_lines)
            return httpx2.Response(200, content=body.encode(), headers={"content-type": "application/binary"})
        status = remaining.pop(0) if len(remaining) > 1 else remaining[0]
        return httpx2.Response(200, json={
            "id": "msgbatch_fake", "type": "message_batch", "processing_status": status,
            "request_counts": {"processing": 0, "succeeded": 1, "errored": 0, "canceled": 0, "expired": 0},
            "created_at": "2026-12-17T10:00:00Z", "expires_at": "2026-12-18T10:00:00Z", "ended_at": None,
            "archive_at": None, "cancel_initiated_at": None,
            "results_url": "https://api.anthropic.com/v1/messages/batches/msgbatch_fake/results" if status == "ended" else None})

    client = anthropic.Anthropic(api_key="k", http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(handler)))
    return client, seen


def test_submit_and_join_polls_until_the_batch_ends_then_joins_by_custom_id():
    message = {"id": "m", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "stop_reason": "end_turn",
               "stop_sequence": None, "content": [{"type": "text", "text": '{"relevant": true, "reason": "r"}'}],
               "usage": {"input_tokens": 1, "output_tokens": 1}}
    results = [{"custom_id": "LIT-2026-041", "result": {"type": "succeeded", "message": message}}]
    client, seen = batch_api(["in_progress", "in_progress", "ended"], results)
    batch = build_batch(BATCH["job"], screening_items(2))
    batch_id, joined, seconds = submit_and_join(client, batch, poll_seconds=0)
    assert batch_id == "msgbatch_fake" and seconds >= 0
    assert seen[0] == "POST /v1/messages/batches" and seen.count("GET /v1/messages/batches/msgbatch_fake") == 3  # two polls, then the SDK looks up results_url
    assert seen[-1].endswith("/results")
    assert joined.reasons == {"LIT-2026-041": "succeeded", "LIT-2026-057": "resubmit:missing"}
    assert verdict(joined.succeeded["LIT-2026-041"]) == {"relevant": True, "reason": "r"}


def test_submit_and_join_gives_up_after_the_timeout():
    client, seen = batch_api(["in_progress"], [])
    with pytest.raises(TimeoutError, match="msgbatch_fake"):
        submit_and_join(client, build_batch(BATCH["job"], screening_items(1)), poll_seconds=0, timeout_seconds=0)
    assert not any(path.endswith("/results") for path in seen)


# --- Live check (optional, about $0.0001, 1 to 5 minutes): uv run pytest -m live labs/lab-04-capacity/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_a_two_request_screening_batch_ends_and_joins_by_custom_id():
    from verdanne.batches import submit_and_join

    batch = build_batch(BATCH["job"] | {"requests": 2}, screening_items(2))
    batch_id, joined, seconds = submit_and_join(anthropic.Anthropic(), batch, poll_seconds=10, timeout_seconds=900)
    assert sorted(joined.succeeded) == ["LIT-2026-041", "LIT-2026-057"], joined.reasons
    assert joined.resubmit == []
    assert verdict(joined.succeeded["LIT-2026-041"])["relevant"] is True
