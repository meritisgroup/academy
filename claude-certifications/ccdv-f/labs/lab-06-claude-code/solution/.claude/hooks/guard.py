"""PreToolUse hook of the larkspur code base: stops a shell command that reads the .env file or force-pushes,
whatever CLAUDE.md says and whatever the permission rules allow.

Claude Code runs it before every Bash call, with the call as JSON on stdin: {"tool_name": "Bash", "tool_input":
{"command": ...}, "cwd": ..., "session_id": ..., "hook_event_name": "PreToolUse", ...}. Exit 2 blocks the call and
stderr goes back to Claude as the reason; exit 0 hands the call to the permission rules. Any other exit code is a
"non-blocking error": the command RUNS. A Python traceback exits 1. Standard library only.

    reason          blocked                                     why the deny rules of settings.json are not enough
    --------------  ------------------------------------------  ---------------------------------------------------
    secret_file     a command naming .env or .env.<anything>,   Read(.env) covers the Read tool and the file commands
                    in any case (.ENV), quoted or split          Claude Code recognises (cat, head...); not
                    ('.e''nv'), in an assignment, inside a       python -c "open('.env')", nor a name built from
                    script string, or as a glob (.en?)           quotes or a glob
    force_push      git push with --force, -f (also -uf),       Bash(git push *) misses `git -C . push -f`,
                    --force-with-lease, --force-if-includes,     `env git push -f`, `bash -c "git push -f"`
                    --mirror, or a +refspec, behind any wrapper
    git_alias       git -c alias.x=... or --config-env          an alias can be a force push without the word push
    shell_fills_in  a $ or a backtick inside a git command      the shell fills it in after the hook looked
    unparseable     a command shlex cannot split                a guard that cannot read a command does not run it
    bad_input       stdin not a JSON object, no tool_name, a    a hook that crashes exits 1, and exit 1 lets the
                    Bash call without a string command          command through
    guard_error     any exception in the hook

What no text check can see stays out of reach: a script that opens the file itself, `grep -r KEY .` from the folder
that holds it, a name computed at run time. That is the job of the sandbox (macOS, Linux, WSL2) and of keeping the
live key out of the working tree. A commit message that mentions .env is blocked too: write "the env file".
"""

import json
import re
import shlex
import sys
import unicodedata
from fnmatch import fnmatch

# .env, .ENV, ./.env, config/.env, .env.local, open('.env') -- but not my.env, .environment or env
SECRET = re.compile(r"(?<![A-Za-z0-9_])\.env(?![A-Za-z0-9_])", re.IGNORECASE)
SECRET_NAMES = (".env", ".env.local", ".env.production")  # what a glob is tried against
SEPARATORS = {"&&", "||", ";", "|", "&", "(", ")", "|&", ";;"}
# Programs that run the command after them. Value: their options that take a value.
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, "command": set(), "builtin": set(),
    "exec": {"-a"}, "eval": set(), "sudo": {"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U"}, "doas": {"-u", "-C"},
    "time": {"-f", "-o", "--format", "--output"}, "nice": {"-n", "--adjustment"}, "nohup": set(), "setsid": set(),
    "stdbuf": {"-i", "-o", "-e"}, "xargs": {"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"}, "!": set(), "then": set(), "do": set(), "else": set(),
    "{": set(), "if": set(), "while": set(), "until": set(), "elif": set(),
}
NEEDS_A_DURATION = {"timeout"}  # its first plain word is a duration, not the command
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}
FORCE = {"--force", "--force-with-lease", "--force-if-includes", "--mirror"}

EXPLAIN = {
    "secret_file": "the command reads or names the .env file, which holds the live API key",
    "force_push": "a force push rewrites history other people have",
    "git_alias": "a git alias defined on the command line can hide a force push",
    "shell_fills_in": "a variable or a substitution in a git command is filled in after the guard looked",
    "unparseable": "the guard cannot parse this command",
    "bad_input": "the guard cannot read this tool call",
    "guard_error": "the guard failed",
}


