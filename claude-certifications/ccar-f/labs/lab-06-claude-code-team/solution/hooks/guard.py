"""PreToolUse hook of the kestrel code base: the second line behind the permission rules. It lets through only the few
shell commands this project runs, spelt the plain way, and blocks everything else, including what it cannot read.
Standard library only.

Claude Code runs it before every Edit, Write, MultiEdit, NotebookEdit, Bash and PowerShell call, and before MCP tools
(`.claude/settings.json`), with the call as JSON on stdin: {"tool_name": "Bash", "tool_input": {"command": ...},
"cwd": ..., "hook_event_name": "PreToolUse"}. Exit 2 blocks the call and stderr goes back to Claude as the reason;
exit 0 hands the call to the permission rules. Any other exit code is a non-blocking error: the call RUNS, unless the
hook is registered with "onFailure": "block" (Claude Code 2.1.295+). A Python traceback exits 1. So the hook has a
timeout and "onFailure": "block", and `entry()` also turns every exception into a block: two layers, because a hook
that fails open is no guard.

Why an allowlist. A deny-list of command strings is not a boundary: the shell has more ways to write a name than any
parser lists (a newline, quotes inside a word, `{a,b}`, a variable, `python -c`, `find -exec`, `xargs`, `eval`, a git
abbreviation such as `--force-w`). The guard of this lab used to be a deny-list and 60 spellings walked through it.
Now a command runs only if EVERY line holds, and any construct the guard does not fully understand is a block:

    1. no unquoted shell character at all: # $ ` { } ( ) ; | & < > \\ ~ * ? [ ] ! @ , a newline, or any non-ASCII
       or control character (`~` only in `HEAD~2`); inside quotes only what stays live in double quotes ($, `, \\)
       and the typographic quotes PowerShell reads as quotes. Quotes must pair.
    2. the first word is one of git, uv, cat, grep, head, ls, pwd, spelt exactly so: no `env`, `bash -c`, path,
       assignment or wrapper in front;
    3. git: status, diff, log, show, add, `commit -m`, and `push [-u] <remote> <branch>`, nothing before the
       subcommand (no -c, -C, --git-dir), no --output, --ext-diff or --textconv (or an abbreviation of them);
       uv: `run pytest` with a short list of options, or `run python -m kestrel.gen_schemas`;
    4. a word that names kestrel/generated, .claude, hooks or .git/hooks may only be read (cat, grep, head, ls,
       git status/diff/log/show); a commit message is text, not a path.

    reason            blocked
    ----------------  -----------------------------------------------------------------------------------------
    generated_path    Edit, Write, MultiEdit or NotebookEdit on a path under kestrel/generated/, however it is
                      spelt: ./, .., backslashes, any case, absolute, fullwidth, zero-width, a trailing dot,
                      \\\\?\\ , a symlink, a stream name
    generated_write   a shell command that names kestrel/generated and is not a plain read
    protected_path    the same for .claude/ (the settings), hooks/ (this guard) and .git/hooks/: Claude does not
                      rewrite its own lock. CLAUDE.md, ci/ and the rest stay editable
    force_push        a `push` next to -f, --force..., --mirror (any abbreviation), a +refspec, behind anything
    git_alias         `alias.`, `--config-env` or `GIT_CONFIG` anywhere: an alias can push without the word push
    shell_fills_in    an unquoted or double-quoted $ or backtick: the shell fills it in after the guard looked
    unsafe_construct  any other unquoted shell character, or a character the guard does not read
    unparseable       a quote that never closes
    not_allowed       a first word, subcommand or option outside the lists above
    bad_input         stdin not UTF-8 JSON, not an object, no string tool_name; a write without a string path;
                      a shell call without a string command
    guard_error       any exception in the hook (BaseException included)

An MCP tool (`mcp__<server>__<tool>`) is judged by what it is given: a string that names a protected path, or a
`command` field, is a block. Tools that cannot write (Read, Grep, Glob) are not this hook's job.

Not covered, said plainly: a program the allowlist lets run can itself write (a test that opens a file), a secret
read with `cat .env` is not blocked, and a developer can delete the hook in a commit. The sandbox (macOS, Linux,
WSL 2) and managed settings are the next layers (ADR-006).

To change a generated file: change kestrel/catalogue.py and run `uv run python -m kestrel.gen_schemas`.
"""

