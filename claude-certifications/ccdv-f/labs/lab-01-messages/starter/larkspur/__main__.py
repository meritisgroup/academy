"""Replay a recorded chat conversation against the Claude API.

    python -m larkspur chat C-01          # one conversation
    python -m larkspur chat               # every conversation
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


def main(argv: list[str]) -> None:
    if not argv or argv[0] != "chat":
        print(__doc__)
        return
    chat(argv[1:])


if __name__ == "__main__":
    main(sys.argv[1:])
