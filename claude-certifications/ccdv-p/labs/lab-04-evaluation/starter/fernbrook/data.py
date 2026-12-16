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
