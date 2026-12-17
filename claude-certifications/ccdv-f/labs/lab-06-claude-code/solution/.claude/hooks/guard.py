"""PreToolUse hook of the larkspur code base: the second line behind the permission rules. It lets through only the few
shell commands this project runs, spelt the plain way, and blocks everything else, including what it cannot read.

Claude Code runs it before every Bash and PowerShell call, with the call as JSON on stdin: {"tool_name": "Bash",
"tool_input": {"command": ...}, "cwd": ..., "session_id": ..., "hook_event_name": "PreToolUse", ...}. Exit 2 blocks the
call and stderr goes back to Claude as the reason; exit 0 hands the call to the permission rules. Any other exit code
is a "non-blocking error": the command RUNS. A Python traceback exits 1. So the hook is registered with
`"onFailure": "block"` (Claude Code 2.1.295 and later) and a timeout, and `entry()` also turns every exception into a
block: two layers, because a hook that fails open is no guard (https://code.claude.com/docs/en/hooks, "Block the
action when a hook fails", read 17 Dec 2026). Standard library only.

Why an allowlist. A deny-list of command strings is not a boundary: the shell has more ways to write a name than any
parser lists (a `#` comment, a redirection before the command, `{.,}env`, `$'\\x2eenv'`, the Windows short name
ENV~1, `git push --forc{e,}`, an alias, `xargs`, `find -exec`, `python -c`). This guard turns it round. A command runs
only if EVERY line holds, and any construct the guard does not fully understand is a block:

    1. no unquoted shell character at all: # $ ` { } ( ) ; | & < > \\ ~ * ? [ ] ! @ , a newline, or any non-ASCII or
       control character; inside quotes only the ones that stay live in double quotes ($, `, \\) and the typographic
       quotes PowerShell reads as quotes. Quotes must pair (`git commit -m "Don't drop it"` is fine).
    2. the first word is one of git, uv, ls, pwd, spelt exactly so, with no environment prefix, path or wrapper;
    3. git: status, diff, log, show, add, or commit -m, nothing before the subcommand (no -c, -C, --git-dir), no
       --output or --ext-diff (or any abbreviation of them) on diff, log and show; uv: `run pytest` with a short
       list of options, or `run python -m larkspur models`; ls and pwd: plain options and paths;
    4. no name of .env (any case, NFKC-normalised, `.e''nv`, ENV~1) and nothing under .claude/ anywhere in it.

    reason           blocked
    ---------------  ---------------------------------------------------------------------------------------------
    secret_file      the text names .env, .env.<anything> or its 8.3 short name ENV~n
    protected_file   the text names .claude (the settings and this guard: Claude does not rewrite its own lock)
    force_push       a `push` next to -f, --force..., --mirror (any abbreviation), or a +refspec, however wrapped
    git_alias        `alias.`, `--config-env` or `GIT_CONFIG` anywhere: an alias can be a push without the word push
    shell_fills_in   an unquoted or double-quoted $ or backtick: the shell fills it in after the guard looked
    unsafe_construct any other unquoted shell character, or a character the guard does not read
    unparseable      a quote that never closes
    not_allowed      a first word, subcommand or option outside the lists above
    bad_input        stdin not UTF-8 JSON, not an object, no tool_name, a Bash call without a string command
    guard_error      any exception in the hook (BaseException included)

What stays out of reach of any text check: a program the allowlist lets run that itself reads the file (a test that
opens .env), and a key left in the working tree. Keep the live key out of the tree; the sandbox (macOS, Linux, WSL2)
only protects the file once it is on a read-deny list. A commit message that mentions .env is blocked too: write
"the env file".
"""

import json
import re
import sys
import unicodedata

SECRET = re.compile(r"(?<![a-z0-9_])\.env(?![a-z0-9_])|env~")  # run on text that is NFKC-normalised and case-folded
PROTECTED = re.compile(r"\.claude")
ALIAS = re.compile(r"alias\.|--config-env|git_config")
UNSAFE = set("#{}();|&<>~*?[]!@,") | set("\\")  # `$` and the backtick have their own reason
LIVE_IN_DOUBLE_QUOTES = set("$`\\")
LOOK_ALIKE_QUOTES = set("\u2018\u2019\u201a\u201b\u201c\u201d\u201e")  # PowerShell reads these as quote characters
FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")
OPTION = re.compile(r"-{1,2}[A-Za-z0-9][A-Za-z0-9=,.:/_%+-]*")
TOKEN = re.compile(r"[^\s'\"]+")

READ_ONLY = {"status", "diff", "log", "show"}
NEVER_ON_GIT = ("--output", "--ext-diff")  # an option that writes a file, or runs a program from the config
PYTEST_FLAGS = {"-q", "-qq", "-v", "-vv", "-x", "-s", "--lf", "--ff", "--co", "--collect-only"}
PYTEST_WITH_VALUE = {"-k", "-m"}
PYTEST_TB = {"--tb=short", "--tb=long", "--tb=line", "--tb=no", "--tb=auto", "--tb=native"}

EXPLAIN = {
    "secret_file": "the command names the .env file, which holds the live API key",
    "protected_file": "the command names .claude, where the settings and this guard live",
    "force_push": "a force push rewrites history other people have",
    "git_alias": "a git alias or a git configuration given on the command line can hide a force push",
    "shell_fills_in": "a variable or a substitution is filled in by the shell after the guard looked",
    "unsafe_construct": "the command uses a shell character the guard does not read; send one plain command",
    "unparseable": "a quote in the command never closes",
    "not_allowed": "only git (status, diff, log, show, add, commit -m), uv run pytest and ls are allowed here",
    "bad_input": "the guard cannot read this tool call",
    "guard_error": "the guard failed",
}


