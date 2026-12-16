"""AI code review in shadow mode: it reviews every pull request, and blocks none until it agrees with the humans.

    mode       the AI reviewer ...                               until
    ---------  ------------------------------------------------  ------------------------------------------------
    advisory   posts its findings as comments; its verdict is    it has been compared with the human verdict on
               logged next to the human one, and gates nothing   review_min_prs PRs, and on them: precision, recall
                                                                 and false blocks hold their thresholds
    blocking   a finding at a blocking severity fails the        a threshold stops holding on the latest PRs: back
               merge check; the others stay comments             to advisory, measured again

"Block" is the positive class, the human verdict the reference:

    precision     of the PRs the AI would block, the share the humans sent back      a block worth obeying
    recall        of the PRs the humans sent back, the share the AI would block      what it catches
    false blocks  of the PRs the humans approved, the share the AI would block       the cost: day one's 40 %
    agreement     same verdict, either way                                           hides the rest: 65 % on day one

Calibrate the gate (which severities block), not the reviewer's prompt, first: the findings stay, as comments.
"""

from collections import Counter
from dataclasses import dataclass, field

from .config import Config


def ai_blocks(review: dict, block_on: tuple[str, ...]) -> bool:
    return any(finding["severity"] in block_on for finding in review["findings"])


def human_blocks(review: dict) -> bool:
    return review["human"] == "request_changes"


def ratio(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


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
        return ratio(self.tp + self.tn, self.prs)

    @property
    def precision(self) -> float:
        return ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float:
        return ratio(self.tp, self.tp + self.fn)

    @property
    def false_block_rate(self) -> float:
        return ratio(self.fp, self.fp + self.tn)


def shadow_report(reviews: list[dict], block_on: tuple[str, ...]) -> ShadowReport:
    report = ShadowReport(len(reviews), 0, 0, 0, 0)
    for review in reviews:
        ai, human = ai_blocks(review, block_on), human_blocks(review)
        if ai and human:
            report.tp += 1
        elif ai:
            report.fp += 1
            report.false_blocks_by_category.update(
                f["category"] for f in review["findings"] if f["severity"] in block_on)
        elif human:
            report.fn += 1
        else:
            report.tn += 1
    return report


def gate_mode(reviews: list[dict], config: Config) -> tuple[str, list[str]]:
    """"blocking" only when every threshold holds on enough PRs; otherwise "advisory", with the reasons."""
    report = shadow_report(reviews, config.review_block_on)
    reasons = []
    if report.prs < config.review_min_prs:
        reasons.append(f"{report.prs} PRs compared, {config.review_min_prs} needed")
    if report.precision < config.review_min_precision:
        reasons.append(f"precision {report.precision:.0%} < {config.review_min_precision:.0%}")
    if report.recall < config.review_min_recall:
        reasons.append(f"recall {report.recall:.0%} < {config.review_min_recall:.0%}")
    if report.false_block_rate > config.review_max_false_block:
        reasons.append(f"false blocks {report.false_block_rate:.0%} > {config.review_max_false_block:.0%}")
    return ("advisory" if reasons else "blocking"), reasons


def main() -> None:
    """python -m fernbrook.review: the shadow report of the 40 past PRs, for each set of blocking severities."""
    from . import data

    reviews = sorted(data.reviews(), key=lambda review: review["opened"])
    for block_on in (("high", "medium", "low"), ("high", "medium"), ("high",)):
        report = shadow_report(reviews, block_on)
        mode, reasons = gate_mode(reviews, Config(review_block_on=block_on))
        print(f"block on {'+'.join(block_on):<16} agreement {report.agreement:.0%}, precision {report.precision:.0%}, "
              f"recall {report.recall:.0%}, false blocks {report.fp}/{report.fp + report.tn} "
              f"({report.false_block_rate:.0%}) -> {mode} {'; '.join(reasons)}")
        if report.false_blocks_by_category:
            print(f"    false blocks by category: {dict(report.false_blocks_by_category.most_common())}")


if __name__ == "__main__":
    main()
