"""A fake api.anthropic.com for offline tests.

The real SDK client talks to it through a mock HTTP transport, so the SDK's own retry
logic runs for real: a test can count how many HTTP calls a scenario really costs.
Every response carries a `request-id` header, `req_fake_<n>` for the n-th HTTP call.
"""

import json
from typing import Callable, Union

import anthropic
import httpx2

Step = Union[httpx2.Response, Exception, Callable[[dict], Union[httpx2.Response, Exception]]]


def error(status: int, error_type: str, error_code: str | None = None) -> httpx2.Response:
    body = {"type": error_type, "message": f"simulated {error_type}"}
    if error_code:
        body["details"] = {"error_code": error_code}
    # retry-after-ms keeps the SDK's backoff short in tests
    return httpx2.Response(status, json={"type": "error", "error": body}, headers={"retry-after-ms": "1"})


def rate_limited() -> httpx2.Response:
    return error(429, "rate_limit_error")


def spend_limit_reached() -> httpx2.Response:
    return error(429, "rate_limit_error", "enforced_spend_limit_reached")


def overloaded() -> httpx2.Response:
    return error(529, "overloaded_error")


def bad_request() -> httpx2.Response:
    return error(400, "invalid_request_error")


def timeout() -> Exception:
    return httpx2.ReadTimeout("simulated timeout")


def message(
    text: str = "A brake service is £45 at any of our workshops.",
    stop_reason: str = "end_turn",
    refusal_category: str | None = None,
    model: str | None = None,
    input_tokens: int = 1000,
    output_tokens: int = 200,
    refusal_details: bool = True,  # False: a refusal that carries no stop_details at all ("it can be absent")
) -> Callable[[dict], httpx2.Response]:
    def build(request: dict) -> httpx2.Response:
        content = [{"type": "text", "text": text}] if text else []
        stop_details = None
        if stop_reason == "refusal" and refusal_details:
            stop_details = {"type": "refusal", "category": refusal_category, "explanation": "simulated refusal"}
        return httpx2.Response(
            200,
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": model or request["model"],
                "content": content,
                "stop_reason": stop_reason,
                "stop_details": stop_details,
                "stop_sequence": None,
                "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            },
        )

    return build


def tool_turn(
    *uses: tuple[str, dict],
    text: str | None = None,
    thinking: str | None = None,
    stop_reason: str = "tool_use",
    input_tokens: int = 1000,
    output_tokens: int = 100,
) -> Callable[[dict], httpx2.Response]:
    """An assistant turn that calls tools: (name, input) pairs, in order, after an optional thinking block and text.
    Tool use ids are `toolu_<turn>_<index>`, where <turn> is the number of messages in the request."""

    def build(request: dict) -> httpx2.Response:
        content: list[dict] = []
        if thinking is not None:
            content.append({"type": "thinking", "thinking": thinking, "signature": "sig_fake_" + thinking[:8]})
        if text:
            content.append({"type": "text", "text": text})
        turn = len(request["messages"])
        for index, (name, tool_input) in enumerate(uses):
            content.append({"type": "tool_use", "id": f"toolu_{turn}_{index}", "name": name, "input": tool_input})
        return httpx2.Response(
            200,
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": request["model"],
                "content": content,
                "stop_reason": stop_reason,
                "stop_details": None,
                "stop_sequence": None,
                "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            },
        )

    return build


class FakeAPI:
    """Answers each HTTP call with the next step of `script`; once it is empty, with `then`."""

    MAX_CALLS = 50

    def __init__(self, script: list[Step] | None = None, then: Step | None = None):
        self.script = list(script or [])
        self.then = then
        self.requests: list[dict] = []
        self.unexpected = 0

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.calls > self.MAX_CALLS:  # stops a runaway loop instead of hanging the test run
            self.unexpected += 1
            return self._stamp(error(400, "invalid_request_error"))
        if self.script:
            step = self.script.pop(0)
        elif self.then is not None:
            step = self.then
        else:
            self.unexpected += 1
            return self._stamp(error(418, "invalid_request_error"))
        if callable(step) and not isinstance(step, Exception):
            step = step(body)
        if isinstance(step, Exception):
            raise step
        return self._stamp(step)

    def _stamp(self, response: httpx2.Response) -> httpx2.Response:
        response.headers["request-id"] = f"req_fake_{self.calls}"
        return response

    @property
    def calls(self) -> int:
        return len(self.requests)

    def models(self) -> list[str]:
        return [request["model"] for request in self.requests]

    def client(self) -> anthropic.Anthropic:
        """A real SDK client with default settings, wired to this fake."""
        return anthropic.Anthropic(
            api_key="test-key",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self)),
        )
