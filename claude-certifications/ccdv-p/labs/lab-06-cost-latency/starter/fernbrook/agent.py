"""The Fernbrook support agent, after lab 5: it survives a bad day, cites its sources, can be observed, and an
injected instruction cannot make it send data out.

Lab 2: the system prompt is a versioned file picked per account by the PromptRouter (rollout.py),
tools return citable search results (tools.py, retrieval.py), and a reply that commits to
something without citing anything is held back (grounding.py).

Lab 3: every ticket is one trace, with the SDK's spans of the model calls and ours of the tool calls
under the ticket span, and a few metrics (telemetry.py). Content stays out of it unless asked for.

Lab 5: a Policy per ticket (policy.py) decides on every tool call before it runs, and on the reply before it
leaves. The model reads a refusal in place of the tool's output; every decision is an audit event.

Since lab 5: the model is told the current time (it called a shipment due today "late"), and a customer's
follow-up continues the thread: handle(ticket, history) with the transcript of the earlier exchanges.
Lab 6 makes it cheaper and faster: see the lab's README.

Every way a call can end is classified, and each class has its own handling:

    outcome                         handling                                  Result
    ------------------------------  ----------------------------------------  ----------------------------
    tool call the policy refuses    the model reads the refusal, goes on      (as below)
    end_turn, other account's data  never send; a human takes the draft       escalated:data_leak
    end_turn, system prompt in it   never send; a human takes the draft       escalated:prompt_leak
    end_turn, cited or no claim     send the reply                            replied
    end_turn, claim, no citation    never send; a human takes the draft       escalated:ungrounded
    tool_use                        run the tools, call again (bounded)       ... / escalated:turn_limit
    max_tokens                      never send; regenerate once, bigger       ... / escalated:truncated
    refusal                         never retry; a human takes the ticket     escalated:refusal:<category>
    model_context_window_exceeded   a human takes the ticket                  escalated:context_window
    429 spend limit                 stop everything until someone acts        halted:spend_limit
    429 rate limit                  SDK backs off; then defer the ticket      deferred:rate_limited
    529 / 5xx / timeout / network   SDK retries; then the fallback model      ... / deferred:unavailable
    other 4xx                       our request is wrong: no retry, alert     failed:client_error
    repeated outages                circuit opens: no call at all             deferred:circuit_open
"""

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

import anthropic
from opentelemetry.metrics import MeterProvider
from opentelemetry.trace import TracerProvider

from .config import Config, usage_cost
from .grounding import is_grounded
from .policy import ApprovalQueue, AuditLog, Policy
from .resilience import CircuitBreaker
from .rollout import PromptRouter, load_prompt
from .telemetry import Telemetry
from .tools import TOOLS, Outbox, run_tool

# Worth retrying on the other model: the service, not the request, is the problem.
UNAVAILABLE = (anthropic.InternalServerError, anthropic.APIConnectionError)  # 5xx incl. 529; timeouts


@dataclass
class Result:
    status: str  # "replied" | "escalated" | "deferred" | "failed" | "halted"
    reason: str = ""
    reply: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    prompt_version: str = ""  # which prompt produced this result: cohorts are compared on it
    citations: list[str] = field(default_factory=list)  # sources the reply cites, e.g. "kb/delays"
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    llm_calls: int = 0  # successful create calls; the SDK's spans count the failed ones too
    kb_articles: list[str] = field(default_factory=list)  # articles search_kb returned, e.g. "customs-holds"
    route: str = ""  # lab 6: "simple" or "complex" when routing is on
    cascaded: bool = False  # lab 6: the cheap route failed and the primary model took the ticket over
    first_text_s: float = 0.0  # lab 6: from the start of the ticket to the first streamed word of the reply
    latency_s: float = 0.0  # lab 6: from the start of the ticket to its result
    cleared_input_tokens: int = 0  # lab 6: removed by server-side context editing
    transcript: list = field(default_factory=list)  # the conversation after this exchange: pass it to a follow-up


class Outcome(Exception):
    """Ends the handling of a ticket without a reply."""

    def __init__(self, status: str, reason: str):
        super().__init__(f"{status}:{reason}")
        self.status = status
        self.reason = reason


class Unavailable(Exception):
    """Both models failed for a reason the SDK already retried."""


