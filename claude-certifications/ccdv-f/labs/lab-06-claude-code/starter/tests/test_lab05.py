"""Lab 5 self-check: run `uv run pytest labs/lab-05-cost/starter`.

Every test is offline: a fake API reports the cache fields, serves a streamed reply (server-sent events) and the
Message Batches endpoints, and the real SDK client talks to it. The tests read cost_of, monthly_forecast,
choose_model, build_cached_request, Nightly, DeskAssistant.stream_reply, the four callers' cost_usd and the data.
"""

import json
import random
from datetime import datetime

import pytest
from fakes import FakeAPI, FakeBatchAPI, message, message_body, overloaded, streamed

from larkspur.assistant import DeskAssistant
from larkspur.booking import ApprovalQueue, BookingAssistant, Ledger, Session
from larkspur.config import Config
from larkspur.cost import choose_model, cost_of, monthly_forecast
from larkspur.data import inbox, model_results, policies
from larkspur.nightly import Nightly
from larkspur.prompting import SYSTEM_V2, PolicyModel, build_cached_request, build_request
from larkspur.triage import Triager

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
MONDAY = datetime(2027, 3, 22, 9, 14, 7)  # Odile reads the bill
TUESDAY = datetime(2027, 3, 23, 16, 2, 51)
# One policy answer, as measured live on 17 Dec 2026 (Sonnet 5.5): the first call writes the cache, the next reads it.
WRITE = {"input_tokens": 42, "cache_creation_input_tokens": 3507, "cache_read_input_tokens": 0, "output_tokens": 87}
READ = {"input_tokens": 46, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 3507, "output_tokens": 91}


def run(callable_, *args, **kwargs):
    """Calls the code under test; a crash is a failed check, not an error of the test."""
    try:
        return callable_(*args, **kwargs)
    except NotImplementedError:
        raise
    except Exception as exc:
        raise AssertionError(f"crashed: {exc!r}") from exc


def texts(request: dict) -> str:
    """Every text of a request, system first, in order."""
    system = request["system"] if isinstance(request["system"], str) else "".join(b["text"] for b in request["system"])
    parts = [system]
    for turn in request["messages"]:
        content = turn["content"]
        parts += [content] if isinstance(content, str) else [block["text"] for block in content]
    return "\n".join(parts)


def breakpoints(value) -> list:
    """Every cache_control in a request, wherever it is."""
    if isinstance(value, dict):
        own = [value["cache_control"]] if "cache_control" in value else []
        return own + [m for v in value.values() for m in breakpoints(v)]
    if isinstance(value, list):
        return [m for v in value for m in breakpoints(v)]
    return []


def cached_prefix(request: dict) -> str:
    """The bytes up to and including the block that carries the cache breakpoint (tools, system, messages)."""
    blocks = request["messages"][0]["content"]
    assert isinstance(blocks, list), "the user turn is a list of blocks, so that one of them can carry the breakpoint"
    marked = [index for index, block in enumerate(blocks) if "cache_control" in block]
    assert marked, "no cache_control on any block of the user turn"
    return json.dumps([request.get("tools"), request["system"], blocks[: marked[0] + 1]], ensure_ascii=False)


# --- Step 0: Hugo's request and the recorded comparison (passes before you change anything) ---


def test_good_day_hugos_request_sends_every_policy_and_the_comparison_is_recorded():
    request = build_cached_request("Are you open on Saturday afternoon?", MONDAY)
    for text in policies().values():
        assert text in texts(request)
    tasks = model_results()["tasks"]
    assert set(tasks) == {"policy_answers", "triage"}
    assert all(set(by_model) == {SONNET, HAIKU} for by_model in tasks.values())


# --- Step 1: count every input field ---


def test_a_cost_counts_the_cache_write():
    """input_tokens is what follows the breakpoint: 42 tokens. The 3,507 written to the cache cost 1.25x the input."""
    assert run(cost_of, WRITE, SONNET) == pytest.approx((42 * 2.00 + 3507 * 2.00 * 1.25 + 87 * 10.00) / 1_000_000)


