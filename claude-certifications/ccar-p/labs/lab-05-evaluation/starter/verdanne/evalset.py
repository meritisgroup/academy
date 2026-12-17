"""An eval set that looks like production, and that the prompt has never seen.

The vendor's 50 cases hold 6 of prompt v2's own few-shot examples (two retyped under another id) and no report
from an audit day. "Design evals that mirror your real-world task distribution. Don't forget to factor in edge
cases!" (Define success criteria and build evaluations, checked 2026-12-17). The README's step 2 gives the rules
and the reason strings.
"""

import math
import unicodedata

from .config import Config

DIMENSIONS = {
    "region": ("eu", "us"),
    "format": ("email", "form"),
    "seriousness": ("serious", "non_serious"),
    "day": ("audit_day", "normal_day"),
}


def _values(record: object) -> dict[str, str]:
    """The four dimension values of a case or a production cell; ValueError case_invalid when one is unreadable."""
    if not isinstance(record, dict):
        raise ValueError("case_invalid:?")
    name = record.get("id", "?")
    serious, audit = record.get("serious"), record.get("audit_day")
    if not isinstance(serious, bool) or not isinstance(audit, bool):
        raise ValueError(f"case_invalid:{name}")
    values = {"region": record.get("region"), "format": record.get("format"),
              "seriousness": "serious" if serious else "non_serious", "day": "audit_day" if audit else "normal_day"}
    for dimension, allowed in DIMENSIONS.items():
        if values[dimension] not in allowed:
            raise ValueError(f"case_invalid:{name}")
    return values


def cell(record: object) -> str:
    """eu|email|serious|audit_day"""
    return "|".join(_values(record).values())


def _shares(mix: object) -> dict[str, float]:
    """Production share per cell. ValueError mix_invalid when a report count is not a non-negative number."""
    if not isinstance(mix, list) or not mix:
        raise ValueError("mix_invalid: a list of production cells with their report counts")
    counts: dict[str, float] = {}
    for entry in mix:
        reports = entry.get("reports") if isinstance(entry, dict) else None
        if isinstance(reports, bool) or not isinstance(reports, (int, float)) or not math.isfinite(reports) \
                or reports < 0:
            raise ValueError("mix_invalid: reports must be a non-negative number")
        key = cell(entry)
        counts[key] = counts.get(key, 0) + reports
    total = sum(counts.values())
    if total <= 0:
        raise ValueError("mix_invalid: no reports")
    return {key: count / total for key, count in counts.items() if count > 0}


def allocate(mix: list[dict], size: int, config: Config | None = None) -> dict[str, int]:
    """Cases per cell: size x share, at least min_per_stratum, the rest by largest remainder (ties in cell order).
    ValueError evalset_too_small."""
    raise NotImplementedError("TODO lab 5 step 2: quotas that follow production, rare cells included")


def normalise_report(text: object) -> str:
    """The text a model reads, up to case, spacing, compatibility forms and invisible characters ("" if not text)."""
    raise NotImplementedError("TODO lab 5 step 2: NFKC, no format characters, case folded, spaces collapsed")


def overlaps(cases: list, examples: list) -> list[str]:
    """Ids of the cases that are a prompt example, by id or by normalised report. ValueError case_invalid for a case
    or an example without a readable id and report."""
    raise NotImplementedError("TODO lab 5 step 2: an example retyped is still an example")


def build_evalset(mix: list[dict], pool: list[dict], size: int, examples: list[dict],
                  config: Config | None = None) -> list[dict]:
    """Stratified to production, never a prompt example, sorted by id. ValueError stratum_short:<cell>."""
    raise NotImplementedError("TODO lab 5 step 2: the pool in id order, each cell up to its quota")


def check_evalset(cases: list[dict], mix: list[dict], examples: list[dict], config: Config | None = None) -> list[str]:
    """overlap_with_prompt_examples:<id>, duplicate_case_id:<id> (after NFKC, strip, casefold),
    stratum_missing:<cell>, mix_off:<dimension>:<value>; evalset_empty; [] when none."""
    raise NotImplementedError("TODO lab 5 step 2: every reason this set does not measure production")
