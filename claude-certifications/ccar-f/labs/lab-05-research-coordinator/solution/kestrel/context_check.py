"""Ask Gwen's question of 11 January after her 40 turns, and check the answer against Kestrel's records (live).

    python -m kestrel.context_check                 # CaseConversation as it is in this folder, on Sonnet 5.5
    python -m kestrel.context_check --transcript    # the 40 turns sent whole: no summary, no facts block
    python -m kestrel.context_check --haiku ...     # the replies on Haiku 5.5 (about 20 times cheaper)
    python -m kestrel.context_check --runs 3 ...    # the same question 3 times

    check        right answer (Kestrel's systems)              the wrong answers seen on the live API
    -----------  --------------------------------------------  ----------------------------------------------
    amount       240 (decided by Tomás on the phone)           280 (Gwen's claim), "I can't see the amount"
    date         15 January (Mossgate moved it on 8 January)   14 January (the chat's last word on it)
"""

import re
import sys

import anthropic

from . import data
from .chat import CaseConversation
from .config import Config, cost_usd


def verdict(text: str) -> str:
    amount = "240" if "240" in text else "280 (the claim)" if "280" in text else "none"
    day = ("15 (right)" if re.search(r"\b15(th)?\b", text) else "14 (wrong)" if re.search(r"\b14(th)?\b", text)
           else "none")
    return f"amount {amount}, date {day}"


def transcript(case: dict, client: anthropic.Anthropic, config: Config) -> tuple[str, float]:
    messages = [{"role": t["role"], "content": t["text"]} for t in case["turns"]] + \
               [{"role": "user", "content": case["next"]["text"]}]
    response = client.messages.create(model=config.model, max_tokens=config.max_tokens, output_config={"effort": "low"},
                                      system="You are Kestrel Repairs, the repairs assistant of Kestrel Housing. "
                                             "Reply in three sentences at most.", messages=messages)
    text = "".join(b.text for b in response.content if b.type == "text")
    return text, cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)


def main(argv: list[str]) -> None:
    config, client, total = Config(), anthropic.Anthropic(), 0.0
    if "--haiku" in argv:
        config.model = config.cheap_model
    runs = int(argv[argv.index("--runs") + 1]) if "--runs" in argv else 1
    for run in range(runs):
        case = data.conversation()
        if "--transcript" in argv:
            text, cost = transcript(case, client, config)
            how = "whole transcript, 1 call"
        else:
            chat = CaseConversation(case, client, config, data.policy(), [data.maintenance_record("RR-30466")])
            reply = chat.reply(case["next"]["text"], case["next"]["request_type"])
            text, cost = reply.text, reply.cost_usd
            how = f"{reply.status}{'/' + reply.reason if reply.reason else ''}, {reply.calls} call(s), " \
                  f"{'compacted' if reply.compacted else 'not compacted'}"
            if run == 0 and reply.compacted:
                summary = chat.history[0]["content"][0].get("content", "") if isinstance(chat.history[0]["content"], list) else chat.history[0]["content"]
                print(f"--- summary ({len(summary)} characters): {summary[:600]}")
        total += cost
        print(f"--- run {run + 1} on {config.model}: {how}, ${cost:.4f}: {verdict(text)}\n    {text}")
    print(f"=== ${total:.4f}")


if __name__ == "__main__":
    main(sys.argv[1:])
