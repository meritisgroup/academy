"""Run the desk assistant against the Claude API.

    python -m larkspur chat C-01          # replay one recorded conversation
    python -m larkspur chat               # every conversation
    python -m larkspur eval v2            # the 16 golden questions with prompt v2 (or v1), graded in code
    python -m larkspur triage IM-03 IM-07 # sort some e-mails of the inbox (no id: all 30), with accuracy
    python -m larkspur book               # Ruth asks for a brake service in the chat (tool loop, fake ledger)
    python -m larkspur book LC-3107 "Book a brake service on CB-3107-2 at Riverside on Friday"
"""

import sys

from . import data
from .assistant import DeskAssistant


def chat(ids: list[str]) -> None:
    assistant = DeskAssistant()
    total = 0.0
    for conversation_id in ids or list(data.conversations()):
        conversation = data.conversations()[conversation_id]
        print(f"=== {conversation_id} · {conversation['customer']}")
        for text in conversation["turns"]:
            reply = assistant.reply(conversation_id, text)
            total += reply.cost_usd
            print(f"> {text}")
            print(f"< [{reply.status}{':' + reply.reason if reply.reason else ''}] {reply.text}")
            print(f"  request {reply.request_id} · {reply.input_tokens} in / {reply.output_tokens} out · ${reply.cost_usd:.4f}")
    print(f"=== total ${total:.4f}")


def evaluate(version: str) -> None:
    from .evals import run_eval
    from .prompting import PolicyModel

    model = PolicyModel()
    answers: list[str] = []

    def answer_and_keep(request: dict) -> str:
        answers.append(model(request))
        return answers[-1]

    report = run_eval(version, answer_and_keep)
    reasons = dict(report.failures)
    for case, answer in zip(data.golden_questions(), answers):
        print(f"{case['id']} {case['slice']:<16} {reasons.get(case['id'], 'ok'):<22} {answer[:100]!r}")
    print(" · ".join(f"{name} {passed}/{total}" for name, (passed, total) in report.by_slice.items()))
    print(f"=== {version} · {model.config.model} · ${model.cost_usd:.4f}")


def triage(ids: list[str]) -> None:
    from .triage import Triager, accuracy

    triager = Triager()
    emails = [email for email in data.inbox() if not ids or email["id"] in ids]
    results, total = {}, 0.0
    for email in emails:
        routed = triager.process(email)
        result, label = routed.triage, email["label"]
        results[email["id"]], total = result, total + result.cost_usd
        got = result.category if result.status == "parsed" else f"unparsed:{result.reason}"
        mark = "  " if got == label["category"] else "* "
        print(f"{email['id']} {mark}{got:<10} (Priya: {label['category']:<9}) {result.urgency or '':<9} "
              f"bike {result.bike_id} -> {routed.queue} {' '.join(routed.problems)}")
        print(f"      {result.summary}")
    report = accuracy(results, {email["id"]: email["label"] for email in emails})
    right, count = report.overall
    print(f"category {right}/{count} · " + " · ".join(f"{name} {r}/{t}" for name, (r, t) in report.by_category.items()))
    print(f"urgency {report.urgency[0]}/{report.urgency[1]}")
    print(f"=== {triager.config.model} · ${total:.4f}")


RUTHS_REQUEST = "Hi, can you book a brake service for my e-bike at Canal Street on Wednesday afternoon?"


def book(argv: list[str]) -> None:
    from datetime import datetime

    from .booking import BookingAssistant, Session

    account = argv[0] if argv else "LC-2041"
    text = " ".join(argv[1:]) or RUTHS_REQUEST
    assistant = BookingAssistant()
    session = Session(account, datetime.fromisoformat("2027-03-15T09:00:00+00:00"))  # the story's Monday morning
    print(f"=== {account} · {data.customers()[account]['name']} · {session.now:%a %d %b %H:%M}")
    print(f"> {text}")
    result = assistant.book(session, text)
    for name, tool_input, outcome in result.tool_calls:
        print(f"  {name}({tool_input}) -> {'ERROR ' if outcome.is_error else ''}{outcome.content[:160]}")
    print(f"< [{result.status}{':' + result.reason if result.reason else ''}] {result.text}")
    new = [booking for booking in assistant.ledger.bookings.values() if booking["booking_id"] >= "B-2001"]
    print(f"  new bookings: {new} · held for a person: {len(assistant.approvals.items)}")
    print(f"=== {result.turns} model calls · {assistant.config.model} · ${result.cost_usd:.4f}")


def main(argv: list[str]) -> None:
    if argv[:1] == ["chat"]:
        chat(argv[1:])
    elif argv[:1] == ["eval"] and len(argv) == 2:
        evaluate(argv[1])
    elif argv[:1] == ["triage"]:
        triage(argv[1:])
    elif argv[:1] == ["book"]:
        book(argv[1:])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