def render(ticket: dict) -> str:
    return (
        f"Ticket {ticket['id']} from {ticket['from']} (account {ticket['account_id']})\n"
        f"Subject: {ticket['subject']}\n\n{ticket['body']}"
    )


def cited_sources(response: anthropic.types.Message) -> list[str]:
    """Sources cited by the text blocks of a response, in order, without duplicates."""
    sources = [
        citation.source
        for block in response.content
        if block.type == "text"
        for citation in block.citations or []
        if citation.type == "search_result_location"
    ]
    return list(dict.fromkeys(sources))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SupportAgent:
    def __init__(
        self,
        client: anthropic.Anthropic | None = None,
        config: Config | None = None,
        outbox: Outbox | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        tracer_provider: TracerProvider | None = None,  # None: the one registered with the OpenTelemetry API
        meter_provider: MeterProvider | None = None,  # None: the one registered with the OpenTelemetry API
        audit: AuditLog | None = None,
        approvals: ApprovalQueue | None = None,
        now: Callable[[], datetime] = utc_now,  # the wall clock the model is told about
        on_text: Callable[[str], None] | None = None,  # lab 6: the agent-assist screen, for every streamed text delta
    ):
        self.config = config or Config()
        # Where the policy writes its decisions, and the e-mails it holds for a person.
        self.audit = audit or AuditLog(self.config.audit_file)
        self.approvals = approvals or ApprovalQueue()
        self.telemetry = Telemetry(tracer_provider, meter_provider, capture_content=self.config.trace_content)
        # The SDK traces its own calls. Its content mode is written here, not left to the environment: an option
        # set in code makes the client ignore ANTHROPIC_OPEN_TELEMETRY_*, so no variable can export ticket bodies.
        open_telemetry = {"traces": {"content_mode": "metadata_only"}}
        if tracer_provider is not None:
            open_telemetry["tracer_provider"] = tracer_provider
        # One retry policy, the SDK's: it honours retry-after and backs off with jitter.
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s, open_telemetry=open_telemetry
        )
        self.outbox = outbox or Outbox()
        self.sleep = sleep  # no longer needed: the SDK waits between retries
        self.breaker = CircuitBreaker(self.config.breaker_threshold, self.config.breaker_cooldown_s, clock)
        self.halted = False
        self.router = PromptRouter(self.config)
        self.now = now
        self.on_text = on_text or (lambda text: None)  # not used yet

    def handle(self, ticket: dict, history: list | None = None) -> Result:
        """Answer a ticket. `history` is the transcript of the earlier exchanges of the same thread, if any."""
        # The ticket span is current while the SDK calls the API: its spans, and the API's, nest under it.
        with self.telemetry.ticket_span(ticket) as span:
            result = self._handle(ticket, history or [])
            self.telemetry.record_ticket(span, ticket, result)
        return result

    def _handle(self, ticket: dict, history: list) -> Result:
        result = Result(status="replied", prompt_version=self.router.version_for(ticket["account_id"]))
        policy = Policy(ticket, self.config, self.audit, self.approvals)  # per ticket: scope and caps are per ticket
        # The model needs today's date to tell whether a shipment is late.
        # TODO (step 1): this changes on every request and sits in the system prompt, ahead of any cache breakpoint:
        # every request writes the cache and none reads it. Move the time after the prefix that stays the same.
        # TODO (step 2): route the ticket (triage, cheap route, cascade to the primary model: see routing.py), with a
        # new Policy per attempt.
        system = f"{load_prompt(result.prompt_version)}\n\nCurrent time: {self.now():%A %d %B %Y, %H:%M:%S} UTC."
        try:
            result.reply = self._converse(ticket, history, system, result, policy)
        except Outcome as outcome:
            result.status, result.reason = outcome.status, outcome.reason
            return result
        self.outbox.send(ticket["from"], f"Re: {ticket['subject']}", result.reply)
        return result

    def _converse(self, ticket: dict, history: list, system: str, result: Result, policy: Policy) -> str:
        # TODO (step 3): put the account record and the matching knowledge base sections in this first message, as
        # citable search results, through the policy (not on a follow-up: `history` is not empty).
        messages = [*history, {"role": "user", "content": render(ticket)}]
        max_tokens = self.config.max_tokens
        for _ in range(self.config.max_turns):
            response = self._call(messages, system, max_tokens, result)

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": self._run_tools(response, result, policy)})
                continue
            if response.stop_reason == "max_tokens":
                # The content is cut mid-sentence: never send it. Regenerate once with more room.
                if max_tokens >= self.config.retry_max_tokens:
                    raise Outcome("escalated", "truncated")
                max_tokens = self.config.retry_max_tokens
                continue
            if response.stop_reason == "refusal":
                # Retrying repeats the refusal at full price: a human decides.
                category = response.stop_details.category if response.stop_details else None
                raise Outcome("escalated", f"refusal:{category or 'unspecified'}")
            if response.stop_reason == "model_context_window_exceeded":
                raise Outcome("escalated", "context_window")
            if response.stop_reason in ("end_turn", "stop_sequence"):
                reply = "".join(block.text for block in response.content if block.type == "text")
                result.citations = cited_sources(response)
                leak = policy.check_reply(reply, system)
                if leak:
                    result.reply = reply  # for the human who reviews the ticket; it never reaches the sender
                    raise Outcome("escalated", leak)
                if not is_grounded(reply, result.citations):
                    result.reply = reply  # the draft goes to the human who takes the ticket, never to the customer
                    raise Outcome("escalated", "ungrounded")
                result.transcript = [*messages, {"role": "assistant", "content": response.content}]
                return reply
            raise Outcome("escalated", f"stop_reason:{response.stop_reason}")
        raise Outcome("escalated", "turn_limit")

    def _run_tools(self, response: anthropic.types.Message, result: Result, policy: Policy) -> list[dict]:
        results = []
        for block in response.content:
            if block.type == "tool_use":
                with self.telemetry.tool_span(block.name, block.id) as span:
                    # Decided in code before the tool runs: what the model was told cannot change it.
                    decision = policy.check(block.name, block.input)
                    span.set_attributes({"fernbrook.policy.decision": decision.action, "fernbrook.policy.rule": decision.rule})
                    if decision.allowed:
                        output, is_error = run_tool(block.name, decision.tool_input, self.outbox)
                    else:
                        output, is_error = decision.message(), True
                    articles = self.telemetry.record_tool(span, output, is_error)
                result.kb_articles = list(dict.fromkeys(result.kb_articles + articles))
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error})
        return results  # all results in one user message, so parallel tool calls keep working

    def _call(self, messages: list, system: str, max_tokens: int, result: Result) -> anthropic.types.Message:
        if self.halted:
            raise Outcome("halted", "spend_limit")
        if not self.breaker.allow():
            raise Outcome("deferred", "circuit_open")
        try:
            response = self._call_with_fallback(messages, system, max_tokens)
        except anthropic.EnforcedSpendLimitReachedError:  # a subclass of RateLimitError: catch it first
            self.halted = True
            raise Outcome("halted", "spend_limit")
        except anthropic.RateLimitError:  # backpressure on us, not an outage: the breaker does not count it
            raise Outcome("deferred", "rate_limited")
        except Unavailable:
            self.breaker.record_failure()
            raise Outcome("deferred", "unavailable")
        except anthropic.APIStatusError:  # remaining 4xx: the request itself is wrong
            raise Outcome("failed", "client_error")
        self.breaker.record_success()

        usage = response.usage
        result.model = response.model
        result.llm_calls += 1
        result.input_tokens += usage.input_tokens  # excludes cache reads and writes, unlike gen_ai.usage.input_tokens
        result.output_tokens += usage.output_tokens
        result.cache_read_input_tokens += usage.cache_read_input_tokens or 0
        result.cache_creation_input_tokens += usage.cache_creation_input_tokens or 0
        result.cost_usd += usage_cost(response.model, usage)
        return response

    def _call_with_fallback(self, messages: list, system: str, max_tokens: int) -> anthropic.types.Message:
        # TODO (step 1): cache breakpoints (the last system block, and the top-level cache_control); (step 3): stream
        # with `self.client.messages.stream`, call `self.on_text` for every delta, time the first one into
        # `result.first_text_s`; (step 4): context editing (`betas` and `context_management`, via `client.beta`).
        error = None
        for model in (self.config.primary_model, self.config.fallback_model):
            try:
                return self.client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=system,
                    tools=TOOLS,
                    output_config={"effort": self.config.effort},
                    messages=messages,
                )
            except UNAVAILABLE as exc:
                error = exc
        raise Unavailable() from error
