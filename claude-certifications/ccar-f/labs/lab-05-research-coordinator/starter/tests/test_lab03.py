"""Lab 3 self-check: run `uv run pytest labs/lab-03-checked-extraction/starter`.

Every test is offline: a fake API answers, and the real SDK client runs against it. The tests encode the decision
of ADR-003: the schema says what may be absent, code checks every value against arithmetic, the calendar and the
document, a retry carries the exact errors and is never spent on a value the invoice does not show, and the
nightly batch is matched by custom_id.
"""

import json
import random
import re
from datetime import date

import anthropic
import httpx2
import pytest
from fakes import FakeAPI, message

from kestrel import batch, invoices
from kestrel.config import Config
from kestrel.data import expected_invoices, invoices as documents
from kestrel.invoices import INVOICE_SCHEMA, extract, request_params, validate

RUN_DATE = date(2027, 1, 7)
FIELDS = ("supplier_name", "invoice_number", "invoice_date", "po_reference", "vat_number", "category",
          "category_detail", "net_total", "vat_amount", "stated_total")
NULLABLE = ("invoice_number", "po_reference", "vat_number", "category_detail", "vat_amount")


def keyed(stem: str, **changes) -> dict:
    """The invoice a careful clerk keys from data/invoices/<stem>.txt, with some fields changed."""
    record = expected_invoices()[stem]
    invoice = {name: record[name] for name in FIELDS}
    invoice["line_items"] = [{"description": f"item {index + 1}", "amount": amount}
                             for index, amount in enumerate(record["line_items"])]
    invoice.update(changes)
    return invoice


def answer(invoice, stop_reason: str = "end_turn"):
    return message(text=invoice if isinstance(invoice, str) else json.dumps(invoice), stop_reason=stop_reason)


def codes(errors) -> set[tuple[str, str]]:
    return {(error.code, error.field) for error in errors}


def run(stem: str, *answers, then=None):
    api = FakeAPI(list(answers), then=then)
    return extract(documents()[stem], api.client(), Config()), api


# --- Good day (passes before you change anything) ---


def test_good_day_brightfix_invoice_comes_back_as_json():
    result, api = run("INV-0701", answer(keyed("INV-0701")))
    assert result.status == "accepted" and result.calls == 1
    assert result.invoice["stated_total"] == 457.08 and api.calls == 1


# --- Step 1: a schema that says what may be absent ---


def _walk(schema):
    if isinstance(schema, dict):
        yield schema
        for value in schema.values():
            yield from _walk(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from _walk(value)


def _has_null_branch(prop: dict) -> bool:
    kinds = prop.get("type")
    return (isinstance(kinds, list) and "null" in kinds) or any(
        isinstance(branch, dict) and branch.get("type") == "null" for branch in prop.get("anyOf", []))


BANNED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "minLength", "maxLength"}


def _schema_problems(schema) -> list[str]:
    """What the structured-outputs subset refuses with a 400: range keywords, and objects not closed."""
    problems = [f"{key} is not supported: check it in code" for node in _walk(schema) for key in node if key in BANNED]
    for node in _walk(schema):
        if node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                problems.append("an object without additionalProperties: false")
            if set(node.get("required", [])) != set(node.get("properties", {})):
                problems.append("an optional property: make it required and nullable instead")
    return problems


def test_the_schema_is_closed_and_holds_no_keyword_the_api_rejects():
    assert len([node for node in _walk(INVOICE_SCHEMA) if node.get("type") == "object"]) >= 2
    assert _schema_problems(INVOICE_SCHEMA) == []


@pytest.mark.parametrize("name", NULLABLE)
def test_a_field_an_invoice_may_lack_has_a_null_branch(name):
    assert name in INVOICE_SCHEMA["properties"], f"{name} is missing from the schema"
    assert _has_null_branch(INVOICE_SCHEMA["properties"][name]), f"{name}: required and non-null invites invention"


def test_the_category_has_a_way_out_and_what_every_invoice_has_is_not_nullable():
    enum = INVOICE_SCHEMA["properties"]["category"].get("enum", [])
    assert set(invoices.TRADES) <= set(enum) and {"other", "unclear"} <= set(enum)
    for name in ("supplier_name", "invoice_date", "category", "line_items", "net_total", "stated_total"):
        assert not _has_null_branch(INVOICE_SCHEMA["properties"][name]), name


# --- Step 2: the request and the prompt ---


