"""Fictional Fernbrook Logistics data: customers, tickets and the knowledge base."""

import json
import os
from functools import lru_cache
from pathlib import Path


def data_dir() -> Path:
    if os.environ.get("FERNBROOK_DATA"):
        return Path(os.environ["FERNBROOK_DATA"])
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "customers.json").exists():
            return parent / "data"
    raise FileNotFoundError("data/customers.json not found; set FERNBROOK_DATA")


@lru_cache
def customers() -> dict[str, dict]:
    records = json.loads((data_dir() / "customers.json").read_text(encoding="utf-8"))
    return {record["account_id"]: record for record in records}


@lru_cache
def tickets() -> dict[str, dict]:
    records = json.loads((data_dir() / "tickets.json").read_text(encoding="utf-8"))
    return {record["id"]: record for record in records}


@lru_cache
def articles() -> dict[str, str]:
    return {path.stem: path.read_text(encoding="utf-8") for path in sorted((data_dir() / "kb").glob("*.md"))}


@lru_cache
def claims() -> dict:
    """What the claims desk knows besides the ticket (lab 7): when each claim ticket was received, the photos
    attached to it, and the transport price of each shipment."""
    return json.loads((data_dir() / "claims.json").read_text(encoding="utf-8"))


def thread(thread_id: str) -> list[dict]:
    """The messages of a long thread (lab 6), each as a ticket: TH-3001-1, TH-3001-2, ..."""
    raw = json.loads((data_dir() / "threads" / f"{thread_id}.json").read_text(encoding="utf-8"))
    return [
        {"id": f"{raw['id']}-{number}", "account_id": raw["account_id"], "from": raw["from"], **message}
        for number, message in enumerate(raw["messages"], start=1)
    ]
