"""The Fernbrook support agent, after lab 6: it survives a bad day, cites its sources, can be observed, an
injected instruction cannot make it send data out, and it costs what it should and answers sooner.

Lab 2: the system prompt is a versioned file picked per account by the PromptRouter (rollout.py),
tools return citable search results (tools.py, retrieval.py), and a reply that commits to
something without citing anything is held back (grounding.py).

Lab 3: every ticket is one trace, with the SDK's spans of the model calls and ours of the tool calls
under the ticket span, and a few metrics (telemetry.py). Content stays out of it unless asked for.

Lab 5: a Policy per ticket (policy.py) decides on every tool call before it runs, and on the reply before it
leaves. The model reads a refusal in place of the tool's output; every decision is an audit event.

Lab 6: every request is laid out for the prompt cache, from the most stable bytes to the least:

    position   content                                   changes          cache
    ---------  ----------------------------------------  ---------------  ------------------------------------
    tools      the three tool definitions                with a release   ┐ breakpoint on the last system
    system     the prompt of the account's version       with a rollout   ┘ block: read by every ticket
    messages   prefetched sources, ticket, current       every request    automatic breakpoint (top-level
               time, then tool calls and results                          cache_control): read by the next
                                                                          call of the same ticket

Nothing that changes per request may sit before the system breakpoint: the current time used to be in the
system prompt, and no ticket ever read the cache. The wait before the first word is mostly round trips, so
the first message already carries what the application knows (the account record, the matching knowledge
base sections), and every call streams to the agent-assist screen (on_text). Routing (routing.py) is
switched on in Config; server-side context editing clears old tool results of long threads.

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
    cheap route escalated (lab 6)   one new attempt on the primary model      (as above), cascaded=True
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
from .routing import CASCADE, read_route, triage_request
from .rollout import PromptRouter, load_prompt
from .telemetry import Telemetry, kb_articles, sources_in
from .tools import TOOLS, Outbox, run_tool

# Worth retrying on the other model: the service, not the request, is the problem.
UNAVAILABLE = (anthropic.InternalServerError, anthropic.APIConnectionError)  # 5xx incl. 529; timeouts
CONTEXT_EDITING_BETA = "context-management-2025-06-27"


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
    cascaded: bool = False  # the cheap route failed and the primary model took the ticket over
    first_text_s: float = 0.0  # from the start of the ticket to the first streamed word of the reply
    latency_s: float = 0.0  # from the start of the ticket to its result
    cleared_input_tokens: int = 0  # removed by server-side context editing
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
        on_text: Callable[[str], None] | None = None,  # the agent-assist screen: every streamed text delta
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
        self.clock = clock
        self.breaker = CircuitBreaker(self.config.breaker_threshold, self.config.breaker_cooldown_s, clock)
        self.halted = False
        self.router = PromptRouter(self.config)
        self.now = now
        self.on_text = on_text or (lambda text: None)

    def handle(self, ticket: dict, history: list | None = None) -> Result:
        """Answer a ticket. `history` is the transcript of the earlier exchanges of the same thread, if any."""
        # The ticket span is current while the SDK calls the API: its spans, and the API's, nest under it.
        with self.telemetry.ticket_span(ticket) as span:
            started = self.clock()
            result = self._handle(ticket, history or [], started)
            result.latency_s = self.clock() - started
            self.telemetry.record_ticket(span, ticket, result)
        return result

    def _handle(self, ticket: dict, history: list, started: float) -> Result:
        result = Result(status="replied", prompt_version=self.router.version_for(ticket["account_id"]))
        system = load_prompt(result.prompt_version)
        try:
            result.route = self._triage(ticket, result)
        except Outcome as outcome:  # halted, or the circuit is open: no call was made
            result.status, result.reason = outcome.status, outcome.reason
            return result
        routes = [self._route(result.route)] + ([self._route("complex")] if result.route == "simple" else [])
        for attempt, route in enumerate(routes, start=1):
            side_effects = (len(self.outbox.sent), len(self.approvals.pending))
            # A new Policy per attempt: scope and caps are per attempt, or the strong model would find the cheap
            # model's lookups already counted against it, and be refused its own (tool_cap).
            policy = Policy(ticket, self.config, self.audit, self.approvals)
            try:
                result.reply = self._converse(ticket, history, system, result, policy, route, started)
                break
            except Outcome as outcome:
                untouched = side_effects == (len(self.outbox.sent), len(self.approvals.pending))
                if attempt == len(routes) or outcome.reason not in CASCADE or not untouched:
                    result.status, result.reason = outcome.status, outcome.reason
                    return result
                result.cascaded = True  # a capability problem, nothing left yet: the primary model tries
        self.outbox.send(ticket["from"], f"Re: {ticket['subject']}", result.reply)
        return result

    def _triage(self, ticket: dict, result: Result) -> str:
        if not self.config.route_by_complexity:
            return ""
        self._admit()  # the triage is a call like any other: not when halted, not with the circuit open
        try:
            response = self.client.messages.create(**triage_request(ticket, self.config))
        except anthropic.EnforcedSpendLimitReachedError:  # a subclass of APIError: it must not be swallowed below
            self.halted = True
            raise Outcome("halted", "spend_limit")
        except anthropic.APIError:
            return "complex"  # the triage only saves money: when it fails, the ticket goes the safe way
        self._record(response, result)
        return read_route(response)

    def _route(self, name: str) -> tuple[str, str]:
        """(model, effort) of a route. Effort is pinned per route: changing it mid-ticket drops the cached turns."""
        return self.config.simple_route if name == "simple" else (self.config.primary_model, self.config.effort)

    def _converse(self, ticket: dict, history: list, system: str, result: Result, policy: Policy,
                  route: tuple[str, str], started: float) -> str:
        # The received time goes here, after the cached prefix, not into the system prompt.
        received = f"\n\nCurrent time: {self.now():%A %d %B %Y, %H:%M} UTC."
        sources = [] if history else self._prefetch(ticket, result, policy)  # a follow-up looks up what it needs
        messages = [*history, {"role": "user", "content": [*sources, {"type": "text", "text": render(ticket) + received}]}]
        max_tokens = self.config.max_tokens
        for _ in range(self.config.max_turns):
            response = self._call(messages, system, max_tokens, result, route, started)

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

    def _prefetch(self, ticket: dict, result: Result, policy: Policy) -> list[dict]:
        """What the application knows before the first call: the ticket's own account record, and the knowledge base
        sections its text matches, as citable search results. Each saves the model a tool round trip, and the round
        trips before the reply are most of the wait. The ticket's own account only: lab 5's scope holds by design.
        The lookups go through the policy like the model's: each is an audit event and counts against the tool's cap
        (the account lookup and the search each use one of the ticket's calls)."""
        if not self.config.prefetch:
            return []
        outputs = []
        for tool, tool_input in (("lookup_customer", {"account_id": ticket["account_id"]}),
                                 ("search_kb", {"query": f"{ticket['subject']}\n{ticket['body']}"})):
            decision = policy.check(tool, tool_input)
            if decision.allowed:
                outputs.append(run_tool(tool, decision.tool_input, self.outbox)[0])
        sources = [block for output in outputs if isinstance(output, list) for block in output]
        result.kb_articles = list(dict.fromkeys(result.kb_articles + kb_articles(sources_in(sources))))
        return sources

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

    def _admit(self) -> None:
        """Refuses a call before it is made: everything stops after a spend limit, and while the circuit is open."""
        if self.halted:
            raise Outcome("halted", "spend_limit")
        if not self.breaker.allow():
            raise Outcome("deferred", "circuit_open")

    def _call(self, messages: list, system: str, max_tokens: int, result: Result, route: tuple[str, str],
              started: float) -> anthropic.types.Message:
        self._admit()
        try:
            response = self._call_with_fallback(self.request(messages, system, max_tokens, route[1]), route[0], result, started)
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
        self._record(response, result)
        return response

    def request(self, messages: list, system: str, max_tokens: int, effort: str) -> dict:
        """The request of one call, without the model: stable bytes first, then the cache breakpoints."""
        params = {
            "max_tokens": max_tokens,
            "tools": TOOLS,  # a constant list, in a fixed order: tools render first, at position 0
            "system": [{"type": "text", "text": system}],
            "output_config": {"effort": effort},
            "messages": messages,
        }
        if self.config.cache_ttl:
            marker = {"type": "ephemeral", "ttl": self.config.cache_ttl}
            params["system"][-1]["cache_control"] = marker  # tools + system: shared by every ticket of this prompt
            params["cache_control"] = marker  # automatic: the last block, moving forward as the ticket grows
        if self.config.clear_tool_results_at:
            params["betas"] = [CONTEXT_EDITING_BETA]
            params["context_management"] = {"edits": [{
                "type": "clear_tool_uses_20250919",
                "trigger": {"type": "input_tokens", "value": self.config.clear_tool_results_at},
                "keep": {"type": "tool_uses", "value": self.config.keep_tool_uses},
                "clear_at_least": {"type": "input_tokens", "value": self.config.clear_at_least},
            }]}
        return params

    def _call_with_fallback(self, params: dict, model: str, result: Result, started: float) -> anthropic.types.Message:
        error = None
        for candidate in dict.fromkeys((model, self.config.fallback_model)):
            try:
                return self._stream({**params, "model": candidate}, result, started)
            except UNAVAILABLE as exc:
                error = exc
        raise Unavailable() from error

    def _stream(self, params: dict, result: Result, started: float) -> anthropic.types.Message:
        """One call, streamed: the screen shows each word as it comes, and the time to the first one is kept.

        Known limit: when a stream breaks after some text was shown and the fallback model starts over, `on_text`
        receives the words of the failed attempt and then the whole reply again. A screen that cannot show that
        must clear itself when the second stream starts; the deltas carry no marker for it."""
        api = self.client.beta.messages if "betas" in params else self.client.messages
        with api.stream(**params) as stream:
            first = True
            for text in stream.text_stream:
                if first:  # the last call that writes text is the reply: its first word is the one that counts
                    result.first_text_s = self.clock() - started
                    first = False
                self.on_text(text)
            return stream.get_final_message()

    def _record(self, response: anthropic.types.Message, result: Result) -> None:
        usage = response.usage
        result.model = response.model
        result.llm_calls += 1
        result.input_tokens += usage.input_tokens  # excludes cache reads and writes, unlike gen_ai.usage.input_tokens
        result.output_tokens += usage.output_tokens
        result.cache_read_input_tokens += usage.cache_read_input_tokens or 0
        result.cache_creation_input_tokens += usage.cache_creation_input_tokens or 0
        result.cost_usd += usage_cost(response.model, usage)  # lab 6: cache reads and writes priced too
        edits = getattr(response, "context_management", None)
        for edit in edits.applied_edits if edits else []:
            result.cleared_input_tokens += getattr(edit, "cleared_input_tokens", 0)
