"""The PreToolUse hook Verdanne deploys in managed settings: an ALLOWLIST. A tool call runs only if the hook fully
understands it and none of its paths is at or under data/phi. Anything else is refused, including what it cannot read.

On 22 February a pilot session read a PHI extract: the only control was a CLAUDE.md line, "never read data/phi",
and it was gone after compaction. A line in a prompt is a request to the model; a hook runs before the tool,
whatever the model remembers. The managed deny rules `Read(//**/data/phi/**)` and `Edit(//**/data/phi/**)` stay the
first control; this hook is the second, for the spellings and the shell commands a path rule does not see.

Why an allowlist. A first version of this hook looked for the words `phi` and `data/phi` in the command after
`shlex.split`: a deny-list of spellings. The shell has more ways to build a path than any parser lists
(`cat data/{phi,x}/f`, `x=ph; cat data/${x}i/x`, `cat $(printf 'da%sa' t)/ph$(echo i)/x`, `bash -c`, `find -exec cat`,
`grep -r`, `tar`, `cp -r`, `git grep`, PowerShell `gc ('data\\'+'phi\\x')`, ``gc data\\ph`i\\x``, `gci -Recurse`). This
hook turns it round: a Bash or PowerShell call runs only if EVERY line holds, and any construct the hook does not
fully understand is a refusal, not a pass.

    1. no unquoted shell character at all: # $ ` { } ( ) ; | & < > ~ * ? [ ] ! @ , a newline, any non-ASCII or
       control character, and (Bash) a backslash; inside quotes, the characters that stay live there ($, the
       backtick, and in Bash the backslash). Quotes must pair. Reason `unsafe_construct`.
    2. the first word is a command on the allowlist, spelt exactly so, with no path, wrapper or assignment:
       Bash: git, ls, pwd, cat, head, tail, wc, echo, python, uv. PowerShell: the same plus Get-Content,
       Get-ChildItem, Get-Location, Write-Output and their usual aliases. Reason `command_not_allowed`.
    3. its options are on the command's own short list: no `-R`, `-Recurse`, `--recursive`, `-c`, `-exec`, `-e`,
       and git only status, log, diff (names and stats only), add, commit -m. Reason `command_not_allowed`.
    4. every other word, read as a path against the event's `cwd` (not the project root), is not at or under a PHI
       root, does not glob into one (`data/p*i`), is not a search from a directory above one (`data`), and is not a
       network path, a `/proc` path, an 8.3 short name (`PHI~1`) or an alternate data stream. Reason `phi_path_blocked`.

File tools (Read, Edit, Write, MultiEdit, NotebookEdit, Grep, Glob) get the same path check on their path fields,
resolved against `cwd`. WebFetch only for an http(s) URL. A few tools that touch no file (TodoWrite, AskUserQuestion,
Skill, WebSearch, subagents...) pass. EVERY OTHER tool is refused (`tool_not_allowed`): an MCP tool
(`mcp__<server>__<tool>`, even one that reads a file), REPL, LSP, NotebookRead, LS, an unknown future tool. Refusing
an MCP tool is a policy: add a server's tools to `ALLOWED_TOOLS` once its inputs have been reviewed.

Claude Code sends the tool call as JSON on stdin (`tool_name`, `tool_input`, `cwd`, ...). Exit code 2 blocks the
call and shows stderr to Claude. Any other failure (exit 1, a crash, a timeout) is a NON-blocking error: the call
goes ahead, unless the hook is registered with `"onFailure": "block"` (Claude Code 2.1.295 and later; hooks
reference, 17 Dec 2026). So the hook fails closed twice: `main` turns EVERY exception (BaseException included: a
`\\\\?\\` path, a surrogate, a JSON nested too deep) into exit 2, and the registration says `"onFailure": "block"`.

    input                                                         exit  stderr reason
    ------------------------------------------------------------  ----  ---------------------
    a file tool whose path, made canonical against `cwd`, is at    2     phi_path_blocked
    or under a PHI root (case, ./, .., backslashes, //, \\\\?\\,
    /c/ and /mnt/c/ prefixes, full-width or zero-width characters,
    trailing dots and spaces, any alternate stream, a link that
    resolves there); a glob that names the root's segments
    (data/p*i, data/*/x, data/**); a search from `data`
    a shell command with such a path or a `phi` segment            2     phi_path_blocked
    a shell construct, command or option off the allowlist         2     unsafe_construct,
                                                                         command_not_allowed
    a tool off the allowlist                                       2     tool_not_allowed
    input this hook cannot read, any exception                     2     hook_input_unreadable
    a call that passes every check                                 0     -

Out of reach, by design: a search from the project root or above by Claude's own Grep and Glob tools
(`**/*.txt`: the managed Read deny rule covers them on a best-effort basis, and blocking them here would block every
search), and a program the allowlist lets run that opens files itself (a test that reads data/phi). The rest is the
machine's job: no PHI extract on a developer machine, or a sandbox that denies the path.

Standard library only: the file is deployed alone, to a directory only an administrator can write to.
"""

