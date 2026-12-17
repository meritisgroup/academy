"""Which features a data arrangement covers, checked against the official eligibility table, failing closed.

The table is `data/feature-eligibility.json`, copied from the page named in its `_source` on its `_checked` date.
A name is compared after normalisation (unicode compatibility form, case, spaces, hyphens, underscores); anything
that is not a known feature name is a violation, never a pass: a feature nobody recognises is a feature nobody
checked.

    arrangement   column   eligible values                 violation reason
    -----------   ------   -----------------------------   ----------------------------------
    hipaa         hipaa    yes                             feature_not_hipaa_eligible:<feature>
    legacy_zdr    zdr      yes, yes_qualified, legacy_only feature_not_zdr_eligible:<feature>
    standard      -        every known feature             -
    (anything)    -        -                               unknown_arrangement
    unknown name, None, a non-string                       unknown_feature
"""

import re
import unicodedata
from dataclasses import dataclass

from . import data

COLUMNS = {"hipaa": ("hipaa", {"yes"}), "legacy_zdr": ("zdr", {"yes", "yes_qualified", "legacy_only"})}


@dataclass(frozen=True)
class Violation:
    feature: str
    reason: str


def normalize(name: object) -> str | None:
    """`Message Batches`, `message-batches` and `ＭＥＳＳＡＧＥ_BATCHES` all become `message_batches`."""
    if not isinstance(name, str):
        return None
    text = unicodedata.normalize("NFKC", name).casefold()
    text = re.sub(r"[\s\-_]+", "_", text).strip("_")
    return text or None


def check_features(features: object, arrangement: object) -> list[Violation]:
    table = data.eligibility()
    if not isinstance(features, (list, tuple)):
        return [Violation(repr(features), "unknown_feature")]  # a bare string or None is not a list of features
    org = normalize(arrangement)
    if org not in table["arrangements"]:
        return [Violation(repr(arrangement), "unknown_arrangement")]

    violations = []
    for raw in features:
        name = normalize(raw)
        name = table["aliases"].get(name, name)
        row = table["features"].get(name)
        if row is None:
            violations.append(Violation(repr(raw), "unknown_feature"))
            continue
        if org in COLUMNS:
            column, eligible = COLUMNS[org]
            if row[column] not in eligible:
                violations.append(Violation(name, f"feature_not_{column}_eligible:{name}"))
    return violations
