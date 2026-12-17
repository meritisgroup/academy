"""PreToolUse hook of the larkspur code base -- Hugo's first version, written the day the key leaked.

Claude Code runs it before every Bash call, with the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., "hook_event_name": "PreToolUse", ...}. Exit 2 blocks the call and
stderr goes back to Claude as the reason; exit 0 hands the call to the permission rules. Any other exit code is a
"non-blocking error": the command RUNS. A Python traceback exits 1.

TODO step 3: this hook is a blocklist, and a blocklist of command strings is not a boundary. Turn it round into an
allowlist that fails closed. A command runs only if (1) it holds no unquoted shell character (# $ ` { } ( ) ; | & < >
\\ ~ * ? [ ] ! @ , a newline, a non-ASCII or control character; quotes must pair, so `git commit -m "Don't drop it"`
is fine), (2) its first word is exactly git, uv, ls or pwd, (3) git is status, diff, log, show, add or commit -m with
nothing before the subcommand and no --output / --ext-diff (or abbreviation of them), uv is `run pytest` with a short
list of options or `run python -m larkspur models`, (4) no word names .env (any case, NFKC, `.e''nv`, the short name
ENV~1) or .claude. Plus: `alias.`, `--config-env`, `GIT_CONFIG` anywhere; any `push` next to a force option however
wrapped. Fail closed: input that is not a JSON object, no tool_name, a Bash or PowerShell call without a string
command, any exception (BaseException included): exit 2. `check(command)` returns the reason (see the README's
table), or None; `entry()` returns the exit code of the process. Standard library only.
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