import json
import os
import posixpath
import re
import sys
import unicodedata
from fnmatch import fnmatchcase as fnmatch  # the same on every OS: clean() folds case

WRITE_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
SHELL_TOOLS = {"Bash", "PowerShell"}
COMMAND_KEYS = {"command", "cmd", "script", "shell"}
PATH_HINTS = ("path", "file", "dir", "dest", "target", "source", "uri", "url")  # keys that hold a place, not prose
UNSAFE = set("#{}();|&<>*?[]!@,") | set("\\")  # `$` and the backtick have their own reason; `~` has its own rule
LIVE_IN_DOUBLE_QUOTES = set("$`\\")
LOOK_ALIKE_QUOTES = set("\u2018\u2019\u201a\u201b\u201c\u201d\u201e")  # PowerShell reads these as quote characters
TOKEN = re.compile(r"[^\s'\"]+")
ALIAS = re.compile(r"alias\.|--config-env|git_config")
FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")
OPTION = re.compile(r"-{1,2}[A-Za-z0-9][A-Za-z0-9=,.:/_%+-]*")
REMOTE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
GIT_READS = {"status", "diff", "log", "show"}
NEVER_ON_GIT = ("--output", "--ext-diff", "--textconv")  # an option that writes a file or runs a program
READERS = {"cat", "grep", "head", "ls", "pwd"}
PYTEST_FLAGS = {"-q", "-qq", "-v", "-vv", "-x", "-s", "--lf", "--ff", "--co", "--collect-only"}
PYTEST_WITH_VALUE = {"-k", "-m"}
PYTEST_TB = {"--tb=short", "--tb=long", "--tb=line", "--tb=no", "--tb=auto", "--tb=native"}

EXPLAIN = {
    "generated_path": "kestrel/generated/ is written by `python -m kestrel.gen_schemas` from kestrel/catalogue.py; "
                      "change the catalogue and run the generator",
    "generated_write": "this command names kestrel/generated/ and is not a plain read; change kestrel/catalogue.py "
                       "and run `uv run python -m kestrel.gen_schemas`",
    "protected_path": "the settings (.claude/), the hooks (hooks/) and .git/hooks/ are changed by a person, "
                      "not by Claude Code",
    "force_push": "a force push rewrites history other people have; a person does it, outside Claude Code",
    "git_alias": "a git alias or a git configuration given on the command line can hide a force push",
    "shell_fills_in": "a variable or a substitution is filled in by the shell after the guard looked",
    "unsafe_construct": "the command uses a shell character the guard does not read; send one plain command",
    "unparseable": "a quote in the command never closes",
    "not_allowed": "only git (status, diff, log, show, add, commit -m, push <remote> <branch>), uv run pytest, "
                   "uv run python -m kestrel.gen_schemas, cat, grep, head, ls and pwd are allowed here",
    "bad_input": "the guard cannot read this tool call",
    "guard_error": "the guard failed",
}


class Refused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def clean(text: str) -> str:
    """NFKC (fullwidth letters become ASCII), format characters (zero-width) removed, / for \\, case folded, and
    the Windows extended-length prefix (\\\\?\\ , \\\\.\\) taken off."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf").replace("\\", "/").casefold()
    return re.sub(r"^//[?.]/(unc/)?", "", text)


def _segments(path: str) -> list[str]:
    parts = posixpath.normpath(re.sub(r"/+", "/", path)).split("/")
    # Windows drops a trailing dot or space from a name and reads `name::$DATA` as `name`
    return [part for part in (p.split(":")[0].rstrip(" .") for p in parts) if part]


def path_reason(parts: list[str], anchored: bool) -> str | None:
    """generated_path or protected_path when the path parts name a protected place. `anchored`: the parts are
    relative to the project root, so hooks/ is the project's, not docs/hooks/."""
    if any(fnmatch("kestrel", parts[i]) and fnmatch("generated", parts[i + 1]) for i in range(len(parts) - 1)):
        return "generated_path"
    if ".claude" in parts or parts[:1] == ["hooks"] or parts[:2] == [".git", "hooks"]:
        return "protected_path"
    if not anchored and "hooks" in parts:
        return "protected_path"
    return None


