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

CHECKS = []  # step 4: (name, argv) pairs: byte-compile kestrel/, then the offline tests
TIMEOUT_S = 120  # per check; the hook's own timeout in settings.json is longer
MAX_REPORT = 2000  # characters of failure output sent back to Claude


def run_checks(project_dir: str, checks=CHECKS, timeout_s: float = TIMEOUT_S) -> list[str]:
    """One line per red check, with the end of its output. [] when every check is green."""
    raise NotImplementedError('step 4: run each check, one line per failure')


def decide(raw: bytes, project_dir: str, checks=CHECKS) -> tuple[int, str, str]:
    """(exit code, stdout, stderr) for one Stop payload."""
    raise NotImplementedError('step 4: red -> (0, a {"decision": "block", "reason": ...} on stdout, ""); already retried -> (0, a systemMessage, "")')


def project_dir() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    raise NotImplementedError('step 4: read stdin, run decide, print, return the code; a crash is a block too')


if __name__ == "__main__":
    sys.exit(entry())
