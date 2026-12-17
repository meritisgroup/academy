"""Measure extraction on the 12 sample invoices against what a careful clerk keyed (live).

    python -m kestrel.invoice_check --v0               # Colm's spike: "be accurate", every field a string
    python -m kestrel.invoice_check                    # extract(): prompt v1, INVOICE_SCHEMA, validate, one retry
    python -m kestrel.invoice_check --schema-only      # extract() with the new schema but Colm's prompt
    python -m kestrel.invoice_check INV-0702 INV-0711  # some invoices only
    python -m kestrel.invoice_check --sonnet ...       # on Sonnet 5.5 instead of Haiku 5.5

    column      what it counts
    ----------  -------------------------------------------------------------------------------------------
    wrong       fields that differ from data/invoices/expected.json (amounts to the penny, items as a list)
    status      extract()'s verdict; the spike has none: it accepts whatever parses
    checks      the codes validate() reports on the first output (v0: validate() run after the fact)
"""

import json
import sys
from datetime import date

import anthropic

from . import data
from .config import Config, cost_usd
from .invoices import SPIKE_SCHEMA, extract, load_prompt, request_params, validate

FIELDS = ("invoice_number", "invoice_date", "po_reference", "vat_number", "category", "category_detail",
          "net_total", "vat_amount", "stated_total")


def spike(document: str, client: anthropic.Anthropic, config: Config) -> tuple[dict | None, float]:
    params = request_params(document, config, system=load_prompt("extract_v0.txt"))
    params["output_config"] = {"effort": "low", "format": {"type": "json_schema", "schema": SPIKE_SCHEMA}}
    response = client.messages.create(**params)
    text = next((block.text for block in response.content if block.type == "text"), "")
    try:
        invoice = json.loads(text)
    except ValueError:
        invoice = None
    return invoice, cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)


def _same(value, expected) -> bool:
    if isinstance(expected, (int, float)) and isinstance(value, (int, float)) and not isinstance(value, bool):
        return abs(value - expected) < 0.005
    return value == expected


def _detail_matches(value, expected: dict) -> bool:
    """category_detail is free text: 'security locksmith' names the trade 'locksmith'."""
    if expected["category"] != "other":
        return value is None
    return isinstance(value, str) and expected["category_detail"] in value.lower()


def wrong_fields(invoice: dict | None, expected: dict) -> list[str]:
    """Fields that differ from what the clerk keyed, as 'field: got X, expected Y'."""
    if not isinstance(invoice, dict):
        return ["invoice: no JSON"]
    wrong = [f"{name}: got {invoice.get(name)!r}, expected {expected[name]!r}"
             for name in FIELDS if not _same(invoice.get(name), expected[name])
             and not (name == "category_detail" and _detail_matches(invoice.get(name), expected))]
    items = [item.get("amount") for item in invoice.get("line_items") or [] if isinstance(item, dict)]
    if len(items) != len(expected["line_items"]) or not all(map(_same, items, expected["line_items"])):
        wrong.append(f"line_items: got {items}, expected {expected['line_items']}")
    return wrong


def main(argv: list[str]) -> None:
    config = Config()
    if "--sonnet" in argv:
        config.cheap_model = config.model
    client = anthropic.Anthropic()
    expected = data.expected_invoices()
    stems = [arg for arg in argv if not arg.startswith("--")] or sorted(expected)
    total_cost, right = 0.0, 0
    for stem in stems:
        document = data.invoices()[stem]
        if "--v0" in argv:
            invoice, cost = spike(document, client, config)
            status = "accepted (the spike checks nothing)"
            try:
                codes = [e.code for e in validate(invoice, document, date.fromisoformat(config.run_date))]
            except NotImplementedError:
                codes = ["(validate() not written yet)"]
        else:
            system = load_prompt("extract_v0.txt") if "--schema-only" in argv else None
            result = extract(document, client, config, system)
            invoice, cost, status = result.invoice, result.cost_usd, f"{result.status} in {result.calls} call(s)"
            codes = [e.code for e in result.first_errors]
            if result.status != "accepted":
                status += "; left: " + ("none" if not result.errors else ", ".join(e.line()[2:] for e in result.errors))
        total_cost += cost
        wrong = wrong_fields(invoice, expected[stem])
        right += not wrong
        print(f"--- {stem} ({expected[stem]['layout']}): {status}, ${cost:.4f}"
              f"{'' if not codes else '; first checks: ' + ', '.join(sorted(set(codes)))}")
        for line in wrong:
            print(f"    wrong {line}")
    print(f"=== {right}/{len(stems)} invoices entirely right on {config.cheap_model}, ${total_cost:.4f}")


if __name__ == "__main__":
    main(sys.argv[1:])
