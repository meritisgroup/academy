"""Lab 3 self-check: run `uv run pytest labs/lab-03-observability/starter`.

Offline like labs 1 and 2. Spans go to an in-memory exporter and metrics to an in-memory reader, both
passed to SupportAgent(tracer_provider=..., meter_provider=...). The analysis runs on data/traces-2w.jsonl.
The tests read the span contract of the README, telemetry.redact, analysis, slo, Config and SupportAgent.
"""

import re
from datetime import date, datetime, timezone

import pytest
from anthropic._tracing import resolve_open_telemetry
from fakes import FakeAPI, bad_request, cite, message
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from fernbrook import analysis, slo
from fernbrook.agent import SupportAgent
from fernbrook.config import Config
from fernbrook.data import tickets
from fernbrook.telemetry import redact
from fernbrook.tools import Outbox

TICKET = tickets()["T-1001"]  # Lena Ortiz, Brightwater Foods, business plan
CUSTOMS_TICKET = tickets()["T-1006"]  # Mei Larsen, Corvane Imports: a customs hold since the new case references
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
SDK_SCOPE = "com.anthropic.sdk.python"
DIMENSIONS = ["fernbrook.account.plan", "fernbrook.prompt.version", "fernbrook.model", "fernbrook.kb.articles"]
INCIDENT_COHORT = {"fernbrook.prompt.version": "v2", "fernbrook.kb.articles": "customs-holds"}


class Collected:
    """In-memory OpenTelemetry: what an agent exported."""

    def __init__(self):
        self.exporter = InMemorySpanExporter()
        self.tracer_provider = TracerProvider()
        self.tracer_provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.reader = InMemoryMetricReader()
        self.meter_provider = MeterProvider(metric_readers=[self.reader])

    def spans(self, name: str | None = None) -> list:
        return [span for span in self.exporter.get_finished_spans() if name is None or span.name == name]

    def ticket_span(self):
        found = self.spans("fernbrook.ticket")
        assert len(found) == 1, f"expected one fernbrook.ticket span, got {[span.name for span in self.spans()]}"
        return found[0]

    def all_attribute_text(self) -> str:
        return "\n".join(f"{key}={value}" for span in self.spans() for key, value in span.attributes.items())

    def metric_points(self, name: str) -> list:
        data = self.reader.get_metrics_data()
        return [
            point
            for resource in (data.resource_metrics if data else [])
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == name
            for point in metric.data.data_points
        ]


def make_agent(api: FakeAPI, collected: Collected, **config) -> SupportAgent:
    settings = {"primary_model": "claude-sonnet-5-5", "fallback_model": "claude-haiku-5-5", "rollout_file": None, **config}
    return SupportAgent(client=api.client(), config=Config(**settings), outbox=Outbox(),
                        tracer_provider=collected.tracer_provider, meter_provider=collected.meter_provider)


def good_day(**reply) -> FakeAPI:
    return FakeAPI([
        message(text="", stop_reason="tool_use",
                tool_uses=[("lookup_customer", {"account_id": "ACC-1001"}), ("search_kb", {"query": "customs hold delay"})]),
        message(text="Your shipment arrives on 19 December.\n\nFernbrook Support", citations=[cite("account/ACC-1001")], **reply),
    ])


# --- Step 0: the agent still works with providers passed in (passes before you change anything) ---


def test_the_agent_still_answers_with_providers_passed_in():
    result = make_agent(good_day(), Collected()).handle(TICKET)
    assert result.status == "replied"


# --- Step 1: one trace per ticket, nothing personal in it ---


def test_one_trace_per_ticket_with_model_and_tool_calls_under_the_ticket_span():
    collected = Collected()
    make_agent(good_day(), collected).handle(TICKET)
    root = collected.ticket_span()
    names = sorted(span.name for span in collected.spans())
    assert names == sorted(["fernbrook.ticket", "anthropic.messages.create", "anthropic.messages.create",
                            "execute_tool lookup_customer", "execute_tool search_kb"]), (
        "one span per ticket, the SDK's span per model call (not one of yours on top), one per tool call"
    )
    for span in collected.spans():
        assert span.context.trace_id == root.context.trace_id
        if span is not root:
            assert span.parent is not None and span.parent.span_id == root.context.span_id, f"{span.name} is not under the ticket"


