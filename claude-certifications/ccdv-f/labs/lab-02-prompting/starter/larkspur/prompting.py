"""Answers from Priya's policies, first version: Hugo pasted the policies after the question and shouted.

Lab 2 writes prompt v2 next to it (steps 1 and 2), and proves the difference on the golden set (steps 3 and 4).
"""

from collections.abc import Callable

import anthropic

from . import data
from .config import Config, cost_usd

NOT_IN_POLICIES_SENTENCE = "I can't find that in our policies; Priya's team will reply by e-mail."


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
    # TODO step 1: `system` = the role, and the reason a wrong answer matters (no capitals: a reason).
    #   The user turn: <documents>, one <document index="n"> per policy in data.policies() order, each with
    #   <source>file name</source> and <document_content>the whole text</document_content>; then the
    #   question in <question>...</question>, last.
    # TODO step 2: in `system`, what to do when the documents do not answer: NOT_IN_POLICIES_SENTENCE, exactly.
    raise NotImplementedError("prompt v2: steps 1 and 2")


PROMPT_VERSIONS: dict[str, Callable[[str], dict]] = {"v1": _build_v1, "v2": _build_v2}


def build_request(question: str, version: str = "v2") -> dict:
    """The prompt part of the messages.create kwargs: `system` and `messages`."""
    return PROMPT_VERSIONS[version](question)


class PolicyModel:
    """Sends a built request to Claude and returns the text to grade; adds up the cost of the calls."""

    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.cost_usd = 0.0

    def __call__(self, request: dict) -> str:
        # TODO step 4: the eval answers are short: max_tokens=self.config.answer_max_tokens (declared, unused so far),
        #   and an answer that did not end with stop_reason "end_turn" is graded as no answer: return "".
        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            output_config={"effort": self.config.effort},
            **request,
        )
        self.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return "".join(block.text for block in response.content if block.type == "text")