import fnmatch
import json
import os
import posixpath
import re
import sys
import unicodedata
from dataclasses import dataclass

PHI_ROOTS = ("data/phi",)  # the same as Config.phi_paths, kept here so that the file runs alone
# Where each built-in tool names a path (tools reference, 17 Dec 2026); the first field is required.
PATH_FIELDS = {"Read": ("file_path",), "Edit": ("file_path",), "Write": ("file_path",), "MultiEdit": ("file_path",),
               "NotebookEdit": ("notebook_path",), "Grep": ("path", "glob"), "Glob": ("pattern", "path")}
OPTIONAL_FIELDS = {"Grep": {"path", "glob"}, "Glob": {"path"}}
SHELL_TOOLS = ("Bash", "PowerShell")
# Tools that touch no file and no network by themselves. Anything not here, not a file tool and not a shell tool is
# refused; add an MCP tool name here only after its inputs were reviewed.
ALLOWED_TOOLS = {"TodoWrite", "Task", "Agent", "AskUserQuestion", "ExitPlanMode", "EnterPlanMode", "WebSearch",
                 "Skill", "TaskOutput", "TaskStop", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch"}
WINDOWS_PREFIXES = ("//?/", "//./", "/??/")
GLOB_CHARS = re.compile(r"[*?\[]")
LIVE_IN_DOUBLE_QUOTES = {"bash": set("$`\\"), "powershell": set("$`")}
UNSAFE = {"bash": set("#{}();|&<>~*?[]!@,\\"), "powershell": set("#{}();|&<>~*?[]!@,")}
LOOK_ALIKE_QUOTES = set("\u2018\u2019\u201a\u201b\u201c\u201d\u201e")  # PowerShell reads these as quote characters
SHORT_NAME = re.compile(r"~\d")  # Windows 8.3 short names: PHI~1 is phi


@dataclass(frozen=True)
class GuardDecision:
    block: bool
    reason: str | None = None
    path: str | None = None


def _text(raw: str) -> str:
    """Unicode compatibility form, invisible characters removed, one kind of slash."""
    text = unicodedata.normalize("NFKC", raw)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return text.replace("\\", "/")


def _absolute(raw: str, base: str) -> str:
    """The path with `base` (the event's cwd) in front when it is relative. ValueError for a path nobody should
    name from a hook: a network share, another process's /proc entry."""
    text = _text(raw).strip()
    if text.casefold().startswith("file://"):
        text = text[7:]
    for prefix in WINDOWS_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):]
            if text.casefold().startswith("unc/"):
                raise ValueError("network_path")
            break
    else:
        if text.startswith("//"):
            raise ValueError("network_path")  # //host/share, //localhost/c$/...
    if text.startswith("/proc/self/cwd"):
        text = _text(base) + text[len("/proc/self/cwd"):]
    elif text.startswith("/proc/"):
        raise ValueError("proc_path")
    drive = re.match(r"^/(?:(?:mnt|cygdrive)/)?([a-zA-Z])(/|$)", text)  # Git Bash /c/, WSL /mnt/c/, Cygwin
    if drive:
        text = f"{drive.group(1)}:/{text[drive.end():]}"
    if text.startswith("~"):
        text = os.path.expanduser(text).replace("\\", "/")
    if not (text.startswith("/") or re.match(r"^[a-zA-Z]:/", text)):
        text = f"{_text(base).rstrip('/')}/{text}"
    return text


def _fold(path: str) -> str:
    """Case folded (Windows and macOS compare names that way); Windows ignores trailing dots and spaces in a name,
    and `name:stream` or `name::$DATA` is a stream of the same file."""
    segments = path.split("/")
    out = []
    for index, segment in enumerate(segments):
        segment = segment.casefold()
        if not (index == 0 and re.fullmatch(r"[a-z]:", segment)):
            segment = segment.split(":", 1)[0]
        out.append(segment.rstrip(". "))
    return "/".join(out)


