"""Run the assistant on real repair requests against the Claude API.

    python -m kestrel                    # every request
    python -m kestrel R-2101             # one request
    python -m kestrel R-2101 --outage    # the same, while the repairs database times out (4 January, 09:40)
"""

import sys

from . import data
from .assistant import Assistant
from .tools import Backend


def main(argv: list[str]) -> None:
    assistant = Assistant(backend=Backend(repairs_online="--outage" not in argv))
    ids = [arg for arg in argv if not arg.startswith("--")] or list(data.requests())
    total = 0.0
    for request_id in ids:
        outcome = assistant.run(data.requests()[request_id])
        total += outcome.cost_usd
        print(f"--- {request_id}: {outcome.code} in {outcome.calls} calls via {outcome.model}, ${outcome.cost_usd:.4f}")
        for line in outcome.trace:
            print(f"    {line}")
        if outcome.reply:
            print(outcome.reply)
    print(f"=== total ${total:.4f}")
    for booking in assistant.backend.bookings:
        print(f"[booking] {booking['booking_id']} {booking['tenant_id']} {booking['contractor_id']} "
              f"{booking['slot']} GBP {booking['estimate_gbp']}")
    for ticket in assistant.backend.escalations:
        print(f"[desk] {ticket['ticket_id']} {ticket['tenant_id']} {ticket['reason']}")


if __name__ == "__main__":
    main(sys.argv[1:])
