"""Contractor invoices to JSON for accounts payable: Colm's spike.

It works on a good day: structured outputs return JSON that always parses. Whether the values are right, nothing
checks. When the purchase order comes back empty, the spike asks again, with the same request.
"""

import copy
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import anthropic

from .config import Config, cost_usd

TRADES = ("plumbing", "electrical", "damp", "gas", "roofing")
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"

# Colm's spike (kept for the measurement): every field required, five trades and nothing else.
SPIKE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        **{name: {"type": "string"} for name in ("supplier_name", "invoice_number", "invoice_date", "po_reference",
                                                 "vat_number")},
        "category": {"type": "string", "enum": ["plumbing", "electrical", "damp", "gas", "roofing"]},
        "line_items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"description": {"type": "string"}, "amount": {"type": "number"}},
            "required": ["description", "amount"]}},
        **{name: {"type": "number"} for name in ("net_total", "vat_amount", "stated_total")},
    },
    "required": ["supplier_name", "invoice_number", "invoice_date", "po_reference", "vat_number", "category",
                 "line_items", "net_total", "vat_amount", "stated_total"],
}

# Wednesday 6 January, Colm: "so that no amount can ever be negative". The night run has failed since.
# TODO step 1: the schema accounts payable can trust (null branches, other and unclear, category_detail).
INVOICE_SCHEMA = copy.deepcopy(SPIKE_SCHEMA)
for _amount in ("net_total", "vat_amount", "stated_total"):
    INVOICE_SCHEMA["properties"][_amount]["minimum"] = 0
INVOICE_SCHEMA["properties"]["line_items"]["items"]["properties"]["amount"]["minimum"] = 0


@dataclass(frozen=True)
class Error:
    code: str
    field: str
    detail: str

    def line(self) -> str:
        return f"- {self.code} ({self.field}): {self.detail}"


@dataclass
class Extraction:
    status: str
    invoice: dict | None = None
    errors: list[Error] = field(default_factory=list)  # what is left after the last call
    first_errors: list[Error] = field(default_factory=list)  # what the first call got wrong
    calls: int = 0
    cost_usd: float = 0.0


def load_prompt(name: str = "extract_v0.txt") -> str:  # TODO step 2: extract_v1.txt
    return (PROMPTS / name).read_text(encoding="utf-8")


def request_params(document: str, config: Config, system: str | None = None) -> dict:
    """One extraction request. The same parameters go to messages.create and to a batch."""
    return {
        "model": config.cheap_model,
        "max_tokens": config.extract_max_tokens,
        "system": system if system is not None else load_prompt(),
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": INVOICE_SCHEMA}},
        "messages": [{"role": "user", "content": f"<invoice>\n{document}\n</invoice>"}],
    }


def validate(invoice, document: str, today: date) -> list[Error]:
    """Every value checked against arithmetic, the calendar and the document. [] means the invoice can be paid."""
    raise NotImplementedError("TODO step 3: sums, VAT, dates, VAT number, values not in the document (README table: signs, exact tokens, printed dates, zero, null VAT, category)")


def feedback(errors: list[Error]) -> str:
    """The retry's message: the exact errors, and what the model may and may not do about them."""
    raise NotImplementedError("TODO step 4")


def extract(document: str, client: anthropic.Anthropic, config: Config | None = None,
            system: str | None = None) -> Extraction:
    """Colm's spike. TODO step 4: validate, one retry that carries the errors, no retry for an absent value."""
    config = config or Config()
    params = request_params(document, config, system)
    result = Extraction(status="accepted")
    for _ in range(3):  # "if the PO is empty, ask again"
        response = client.messages.create(**params)
        result.calls += 1
        result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        text = next((block.text for block in response.content if block.type == "text"), "{}")
        result.invoice = json.loads(text)
        if result.invoice.get("po_reference"):
            break
    return result
