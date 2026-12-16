"""A fake api.anthropic.com for offline tests.

The real SDK client talks to it through a mock HTTP transport, so the SDK's own retry
logic runs for real: a test can count how many HTTP calls a scenario really costs.
"""

import itertools
import json
import threading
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
    context_management: dict | None = None,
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
                **({"context_management": context_management} if context_management else {}),
            },
        )

    return build


def system_text(request: dict) -> str:
    """The system prompt of a request, whether it was sent as a string or as text blocks (lab 6)."""
    system = request.get("system", "")
    return system if isinstance(system, str) else "".join(block["text"] for block in system)


def event_stream(message_json: dict) -> httpx2.Response:
    """The same message as the server-sent events of a streamed response (lab 6): the SDK rebuilds it."""
    events = [("message_start", {"type": "message_start", "message": {
        **message_json, "content": [], "stop_reason": None, "stop_details": None, "stop_sequence": None}})]
    for index, block in enumerate(message_json["content"]):
        if block["type"] == "text":
            events.append(("content_block_start", {"type": "content_block_start", "index": index,
                                                   "content_block": {"type": "text", "text": "", "citations": None}}))
            middle = len(block["text"]) // 2  # two deltas, so a test sees the text arrive in pieces
            for piece in (block["text"][:middle], block["text"][middle:]):
                events.append(("content_block_delta", {"type": "content_block_delta", "index": index,
                                                       "delta": {"type": "text_delta", "text": piece}}))
            for citation in block.get("citations") or []:
                events.append(("content_block_delta", {"type": "content_block_delta", "index": index,
                                                       "delta": {"type": "citations_delta", "citation": citation}}))
        else:
            events.append(("content_block_start", {"type": "content_block_start", "index": index,
                                                   "content_block": {**block, "input": {}}}))
            events.append(("content_block_delta", {"type": "content_block_delta", "index": index,
                                                   "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}}))
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    events.append(("message_delta", {
        "type": "message_delta",
        "delta": {"stop_reason": message_json["stop_reason"], "stop_sequence": None, "stop_details": message_json["stop_details"]},
        "usage": {"output_tokens": message_json["usage"]["output_tokens"]},
        "context_management": message_json.get("context_management"),
    }))
    events.append(("message_stop", {"type": "message_stop"}))
    body = "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events)
    return httpx2.Response(200, headers={"content-type": "text/event-stream", "request-id": "req_fake_stream"}, content=body.encode())


class ByRole:
    """One script per role (lab 7), the role read from the first line of the system prompt.

    Workers run in parallel: one shared script would be consumed in whatever order the threads reach it. Use it as
    `FakeAPI(then=ByRole({...}))`. A role with an empty script answers with its `then` step, if any.
    """

    def __init__(self, scripts: dict[str, list[Step]], then: dict[str, Step] | None = None):
        self.scripts = {role: list(steps) for role, steps in scripts.items()}
        self.then = then or {}
        self.lock = threading.Lock()

    def role(self, request: dict) -> str:
        first_line = system_text(request).split("\n", 1)[0]
        return next((role for role in [*self.scripts, *self.then] if role in first_line), "unknown")

    def __call__(self, request: dict) -> Union[httpx2.Response, Exception]:
        with self.lock:
            role = self.role(request)
            steps = self.scripts.get(role)
            step = steps.pop(0) if steps else self.then.get(role)
        if step is None:
            return error(418, "invalid_request_error")
        return step(request) if callable(step) and not isinstance(step, Exception) else step


class FakeAPI:
    """Answers each HTTP call with the next step of `script`; once it is empty, with `then`.

    A request with "stream": true gets the same answer as server-sent events.
    """

    MAX_CALLS = 50

    def __init__(self, script: list[Step] | None = None, then: Step | None = None):
        self.script = list(script or [])
        self.then = then
        self.requests: list[dict] = []
        self.headers: list[dict] = []  # lab 6: the anthropic-beta header is not in the body
        self.unexpected = 0

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        self.headers.append(dict(request.headers))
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
        if body.get("stream") and step.status_code == 200:
            return event_stream(json.loads(step.content))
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


class FakeBatches:
    """A fake Message Batches API (lab 6): create, retrieve until ended, results as JSONL.

    `answer(custom_id, params)` gives each request's result object, e.g. {"type": "succeeded", "message": ...}.
    The batch ends after `polls` retrievals, and the results come back in reverse order of submission,
    as the real API is free to do.
    """

    BATCH_ID = "msgbatch_fake"
    URL = f"https://api.anthropic.com/v1/messages/batches/{BATCH_ID}"

    def __init__(self, answer: Callable[[str, dict], dict], polls: int = 2):
        self.answer = answer
        self.polls = polls
        self.retrievals = 0
        self.submitted: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if request.method == "POST" and path == "/v1/messages/batches":
            self.submitted = json.loads(request.content)["requests"]
            return httpx2.Response(200, json=self.batch())
        if path == f"/v1/messages/batches/{self.BATCH_ID}":
            self.retrievals += 1
            return httpx2.Response(200, json=self.batch())
        if path == f"/v1/messages/batches/{self.BATCH_ID}/results":
            lines = [{"custom_id": item["custom_id"], "result": self.answer(item["custom_id"], item["params"])}
                     for item in reversed(self.submitted)]
            return httpx2.Response(200, content="\n".join(map(json.dumps, lines)).encode())
        return error(404, "not_found_error")

    def batch(self) -> dict:
        ended = self.retrievals >= self.polls
        count = len(self.submitted)
        return {
            "id": self.BATCH_ID, "type": "message_batch",
            "processing_status": "ended" if ended else "in_progress",
            "request_counts": {"processing": 0 if ended else count, "succeeded": count if ended else 0,
                               "errored": 0, "canceled": 0, "expired": 0},
            "created_at": "2026-12-20T02:00:00Z", "expires_at": "2026-12-21T02:00:00Z",
            "ended_at": "2026-12-20T02:09:00Z" if ended else None,
            "results_url": f"{self.URL}/results" if ended else None,
            "archived_at": None, "cancel_initiated_at": None,
        }

    def client(self) -> anthropic.Anthropic:
        return anthropic.Anthropic(api_key="test-key", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self)))


def batch_message(text: str, stop_reason: str = "end_turn", model: str = "claude-haiku-5-5") -> dict:
    """The message of a succeeded batch result."""
    stop_details = {"type": "refusal", "category": "cyber", "explanation": "simulated refusal"} if stop_reason == "refusal" else None
    return {"id": "msg_fake_batch", "type": "message", "role": "assistant", "model": model,
            "content": [{"type": "text", "text": text, "citations": None}] if text else [],
            "stop_reason": stop_reason, "stop_details": stop_details, "stop_sequence": None,
            "usage": {"input_tokens": 600, "output_tokens": 120}}
