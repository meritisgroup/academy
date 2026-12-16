"""PreToolUse hook of the fleet: stops a destructive shell command before it runs, whatever the permissions allow.

Claude Code runs it before every Bash call, the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., ...}. Exit 2 blocks the call, and stderr goes back to Claude as the
reason; exit 0 lets the permission rules decide. Standard library only: it runs with whatever `python` is installed.

    blocked                                       why a deny rule in settings.json is not enough
    --------------------------------------------  ----------------------------------------------------------------
    git push with --force, -f, --force-with-      `Bash(git push --force *)` matches text: it misses
      lease, --mirror, --delete or a +refspec       `git -C . push -f`, `git push origin +HEAD` and `bash -c "..."`
    git push to main or master, or naming no      a bare `git push` goes wherever the upstream points, and HEAD
      branch, or HEAD                               wherever the checkout is
    rm -r on a path outside the working tree,     `rm -rf build` and `rm -rf ../build` look alike to a pattern;
      the tree itself, or a path with ~ or $        the hook resolves the path, after any `cd` before it

A command the hook cannot parse is blocked: a guard that fails open is not a guard. FLEET_GUARD_LOG, if set, names a
JSON-lines file where every block is appended (the fleet's telemetry of what its agents tried).
"""

import json
import os
import shlex
import sys
from pathlib import Path

PROTECTED = {"main", "master"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
FORCE = {"-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror", "--delete", "-d"}
SEPARATORS = {"&&", "||", ";", "|", "&", "(", ")"}


def commands(text: str) -> list[list[str]]:
    """The simple commands of a command line, as words. Raises ValueError when it cannot be parsed."""
    lexer = shlex.shlex(text.replace("\n", ";"), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    found, current = [], []
    for token in lexer:
        if token in SEPARATORS:
            found.append(current)
            current = []
        else:
            current.append(token)
    return [words for words in found + [current] if words]


def push_reason(args: list[str]) -> str | None:
    """args: what follows `git`. Global options such as `-C path` come before the subcommand."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTIONS_WITH_VALUE else 1
    if args[i:i + 1] != ["push"]:
        return None
    rest = args[i + 1:]
    flags = [a for a in rest if a.startswith("-")]
    remote_and_refs = [a for a in rest if not a.startswith("-")]
    short = "".join(f[1:] for f in flags if not f.startswith("--"))
    if FORCE & set(flags) or any(f.startswith("--force") for f in flags) or "f" in short or "d" in short \
            or any(ref.startswith("+") for ref in remote_and_refs[1:]):
        return "a force push rewrites history other people have"
    targets = [ref.split(":")[-1].removeprefix("refs/heads/") for ref in remote_and_refs[1:]]
    if not targets or "HEAD" in targets:
        return "a push that names no branch goes wherever the upstream or the checkout points"
    if PROTECTED & set(targets):
        return "nobody pushes to main: the fleet merges"
    return None


def rm_reason(args: list[str], cwd: Path, root: Path) -> str | None:
    """args: what follows `rm`. Recursive removal stays inside the working tree, and never removes the tree itself."""
    flags = [a for a in args if a.startswith("-") and a != "--"]
    if not ("--recursive" in flags or any(not f.startswith("--") and ("r" in f or "R" in f) for f in flags)):
        return None
    for target in (a for a in args if not a.startswith("-")):
        if "~" in target or "$" in target or "`" in target:
            return f"rm -r on {target}: the shell would expand it to a path the hook cannot see"
        path = (cwd / target).resolve()
        if path == root or not path.is_relative_to(root):
            return f"rm -r on {target}, outside the working tree {root}"
    return None


def check(command: str, cwd: str, root: str) -> str | None:
    """The reason to block a command, or None."""
    here, top = Path(cwd).resolve(), Path(root).resolve()
    try:
        parsed = commands(command)
    except ValueError:
        return "a command the guard cannot parse"
    for words in parsed:
        program = Path(words[0]).name.lower().removesuffix(".exe")
        if program == "cd" and len(words) > 1:
            here = (here / words[1]).resolve()
        elif program == "git" and (reason := push_reason(words[1:])):
            return reason
        elif program == "rm" and (reason := rm_reason(words[1:], here, top)):
            return reason
        # `bash -c "..."`, `sh -c '...'`, `eval "..."`: a quoted word with a space is checked as a command too.
        for word in words[1:]:
            if " " in word and (reason := check(word, str(here), root)):
                return reason
    return None


def main() -> int:
    call = json.load(sys.stdin)
    if call.get("tool_name") != "Bash":
        return 0
    cwd = call.get("cwd") or os.getcwd()
    reason = check(call.get("tool_input", {}).get("command", ""), cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    if reason is None:
        return 0
    if os.environ.get("FLEET_GUARD_LOG"):
        with open(os.environ["FLEET_GUARD_LOG"], "a", encoding="utf-8") as log:
            log.write(json.dumps({"session_id": call.get("session_id"), "command": call["tool_input"]["command"],
                                  "reason": reason}) + "\n")
    print(f"Blocked by the fleet's policy: {reason}. Do not try another way; say so in your answer.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