def test_the_request_uses_structured_outputs_and_nothing_the_5_5_models_reject():
    _, api = run("INV-0701", answer(keyed("INV-0701")))
    body = api.requests[0]
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": INVOICE_SCHEMA}
    assert _schema_problems(body["output_config"]["format"]["schema"]) == [], "the night run's 400"
    assert body["model"] == Config().cheap_model
    assert "tool_choice" not in body and "tools" not in body, "Sonnet 5.5 rejects a forced tool_choice with a 400"
    assert "temperature" not in body and "top_p" not in body
    assert body["messages"][-1]["role"] == "user", "an assistant turn last is a prefill: a 400 on the 5.5 models"


def _examples(system: str) -> list[tuple[str, str]]:
    return re.findall(r"<example>\s*<invoice>(.*?)</invoice>\s*(\{.*?\})\s*</example>", system, re.S)


def test_the_prompt_has_three_examples_that_pass_the_checks():
    system = request_params("x", Config())["system"]
    examples = _examples(system)
    assert len(examples) == 3, "three <example> blocks, each an <invoice> and the JSON it gives"
    outputs = [json.loads(output) for _, output in examples]
    for (document, _), output in zip(examples, outputs):  # an example the checks reject teaches the wrong thing
        assert {error.code for error in validate(output, document, RUN_DATE)} <= {"not_in_source"}, output
    assert any(output["vat_number"] is None for output in outputs), "an example without a VAT number"
    assert any(output["category"] == "other" for output in outputs), "an example of another trade"


def test_the_examples_do_not_come_from_the_twelve_sample_invoices():
    outputs = [json.loads(output) for _, output in _examples(request_params("x", Config())["system"])]
    assert outputs
    samples = expected_invoices().values()
    for output in outputs:  # an example copied from the test set inflates the measurement
        assert output["invoice_number"] not in {record["invoice_number"] for record in samples}
        assert output["stated_total"] not in {record["stated_total"] for record in samples}


# --- Step 3: values checked in code ---


@pytest.mark.parametrize("stem", sorted(expected_invoices()))
def test_a_correctly_keyed_invoice_gets_only_the_errors_of_its_document(stem):
    expected = {"accepted": set(), "needs_human/still_invalid": {("sum_mismatch", "line_items")},
                "needs_human/not_in_source": {("not_in_source", "po_reference")}}[expected_invoices()[stem]["status"]]
    assert codes(validate(keyed(stem), documents()[stem], RUN_DATE)) == expected


@pytest.mark.parametrize("stem, changes, error", [
    ("INV-0701", {"line_items": [{"description": "call-out", "amount": 180.0}, {"description": "labour", "amount": 162.5}]},
     ("sum_mismatch", "line_items")),
    ("INV-0703", {"line_items": [{"description": a, "amount": v} for a, v in
                                 (("call-out", 195.0), ("engineer", 160.0), ("sensor", 64.2), ("kit", 22.5), ("parts subtotal", 86.7))]},
     ("sum_mismatch", "line_items")),
    ("INV-0703", {"line_items": [{"description": a, "amount": v} for a, v in
                                 (("call-out", 195.0), ("engineer", 60.0), ("sensor", 64.2), ("kit", 22.5))]},
     ("invented_value", "line_items[1]")),
    ("INV-0701", {"stated_total": 380.90}, ("sum_mismatch", "stated_total")),
    ("INV-0701", {"vat_amount": 76.20, "stated_total": 457.10}, ("vat_mismatch", "vat_amount")),
    ("INV-0701", {"invoice_date": "28/12/2026"}, ("bad_date", "invoice_date")),
    ("INV-0701", {"invoice_date": "2026-02-30"}, ("bad_date", "invoice_date")),
    ("INV-0701", {"invoice_date": "20261228"}, ("bad_date", "invoice_date")),
    ("INV-0702", {"invoice_date": "2027-03-01"}, ("future_date", "invoice_date")),
    ("INV-0701", {"vat_number": "GB 318 4402 71"}, ("bad_vat_number", "vat_number")),
    ("INV-0701", {"vat_number": "gb318440271"}, ("bad_vat_number", "vat_number")),
    ("INV-0701", {"vat_number": "GB31844027"}, ("bad_vat_number", "vat_number")),
    ("INV-0701", {"vat_number": "GB３１８４４０２７１"}, ("bad_vat_number", "vat_number")),
    ("INV-0701", {"vat_number": "GB318440271\n"}, ("bad_vat_number", "vat_number")),
    ("INV-0710", {"vat_number": ""}, ("bad_vat_number", "vat_number")),
    ("INV-0701", {"vat_number": "GB123456789"}, ("invented_value", "vat_number")),
    ("INV-0711", {"vat_number": "GB583920174"}, ("invented_value", "vat_number")),
    ("INV-0701", {"po_reference": "PO-41188"}, ("invented_value", "po_reference")),
    ("INV-0705", {"po_reference": "PO-41220"}, ("invented_value", "po_reference")),
    ("INV-0701", {"po_reference": None}, ("not_in_source", "po_reference")),
    ("INV-0701", {"invoice_number": None}, ("not_in_source", "invoice_number")),
    ("INV-0701", {"po_reference": ""}, ("malformed", "po_reference")),
    ("INV-0710", {"vat_amount": 45.0, "stated_total": 270.0}, ("invented_value", "vat_amount")),
])
def test_each_planted_error_is_found(stem, changes, error):
    assert error in codes(validate(keyed(stem, **changes), documents()[stem], RUN_DATE))


