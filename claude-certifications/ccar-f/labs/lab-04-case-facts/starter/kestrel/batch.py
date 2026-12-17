"""The nightly run on the Message Batches API: half the price, up to 24 hours (no faster promise), results in any order.

    result type   what happened                                       what the night run does
    ------------  --------------------------------------------------  ------------------------------------------
    succeeded     a Message came back                                 read its JSON, then validate() it
    errored       server error (api_error, overloaded_error...)       resubmit in the next batch
    errored       invalid_request_error                               do NOT resubmit: the request is wrong; fix it
    expired       not processed within 24 hours (not billed)          resubmit in the next batch; it misses its SLA
    canceled      someone canceled the batch                          report it: a person decided, no automatic retry

Results come back as a JSONL stream "not guaranteed to be in the same order as requests" (SDK 2.22.0): match them
by custom_id, never by position. A batch request is one Messages call: no tool loop runs inside it, so a retry
with the errors goes into the next batch, or runs synchronously.

    python -m kestrel.batch submit INV-0701 INV-0702 INV-0703   # live: a batch of 3 on Haiku 5.5, under 1 cent
    python -m kestrel.batch collect msgbatch_...                # live: status, then the results matched by id
"""

import json
import math
import re
import sys
from datetime import date

import anthropic

from . import data
from .config import Config, PRICES
from .invoices import request_params, validate

CUSTOM_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")  # the Batches API's custom_id format
RESUBMIT = ("errored", "expired")


def build_requests(invoices: dict[str, str], config: Config | None = None) -> list[dict]:
    """One request per invoice, custom_id = the file stem, the same parameters as the synchronous call."""
    config = config or Config()
    requests = []
    for stem, document in invoices.items():
        if not isinstance(stem, str) or not CUSTOM_ID.fullmatch(stem):
            raise ValueError(f"{stem!r} cannot be a custom_id: 1-64 letters, digits, - or _")
        requests.append({"custom_id": stem, "params": request_params(document, config)})
    return requests


def match(results) -> dict[str, object]:
    """Results by custom_id. Two results for one id, or a result without one, is an error: never guess."""
    matched: dict[str, object] = {}
    for result in results:
        custom_id = getattr(result, "custom_id", None)
        if not custom_id:
            raise ValueError("a result without custom_id cannot be matched to an invoice")
        if custom_id in matched:
            raise ValueError(f"two results for {custom_id}")
        matched[custom_id] = result
    return matched


def outcomes(results) -> dict[str, list[str]]:
    """custom_ids grouped by result type, for the morning report."""
    grouped: dict[str, list[str]] = {"succeeded": [], "errored": [], "expired": [], "canceled": []}
    for custom_id, result in match(results).items():
        grouped.setdefault(result.result.type, []).append(custom_id)
    return {kind: sorted(ids) for kind, ids in grouped.items()}


def to_resubmit(results) -> list[str]:
    """errored (unless the request itself was invalid) and expired; never succeeded or canceled."""
    resubmit = []
    for custom_id, result in match(results).items():
        kind = result.result.type
        if kind == "errored" and result.result.error.error.type == "invalid_request_error":
            continue  # the same request fails the same way
        if kind in RESUBMIT:
            resubmit.append(custom_id)
    return sorted(resubmit)


def read_invoice(result, document: str, today: date) -> tuple[dict | None, list]:
    """A succeeded result's invoice and its validate() errors; (None, []) for any other result."""
    if result.result.type != "succeeded":
        return None, []
    message = result.result.message
    text = next((block.text for block in message.content if block.type == "text"), None)
    try:
        invoice = json.loads(text) if message.stop_reason == "end_turn" and text else None
    except ValueError:
        invoice = None
    return invoice, validate(invoice, document, today)


def windows(sla_hours: float = 30, batch_hours: float = 24) -> float:
    """Longest interval between two submissions that keeps arrival-to-result within the SLA.

    An invoice that arrives just after a submission waits a whole interval, then the batch may take its full
    24 hours: interval + batch_hours <= sla_hours. Plan on the ceiling, not on the typical hour. A request that is
    not processed within the 24 hours expires and must be resubmitted: it then misses the SLA, so the ceiling is a
    limit on a result, never a promise of one."""
    for name, value in (("sla_hours", sla_hours), ("batch_hours", batch_hours)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a positive number of hours")
    if sla_hours <= batch_hours:
        raise ValueError(f"a batch can take {batch_hours} h: an SLA of {sla_hours} h needs synchronous calls")
    return float(sla_hours - batch_hours)


def nightly_cost(invoices: int, input_tokens: int, output_tokens: int, model: str, batch: bool) -> float:
    """USD for a night of `invoices`, at the measured tokens per invoice. Batches cost half."""
    price = PRICES[model]
    per_invoice = (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
    return invoices * per_invoice * (0.5 if batch else 1.0)


def main(argv: list[str]) -> None:
    client, config = anthropic.Anthropic(), Config()
    if argv[:1] == ["submit"]:
        stems = argv[1:] or ["INV-0701", "INV-0702", "INV-0703"]
        batch = client.messages.batches.create(requests=build_requests({s: data.invoices()[s] for s in stems}, config))
        print(f"{batch.id} {batch.processing_status}: collect with python -m kestrel.batch collect {batch.id}")
    elif argv[:1] == ["collect"] and len(argv) == 2:
        batch = client.messages.batches.retrieve(argv[1])
        print(f"{batch.id} {batch.processing_status} {batch.request_counts}")
        if batch.processing_status != "ended":
            return
        results = list(client.messages.batches.results(batch.id))
        print("order received:", [r.custom_id for r in results])
        today = date.fromisoformat(config.run_date)
        for custom_id, result in sorted(match(results).items()):
            invoice, errors = read_invoice(result, data.invoices()[custom_id], today)
            usage = result.result.message.usage if result.result.type == "succeeded" else None
            print(f"--- {custom_id}: {result.result.type}"
                  f"{'' if usage is None else f', {usage.input_tokens} in / {usage.output_tokens} out'}"
                  f"; checks: {[e.code for e in errors] or 'none'}")
        print("resubmit:", to_resubmit(results), "| report:", outcomes(results))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
