"""Fictional Kestrel Housing data: tenants, contractors and repair requests (shared, in ccar-f/data/)."""

import json
import os
from functools import lru_cache
from pathlib import Path


def data_dir() -> Path:
    if os.environ.get("KESTREL_DATA"):
        return Path(os.environ["KESTREL_DATA"])
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "tenants.json").exists():
            return parent / "data"
    raise FileNotFoundError("data/tenants.json not found; set KESTREL_DATA")


def _load(name: str) -> list[dict]:
    return json.loads((data_dir() / name).read_text(encoding="utf-8"))


@lru_cache
def tenants() -> dict[str, dict]:
    return {record["tenant_id"]: record for record in _load("tenants.json")}


@lru_cache
def contractors() -> dict[str, dict]:
    return {record["contractor_id"]: record for record in _load("contractors.json")}


@lru_cache
def requests() -> dict[str, dict]:
    return {record["id"]: record for record in _load("requests.json")}
