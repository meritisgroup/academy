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


# Lab 2 data


def tier_effort_runs() -> list[dict]:
    """Yuki's recorded runs: one row per eval case, model and effort (fictional teaching data)."""
    text = (data_dir() / "tier-effort-runs.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


@lru_cache
def quality_bars() -> dict:
    """The bars each workload must meet, agreed before the measurement."""
    return _load("quality-bars.json")


@lru_cache
def agent_profiles() -> dict[str, dict]:
    return {record["id"]: record for record in _load("agent-profiles.json")["profiles"]}


@lru_cache
def vterm_guide() -> str:
    """The VTERM coding guide: long, stable, shared by every intake request."""
    return (data_dir() / "vterm-guide.md").read_text(encoding="utf-8")


# Lab 3 data


@lru_cache
def mcp_catalog() -> dict:
    """The MCP servers, their 14 tools, each agent's allowlist and inputs, and the resources to integrate."""
    return _load("mcp-servers.json")


@lru_cache
def signal_data() -> dict:
    """Signal investigations, pseudonymised cases, abstracts and labels (fictional)."""
    return _load("signal-cases.json")


def signals() -> dict[str, dict]:
    return {record["id"]: record for record in signal_data()["signals"]}


# Lab 4 data


@lru_cache
def traffic_profile() -> dict:
    """The audit day of 3 February, the request shapes, the tier and workspace limits (sources in the file)."""
    return _load("traffic-profile.json")


def batch_results_text() -> str:
    """The results file of the week-5 literature batch, as downloaded: out of order, one line cut short."""
    return (data_dir() / "batch-results.jsonl").read_text(encoding="utf-8")


# Lab 5 data


@lru_cache
def eval_pool() -> dict:
    """The production mix of January 2027, the pool of past reports with their confirmed triage, prompt v2's
    few-shot examples and the vendor's 50-case eval set (fictional)."""
    return _load("eval-pool.json")


@lru_cache
def release_criteria() -> dict:
    """The criteria of the Sonnet-to-Haiku change, who agreed each and when, and the date of the paired run."""
    return _load("release-criteria.json")


def eval_runs() -> list[dict]:
    """Yuki's paired runs of 8 February 2027: 60 cases, baseline and candidate, 3 trials each (fictional)."""
    text = (data_dir() / "eval-runs.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def physician_labels() -> list[dict]:
    """Twelve narratives Dr. Kaya labelled, with the verdicts two judge models gave them live on 17 Dec 2026."""
    text = (data_dir() / "physician-labels.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]
