"""Contractor invoices to JSON for accounts payable: a schema the API enforces, checks the code enforces.

Structured outputs guarantee the shape (valid JSON, the schema's fields and types). They guarantee nothing about
the values: a total that does not add up, a date read month-first, a VAT number that is not on the invoice all
come back as valid JSON. The code checks the values, and a retry sends the exact errors back.

    validate() code    field              when                                                  retry?
    -----------------  -----------------  ----------------------------------------------------  ------------------
    sum_mismatch       line_items         the items do not add up to net_total (within 0.01)    yes, once
    sum_mismatch       stated_total       net_total + vat_amount is not stated_total            yes, once
    vat_mismatch       vat_amount         VAT is not 20 % of net_total (within 0.01)            yes, once
    bad_date           invoice_date       not a real YYYY-MM-DD date                            yes, once
    future_date        invoice_date       after the run date (03/01/27 read as 1 March)         yes, once
    invented_value     invoice_date       a real date the invoice does not print (day-first     yes, once
                                          forms, "4th January 2027", "4 Jan 2027", ISO)
    zero_total         net_total,         an invoice for nothing (the model gave up and wrote   yes, once
                       stated_total       0), however well the zeros add up
    bad_vat_number     vat_number         present, and not GB followed by 9 digits              yes, once
    invented_value     <field>            a value the document does not contain, signs and      yes, once
                                          digits as printed (a credit is -35.00 or (35.00))
    missing_value      vat_number,        null, although the invoice prints a VAT number (or    yes, once
                       vat_amount         a VAT line with an amount)
    invented_value     po_reference,      not the exact token printed (no prefix, no re-casing  yes, once
                       invoice_number     or re-spacing); a PO is PO- and 5 digits; the invoice
                                          number is not a PO or a job reference
    not_in_source      po_reference,      null: the invoice does not show it, and accounts      NO: a person asks
                       invoice_number     payable needs it to match the order                   the supplier
    malformed          <field>            not the type the schema promised, a category outside  yes, once
                                          the list, "other" without a detail (fail closed)

    extract() status            when
    --------------------------  -----------------------------------------------------------------
    accepted                    the first output passes every check
    corrected_on_retry          the retry, which carried the document, the output and the errors, passes
    needs_human/not_in_source   the only errors left are values absent from the invoice (no retry for those)
    needs_human/still_invalid   errors left after the one retry
    needs_human/no_output       no JSON came back (max_tokens, refusal, unexpected stop)
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import anthropic

from .config import Config, cost_usd

TRADES = ("plumbing", "electrical", "damp", "gas", "roofing")
CATEGORIES = TRADES + ("other", "unclear")
REQUIRED_FOR_MATCHING = ("invoice_number", "po_reference")  # accounts payable cannot match an invoice without them
TOLERANCE = Decimal("0.01")
VAT_RATE = Decimal("0.20")  # every Kestrel contractor charges the standard rate
PO_FORMAT = re.compile(r"PO-[0-9]{5}")  # Kestrel's purchase orders; RR-ddddd is a repair job, never an invoice number
JOB_FORMAT = re.compile(r"RR-[0-9]{5}")
VAT_LINE = re.compile(r"\bVAT\b[^\n]{0,40}?[0-9][0-9,]*\.[0-9]{2}", re.IGNORECASE)  # "VAT @ 20%   76.18"
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
          "december")
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


# Colm's spike (kept for the measurement): every field required, five trades and nothing else. Valid JSON, every
# time, and 0 of 12 sample invoices right.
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


def _nullable(kind: str, description: str) -> dict:
    return {"type": [kind, "null"], "description": description}


# Every object closed (additionalProperties: false, or a 400). No minimum/maximum: outside the structured-outputs
# schema subset ("property 'minimum' is not supported", a 400). Sums, rates and ranges are checked in validate().
INVOICE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "supplier_name": {"type": "string", "description": "The supplier's name as printed."},
        "invoice_number": _nullable("string", "The supplier's invoice number as printed; null if none is shown."),
        "invoice_date": {"type": "string", "format": "date", "description": "Date of issue, YYYY-MM-DD."},
        "po_reference": _nullable("string", "Kestrel's purchase order, such as PO-41187; null if none is shown."),
        "vat_number": _nullable("string", "GB and 9 digits, no spaces; null if the supplier shows none."),
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "category_detail": _nullable("string", "The trade in one or two words when category is other; else null."),
        "line_items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "description": {"type": "string"},
                    "amount": {"type": "number", "description": "In pounds, as printed; a credit is negative."},
                },
                "required": ["description", "amount"],
            },
        },
        "net_total": {"type": "number", "description": "Total before VAT, as printed."},
        "vat_amount": _nullable("number", "VAT as printed; null if no VAT is charged."),
        "stated_total": {"type": "number", "description": "Amount due, as printed."},
    },
    "required": ["supplier_name", "invoice_number", "invoice_date", "po_reference", "vat_number", "category",
                 "category_detail", "line_items", "net_total", "vat_amount", "stated_total"],
}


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


def load_prompt(name: str = "extract_v1.txt") -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def request_params(document: str, config: Config, system: str | None = None) -> dict:
    """One extraction request. The same parameters go to messages.create and to a batch."""
    return {
        "model": config.cheap_model,
        "max_tokens": config.extract_max_tokens,
        "system": system if system is not None else load_prompt(),
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": INVOICE_SCHEMA}},
        "messages": [{"role": "user", "content": f"<invoice>\n{document}\n</invoice>"}],
    }  # no tool_choice, no temperature (rejected on the 5.5 models), no prefill: the last message is the user's


def _money(value) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        amount = Decimal(str(value))  # str() first: Decimal(0.1) carries the float's binary error
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None  # json.loads accepts NaN and Infinity


def _token_printed(value: str, document: str) -> bool:
    """The value exactly as printed: case kept, no space added or removed, and not a piece of a longer token
    ('PO-4118' is part of PO-41187, '22917' is part of BF-22917)."""
    pattern = r"(?<![A-Za-z0-9/\-])" + re.escape(value) + r"(?![A-Za-z0-9/\-])"
    return re.search(pattern, document) is not None


def _printed_dates(document: str) -> set[str]:
    """Every date the invoice prints, as ISO: day-first 03/01/27 or 03/01/2027, '4th January 2027', '4 Jan 2027', ISO."""
    found: set[date] = set()

    def add(year: int, month: int, day: int) -> None:
        try:
            found.add(date(year, month, day))
        except ValueError:
            pass

    for day, month, year in re.findall(r"(?<![0-9/.\-])([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4}|[0-9]{2})(?![0-9])", document):
        add(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day))
    for day, name, year in re.findall(r"\b([0-9]{1,2})(?:st|nd|rd|th)?[ \t]+(?:of[ \t]+)?([A-Za-z]{3,9})\.?,?[ \t]+([0-9]{4})\b", document):
        names = [index for index, month in enumerate(MONTHS, 1) if month == name.lower() or month[:3] == name.lower()
                 or (name.lower() == "sept" and month == "september")]
        if names:
            add(int(year), names[0], int(day))
    for year, month, day in re.findall(r"(?<![0-9])([0-9]{4})-([0-9]{2})-([0-9]{2})(?![0-9])", document):
        add(int(year), int(month), int(day))
    return {moment.isoformat() for moment in found}


def _printed_vat_numbers(document: str) -> set[str]:
    """Every 'GB' + 9 digits the invoice prints, spaces removed: 'GB 318 4402 71' is GB318440271."""
    return {"GB" + re.sub(r"\s", "", digits)
            for digits in re.findall(r"\bGB((?:[ \t]*[0-9]){9})(?![0-9])", document, re.IGNORECASE)}


def _printed(amount: Decimal, document: str) -> bool:
    """The amount as a whole number on the invoice, with its sign: 60.00 is not printed because 160.00 is, and a
    credit is printed -35.00 or (35.00), so 35.00 is not it (and -35.00 is not a printed 35.00)."""
    digits = re.escape(f"{abs(amount):.2f}")
    if amount < 0:
        pattern = r"(?:(?<![0-9.])-|\()[ \t]?" + digits + r"(?![0-9])"
    else:
        pattern = r"(?<![0-9.\-(])[ \t]?" + digits + r"(?![0-9])"
    return re.search(pattern, re.sub(r"[,£]", "", document)) is not None


def validate(invoice, document: str, today: date) -> list[Error]:
    """Every value checked against arithmetic, the calendar and the document. [] means the invoice can be paid."""
    if not isinstance(invoice, dict):
        return [Error("malformed", "invoice", "not a JSON object")]
    errors: list[Error] = []

    net, total = _money(invoice.get("net_total")), _money(invoice.get("stated_total"))
    vat = None if invoice.get("vat_amount") is None else _money(invoice["vat_amount"])  # null: no VAT charged
    for name, amount in (("net_total", net), ("stated_total", total)):
        if amount is None:
            errors.append(Error("malformed", name, f"{invoice.get(name)!r} is not an amount"))
    if invoice.get("vat_amount") is not None and vat is None:
        errors.append(Error("malformed", "vat_amount", f"{invoice['vat_amount']!r} is not an amount"))
    items = invoice.get("line_items")
    item_amounts = [_money(item.get("amount")) if isinstance(item, dict) else None for item in items] \
        if isinstance(items, list) else [None]
    if not items or None in item_amounts:
        errors.append(Error("malformed", "line_items", "a list of items, each with a numeric amount, is required"))
        item_amounts = []

    if item_amounts and net is not None and abs(sum(item_amounts) - net) > TOLERANCE:
        errors.append(Error("sum_mismatch", "line_items",
                            f"the line items add up to {sum(item_amounts):.2f} but net_total is {net:.2f}"))
    if net is not None and total is not None and abs(net + (vat or 0) - total) > TOLERANCE:
        errors.append(Error("sum_mismatch", "stated_total",
                            f"net_total {net:.2f} + vat_amount {vat or 0:.2f} is not stated_total {total:.2f}"))
    if vat is not None and net is not None and abs(net * VAT_RATE - vat) > TOLERANCE:
        errors.append(Error("vat_mismatch", "vat_amount", f"{vat:.2f} is not 20 % of {net:.2f}"))

    raw_date = invoice.get("invoice_date")
    try:
        if not isinstance(raw_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            raise ValueError
        issued = date.fromisoformat(raw_date)
    except ValueError:
        errors.append(Error("bad_date", "invoice_date", f"{raw_date!r} is not a YYYY-MM-DD date"))
    else:
        if issued > today:
            errors.append(Error("future_date", "invoice_date",
                                f"{raw_date} is after {today.isoformat()}; dates on these invoices are day-first"))
        if raw_date not in _printed_dates(document):  # a month-first misread of a past date is still a real date
            errors.append(Error("invented_value", "invoice_date",
                                f"{raw_date} is not a date the invoice prints (dates on these invoices are day-first)"))

    vat_number = invoice.get("vat_number")
    if vat_number is None:
        if _printed_vat_numbers(document):
            errors.append(Error("missing_value", "vat_number", "the invoice prints a VAT number: copy it"))
    else:
        if not isinstance(vat_number, str) or not re.fullmatch(r"GB[0-9]{9}", vat_number):  # [0-9]: \d takes "３"
            errors.append(Error("bad_vat_number", "vat_number", f"{vat_number!r} is not GB followed by 9 digits"))
        elif vat_number not in _printed_vat_numbers(document):  # not a substring: a UTR holds 9 digits too
            errors.append(Error("invented_value", "vat_number", f"{vat_number} does not appear in the invoice"))

    for name in REQUIRED_FOR_MATCHING:
        value = invoice.get(name)
        if value is None:
            errors.append(Error("not_in_source", name, "the invoice does not show it"))
        elif not isinstance(value, str) or not value.strip() or value != value.strip():
            errors.append(Error("malformed", name, f"{value!r} is not a reference"))
        elif name == "po_reference" and not PO_FORMAT.fullmatch(value):
            errors.append(Error("invented_value", name, f"{value} is not a purchase order (PO- and 5 digits)"))
        elif name == "invoice_number" and (PO_FORMAT.fullmatch(value) or JOB_FORMAT.fullmatch(value)):
            errors.append(Error("invented_value", name, f"{value} is Kestrel's own reference, not the supplier's invoice number"))
        elif not _token_printed(value, document):
            errors.append(Error("invented_value", name, f"{value} does not appear in the invoice exactly as written"))

    if invoice.get("vat_amount") is None and VAT_LINE.search(document):
        errors.append(Error("missing_value", "vat_amount", "the invoice prints a VAT amount: copy it"))
    if (net is not None and net == 0) or (total is not None and total == 0):
        errors.append(Error("zero_total", "stated_total", "an invoice for nothing: copy the amounts the invoice prints"))
    category, detail = invoice.get("category"), invoice.get("category_detail")
    if not isinstance(category, str) or category not in CATEGORIES:
        errors.append(Error("malformed", "category", f"{category!r} is not one of {', '.join(CATEGORIES)}"))
    elif (category == "other") != (isinstance(detail, str) and bool(detail.strip())):
        errors.append(Error("malformed", "category_detail", "a detail, and only for the category other"))

    for name, amount in (("net_total", net), ("vat_amount", vat), ("stated_total", total)):
        if amount is not None and not _printed(amount, document):
            errors.append(Error("invented_value", name, f"{amount:.2f} does not appear in the invoice"))
    for index, amount in enumerate(item_amounts):
        if amount is not None and not _printed(amount, document):
            errors.append(Error("invented_value", f"line_items[{index}]", f"{amount:.2f} does not appear in the invoice"))
    return errors


def feedback(errors: list[Error]) -> str:
    """The retry's message: the exact errors, and what the model may and may not do about them."""
    return ("Your extraction of this invoice failed these checks:\n" + "\n".join(e.line() for e in errors) + "\n\n"
            "Extract it again and fix each error. Write dates and VAT numbers in the form the error states. Copy "
            "amounts and references as the invoice prints them, and never change one to make a check pass: if the "
            "invoice itself does not add up, return what it prints. A value the invoice does not show stays null.")