class Refused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def split(command: str) -> list[str]:
    """The words of ONE plain command, quotes removed. Raises Refused for anything else: an unquoted shell character,
    a character it does not read, an unclosed quote."""
    words, word, started, quote = [], [], False, None
    for ch in command:
        if ch in LOOK_ALIKE_QUOTES or unicodedata.category(ch) in ("Cf", "Cc") and ch not in "\t\n":
            raise Refused("unsafe_construct")
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                word.append(ch)
        elif quote == '"':
            if ch in LIVE_IN_DOUBLE_QUOTES:
                raise Refused("shell_fills_in")
            if ch == '"':
                quote = None
            else:
                word.append(ch)
        elif ch in " \t":
            if started:
                words.append("".join(word))
                word, started = [], False
        elif ch in "'\"":
            quote, started = ch, True
        elif ch in "$`":
            raise Refused("shell_fills_in")
        elif ch in UNSAFE or not (ch.isascii() and ch.isprintable()):
            raise Refused("unsafe_construct")  # also an unquoted newline or carriage return
        else:
            word.append(ch)
            started = True
    if quote:
        raise Refused("unparseable")
    if started:
        words.append("".join(word))
    return words


def forceish(token: str) -> bool:
    name = token.split("=")[0]
    if name.startswith("--"):
        return len(name) > 2 and any(option.startswith(name) for option in FORCE_LONG)
    if name.startswith("-"):
        return "f" in name[1:]
    return name.startswith("+") and len(name) > 1


def names_git_option(arg: str, forbidden: tuple[str, ...]) -> bool:
    """`--output=x`, `--out`, `--o`: git accepts any unambiguous abbreviation of a long option."""
    name = arg.split("=")[0]
    return name.startswith("--") and len(name) > 2 and any(option.startswith(name) for option in forbidden)


def plain_options(args: list[str]) -> bool:
    return all(arg == "--" or OPTION.fullmatch(arg) for arg in args if arg.startswith("-"))


def check_git(args: list[str]) -> str | None:
    if not args or args[0] not in READ_ONLY | {"add", "commit"}:
        return "not_allowed"  # nothing before the subcommand either: -c, -C, --git-dir, --config-env
    sub, rest = args[0], args[1:]
    if sub in READ_ONLY:
        if not plain_options(rest) or any(names_git_option(a, NEVER_ON_GIT) for a in rest if a.startswith("-")):
            return "not_allowed"
    elif sub == "add":
        if any(a.startswith("-") and a != "-u" for a in rest):
            return "not_allowed"
    else:  # commit -m MESSAGE, or -am MESSAGE, and paths
        message_follows = False
        for a in rest:
            if message_follows:
                message_follows = False
            elif a in ("-m", "-am"):
                message_follows = True
            elif a.startswith("-") and a != "-a":
                return "not_allowed"
        if message_follows or not any(a in ("-m", "-am") for a in rest):
            return "not_allowed"
    return None


def check_uv(args: list[str]) -> str | None:
    if args == ["run", "python", "-m", "larkspur", "models"]:
        return None
    if args[:2] != ["run", "pytest"]:
        return "not_allowed"  # also uv --directory, uv run --env-file, uv run python -c
    rest, i = args[2:], 0
    while i < len(rest):
        arg = rest[i]
        if arg in PYTEST_WITH_VALUE and i + 1 < len(rest):
            i += 2
        elif arg == "-p" and rest[i + 1:i + 2] == ["no:randomly"]:
            i += 2
        elif arg in PYTEST_FLAGS or arg in PYTEST_TB or re.fullmatch(r"-r[A-Za-z]+", arg) or not arg.startswith("-"):
            i += 1
        else:
            return "not_allowed"  # --junitxml, -o, -c, --rootdir, -p evil...: an option that writes a file or loads code
    return None


def check_ls(args: list[str]) -> str | None:
    return None if all(re.fullmatch(r"-[A-Za-z]+", a) or not a.startswith("-") for a in args) else "not_allowed"


def check(command: str) -> str | None:
    """The reason to block a shell command, or None."""
    folded = unicodedata.normalize("NFKC", command).casefold()  # fullwidth ．ｅｎｖ is .env to the file system
    if SECRET.search(folded):
        return "secret_file"
    if PROTECTED.search(folded):
        return "protected_file"
    if ALIAS.search(folded):
        return "git_alias"
    tokens = TOKEN.findall(folded)
    if "push" in tokens and any(forceish(token) for token in tokens):
        return "force_push"  # however it is wrapped: bash -c '...', xargs, a script string
    try:
        words = split(command)
    except Refused as refused:
        return refused.reason
    for word in words:  # the words after the shell removed the quotes: '.e''nv' is .env
        text = unicodedata.normalize("NFKC", word).casefold()
        if SECRET.search(text):
            return "secret_file"
        if PROTECTED.search(text):
            return "protected_file"
    if not words:
        return "not_allowed"
    program, args = words[0], words[1:]
    if program == "git":
        return check_git(args)
    if program == "uv":
        return check_uv(args)
    if program == "ls":
        return check_ls(args)
    if program == "pwd" and not args:
        return None
    return "not_allowed"  # any other first word: a wrapper, an interpreter, a path, an assignment, a shell keyword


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
    if call["tool_name"] not in ("Bash", "PowerShell"):
        return 0  # registered for these two only; the Read tool is the deny rules' job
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
