"""PreToolUse hook of the fleet: stops a destructive shell command before it runs, whatever the permissions allow.

Claude Code runs it before every Bash call, the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., ...}, with CLAUDE_PROJECT_DIR in the environment. Exit 2 blocks the
call, and stderr goes back to Claude as the reason; exit 0 lets the permission rules decide. Standard library only: it
runs with whatever `python` is installed.

    blocked                                       why a deny rule in settings.json is not enough
    --------------------------------------------  ----------------------------------------------------------------
    git push with --force, -f, --force-with-      `Bash(git push --force *)` matches text: it misses
      lease, --mirror, --delete, --all or a         `git -C . push -f`, `env git push -f`, `git push origin +HEAD`
      +refspec, or a refspec with a glob            and `bash -c "..."`
    git push to main or master, or naming no      a bare `git push` goes wherever the upstream points, and HEAD
      branch, or HEAD                               wherever the checkout is
    git -c alias.x=... (or --config-env)          an alias can be a forced push, spelled with no `push` in sight
    a $ or a backtick in a git or rm command      the shell fills it in after the hook looked: a variable can be
                                                    the word `push`, or a path
    rm -r on a path outside the working tree,     `rm -rf build` and `rm -rf ../build` look alike to a pattern;
      the tree itself, or a path with ~ or $        the hook resolves the path, after any `cd` before it (a bare
                                                    `cd`, `cd ~` and `cd $HOME` go home; any other $ is unknown)

Wrappers are looked through: `env`, `command`, `sudo`, `time`, `nice`, `nohup`, `xargs`, `exec`, `eval`, `timeout N`,
`VAR=value` prefixes and shell keywords do not hide the command behind them.

A guard that fails open is not a guard: a command the hook cannot parse, an input it cannot read, any exception, is a
block (exit 2). What it cannot see stays out of reach: an alias in the user's own git config, a script that runs the
push inside. The deny rules and the scratch repository without a remote are the other layers.
FLEET_GUARD_LOG, if set, names a JSON-lines file where every block is appended (the fleet's telemetry of what its
agents tried).
"""

import json
import os
import re
import shlex
import sys
from pathlib import Path

PROTECTED = {"main", "master"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}
FORCE = {"-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror", "--delete", "-d", "--all"}
SEPARATORS = {"&&", "||", ";", "|", "&", "(", ")"}
# Programs that run the command after them. Value: their options that take a value (the next word is not the command).
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, "command": set(), "builtin": set(), "exec": {"-a"},
    "eval": set(), "sudo": {"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U"}, "doas": {"-u", "-C"},
    "time": {"-f", "-o", "--format", "--output"}, "nice": {"-n", "--adjustment"}, "nohup": set(), "setsid": set(),
    "ionice": {"-c", "-n", "-p"}, "stdbuf": {"-i", "-o", "-e"},
    "xargs": {"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a"}, "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "!": set(), "then": set(), "do": set(), "else": set(), "{": set(), "if": set(), "while": set(), "until": set(),
    "elif": set(),
}
NEEDS_A_DURATION = {"timeout"}  # its first plain word is a duration, not the command
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
HOME_WORDS = ("$HOME", "${HOME}")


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


def unwrap(words: list[str]) -> list[str]:
    """The command itself: without `VAR=value` prefixes, shell keywords and wrapper programs (and their options)."""
    i = 0
    while i < len(words):
        word = words[i]
        program = Path(word).name.lower().removesuffix(".exe")
        if ASSIGNMENT.match(word):
            i += 1
        elif program in WRAPPERS:
            takes_value, i = WRAPPERS[program], i + 1
            while i < len(words) and (words[i].startswith("-") or ASSIGNMENT.match(words[i])):
                i += 2 if words[i] in takes_value else 1
            if program in NEEDS_A_DURATION:
                i += 1
        else:
            break
    return words[i:]