def test_a_cost_counts_the_cache_read():
    assert run(cost_of, READ, SONNET) == pytest.approx((46 * 2.00 + 3507 * 0.10 + 91 * 10.00) / 1_000_000)


@pytest.mark.parametrize("model, per_million", [(SONNET, 0.10), (HAIKU, 0.01), ("claude-opus-5-5", 0.20)])
def test_a_cache_hit_has_its_own_price_per_model(model, per_million):
    """0.05x the input price on Sonnet 5.5 and Opus 5.5, 0.1x on Haiku 5.5 (pricing page, 17 Dec 2026)."""
    usage = {"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "output_tokens": 0}
    assert run(cost_of, usage, model) == pytest.approx(per_million)


def test_a_one_hour_write_costs_twice_the_input_price():
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 2000,
             "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 1000}}
    assert run(cost_of, usage, SONNET) == pytest.approx((1000 * 1.25 + 1000 * 2.0) * 2.00 / 1_000_000)


def test_absent_cache_fields_count_zero():
    usage = {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": None,
             "cache_read_input_tokens": None, "cache_creation": None}
    assert run(cost_of, usage, HAIKU) == pytest.approx((1000 * 0.10 + 100 * 0.50) / 1_000_000)


def test_a_batch_costs_half():
    assert run(cost_of, WRITE, SONNET, batch=True) == pytest.approx(run(cost_of, WRITE, SONNET) / 2)


@pytest.mark.parametrize("model", ["claude-sonnet-5", "Claude-Sonnet-5-5", "claude-sonnet-5-5 ", ""])
def test_a_model_without_a_price_is_an_error_not_a_free_call(model):
    with pytest.raises(ValueError):
        cost_of(READ, model)


@pytest.mark.parametrize("model, prices", [(SONNET, (2.00, 10.00, 0.10)), (HAIKU, (0.10, 0.50, 0.01)),
                                            ("claude-opus-5-5", (4.00, 20.00, 0.20))])
def test_every_price_of_every_model_is_used(model, prices):
    """Input, output, cache read, and the two writes (1.25x and 2x the input price): one field at a time."""
    price_in, price_out, price_read = prices
    one = {"input_tokens": 0, "output_tokens": 0}
    assert run(cost_of, {**one, "input_tokens": 1_000_000}, model) == pytest.approx(price_in)
    assert run(cost_of, {**one, "output_tokens": 1_000_000}, model) == pytest.approx(price_out)
    assert run(cost_of, {**one, "cache_read_input_tokens": 1_000_000}, model) == pytest.approx(price_read)
    assert run(cost_of, {**one, "cache_creation_input_tokens": 1_000_000}, model) == pytest.approx(price_in * 1.25)
    split = {"cache_creation_input_tokens": 1_000_000,
             "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 1_000_000}}
    assert run(cost_of, {**one, **split}, model) == pytest.approx(price_in * 2)


def test_a_write_split_of_zeros_does_not_hide_the_write():
    """The split is all zero but the total says 3,507 tokens were written: price the total, never 0."""
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 3507,
             "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0}}
    assert run(cost_of, usage, SONNET) == pytest.approx(3507 * 2.00 * 1.25 / 1_000_000)


def test_a_one_hour_write_in_a_batch_is_half_of_twice_the_price():
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 1000,
             "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 1000}}
    assert run(cost_of, usage, SONNET, batch=True) == pytest.approx(1000 * 2.0 * 2.00 * 0.5 / 1_000_000)


def _ask_desk(api):
    return DeskAssistant(client=api.client(), config=Config(model=SONNET)).reply("C-01", "How much is a brake service?")


def _ask_policies(api):
    model = PolicyModel(client=api.client(), config=Config(model=SONNET))
    model(build_cached_request("How much is a brake service?", MONDAY))
    return model


def _ask_triage(api):
    return Triager(client=api.client(), config=Config(model=SONNET)).triage(inbox()[0])


def _ask_booking(api):
    assistant = BookingAssistant(client=api.client(), config=Config(model=SONNET), ledger=Ledger.from_data(),
                                 approvals=ApprovalQueue())
    return assistant.book(Session("LC-2041", MONDAY), "When are you open?")


def _ask_stream(api):
    return DeskAssistant(client=api.client(), config=Config(model=SONNET)).stream_reply("C-01", "Hello")


@pytest.mark.parametrize("ask", [_ask_desk, _ask_policies, _ask_triage, _ask_booking])
def test_every_cost_the_package_reports_includes_the_cache(ask):
    """Hugo's dashboard added up these cost_usd fields: input_tokens and output only."""
    api = FakeAPI([message(text='{"category": "repair", "urgency": "whenever", "bike_id": null, "summary": "x"}',
                           input_tokens=42, output_tokens=87, cache_creation_input_tokens=3507)])
    reported = run(ask, api).cost_usd
    assert reported == pytest.approx((42 * 2.00 + 3507 * 2.00 * 1.25 + 87 * 10.00) / 1_000_000)


def test_a_streamed_reply_reports_the_cache_read_too():
    api = FakeAPI([streamed("Hello!", input_tokens=46, output_tokens=91, cache_read_input_tokens=3507)])
    assert run(_ask_stream, api).cost_usd == pytest.approx((46 * 2.00 + 3507 * 0.10 + 91 * 10.00) / 1_000_000)


def test_the_monthly_forecast_is_the_mean_cost_times_the_volume():
    assert run(monthly_forecast, [0.0097, 0.0014, 0.0014], 200) == pytest.approx(0.0125 / 3 * 200 * 30)
    assert run(monthly_forecast, [0.002], 10, days=28) == pytest.approx(0.002 * 10 * 28)
    with pytest.raises(ValueError):
        monthly_forecast([], 200)


# --- Step 2: the cheapest model that passes ---


def run_of(slices: dict, cost_usd: float, cases: int = 10) -> dict:
    return {"slices": slices, "cases": cases, "cost_usd": cost_usd}


def test_the_cheapest_model_that_passes_every_slice_is_chosen():
    results = {"answers": {SONNET: run_of({"a": [10, 10], "b": [6, 6]}, 0.020),  # listed first, and dearer
                           HAIKU: run_of({"a": [9, 10], "b": [6, 6]}, 0.002)}}
    assert run(choose_model, results, 0.9) == {"answers": HAIKU}


def test_a_cheaper_model_that_fails_one_slice_is_not_chosen():
    results = {"answers": {HAIKU: run_of({"a": [10, 10], "b": [4, 6]}, 0.002),
                           SONNET: run_of({"a": [10, 10], "b": [6, 6]}, 0.020)}}
    assert run(choose_model, results, 0.9) == {"answers": SONNET}


def test_the_cost_compared_is_per_case():
    """A run of 30 cases for $0.03 is cheaper per answer than a run of 10 for $0.02."""
    results = {"answers": {SONNET: run_of({"a": [10, 10]}, 0.020, cases=10), HAIKU: run_of({"a": [30, 30]}, 0.030, cases=30)}}
    assert run(choose_model, results, 0.9) == {"answers": HAIKU}


@pytest.mark.parametrize("cheap_slices", [{"a": [10, 10], "b": [0, 0]}, {"a": [10, 10]}, {"a": [10, 10], "b": [0, 6]}])
def test_an_empty_or_missing_slice_does_not_pass(cheap_slices):
    results = {"answers": {HAIKU: run_of(cheap_slices, 0.002), SONNET: run_of({"a": [10, 10], "b": [6, 6]}, 0.020)}}
    assert run(choose_model, results, 0.9) == {"answers": SONNET}


def test_a_task_with_no_slice_passes_nothing():
    """"Every slice passes" is true of no slice at all: with nothing measured, nothing is chosen."""
    results = {"answers": {HAIKU: run_of({}, 0.002), SONNET: run_of({}, 0.020)}}
    assert run(choose_model, results, 0.8) == {"answers": None}
    assert run(choose_model, {"answers": {}}, 0.8) == {"answers": None}


@pytest.mark.parametrize("slices", [{"a": [12, 10]}, {"a": [-1, 10]}, {"a": [1, -10]}])
def test_numbers_that_are_not_counts_are_an_error_not_a_pass(slices):
    with pytest.raises(ValueError):
        choose_model({"answers": {HAIKU: run_of(slices, 0.002)}}, 0.8)


def test_a_run_with_no_case_is_never_the_cheapest_and_a_tie_goes_to_the_name():
    results = {"answers": {HAIKU: run_of({"a": [10, 10]}, 0.0, cases=0), SONNET: run_of({"a": [10, 10]}, 0.020)}}
    assert run(choose_model, results, 0.8) == {"answers": SONNET}, "cases: 0 has no cost per case, so it is last"
    tied = {"answers": {SONNET: run_of({"a": [10, 10]}, 0.010), HAIKU: run_of({"a": [10, 10]}, 0.010)}}
    assert run(choose_model, tied, 0.8) == {"answers": HAIKU}, "same cost per case: the name decides, not the order"
    assert run(choose_model, {"answers": dict(reversed(list(tied["answers"].items())))}, 0.8) == {"answers": HAIKU}


def test_a_threshold_of_zero_still_needs_a_slice_with_cases():
    results = {"answers": {HAIKU: run_of({"a": [0, 0]}, 0.002), SONNET: run_of({"a": [0, 10]}, 0.020)}}
    assert run(choose_model, results, 0.0) == {"answers": SONNET}


def test_a_slice_exactly_at_the_threshold_passes_and_no_model_passing_gives_none():
    results = {"answers": {HAIKU: run_of({"a": [8, 10]}, 0.002)}, "triage": {HAIKU: run_of({"a": [7, 10]}, 0.002)}}
    assert run(choose_model, results, 0.8) == {"answers": HAIKU, "triage": None}


def test_the_recorded_comparison_picks_haiku_for_both_tasks_at_priyas_bar():
    """Measured live on 17 Dec 2026: Haiku 5.5 reaches 0.8 on every slice of both tasks, at a tenth of the cost."""
    assert Config().pass_threshold == 0.8
    assert run(choose_model, model_results()["tasks"], 0.8) == {"policy_answers": HAIKU, "triage": HAIKU}
    assert run(choose_model, model_results()["tasks"], 0.9) == {"policy_answers": None, "triage": None}


# --- Step 3: stable bytes first ---


def test_one_breakpoint_on_the_block_that_ends_the_policies():
    request = build_cached_request("Are you open on Saturday afternoon?", MONDAY)
    assert "cache_control" not in request, "no automatic caching: it puts the breakpoint after the question"
    assert breakpoints(request) == [{"type": "ephemeral"}], "exactly one breakpoint, 5 minutes"
    blocks = request["messages"][0]["content"]
    assert "cache_control" in blocks[0] and "<question>" not in blocks[0]["text"]
    for text in policies().values():
        assert text in blocks[0]["text"], "every policy before the breakpoint: about 3,000 tokens, over the minimum"


def test_the_date_comes_after_the_breakpoint_and_the_question_last():
    request = build_cached_request("Are you open on Saturday afternoon?", MONDAY)
    assert request["system"] == SYSTEM_V2, "the system prompt is v2's, byte for byte: no date, no time"
    last = request["messages"][-1]["content"][-1]["text"]
    assert "Monday 22 March 2027" in last and "cache_control" not in request["messages"][-1]["content"][-1]
    assert last.rstrip().endswith("<question>\nAre you open on Saturday afternoon?\n</question>")
    assert "22 March" not in cached_prefix(request) and "09:14" not in cached_prefix(request)


def test_two_days_and_two_questions_share_the_cached_prefix_byte_for_byte():
    monday = build_cached_request("Are you open on Saturday afternoon?", MONDAY)
    tuesday = build_cached_request("How much is the deposit for an e-bike rental?", TUESDAY)
    assert cached_prefix(monday) == cached_prefix(tuesday)
    assert monday != tuesday


def test_the_cached_request_still_says_what_v2_says():
    request = build_cached_request("Do you have a student discount?", MONDAY)
    v2 = build_request("Do you have a student discount?", "v2")
    assert texts(request).replace("<today>Monday 22 March 2027</today>\n\n", "").replace("\n", "") == texts(v2).replace("\n", "")


# --- Step 4: whoever does not wait gets a batch ---


def triage_text(email: dict) -> str:
    label = email["label"]
    return json.dumps({"category": label["category"], "urgency": label["urgency"], "bike_id": label["bike_id"],
                       "summary": f"About {email['subject']}"})


def succeeded(custom_id: str, params: dict, stop_reason: str = "end_turn") -> dict:
    email = next(email for email in inbox() if email["id"] == custom_id)
    body = message_body(params["model"], triage_text(email), stop_reason=stop_reason, input_tokens=900, output_tokens=60)
    return {"type": "succeeded", "message": body}


def make_nightly(api: FakeBatchAPI) -> Nightly:
    return Nightly(client=api.client(), config=Config(model=HAIKU))


def test_submit_sends_one_batch_with_one_request_per_email():
    api = FakeBatchAPI(succeeded)
    emails = inbox()[:5]
    batch_id = run(make_nightly(api).submit, emails)
    assert batch_id == FakeBatchAPI.BATCH_ID
    assert api.calls == [("POST", "/v1/messages/batches")] and api.post_messages() == 0, "one call, no live triage"
    assert [item["custom_id"] for item in api.submitted] == [email["id"] for email in emails]
    triager = Triager(config=Config(model=HAIKU))
    for item, email in zip(api.submitted, emails):
        assert item["params"] == json.loads(json.dumps(triager.request(email))), "lab 3's request, unchanged"


@pytest.mark.parametrize("emails", [[], inbox()[:2] + inbox()[:1]])
def test_submit_refuses_no_email_or_a_duplicate_id_before_any_call(emails):
    api = FakeBatchAPI(succeeded)
    with pytest.raises(ValueError):
        make_nightly(api).submit(emails)
    assert api.calls == []


def test_collect_waits_until_the_batch_has_ended():
    api = FakeBatchAPI(succeeded, polls=1)
    nightly = make_nightly(api)
    run(nightly.submit, inbox()[:3])
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, inbox()[:3])
    assert report.status == "in_progress" and report.routed == {} and report.resubmit == []
    assert not any(path.endswith("/results") for _, path in api.calls), "no results before the end"
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, inbox()[:3])
    assert report.status == "ended" and len(report.routed) == 3


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_results_are_matched_by_custom_id_not_by_position(seed):
    emails = inbox()[:10]
    api = FakeBatchAPI(succeeded, order=lambda ids: random.Random(seed).sample(ids, len(ids)))
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert set(report.routed) == {email["id"] for email in emails} and report.resubmit == []
    for email in emails:
        routed = report.routed[email["id"]]
        assert (routed.email_id, routed.triage.category, routed.triage.urgency) == \
            (email["id"], email["label"]["category"], email["label"]["urgency"]), email["id"]
    assert report.routed["IM-07"].queue == "human", "lab 3's checks still run: Kofi's bike on Ruth's e-mail"


