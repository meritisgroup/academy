"""The weekly literature screening as a Message Batch, and the join of its results.

    result (batch processing docs, checked 2026-12-17)   billed   what we do                        reason
    --------------------------------------------------   ------   -------------------------------   ---------------------
    succeeded                                            yes      keep, never resubmit              succeeded
    succeeded but cut (max_tokens), refused, or no text  yes      report: resubmitting repeats it   unusable:<why>
    errored, invalid_request_error                       no       report: the same request fails    fix_request
    errored, any other error                             no       resubmit                          resubmit:errored
    expired (not processed within 24 h)                  no       resubmit                          resubmit:expired
    canceled (a person canceled the batch)               no       report: a person decided          canceled
    no result line, or a line we cannot read             -        resubmit                          resubmit:missing
    a type we do not know                                -        resubmit                          resubmit:unknown
    a result for a custom_id we never sent               -        report                            unexpected_result

Results come back in any order: join on `custom_id` (1 to 64 characters of letters, digits, hyphens and
underscores, unique in the batch), never on position. Results stay downloadable for 29 days after creation.
A batch is only for what may wait 24 hours and is not PHI (router.route).
"""

import copy
import json
import re
import time
from dataclasses import dataclass, field

import anthropic

from .config import Config
from .prompt import check_request
from .router import route

CUSTOM_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
NOT_BATCHABLE = ("stream", "speed", "fallbacks")  # parameters the Batches API does not support
BATCH_MAX_BYTES = 256 * 1024 * 1024  # "up to 100,000 requests or 256 MB, whichever comes first"

SCREEN_SYSTEM = """You screen published abstracts for the Verdanne Safety Desk. Decide whether the abstract reports
an adverse event in a patient or a volunteer exposed to the product named. Answer only from the abstract."""

