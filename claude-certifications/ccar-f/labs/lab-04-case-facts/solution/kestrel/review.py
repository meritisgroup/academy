"""Where human review of triage can stop: segment by segment, never on one overall figure.

    segment status      when                                                       the desk
    ------------------  ---------------------------------------------------------  ---------------------------------
    insufficient_data   fewer than min_n labelled decisions in the segment          keeps reviewing every decision
    human_review        accuracy below the threshold                               keeps reviewing every decision
    auto_approve        accuracy at or above the threshold, with min_n labels      stops reviewing, except the sample

    A segment is trade x channel ("gas/chat"). The sample: up to sample_per_segment high-confidence decisions
    from EVERY segment, auto_approve included: that is how a segment that drifts is caught. Seeded, so the same
    labels give the same sample.

    Fail closed: a label without its fields, a "correct" that is not a boolean, a threshold outside (0, 1] or a
    min_n below 1 is a ValueError, never a guess.
"""

import random
from dataclasses import dataclass, field

STATUSES = ("auto_approve", "human_review", "insufficient_data")


@dataclass(frozen=True)
class Segment:
    name: str
    n: int
    correct: int
    status: str

    @property
    def accuracy(self) -> float:
        return self.correct / self.n


@dataclass
class ReviewPlan:
    overall_accuracy: float
    segments: dict[str, Segment] = field(default_factory=dict)
    sample: list[str] = field(default_factory=list)  # label ids a person still checks this week


def _segment(label) -> str:
    if not isinstance(label, dict):
        raise ValueError("a label must be an object")
    trade, channel, correct, label_id = (label.get(k) for k in ("trade", "channel", "correct", "id"))
    if not all(isinstance(v, str) and v.strip() for v in (trade, channel, label_id)) or not isinstance(correct, bool):
        raise ValueError(f"unreadable label: {label!r}")
    return f"{trade.strip().lower()}/{channel.strip().lower()}"


def review_plan(labels: list[dict], threshold: float = 0.95, min_n: int = 20, sample_per_segment: int = 5,
                min_confidence: float = 0.9, seed: int = 0) -> ReviewPlan:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    if isinstance(min_n, bool) or not isinstance(min_n, int) or min_n < 1:
        raise ValueError("min_n must be a positive integer")
    if not labels:
        raise ValueError("no labels: nothing can be auto-approved")
    groups: dict[str, list[dict]] = {}
    for label in labels:
        groups.setdefault(_segment(label), []).append(label)

    segments = {}
    for name, rows in sorted(groups.items()):
        correct = sum(row["correct"] for row in rows)
        if len(rows) < min_n:
            status = "insufficient_data"
        elif correct / len(rows) >= threshold:
            status = "auto_approve"
        else:
            status = "human_review"
        segments[name] = Segment(name, len(rows), correct, status)

    rng = random.Random(seed)
    sample = []
    for name, rows in sorted(groups.items()):
        confident = [row["id"] for row in rows if isinstance(row.get("confidence"), (int, float))
                     and row["confidence"] >= min_confidence]
        sample += sorted(rng.sample(confident, min(sample_per_segment, len(confident))))
    overall = sum(label["correct"] for label in labels) / len(labels)
    return ReviewPlan(overall, segments, sample)