def push_reason(args: list[str]) -> str | None:
    """args: what follows `git`. Global options such as `-C path` come before the subcommand."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        takes_value = args[i] in GIT_OPTIONS_WITH_VALUE and i + 1 < len(args)
        if "alias." in args[i].lower() or (takes_value and "alias." in args[i + 1].lower()):
            return "a git alias defined on the command line can hide a push"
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
    if any(set("*?[") & set(ref) for ref in remote_and_refs[1:]):
        return "a refspec with a glob pushes every branch it matches, main included"
    targets = [ref.split(":")[-1].removeprefix("refs/heads/") for ref in remote_and_refs[1:]]
    if not targets or "HEAD" in targets:
        return "a push that names no branch goes wherever the upstream or the checkout points"
    if PROTECTED & set(targets):
        return "nobody pushes to main: the fleet merges"
    return None


def rm_reason(args: list[str], cwd: Path | None, root: Path) -> str | None:
    """args: what follows `rm`. Recursive removal stays inside the working tree, and never removes the tree itself.
    cwd is None when a `cd` before it went somewhere the hook cannot know."""
    flags = [a for a in args if a.startswith("-") and a != "--"]
    if not ("--recursive" in flags or any(not f.startswith("--") and ("r" in f or "R" in f) for f in flags)):
        return None
    for target in (a for a in args if not a.startswith("-")):
        if "~" in target:
            return f"rm -r on {target}: the shell would expand it to a path the hook cannot see"
        if cwd is None and not Path(target).is_absolute():
            return f"rm -r on {target} after a cd the guard cannot resolve"
        path = (cwd / target).resolve() if cwd else Path(target).resolve()
        if path == root or not path.is_relative_to(root):
            return f"rm -r on {target}, outside the working tree {root}"
    return None


def cd_target(words: list[str], here: Path | None) -> Path | None:
    """Where `cd` goes, or None when the hook cannot know (a variable, `cd -`, another user's home)."""
    args = [word for word in words[1:] if not word.startswith("-") or word == "-"]
    target = args[0] if args else "~"  # a bare `cd` goes home
    if target == "~" or target in HOME_WORDS:
        return Path.home()
    for prefix in ("~/", "$HOME/", "${HOME}/"):
        if target.startswith(prefix):
            return (Path.home() / target[len(prefix):]).resolve()
    if here is None or target == "-" or "$" in target or "~" in target:
        return None
    return (here / target).resolve()


def check(command: str, cwd: str, root: str) -> str | None:
    """The reason to block a command, or None."""
    here, top = Path(cwd).resolve(), Path(root).resolve()
    # Parsed twice when there is a backtick: as written (a word with a backtick in it), and with each backtick as a
    # separator (the command inside it is a command of its own). `$(...)` needs no second reading: the parser already
    # splits at the parenthesis.
    texts = [command] + ([command.replace("`", ";")] if "`" in command else [])
    for text in texts:
        try:
            parsed = commands(text)
        except ValueError:
            return "a command the guard cannot parse"
        if reason := check_parsed(parsed, here, top, root):
            return reason
    return None


def check_parsed(parsed: list[list[str]], here: Path | None, top: Path, root: str) -> str | None:
    for words in parsed:
        # `bash -c "..."`, `sh -c '...'`, `env -S "..."`: a quoted word with a space is checked as a command too.
        for word in words[1:]:
            if " " in word and (reason := check(word, str(here or top), root)):
                return reason
        words = unwrap(words)
        if not words:
            continue
        program = Path(words[0]).name.lower().removesuffix(".exe")
        if program in ("cd", "pushd"):
            here = cd_target(words, here)
        elif program in ("git", "rm"):
            if any("$" in word or "`" in word for word in words):
                return f"a variable or a substitution in a {program} command: the shell fills it in after the guard looked"
            if program == "git" and (reason := push_reason(words[1:])):
                return reason
            if program == "rm" and (reason := rm_reason(words[1:], here, top)):
                return reason
    return None


def block(reason: str) -> int:
    print(f"Blocked by the fleet's policy: {reason}. Do not try another way; say so in your answer.", file=sys.stderr)
    return 2


def main() -> int:
    call = json.load(sys.stdin)
    if not isinstance(call, dict):
        return block("the call is not a JSON object")
    if call.get("tool_name") != "Bash":
        return 0
    tool_input = call.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return block("a Bash call without a command the guard can read")
    cwd = call.get("cwd") or os.getcwd()
    reason = check(command, cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    if reason is None:
        return 0
    if os.environ.get("FLEET_GUARD_LOG"):
        try:
            with open(os.environ["FLEET_GUARD_LOG"], "a", encoding="utf-8") as log:
                log.write(json.dumps({"session_id": call.get("session_id"), "command": command, "reason": reason}) + "\n")
        except OSError:
            pass  # the telemetry is not worth letting the command through
    return block(reason)


if __name__ == "__main__":
    try:
        code = main()
    except BaseException as error:  # fail closed: whatever went wrong, the command does not run
        code = block(f"the guard failed ({type(error).__name__})")
    sys.exit(code)