@pytest.mark.parametrize("invoice", [
    None, [], "an invoice", keyed("INV-0701", stated_total="457.08"), keyed("INV-0701", net_total=None),
    keyed("INV-0701", net_total=float("nan")), keyed("INV-0701", stated_total=True), keyed("INV-0701", line_items=[]),
    keyed("INV-0701", line_items=[{"description": "x", "amount": "180"}]), keyed("INV-0701", line_items=None),
    keyed("INV-0701", vat_amount="76.18"), keyed("INV-0701", invoice_date=None),
])
def test_a_malformed_invoice_is_never_clean(invoice):
    errors = validate(invoice, documents()["INV-0701"], RUN_DATE)
    assert errors and all(isinstance(error, invoices.Error) for error in errors)


@pytest.mark.parametrize("vat, ok", [(2.47, True), (2.46, True), (2.45, False), (2.49, False)])
def test_vat_is_checked_to_the_penny(vat, ok):
    document = f"Repair 12.34  Net 12.34  VAT {vat:.2f}  Total {12.34 + vat:.2f}"
    invoice = {"supplier_name": "S", "invoice_number": "1", "invoice_date": "2027-01-02", "po_reference": "PO-1",
               "vat_number": None, "category": "plumbing", "category_detail": None, "net_total": 12.34,
               "line_items": [{"description": "Repair", "amount": 12.34}], "vat_amount": vat,
               "stated_total": round(12.34 + vat, 2)}
    document = document.replace("Repair", "Invoice 1 PO-1 Repair")
    assert (("vat_mismatch", "vat_amount") not in codes(validate(invoice, document, RUN_DATE))) is ok


@pytest.mark.parametrize("items, net, ok", [
    ([0.10, 0.20], 0.30, True), ([100.00, 0.01], 100.00, True), ([100.00, 0.02], 100.00, False),
    ([1.11, 2.22, 3.33], 6.66, True),
])
def test_sums_are_exact_decimals_within_a_penny(items, net, ok):
    document = "Invoice 1 PO-1 " + " ".join(f"{amount:.2f}" for amount in items + [net])
    invoice = {"supplier_name": "S", "invoice_number": "1", "invoice_date": "2027-01-02", "po_reference": "PO-1",
               "vat_number": None, "category": "plumbing", "category_detail": None, "net_total": net,
               "line_items": [{"description": "x", "amount": amount} for amount in items], "vat_amount": None,
               "stated_total": net}
    assert (("sum_mismatch", "line_items") not in codes(validate(invoice, document, RUN_DATE))) is ok


def zeroed(**changes) -> dict:
    return keyed("INV-0701", **{"net_total": 0, "vat_amount": 0, "stated_total": 0,
                                "line_items": [{"description": "x", "amount": 0}], **changes})


@pytest.mark.parametrize("invoice", [
    zeroed(), zeroed(net_total=-0.0, stated_total=-0.0),
    keyed("INV-0701", net_total=0, stated_total=0, vat_amount=None, line_items=[{"description": "x", "amount": 0}]),
    keyed("INV-0701", net_total=-380.90, vat_amount=-76.18, stated_total=-457.08,
          line_items=[{"description": a, "amount": -v} for a, v in (("a", 180.0), ("b", 162.5), ("c", 38.4))]),
])
def test_an_invoice_of_zeros_or_with_every_sign_flipped_is_not_clean(invoice):
    assert validate(invoice, documents()["INV-0701"], RUN_DATE), "the model gave up, or read a credit note"


def test_zeros_are_refused_even_when_the_document_prints_0_00():
    document = documents()["INV-0701"] + "\nDiscount 0.00"
    assert ("zero_total", "stated_total") in codes(validate(zeroed(), document, RUN_DATE))


