"""AI code review in shadow mode (lab 8, step 4).

On day one the AI reviewer was a blocking gate: any finding failed the merge check. It blocked 12 of the 30 pull
requests the humans approved. data/fleet/reviews.jsonl holds 40 past PRs, each with the human verdict and the AI
reviewer's findings. "Block" is the positive class, the human verdict the reference.

TODO: count the four cells and the rates in `shadow_report`, and decide in `gate_mode` when the reviewer may block.
"""

from collections import Counter
from dataclasses import dataclass, field

from .config import Config


@dataclass
class ShadowReport:
    prs: int
    tp: int  # both block
    fp: int  # the AI blocks a PR the humans approved
    fn: int  # the humans send back a PR the AI lets through
    tn: int
    false_blocks_by_category: Counter = field(default_factory=Counter)  # what to stop blocking on

    @property
    def agreement(self) -> float:
        return 0.0  # TODO

    @property
    def precision(self) -> float:
        return 0.0  # TODO

    @property
    def recall(self) -> float:
        return 0.0  # TODO

    @property
    def false_block_rate(self) -> float:
        return 0.0  # TODO


def shadow_report(reviews: list[dict], block_on: tuple[str, ...]) -> ShadowReport:
    """TODO: the AI would block a PR when one of its findings has a severity in `block_on`."""
    return ShadowReport(len(reviews), 0, 0, 0, 0)


def gate_mode(reviews: list[dict], config: Config) -> tuple[str, list[str]]:
    """TODO: "blocking" only when the thresholds of `config` hold on enough PRs; else "advisory" and the reasons."""
    return "blocking", []
