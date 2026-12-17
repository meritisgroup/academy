"""Fictional Larkspur Cycles data: the shop's facts, recorded chat conversations, policies, the golden set,
customer accounts, the e-mail inbox, the workshop calendar and the recorded model comparison."""

import json
import os
from functools import lru_cache
from pathlib import Path


def data_dir() -> Path:
    if os.environ.get("LARKSPUR_DATA"):
        return Path(os.environ["LARKSPUR_DATA"])
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "shop.json").exists():
            return parent / "data"
    raise FileNotFoundError("data/shop.json not found; set LARKSPUR_DATA")


@lru_cache
def shop() -> dict:
    return json.loads((data_dir() / "shop.json").read_text(encoding="utf-8"))


@lru_cache
def conversations() -> dict[str, dict]:
    records = json.loads((data_dir() / "conversations.json").read_text(encoding="utf-8"))
    return {record["id"]: record for record in records}


@lru_cache
def policies() -> dict[str, str]:
    """Priya's policy files, {file name: text}, in file-name order (the same bytes on every call)."""
    folder = data_dir() / "policies"
    return {path.name: path.read_text(encoding="utf-8").strip() for path in sorted(folder.glob("*.md"))}


@lru_cache
def golden_questions() -> list[dict]:
    """The golden set: id, question, slice ("answerable" | "not_in_policies"), must_include, must_not_include."""
    return json.loads((data_dir() / "golden-questions.json").read_text(encoding="utf-8"))


@lru_cache
def customers() -> dict[str, dict]:
    """Customer accounts by account id: name, email, bikes [{bike_id, type}]."""
    records = json.loads((data_dir() / "customers.json").read_text(encoding="utf-8"))
    return {record["account_id"]: record for record in records}


@lru_cache
def inbox() -> list[dict]:
    """A morning of e-mails: id, from, account_id (None if the sender has no account), subject, body, and
    Priya's label {category, urgency, bike_id}."""
    lines = (data_dir() / "inbox.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def workshop_slots() -> dict:
    """Bram's workshop calendar: slots [{slot_id, workshop, start, booked}] and bookings [{booking_id, account_id,
    slot_id, bike_id, service}]. Not cached: each Ledger gets its own copy to change."""
    return json.loads((data_dir() / "workshop-slots.json").read_text(encoding="utf-8"))


@lru_cache
def model_results() -> dict:
    """Lab 2's golden set and lab 3's inbox, run on Haiku 5.5 and Sonnet 5.5 and scored per slice:
    {"tasks": {task: {model: {"slices": {slice: [passed, total]}, "cases": n, "cost_usd": x}}}, ...}."""
    return json.loads((data_dir() / "model-results.json").read_text(encoding="utf-8"))