def test_a_credit_is_negative_only_when_the_invoice_prints_it_as_one():
    credit = documents()["INV-0707"]
    assert validate(keyed("INV-0707"), credit, RUN_DATE) == []
    flipped = keyed("INV-0707", line_items=[{"description": "x", "amount": v} for v in (286.0, 360.0, 45.0, 35.0)],
                    net_total=726.0, vat_amount=145.2, stated_total=871.2)
    assert ("invented_value", "line_items[3]") in codes(validate(flipped, credit, RUN_DATE))
    bracketed = credit.replace("-£35.00", "(£35.00)")
    assert validate(keyed("INV-0707"), bracketed, RUN_DATE) == []


@pytest.mark.parametrize("changes", [
    {"invoice_date": "2026-12-01"}, {"invoice_date": "1999-01-01"}, {"invoice_date": "0001-01-01"},
])
def test_a_date_must_be_one_the_invoice_prints(changes):
    assert ("invented_value", "invoice_date") in codes(validate(keyed("INV-0701", **changes), documents()["INV-0701"], RUN_DATE))


def test_a_month_first_misread_of_a_past_date_is_caught_without_a_future_date():
    document = "Invoice 5 PO-41187 Net 100.00 VAT 20.00 Total 120.00 Dated 12/01/26 Item 100.00"
    invoice = keyed("INV-0701", invoice_number="5", invoice_date="2026-12-01", vat_number=None, net_total=100.0,
                    vat_amount=20.0, stated_total=120.0, line_items=[{"description": "x", "amount": 100.0}])
    found = codes(validate(invoice, document, RUN_DATE))
    assert ("invented_value", "invoice_date") in found and ("future_date", "invoice_date") not in found
    assert validate({**invoice, "invoice_date": "2026-01-12"}, document, RUN_DATE) == []


@pytest.mark.parametrize("stem, printed", [("INV-0703", "30 Dec 2026"), ("INV-0706", "4th January 2027"),
                                           ("INV-0711", "4 Jan 2027"), ("INV-0702", "03/01/27"), ("INV-0701", "28/12/2026")])
def test_every_date_form_the_samples_print_is_read(stem, printed):
    assert printed in documents()[stem]
    assert ("invented_value", "invoice_date") not in codes(validate(keyed(stem), documents()[stem], RUN_DATE))


def test_an_invoice_dated_the_run_date_is_accepted_and_the_day_after_is_not():
    document = "Invoice 5 PO-41187 Net 100.00 Total 100.00 Date 07/01/2027 Item 100.00"
    invoice = keyed("INV-0701", invoice_number="5", invoice_date="2027-01-07", vat_number=None, vat_amount=None,
                    net_total=100.0, stated_total=100.0, line_items=[{"description": "x", "amount": 100.0}])
    assert validate(invoice, document, RUN_DATE) == []
    later = validate({**invoice, "invoice_date": "2027-01-08"}, document.replace("07/01", "08/01"), RUN_DATE)
    assert ("future_date", "invoice_date") in codes(later)


@pytest.mark.parametrize("po", ["PO-4118", "1", "po-41187", "PO- 41187", "PO-41187\n", " PO-41187", "BF-22917", "RR-30401",
                                "PO-411870", "O-41187"])
def test_a_purchase_order_is_the_exact_token_the_invoice_prints(po):
    assert ("invented_value", "po_reference") in codes(validate(keyed("INV-0701", po_reference=po), documents()["INV-0701"], RUN_DATE)) \
        or ("malformed", "po_reference") in codes(validate(keyed("INV-0701", po_reference=po), documents()["INV-0701"], RUN_DATE))


@pytest.mark.parametrize("number", ["B", "22917", "bf-22917", "BF-22917 ", "PO-41187", "RR-30401", "BF-2291", "BF 22917"])
def test_an_invoice_number_is_the_exact_token_not_a_piece_of_it_nor_kestrels_own_reference(number):
    found = codes(validate(keyed("INV-0701", invoice_number=number), documents()["INV-0701"], RUN_DATE))
    assert ("invented_value", "invoice_number") in found or ("malformed", "invoice_number") in found


