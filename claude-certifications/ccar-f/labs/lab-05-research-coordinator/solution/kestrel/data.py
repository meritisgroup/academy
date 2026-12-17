"""Fictional Kestrel Housing data (shared, in ccar-f/data/): tenants, contractors, repair requests, open repairs,
the 40 logged intake requests with the tool that should have handled each, and 12 contractor invoices."""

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


@lru_cache
def invoices() -> dict[str, str]:
    """The 12 sample contractor invoices, by file stem (INV-0701 ...): the text accounts payable receives."""
    return {path.stem: path.read_text(encoding="utf-8") for path in sorted((data_dir() / "invoices").glob("INV-*.txt"))}


@lru_cache
def expected_invoices() -> dict[str, dict]:
    """What a careful clerk keys from each sample invoice, and the status the checks should reach."""
    records = json.loads((data_dir() / "invoices" / "expected.json").read_text(encoding="utf-8"))
    return {stem: record for stem, record in records.items() if not stem.startswith("_")}


def conversation(name: str = "gwen-40-turns") -> dict:
    """A tenant's conversation: its turns, the events Kestrel's systems recorded, and the next message.
    A fresh copy every call: a conversation object grows as it runs."""
    return json.loads((data_dir() / "conversations" / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache
def policy() -> dict:
    """The request types Kestrel Repairs may handle on its own."""
    return json.loads((data_dir() / "policy.json").read_text(encoding="utf-8"))


@lru_cache
def human_request_phrasings() -> dict:
    """Pilot messages labelled by the desk: asks for a person, look-alikes, anger without a request."""
    return json.loads((data_dir() / "human-request-phrasings.json").read_text(encoding="utf-8"))


@lru_cache
def triage_labels() -> list[dict]:
    """300 triage decisions the model made at 90 % confidence or more, each checked by the repairs desk."""
    lines = (data_dir() / "triage-labels.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def maintenance_record(reference: str) -> dict:
    """The maintenance system's full record of one repair: 40 fields, most of them for the desk, not the tenant."""
    return json.loads((data_dir() / "maintenance" / f"{reference}.json").read_text(encoding="utf-8"))


def research_questions() -> list[dict]:
    """The board's questions for the damp-and-mould report, each with the subagents it needs."""
    return json.loads((data_dir() / "research" / "questions.json").read_text(encoding="utf-8"))


def research_records(source_id: str) -> list[dict]:
    """One research source as records, each with an `id` a finding can cite. Unknown source: KeyError.

    repair-logs       repair-logs.jsonl     one job per line (J-xxxxx), Kestrel's maintenance system
    inspections-2024  inspections.jsonl     the 2024 stock condition inspections: estate summaries and homes
    survey-2025       survey-2025.json      the 2025 tenant survey, question 7 and comment themes, fieldwork June 2025
    regulator-guidance regulator-guidance.md one record per numbered section (2.1 ...), no estate
    """
    folder = data_dir() / "research"
    if source_id in ("repair-logs", "inspections-2024"):
        name = "repair-logs.jsonl" if source_id == "repair-logs" else "inspections.jsonl"
        lines = (folder / name).read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]
    if source_id == "survey-2025":
        survey = json.loads((folder / "survey-2025.json").read_text(encoding="utf-8"))
        return [{**row, "fieldwork": survey["fieldwork"],
                 **({"question": survey["question"]} if "kind" not in row else {})} for row in survey["results"]]
    if source_id == "regulator-guidance":
        records, current = [], None
        for line in (folder / "regulator-guidance.md").read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                number, _, title = line[3:].partition(" ")
                current = {"id": number, "title": title, "text": "", "date": "2026"}
                records.append(current)
            elif current is not None and line.strip():
                current["text"] = (current["text"] + " " + line.strip()).strip()
        return records
    raise KeyError(source_id)
