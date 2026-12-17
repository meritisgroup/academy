"""A fake `claude` executable for the offline tests of lab 6: it answers like `claude -p --output-format json`.

The tests put it first on PATH, as `claude` (`claude.cmd` on Windows). It reads stdin (the prompt and the diff),
appends {argv, stdin, cwd} to the JSON-lines file FAKE_CLAUDE_LOG, then prints what FAKE_CLAUDE_PLAN (a JSON file)
says:

    plan key    default                  effect
    result      {}                       fields merged over a success result whose structured_output approves
    drop        []                       fields removed from the result (e.g. "structured_output")
    stdout      null                     printed instead of any JSON result (a crash, an auth error)
    sleep       0                        seconds before answering (a run that never ends)

Like Claude Code 2.1.351, it exits 1 when the result says is_error, with the JSON still on stdout.
"""

import json
import os
import sys
import time
import uuid
from pathlib import Path


def option(argv: list[str], name: str, default: str = "") -> str:
    return argv[argv.index(name) + 1] if name in argv else default


def main() -> int:
    argv = sys.argv[1:]
    sys.stdin.reconfigure(encoding="utf-8")
    stdin = sys.stdin.read()
    plan = json.loads(Path(os.environ["FAKE_CLAUDE_PLAN"]).read_text(encoding="utf-8"))
    with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": argv, "stdin": stdin, "cwd": os.getcwd()}) + "\n")
    time.sleep(plan.get("sleep", 0))
    if plan.get("stdout") is not None:
        print(plan["stdout"])
        return 1
    result = {
        "type": "result", "subtype": "success", "is_error": False, "duration_ms": 9100, "duration_api_ms": 8200,
        "num_turns": 3, "result": "The change looks right.", "stop_reason": "end_turn", "session_id": str(uuid.uuid4()),
        "total_cost_usd": 0.0061,
        "usage": {"input_tokens": 14, "cache_creation_input_tokens": 3900, "cache_read_input_tokens": 21800,
                  "output_tokens": 420},
        "modelUsage": {option(argv, "--model", "claude-haiku-5-5"): {"costUSD": 0.0061}},
        "permission_denials": [], "terminal_reason": "completed", "uuid": str(uuid.uuid4()),
        "structured_output": {"verdict": "approve", "summary": "Adds a test; nothing else changes.", "findings": []},
    }
    result.update(plan.get("result", {}))
    for key in plan.get("drop", []):
        result.pop(key, None)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result))
    return 1 if result.get("is_error") else 0


if __name__ == "__main__":
    sys.exit(main())