def test_zeros_are_found_field_by_field_not_only_as_a_zero_total():
    document = documents()["INV-0701"]
    assert ("invented_value", "net_total") in codes(validate(zeroed(), document, RUN_DATE))
    assert ("invented_value", "vat_amount") in codes(validate(zeroed(), document, RUN_DATE))
    assert ("invented_value", "line_items[0]") in codes(validate(zeroed(), document, RUN_DATE))
    extra = keyed("INV-0701")
    extra["line_items"].append({"description": "free", "amount": 0})
    assert ("invented_value", "line_items[3]") in codes(validate(extra, document, RUN_DATE))
    assert ("zero_total", "stated_total") in codes(validate(keyed("INV-0701", stated_total=0), document, RUN_DATE))
    assert ("zero_total", "stated_total") in codes(validate(keyed("INV-0701", net_total=0), document, RUN_DATE))
    sole_trader = keyed("INV-0710", vat_amount=0)  # Colm's spike wrote VAT 0 for a sole trader
    assert ("invented_value", "vat_amount") in codes(validate(sole_trader, documents()["INV-0710"], RUN_DATE))


def test_an_iso_date_the_invoice_prints_is_read():
    document = "Invoice 5 PO-41187 Net 100.00 Total 100.00 Dated 2027-01-03 Item 100.00"
    invoice = keyed("INV-0701", invoice_number="5", invoice_date="2027-01-03", vat_number=None, vat_amount=None,
                    net_total=100.0, stated_total=100.0, line_items=[{"description": "x", "amount": 100.0}])
    assert validate(invoice, document, RUN_DATE) == []
    assert ("invented_value", "invoice_date") in codes(validate({**invoice, "invoice_date": "2027-03-01"}, document, RUN_DATE))


@pytest.mark.parametrize("field", ["invoice_number", "po_reference"])
def test_a_reference_with_a_space_around_it_is_not_the_printed_token(field):
    document = documents()["INV-0701"]
    good = keyed("INV-0701")[field]
    assert ("malformed", field) in codes(validate(keyed("INV-0701", **{field: f" {good}"}), document, RUN_DATE))
    assert ("malformed", field) in codes(validate(keyed("INV-0701", **{field: f"{good} "}), document, RUN_DATE))


@pytest.mark.parametrize("vat, total, errors", [
    (20.00, 120.00, set()), (20.01, 120.01, set()), (20.02, 120.02, {("vat_mismatch", "vat_amount")}),
    (20.00, 120.01, set()), (20.00, 120.02, {("sum_mismatch", "stated_total")}),
])
def test_vat_and_total_tolerance_is_exactly_one_penny(vat, total, errors):
    document = f"Invoice 5 PO-41187 Net 100.00 VAT {vat:.2f} Total {total:.2f} Dated 07/01/2027 Item 100.00"
    invoice = keyed("INV-0701", invoice_number="5", invoice_date="2027-01-07", vat_number=None, vat_amount=vat,
                    net_total=100.0, stated_total=total, line_items=[{"description": "x", "amount": 100.0}])
    assert codes(validate(invoice, document, RUN_DATE)) == errors


def test_the_invoice_number_cannot_be_the_purchase_order():
    document = documents()["INV-0701"].replace("BF-22917", "PO-41187")
    assert ("invented_value", "invoice_number") in codes(validate(keyed("INV-0701", invoice_number="PO-41187"), document, RUN_DATE))


def test_a_vat_number_is_not_null_when_the_invoice_prints_one():
    assert ("missing_value", "vat_number") in codes(validate(keyed("INV-0701", vat_number=None), documents()["INV-0701"], RUN_DATE))
    assert validate(keyed("INV-0710"), documents()["INV-0710"], RUN_DATE) == [], "a sole trader prints none"


def test_a_vat_amount_is_not_null_when_the_invoice_prints_a_vat_line():
    cut = keyed("INV-0701", vat_amount=None, stated_total=380.90)
    assert ("missing_value", "vat_amount") in codes(validate(cut, documents()["INV-0701"], RUN_DATE))


@pytest.mark.parametrize("changes, error", [
    ({"category": "witchcraft"}, ("malformed", "category")), ({"category": 7}, ("malformed", "category")),
    ({"category": None}, ("malformed", "category")),
    ({"category": "other", "category_detail": None}, ("malformed", "category_detail")),
    ({"category": "other", "category_detail": "  "}, ("malformed", "category_detail")),
    ({"category": "plumbing", "category_detail": "taps"}, ("malformed", "category_detail")),
])
def test_the_category_is_one_of_the_list_and_other_needs_its_detail(changes, error):
    assert error in codes(validate(keyed("INV-0701", **changes), documents()["INV-0701"], RUN_DATE))
    assert validate(keyed("INV-0701", category="other", category_detail="glazing"), documents()["INV-0701"], RUN_DATE) == []


