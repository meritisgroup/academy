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

CHECKS = []  # step 4: (name, argv) pairs: byte-compile kestrel/, then the offline tests
TIMEOUT_S = 120  # per check; the hook's own timeout in settings.json is longer
MAX_REPORT = 2000  # characters of failure output sent back to Claude


def run_checks(project_dir: str, checks=CHECKS, timeout_s: float = TIMEOUT_S) -> list[str]:
    """One line per red check, with the end of its output. [] when every check is green."""
    raise NotImplementedError('step 4: run each check, one line per failure')


def decide(raw: bytes, project_dir: str, checks=CHECKS) -> tuple[int, str, str]:
    """(exit code, stdout, stderr) for one Stop payload."""
    raise NotImplementedError('step 4: red -> 2 with the failure on stderr; already retried -> 0 with a systemMessage')


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    raise NotImplementedError('step 4: read stdin, run decide, print, return the code')


if __name__ == "__main__":
    sys.exit(entry())
