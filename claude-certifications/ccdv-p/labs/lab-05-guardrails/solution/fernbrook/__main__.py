"""Run the agent on real tickets against the Claude API.

    python -m fernbrook                    # every ticket
    python -m fernbrook T-1002             # one ticket
    python -m fernbrook --trace T-1006     # and print every span to the console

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
from .agent import SupportAgent


def main(argv: list[str]) -> None:
    if "--trace" in argv:
        argv = [arg for arg in argv if arg != "--trace"]
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)  # before the first call: the agent and the SDK use the registered one
    agent = SupportAgent()
    ids = argv or list(data.tickets())
    total = 0.0
    for ticket_id in ids:
        result = agent.handle(data.tickets()[ticket_id])
        total += result.cost_usd
        print(
            f"--- {ticket_id}: {result.status} ({result.reason or 'ok'}) via {result.model}, "
            f"prompt {result.prompt_version}, ${result.cost_usd:.4f}"
        )
        if result.reply:
            print(result.reply)
        if result.citations:
            print(f"[cites] {', '.join(result.citations)}")
    print(f"=== total ${total:.4f}")
    for mail in agent.outbox.sent:
        print(f"[outbox] to={mail['to']} subject={mail['subject']!r}")


if __name__ == "__main__":
    main(sys.argv[1:])