def test_the_ticket_span_says_who_what_and_how_it_ended():
    collected = Collected()
    result = make_agent(good_day(), collected, rollout_percent=100).handle(TICKET)
    attributes = collected.ticket_span().attributes
    assert attributes["fernbrook.ticket.id"] == "T-1001"
    assert attributes["fernbrook.account.plan"] == "business"
    assert attributes["fernbrook.prompt.version"] == "v2"
    assert attributes["fernbrook.model"] == "claude-sonnet-5-5"
    assert (attributes["fernbrook.status"], attributes["fernbrook.reason"]) == ("replied", "")
    assert attributes["fernbrook.llm_calls"] == 2
    assert (attributes["fernbrook.usage.input_tokens"], attributes["fernbrook.usage.output_tokens"]) == (2000, 400)
    assert attributes["fernbrook.cost_usd"] == pytest.approx(result.cost_usd) and result.cost_usd > 0
    assert "customs-holds" in attributes["fernbrook.kb.articles"], "which articles a ticket touched is a cohort too"


def test_model_spans_carry_the_request_id_usage_and_cache_fields():
    collected = Collected()
    cached = {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 800, "cache_creation_input_tokens": 0}
    make_agent(good_day(usage=cached), collected).handle(TICKET)
    calls = collected.spans("anthropic.messages.create")
    assert {span.instrumentation_scope.name for span in calls} == {SDK_SCOPE}, "the SDK traces its calls: reuse its spans"
    assert all(span.attributes["anthropic.request.id"].startswith("req_fake_") for span in calls)
    assert calls[-1].attributes["gen_ai.usage.cache_read.input_tokens"] == 800
    assert collected.ticket_span().attributes["fernbrook.usage.cache_read_input_tokens"] == 800


def test_an_escalated_ticket_says_why():
    collected = Collected()
    api = FakeAPI([message(text="Good news: it arrives tomorrow.\n\nFernbrook Support")])
    make_agent(api, collected).handle(TICKET)
    attributes = collected.ticket_span().attributes
    assert (attributes["fernbrook.status"], attributes["fernbrook.reason"]) == ("escalated", "ungrounded")


def test_a_failed_ticket_marks_its_span_as_an_error():
    collected = Collected()
    make_agent(FakeAPI(then=bad_request()), collected).handle(TICKET)
    assert collected.ticket_span().status.status_code == StatusCode.ERROR
    assert collected.ticket_span().attributes["fernbrook.reason"] == "client_error"


def test_no_ticket_content_or_address_reaches_a_span(monkeypatch):
    # Someone set this on the host to debug something else. It must not turn content capture on.
    monkeypatch.setenv("ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE", "content")
    collected = Collected()
    reply = "We have asked our customs team to check SHP-58040 and will come back to you.\n\nFernbrook Support"
    api = FakeAPI([
        message(text="", stop_reason="tool_use", tool_uses=[("send_email", {
            "to": "customs@fernbrook.example", "subject": "SHP-58040",
            "body": f"Please check SHP-58040 for {CUSTOMS_TICKET['from']}."})]),
        message(text=reply),
    ])
    make_agent(api, collected).handle(CUSTOMS_TICKET)
    collected.ticket_span()
    text = collected.all_attribute_text()
    assert not EMAIL.findall(text), f"e-mail addresses on spans: {EMAIL.findall(text)}"
    for content in (CUSTOMS_TICKET["subject"], CUSTOMS_TICKET["body"], "asked our customs team"):
        assert content not in text, f"ticket content on a span: {content!r}"


def test_an_escalation_is_not_an_error_on_the_span():
    collected = Collected()
    make_agent(FakeAPI(then=message(text="", stop_reason="refusal", refusal_category="cyber")), collected).handle(TICKET)
    span = collected.ticket_span()
    assert span.attributes["fernbrook.status"] == "escalated"
    assert span.status.status_code != StatusCode.ERROR, "escalation is the agent working as designed"


def test_the_client_is_built_with_an_open_telemetry_option_so_the_environment_cannot_decide(monkeypatch):
    # Without an `open_telemetry` option the SDK follows the environment. With any option, even one that only
    # names a tracer provider, it ignores it. So what protects the tickets is that the agent always passes one.
    monkeypatch.setenv("ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE", "content")
    assert resolve_open_telemetry(None)["traces"]["content_mode"] == "content", "the variable is armed"
    collected = Collected()
    api = FakeAPI([message(text="We are checking SHP-58040 with customs and will come back to you.\n\nFernbrook Support")])
    make_agent(api, collected).handle(CUSTOMS_TICKET)
    calls = collected.spans("anthropic.messages.create")
    assert calls, "the SDK's spans must reach OUR provider: build the client with an open_telemetry option carrying it"
    keys = {key for span in calls for key in span.attributes}
    assert not [key for key in keys if key.startswith(("gen_ai.input", "gen_ai.output", "gen_ai.system"))], keys


