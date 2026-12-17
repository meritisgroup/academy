"""A fake api.anthropic.com for offline tests.

The real SDK client talks to it through a mock HTTP transport, so the SDK's own retry
logic runs for real: a test can count how many HTTP calls a scenario really costs.
Every response carries a `request-id` header, `req_fake_<n>` for the n-th HTTP call.

Lab 5 adds cache fields to `message()`, a streamed reply (`streamed()`, server-sent events, with an optional error
event after HTTP 200) and `FakeBatchAPI`, which serves the three Message Batches endpoints the SDK uses.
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
    cache_creation_input_tokens: int | None = None,
    cache_read_input_tokens: int | None = None,
    refusal_details: bool = True,  # False: a refusal that carries no stop_details at all ("it can be absent")
) -> Callable[[dict], httpx2.Response]:
    def build(request: dict) -> httpx2.Response:
        return httpx2.Response(200, json=message_body(request.get("model", ""), text, stop_reason, refusal_category,
                                                      model, input_tokens, output_tokens, cache_creation_input_tokens,
                                                      cache_read_input_tokens, refusal_details))

    return build


def message_body(requested_model, text, stop_reason="end_turn", refusal_category=None, model=None, input_tokens=1000,
                 output_tokens=200, cache_creation_input_tokens=None, cache_read_input_tokens=None,
                 refusal_details=True) -> dict:
    """The JSON of a Message, as the API returns it (also the `message` of a succeeded batch result)."""
    content = [{"type": "text", "text": text}] if text else []
    stop_details = None
    if stop_reason == "refusal" and refusal_details:
        stop_details = {"type": "refusal", "category": refusal_category, "explanation": "simulated refusal"}
    usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
    if cache_creation_input_tokens is not None:
        usage["cache_creation_input_tokens"] = cache_creation_input_tokens
    if cache_read_input_tokens is not None:
        usage["cache_read_input_tokens"] = cache_read_input_tokens
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model or requested_model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_details": stop_details,
        "stop_sequence": None,
        "usage": usage,
    }


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def streamed(
    *chunks: str,
    stop_reason: str = "end_turn",
    error_after: int | None = None,
    error_type: str = "overloaded_error",
    input_tokens: int = 1000,
    output_tokens: int = 200,
    cache_read_input_tokens: int | None = None,
) -> Callable[[dict], httpx2.Response]:
    """A streamed reply: HTTP 200, then server-sent events, one text delta per chunk. With `error_after=n`, an `error`
    event follows the n-th chunk and the stream ends there, as the API does when it is overloaded mid-reply."""

    def build(request: dict) -> httpx2.Response:
        usage = {"input_tokens": input_tokens, "output_tokens": 1}
        if cache_read_input_tokens is not None:
            usage["cache_read_input_tokens"] = cache_read_input_tokens
        start = {"id": "msg_fake", "type": "message", "role": "assistant", "model": request["model"], "content": [],
                 "stop_reason": None, "stop_sequence": None, "usage": usage}
        events = [_sse("message_start", {"type": "message_start", "message": start}),
                  _sse("content_block_start", {"type": "content_block_start", "index": 0,
                                               "content_block": {"type": "text", "text": ""}}),
                  _sse("ping", {"type": "ping"})]
        for number, chunk in enumerate(chunks, start=1):
            events.append(_sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                       "delta": {"type": "text_delta", "text": chunk}}))
            if number == error_after:
                events.append(_sse("error", {"type": "error", "error": {"type": error_type, "message": "simulated"}}))
                break
        else:
            events += [_sse("content_block_stop", {"type": "content_block_stop", "index": 0}),
                       _sse("message_delta", {"type": "message_delta",
                                              "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                                              "usage": {"output_tokens": output_tokens}}),
                       _sse("message_stop", {"type": "message_stop"})]
        return httpx2.Response(200, content="".join(events).encode(), headers={"content-type": "text/event-stream"})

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
        body = json.loads(request.content) if request.content else {}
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


class FakeBatchAPI:
    """The Message Batches endpoints: create, retrieve (in progress for `polls` retrievals, then ended) and results.
    `outcome(custom_id, params)` gives each request's result: a dict such as {"type": "succeeded", "message": {...}}.
    The results come back in the order `order(custom_ids)` returns (default: reversed, never the submitted order)."""

    BATCH_ID = "msgbatch_fake_1"

    def __init__(self, outcome: Callable[[str, dict], dict], polls: int = 0,
                 order: Callable[[list[str]], list[str]] = lambda ids: list(reversed(ids)), extra: list[dict] | None = None):
        self.outcome, self.polls, self.order, self.extra = outcome, polls, order, list(extra or [])
        self.calls: list[tuple[str, str]] = []  # (method, path) of every HTTP call
        self.submitted: list[dict] = []  # the batch requests: {"custom_id", "params"}

    def _batch(self, ended: bool) -> dict:
        counts = {"processing": 0 if ended else len(self.submitted), "succeeded": 0, "errored": 0, "canceled": 0,
                  "expired": 0}
        return {"id": self.BATCH_ID, "type": "message_batch", "processing_status": "ended" if ended else "in_progress",
                "request_counts": counts, "created_at": "2027-03-22T02:00:00Z", "expires_at": "2027-03-23T02:00:00Z",
                "ended_at": "2027-03-22T02:09:00Z" if ended else None, "cancel_initiated_at": None, "archived_at": None,
                "results_url": f"https://api.anthropic.com/v1/messages/batches/{self.BATCH_ID}/results" if ended else None}

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        self.calls.append((request.method, path))
        headers = {"request-id": f"req_fake_{len(self.calls)}"}
        if request.method == "POST" and path == "/v1/messages/batches":
            self.submitted = json.loads(request.content)["requests"]
            return httpx2.Response(200, json=self._batch(ended=False), headers=headers)
        if request.method == "GET" and path == f"/v1/messages/batches/{self.BATCH_ID}":
            ended = self.polls <= 0
            self.polls -= 1
            return httpx2.Response(200, json=self._batch(ended), headers=headers)
        if request.method == "GET" and path == f"/v1/messages/batches/{self.BATCH_ID}/results":
            by_id = {item["custom_id"]: item for item in self.submitted}
            lines = [{"custom_id": custom_id, "result": self.outcome(custom_id, by_id[custom_id]["params"])}
                     for custom_id in self.order(list(by_id))] + self.extra
            return httpx2.Response(200, content="\n".join(json.dumps(line) for line in lines).encode(),
                                   headers={**headers, "content-type": "application/binary"})
        return httpx2.Response(418, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                     "message": f"unexpected {request.method} {path}"}},
                               headers=headers)

    def post_messages(self) -> int:
        """HTTP calls to /v1/messages: a batch makes none."""
        return sum(1 for method, path in self.calls if path == "/v1/messages")

    def client(self) -> anthropic.Anthropic:
        return anthropic.Anthropic(
            api_key="test-key",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self)),
        )
