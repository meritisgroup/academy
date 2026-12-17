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
    raise NotImplementedError("step 3: a write tool's path under kestrel/generated/, .claude/ or hooks/, however it is spelt")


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
    raise NotImplementedError("step 3: the words of one plain command; Refused for any shell construct you do not read")


def check_git(args: list[str]) -> tuple[str | None, list[str]]:
    """(reason or None, the words that are paths): commit messages are text and are left out of the second."""
    raise NotImplementedError("step 3: (reason or None, the words that are paths) for the words after git")


def check_uv(args: list[str]) -> str | None:
    raise NotImplementedError("step 3: only uv run pytest with plain options, or the generator")


def check_reader(args: list[str]) -> str | None:
    return None if plain_options(args) else "not_allowed"


def check(command: str) -> str | None:
    """The reason to block a shell command, or None."""
    raise NotImplementedError("step 3: the reason a shell command is blocked, or None")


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
    raise NotImplementedError("step 3: an MCP tool is judged by what it is given")


def decide(raw: bytes, project_dir: str) -> tuple[int, str]:
    """(exit code, message for stderr) for one PreToolUse payload."""
    raise NotImplementedError("step 3: (2, block(reason)[1]) or (0, ''); fail closed on what you cannot read")


def block(reason: str) -> tuple[int, str]:
    return 2, f"Blocked by Kestrel's guard ({reason}): {EXPLAIN[reason]}. Do not try another way; tell the user."


def project_dir() -> str:
    """Where the session started: CLAUDE_PROJECT_DIR, else the folder above this hooks/ folder."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def entry() -> int:
    """What the process exits with. Fail closed: whatever went wrong, the call does not run."""
    raise NotImplementedError("step 3: read stdin, print the message to stderr, return the code; an exception must block")

if __name__ == "__main__":
    sys.exit(entry())
