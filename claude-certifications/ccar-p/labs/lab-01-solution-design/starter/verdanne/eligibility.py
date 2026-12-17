"""Which features a data arrangement covers, checked against the official eligibility table.

The table is `data/feature-eligibility.json`, copied from the page named in its `_source` on its `_checked` date:
for each feature, its `hipaa` and `zdr` columns, and an `aliases` map from other names to the table's names.
"""

from dataclasses import dataclass

from . import data  # noqa: F401  (data.eligibility() reads the table)


@dataclass(frozen=True)
class Violation:
    feature: str
    reason: str


def normalize(name: object) -> str | None:
    """`Message Batches`, `message-batches` and `ＭＥＳＳＡＧＥ_BATCHES` should all become `message_batches`."""
    raise NotImplementedError("TODO lab 1 step 2: unicode compatibility form, case, spaces, hyphens, underscores")


def check_features(features: object, arrangement: object) -> list[Violation]:
    """One Violation per feature the arrangement does not cover. An empty list means: allowed."""
    raise NotImplementedError("TODO lab 1 step 2: read the table, fail closed on anything you do not recognise")
