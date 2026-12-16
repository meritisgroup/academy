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


def backlog() -> list[dict]:
    """The maintenance tasks for the coding-agent fleet (lab 8), each with the files it touches and its checks."""
    return json.loads((data_dir() / "fleet" / "backlog.json").read_text(encoding="utf-8"))


def reviews() -> list[dict]:
    """40 past pull requests (lab 8): the human verdict, and what the AI reviewer said in shadow mode."""
    lines = (data_dir() / "fleet" / "reviews.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def incident(incident_id: str) -> dict:
    """A failed CI run (lab 8): the commit that broke it, the checks that failed, and the log."""
    folder = data_dir() / "fleet" / "incidents"
    record = json.loads((folder / f"{incident_id}.json").read_text(encoding="utf-8"))
    return {**record, "log": (folder / record["log_file"]).read_text(encoding="utf-8")}


def thread(thread_id: str) -> list[dict]:
    """The messages of a long thread (lab 6), each as a ticket: TH-3001-1, TH-3001-2, ..."""
    raw = json.loads((data_dir() / "threads" / f"{thread_id}.json").read_text(encoding="utf-8"))
    return [
        {"id": f"{raw['id']}-{number}", "account_id": raw["account_id"], "from": raw["from"], **message}
        for number, message in enumerate(raw["messages"], start=1)
    ]