SCREEN_SCHEMA = {
    "type": "object",
    "properties": {"relevant": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["relevant", "reason"],
    "additionalProperties": False,
}


def screening_params(abstract: dict, config: Config | None = None) -> dict:
    """One literature screening request: public data, cheap model, structured verdict."""
    config = config or Config()
    return {
        "model": config.cheap_model,
        "max_tokens": 512,
        "system": SCREEN_SYSTEM,
        "messages": [{"role": "user", "content": f"Product: {abstract['product']}\n\nTitle: {abstract['title']}\n\n"
                                                 f"{abstract['text']}"}],
        "output_config": {"effort": config.effort, "format": {"type": "json_schema", "schema": SCREEN_SCHEMA}},
    }


def build_batch(job: dict, items: list, config: Config | None = None) -> list[dict]:
    """`items`: (custom_id, params) pairs. ValueError with the reason when the job may not be batched or an item
    is wrong: nothing is half-built."""
    config = config or Config()
    decision = route(job, config)
    if decision.surface != "message_batches":
        raise ValueError(f"{decision.reasons[0]}: {decision.job} goes to {decision.surface} in {decision.organization}")
    if not isinstance(items, (list, tuple)) or not items:
        raise ValueError("batch_empty")
    if len(items) > config.batch_max_requests:
        raise ValueError(f"batch_too_large: {len(items)} > {config.batch_max_requests}")
    batch, seen = [], set()
    for item in items:
        custom_id, params = item if isinstance(item, (list, tuple)) and len(item) == 2 else (None, None)
        if not isinstance(custom_id, str) or not CUSTOM_ID.fullmatch(custom_id):
            raise ValueError(f"custom_id_invalid:{custom_id!r}")
        if custom_id in seen:
            raise ValueError(f"custom_id_duplicate:{custom_id}")
        if not isinstance(params, dict):
            raise ValueError(f"params_invalid:{custom_id}")
        for name in NOT_BATCHABLE:
            if name in params:
                raise ValueError(f"param_not_batchable:{name}")
        max_tokens = params.get("max_tokens")  # "max_tokens: 0 is not supported inside a batch"
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError(f"max_tokens_invalid:{custom_id}")
        check_request(params)  # no prefill (lab 2): the batch would only report it when it ends
        seen.add(custom_id)
        batch.append({"custom_id": custom_id, "params": copy.deepcopy(params)})
    if len(json.dumps(batch, ensure_ascii=False).encode("utf-8")) > BATCH_MAX_BYTES:
        raise ValueError(f"batch_too_large:bytes > {BATCH_MAX_BYTES}")
    return batch


@dataclass
class Joined:
    succeeded: dict[str, dict] = field(default_factory=dict)  # custom_id -> message
    unusable: dict[str, dict] = field(default_factory=dict)  # custom_id -> message that succeeded but holds no answer
    resubmit: list[dict] = field(default_factory=list)  # the original requests, in the order they were sent
    reasons: dict[str, str] = field(default_factory=dict)  # custom_id -> reason (table above)
    notes: list[str] = field(default_factory=list)  # duplicate_result:<id>, unparsable_line:<n>


def _lines(results: object) -> list:
    if isinstance(results, str):
        return [line for line in results.splitlines() if line.strip()]
    if isinstance(results, (list, tuple)):
        return list(results)
    raise ValueError("results_unreadable: a JSONL text or a list of results")


def _outcome(result: object) -> str:
    if not isinstance(result, dict):
        return "resubmit:unknown"
    kind = result.get("type")
    if kind == "succeeded":
        message = result.get("message")
        if not isinstance(message, dict):
            return "resubmit:unknown"
        stop = message.get("stop_reason")
        if stop not in (None, "end_turn"):  # max_tokens: cut JSON; refusal: no answer. Both are billed.
            return f"unusable:{stop}"
        content = message.get("content")
        has_text = isinstance(content, list) and any(isinstance(block, dict) and block.get("type") == "text"
                                                     for block in content)
        return "succeeded" if has_text else "unusable:no_answer"
    if kind == "errored":
        error = result.get("error")
        inner = error.get("error") if isinstance(error, dict) else None
        return "fix_request" if isinstance(inner, dict) and inner.get("type") == "invalid_request_error" \
            else "resubmit:errored"
    if kind == "expired":
        return "resubmit:expired"
    if kind == "canceled":
        return "canceled"
    return "resubmit:unknown"


def join_results(requests: list[dict], results: object) -> Joined:
    if not isinstance(requests, (list, tuple)):
        raise ValueError("requests_invalid: a list of the requests that were sent")
    sent = {}
    for request in requests:
        custom_id = request.get("custom_id") if isinstance(request, dict) else None
        if not isinstance(custom_id, str) or custom_id in sent:
            raise ValueError(f"requests_invalid: {custom_id!r} missing or sent twice")
        sent[custom_id] = request
    joined = Joined()
    for number, line in enumerate(_lines(results), start=1):
        try:
            record = json.loads(line) if isinstance(line, str) else line
        except json.JSONDecodeError:
            joined.notes.append(f"unparsable_line:{number}")
            continue
        custom_id = record.get("custom_id") if isinstance(record, dict) else None
        if not isinstance(custom_id, str):
            joined.notes.append(f"unparsable_line:{number}")
            continue
        if custom_id not in sent:
            joined.reasons[custom_id] = "unexpected_result"
            continue
        outcome = _outcome(record.get("result"))
        if custom_id in joined.reasons:
            joined.notes.append(f"duplicate_result:{custom_id}")
            if joined.reasons[custom_id] == "succeeded" or outcome != "succeeded":
                continue  # a success is never undone, and the first failure stands
        joined.reasons[custom_id] = outcome
        if outcome == "succeeded":
            joined.succeeded[custom_id] = record["result"]["message"]
            joined.unusable.pop(custom_id, None)
        elif outcome.startswith("unusable:"):
            joined.unusable[custom_id] = record["result"]["message"]
    for custom_id in sent:
        joined.reasons.setdefault(custom_id, "resubmit:missing")
    joined.resubmit = [sent[custom_id] for custom_id in sent if joined.reasons[custom_id].startswith("resubmit:")]
    return joined


def verdict(message: dict) -> dict | None:
    """The screening answer of a succeeded result, or None when it is not the expected JSON."""
    try:
        text = next(block["text"] for block in message.get("content", []) if block.get("type") == "text")
        answer = json.loads(text)
    except (StopIteration, AttributeError, TypeError, KeyError, json.JSONDecodeError):
        return None
    return answer if isinstance(answer, dict) and isinstance(answer.get("relevant"), bool) else None


def submit_and_join(client: anthropic.Anthropic, batch: list[dict], poll_seconds: float = 10,
                    timeout_seconds: float = 900) -> tuple[str, Joined, float]:
    """Create the batch, poll until processing_status is "ended", then join its results. Live only."""
    started = time.monotonic()
    created = client.messages.batches.create(requests=batch)
    status = created
    while status.processing_status != "ended":
        if time.monotonic() - started > timeout_seconds:
            raise TimeoutError(f"batch {created.id} still {status.processing_status}; poll it again later")
        time.sleep(poll_seconds)
        status = client.messages.batches.retrieve(created.id)
    results = [result.model_dump(mode="json") for result in client.messages.batches.results(created.id)]
    return created.id, join_results(batch, results), time.monotonic() - started
