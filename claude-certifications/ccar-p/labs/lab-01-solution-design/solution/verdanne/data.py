"""Fictional Verdanne Clinical Research data: workloads, adverse-event reports, feature eligibility."""

import json
import os
from functools import lru_cache
from pathlib import Path


def data_dir() -> Path:
    if os.environ.get("VERDANNE_DATA"):
        return Path(os.environ["VERDANNE_DATA"])
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "workloads.json").exists():
            return parent / "data"
    raise FileNotFoundError("data/workloads.json not found; set VERDANNE_DATA")


def _load(name: str) -> dict:
    return json.loads((data_dir() / name).read_text(encoding="utf-8"))


@lru_cache
def workloads() -> dict[str, dict]:
    return {record["id"]: record for record in _load("workloads.json")["workloads"]}


@lru_cache
def organizations() -> dict[str, dict]:
    return _load("workloads.json")["organizations"]


@lru_cache
def cases() -> dict[str, dict]:
    return {record["id"]: record for record in _load("cases.json")["cases"]}


@lru_cache
def eligibility() -> dict:
    """The feature eligibility table, copied from the official page named in its `_source`, on its `_checked` date."""
    return _load("feature-eligibility.json")
