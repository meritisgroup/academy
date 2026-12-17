"""The weekly literature screening as a Message Batch, and the join of its results.

The week-5 results file (data/batch-results.jsonl) came back out of order, with one line twice and one cut short.
The batch processing page (checked 2026-12-17) lists four result types: succeeded, errored, canceled, expired;
only succeeded is billed. The README's step 3 table says what to do with each.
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
    """`items`: (custom_id, params) pairs -> [{"custom_id", "params"}]. ValueError with the reason when the job may
    not be batched (route's first reason) or an item is wrong: batch_empty, batch_too_large,
    custom_id_invalid:<id>, custom_id_duplicate:<id>, params_invalid:<id>, max_tokens_invalid:<id> (a batch
    needs max_tokens >= 1), param_not_batchable:<name>, prefill_not_supported, batch_too_large:bytes (the
    serialised batch is over BATCH_MAX_BYTES)."""
    raise NotImplementedError("TODO lab 4 step 3: refuse now what the batch would only report when it ends")


@dataclass
class Joined:
    succeeded: dict[str, dict] = field(default_factory=dict)  # custom_id -> message
    unusable: dict[str, dict] = field(default_factory=dict)  # custom_id -> a succeeded message that holds no answer
    resubmit: list[dict] = field(default_factory=list)  # the original requests, in the order they were sent
    reasons: dict[str, str] = field(default_factory=dict)  # custom_id -> reason (table above)
    notes: list[str] = field(default_factory=list)  # duplicate_result:<id>, unparsable_line:<n>


def _lines(results: object) -> list:
    if isinstance(results, str):
        return [line for line in results.splitlines() if line.strip()]
    if isinstance(results, (list, tuple)):
        return list(results)
    raise ValueError("results_unreadable: a JSONL text or a list of results")


def join_results(requests: list[dict], results: object) -> Joined:
    """Join by custom_id; reasons per custom_id, resubmit in the order sent, notes duplicate_result:<id> and
    unparsable_line:<n>. A result that succeeded but was cut (`stop_reason` max_tokens), refused, or holds no
    text is not `succeeded`: its reason is `unusable:<max_tokens|refusal|no_answer>`, it goes to `unusable`, never
    to `resubmit` (a person decides). ValueError (requests_invalid) when `requests` is not a list, or a request
    has no custom_id or two share one."""
    raise NotImplementedError("TODO lab 4 step 3: by custom_id, never by position; succeeded never resubmitted")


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
