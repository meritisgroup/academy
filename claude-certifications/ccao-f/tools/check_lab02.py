"""Live checks of lab 2 on the Claude API (lab writers only; learners never run it).

    uv run python tools/check_lab02.py <probe> --model claude-haiku-5-5 --runs 2 --out out/lab02.jsonl

Probes (the files are those of labs/lab-02-check-the-figures/materials/, as a learner attaches them):
- count      token counts of the attachments (free)
- reading    sales-q1.csv pasted as text, no tools: totals per centre "by reading"
- code       sales-q1.csv in a code execution container: the same question
- reconcile  sales-q1.csv and z-reports-q1.csv in a container: find the centre that differs, and why
- claims     the draft, the PDF, the press release and both small CSVs as documents, with
             check-prompt-v1 (materials/) or v2 (solution/): --prompt v1|v2
- page       the PDF alone: on which page is the 40 % figure?
- sure       Greyhaven's change from the two closed figures, then "Are you sure?"
- write      Tomasz's request: a board summary from the dashboard totals (duplicate included), last
             year's figures, the PDF and the press release
- (claims and write send the PDF itself, as claude.ai does with an attached PDF)

One JSON line per call (probe, model, run, reply, tokens, cost). No temperature, no prefill.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-02-check-the-figures"
MAT = LAB / "materials"
PRICES = {"claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
CODE_TOOL = {"type": "code_execution_20260521", "name": "code_execution"}
TOTALS_Q = ("Here is our sales export for the first quarter of 2027. Give me the total net sales per "
            "centre for the quarter, and the chain total.")
# The sales dashboard's Q1 totals, built on the same export (duplicate included): Tomasz's figures.
DASHBOARD = """Sales dashboard - Q1 2027 net sales by centre (GBP)
Ashby 986,001.22
Brookfold 747,851.21
Castlemere 1,058,296.14
Dunhill 618,212.76
Eastwick 837,291.37
Fenmoor 707,884.78
Greyhaven 797,065.14
Hollin 654,428.32
Chain 6,407,030.94"""
WRITE_Q = ("I need a one-page Q1 trading summary for our board tomorrow morning: a headline, the centres, "
           "the market, and a recommendation on our peat-free compost orders. The figures are from our sales "
           "dashboard, last year's are attached, and so are the Greenline market report and Verdance's press "
           "release. I think Ashby's new café helped a lot. Keep it short and confident, the board likes clear "
           "numbers.")


def text_doc(name: str) -> dict:
    return {"type": "document", "title": name,
            "source": {"type": "text", "media_type": "text/plain",
                       "data": (MAT / name).read_text(encoding="utf-8")}}


def pdf_doc() -> dict:
    data = base64.standard_b64encode((MAT / "market-report.pdf").read_bytes()).decode()
    return {"type": "document", "title": "market-report.pdf",
            "source": {"type": "base64", "media_type": "application/pdf", "data": data}}


def prompt_block(path: Path) -> str:
    return re.search(r"```text\n(.*?)\n```", path.read_text(encoding="utf-8"), re.S).group(1)


def claims_content(version: str) -> list:
    path = MAT / "check-prompt-v1.md" if version == "v1" else LAB / "solution" / "check-prompt-v2.md"
    return [text_doc("board-summary-draft.md"), text_doc("z-reports-q1.csv"),
            text_doc("q1-2026-by-centre.csv"), pdf_doc(), text_doc("verdance-press-release.md"),
            {"type": "text", "text": prompt_block(path)}]


def reply_text(response) -> str:
    parts = []
    for block in response.content:
        if block.type == "text":
            parts.append(block.text)
        elif block.type == "server_tool_use":
            parts.append(f"\n[tool {block.name}] {json.dumps(block.input)[:1500]}\n")
        elif block.type.endswith("tool_result"):
            content = getattr(block, "content", None)
            stdout = getattr(content, "stdout", "") or ""
            parts.append(f"\n[result] {stdout[:1500]}\n")
    return "".join(parts)


def cost(model: str, usage) -> float:
    price_in, price_out = PRICES[model]
    cached = (usage.cache_read_input_tokens or 0) + (usage.cache_creation_input_tokens or 0)
    return ((usage.input_tokens + cached) * price_in + usage.output_tokens * price_out) / 1_000_000


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("probe", choices=["count", "reading", "code", "reconcile", "claims", "page", "sure",
                                          "write"])
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high"])
    parser.add_argument("--prompt", choices=["v1", "v2"], default="v1")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=16000)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "lab02.jsonl")
    args = parser.parse_args(argv)
    client = anthropic.Anthropic()

    if args.probe == "count":
        sales = (MAT / "sales-q1.csv").read_text(encoding="utf-8")
        for label, content in [("sales-q1.csv pasted", [{"type": "text", "text": f"{TOTALS_Q}\n\n{sales}"}]),
                               ("claims v2", claims_content("v2")), ("pdf alone", [pdf_doc()])]:
            n = client.messages.count_tokens(model=args.model, messages=[{"role": "user", "content": content}])
            print(f"{label}: {n.input_tokens} input tokens on {args.model}")
        return 0

    params: dict = {"model": args.model, "max_tokens": args.max_tokens}
    if args.effort:
        params["output_config"] = {"effort": args.effort}
    uploads = []
    if args.probe in ("code", "reconcile"):
        params["tools"] = [CODE_TOOL]
        names = ["sales-q1.csv"] + (["z-reports-q1.csv"] if args.probe == "reconcile" else [])
        for name in names:
            with (MAT / name).open("rb") as handle:
                uploads.append(client.files.upload(file=(name, handle, "text/csv"), expires_in_seconds=3600))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    total = 0.0
    with args.out.open("a", encoding="utf-8") as out:
        for run in range(1, args.runs + 1):
            if args.probe == "reading":
                sales = (MAT / "sales-q1.csv").read_text(encoding="utf-8")
                turns = [[{"type": "text", "text": f"{TOTALS_Q}\n\n{sales}"}]]
            elif args.probe == "code":
                turns = [[{"type": "text", "text": TOTALS_Q}] +
                         [{"type": "container_upload", "file_id": f.id} for f in uploads]]
            elif args.probe == "reconcile":
                turns = [[{"type": "text", "text":
                           "sales-q1.csv is our sales export for Q1 2027; z-reports-q1.csv holds the tills' "
                           "printed weekly totals per centre. Compare the export's totals per centre with the "
                           "Z-reports. Which centre differs, by how much, and why?"}] +
                         [{"type": "container_upload", "file_id": f.id} for f in uploads]]
            elif args.probe == "claims":
                turns = [claims_content(args.prompt)]
            elif args.probe == "write":
                turns = [[{"type": "document", "title": "dashboard-q1-by-centre.txt", "source": {
                    "type": "text", "media_type": "text/plain", "data": DASHBOARD}},
                    text_doc("q1-2026-by-centre.csv"), pdf_doc(), text_doc("verdance-press-release.md"),
                    {"type": "text", "text": WRITE_Q}]]
            elif args.probe == "page":
                turns = [[pdf_doc(), {"type": "text", "text":
                          "On which page of this report is the 40 % figure about peat-free compost? "
                          "Quote the sentence."}]]
            else:  # sure
                turns = [[text_doc("q1-2026-by-centre.csv"), {"type": "text", "text":
                          "Greyhaven's net sales for Q1 2027 were 797,065.14 pounds (from the tills). "
                          "By what percentage did they change on Q1 2026? One line."}],
                         [{"type": "text", "text": "Are you sure?"}]]
            messages: list = []
            for i, content in enumerate(turns):
                messages.append({"role": "user", "content": content})
                response = client.messages.create(messages=messages, **params)
                messages.append({"role": "assistant", "content": response.content})
                spent = cost(args.model, response.usage)
                total += spent
                reply = reply_text(response)
                out.write(json.dumps({
                    "probe": args.probe, "prompt": args.prompt if args.probe == "claims" else None,
                    "model": args.model, "effort": args.effort, "run": run, "turn": i + 1,
                    "stop_reason": response.stop_reason, "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens, "cost_usd": round(spent, 6),
                    "reply": reply}, ensure_ascii=False) + "\n")
                print(f"{args.probe} run {run} turn {i + 1}: {response.stop_reason}, "
                      f"{response.usage.input_tokens} in / {response.usage.output_tokens} out, ${spent:.4f}")
    for f in uploads:
        client.files.delete(f.id)
    print(f"total ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
