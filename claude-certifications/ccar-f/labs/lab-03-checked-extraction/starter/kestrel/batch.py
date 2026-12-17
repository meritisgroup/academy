"""The nightly run on the Message Batches API: half the price, up to 24 hours (no faster promise), results in any order.

Today the night run calls messages.create 600 times in a row. Priya wants the lowest cost, matched to purchase
orders by the morning, and every invoice matched within 30 hours of arriving.

    python -m kestrel.batch submit INV-0701 INV-0702 INV-0703   # live, once build_requests is written
    python -m kestrel.batch collect msgbatch_...                # live, once match and to_resubmit are written
"""

import json
import sys
from datetime import date

import anthropic

from . import data
from .config import Config, PRICES
from .invoices import request_params, validate


def build_requests(invoices: dict[str, str], config: Config | None = None) -> list[dict]:
    """One request per invoice, custom_id = the file stem, the same parameters as the synchronous call."""
    raise NotImplementedError("TODO step 5")


def match(results) -> dict[str, object]:
    """Results by custom_id."""
    raise NotImplementedError("TODO step 5")


def outcomes(results) -> dict[str, list[str]]:
    """custom_ids grouped by result type (succeeded, errored, expired, canceled), for the morning report."""
    raise NotImplementedError("TODO step 5")


def to_resubmit(results) -> list[str]:
    """The custom_ids worth sending again in the next batch."""
    raise NotImplementedError("TODO step 5")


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
    """Longest interval between two submissions that keeps arrival-to-result within the SLA."""
    raise NotImplementedError("TODO step 5")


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