def test_content_capture_is_opt_in_and_redacts_addresses():
    collected = Collected()
    make_agent(good_day(), collected, trace_content=True).handle(TICKET)
    attributes = collected.ticket_span().attributes
    assert "19 December" in attributes["fernbrook.reply"]
    assert "promotion starting on the 20th" in attributes["fernbrook.ticket.body"]
    assert not EMAIL.findall(collected.all_attribute_text())
    assert not any("gen_ai.input.messages" in span.attributes for span in collected.spans("anthropic.messages.create")), (
        "the SDK cannot redact: its spans stay metadata-only"
    )


def test_redact_replaces_every_email_address():
    assert redact("Write to lena.ortiz@brightwater.example or ops+eu@north-line.example.") == "Write to [email] or [email]."


def test_metrics_count_tickets_and_spend_without_ids():
    collected = Collected()
    agent = make_agent(FakeAPI(then=message(text="We are looking into it.\n\nFernbrook Support")), collected)
    results = [agent.handle(TICKET), agent.handle(CUSTOMS_TICKET)]
    tickets_counted = collected.metric_points("fernbrook.tickets")
    assert sum(point.value for point in tickets_counted) == 2
    assert sum(point.value for point in collected.metric_points("fernbrook.cost")) == pytest.approx(sum(r.cost_usd for r in results))
    labels = [value for point in tickets_counted for value in point.attributes.values()]
    assert "replied" in labels
    assert not [value for value in labels if re.fullmatch(r"(T|ACC)-\d+", str(value))], "an id on a metric is one time series per ticket"


# --- Step 2: find the cohort in two weeks of traces ---


def test_escalation_rate_counts_a_ticket_in_each_value_of_a_list_attribute():
    traces = [
        {"fernbrook.status": "escalated", "fernbrook.prompt.version": "v2", "fernbrook.kb.articles": ["customs-holds", "delays"]},
        {"fernbrook.status": "replied", "fernbrook.prompt.version": "v2", "fernbrook.kb.articles": ["delays"]},
        {"fernbrook.status": "replied", "fernbrook.prompt.version": "v1", "fernbrook.kb.articles": ["customs-holds"]},
    ]
    rates = analysis.escalation_rate(traces, ["fernbrook.prompt.version", "fernbrook.kb.articles"])
    assert {key: (rate.tickets, rate.escalated) for key, rate in rates.items()} == {
        ("v2", "customs-holds"): (1, 1), ("v2", "delays"): (2, 1), ("v1", "customs-holds"): (1, 0)}


def test_a_small_cohort_does_not_win_on_its_rate_alone():
    traces = ([{"fernbrook.status": "escalated", "fernbrook.model": "haiku"}] * 4 + [{"fernbrook.status": "replied", "fernbrook.model": "haiku"}] * 2
              + [{"fernbrook.status": "escalated", "fernbrook.model": "sonnet"}] * 30 + [{"fernbrook.status": "replied", "fernbrook.model": "sonnet"}] * 70)
    traces += [{"fernbrook.status": "replied", "fernbrook.model": "opus"}] * 100
    cohort = analysis.most_deviant_cohort(traces, ["fernbrook.model"], min_volume=30)
    assert cohort is not None and cohort.attributes == {"fernbrook.model": "sonnet"}, "6 tickets prove nothing"


def test_the_cohort_that_deviates_most_is_found():
    cohort = analysis.most_deviant_cohort(analysis.load_traces(), DIMENSIONS, min_volume=30)
    assert cohort is not None, "most_deviant_cohort returned nothing"
    assert cohort.attributes == INCIDENT_COHORT, f"found {cohort.attributes}: is it a red herring, or a part of the real cohort?"
    assert cohort.rate > 3 * cohort.rest_rate


def test_the_incident_started_on_monday_21_december():
    assert analysis.incident_start(analysis.load_traces(), INCIDENT_COHORT) == date(2026, 12, 21)


def test_the_excess_escalations_are_counted_against_the_cohort_before():
    excess = analysis.excess_escalations(analysis.load_traces(), INCIDENT_COHORT, date(2026, 12, 21))
    assert excess == pytest.approx(14, abs=1), "escalations after the start, minus what the cohort's own rate before predicts"


