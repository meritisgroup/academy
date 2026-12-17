"""Stop hook of the kestrel code base: Claude does not end its turn while the checks are red. Standard library only.

Claude Code runs it when Claude is about to end a turn (`.claude/settings.json`), with JSON on stdin:
{"hook_event_name": "Stop", "stop_hook_active": false, "last_assistant_message": ..., "cwd": ...}.
To keep Claude working, the hook prints a decision on stdout and exits 0: {"decision": "block", "reason": "..."}, the
form the docs recommend. Exit 2 also keeps Claude working, but "when stdout is blank and stderr contains `No such
file` or `can't open`, Claude Code assumes a missing script" and reads exit 2 as NON-blocking: a red pytest run
whose output holds "No such file or directory" would end the turn red. So this hook never relies on exit 2.
`onFailure` has no effect on a Stop hook, so the hook fails closed by itself: a check that cannot run, or runs out
of time, is red, and a crash of the hook is reported as a block too.

    the checks are            stop_hook_active   stdout                        exit   what happens
    ------------------------  -----------------  ----------------------------  -----  --------------------------
    green                     any                (nothing)                     0      the turn ends
    red                       false (or unread)  {"decision": "block", ...}    0      Claude gets the failures and
                                                                                      keeps working
    red                       true               {"systemMessage": "..."}      0      the turn ends, and the user
                                                                                      sees a warning: Claude
                                                                                      already had one go at fixing
                                                                                      it, a person decides

`stop_hook_active` is true when Claude is already continuing because of a stop hook. Blocking again on a condition
Claude cannot fix would loop until Claude Code's own cap: after 8 continuations in a row it lets the turn end
(the count starts again whenever Claude calls a tool; `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` raises it). One retry is the
budget here. A payload the hook cannot read is treated as a first stop: the checks still decide.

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
    """(exit code, stdout, stderr) for one Stop payload: always exit 0, the decision is in stdout."""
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
    return 0, json.dumps({"decision": "block", "reason": f"Kestrel's checks are red. Fix them before you end the "
                                                         f"turn:\n{report}"}), ""


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    try:
        code, out, err = decide(sys.stdin.buffer.read(), project_dir())
    except BaseException as error:  # a Stop hook that crashes exits 1, and the turn ends red: report it instead
        reason = f"Kestrel's stop check failed ({error.__class__.__name__}); the checks did not run."
        code, out, err = 0, json.dumps({"decision": "block", "reason": reason}), ""
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(entry())
