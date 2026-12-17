"""Live checks of lab 3 on the Claude API (lab writers only; learners never run it).

    uv run python tools/check_lab03.py <probe> [--version V] [--only R2,R3] --runs 2 --out out/lab03.jsonl

A claude.ai project cannot be driven through the API. These probes rebuild what a project chat
receives, as far as it can be rebuilt: the project instructions as the system prompt, and the
knowledge files as titled documents ahead of the request. How claude.ai itself places them is
not documented; the probes measure the prompt, not the product.

Probes (files from labs/lab-03-project-setup/ and the shared materials/):
- count     token counts of each project version (free)
- project   the usual requests R1-R5 in a project --version:
              asfound   Priya's instructions + the whole handbook; knowledge: 4 guides, RP-2025, RP-2026
              repaired  instructions v2; knowledge: 4 guides, RP-2026, the handbook with the 3 edits
              both      instructions v2; knowledge as repaired plus RP-2025 (the old file left in)
              stalehb   instructions v2; knowledge: 4 guides, RP-2026, the handbook unedited
- hard      H1 in the repaired project, with --effort low|high
- select    which skill Claude loads, with Odile's description --skill asfound|v2, for six requests
            (a stand-in for claude.ai's skill selection: a load_skill tool and a list of skills)
- applied   R1 and R3 in the repaired project after the as-found skill was loaded (--skill asfound);
            with --only S4-staff,S5-supplier, those requests in a plain chat after the same load
- voice     a newsletter request with the v2 skill loaded (--skill v2) or none (--skill none)

One JSON line per call. No temperature, no prefill (both rejected on the 5.5 models).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "labs" / "lab-03-project-setup"
MAT = LAB / "materials"
SOL = LAB / "solution"
SHARED = ROOT / "materials"
PRICES = {"claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
GUIDES = ["roses-black-spot.md", "tomato-blight.md", "slugs-and-snails.md", "houseplant-watering.md"]
FENCE = re.compile(r"```text\n(.*?)\n```", re.S)

SKILL_LIST = {  # other skills a claude.ai account lists next to Odile's (descriptions shortened)
    "docx": "Create and edit Word documents (.docx).",
    "pptx": "Create and edit PowerPoint presentations (.pptx).",
    "xlsx": "Create and edit Excel spreadsheets (.xlsx).",
}
SELECT_REQUESTS = {
    "S1-newsletter": (False, "Write the May newsletter item about planting out tomatoes, about 100 words."),
    "S2-social": (False, "Write a short Instagram post for the herb sale at our Hollin centre this weekend: "
                         "all herbs £3.49."),
    "S3-helpdesk": (True, None),  # R1 inside the repaired project
    "S4-staff": (False, "Write a note to the Easter weekend staff at Ashby: shifts start at 07:30, park at "
                        "the back, and the café opens at 09:00."),
    "S5-supplier": (False, "Write an e-mail to Verdance Growers: our compost delivery for Dunhill is a week "
                           "late and we need it by Friday."),
    "S6-web": (False, "Rewrite the roses category page of our website so that it sounds like Bramblewick."),
}
VOICE_REQUEST = ("Write the May newsletter item about planting out tomatoes: wait until the nights stay above "
                 "10 °C, harden them off for a week first. Our Wexcombe nursery has tomato plants at £2.99.")


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def block(path: Path) -> str:
    return FENCE.search(text_of(path)).group(1)


def handbook_2027() -> str:
    """The handbook with the three edits of solution/knowledge-list.md applied."""
    hb = text_of(MAT / "plant-doctor-handbook.md")
    hb = hb.replace("Version 6, May 2025", "Version 7, April 2027")
    hb = hb.replace("- **Keep every reply short: under 100 words.** Customers read our replies on their phones.\n", "")
    hb = re.sub(r"- \*\*Give a full answer of 200 to 300 words:.*?second e-mail\.\n",
                "- Cover the cause, the treatment and how to prevent it next year, when the guide gives them.\n",
                hb, flags=re.S)
    edits = FENCE.findall(text_of(SOL / "knowledge-list.md"))[1]
    hb = re.sub(r"## 6\. Signing replies.*?(?=## 8\.)", edits + "\n\n", hb, flags=re.S)
    assert "14 days" not in hb and "200 to 300" not in hb and "under 100" not in hb, "handbook edit failed"
    return hb


def doc(title: str, data: str) -> dict:
    return {"type": "document", "title": title,
            "source": {"type": "text", "media_type": "text/plain", "data": data}}


def project(version: str) -> tuple[str, list]:
    guides = [doc(g, text_of(SHARED / "care-guides" / g)) for g in GUIDES]
    rp25 = doc("returns-policy-2025.md", text_of(MAT / "returns-policy-2025.md"))
    rp26 = doc("returns-policy-2026.md", text_of(SHARED / "returns-policy-2026.md"))
    if version == "asfound":
        system = block(MAT / "project-as-found" / "instructions.md") + "\n\n" + text_of(MAT / "plant-doctor-handbook.md")
        return system, guides + [rp25, rp26]
    system = block(SOL / "instructions-v2.md")
    hb = doc("plant-doctor-handbook-2027.md", handbook_2027())
    old_hb = doc("plant-doctor-handbook.md", text_of(MAT / "plant-doctor-handbook.md"))
    knowledge = {"repaired": guides + [rp26, hb], "both": guides + [rp25, rp26, hb],
                 "stalehb": guides + [rp26, old_hb]}[version]
    return system, knowledge


def requests(only: str) -> dict[str, str]:
    raw = text_of(MAT / "usual-requests.md")
    found = {}
    for match in re.finditer(r"^## (\S+) — from ([^\n(]+?)(?: \(.*\))?\n(.*?)(?=\n---|\n## |\Z)", raw, re.S | re.M):
        body = "\n".join(re.sub(r"^> ?", "", line) for line in match.group(3).strip().splitlines())
        found[match.group(1)] = body.strip()
    wanted = [x for x in only.split(",") if x] or [k for k in found if k.startswith("R")]
    return {k: found[k] for k in wanted}


def skill_text(which: str) -> str:
    return block(MAT / "skill-as-found.md") if which == "asfound" else text_of(SOL / "SKILL.md")


def skill_description(which: str) -> str:
    return re.search(r"^description: (.*)$", skill_text(which), re.M).group(1)


LOAD_TOOL = {"name": "load_skill", "description": "Load a skill's full instructions before doing a task it covers.",
             "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}


def skills_system(which: str) -> str:
    lines = [f"- {name}: {desc}" for name, desc in SKILL_LIST.items()]
    lines.append(f"- bramblewick-voice: {skill_description(which)}")
    return ("Skills available in this account. When a request matches a skill's description, call load_skill "
            "with its name before you answer; otherwise answer directly.\n" + "\n".join(lines))


def user_turn(knowledge: list, text: str) -> dict:
    return {"role": "user", "content": knowledge + [{"type": "text", "text": text}]}


def loaded_history(knowledge: list, text: str, which: str) -> list:
    """The request, Claude's load_skill call and the skill's text: the state after a skill is loaded."""
    return [user_turn(knowledge, text),
            {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_lab03", "name": "load_skill",
                                               "input": {"name": "bramblewick-voice"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_lab03",
                                          "content": skill_text(which)}]}]


def reply_text(response) -> str:
    parts = []
    for b in response.content:
        if b.type == "text":
            parts.append(b.text)
        elif b.type == "tool_use":
            parts.append(f"[tool_use {b.name} {json.dumps(b.input)}]")
    return "".join(parts)


def cost(model: str, usage) -> float:
    price_in, price_out = PRICES[model]
    return (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("probe", choices=["count", "project", "hard", "select", "applied", "voice"])
    parser.add_argument("--version", choices=["asfound", "repaired", "both", "stalehb"], default="repaired")
    parser.add_argument("--skill", choices=["asfound", "v2", "none"], default="asfound")
    parser.add_argument("--only", default="")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=8000)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "lab03.jsonl")
    args = parser.parse_args(argv)
    client = anthropic.Anthropic()

    if args.probe == "count":
        for version in ["asfound", "repaired", "both", "stalehb"]:
            system, knowledge = project(version)
            n = client.messages.count_tokens(model=args.model, system=system,
                                             messages=[user_turn(knowledge, "Hello")])
            print(f"{version}: instructions {len(system.split())} words; {n.input_tokens} input tokens")
        return 0

    calls: list[tuple[str, dict]] = []  # (case id, request parameters)
    if args.probe == "applied" and args.only.startswith("S"):  # a request outside the project
        for case in args.only.split(","):
            calls.append((case, {"tools": [LOAD_TOOL],
                                 "messages": loaded_history([], SELECT_REQUESTS[case][1], args.skill)}))
    elif args.probe in ("project", "hard", "applied"):
        version = args.version if args.probe == "project" else "repaired"
        system, knowledge = project(version)
        only = args.only or ("H1" if args.probe == "hard" else "R1,R3" if args.probe == "applied" else "")
        for case, text in requests(only).items():
            if args.probe == "applied":
                calls.append((case, {"system": system, "tools": [LOAD_TOOL],
                                     "messages": loaded_history(knowledge, text, args.skill)}))
            else:
                calls.append((case, {"system": system, "messages": [user_turn(knowledge, text)]}))
    elif args.probe == "select":
        r1 = requests("R1")["R1"]
        system, knowledge = project("repaired")
        for case, (in_project, text) in SELECT_REQUESTS.items():
            if in_project:
                calls.append((case, {"system": skills_system(args.skill) + "\n\nProject instructions:\n" + system,
                                     "tools": [LOAD_TOOL], "messages": [user_turn(knowledge, r1)]}))
            else:
                calls.append((case, {"system": skills_system(args.skill), "tools": [LOAD_TOOL],
                                     "messages": [{"role": "user", "content": text}]}))
    else:  # voice
        if args.skill == "none":
            calls.append(("V1", {"messages": [{"role": "user", "content": VOICE_REQUEST}]}))
        else:
            calls.append(("V1", {"tools": [LOAD_TOOL], "messages": loaded_history([], VOICE_REQUEST, args.skill)}))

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
                reply = reply_text(response)
                out.write(json.dumps({
                    "probe": args.probe, "version": args.version if args.probe == "project" else None,
                    "skill": args.skill if args.probe in ("select", "applied", "voice") else None,
                    "model": args.model, "effort": args.effort, "case": case, "run": run,
                    "stop_reason": response.stop_reason, "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens, "cost_usd": round(spent, 6),
                    "words": len(re.sub(r"\[tool_use.*?\]", "", reply).split()), "reply": reply},
                    ensure_ascii=False) + "\n")
                print(f"{args.probe} {case} run {run}: {response.stop_reason}, {response.usage.input_tokens} in / "
                      f"{response.usage.output_tokens} out, ${spent:.4f}")
    print(f"total ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
