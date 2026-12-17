"""Fictional Larkspur Cycles data: the shop's facts and recorded chat conversations."""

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
