"""PreToolUse hook of the kestrel code base: the second line behind the permission rules. It lets through only the few
shell commands this project runs, spelt the plain way, and blocks everything else, including what it cannot read.
Standard library only.

Claude Code runs it before every Edit, Write, MultiEdit, NotebookEdit, Bash and PowerShell call, and before MCP tools
(`.claude/settings.json`; started with `python -I`, so a PYTHONPATH or a shim `json.py` set by a settings `env` block
cannot replace the standard library under it), with the call as JSON on stdin: {"tool_name": "Bash", "tool_input": {"command": ...},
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
    2. the first word is one of git, uv, cat, grep, head, tail, wc, echo, ls, pwd, mkdir, claude (`--version` only),
       spelt exactly so: no `env`, `bash -c`, path, assignment or wrapper in front;
    3. git: status, diff, log, show, rev-parse, ls-files, blame, grep, branch (to list), remote -v, fetch, pull
       --rebase, checkout -b / switch -c <new branch>, add, `commit -m`, and `push [-u] <remote> <branch>`, nothing
       before the subcommand (no -c, -C, --git-dir), no --output, --ext-diff or --textconv (or an abbreviation of
       them); uv: `sync`, `run pytest` with a short list of options, or `run python -m kestrel.gen_schemas`;
    4. a word that names kestrel/generated, .claude, hooks or .git may only be read (cat, grep, head, ls, git
       status/diff/log/show); `git add` and `git commit` may stage a regenerated kestrel/generated file, which
       changes nothing in it. A commit message is text, not a path, and so is the pattern of a grep: the words
       `push --force` or `alias.` inside them are not a force push.

    reason            blocked
    ----------------  -----------------------------------------------------------------------------------------
    generated_path    Edit, Write, MultiEdit or NotebookEdit on a path under kestrel/generated/, however it is
                      spelt: ./, .., backslashes, any case, absolute, fullwidth, zero-width, a trailing dot,
                      \\\\?\\ , a symlink, a stream name
    generated_write   a shell command that names kestrel/generated and is not a plain read
    protected_path    the same for .claude/ (the settings, the rules, the skills), hooks/ (this guard), the whole of
                      .git/ (config, hooks, attributes: a `core.fsmonitor` line runs a program on the next
                      `git status`), .gitattributes, .gitmodules and the user's own ~/.claude/ (or
                      CLAUDE_CONFIG_DIR): Claude does not rewrite its own lock. CLAUDE.md, ci/ and the rest stay
                      editable. A person edits .claude/ in an editor, outside Claude Code
    network_path      a write to a UNC or network path (\\\\host\\share, \\\\?\\UNC\\..., \\\\wsl$\\...): the same
                      folder can be reached by a name the guard cannot map back to the project
    force_push        a `push` next to -f, --force..., --mirror (any abbreviation), a +refspec, behind anything
    git_alias         `alias.`, `--config-env` or `GIT_CONFIG` anywhere: an alias can push without the word push
    shell_fills_in    an unquoted or double-quoted $ or backtick: the shell fills it in after the guard looked
    unsafe_construct  any other unquoted shell character, or a character the guard does not read
    unparseable       a quote that never closes
    not_allowed       a first word, subcommand or option outside the lists above
    bad_input         stdin not UTF-8 JSON, not an object, no string tool_name; a write without a string path;
                      a shell call without a string command
    guard_error       any exception in the hook (BaseException included)

    mcp_not_allowed   an MCP tool that is not in ALLOWED_MCP, whatever it is given. A deny-list of argument names
                      (`command`, `path`) misses `code`, `input`, `args`, `force: true`: only a tool known to be
                      read-only runs, and even then a string naming a protected place is a block

Relative paths are read from the project AND from the `cwd` of the call. `/c/...` and `/mnt/c/...` are also read as
`C:/...`. Tools that cannot write (Read, Grep, Glob) are not this hook's job.

Not covered, said plainly: a program the allowlist lets run can itself write (a test that opens a file), a secret
read with `cat .env` is not blocked, and a developer can delete the hook in a commit. The sandbox (macOS, Linux,
WSL 2) and managed settings are the next layers (ADR-006).

Windows paths: the hook may be run by a Windows Claude Code whose Git Bash passes `/c/Users/...`; both readings are checked.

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
# the read-only tools of the maintenance server (lab 2): any other MCP tool is refused, whatever its arguments are called
ALLOWED_MCP = {"mcp__kestrel-maintenance__find_open_repairs_for_tenant", "mcp__kestrel-maintenance__get_repair_by_reference",
               "mcp__kestrel-maintenance__find_contractor"}
UNSAFE = set("#{}();|&<>*?[]!@,") | set("\\")  # `$` and the backtick have their own reason; `~` has its own rule
LIVE_IN_DOUBLE_QUOTES = set("$`\\")
LOOK_ALIKE_QUOTES = set("\u2018\u2019\u201a\u201b\u201c\u201d\u201e")  # PowerShell reads these as quote characters
TOKEN = re.compile(r"[^\s'\"]+")
ALIAS = re.compile(r"alias\.|--config-env|git_config")
FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes", "--mirror")
OPTION = re.compile(r"-{1,2}[A-Za-z0-9][A-Za-z0-9=,.:/_%+-]*")
REMOTE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
GIT_READS = {"status", "diff", "log", "show", "rev-parse", "ls-files", "blame", "grep"}
TEXT_OPTION = re.compile(r"--(?:format|pretty|grep|author|since|until)=.*", re.DOTALL)  # the value is text, quoted or not
BRANCH_LISTING = {"-a", "-r", "-v", "-vv", "--list", "--show-current", "--all", "--remotes"}
NO_OPEN_IN_PAGER = ("--open-files-in-pager",)  # `git grep -O<cmd>` runs a program
NEVER_ON_GIT = ("--output", "--ext-diff", "--textconv")  # an option that writes a file or runs a program
READERS = {"cat", "grep", "head", "tail", "wc", "echo", "ls", "pwd"}
PYTEST_FLAGS = {"-q", "-qq", "-v", "-vv", "-x", "-s", "--lf", "--ff", "--co", "--collect-only"}
PYTEST_SHORT = re.compile(r"-[qvxsl]+")  # -xvs
PYTEST_NUMBERED = re.compile(r"--(?:maxfail|durations)=\d+")
PYTEST_WITH_VALUE = {"-k", "-m", "-W"}  # -W: a warnings filter, text
PYTEST_PLUGIN_OFF = re.compile(r"no:[A-Za-z0-9_]+")  # -p no:randomly, -p no:cacheprovider; -p evil loads code
PYTEST_TB = {"--tb=short", "--tb=long", "--tb=line", "--tb=no", "--tb=auto", "--tb=native"}

EXPLAIN = {
    "generated_path": "kestrel/generated/ is written by `python -m kestrel.gen_schemas` from kestrel/catalogue.py; "
                      "change the catalogue and run the generator",
    "generated_write": "this command names kestrel/generated/ and is not a plain read; change kestrel/catalogue.py "
                       "and run `uv run python -m kestrel.gen_schemas`",
    "protected_path": "the settings and skills (.claude/), the hooks (hooks/), .git/ and the user's own Claude "
                      "configuration are changed by a person, in an editor, not by Claude Code",
    "network_path": "a network (UNC) path can reach the project under a name the guard cannot map back to it",
    "mcp_not_allowed": "this MCP tool is not on the guard's list of read-only tools",
    "force_push": "a force push rewrites history other people have; a person does it, outside Claude Code",
    "git_alias": "a git alias or a git configuration given on the command line can hide a force push",
    "shell_fills_in": "a variable or a substitution is filled in by the shell after the guard looked",
    "unsafe_construct": "the command uses a shell character the guard does not read; send one plain command",
    "unparseable": "a quote in the command never closes",
    "not_allowed": "only git (status, diff, log, show, add, commit -m, push <remote> <branch>, and the read or "
                   "branch commands of the docstring), uv sync, uv run pytest, uv run python -m kestrel.gen_schemas, "
                   "cat, grep, head, tail, wc, echo, ls, pwd and mkdir are allowed here",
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
    if ".claude" in parts or parts[:1] == ["hooks"] or ".git" in parts or parts[-1:] in ([".gitattributes"], [".gitmodules"]):
        return "protected_path"  # all of .git/: config (core.fsmonitor), hooks, info/attributes run programs
    if not anchored and "hooks" in parts:
        return "protected_path"
    return None


def _drive_path(text: str) -> str | None:
    """`C:/x` for the POSIX spellings of a Windows drive (`/c/x`, `/mnt/c/x`, `/cygdrive/c/x`), else None."""
    match = re.fullmatch(r"/(?:mnt/|cygdrive/)?([a-z])(?:/(.*))?", text, re.IGNORECASE)
    return f"{match[1]}:/{match[2] or ''}" if match else None


def _is_network(path: str) -> bool:
    """A UNC path, `\\\\?\\UNC\\...`, `\\\\wsl$\\...`: `//` that is not the extended-length form of a drive path."""
    flat = "".join(ch for ch in unicodedata.normalize("NFKC", path) if unicodedata.category(ch) != "Cf").replace("\\", "/")
    return flat.startswith("//") and not re.match(r"//[?.]/[A-Za-z]:(/|$)", flat)


def _user_roots() -> list[list[str]]:
    """The user's own Claude Code configuration: ~/.claude, ~/.claude.json and CLAUDE_CONFIG_DIR."""
    found = [os.path.expanduser("~/.claude"), os.path.expanduser("~/.claude.json"), os.environ.get("CLAUDE_CONFIG_DIR", "")]
    return [_segments(clean(os.path.realpath(path))) for path in found if path]


def check_path(path: object, project_dir: str, cwd: object = None) -> str | None:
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


def plain_options(args: list[str], git: bool = False) -> bool:
    """Every option is spelt plainly; for git, `--format=%h %s` (text after the =) is plain too."""
    return all(arg == "--" or OPTION.fullmatch(arg) or (git and TEXT_OPTION.fullmatch(arg))
               for arg in args if arg.startswith("-"))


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


def _flat(word: str) -> str:
    return unicodedata.normalize("NFKC", word).casefold()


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


def check_mcp(tool: str, tool_input: dict) -> str | None:
    """Only a tool known to be read-only runs, and a string it is given that names a protected place is a block, under
    whatever key it sits (a list of key names would miss `name`, `folder`, `location`)."""
    if tool not in ALLOWED_MCP:
        return "mcp_not_allowed"
    for _, value in values(tool_input):
        for word in value.split() or [value]:
            if _is_network(word):
                return "network_path"
            if reason := path_reason(_segments(clean(word)), anchored=True):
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
        reason = check_path(tool_input.get(WRITE_TOOLS[tool]), project_dir, call.get("cwd"))
    else:
        reason = check_mcp(tool, tool_input)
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
