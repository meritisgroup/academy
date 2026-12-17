"""A fake api.anthropic.com for offline tests.

The real SDK client talks to it through a mock HTTP transport, so the SDK's own retry
logic runs for real: a test can count how many HTTP calls a scenario really costs.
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


# Lab 4: limit errors as the rate limits page documents them (checked 2026-12-17), and streamed answers.


def limit_error(status: int, error_type: str, message: str, error_code: str | None = None,
                headers: dict | None = None) -> httpx2.Response:
    body = {"type": error_type, "message": message}
    if error_code:
        body["details"] = {"error_code": error_code}
    return httpx2.Response(status, json={"type": "error", "error": body, "request_id": "req_fake"},
                           headers=headers or {})


def tier_spend_cap() -> httpx2.Response:
    # The tier's monthly cap: 429, no retry-after header, error_code enforced_spend_limit_reached.
    return limit_error(429, "rate_limit_error", "You have reached your API usage limits: your organization has crossed "
                       "its monthly API usage threshold, set based on your organization's API tier. You will regain "
                       "access on 2027-03-01 at 00:00 UTC.", "enforced_spend_limit_reached")


def org_spend_limit() -> httpx2.Response:
    # A spend limit you set for the organisation: 400 invalid_request_error.
    return limit_error(400, "invalid_request_error", "You have reached your specified API usage limits. You will "
                       "regain access on 2027-03-01 at 00:00 UTC.")


def workspace_spend_limit() -> httpx2.Response:
    # A spend limit you set for one workspace: 400 invalid_request_error, that workspace only.
    return limit_error(400, "invalid_request_error", "You have reached your specified workspace API usage limits. "
                       "You will regain access on 2027-03-01 at 00:00 UTC.")


def rate_limit(retry_after: str = "0", error_code: str | None = None) -> httpx2.Response:
    return limit_error(429, "rate_limit_error", "Number of request tokens has exceeded your per-minute rate limit",
                       error_code, {"retry-after": retry_after})


def streamed(text: str = '{"ok": true}', error_type: str | None = None) -> Callable[[dict], httpx2.Response]:
    """A 200 server-sent-event stream; with `error_type`, an error event after half the text, as the streaming
    docs show for an overloaded_error."""
    def build(request: dict) -> httpx2.Response:
        half = len(text) // 2
        events = [
            ("message_start", {"type": "message_start", "message": {
                "id": "msg_fake", "type": "message", "role": "assistant", "model": request["model"], "content": [],
                "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 1}}}),
            ("content_block_start", {"type": "content_block_start", "index": 0,
                                     "content_block": {"type": "text", "text": ""}}),
            ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                     "delta": {"type": "text_delta", "text": text[:half]}}),
        ]
        if error_type:
            events.append(("error", {"type": "error", "error": {"type": error_type, "message": "Overloaded"}}))
        else:
            events += [
                ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                         "delta": {"type": "text_delta", "text": text[half:]}}),
                ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                   "usage": {"output_tokens": 200}}),
                ("message_stop", {"type": "message_stop"}),
            ]
        body = "".join(f"event: {name}\ndata: {json.dumps(payload)}\n\n" for name, payload in events)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode("utf-8"))

    return build


def message(
    text: str = "Hello, here is your answer.\n\nVerdanne Safety Desk",
    stop_reason: str = "end_turn",
    tool_uses: list[tuple[str, dict]] | None = None,
    refusal_category: str | None = None,
    model: str | None = None,
) -> Callable[[dict], httpx2.Response]:
    def build(request: dict) -> httpx2.Response:
        content = [{"type": "text", "text": text}] if text else []
        for index, (name, tool_input) in enumerate(tool_uses or []):
            content.append({"type": "tool_use", "id": f"toolu_{index}", "name": name, "input": tool_input})
        stop_details = None
        if stop_reason == "refusal":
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
                "usage": {"input_tokens": 1000, "output_tokens": 200},
            },
        )

    return build


class RunawayCalls(BaseException):
    """Not an Exception on purpose: the code under test must not be able to swallow it with `except Exception`."""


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
        if self.calls > self.MAX_CALLS:  # a runaway retry loop fails the test instead of hanging the run
            self.unexpected += 1
            raise RunawayCalls(f"more than {self.MAX_CALLS} calls: a retry or turn bound is missing")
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
