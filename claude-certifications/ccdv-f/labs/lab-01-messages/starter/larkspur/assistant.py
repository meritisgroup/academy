"""The Larkspur desk assistant, first version: Hugo wired it on Friday, and it answers one question well.

Lab 1 makes it hold a conversation, and handle every way a call can end.
"""

import json
from dataclasses import dataclass

import anthropic

from . import data
from .config import Config

SYSTEM = """You are the desk assistant of Larkspur Cycles, a bicycle repair and rental shop in Halloway.
You answer customers in the website chat. Use only the shop facts below: a price or an opening time
you give becomes a promise the shop must keep. If the facts do not answer the question, say so and
give the desk e-mail address. Reply in plain text, in at most 80 words.

<shop_facts>
{facts}
</shop_facts>"""


def system_prompt() -> str:
    return SYSTEM.format(facts=json.dumps(data.shop(), indent=2, ensure_ascii=False))


@dataclass
class Reply:
    status: str  # "answered" | "cut_off" | "declined" | "retry_later" | "failed" | "halted"
    reason: str = ""
    text: str = ""  # shown to the customer only when status == "answered"
    request_id: str | None = None
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class DeskAssistant:
    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        self.client = client or anthropic.Anthropic()
        self.histories: dict[str, list[dict]] = {}

    def history(self, conversation_id: str) -> list[dict]:
        return list(self.histories.get(conversation_id, []))

    def reply(self, conversation_id: str, text: str) -> Reply:
        history = self.histories.setdefault(conversation_id, [])
        # TODO step 1: the history is what you send (the facts go in `system`, not in the user turn), and it holds the
        # assistant's answers too, but a user turn only once its reply is answered.
        history.append({"role": "user", "content": text})
        # The model needs the facts, so they go with the question.
        prompt = f"{system_prompt()}\n\nCustomer: {text}"
        try:
            response = self._call_model([{"role": "user", "content": prompt}])
        except Exception as exc:
            return Reply(status="failed", reason=type(exc).__name__)
        # TODO step 2: read response.stop_reason before the text (end_turn, max_tokens, refusal, anything else).
        answer = "".join(block.text for block in response.content if block.type == "text")
        return Reply(status="answered", text=answer, model=response.model)

    def _call_model(self, messages: list[dict]) -> anthropic.types.Message:
        # TODO step 3: delete this loop. One retry policy, the SDK's: with_options(max_retries=..., timeout=...) from
        # Config, typed exceptions most specific first. TODO step 4: request id, tokens and cost on every Reply.
        # Be robust: if anything goes wrong, try again.
        for attempt in range(5):
            try:
                return self.client.messages.create(
                    model=self.config.model,
                    max_tokens=self.config.max_tokens,
                    output_config={"effort": self.config.effort},
                    messages=messages,
                )
            except Exception as exc:
                print(f"attempt {attempt + 1} failed: {exc!r}; retrying")
                error = exc
        raise error