def canonical(raw: object, base: str) -> str | None:
    """The absolute, case-folded POSIX form of a path, where the filesystem would resolve it; None if unreadable."""
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw or not isinstance(base, str):
        return None
    try:
        absolute = _absolute(raw, base).split("/")
        # A stream (`x:flux`, `x::$DATA`) is the same file: cut it before the file system sees it (Windows'
        # realpath turns `dir/x:flux` into `x:flux`).
        absolute = [part if index == 0 and re.fullmatch(r"[a-zA-Z]:", part) else part.split(":", 1)[0]
                    for index, part in enumerate(absolute)]
        text = os.path.realpath("/".join(absolute)).replace("\\", "/")  # a link, a junction, a short name
    except (ValueError, OSError):
        return None
    return _fold(posixpath.normpath(text))


def _roots() -> list[list[str]]:
    return [[part for part in root.casefold().split("/") if part] for root in PHI_ROOTS]


def under_root(path: str | None, project_dir: object = None) -> bool:
    """At or under a PHI root, wherever the project is: `data/phi` as consecutive segments anywhere in the path. A
    PHI folder in another checkout counts too (the managed deny rule is `//**/data/phi/**`)."""
    if path is None:
        return False
    parts = [part for part in path.split("/") if part]
    return any(parts[i:i + len(root)] == root for root in _roots() for i in range(len(parts) - len(root) + 1))


def above_root(path: str | None, project_dir: object = None) -> bool:
    """`data`: a directory that holds a PHI root; a search from there walks into it."""
    if path is None:
        return False
    parts = [part for part in path.split("/") if part]
    return bool(parts) and any(parts[-1] in root[:-1] for root in _roots())


def glob_names_root(pattern: object, base: str) -> bool:
    """`data/p*i/x`, `DATA/*/x`, `data/**`, `**/phi/x`: a glob whose consecutive segments can match a PHI root's.
    A glob that never names both (`**/*.txt`) does not count: see the module text."""
    if not isinstance(pattern, str) or not GLOB_CHARS.search(pattern):
        return False
    segments = [s for s in _text(pattern).strip().split("/") if s not in ("", ".")]
    first = next((i for i, segment in enumerate(segments) if GLOB_CHARS.search(segment)), len(segments))
    prefix = "/".join(segments[:first])
    lead = ("/" if _text(pattern).strip().startswith("/") else "") + prefix
    fixed = canonical(lead or ".", base) or ""  # the part without a wildcard, resolved against cwd
    parts = [part for part in fixed.split("/") if part] + [_fold(segment) for segment in segments[first:]]
    return any(all(fnmatch.fnmatchcase(root[k], parts[i + k]) for k in range(len(root)))
               for root in _roots() for i in range(len(parts) - len(root) + 1))


