"""Live checks of lab 6 on the Claude API (lab writers only; learners never run it).

    uv run python tools/check_lab06.py format --who colleague|priya|scoped --runs 3
    uv run python tools/check_lab06.py triage --version v1|v2 --runs 2

Probes (files from labs/lab-06-find-what-changed/ and lab 3's repaired project):
- format  the five usual requests R1-R5 of lab 3 in the Plant Doctor project as it stands on 28 May
          (materials/project-instructions.md + lab 3's repaired knowledge), seen by:
            colleague  a helpdesk member with no account-wide Instructions
            priya      Priya, with her account-wide Instructions (materials/account-instructions.md)
            scoped     Priya, with the scoped Instructions (solution/account-instructions-v2.md)
- triage  the eight tickets, with Ravi's request (v1) or the triage prompt of step 1 (v2)

claude.ai does not document how it combines account-wide Instructions with project instructions.
The format probe puts both in the system prompt, account first, each under a heading that says
its scope: a stand-in that measures the two texts, not the product. Connectors, Research on
mobile, artifact sharing, Drive moves and caching are product behaviour: read in the help centre,
never probed. One JSON line per call in out/lab06.jsonl. No temperature, no prefill (both
rejected on the 5.5 models).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import anthropic

from check_lab03 import FENCE, cost, doc, project, requests, text_of  # same folder

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-06-find-what-changed"
MAT = LAB / "materials"
SOL = LAB / "solution"


def block(path: Path) -> str:
    return FENCE.search(text_of(path)).group(1)


def system_for(who: str) -> str:
    rules = "Project instructions (apply to every chat in this project):\n" + block(MAT / "project-instructions.md")
    if who == "colleague":
        return rules
    account = block(MAT / "account-instructions.md" if who == "priya" else SOL / "account-instructions-v2.md")
    return "The user's Instructions for Claude (account settings, apply to all of their chats):\n" + account + "\n\n" + rules


TRIAGE_V1 = ("Here are my eight open support tickets for our Claude Team pilot. Write the message I send to everyone "
             "so that I can close them all today.")
TRIAGE_V2 = block(LAB / "solution" / "triage-prompt-v2.md") if (LAB / "solution" / "triage-prompt-v2.md").exists() else ""


def shape(reply: str) -> dict:
    lines = reply.splitlines()
    table = sum(1 for x in lines if re.match(r"^\s*\|.*\|\s*$", x) and not re.match(r"^\s*\|[\s:|-]+\|\s*$", x))
    bullets = sum(1 for x in lines if re.match(r"^\s*[-*\u2022]\s+\S", x))
    numbered = sum(1 for x in lines if re.match(r"^\s*\d+[.)]\s+\S", x))
    kind = "table" if table else "bullets" if bullets >= 3 else "numbered" if numbered >= 3 else "paragraphs"
    return {"kind": kind, "table_rows": table, "bullets": bullets, "numbered": numbered,
            "signed_team": "plant doctor team" in reply.lower()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("probe", choices=["format", "triage"])
    parser.add_argument("--who", choices=["colleague", "priya", "scoped"], default="priya")
    parser.add_argument("--version", choices=["v1", "v2"], default="v1")
    parser.add_argument("--only", default="")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=6000)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "lab06.jsonl")
    args = parser.parse_args(argv)

    calls: list[tuple[str, dict]] = []
    if args.probe == "format":
        _, knowledge = project("repaired")
        for case, text in requests(args.only).items():
            calls.append((case, {"system": system_for(args.who),
                                 "messages": [{"role": "user", "content": knowledge + [{"type": "text", "text": text}]}]}))
    else:
        prompt = TRIAGE_V1 if args.version == "v1" else TRIAGE_V2
        if not prompt:
            print("solution/triage-prompt-v2.md is missing", file=sys.stderr)
            return 1
        tickets = doc("tickets.md", text_of(MAT / "tickets.md"))
        calls.append(("triage", {"messages": [{"role": "user", "content": [tickets, {"type": "text", "text": prompt}]}]}))

    client = anthropic.Anthropic()
    params: dict = {"model": args.model, "max_tokens": args.max_tokens}
    if args.effort:
        params["output_config"] = {"effort": args.effort}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    total = 0.0
    with args.out.open("a", encoding="utf-8") as out:
        for run in range(1, args.runs + 1):
            for case, request in calls:
                response = client.messages.create(**params, **request)
                spent = cost(args.model, response.usage)
                total += spent
                reply = "".join(b.text for b in response.content if b.type == "text")
                found = shape(reply)
                out.write(json.dumps({
                    "probe": args.probe, "who": args.who if args.probe == "format" else None,
                    "version": args.version if args.probe == "triage" else None, "model": args.model,
                    "effort": args.effort, "case": case, "run": run, "stop_reason": response.stop_reason,
                    "input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens,
                    "cost_usd": round(spent, 6), "words": len(reply.split()), "shape": found, "reply": reply},
                    ensure_ascii=False) + "\n")
                print(f"{args.probe} {case} run {run}: {response.stop_reason}, {response.usage.input_tokens} in / "
                      f"{response.usage.output_tokens} out, ${spent:.4f}  {json.dumps(found)}")
    print(f"total ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
