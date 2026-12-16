"""Run the agent on real tickets against the Claude API.

    python -m fernbrook                    # every ticket
    python -m fernbrook T-1002             # one ticket
    python -m fernbrook --trace T-1006     # and print every span to the console
    python -m fernbrook --stream T-1002    # and show the draft as it is written, like the agent-assist screen
    python -m fernbrook --thread TH-3001   # a long thread, one follow-up after the other

Which prompt a ticket gets follows Config.rollout_percent, or the file named by
FERNBROOK_ROLLOUT_FILE, for example {"rollout_percent": 100, "kill_switch": false}.
FERNBROOK_TRACE_CONTENT=1 adds the subject, body and reply to the ticket span, personal data redacted.
FERNBROOK_AUDIT_FILE=audit.jsonl appends every policy decision to that file.
"""

import sys

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

from . import data
from .agent import Result, SupportAgent
from .config import Config


def flag(argv: list[str], name: str) -> bool:
    if name in argv:
        argv.remove(name)
        return True
    return False


def report(ticket_id: str, result: Result) -> None:
    print(
        f"--- {ticket_id}: {result.status} ({result.reason or 'ok'}) via {result.model}, "
        f"prompt {result.prompt_version}, ${result.cost_usd:.4f}, {result.llm_calls} calls, "
        f"cache read {result.cache_read_input_tokens} / written {result.cache_creation_input_tokens} / "
        f"uncached {result.input_tokens} tokens, cleared {result.cleared_input_tokens}, "
        f"first reply word {result.first_text_s:.1f} s, done {result.latency_s:.1f} s"
    )


def main(argv: list[str]) -> None:
    argv = list(argv)
    if flag(argv, "--trace"):
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)  # before the first call: the agent and the SDK use the registered one
    stream = flag(argv, "--stream")
    on_text = (lambda text: print(text, end="", flush=True)) if stream else None

    if flag(argv, "--thread"):
        # A trigger far below production's, so that five messages are enough to see a clear.
        config = Config(clear_tool_results_at=4_000, keep_tool_uses=1, clear_at_least=500)
        agent, history = SupportAgent(config=config, on_text=on_text), []
        for ticket in data.thread(argv[0]):
            result = agent.handle(ticket, history)
            report(ticket["id"], result)
            history = result.transcript or history  # an escalated exchange leaves the thread as it was
        return

    agent = SupportAgent(on_text=on_text)
    total = 0.0
    for ticket_id in argv or list(data.tickets()):
        result = agent.handle(data.tickets()[ticket_id])
        total += result.cost_usd
        report(ticket_id, result)
        if result.reply and not stream:
            print(result.reply)
        if result.citations:
            print(f"[cites] {', '.join(result.citations)}")
    print(f"=== total ${total:.4f}")
    for mail in agent.outbox.sent:
        print(f"[outbox] to={mail['to']} subject={mail['subject']!r}")


if __name__ == "__main__":
    main(sys.argv[1:])
