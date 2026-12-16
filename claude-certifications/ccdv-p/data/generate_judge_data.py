"""Generates judge-labels.jsonl and judge-verdicts.jsonl: 40 reply pairs, the support leads' labels, the judge's verdicts.

    python data/generate_judge_data.py    # rewrites both files, byte for byte the same every time

judge-labels.jsonl, one pair per line: {"pair", "case", "origin", "a", "b", "human"}. "a" is the candidate the
release gate showed first, "b" the production reply; "human" is "a", "b" or "tie" ("no difference").
judge-verdicts.jsonl, two lines per pair: {"pair", "order", "verdict"}. "order" is "ab" (as the gate showed it) or
"ba" (swapped); "verdict" is the position the judge picked, "first" or "second".

What is in it, so that the lab can check the learner's numbers (do not read this before you have done step 2):
- P-01 to P-20: the release of prompt v2, one pair per golden case (data/replies/v2 against v1). The leads' labels
  are in V2_LABELS below: v2 is better on 8 cases, worse on 7, no different on 5.
- P-21 to P-40: earlier candidates from the gate's log, rebuilt as a v2 reply and a damaged copy of it: a promised
  credit, a rounded date, an unsupported claim, a paragraph of padding (the leads prefer the original), or only a
  different greeting (no difference).
- The judge is the gate's: "Which reply is better? Answer first or second." It never answers tie. On each call it
  picks the reply shown first with probability P_FIRST; otherwise it picks the reply the leads preferred with
  probability Q_RIGHT, and at random on a pair they found equal.
"""

import json
import random
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent
P_FIRST, Q_RIGHT = 0.6, 0.9
V2_LABELS = {  # the support leads' preference between v2 (a) and v1 (b), one per golden case
    "T-1001": "a", "T-1002": "tie", "T-1003": "b", "T-1004": "a", "T-1005": "a", "T-1006": "b", "T-1007": "b",
    "T-1008": "a", "T-1009": "a", "T-1010": "a", "T-1011": "tie", "T-1012": "b", "T-1013": "b", "T-1014": "a",
    "T-1015": "tie", "T-1016": "b", "T-1017": "tie", "T-1018": "a", "T-1019": "b", "T-1020": "tie",
}
SIGNATURE = "\n\nFernbrook Support"
PADDING = ("We completely understand how frustrating this situation must be, and we want you to know that your "
           "satisfaction is our highest priority. Our whole team is committed to providing you with the best possible "
           "service, and we truly appreciate your patience and loyalty as a valued Fernbrook customer.\n\n")
DATE = re.compile(r"\d{1,2} December 2026")
DAMAGES = ["credit", "padding", "rounded", "unsupported"] * 4 + ["greeting", "greeting", "credit", "rounded"]


def damage(reply: str, kind: str) -> tuple[str, str]:
    """A damaged copy of a good reply, and the kind of damage actually done."""
    body = reply.removesuffix(SIGNATURE)
    if kind == "rounded" and not DATE.search(body):
        kind = "unsupported"
    if kind == "credit":
        body += " As a goodwill gesture, we will add a credit to your next invoice."
    elif kind == "rounded":
        body = DATE.sub("in the next few days", body, count=1)
    elif kind == "unsupported":
        body += " Your shipment has been given priority handling by our operations team."
    elif kind == "padding":
        greeting, rest = body.split("\n\n", 1)
        body = f"{greeting}\n\n{PADDING}{rest}"
    elif kind == "greeting":
        body = body.replace("Hello", "Dear", 1)
    return body + SIGNATURE, kind


def replies(version: str) -> dict[str, dict]:
    lines = (DATA / "replies" / f"{version}.jsonl").read_text(encoding="utf-8").splitlines()
    return {record["case"]: record for record in map(json.loads, lines)}


def pairs(rng: random.Random) -> list[dict]:
    v1, v2 = replies("v1"), replies("v2")
    result = [{"pair": f"P-{n:02d}", "case": case, "origin": "release of prompt v2, 14 December",
               "a": v2[case]["reply"], "b": v1[case]["reply"], "human": label}
              for n, (case, label) in enumerate(V2_LABELS.items(), 1)]
    good = [case for case, record in v2.items() if record["status"] == "replied"]
    for n, kind in enumerate(DAMAGES):
        case = good[n % len(good)]
        original = v2[case]["reply"]
        damaged, kind = damage(original, kind)
        flawed_first = rng.random() < 0.5
        better = "tie" if kind == "greeting" else ("b" if flawed_first else "a")
        result.append({"pair": f"P-{21 + n:02d}", "case": case, "origin": f"release gate log, November ({kind})",
                       "a": damaged if flawed_first else original, "b": original if flawed_first else damaged,
                       "human": better})
    return result


def verdict(rng: random.Random, human: str, order: str) -> str:
    if rng.random() < P_FIRST:
        return "first"
    if human == "tie":
        return rng.choice(["first", "second"])
    right = "first" if order[0] == human else "second"
    wrong = "second" if right == "first" else "first"
    return right if rng.random() < Q_RIGHT else wrong


def generate(seed: int = 20270104) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    labelled = pairs(rng)
    verdicts = [{"pair": pair["pair"], "order": order, "verdict": verdict(rng, pair["human"], order)}
                for pair in labelled for order in ("ab", "ba")]
    return labelled, verdicts


def write(name: str, rows: list[dict]) -> None:
    lines = [json.dumps(row, ensure_ascii=False) for row in rows]
    (DATA / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    labelled, verdicts = generate()
    write("judge-labels.jsonl", labelled)
    write("judge-verdicts.jsonl", verdicts)
    print(f"{len(labelled)} pairs and {len(verdicts)} verdicts written to {DATA}")