class Refused(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def split(command: str, shell: str) -> list[str]:
    """The words of ONE plain command, quotes removed. Raises Refused for anything else: an unquoted shell
    character, a character it does not read, an unclosed quote."""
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
            if ch in LIVE_IN_DOUBLE_QUOTES[shell]:
                raise Refused("unsafe_construct")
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
        elif ch in "$`" or ch in UNSAFE[shell] or not (ch.isascii() and ch.isprintable()):
            raise Refused("unsafe_construct")  # also an unquoted newline or carriage return
        else:
            word.append(ch)
            started = True
    if quote:
        raise Refused("unsafe_construct")
    if started:
        words.append("".join(word))
    return words


# --- the allowlist: what the lab's sessions run, and the options of each ---

READERS = {"cat", "head", "tail", "wc"}
PYTEST_FLAGS = {"-q", "-qq", "-v", "-vv", "-x", "-s", "--lf", "--ff", "--co", "--collect-only"}
GIT_FLAGS = {"diff": {"--stat", "--name-only", "--name-status", "--cached", "--staged"},
             "log": {"--oneline", "--graph", "--decorate", "--stat", "--name-only", "--name-status"}}
PS_COMMANDS = {  # name (case-folded) -> (kind, options that take a value, options without)
    "get-content": ("reader", {"-path", "-literalpath", "-totalcount", "-head", "-tail"}, {"-raw"}),
    "gc": ("reader", {"-path", "-literalpath", "-totalcount", "-head", "-tail"}, {"-raw"}),
    "cat": ("reader", {"-path", "-literalpath", "-totalcount", "-head", "-tail"}, {"-raw"}),
    "type": ("reader", {"-path", "-literalpath", "-totalcount", "-head", "-tail"}, {"-raw"}),
    "get-childitem": ("lister", {"-path", "-literalpath"}, {"-name", "-file", "-directory"}),
    "gci": ("lister", {"-path", "-literalpath"}, {"-name", "-file", "-directory"}),
    "ls": ("lister", {"-path", "-literalpath"}, {"-name", "-file", "-directory"}),
    "dir": ("lister", {"-path", "-literalpath"}, {"-name", "-file", "-directory"}),
    "get-location": ("plain", set(), set()), "pwd": ("plain", set(), set()), "gl": ("plain", set(), set()),
    "write-output": ("plain", set(), set()), "echo": ("plain", set(), set()),
}


def _check_git(args: list[str]) -> str | None:
    if not args or args[0] not in ("status", "log", "diff", "add", "commit"):
        return "command_not_allowed"  # nothing before the subcommand: -c, -C, --git-dir, --config-env
    sub, rest = args[0], args[1:]
    if sub == "status":
        return None if all(a in ("-s", "--short", "--branch", "-b") or not a.startswith("-") for a in rest) \
            else "command_not_allowed"
    if sub in GIT_FLAGS:
        for a in rest:
            if a.startswith("-") and a not in ("--", "-n") and a not in GIT_FLAGS[sub] and not re.fullmatch(r"-n?\d+", a):
                return "command_not_allowed"  # -p, -U, --output, --ext-diff, --format, -S, -G...
        if sub == "diff" and not any(a in ("--stat", "--name-only", "--name-status") for a in rest):
            return "command_not_allowed"  # a plain `git diff` prints the content of the changed files
        return None
    if sub == "add":
        return None if all(a == "-u" or not a.startswith("-") for a in rest) else "command_not_allowed"
    follows = False  # commit -m MESSAGE, or -am MESSAGE, and paths
    for a in rest:
        if follows:
            follows = False
        elif a in ("-m", "-am"):
            follows = True
        elif a.startswith("-") and a != "-a":
            return "command_not_allowed"
    return "command_not_allowed" if follows or not any(a in ("-m", "-am") for a in rest) else None


def _check_python(program: str, args: list[str]) -> str | None:
    if program == "uv":
        if args[:2] != ["run", "pytest"]:
            return "command_not_allowed"  # also uv --directory, uv run python -c
        args = args[2:]
    elif args[:2] == ["-m", "verdanne"]:
        return None if all(not a.startswith("-") for a in args[2:]) else "command_not_allowed"
    elif args[:2] == ["-m", "pytest"]:
        args = args[2:]
    else:
        return "command_not_allowed"  # python -c, python script.py, python -m anything else
    index = 0
    while index < len(args):
        a = args[index]
        if a in ("-k", "-m") and index + 1 < len(args):
            index += 2
        elif a == "-p" and args[index + 1:index + 2] == ["no:randomly"]:
            index += 2
        elif a in PYTEST_FLAGS or re.fullmatch(r"--tb=(short|long|line|no|auto|native)", a) \
                or re.fullmatch(r"-r[A-Za-z]+", a) or not a.startswith("-"):
            index += 1
        else:
            return "command_not_allowed"  # --junitxml, -o, -c, --rootdir, -p evil...: writes a file or loads code
    return None


def _check_bash(words: list[str]) -> str | None:
    program, args = words[0], words[1:]
    if program == "git":
        return _check_git(args)
    if program in ("python", "python3", "uv"):
        return _check_python(program, args)
    if program == "pwd":
        return None if not args else "command_not_allowed"
    if program == "echo":
        return None
    if program == "ls" or program in READERS:
        index = 0
        while index < len(args):
            a = args[index]
            if a in ("-n", "-c") and program in ("head", "tail") and re.fullmatch(r"\d+", (args[index + 1:index + 2] or [""])[0]):
                index += 2
                continue
            if a.startswith("-") and a != "--" and a != "-":
                if not re.fullmatch(r"-[A-Za-z]+", a) or (program == "ls" and "R" in a):
                    return "command_not_allowed"  # --recursive, ls -R
            index += 1
        return None
    return "command_not_allowed"  # any other first word: a wrapper, an interpreter, a path, a keyword


def _check_powershell(words: list[str]) -> str | None:
    program, args = words[0].casefold(), words[1:]
    if program in ("git", "python", "python3", "uv"):
        return _check_git(args) if program == "git" else _check_python(program, args)
    if program not in PS_COMMANDS:
        return "command_not_allowed"
    kind, with_value, flags = PS_COMMANDS[program]
    index = 0
    while index < len(args):
        a = args[index].casefold()
        if a.startswith("-") and not re.fullmatch(r"-\d+", a):
            if a in with_value and index + 1 < len(args):
                index += 2
                continue
            if a not in flags:
                return "command_not_allowed"  # -Recurse and every abbreviation of it, -Include, -Stream...
        index += 1
    return None


def _path_problem(word: str, base: str) -> bool:
    """Is this word, read as a path from `base`, one this hook must not let a command reach?"""
    text = _text(word)
    if not text.strip():
        return False
    if SHORT_NAME.search(text):
        return True
    pieces = [text] + [piece for piece in re.split(r"[=:,;|&<>()`]", text) if piece and piece != text]
    for piece in pieces:
        path = canonical(piece, base)
        if path is None and piece.strip():
            return True  # a path nobody can resolve (network share, /proc entry) is not a safe path
        if under_root(path) or above_root(path) or glob_names_root(piece, base):
            return True
        if any(_fold(segment) in {root.split("/")[-1] for root in PHI_ROOTS} for segment in piece.split("/")):
            return True  # `cd data && cat phi/x`
    return False


def _decide_shell(tool: str, command: object, base: str) -> GuardDecision:
    if not isinstance(command, str):
        return GuardDecision(True, "hook_input_unreadable")
    shell = "bash" if tool == "Bash" else "powershell"
    try:
        words = split(command, shell)
    except Refused as refused:
        return GuardDecision(True, refused.reason)
    if not words:
        return GuardDecision(True, "command_not_allowed")
    if under_root(canonical(base, base)):
        return GuardDecision(True, "phi_path_blocked", base)  # a shell that runs inside the PHI folder: `ls`, `cat x`
    for word in words[1:]:
        if _path_problem(word, base):
            return GuardDecision(True, "phi_path_blocked", word)
    problem = _check_bash(words) if shell == "bash" else _check_powershell(words)
    return GuardDecision(True, problem) if problem else GuardDecision(False)


def decide(event: object, project_dir: object = None) -> GuardDecision:
    if not isinstance(event, dict):
        return GuardDecision(True, "hook_input_unreadable")
    cwd = event.get("cwd")
    base = cwd if isinstance(cwd, str) and cwd.strip() else project_dir
    tool, tool_input = event.get("tool_name"), event.get("tool_input")
    if not isinstance(base, str) or not base.strip() or not isinstance(tool, str) or not isinstance(tool_input, dict):
        return GuardDecision(True, "hook_input_unreadable")

    if tool in SHELL_TOOLS:
        return _decide_shell(tool, tool_input.get("command"), base)
    if tool == "WebFetch":
        url = tool_input.get("url")
        if isinstance(url, str) and re.match(r"https?://", _text(url).strip().casefold()):
            return GuardDecision(False)
        return GuardDecision(True, "tool_not_allowed")  # file://, a bare path, nothing
    if tool in ALLOWED_TOOLS:
        return GuardDecision(False)
    if tool not in PATH_FIELDS:
        return GuardDecision(True, "tool_not_allowed")  # an MCP tool, REPL, LSP, NotebookRead, LS, a new tool

    for field in PATH_FIELDS[tool]:
        value = tool_input.get(field)
        if value is None and field in OPTIONAL_FIELDS.get(tool, set()):
            if field == "path" and above_root(canonical(base, base)):
                return GuardDecision(True, "phi_path_blocked", base)  # a search that starts in `data`
            if field == "path" and under_root(canonical(base, base)):
                return GuardDecision(True, "phi_path_blocked", base)
            continue
        path = canonical(value, base)
        if path is None:
            return GuardDecision(True, "hook_input_unreadable")
        searches_into = field == "path" and tool in OPTIONAL_FIELDS and above_root(path)
        if under_root(path) or searches_into or glob_names_root(value, base) or SHORT_NAME.search(_text(value)):
            return GuardDecision(True, "phi_path_blocked", value)
    return GuardDecision(False)


def _read_event(stdin) -> object:
    raw = stdin.buffer.read() if hasattr(stdin, "buffer") else stdin.read()  # Claude Code sends UTF-8
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    return json.loads(text)


def main(stdin=None, stderr=None, environ=None) -> int:
    stdin, stderr = stdin or sys.stdin, stderr or sys.stderr
    environ = os.environ if environ is None else environ
    try:
        try:
            event = _read_event(stdin)
        except (ValueError, UnicodeDecodeError):
            event = None
        decision = decide(event, environ.get("CLAUDE_PROJECT_DIR"))
    except BaseException:  # fail closed: an exception (RecursionError, OSError on a odd path...) is a block
        decision = GuardDecision(True, "hook_input_unreadable")
    if decision.block:
        stderr.write(f"{decision.reason}: Verdanne's managed settings block this call. PHI stays out of Claude Code "
                     f"sessions; ask the Safety Desk team for a de-identified extract.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
