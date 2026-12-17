"""Measure tool choice on the real API: which tool does the model call first?

    python -m kestrel.tool_choice              # before / after, on the 8 most ambiguous logged requests (live)
    python -m kestrel.tool_choice --grid       # the four combinations of catalogue and prompt (live)
    python -m kestrel.tool_choice --all ...    # all 40 logged requests instead of 8 (live)

    variant                        catalogue                   system prompt
    -----------------------------  --------------------------  ---------------------------------------------
    before                         Ravi's 14 tools             with Ravi's line "always ... search_repairs"
    after                          the intake role's 6 tools   without it
    old catalogue, clean prompt    Ravi's 14 tools             without it          (--grid: which change
    new catalogue, Ravi's line     the intake role's 6 tools   with the same line   made the difference?)

One request per case, tool_choice left on auto, on the cheap model. The caller is already verified, so the first
tool call is the model's choice for the message. No tool runs: only the choice is read.
"""

import sys

import anthropic

from . import data
from .catalogue import OLD_CATALOGUE, tools_for
from .config import Config, cost_usd

PROMPT = """You are the intake agent of Kestrel Repairs, the repairs assistant of Kestrel Housing.
The caller has already been verified as tenant {tenant_id}. Call the one tool that handles the caller's message next."""
RAVIS_LINE = "\nFor any question about repairs, always look them up first with {tool}."


def variants(grid: bool = False) -> dict[str, tuple[list[dict], str, str]]:
    """name -> (tools, system prompt, key of the expected tool in a case)."""
    new = tools_for("intake")
    chosen = {
        "before": (OLD_CATALOGUE, PROMPT + RAVIS_LINE.format(tool="search_repairs"), "old_expected"),
        "after": (new, PROMPT, "expected"),
    }
    if grid:
        chosen["old catalogue, clean prompt"] = (OLD_CATALOGUE, PROMPT, "old_expected")
        chosen["new catalogue, Ravi's line"] = (new, PROMPT + RAVIS_LINE.format(tool="find_open_repairs_for_tenant"), "expected")
    return chosen


def pick_tool(client: anthropic.Anthropic, model: str, tools: list[dict], system: str, case: dict) -> tuple[str | None, float]:
    """(name of the first tool called, or None; cost in USD)."""
    response = client.messages.create(
        model=model, max_tokens=1024, tools=tools, system=system.format(tenant_id=case["tenant_id"]),
        output_config={"effort": "low"}, messages=[{"role": "user", "content": case["text"]}],
    )
    picked = next((block.name for block in response.content if block.type == "tool_use"), None)
    return picked, cost_usd(response.model, response.usage.input_tokens, response.usage.output_tokens)


def measure(client: anthropic.Anthropic, model: str, cases: list[dict], grid: bool = False) -> dict[str, dict]:
    results = {}
    for name, (tools, system, key) in variants(grid).items():
        picks, cost = [], 0.0
        for case in cases:
            picked, spent = pick_tool(client, model, tools, system, case)
            picks.append((case["id"], case[key], picked))
            cost += spent
        correct = sum(1 for _, expected, picked in picks if picked == expected)
        results[name] = {"correct": correct, "total": len(cases), "picks": picks, "cost_usd": cost}
    return results


def main(argv: list[str]) -> None:
    cases = data.tool_choice_cases() if "--all" in argv else [c for c in data.tool_choice_cases() if c["ambiguous"]]
    model = Config().cheap_model
    for name, result in measure(anthropic.Anthropic(), model, cases, grid="--grid" in argv).items():
        print(f"--- {name} on {model}: {result['correct']}/{result['total']} right, ${result['cost_usd']:.4f}")
        for case_id, expected, picked in result["picks"]:
            if picked != expected:
                print(f"    {case_id}  expected {expected:<30} picked {picked}")


if __name__ == "__main__":
    main(sys.argv[1:])
