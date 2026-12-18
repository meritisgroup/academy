"""A fake `claude` executable for the offline tests: it does what its plan says and answers like `claude -p`.

The tests put it first on PATH, as `claude` (or `claude.cmd` on Windows). It reads the brief on stdin, finds the task
id in it ("Task FB-301:" or "Incident CI-0412:"), changes the files of its working directory as that task's plan says,
and prints one JSON result shaped like the one Claude Code 2.1.350 printed with `--output-format json` (fewer fields).
Like the real CLI, it exits 1 on an error result, with the JSON still on stdout.

FAKE_CLAUDE_PLAN names a JSON file {task id: behaviour}; FAKE_CLAUDE_LOG a JSON-lines file where every call appends
its arguments, working directory, brief, and start and end times.

    behaviour key   default     effect
    write           {}          {path: content}, written relative to the working directory
    replace         []          [[path, old, new], ...]: one str.replace each
    main_commit     null        {path: content}: a colleague commits this on main while the agent works
    subtype         "success"   or "error_max_turns", "error_max_budget_usd", ...: is_error follows
    turns, cost     3, 0.004    num_turns and total_cost_usd
    sleep           0.3         seconds of "work", so that agents run in parallel overlap
"""

import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path


def option(argv: list[str], name: str, default: str = "") -> str:
    return argv[argv.index(name) + 1] if name in argv else default


def commit_on_main(files: dict[str, str]) -> None:
    """A colleague's commit on main: the main checkout is the parent of the repository's common .git directory."""
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
    main = Path(common).resolve().parent
    for path, content in files.items():
        (main / path).parent.mkdir(parents=True, exist_ok=True)
        (main / path).write_text(content, encoding="utf-8")
    identity = ["-c", "user.name=A colleague", "-c", "user.email=dev@fernbrook.example"]
    subprocess.run(["git", "-C", str(main), "add", "--", *files], capture_output=True)
    subprocess.run(["git", "-C", str(main), *identity, "commit", "-m", "A colleague's change"], capture_output=True)


def append_to_log(record: dict) -> None:
    """One JSON line, with a lock file around the write: appends from agents that finish together can overwrite each
    other on Windows (the end-of-file seek and the write are two steps), and the test then reads a broken line."""
    path = Path(os.environ["FAKE_CLAUDE_LOG"])
    lock = path.with_name(path.name + ".lock")
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except FileExistsError:
            time.sleep(0.01)
    try:
        with open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps(record) + "\n")
    finally:
        os.remove(lock)


def main() -> int:
    started = time.time()
    argv = sys.argv[1:]
    brief = sys.stdin.read()
    found = re.search(r"(?:Task|Incident) ([A-Z]+-\d+)", brief)
    task_id = found.group(1) if found else "?"
    plans = json.loads(Path(os.environ["FAKE_CLAUDE_PLAN"]).read_text(encoding="utf-8"))
    plan = plans.get(task_id, {})

    time.sleep(plan.get("sleep", 0.3))
    for path, content in plan.get("write", {}).items():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(content, encoding="utf-8")
    for path, old, new in plan.get("replace", []):
        Path(path).write_text(Path(path).read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    if plan.get("main_commit"):
        commit_on_main(plan["main_commit"])

    subtype = plan.get("subtype", "success")
    turns, cost = plan.get("turns", 3), plan.get("cost", 0.004)
    model = option(argv, "--model", "claude-haiku-5-5")
    result = {
        "type": "result",
        "subtype": subtype,
        "is_error": subtype != "success",
        "duration_ms": int((time.time() - started) * 1000),
        "duration_api_ms": int((time.time() - started) * 800),
        "num_turns": turns,
        "stop_reason": "end_turn" if subtype == "success" else "tool_use",
        "session_id": str(uuid.uuid4()),
        "total_cost_usd": cost,
        "usage": {"input_tokens": 12, "cache_creation_input_tokens": 4138, "cache_read_input_tokens": 20594,
                  "output_tokens": 310},
        "modelUsage": {model: {"inputTokens": 12, "outputTokens": 310, "cacheReadInputTokens": 20594,
                               "cacheCreationInputTokens": 4138, "costUSD": cost}},
        "permission_denials": [],
        "terminal_reason": "completed" if subtype == "success" else subtype.removeprefix("error_"),
        "uuid": str(uuid.uuid4()),
    }
    if subtype == "success":
        result["result"] = plan.get("result", f"{task_id}: done.")
    else:
        result["errors"] = [f"Reached maximum number of turns ({option(argv, '--max-turns', '?')})"
                            if subtype == "error_max_turns" else subtype]

    append_to_log({"task": task_id, "argv": argv, "cwd": os.getcwd(), "brief": brief, "start": started,
                   "end": time.time()})
    print(json.dumps(result))
    return 1 if result["is_error"] else 0


if __name__ == "__main__":
    sys.exit(main())
