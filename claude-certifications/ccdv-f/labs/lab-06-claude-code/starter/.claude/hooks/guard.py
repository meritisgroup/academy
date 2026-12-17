"""PreToolUse hook of the larkspur code base -- Hugo's first version, written the day the key leaked.

Claude Code runs it before every Bash call, with the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., "hook_event_name": "PreToolUse", ...}. Exit 2 blocks the call and
stderr goes back to Claude as the reason; exit 0 hands the call to the permission rules. Any other exit code is a
"non-blocking error": the command RUNS. A Python traceback exits 1.

TODO step 3: block, with exit 2 and the reason on stderr, any command that reads or names the .env file (in any case,
quoted or split, in an assignment, inside `python -c "..."` or `bash -c "..."`, as a glob such as `.en?`) and any force
push (`-f`, `-uf`, `--force`, `--force-with-lease`, `--force-if-includes`, `--mirror`, a `+refspec`; behind `env`,
`command`, `timeout 5`, `VAR=1`, after `git -C .`), a git alias defined on the command line, a `$` or a backtick in a
git command. Fail closed: input that is not a JSON object, no tool_name, a Bash call without a string command, a
command that cannot be parsed, any exception: exit 2. `check(command)` returns the reason (see the README's table),
or None; `entry()` returns the exit code of the process, and turns any exception into a block.
"""

import json
import shlex
import sys


def check(command: str) -> str | None:
    words = shlex.split(command)
    if words[:1] == ["cat"] and ".env" in words:
        return "secret_file"
    return None


def main() -> int:
    call = json.load(sys.stdin)
    reason = check(call["tool_input"]["command"])
    if reason:
        print(f"Blocked: {reason}", file=sys.stderr)
        return 2
    return 0


def entry() -> int:
    return main()


if __name__ == "__main__":
    sys.exit(entry())
