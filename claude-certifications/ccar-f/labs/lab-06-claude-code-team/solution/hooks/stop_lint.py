"""Stop hook of the kestrel code base: Claude does not end its turn while the checks are red. Standard library only.

Claude Code runs it when Claude is about to end a turn (`.claude/settings.json`), with JSON on stdin:
{"hook_event_name": "Stop", "stop_hook_active": false, "last_assistant_message": ..., "cwd": ...}.
Exit 2 keeps Claude working, and stderr tells it why. Exit 0 lets the turn end. `onFailure` has no effect on a Stop
hook, so this file fails closed by itself: a check that cannot run, or runs out of time, is red.

    the checks are            stop_hook_active   exit   what happens
    ------------------------  -----------------  -----  -----------------------------------------------------------
    green                     any                0      the turn ends
    red                       false (or unread)  2      Claude gets the failures on stderr and keeps working
    red                       true               0      the turn ends, and the user sees a warning (systemMessage):
                                                        Claude already had one go at fixing it, a person decides

`stop_hook_active` is true when Claude is already continuing because of a stop hook. Blocking again on a condition
Claude cannot fix loops until Claude Code's own cap (8 continuations in a row) cuts it: one retry is the budget here.
A payload the hook cannot read is treated as a first stop: the checks still decide.

The checks, run from the project folder (the starter's, no new dependency):
    python -m compileall -q kestrel        every module compiles
    python -m pytest -q -x -m "not live" tests
                                           the offline tests; never the live ones, which start Claude Code
                                           again (whose Stop hook runs the tests again) and cost money
"""

import json
import os
import subprocess
import sys

CHECKS = [
    ("compileall", [sys.executable, "-m", "compileall", "-q", "kestrel"]),
    ("tests", [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-m", "not live", "tests"]),
]
TIMEOUT_S = 120  # per check; the hook's own timeout in settings.json is longer
MAX_REPORT = 2000  # characters of failure output sent back to Claude


def run_checks(project_dir: str, checks=CHECKS, timeout_s: float = TIMEOUT_S) -> list[str]:
    """One line per red check, with the end of its output. [] when every check is green."""
    failures = []
    for name, command in checks:
        try:
            done = subprocess.run(command, cwd=project_dir, capture_output=True, text=True, timeout=timeout_s,
                                  encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            failures.append(f"{name}: did not finish within {timeout_s:g} s")
            continue
        except OSError as error:  # the program cannot start
            failures.append(f"{name}: could not run ({error.__class__.__name__})")
            continue
        if done.returncode != 0:
            output = (done.stdout + done.stderr).strip() or "no output"
            failures.append(f"{name}: exit {done.returncode}\n{output[-MAX_REPORT:]}")
    return failures


def decide(raw: bytes, project_dir: str, checks=CHECKS) -> tuple[int, str, str]:
    """(exit code, stdout, stderr) for one Stop payload."""
    try:
        event = json.loads(raw.decode("utf-8"))
    except ValueError:
        event = None
    retrying = isinstance(event, dict) and event.get("stop_hook_active") is True
    failures = run_checks(project_dir, checks)
    if not failures:
        return 0, "", ""
    report = "\n".join(failures)[-MAX_REPORT:]
    if retrying:
        warning = f"Kestrel's checks are still red after one fix attempt; a person decides.\n{report}"
        return 0, json.dumps({"systemMessage": warning}), ""
    return 2, "", f"Kestrel's checks are red. Fix them before you end the turn:\n{report}"


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    try:
        code, out, err = decide(sys.stdin.buffer.read(), project_dir())
    except BaseException as error:  # a Stop hook that crashes exits 1, and the turn ends red: report it instead
        code, out, err = 2, "", f"Kestrel's stop check failed ({error.__class__.__name__}); the checks did not run."
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(entry())
