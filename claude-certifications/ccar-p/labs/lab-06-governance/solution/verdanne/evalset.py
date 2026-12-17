"""An eval set that looks like production, and that the prompt has never seen.

    step                    rule                                                         reason
    ---------------------   ----------------------------------------------------------   ---------------------------------
    cell of a case          region x format x seriousness x day, each value checked       case_invalid:<id> (ValueError)
    quota per cell          size x production share, at least min_per_stratum, largest   evalset_too_small (ValueError)
                            remainders get the rest
    pick                    pool order (by id), skipping every prompt example             stratum_short:<cell> (ValueError)
    check an existing set   no prompt example, by id or by text after normalisation       overlap_with_prompt_examples:<id>
                            every production cell present                                stratum_missing:<cell>
    no case id twice (after NFKC, strip, casefold)               duplicate_case_id:<id>
                            each dimension value within mix_tolerance of production      mix_off:<dimension>:<value>

"Design evals that mirror your real-world task distribution. Don't forget to factor in edge cases!" (Define
success criteria and build evaluations, checked 2026-12-17). A prompt example in the eval set measures whether the
model remembers its example, not what it does on a new report.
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
    """Cases per cell: size x share, at least min_per_stratum per cell with production reports, the rest by
    largest remainder (ties in cell order)."""
    config = config or Config()
    shares = _shares(mix)
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError("evalset_too_small: size must be a positive integer")
    exact = {key: size * share for key, share in shares.items()}
    quotas = {key: max(config.min_per_stratum, math.floor(value)) for key, value in exact.items()}
    left = size - sum(quotas.values())
    if left < 0:
        raise ValueError(f"evalset_too_small: {len(quotas)} cells need {sum(quotas.values())} cases")
    for key in sorted(exact, key=lambda key: (-(exact[key] - quotas[key]), key))[:left]:
        quotas[key] += 1
    return quotas


def normalise_report(text: object) -> str:
    """The text a model reads, up to case, spacing, compatibility forms and invisible characters."""
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")  # zero-width and friends
    return " ".join(text.casefold().split())


def overlaps(cases: list, examples: list) -> list[str]:
    """Ids of the cases that are a prompt example, by id or by normalised report text. A case or an example without
    a readable report text is refused (case_invalid): an overlap check that cannot read must not pass."""
    example_ids, example_texts = set(), set()
    for example in examples:
        text = normalise_report(example.get("report") if isinstance(example, dict) else None)
        if not text:
            raise ValueError(f"case_invalid:{example.get('id', '?') if isinstance(example, dict) else '?'}")
        example_texts.add(text)
        if isinstance(example.get("id"), str):
            example_ids.add(example["id"].strip().casefold())
    found = []
    for case in cases:
        text = normalise_report(case.get("report") if isinstance(case, dict) else None)
        name = case.get("id") if isinstance(case, dict) else None
        if not text or not isinstance(name, str):
            raise ValueError(f"case_invalid:{name if isinstance(name, str) else '?'}")
        if text in example_texts or name.strip().casefold() in example_ids:
            found.append(name)
    return found


def build_evalset(mix: list[dict], pool: list[dict], size: int, examples: list[dict],
                  config: Config | None = None) -> list[dict]:
    """Stratified to production, never a prompt example. ValueError stratum_short:<cell> when the pool has too few
    cases left in a cell: say so, do not fill it from another cell."""
    quotas = allocate(mix, size, config)
    excluded = set(overlaps(pool, examples))
    chosen: dict[str, list[dict]] = {key: [] for key in quotas}
    for case in sorted(pool, key=lambda case: case["id"]):
        key = cell(case)
        if case["id"] not in excluded and key in chosen and len(chosen[key]) < quotas[key]:
            chosen[key].append(case)
    for key, quota in quotas.items():
        if len(chosen[key]) < quota:
            raise ValueError(f"stratum_short:{key}: {len(chosen[key])} of {quota}")
    return sorted((case for cases in chosen.values() for case in cases), key=lambda case: case["id"])


def check_evalset(cases: list[dict], mix: list[dict], examples: list[dict], config: Config | None = None) -> list[str]:
    """Every reason this set does not measure production behaviour; [] when it does."""
    config = config or Config()
    if not isinstance(cases, list) or not cases:
        return ["evalset_empty"]
    reasons = [f"overlap_with_prompt_examples:{name}" for name in overlaps(cases, examples)]
    ids = [unicodedata.normalize("NFKC", case["id"]).strip().casefold() for case in cases]
    reasons += [f"duplicate_case_id:{name}" for name in sorted({name for name in ids if ids.count(name) > 1})]
    shares = _shares(mix)
    present = {cell(case) for case in cases}
    reasons += [f"stratum_missing:{key}" for key in sorted(shares) if key not in present]
    for index, (dimension, values) in enumerate(DIMENSIONS.items()):
        for value in values:
            production = sum(share for key, share in shares.items() if key.split("|")[index] == value)
            in_set = sum(1 for case in cases if cell(case).split("|")[index] == value) / len(cases)
            if abs(in_set - production) > config.mix_tolerance:
                reasons.append(f"mix_off:{dimension}:{value}")
    return reasons
