"""A fake api.anthropic.com for offline tests.

The real SDK client talks to it through a mock HTTP transport, so the SDK's own retry
logic runs for real: a test can count how many HTTP calls a scenario really costs.
"""

import itertools
import json
from typing import Callable, Union

import anthropic
import httpx2

REQUEST_IDS = itertools.count(1)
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


def cite(source: str = "kb/delays", cited_text: str = "simulated cited passage", index: int = 0) -> dict:
    """A citation of a search_result block, as the API returns it on a text block."""
    return {
        "type": "search_result_location",
        "source": source,
        "title": None,
        "cited_text": cited_text,
        "search_result_index": index,
        "start_block_index": 0,
        "end_block_index": 1,
    }


def message(
    text: str = "Hello, here is your answer.\n\nFernbrook Support",
    stop_reason: str = "end_turn",
    tool_uses: list[tuple[str, dict]] | None = None,
    refusal_category: str | None = None,
    model: str | None = None,
    citations: list[dict] | None = None,
    usage: dict | None = None,
) -> Callable[[dict], httpx2.Response]:
    def build(request: dict) -> httpx2.Response:
        content = [{"type": "text", "text": text, "citations": citations}] if text else []
        for index, (name, tool_input) in enumerate(tool_uses or []):
            content.append({"type": "tool_use", "id": f"toolu_{index}", "name": name, "input": tool_input})
        stop_details = None
        if stop_reason == "refusal":
            stop_details = {"type": "refusal", "category": refusal_category, "explanation": "simulated refusal"}
        return httpx2.Response(
            200,
            headers={"request-id": f"req_fake_{next(REQUEST_IDS)}"},  # the SDK reads it into the span and _request_id
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": model or request["model"],
                "content": content,
                "stop_reason": stop_reason,
                "stop_details": stop_details,
                "stop_sequence": None,
                "usage": usage or {"input_tokens": 1000, "output_tokens": 200},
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
            return error(400, "invalid_request_error")
        if self.script:
            step = self.script.pop(0)
        elif self.then is not None:
            step = self.then
        else:
            self.unexpected += 1
            return error(418, "invalid_request_error")
        if callable(step) and not isinstance(step, Exception):
            step = step(body)
        if isinstance(step, Exception):
            raise step
        return step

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