def test_errored_expired_canceled_and_missing_results_are_resubmitted():
    emails = inbox()[:6]
    failures = {"IM-02": {"type": "errored", "error": {"type": "error", "error": {"type": "api_error", "message": "x"}}},
                "IM-03": {"type": "expired"}, "IM-05": {"type": "canceled"}}
    api = FakeBatchAPI(lambda custom_id, params: failures.get(custom_id) or succeeded(custom_id, params),
                       order=lambda ids: [i for i in reversed(ids) if i != "IM-06"])  # no line at all for IM-06
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert report.resubmit == ["IM-02", "IM-03", "IM-05", "IM-06"]
    assert sorted(report.routed) == ["IM-01", "IM-04"]
    assert report.routed["IM-04"].triage.category == next(e for e in emails if e["id"] == "IM-04")["label"]["category"]


def errored(error_type: str) -> dict:
    return {"type": "errored", "error": {"type": "error", "error": {"type": error_type, "message": "x"}}}


def test_only_a_server_error_is_resubmitted_a_bad_request_is_to_fix():
    """An invalid_request_error fails again the same way: the docs say to fix the request, not to resend it."""
    emails = inbox()[:6]
    failures = {"IM-01": errored("invalid_request_error"), "IM-02": errored("overloaded_error"),
                "IM-03": errored("api_error"), "IM-04": errored("something_new"), "IM-05": {"type": "expired"}}
    api = FakeBatchAPI(lambda custom_id, params: failures.get(custom_id) or succeeded(custom_id, params))
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert report.resubmit == ["IM-02", "IM-03", "IM-05"]
    assert report.to_fix == ["IM-01", "IM-04"]
    assert sorted(report.routed) == ["IM-06"]