def _first_text(response) -> str | None:
    if response.stop_reason != "end_turn":
        return None
    return next((block.text for block in response.content if block.type == "text"), None)


def _parse(text: str | None):
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _only_absent(errors: list[Error]) -> bool:
    return bool(errors) and all(error.code == "not_in_source" for error in errors)


def extract(document: str, client: anthropic.Anthropic, config: Config | None = None,
            system: str | None = None) -> Extraction:
    """One call; one retry with the document, the failed output and the exact errors; never a retry for absence."""
    config = config or Config()
    today = date.fromisoformat(config.run_date)
    params = request_params(document, config, system)
    result = Extraction(status="needs_human/no_output")

    def call(messages: list) -> str | None:
        response = client.messages.create(**{**params, "messages": messages})
        result.calls += 1
        result.cost_usd += cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)
        return _first_text(response)

    text = call(params["messages"])
    invoice = _parse(text)
    if invoice is None:
        return result
    errors = validate(invoice, document, today)
    result.invoice, result.errors, result.first_errors = invoice, errors, errors
    if not errors:
        result.status = "accepted"
        return result
    if _only_absent(errors):  # the value is not in the document: asking again cannot make it appear
        result.status = "needs_human/not_in_source"
        return result

    retry = params["messages"] + [{"role": "assistant", "content": text},
                                  {"role": "user", "content": feedback(errors)}]
    second = _parse(call(retry))
    if second is None:
        result.status = "needs_human/still_invalid"
        return result
    result.invoice, result.errors = second, validate(second, document, today)
    if not result.errors:
        result.status = "corrected_on_retry"
    elif _only_absent(result.errors):
        result.status = "needs_human/not_in_source"
    else:
        result.status = "needs_human/still_invalid"
    return result
