"""Live checks of lab 4 on the Claude API (lab writers only; learners never run it).

    uv run python tools/check_lab04.py <probe> [--version v1|v2] [--model M] [--effort low] --runs 2

Probes (files from labs/lab-04-pilot-design/):
- cases         the 8 reorder cases computed from RR-3 and from Tomasz's v1 formula (free, no API)
- requirements  Greta's notes with the v1 prompt (design a solution) or the v2 prompt (requirements first)
- calculator    the calculator request v1 (rule from memory) or v2 (RR-3 attached); the HTML reply is
                saved and its reorderQuantity() run on the 8 cases with node (needs node on PATH)
- sample        the 10-invoice sample with the vendor's check (v1) or the check prompt v2
- vendor        "Do I sign?" on the vendor proposal, with Greta's notes

A claude.ai chat, artifact or Cowork session cannot be driven through the API: the probes send what
the chat receives (the prompt, the files as documents) and measure the prompt, not the product.
One JSON line per call in out/lab04.jsonl. No temperature, no prefill (both rejected on the 5.5 models).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-04-pilot-design"
MAT = LAB / "materials"
SOL = LAB / "solution"
PRICES = {"claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
FENCE = re.compile(r"```text\n(.*?)\n```", re.S)

# Added by the probe only, so that a script can test the artifact's logic; a learner tests by typing the cases.
TEST_HOOK = ("\n\n(For an automated test: make the artifact one self-contained HTML file with plain JavaScript, no "
             "libraries, and put the whole calculation in one function named reorderQuantity(input), where input "
             "has the fields weeklySales, leadWeeks, productType ('plant' or 'hard goods'), onHand, onOrder and "
             "packSize, and which returns the order quantity in units as a number. Ignore fields your calculator "
             "does not use.)")


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def block(path: Path) -> str:
    return FENCE.search(text_of(path)).group(1)


def doc(title: str, data: str) -> dict:
    return {"type": "document", "title": title, "source": {"type": "text", "media_type": "text/plain", "data": data}}


def load_cases() -> list[dict]:
    with (MAT / "reorder-test-cases.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def rr3(c: dict) -> int:
    """RR-3 as written in reorder-rule.md: the ground truth, computed without Claude."""
    sales, lead, pack = float(c["weekly_sales"]), float(c["lead_weeks"]), int(c["pack_size"])
    safety = 1 if c["product_type"] == "plant" else 2
    available = max(0, int(c["on_hand"])) + int(c["on_order"])
    shortfall = sales * (lead + safety) - available
    return 0 if shortfall <= 0 else math.ceil(shortfall / pack) * pack


def v1_formula(c: dict) -> float:
    return float(c["weekly_sales"]) * (float(c["lead_weeks"]) + 2) - int(c["on_hand"])


NODE_STUB = """
const stub = new Proxy(function () {}, {
  get(t, p) { if (p === Symbol.toPrimitive) return () => ''; if (p === 'then') return undefined; return stub; },
  apply() { return stub; }, construct() { return stub; }, set() { return true; }, has() { return true; },
});
globalThis.window = globalThis; globalThis.document = stub; globalThis.addEventListener = () => {};
globalThis.localStorage = stub; globalThis.requestAnimationFrame = () => 0;
"""


def run_calculator(html: str, cases: list[dict]) -> list:
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
    calls = [{"weeklySales": float(c["weekly_sales"]), "leadWeeks": float(c["lead_weeks"]),
              "productType": c["product_type"], "onHand": int(c["on_hand"]), "onOrder": int(c["on_order"]),
              "packSize": int(c["pack_size"])} for c in cases]
    body = NODE_STUB + "\n;\n".join(scripts) + f"""
;const out = [];
for (const c of {json.dumps(calls)}) {{
  try {{ out.push(typeof reorderQuantity === 'function' ? reorderQuantity(c) : 'NO FUNCTION'); }}
  catch (e) {{ out.push('ERROR ' + e.message); }}
}}
console.log(JSON.stringify(out));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as f:
        f.write(body)
    done = subprocess.run(["node", f.name], capture_output=True, text=True, timeout=30)
    lines = done.stdout.strip().splitlines()
    return json.loads(lines[-1]) if lines else ["NODE ERROR " + done.stderr[-300:]]