def test_a_custom_id_that_comes_back_twice_is_counted_once():
    """A second line for the same e-mail must not be routed (and billed) a second time."""
    emails = inbox()[:3]
    again = {"custom_id": "IM-02", "result": succeeded("IM-02", {"model": HAIKU})}
    reports = []
    for extra in ([], [again]):
        nightly = make_nightly(FakeBatchAPI(succeeded, extra=extra))
        run(nightly.submit, emails)
        reports.append(run(nightly.collect, FakeBatchAPI.BATCH_ID, emails))
    plain, doubled = reports
    assert sorted(doubled.routed) == ["IM-01", "IM-02", "IM-03"] and doubled.resubmit == []
    assert doubled.cost_usd == pytest.approx(plain.cost_usd) and doubled.cost_usd > 0


def test_collect_without_emails_reads_the_whole_inbox():
    api = FakeBatchAPI(succeeded)
    nightly = make_nightly(api)
    run(nightly.submit, inbox()[:2])
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID)
    assert sorted(report.routed) == ["IM-01", "IM-02"]
    assert len(report.resubmit) == len(inbox()) - 2, "the inbox is the default list: the rest looks 'missing'"


def test_a_result_that_was_not_sent_is_ignored():
    emails = inbox()[:3]
    stranger = {"custom_id": "IM-99", "result": succeeded("IM-04", {"model": HAIKU})}  # not in this batch
    api = FakeBatchAPI(succeeded, extra=[stranger])
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert sorted(report.routed) == ["IM-01", "IM-02", "IM-03"] and report.resubmit == []
    assert all(report.routed[e["id"]].triage.category == e["label"]["category"] for e in emails)


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_a_batch_result_is_read_like_a_live_call(stop_reason):
    """A succeeded result is a whole Message: a refusal or a cut reply is never parsed, and goes to a person."""
    emails = inbox()[:2]
    api = FakeBatchAPI(lambda custom_id, params: succeeded(custom_id, params, stop_reason if custom_id == "IM-01" else "end_turn"))
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert (report.routed["IM-01"].triage.status, report.routed["IM-01"].triage.reason) == ("unparsed", stop_reason)
    assert report.routed["IM-01"].queue == "human" and report.routed["IM-02"].triage.status == "parsed"


