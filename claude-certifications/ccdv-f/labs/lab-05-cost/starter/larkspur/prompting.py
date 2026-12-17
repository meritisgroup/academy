"""Answers from Priya's policies, after lab 2.

    part of the request   where                      why
    --------------------  -------------------------  ------------------------------------------------
    role and rules        system                     who answers, for whom, and the reason for each rule
    the way out           system                     an exact sentence for "not in the policies"
    the policies          user turn, first           one <document> each, with its <source>
    the question          user turn, last            after the documents it is about

v1 is Hugo's prompt, kept so that the golden set can compare the two versions.
"""

from collections.abc import Callable
from datetime import datetime

import anthropic

from . import data
from .config import Config, cost_usd

NOT_IN_POLICIES_SENTENCE = "I can't find that in our policies; Priya's team will reply by e-mail."

SYSTEM_V2 = f"""You are the desk assistant of Larkspur Cycles, a bicycle repair and rental shop with three \
workshops in Halloway. You answer customers' questions in the website chat.

Answer only from the policy documents in the customer's message, not from what bike shops usually do. The \
customer reads your answer as the shop's word: a wrong price or a wrong period becomes a promise the shop must \
honour.

If the documents do not answer the question, reply with exactly this sentence and nothing else, so that \
Priya's team picks the question up and replies by e-mail:
{NOT_IN_POLICIES_SENTENCE}

Reply in plain text, in at most 60 words, and give prices and periods as the documents write them."""


def _build_v1(question: str) -> dict:
    """Hugo's prompt: the question first, the policies pasted after it, and a shout instead of a reason."""
    policies = "\n\n".join(data.policies().values())
    return {
        "system": "You are the Larkspur Cycles assistant.",
        "messages": [
            {"role": "user", "content": f"{question}\n\nOur policies:\n{policies}\n\nDO NOT MAKE THINGS UP!!!"}
        ],
    }


def _build_v2(question: str) -> dict:
    documents = "\n".join(
        f'<document index="{index}">\n<source>{name}</source>\n<document_content>\n{text}\n</document_content>\n</document>'
        for index, (name, text) in enumerate(data.policies().items(), start=1)
    )
    content = f"<documents>\n{documents}\n</documents>\n\n<question>\n{question.strip()}\n</question>"
    return {"system": SYSTEM_V2, "messages": [{"role": "user", "content": content}]}


PROMPT_VERSIONS: dict[str, Callable[[str], dict]] = {"v1": _build_v1, "v2": _build_v2}


def build_request(question: str, version: str = "v2") -> dict:
    """The prompt part of the messages.create kwargs: `system` and `messages`."""
    return PROMPT_VERSIONS[version](question)


def build_cached_request(question: str, now: datetime) -> dict:
    """Hugo's February version of v2 for the live chat: it tells the model today's date and turns caching on."""
    # TODO step 3: the stable bytes first (system, then the policies), ONE cache_control on the block that ends the
    #   policies, and the date after it, in the user turn, before the question. No top-level cache_control.
    request = build_request(question, "v2")
    request["system"] = f"Today is {now:%A %d %B, %H:%M:%S}.\n\n" + request["system"]
    request["cache_control"] = {"type": "ephemeral"}  # automatic caching: the breakpoint goes on the last block
    return request


class PolicyModel:
    """Sends a built request to Claude and returns the text to grade; adds up the cost of the calls."""

    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.cost_usd = 0.0

    def __call__(self, request: dict) -> str:
        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.answer_max_tokens,
            output_config={"effort": self.config.effort},
            **request,
        )
        # TODO step 1: cost_of(response.usage, response.model)
        self.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        if response.stop_reason != "end_turn":
            return ""  # lab 1: what did not finish is never shown, so it is never graded as an answer either
        return "".join(block.text for block in response.content if block.type == "text")