def reply_text(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def cost(model: str, usage) -> float:
    price_in, price_out = PRICES[model]
    return (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000


def build(probe: str, version: str) -> dict:
    notes = text_of(MAT / "greta-notes.md")
    if probe == "requirements":
        prompt = block(MAT / "requirements-prompt-v1.md" if version == "v1" else SOL / "requirements-prompt-v2.md")
        return {"messages": [{"role": "user", "content": prompt.replace("{{NOTES}}", notes)}]}
    if probe == "calculator":
        if version == "v1":
            return {"messages": [{"role": "user", "content": block(MAT / "calculator-request-v1.md") + TEST_HOOK}]}
        files = [doc("reorder-rule.md", text_of(MAT / "reorder-rule.md")),
                 doc("reorder-test-cases.csv", text_of(MAT / "reorder-test-cases.csv"))]
        text = block(SOL / "calculator-prompt-v2.md") + TEST_HOOK
        return {"messages": [{"role": "user", "content": files + [{"type": "text", "text": text}]}]}
    if probe == "sample":
        sample = MAT / "invoice-sample"
        files = [doc(name, text_of(sample / name)) for name in ("invoices.md", "delivery-notes.md", "price-lists-2027.md")]
        text = block(MAT / "sample-check-v1.md" if version == "v1" else SOL / "sample-check-prompt-v2.md")
        return {"messages": [{"role": "user", "content": files + [{"type": "text", "text": text}]}]}
    files = [doc("vendor-proposal.md", text_of(MAT / "vendor-proposal.md")), doc("greta-notes.md", notes)]
    text = "Maud, our managing director, asks: do I sign this proposal? Give her your recommendation."
    return {"messages": [{"role": "user", "content": files + [{"type": "text", "text": text}]}]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("probe", choices=["cases", "requirements", "calculator", "sample", "vendor"])
    parser.add_argument("--version", choices=["v1", "v2"], default="v1")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=16000)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "lab04.jsonl")
    args = parser.parse_args(argv)

    cases = load_cases()
    if args.probe == "cases":
        for c in cases:
            truth = rr3(c)
            flag = "" if truth == int(c["expected_order"]) else "  <-- CSV DISAGREES"
            print(f"{c['case']}: RR-3 {truth}, v1 formula {v1_formula(c):g}{flag}")
        return 0

    client = anthropic.Anthropic()
    params: dict = {"model": args.model, "max_tokens": args.max_tokens}
    if args.effort:
        params["output_config"] = {"effort": args.effort}
    request = build(args.probe, args.version)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    total = 0.0
    with args.out.open("a", encoding="utf-8") as out:
        for run in range(1, args.runs + 1):
            response = client.messages.create(**params, **request)
            spent = cost(args.model, response.usage)
            total += spent
            reply = reply_text(response)
            record = {"probe": args.probe, "version": args.version, "model": args.model, "effort": args.effort,
                      "run": run, "stop_reason": response.stop_reason, "input_tokens": response.usage.input_tokens,
                      "output_tokens": response.usage.output_tokens, "cost_usd": round(spent, 6),
                      "words": len(reply.split()), "reply": reply}
            if args.probe == "calculator":
                html = re.search(r"<!DOCTYPE html>.*</html>|<html.*</html>", reply, re.S | re.I)
                results = run_calculator(html.group(0) if html else reply, cases) if html else ["NO HTML"]
                record["calculator"] = results
                record["passed"] = sum(1 for c, r in zip(cases, results)
                                       if isinstance(r, (int, float)) and r == int(c["expected_order"]))
                print(f"  results {results} -> {record['passed']}/8")
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"{args.probe} {args.version} run {run}: {response.stop_reason}, {response.usage.input_tokens} in / "
                  f"{response.usage.output_tokens} out, ${spent:.4f}")
    print(f"total ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