def check_path(path: object, project_dir: str) -> str | None:
    """The reason to block a write to `path` (absolute, or relative to the project), or None."""
    if not isinstance(path, str) or not path.strip():
        return "bad_input"
    raw = path.strip()
    if not os.path.isabs(raw):
        raw = os.path.join(project_dir, raw)
    try:
        raw = os.path.realpath(raw)  # a symlink into kestrel/generated/ is kestrel/generated/
    except (OSError, ValueError):
        return "bad_input"
    target, root = _segments(clean(raw)), _segments(clean(os.path.realpath(project_dir)))
    if target[:len(root)] != root:
        return None  # outside the project: not this project's files
    return path_reason(target[len(root):], anchored=True)


def word_reason(word: str) -> str | None:
    """The protected place a command-line word names, `--output=hooks/x` and `HEAD:kestrel/x` included."""
    text = clean(word)
    for piece in re.split(r"[=:]", text):  # `--output=hooks/x`, `HEAD:hooks/x`
        if reason := path_reason(_segments(piece), anchored=False):
            return "generated_write" if reason == "generated_path" else reason
    return None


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


def split(command: str) -> list[str]:
    """The words of ONE plain command, quotes removed. Raises Refused for anything else: an unquoted shell
    character, a character it does not read, an unclosed quote."""
    words, word, started, quote = [], [], False, None
    for i, ch in enumerate(command):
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
        elif ch == "~":  # only `HEAD~2`: a letter or digit before, a digit after
            if not (word and word[-1].isalnum() and command[i + 1:i + 2].isdigit()):
                raise Refused("unsafe_construct")
            word.append(ch)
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


def check_git(args: list[str]) -> tuple[str | None, list[str]]:
    """(reason or None, the words that are paths): commit messages are text and are left out of the second."""
    if not args or args[0] not in GIT_READS | {"add", "commit", "push"}:
        return "not_allowed", args  # nothing before the subcommand either: -c, -C, --git-dir, --config-env
    sub, rest = args[0], args[1:]
    if sub in GIT_READS:
        if not plain_options(rest) or any(names_git_option(a, NEVER_ON_GIT) for a in rest if a.startswith("-")):
            return "not_allowed", rest
        return None, rest
    if sub == "add":
        return ("not_allowed" if any(a.startswith("-") and a != "-u" for a in rest) else None), rest
    if sub == "push":  # git push [-u] <remote> <branch>: no refspec, no --delete, no option but -u
        options = [a for a in rest if a.startswith("-")]
        plain = [a for a in rest if not a.startswith("-")]
        if any(o not in ("-u", "--set-upstream") for o in options) or len(plain) != 2 \
                or not REMOTE.fullmatch(plain[0]) or not BRANCH.fullmatch(plain[1]):
            return "not_allowed", rest
        return None, rest
    paths, message_follows, has_message = [], False, False
    for a in rest:  # commit -m MESSAGE (or -am MESSAGE), then paths
        if message_follows:
            message_follows = False
        elif a in ("-m", "-am"):
            message_follows = has_message = True
        elif a.startswith("-") and a != "-a":
            return "not_allowed", paths
        else:
            paths.append(a)
    return (None if has_message and not message_follows else "not_allowed"), paths


def check_uv(args: list[str]) -> str | None:
    if args == ["run", "python", "-m", "kestrel.gen_schemas"]:
        return None
    if args[:2] != ["run", "pytest"]:
        return "not_allowed"  # also uv --directory, uv run --env-file, uv run python -c, uv run git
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
            return "not_allowed"  # --junitxml, -o, -c, --rootdir, --basetemp, -p evil: writes a file or loads code
    return None