def test_a_batch_is_billed_at_half_price():
    emails = inbox()[:4]
    api = FakeBatchAPI(succeeded)
    nightly = make_nightly(api)
    run(nightly.submit, emails)
    report = run(nightly.collect, FakeBatchAPI.BATCH_ID, emails)
    assert report.cost_usd == pytest.approx(4 * (900 * 0.10 + 60 * 0.50) / 1_000_000 / 2)


# --- Step 5: whoever waits gets a stream ---


def make_desk(api: FakeAPI, **config) -> DeskAssistant:
    return DeskAssistant(client=api.client(), config=Config(**{"model": SONNET, **config}))


def test_a_streamed_reply_shows_each_delta_and_answers():
    api = FakeAPI([streamed("A brake service ", "is £45 ", "at any workshop.")])
    desk, shown = make_desk(api), []
    reply = run(desk.stream_reply, "C-01", "How much is a brake service?", shown.append)
    assert shown == ["A brake service ", "is £45 ", "at any workshop."], "each delta, as it arrives"
    assert (reply.status, reply.reason, reply.text) == ("answered", "", "A brake service is £45 at any workshop.")
    assert api.requests[0].get("stream") is True and api.calls == 1 and reply.request_id == "req_fake_1"
    assert [turn["role"] for turn in desk.history("C-01")] == ["user", "assistant"]


