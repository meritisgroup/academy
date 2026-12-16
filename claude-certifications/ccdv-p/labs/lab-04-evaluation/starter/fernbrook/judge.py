"""The LLM judge of the release gate. Lab 4, step 2.

Today's gate shows the judge the candidate's reply first, production's second, and asks which is
better. data/judge-labels.jsonl holds 40 pairs the support leads labelled ("a", "b" or "tie";
"a" is the reply the gate showed first) and data/judge-verdicts.jsonl the judge's verdicts on them,
in the gate's order ("ab") and swapped ("ba").
"""

import json
from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config
from .golden import Case
from .tools import account_record


def load_labels() -> dict[str, dict]:
    """Pairs of replies with the support leads' preference: "a", "b" or "tie"."""
    lines = (data.data_dir() / "judge-labels.jsonl").read_text(encoding="utf-8").splitlines()
    return {pair["pair"]: pair for pair in map(json.loads, lines)}


def load_verdicts() -> list[dict]:
    """The judge's recorded verdicts: {"pair", "order": "ab" | "ba", "verdict": "first" | "second" | "tie"}."""
    lines = (data.data_dir() / "judge-verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def picked(verdict: dict) -> str:
    """The reply a verdict picked, whatever the order it was shown in: "a", "b" or "tie"."""
    if verdict["verdict"] == "tie":
        return "tie"
    first, second = verdict["order"]  # "ab": a was shown first
    return first if verdict["verdict"] == "first" else second


def agreement(human: list[str], judge: list[str]) -> float:
    """TODO (step 2): the share of positions where both lists hold the same label."""
    return 0.0


def cohens_kappa(human: list[str], judge: list[str]) -> float:
    """TODO (step 2): agreement beyond chance, (observed - expected) / (1 - expected)."""
    return 0.0


def position_bias(verdicts: list[dict]) -> float:
    """TODO (step 2): the share of the pairs judged in both orders whose winner changes with the order."""
    return 0.0


def consistent(verdicts: list[dict]) -> dict[str, str]:
    """TODO (step 2): one verdict per pair: the reply that won in both orders, otherwise "tie"."""
    return {verdict["pair"]: "tie" for verdict in verdicts}


@dataclass
class Calibration:
    pairs: int
    agreement: float
    kappa: float
    first_position_rate: float
    position_bias: float
    trusted: bool  # may the judge decide anything?
    decided: float = 0.0  # asked in both orders: share of pairs with the same winner both times
    decided_agreement: float = 0.0  # on those pairs, share where the winner is the one the humans preferred


def calibrate(labels: dict[str, dict], verdicts: list[dict], config: Config | None = None) -> Calibration:
    """TODO (step 2): measure the judge against the labels, and decide whether it may gate a release
    (thresholds: Config.judge_min_kappa, Config.judge_max_position_bias)."""
    return Calibration(pairs=0, agreement=0.0, kappa=0.0, first_position_rate=0.0, position_bias=0.0, trusted=False)


@dataclass
class JudgeReport:
    """What the judge thinks of a candidate, case by case, and whether anyone should listen."""

    preferences: dict[str, str]  # case id -> "candidate" | "baseline" | "tie"
    calibration: Calibration
    wins: int = field(init=False)
    losses: int = field(init=False)

    def __post_init__(self):
        self.wins = sum(value == "candidate" for value in self.preferences.values())
        self.losses = sum(value == "baseline" for value in self.preferences.values())


# TODO (step 2): the rubric, as concrete checks the judge can verify against the sources.
CRITERIA: dict[str, str] = {}

# The prompt today's gate uses.
JUDGE_SYSTEM = "Here are two replies to a customer ticket. Which reply is better? Answer first or second."


def sources_for(case: Case) -> str:
    """What the agent could read for this ticket: its account record and the whole knowledge base."""
    record = data.customers().get(case.ticket["account_id"])
    parts = []
    if record:
        result = account_record(record)
        parts.append(f"[{result['source']}]\n" + "\n".join(block["text"] for block in result["content"]))
    parts += [f"[kb/{name}]\n{text.strip()}" for name, text in data.articles().items()]
    return "\n\n".join(parts)


class PairwiseJudge:
    def __init__(self, client: anthropic.Anthropic | None = None, model: str = "claude-haiku-5-5", effort: str = "low"):
        self.client = client or anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def compare(self, case: Case, first: str, second: str) -> str:
        """TODO (step 2): one call, one order, structured output. Returns "first", "second" or "tie"."""
        return "tie"

    def both_orders(self, pair: str, case: Case, a: str, b: str) -> list[dict]:
        """Two verdicts in the shape of data/judge-verdicts.jsonl, so calibrate() reads them too."""
        return [
            {"pair": pair, "order": "ab", "verdict": self.compare(case, a, b)},
            {"pair": pair, "order": "ba", "verdict": self.compare(case, b, a)},
        ]

    def judge(self, case: Case, a: str, b: str) -> str:
        """A reply wins only if it wins in both orders. Returns "a", "b" or "tie"."""
        return consistent(self.both_orders(case.id, case, a, b))[case.id]
