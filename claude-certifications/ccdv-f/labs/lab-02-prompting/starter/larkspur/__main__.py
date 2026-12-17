"""Run the desk assistant against the Claude API.

    python -m larkspur chat C-01          # replay one recorded conversation
    python -m larkspur chat               # every conversation
    python -m larkspur eval v2            # the 16 golden questions with prompt v2 (or v1), graded in code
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


def main(argv: list[str]) -> None:
    if argv[:1] == ["chat"]:
        chat(argv[1:])
    elif argv[:1] == ["eval"] and len(argv) == 2:
        evaluate(argv[1])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