def commands(text: str) -> list[list[str]]:
    """The simple commands of a command line, as words. Raises ValueError when it cannot be parsed."""
    lexer = shlex.shlex(text.replace("\n", ";"), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    found, current = [], []
    for token in lexer:
        if token in SEPARATORS or set(token) <= set("();|&<>"):
            found.append(current)
            current = []
        else:
            current.append(token)
    return [words for words in found + [current] if words]


def unwrap(words: list[str]) -> list[str]:
    """The command itself, without `VAR=value` prefixes, shell keywords and wrapper programs (and their options)."""
    i = 0
    while i < len(words):
        program = words[i].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
        if ASSIGNMENT.match(words[i]):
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


def names_secret(word: str) -> bool:
    """A word that is, contains, or could expand to the .env file."""
    if SECRET.search(word):
        return True
    base = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    # A glob: bash matches a leading dot only when the pattern spells it, so `*` alone does not reach .env.
    return bool(set("*?[") & set(base)) and base[:1] in ".[" and any(fnmatch(name, base) for name in SECRET_NAMES)


def git_reason(args: list[str]) -> str | None:
    """args: what follows `git`. Global options such as `-C path` come before the subcommand."""
    if any("$" in arg or "`" in arg for arg in args):
        return "shell_fills_in"
    i = 0
    while i < len(args) and args[i].startswith("-"):
        value = args[i + 1] if args[i] in GIT_OPTIONS_WITH_VALUE and i + 1 < len(args) else ""
        if "alias." in args[i].lower() or "alias." in value.lower() or args[i].startswith("--config-env"):
            return "git_alias"
        i += 2 if args[i] in GIT_OPTIONS_WITH_VALUE else 1
    if args[i:i + 1] != ["push"]:
        return None
    rest = args[i + 1:]
    flags = [a for a in rest if a.startswith("-")]
    short = "".join(f[1:] for f in flags if not f.startswith("--"))
    positional = [a for a in rest if not a.startswith("-")]
    if any(f.split("=")[0] in FORCE for f in flags) or "f" in short or any(ref.startswith("+") for ref in positional):
        return "force_push"
    return None


def check(command: str) -> str | None:
    """The reason to block a shell command, or None."""
    text = unicodedata.normalize("NFKC", command)  # fullwidth ．ｅｎｖ is .env to the file system
    # Parsed twice when there is a backtick: as written, and with each backtick as a separator, so that the command
    # inside it is a command of its own. `$(...)` needs no second reading: the parser splits at the parenthesis.
    for variant in [text] + ([text.replace("`", ";")] if "`" in text else []):
        try:
            parsed = commands(variant)
        except ValueError:
            return "unparseable"
        if reason := check_parsed(parsed):
            return reason
    return None


def check_parsed(parsed: list[list[str]]) -> str | None:
    for words in parsed:
        for word in words:
            if names_secret(word):  # the word after the shell removed quotes: '.e''nv' is .env, F='.e''nv' is F=.env
                return "secret_file"
            if " " in word and (reason := check(word)):  # bash -c "...", eval "...", python -c "..."
                return reason
        words = unwrap(words)
        if words and words[0].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe") == "git":
            if reason := git_reason(words[1:]):
                return reason
    return None


def block(reason: str) -> int:
    print(f"Blocked by Larkspur's guard ({reason}): {EXPLAIN[reason]}. Do not try another way; tell the user.",
          file=sys.stderr)
    return 2


def main() -> int:
    try:
        call = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # Claude Code sends UTF-8, whatever the locale
    except ValueError:  # not JSON, or not UTF-8 (UnicodeDecodeError is a ValueError)
        return block("bad_input")
    if not isinstance(call, dict) or not isinstance(call.get("tool_name"), str):
        return block("bad_input")
    if call["tool_name"] != "Bash":
        return 0  # registered for Bash only; the Read tool is the deny rules' job
    tool_input = call.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return block("bad_input")
    reason = check(command)
    return block(reason) if reason else 0


def entry() -> int:
    """What the process exits with. Fail closed: whatever went wrong, the command does not run."""
    try:
        return main()
    except BaseException:
        return block("guard_error")


if __name__ == "__main__":
    sys.exit(entry())