@pytest.mark.parametrize("error_type", ["overloaded_error", "api_error"])
def test_an_error_event_after_http_200_is_retry_later_and_never_an_answer(error_type):
    """The stream started with a 200, then the API sent an error event: the SDK raises while you iterate, and does
    not retry. Lab 1's handler would file it as bad_request ("our request is wrong, never retry")."""
    api = FakeAPI([streamed("Our rental ", "deposit is", " £100.", error_after=2, error_type=error_type)])
    desk, shown = make_desk(api), []
    reply = run(desk.stream_reply, "C-03", "What is the deposit for a rental?", shown.append)
    assert shown == ["Our rental ", "deposit is"], "the draft the screen showed, to clear"
    assert (reply.status, reply.reason, reply.text) == ("retry_later", "stream_error", "")
    assert api.calls == 1, "the SDK does not retry an error that arrives after HTTP 200"
    assert reply.request_id == "req_fake_1" and desk.history("C-03") == []


def test_a_529_before_the_stream_starts_is_retried_by_the_sdk():
    api = FakeAPI([overloaded(), streamed("We open at 08:00.")])
    reply = run(make_desk(api).stream_reply, "C-01", "When do you open?")
    assert (reply.status, reply.text, api.calls) == ("answered", "We open at 08:00.", 2)