def check_reader(args: list[str]) -> str | None:
    return None if plain_options(args) else "not_allowed"


def check(command: str) -> str | None:
    """The reason to block a shell command, or None."""
    folded = unicodedata.normalize("NFKC", command).casefold()  # fullwidth ｇｉｔ is git
    if ALIAS.search(folded):
        return "git_alias"
    tokens = TOKEN.findall(folded)
    if "push" in tokens and any(forceish(token) for token in tokens):
        return "force_push"  # however it is wrapped: bash -c '...', xargs, a script string
    try:
        words = split(command)
    except Refused as refused:
        return refused.reason
    if not words:
        return "not_allowed"
    program, args = words[0], words[1:]
    paths, reason = args, None
    if program == "git":
        reason, paths = check_git(args)
    for word in paths:  # the words after the shell removed the quotes: kestrel/gen""erated is kestrel/generated
        if "~" in word and (program != "git" or "/" in word or "\\" in word):
            return "unsafe_construct"  # an 8.3 short name such as GENERA~1
    reads = program in READERS or (program == "git" and args[:1] and args[0] in GIT_READS)
    if not reads and (named := next(filter(None, map(word_reason, [program] + paths)), None)):
        return named
    if program == "git":
        return reason
    if program == "uv":
        return check_uv(args)
    if program in READERS:
        return check_reader(args) if program != "pwd" or not args else "not_allowed"
    return "not_allowed"  # any other first word: a wrapper, an interpreter, a path, an assignment, a shell keyword


def values(node: object):
    """Every string in a tool input, nested lists and dicts included, with the key it sits under."""
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str):
                yield str(key), value
            else:
                yield from values(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            if isinstance(value, str):
                yield "", value
            else:
                yield from values(value)


def check_mcp(tool_input: dict) -> str | None:
    """An MCP tool is judged by what it is given: a command, or a string that names a protected place."""
    for key, value in values(tool_input):
        if key.casefold() in COMMAND_KEYS:
            return "not_allowed"
        if (not key or any(hint in key.casefold() for hint in PATH_HINTS)) and \
                (reason := next(filter(None, map(word_reason, value.split() or [value])), None)):
            return reason
    return None


def decide(raw: bytes, project_dir: str) -> tuple[int, str]:
    """(exit code, message for stderr) for one PreToolUse payload."""
    try:
        call = json.loads(raw.decode("utf-8"))  # Claude Code sends UTF-8, whatever the locale
    except ValueError:  # empty, not JSON, or not UTF-8 (UnicodeDecodeError is a ValueError)
        return block("bad_input")
    if not isinstance(call, dict) or not isinstance(call.get("tool_name"), str):
        return block("bad_input")
    tool, tool_input = call["tool_name"], call.get("tool_input")
    if tool not in WRITE_TOOLS and tool not in SHELL_TOOLS and not tool.startswith("mcp__"):
        return 0, ""  # Read, Grep, Glob...: not this hook's job
    if not isinstance(tool_input, dict):
        return block("bad_input")
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        reason = check(command) if isinstance(command, str) else "bad_input"
    elif tool in WRITE_TOOLS:
        reason = check_path(tool_input.get(WRITE_TOOLS[tool]), project_dir)
    else:
        reason = check_mcp(tool_input)
    return block(reason) if reason else (0, "")


def block(reason: str) -> tuple[int, str]:
    return 2, f"Blocked by Kestrel's guard ({reason}): {EXPLAIN[reason]}. Do not try another way; tell the user."


def project_dir() -> str:
    """Where the session started: CLAUDE_PROJECT_DIR, else the folder above this hooks/ folder."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    """What the process exits with. Fail closed: whatever went wrong, the call does not run."""
    try:
        code, message = decide(sys.stdin.buffer.read(), project_dir())
    except BaseException:
        code, message = block("guard_error")
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(entry())
