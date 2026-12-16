"""Telemetry of the support agent: one trace per ticket, and nothing personal in it.

    fernbrook.ticket                    ours: ticket and account ids, plan, prompt version, model, status,
    │                                     reason, tokens, cache, cost, knowledge base articles retrieved
    ├── anthropic.messages.create       the SDK's (CLIENT): request id, model, stop reason, gen_ai.usage.*;
    │                                     one per create call, its retries counted in http.request.resend_count
    ├── execute_tool lookup_customer    ours: tool name, call id, error flag, sources returned
    ├── anthropic.messages.create
    ├── execute_tool search_kb
    └── anthropic.messages.create       the fallback model, if any, is one more of these

- The Claude SDK already traces every API call and sends `traceparent`, so the API's own spans can join the
  trace: we never wrap a model call in a span of our own, we only make sure it runs inside the ticket span.
- Never on a span by default: subject, body, reply, tool arguments, e-mail addresses. The SDK client runs in
  `metadata_only`, written in code, so that ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE cannot switch content
  capture on. Config.trace_content puts subject, body and reply on *our* span, personal data redacted; the SDK's
  spans stay metadata-only, because the SDK cannot redact what it exports.
- Metrics carry only a few values per attribute (status, reason, prompt version, plan, model): a ticket or
  account id on a metric creates one time series per ticket.
"""

from contextlib import contextmanager

from opentelemetry import metrics, trace
from opentelemetry.trace import Span, Status, StatusCode

from . import data
from .privacy import redact  # lab 5: addresses, phone numbers and the CRM's names, not only addresses

SCOPE = "fernbrook"
FAILED = ("failed", "deferred", "halted")  # the system failed the ticket; "escalated" is the agent working as designed


def plan_of(account_id: str) -> str:
    return data.customers().get(account_id, {}).get("plan", "unknown")


def sources_in(output: str | list[dict]) -> list[str]:
    return [block["source"] for block in output if block.get("type") == "search_result"] if isinstance(output, list) else []


def kb_articles(sources: list[str]) -> list[str]:
    """The knowledge base articles among the sources: "kb/customs-holds#who-does-what" -> "customs-holds"."""
    return [source.removeprefix("kb/").split("#")[0] for source in sources if source.startswith("kb/")]


class Telemetry:
    def __init__(self, tracer_provider=None, meter_provider=None, capture_content: bool = False):
        self.tracer = trace.get_tracer(SCOPE, tracer_provider=tracer_provider)
        meter = metrics.get_meter(SCOPE, meter_provider=meter_provider)
        self.tickets = meter.create_counter("fernbrook.tickets", unit="{ticket}", description="Tickets handled, by outcome")
        self.tokens = meter.create_counter("fernbrook.tokens", unit="{token}", description="Tokens billed, by type")
        self.cost = meter.create_counter("fernbrook.cost", unit="USD", description="Estimated spend on the Claude API")
        self.capture_content = capture_content

    @contextmanager
    def ticket_span(self, ticket: dict):
        attributes = {
            "fernbrook.ticket.id": ticket["id"],
            "fernbrook.account.id": ticket["account_id"],  # an opaque key, not a name or an address
            "fernbrook.account.plan": plan_of(ticket["account_id"]),
        }
        if self.capture_content:
            attributes["fernbrook.ticket.subject"] = redact(ticket["subject"])
            attributes["fernbrook.ticket.body"] = redact(ticket["body"])
        with self.tracer.start_as_current_span("fernbrook.ticket", attributes=attributes) as span:
            yield span

    def tool_span(self, name: str, call_id: str):
        attributes = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name, "gen_ai.tool.call.id": call_id}
        return self.tracer.start_as_current_span(f"execute_tool {name}", attributes=attributes)

    def record_tool(self, span: Span, output: str | list[dict], is_error: bool) -> list[str]:
        """Records a tool's outcome on its span. Returns the knowledge base articles it returned."""
        sources = sources_in(output)
        span.set_attributes({"fernbrook.tool.is_error": is_error, "fernbrook.tool.sources": sources})
        if is_error:
            span.set_status(Status(StatusCode.ERROR))
        return kb_articles(sources)

    def record_ticket(self, span: Span, ticket: dict, result) -> None:
        span.set_attributes({
            "fernbrook.prompt.version": result.prompt_version,
            "fernbrook.model": result.model,
            "fernbrook.status": result.status,
            "fernbrook.reason": result.reason,
            "fernbrook.kb.articles": result.kb_articles,
            "fernbrook.citations": result.citations,
            "fernbrook.llm_calls": result.llm_calls,
            "fernbrook.usage.input_tokens": result.input_tokens,
            "fernbrook.usage.output_tokens": result.output_tokens,
            "fernbrook.usage.cache_read_input_tokens": result.cache_read_input_tokens,
            "fernbrook.usage.cache_creation_input_tokens": result.cache_creation_input_tokens,
            "fernbrook.cost_usd": result.cost_usd,
        })
        if self.capture_content and result.reply:
            span.set_attribute("fernbrook.reply", redact(result.reply))
        if result.status in FAILED:
            span.set_status(Status(StatusCode.ERROR, f"{result.status}:{result.reason}"))

        outcome = {
            "fernbrook.status": result.status,
            "fernbrook.reason": result.reason,
            "fernbrook.prompt.version": result.prompt_version,
            "fernbrook.account.plan": plan_of(ticket["account_id"]),
        }
        self.tickets.add(1, outcome)
        model = {"fernbrook.model": result.model, "fernbrook.prompt.version": result.prompt_version}
        self.cost.add(result.cost_usd, model)
        for kind, count in (
            ("input", result.input_tokens),
            ("output", result.output_tokens),
            ("cache_read", result.cache_read_input_tokens),
            ("cache_creation", result.cache_creation_input_tokens),
        ):
            self.tokens.add(count, {**model, "fernbrook.token.type": kind})
