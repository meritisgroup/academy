"""The Larkspur desk assistant, after lab 5 (lab 1's reply, and the same reply streamed).

The API remembers nothing: each call carries the whole conversation, and the code keeps it.
An HTTP 200 is not a success: the stop reason says whether the text can be shown.

    how the call ended                 handling                                   Reply
    ---------------------------------  -----------------------------------------  ---------------------------
    end_turn                           show the text, store both turns            answered
    max_tokens                         never show; regenerate once, bigger        ... / cut_off:max_tokens
    end_turn with no text              never show a blank bubble                  failed:empty_reply
    refusal                            do not retry this request on this model    declined:refusal:<category>
    any other stop reason              never show                                 failed:stop_reason:<reason>
    429 spend limit                    stop calling until someone raises it       halted:spend_limit
    429 rate limit                     the SDK backed off and retried; give up    retry_later:rate_limited
    5xx / 529 / 408 / 409 / timeout    the SDK retried; give up                   retry_later:unavailable
    401 / 402 / 403                    key, billing or permission: not a prompt   failed:auth_or_billing
    other 4xx                          our request is wrong: never retry          failed:bad_request

The SDK treats every 429 as retryable unless the response says `x-should-retry: false`, so the first message that meets
a spend limit can cost up to 1 + max_retries calls; the code stops calling from the next message on.
    error event mid-stream (lab 5)     HTTP 200 came first; SDK does not retry    retry_later:stream_error

Only an answered exchange enters the history, so the next request still alternates user / assistant.
stream_reply (lab 5) shows the text as it comes, as a draft: a stream that fails or is cut is not an answer.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

import anthropic

from . import data
from .config import Config
from .cost import cost_of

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
    request_id: str | None = None  # what support asks for when a call goes wrong
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class Outcome(Exception):
    """Ends a reply without an answer."""

    def __init__(self, status: str, reason: str, request_id: str | None = None):
        super().__init__(f"{status}:{reason}")
        self.status, self.reason, self.request_id = status, reason, request_id


class DeskAssistant:
    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        # One retry policy, the SDK's: it backs off with jitter and honours retry-after.
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.histories: dict[str, list[dict]] = {}
        self.halted = False

    def history(self, conversation_id: str) -> list[dict]:
        return list(self.histories.get(conversation_id, []))

    def reply(self, conversation_id: str, text: str) -> Reply:
        history = self.histories.setdefault(conversation_id, [])
        user_turn = {"role": "user", "content": text}
        result = Reply(status="answered")
        try:
            result.text = self._answer(history + [user_turn], result)
        except Outcome as outcome:
            result.status, result.reason = outcome.status, outcome.reason
            result.request_id = outcome.request_id or result.request_id
            return result  # the history is untouched: no dangling user turn
        history += [user_turn, {"role": "assistant", "content": result.text}]
        return result

    def _answer(self, messages: list[dict], result: Reply) -> str:
        max_tokens = self.config.max_tokens
        while True:
            response = self._call(messages, max_tokens, result)
            if response.stop_reason in ("end_turn", "stop_sequence"):
                text = "".join(block.text for block in response.content if block.type == "text")
                if not text.strip():
                    raise Outcome("failed", "empty_reply")  # the customer would see a blank bubble
                return text
            if response.stop_reason == "max_tokens":
                # Cut mid-sentence: never show it. Regenerate once with more room.
                if max_tokens >= self.config.retry_max_tokens:
                    raise Outcome("cut_off", "max_tokens")
                max_tokens = self.config.retry_max_tokens
                continue
            if response.stop_reason == "refusal":
                # Do not resend the same request to the same model: it gets the same refusal. (The docs describe a
                # retry on another model, out of scope here; a reasoning_extraction refusal needs a new prompt.)
                category = response.stop_details.category if response.stop_details else None
                raise Outcome("declined", f"refusal:{category or 'unspecified'}")
            raise Outcome("failed", f"stop_reason:{response.stop_reason}")

    def _call(self, messages: list[dict], max_tokens: int, result: Reply) -> anthropic.types.Message:
        if self.halted:
            raise Outcome("halted", "spend_limit")
        try:
            response = self.client.messages.create(**self._request(messages, max_tokens))
        except anthropic.APIError as exc:
            raise self._outcome(exc) from exc
        self._count(response, result)
        return response

    def _request(self, messages: list[dict], max_tokens: int) -> dict:
        return {
            "model": self.config.model,
            "max_tokens": max_tokens,
            "system": system_prompt(),
            "output_config": {"effort": self.config.effort},
            "messages": messages,
        }

    def _outcome(self, exc: anthropic.APIError) -> Outcome:
        if isinstance(exc, anthropic.APIStatusError) and exc.status_code == 200:
            # An error event inside a stream that started with HTTP 200 (lab 5). The SDK does not retry it, and
            # it is not our request's fault: lab 1's last branch would call it a bad_request.
            return Outcome("retry_later", "stream_error", exc.request_id)
        if isinstance(exc, anthropic.EnforcedSpendLimitReachedError):  # a RateLimitError: test it first
            self.halted = True
            return Outcome("halted", "spend_limit", exc.request_id)
        if isinstance(exc, anthropic.RateLimitError):
            return Outcome("retry_later", "rate_limited", exc.request_id)
        if isinstance(exc, anthropic.InternalServerError):  # 5xx, including 529 OverloadedError
            return Outcome("retry_later", "unavailable", exc.request_id)
        if isinstance(exc, anthropic.APIStatusError):  # what is left is a 4xx
            if exc.status_code in (408, 409):  # the SDK retried these too: a timeout or a conflict, not our request
                return Outcome("retry_later", "unavailable", exc.request_id)
            if exc.status_code in (401, 402, 403):  # a key, a bill or a permission: no rewording will fix it
                return Outcome("failed", "auth_or_billing", exc.request_id)
            return Outcome("failed", "bad_request", exc.request_id)
        return Outcome("retry_later", "unavailable")  # network errors and timeouts: no response, no request id

    def _count(self, response: anthropic.types.Message, result: Reply, request_id: str | None = None) -> None:
        result.request_id = request_id or response._request_id
        result.model = response.model
        result.input_tokens += response.usage.input_tokens  # a cut reply was paid for too
        result.output_tokens += response.usage.output_tokens
        result.cost_usd += cost_of(response.usage, response.model)  # lab 5: every input field, cache included

    def stream_reply(self, conversation_id: str, text: str, on_text: Callable[[str], None] = lambda delta: None) -> Reply:
        """Lab 5: the same reply, streamed. Each text delta goes to `on_text` as it arrives: a DRAFT for the screen.
        The Reply decides: only `answered` is an answer, and only an answered exchange enters the history."""
        history = self.histories.setdefault(conversation_id, [])
        user_turn = {"role": "user", "content": text}
        result = Reply(status="answered")
        try:
            if self.halted:
                raise Outcome("halted", "spend_limit")
            try:
                with self.client.messages.stream(**self._request(history + [user_turn], self.config.max_tokens)) as stream:
                    for delta in stream.text_stream:
                        on_text(delta)
                    response, request_id = stream.get_final_message(), stream.request_id
            except anthropic.APIError as exc:  # raised while iterating, after HTTP 200 too
                raise self._outcome(exc) from exc
            self._count(response, result, request_id)
            if response.stop_reason == "max_tokens":
                raise Outcome("cut_off", "max_tokens", result.request_id)  # already on screen: not regenerated
            if response.stop_reason == "refusal":
                category = response.stop_details.category if response.stop_details else None
                raise Outcome("declined", f"refusal:{category or 'unspecified'}", result.request_id)
            if response.stop_reason not in ("end_turn", "stop_sequence"):
                raise Outcome("failed", f"stop_reason:{response.stop_reason}", result.request_id)
        except Outcome as outcome:
            result.status, result.reason = outcome.status, outcome.reason
            result.request_id = outcome.request_id or result.request_id
            return result  # no text, and the history is untouched
        result.text = "".join(block.text for block in response.content if block.type == "text")
        if not result.text.strip():  # the draft on screen was blank: not an answer
            result.status, result.reason, result.text = "failed", "empty_reply", ""
            return result
        history += [user_turn, {"role": "assistant", "content": result.text}]
        return result