def test_a_stream_cut_by_max_tokens_is_not_an_answer():
    api = FakeAPI([streamed("Our rental deposit is", stop_reason="max_tokens")])
    desk = make_desk(api)
    reply = run(desk.stream_reply, "C-04", "What is the deposit?")
    assert (reply.status, reply.reason, reply.text) == ("cut_off", "max_tokens", "") and desk.history("C-04") == []


def test_after_a_failed_stream_the_next_request_starts_with_the_new_message():
    api = FakeAPI([streamed("Our rental ", "deposit", error_after=1), streamed("It is £100.")])
    desk = make_desk(api)
    run(desk.stream_reply, "C-05", "What is the deposit?")
    run(desk.stream_reply, "C-05", "Hello? What is the deposit?")
    assert [turn["content"] for turn in api.requests[1]["messages"]] == ["Hello? What is the deposit?"]


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-05-cost/starter ---


@pytest.mark.live
def test_live_the_second_answer_reads_the_cache():
    model = PolicyModel(config=Config(model=SONNET))
    usages = []
    for question, now in [("Are you open on Saturday afternoon?", MONDAY), ("How much is the deposit for an e-bike rental?", TUESDAY)]:
        response = model.client.messages.create(model=SONNET, max_tokens=1024, output_config={"effort": "low"},
                                                **build_cached_request(question, now))
        usages.append(response.usage)
    assert (usages[0].cache_creation_input_tokens or 0) + (usages[0].cache_read_input_tokens or 0) > 3000, usages[0]
    assert (usages[1].cache_read_input_tokens or 0) > 3000, usages[1]
    assert cost_of(usages[1], SONNET) < 0.003, usages[1]