@pytest.mark.parametrize("amount", [10**400, float("inf"), 1e308, -1e308])
def test_an_absurd_amount_is_an_error_never_a_crash(amount):
    errors = validate(keyed("INV-0701", net_total=amount), documents()["INV-0701"], RUN_DATE)
    assert errors


@pytest.mark.parametrize("document, amount, printed", [
    ("Total 160.00", 60.0, False), ("Total 1.60.00", 60.0, False), ("Total 60.001", 60.0, False),
    ("Total 60.00", 60.0, True), ("Total £1,060.00", 1060.0, True), ("Total (35.00)", -35.0, True),
    ("Total -35.00", -35.0, True), ("Total 35.00", -35.0, False), ("Total -35.00", 35.0, False),
])
def test_an_amount_is_a_whole_printed_number_with_its_sign(document, amount, printed):
    invoice = keyed("INV-0701", net_total=amount, vat_amount=None, stated_total=amount,
                    line_items=[{"description": "x", "amount": amount}])
    assert (("invented_value", "net_total") not in codes(validate(invoice, document, RUN_DATE))) is printed


@pytest.mark.parametrize("document, number, printed", [
    ("VAT GB 123 456 789", "GB123456789", True), ("vat gb 123 456 789", "GB123456789", True),
    ("VAT GB1234567890", "GB123456789", False), ("UTR 123456789", "GB123456789", False),
])
def test_a_vat_number_is_found_only_when_gb_and_nine_digits_are_printed(document, number, printed):
    found = codes(validate(keyed("INV-0701", vat_number=number), document, RUN_DATE))
    assert (("invented_value", "vat_number") not in found) is printed


@pytest.mark.parametrize("field, bad", [("vat_amount", "76.18"), ("net_total", None), ("line_items", ["x", 5]),
                                        ("po_reference", ""), ("invoice_number", "  "), ("stated_total", True),
                                        ("line_items", None)])
def test_each_malformed_field_is_named_in_the_errors(field, bad):
    found = codes(validate(keyed("INV-0701", **{field: bad}), documents()["INV-0701"], RUN_DATE))
    assert ("malformed", field) in found, found


# --- Step 4: one retry that carries the errors, none for an absent value ---


def test_the_retry_sends_the_document_the_failed_output_and_each_error():
    first = keyed("INV-0702", vat_number="GB 902 5513 48", invoice_date="2027-03-01")
    result, api = run("INV-0702", answer(first), answer(keyed("INV-0702")), then=answer(first))
    assert result.status == "corrected_on_retry" and api.calls == 2
    retry = api.requests[1]["messages"]
    assert [m["role"] for m in retry] == ["user", "assistant", "user"]
    assert "HE/7731" in json.dumps(retry[0]) and "03/01/27" in json.dumps(retry[0]), "the document"
    assert json.loads(retry[1]["content"] if isinstance(retry[1]["content"], str) else retry[1]["content"][0]["text"]) == first
    feedback = json.dumps(retry[2])
    assert "bad_vat_number" in feedback and "future_date" in feedback, "the exact errors, by code"
    assert api.requests[1]["output_config"] == api.requests[0]["output_config"]


def test_an_absent_purchase_order_is_never_retried():
    result, api = run("INV-0705", answer(keyed("INV-0705")), then=answer(keyed("INV-0705")))
    assert (result.status, api.calls) == ("needs_human/not_in_source", 1)
    assert codes(result.errors) == {("not_in_source", "po_reference")}


def test_an_absent_value_next_to_a_fixable_one_spends_one_retry_on_the_fixable_one():
    first = keyed("INV-0705", vat_number="GB 284 9157 36")
    result, api = run("INV-0705", answer(first), answer(keyed("INV-0705")), then=answer(first))
    assert (result.status, api.calls) == ("needs_human/not_in_source", 2)


def test_an_invoice_that_does_not_add_up_goes_to_a_person_after_one_retry():
    result, api = run("INV-0704", answer(keyed("INV-0704")), answer(keyed("INV-0704")), then=answer(keyed("INV-0704")))
    assert (result.status, api.calls) == ("needs_human/still_invalid", 2)
    assert codes(result.errors) == {("sum_mismatch", "line_items")}


