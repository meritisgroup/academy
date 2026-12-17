"""Answers from Priya's policies, after lab 2.

    part of the request   where                      why
    --------------------  -------------------------  ------------------------------------------------
    role and rules        system                     who answers, for whom, and the reason for each rule
    the way out           system                     an exact sentence for "not in the policies"
    the policies          user turn, first           one <document> each, with its <source>
    the question          user turn, last            after the documents it is about

build_cached_request (lab 5) is v2 with a cache breakpoint after the policies and today's date after it: a date
or a time ahead of the breakpoint changes the prefix on every call, and nothing is ever read from the cache.

v1 is Hugo's prompt, kept so that the golden set can compare the two versions.
"""

from collections.abc import Callable
from datetime import datetime

import anthropic

from . import data
from .config import Config
from .cost import cost_of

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


def _documents() -> str:
    """Every policy in its own <document>, inside <documents>: the same bytes on every call."""
    documents = "\n".join(
        f'<document index="{index}">\n<source>{name}</source>\n<document_content>\n{text}\n</document_content>\n</document>'
        for index, (name, text) in enumerate(data.policies().items(), start=1)
    )
    return f"<documents>\n{documents}\n</documents>"


def _build_v2(question: str) -> dict:
    content = f"{_documents()}\n\n<question>\n{question.strip()}\n</question>"
    return {"system": SYSTEM_V2, "messages": [{"role": "user", "content": content}]}


PROMPT_VERSIONS: dict[str, Callable[[str], dict]] = {"v1": _build_v1, "v2": _build_v2}


def build_request(question: str, version: str = "v2") -> dict:
    """The prompt part of the messages.create kwargs: `system` and `messages`."""
    return PROMPT_VERSIONS[version](question)


def build_cached_request(question: str, now: datetime) -> dict:
    """v2 for the live chat, after lab 5: the stable bytes first, ONE cache breakpoint after them, the day after it.

    The cached prefix is the system prompt and the policies (about 3,000 tokens, over the 512-token minimum of
    Sonnet 5.5 and Haiku 5.5): byte-identical on every call, whatever the day or the question.
    """
    return {
        "system": SYSTEM_V2,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": _documents(), "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": f"<today>{now:%A %d %B %Y}</today>\n\n<question>\n{question.strip()}\n</question>"},
        ]}],
    }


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
        self.cost_usd += cost_of(response.usage, response.model)
        if response.stop_reason != "end_turn":
            return ""  # lab 1: what did not finish is never shown, so it is never graded as an answer either
        return "".join(block.text for block in response.content if block.type == "text")
