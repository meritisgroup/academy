"""Run the agent on real tickets against the Claude API.

    python -m fernbrook            # every ticket
    python -m fernbrook T-1002     # one ticket

Which prompt a ticket gets follows Config.rollout_percent, or the file named by
FERNBROOK_ROLLOUT_FILE, for example {"rollout_percent": 100, "kill_switch": false}.
"""

import sys

from . import data
from .agent import SupportAgent


def main(argv: list[str]) -> None:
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