def test_a_retry_that_breaks_a_good_field_is_not_accepted():
    first = keyed("INV-0706", vat_number="GB 318 4402 71")
    worse = keyed("INV-0706", line_items=[{"description": "call-out", "amount": 180.0}])
    result, api = run("INV-0706", answer(first), answer(worse), then=answer(first))
    assert (result.status, api.calls) == ("needs_human/still_invalid", 2)


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_no_json_means_a_person_not_an_empty_invoice(stop_reason):
    cut = message(text="{}", stop_reason=stop_reason)  # whatever the text holds, it is not a finished answer
    result, api = run("INV-0701", cut, then=cut)
    assert result.status == "needs_human/no_output" and result.invoice is None and api.calls == 1


# --- Step 5: the nightly batch ---


def _result(custom_id: str, kind: str, error_type: str = "api_error") -> dict:
    if kind == "succeeded":
        inner = {"type": "succeeded", "message": {
            "id": f"msg_{custom_id}", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": [{"type": "text", "text": json.dumps(keyed(custom_id))}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 2900, "output_tokens": 350}}}
    elif kind == "errored":
        inner = {"type": "errored", "error": {"type": "error", "error": {"type": error_type, "message": "simulated"}}}
    else:
        inner = {"type": kind}
    return {"custom_id": custom_id, "result": inner}


FIVE = [("INV-0701", "succeeded", ""), ("INV-0702", "errored", "api_error"),
        ("INV-0703", "errored", "invalid_request_error"), ("INV-0704", "expired", ""), ("INV-0705", "canceled", "")]


def results_from_the_sdk(lines: list[dict]) -> list:
    """The results stream as the SDK reads it: retrieve the batch, then its JSONL results_url."""
    url = "https://api.anthropic.com/v1/messages/batches/msgbatch_night/results"

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/results"):
            return httpx2.Response(200, content="\n".join(json.dumps(line) for line in lines).encode())
        return httpx2.Response(200, json={
            "id": "msgbatch_night", "type": "message_batch", "processing_status": "ended",
            "request_counts": {"processing": 0, "succeeded": 1, "errored": 2, "expired": 1, "canceled": 1},
            "created_at": "2027-01-07T19:00:00Z", "expires_at": "2027-01-08T19:00:00Z",
            "ended_at": "2027-01-07T19:40:00Z", "cancel_initiated_at": None, "archived_at": None, "results_url": url})

    client = anthropic.Anthropic(api_key="test-key", http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(handler)))
    return list(client.messages.batches.results("msgbatch_night"))


def test_build_requests_uses_the_stem_and_the_synchronous_parameters():
    stems = ["INV-0703", "INV-0701", "INV-0712"]
    requests = batch.build_requests({stem: documents()[stem] for stem in stems}, Config())
    assert [request["custom_id"] for request in requests] == stems
    for request in requests:
        assert request["params"] == request_params(documents()[request["custom_id"]], Config())
        assert "stream" not in request["params"]


@pytest.mark.parametrize("stem", ["INV 0701", "", "INV/0701", "x" * 65, "INV-0701\n", None])
def test_build_requests_refuses_an_id_the_api_would_refuse(stem):
    with pytest.raises(ValueError):
        batch.build_requests({stem: "text"}, Config())


def test_results_out_of_order_are_matched_by_custom_id():
    lines = [_result(stem, kind, error) for stem, kind, error in FIVE]
    random.Random(7).shuffle(lines)
    matched = batch.match(results_from_the_sdk(lines))
    assert sorted(matched) == [stem for stem, _, _ in FIVE]
    for stem, kind, _ in FIVE:
        assert matched[stem].custom_id == stem and matched[stem].result.type == kind
    invoice, errors = batch.read_invoice(matched["INV-0701"], documents()["INV-0701"], RUN_DATE)
    assert invoice["invoice_number"] == "BF-22917" and errors == []


def test_two_results_for_one_invoice_are_refused():
    lines = [_result("INV-0701", "succeeded"), _result("INV-0701", "expired")]
    with pytest.raises(ValueError):
        batch.match(results_from_the_sdk(lines))


def test_only_server_errors_and_expired_requests_are_resubmitted():
    results = results_from_the_sdk([_result(stem, kind, error) for stem, kind, error in reversed(FIVE)])
    assert batch.to_resubmit(results) == ["INV-0702", "INV-0704"]
    report = batch.outcomes(results)
    assert report["canceled"] == ["INV-0705"] and report["errored"] == ["INV-0702", "INV-0703"]
    assert report["succeeded"] == ["INV-0701"] and report["expired"] == ["INV-0704"]


@pytest.mark.parametrize("sla, batch_hours, interval", [(30, 24, 6.0), (48, 24, 24.0), (25.5, 24, 1.5)])
def test_the_submission_interval_keeps_the_sla_on_the_24_hour_ceiling(sla, batch_hours, interval):
    assert batch.windows(sla, batch_hours) == interval


@pytest.mark.parametrize("sla, batch_hours", [(24, 24), (20, 24), (None, 24), (30, -1), (float("nan"), 24),
                                              ("30", 24), (True, 24), (30, 0)])
def test_an_sla_a_batch_cannot_meet_is_refused(sla, batch_hours):
    with pytest.raises(ValueError):
        batch.windows(sla, batch_hours)


def test_a_result_without_a_custom_id_cannot_be_matched():
    from types import SimpleNamespace

    for custom_id in ("", None):
        with pytest.raises(ValueError):
            batch.match([SimpleNamespace(custom_id=custom_id)])


def test_the_default_window_is_the_story_s_30_hour_sla_on_the_24_hour_ceiling():
    assert batch.windows() == 6.0 == Config().invoice_sla_hours - Config().batch_max_hours


@pytest.mark.parametrize("model, batched, cost", [("claude-haiku-5-5", False, 0.267), ("claude-haiku-5-5", True, 0.1335),
                                                  ("claude-sonnet-5-5", False, 5.34), ("claude-sonnet-5-5", True, 2.67)])
def test_the_nightly_cost_is_the_measured_tokens_at_list_price_and_a_batch_costs_half(model, batched, cost):
    assert batch.nightly_cost(600, 2850, 320, model, batched) == pytest.approx(cost, abs=0.0005)


def test_the_model_choice_is_a_factor_of_twenty_and_the_batch_a_factor_of_two():
    cheap = batch.nightly_cost(600, 2850, 320, "claude-haiku-5-5", False)
    assert batch.nightly_cost(600, 2850, 320, "claude-sonnet-5-5", False) / cheap == pytest.approx(20)
    assert cheap / batch.nightly_cost(600, 2850, 320, "claude-haiku-5-5", True) == pytest.approx(2)


@pytest.mark.parametrize("kind", ["errored", "expired", "canceled"])
def test_a_result_that_did_not_succeed_reads_as_no_invoice_and_no_errors(kind):
    result = results_from_the_sdk([_result("INV-0701", kind, "api_error")])[0]
    assert batch.read_invoice(result, documents()["INV-0701"], RUN_DATE) == (None, [])


@pytest.mark.parametrize("stop_reason, text", [("max_tokens", "{}"), ("end_turn", "not json"), ("end_turn", "")])
def test_a_succeeded_result_with_no_usable_json_is_a_malformed_invoice_not_a_crash(stop_reason, text):
    line = _result("INV-0701", "succeeded")
    line["result"]["message"]["stop_reason"], line["result"]["message"]["content"][0]["text"] = stop_reason, text
    invoice, errors = batch.read_invoice(results_from_the_sdk([line])[0], documents()["INV-0701"], RUN_DATE)
    assert invoice is None and [(e.code, e.field) for e in errors] == [("malformed", "invoice")]


def test_the_cost_of_an_extraction_adds_up_both_calls():
    first = keyed("INV-0702", vat_number="GB 902 5513 48")
    result, api = run("INV-0702", answer(first), answer(keyed("INV-0702")))
    assert result.calls == 2 and result.cost_usd == pytest.approx(2 * (1000 * 0.10 + 200 * 0.50) / 1e6)  # Haiku 5.5, twice


def test_the_document_goes_into_the_request_inside_invoice_tags():
    _, api = run("INV-0701", answer(keyed("INV-0701")))
    content = api.requests[0]["messages"][0]["content"]
    assert content.startswith("<invoice>\n") and content.endswith("\n</invoice>") and "BF-22917" in content


# --- Live check (optional, about 1 cent): uv run pytest -m live -s labs/lab-03-checked-extraction/starter ---


@pytest.mark.live
def test_live_two_invoices_on_haiku_with_structured_outputs():
    client, config, spent = anthropic.Anthropic(), Config(), 0.0
    for stem in ("INV-0702", "INV-0711"):
        result = extract(documents()[stem], client, config)
        spent += result.cost_usd
        print(f"\n{stem}: {result.status} in {result.calls} call(s), ${result.cost_usd:.4f}; "
              f"date {result.invoice and result.invoice.get('invoice_date')}, "
              f"VAT number {result.invoice and result.invoice.get('vat_number')}")
        assert result.status in ("accepted", "corrected_on_retry"), [e.line() for e in result.errors]
    assert spent < 0.01
