"""PreToolUse hook of the fleet (lab 8, step 3): stops a destructive shell command before it runs.

Claude Code runs it before every Bash call, the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., ...}, with CLAUDE_PROJECT_DIR in the environment. Exit 2 blocks the
call, and stderr goes back to Claude as the reason; exit 0 lets the permission rules decide. Standard library only:
it runs with whatever `python` is installed.

TODO: `check` returns the reason to block a force push, a push to main, or `rm -r` outside the working tree, however
the command is spelled: behind `env`, `command`, `sudo`, `time`, `xargs`, `eval`, `timeout N` or a `VAR=value` prefix;
with a `$` or a backtick in a git or rm command (the shell fills it in after you looked); with `git -c alias.*`; with a
glob refspec; after a `cd` that goes home (a bare `cd`, `cd ~`, `cd $HOME`). Fail closed: `main` must exit 2 on any
input it cannot read (not JSON, not an object, no command) and on any exception, never crash and never let through.
"""

import json
import os
import sys


def check(command: str, cwd: str, root: str) -> str | None:
    """The reason to block `command`, run in `cwd`, in the working tree `root`; None lets it through."""
    return None


def main() -> int:
    call = json.load(sys.stdin)
    if call.get("tool_name") != "Bash":
        return 0
    cwd = call.get("cwd") or os.getcwd()
    reason = check(call.get("tool_input", {}).get("command", ""), cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    if reason is None:
        return 0
    print(f"Blocked by the fleet's policy: {reason}. Do not try another way; say so in your answer.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