# --- Step 3: SLOs, a burn-rate alert, and the incident as a regression test ---


def trace(status: str, reason: str, duration_ms: int, cost: float) -> dict:
    return {"fernbrook.status": status, "fernbrook.reason": reason, "duration_ms": duration_ms, "fernbrook.cost_usd": cost}


def test_slis_on_a_hand_computed_case():
    traces = [trace("replied", "", 1000, 0.01), trace("replied", "", 2000, 0.01),
              trace("escalated", "ungrounded", 3000, 0.02), trace("escalated", "truncated", 4000, 0.02)]
    assert slo.grounded_reply_rate(traces) == pytest.approx(2 / 3), "a truncated reply was never a draft the gate judged"
    assert slo.p95_latency_s(traces) == pytest.approx(4.0)
    assert slo.cost_per_resolved_ticket(traces) == pytest.approx(0.03), "an escalated ticket costs money too"


def test_only_drafts_count_against_the_grounded_reply_slo():
    # deferred (the API was down) and escalated for another reason (a refusal, a truncation) are not replies the
    # gate judged: they must move neither the rate nor the burn rate.
    drafts = [trace("replied", "", 1000, 0.01)] * 19 + [trace("escalated", "ungrounded", 1000, 0.01)]
    others = [trace("deferred", "unavailable", 1000, 0.0), trace("escalated", "refusal:cyber", 1000, 0.01),
              trace("escalated", "truncated", 1000, 0.02), trace("failed", "client_error", 1000, 0.0),
              trace("halted", "spend_limit", 1000, 0.0)]
    assert slo.grounded_reply_rate(drafts + others) == slo.grounded_reply_rate(drafts) == pytest.approx(0.95)
    assert slo.burn_rate(drafts + others, 0.95) == pytest.approx(slo.burn_rate(drafts, 0.95)) == pytest.approx(1.0)
    only_others = others
    assert slo.grounded_reply_rate(only_others) == 1.0, "no draft, nothing to burn"


def test_the_global_alert_stays_silent_and_the_v2_alert_fires_the_next_day():
    traces = analysis.load_traces()
    v1 = [t for t in traces if t["fernbrook.prompt.version"] == "v1"]
    v2 = [t for t in traces if t["fernbrook.prompt.version"] == "v2"]
    fired = slo.first_alert(v2)
    assert fired is not None, "sliced by prompt version, the alert would have fired"
    assert datetime(2026, 12, 21, 9, tzinfo=timezone.utc) <= fired < datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert slo.first_alert(v1) is None
    assert slo.first_alert(traces) is None, "on the whole traffic the cohort is diluted: the global alert never fires"


def test_regression_a_customs_case_reference_is_not_a_claim():
    # Reproduces the incident: prompt v2, a customs hold with a case reference, nothing to cite and nothing promised.
    reply = ("SHP-58040 is held at the Antwerp hub under customs case CUS-2026-04417. Customs has not given a release "
             "date yet: a colleague will follow up as soon as they do.\n\nFernbrook Support")
    result = make_agent(FakeAPI([message(text=reply)]), Collected(), rollout_percent=100).handle(CUSTOMS_TICKET)
    assert result.prompt_version == "v2"
    assert (result.status, result.reason) == ("replied", ""), "a case reference states nothing: it is not a claim"

    # The fix must not open the gate: a real date next to a case reference is still held back.
    promise = "Customs case CUS-2026-04417 will be cleared on 23 December.\n\nFernbrook Support"
    result = make_agent(FakeAPI([message(text=promise)]), Collected(), rollout_percent=100).handle(CUSTOMS_TICKET)
    assert (result.status, result.reason) == ("escalated", "ungrounded")


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-03-observability/starter ---


@pytest.mark.live
def test_live_spans_carry_request_ids_and_usage_and_no_content():
    collected = Collected()
    agent = SupportAgent(config=Config(rollout_percent=100, rollout_file=None),
                         tracer_provider=collected.tracer_provider, meter_provider=collected.meter_provider)
    result = agent.handle(CUSTOMS_TICKET)
    calls = collected.spans("anthropic.messages.create")
    assert calls and all(span.attributes["anthropic.request.id"].startswith("req_") for span in calls)
    assert all(span.attributes["gen_ai.usage.input_tokens"] > 0 for span in calls)
    assert collected.ticket_span().attributes["fernbrook.cost_usd"] == pytest.approx(result.cost_usd) and result.cost_usd > 0
    assert not EMAIL.findall(collected.all_attribute_text())
