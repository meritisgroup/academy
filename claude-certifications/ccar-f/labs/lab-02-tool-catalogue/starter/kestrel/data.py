"""Fictional Kestrel Housing data (shared, in ccar-f/data/): tenants, contractors, repair requests, open repairs,
and the 40 logged intake requests with the tool that should have handled each."""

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
    """The pilot week (R-2001 to R-2008) and January's requests (R-2101 onwards)."""
    return {record["id"]: record for name in ("requests.json", "requests-2027-01.json") for record in _load(name)}


@lru_cache
def repairs() -> dict[str, dict]:
    """Kestrel's maintenance system, by repair reference (RR-xxxxx). Records carry internal fields too."""
    return {record["reference"]: record for record in _load("repairs.json")}


@lru_cache
def tool_choice_cases() -> list[dict]:
    """40 logged intake requests: the tool that should have answered, in the old and the new catalogue."""
    return _load("tool-choice-cases.json")
