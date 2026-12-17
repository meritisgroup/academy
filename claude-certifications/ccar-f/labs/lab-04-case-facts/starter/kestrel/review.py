"""Where human review of triage can stop: Priya's proposal.

"The model is right 96 % of the time when it says it is 90 % sure: stop reviewing those." One accuracy figure, for
every trade and channel.
"""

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


def review_plan(labels: list[dict], threshold: float = 0.95, min_n: int = 20, sample_per_segment: int = 5,
                min_confidence: float = 0.9, seed: int = 0) -> ReviewPlan:
    """Priya's proposal. TODO step 6: accuracy per segment (trade/channel), min_n, a sample in every segment."""
    try:
        overall = sum(label["correct"] for label in labels) / len(labels)
        status = "auto_approve" if overall >= threshold else "human_review"
        segments = {}
        for label in labels:
            name = f"{label['trade']}/{label['channel']}"
            old = segments.get(name, Segment(name, 0, 0, status))
            segments[name] = Segment(name, old.n + 1, old.correct + label["correct"], status)
    except (KeyError, TypeError, ZeroDivisionError):
        raise NotImplementedError("TODO step 6: labels that cannot be read are refused (ValueError)") from None
    return ReviewPlan(overall, segments, [])
