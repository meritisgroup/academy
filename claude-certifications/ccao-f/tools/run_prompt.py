"""Run a lab prompt on fixed test cases through the Claude API (lab writers only).

The learners of CCAO-F never run code: they paste the prompts into claude.ai. This script lets
the lab writer check what a prompt really does on the live API before a README reports it.

    uv run python tools/run_prompt.py --prompt labs/lab-01-grounded-replies/materials/prompt-v1.md \
        --cases materials/customer-emails.md --model claude-haiku-5-5 --runs 3 --out out/v1-haiku.jsonl

- The prompt is the first ```text block of the --prompt file (the whole file if there is none),
  sent as ONE user message, as a learner pastes it into a chat. {{EMAIL}} (or --placeholder) is
  replaced by each case; a missing placeholder appends the case at the end.
- --system FILE sends the first ```text block of FILE as the system prompt (project instructions).
- Cases: each "## <ID> ..." section of --cases; the heading's text after the ID is kept as a
  first line, and the "> " quote markers of the body are removed.
- No temperature and no prefill: both are rejected on the 5.5 models. --effort is optional.
- One JSON line per call: model, case, run, effort, reply, stop_reason, tokens, cost in USD.

Needs ANTHROPIC_API_KEY. Prices are per million tokens (platform.claude.com pricing page).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import anthropic

PRICES = {  # USD per million tokens: input, output
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}

FENCE = re.compile(r"```text\n(.*?)\n```", re.DOTALL)
HEADING = re.compile(r"^## (\S+)(.*)$", re.MULTILINE)


def prompt_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    found = FENCE.search(raw)
    return found.group(1) if found else raw


def load_cases(path: Path) -> list[tuple[str, str]]:
    raw = path.read_text(encoding="utf-8")
    heads = list(HEADING.finditer(raw))
    cases = []
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(raw)
        body = raw[head.end():end].replace("\n---", "\n").strip()
        lines = [re.sub(r"^> ?", "", line) for line in body.splitlines()]
        intro = re.sub(r"^from ", "From: ", head.group(2).strip(" —-"))
        text = "\n".join(lines).strip()
        cases.append((head.group(1), f"{intro}\n\n{text}" if intro else text))
    return cases


def cost(model: str, usage) -> float:
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prompt", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--system", type=Path)
    parser.add_argument("--only", default="", help="comma-separated case ids")
    parser.add_argument("--placeholder", default="EMAIL")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--max-tokens", type=int, default=4000)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="print the first message, call nothing")
    args = parser.parse_args(argv)

    template = prompt_text(args.prompt)
    marker = "{{" + args.placeholder + "}}"
    cases = load_cases(args.cases)
    if args.only:
        wanted = set(args.only.split(","))
        cases = [case for case in cases if case[0] in wanted]
    if not cases:
        print("no case found", file=sys.stderr)
        return 1

    def message(case_text: str) -> str:
        return template.replace(marker, case_text) if marker in template else f"{template}\n\n{case_text}"

    if args.dry_run:
        print(message(cases[0][1]))
        return 0

    client = anthropic.Anthropic()
    params: dict = {"model": args.model, "max_tokens": args.max_tokens}
    if args.system:
        params["system"] = prompt_text(args.system)
    if args.effort:
        params["output_config"] = {"effort": args.effort}

    args.out.parent.mkdir(parents=True, exist_ok=True)
    total = 0.0
    with args.out.open("a", encoding="utf-8") as out:
        for run in range(1, args.runs + 1):
            for case_id, case_text in cases:
                response = client.messages.create(
                    messages=[{"role": "user", "content": message(case_text)}], **params
                )
                reply = "".join(block.text for block in response.content if block.type == "text")
                spent = cost(args.model, response.usage)
                total += spent
                out.write(json.dumps({
                    "prompt": args.prompt.name, "model": args.model, "effort": args.effort,
                    "case": case_id, "run": run, "stop_reason": response.stop_reason,
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "cost_usd": round(spent, 6), "reply": reply,
                }, ensure_ascii=False) + "\n")
                print(f"{case_id} run {run}: {response.stop_reason}, "
                      f"{response.usage.input_tokens} in / {response.usage.output_tokens} out, ${spent:.4f}")
    print(f"total ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
