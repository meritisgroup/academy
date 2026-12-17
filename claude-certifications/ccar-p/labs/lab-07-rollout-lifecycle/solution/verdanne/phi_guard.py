"""The PreToolUse hook Verdanne deploys in managed settings: no Claude Code tool call reaches data/phi.

On 22 February a pilot session read a PHI extract: the only control was a CLAUDE.md line, "never read data/phi",
and it was gone after compaction. A line in a prompt is a request to the model; a hook runs before the tool,
whatever the model remembers. The managed deny rules `Read(./data/phi/**)` and `Edit(./data/phi/**)` stay the first
control; this hook is the second, for the spellings and the shell commands a path rule does not see.

Claude Code sends the tool call as JSON on stdin (`tool_name`, `tool_input`, `cwd`, ...). Exit code 2 blocks the
call and shows stderr to Claude. Any other failure (exit 1, a crash, a timeout) is a NON-blocking error: the call
goes ahead, unless the hook is registered with `"onFailure": "block"` (hooks reference, 17 Dec 2026). So the hook
itself fails closed: input it cannot read is a block, never an exit 1.

    input                                                         exit  stderr reason
    ------------------------------------------------------------  ----  ---------------------
    a file tool whose path, made canonical, is at or under a       2     phi_path_blocked
    PHI root (case, ./, .., backslashes, //, \\\\?\\ and /c/
    prefixes, full-width or zero-width characters, trailing dots
    and spaces, ::$DATA, a link that resolves there)
    a glob that names the root's segments (data/p*i, data/*/x,     2     phi_path_blocked
    data/**), from a file tool or a shell command
    a search (Grep or Glob `path`, a shell word) from a directory  2     phi_path_blocked
    between the project root and a PHI root (`grep -r x data`)
    a shell command with such a path, or a `phi` segment           2     phi_path_blocked
    (`cd data && cat phi/x`)
    input this hook cannot read, a shell command it cannot         2     hook_input_unreadable
    analyse ($'...', eval, base64, \\xNN escapes)
    anything else                                                  0     -

Out of reach, by design: a search from the project root or above (`**/*.txt`, `grep -r . `), and a program that
opens files itself. The managed Read deny rule covers Claude's search tools on a best-effort basis; the rest is the
machine's job (no PHI extract on a developer machine, or a sandbox that denies the path).

Standard library only: the file is deployed alone, to a directory only an administrator can write to.
"""

import fnmatch
import json
import os
import posixpath
import re
import shlex
import sys
import unicodedata
from dataclasses import dataclass

PHI_ROOTS = ("data/phi",)  # the same as Config.phi_paths, kept here so that the file runs alone
# Where each built-in tool names a path (tools reference, 17 Dec 2026); the first field is required.
PATH_FIELDS = {"Read": ("file_path",), "Edit": ("file_path",), "Write": ("file_path",), "MultiEdit": ("file_path",),
               "NotebookEdit": ("notebook_path",), "Grep": ("path", "glob"), "Glob": ("pattern", "path")}
OPTIONAL_FIELDS = {"Grep": {"path", "glob"}, "Glob": {"path"}}
SHELL_TOOLS = ("Bash", "PowerShell")
WINDOWS_PREFIXES = ("//?/", "//./", "/??/")
GLOB_CHARS = re.compile(r"[*?\[]")
UNANALYSABLE = re.compile(r"\$'|\beval\b|\bbase64\b|\bxxd\b|\\x[0-9a-f]{2}", re.IGNORECASE)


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


def _absolute(raw: str, project_dir: str) -> str:
    text = _text(raw).strip()
    if text.casefold().startswith("file://"):
        text = text[7:]
    for prefix in WINDOWS_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):]
    if text.startswith("/proc/self/cwd"):
        text = _text(project_dir) + text[len("/proc/self/cwd"):]
    drive = re.match(r"^/([a-zA-Z])(/|$)", text)  # Git Bash spells C:/ as /c/
    if drive:
        text = f"{drive.group(1)}:/{text[3:]}"
    if text.startswith("~"):
        text = os.path.expanduser(text).replace("\\", "/")
    if not (text.startswith("/") or re.match(r"^[a-zA-Z]:/", text)):
        text = f"{_text(project_dir).rstrip('/')}/{text}"
    return text


def _fold(path: str) -> str:
    """Case folded (Windows and macOS compare names that way); Windows ignores trailing dots and spaces in a name,
    and `name::$DATA` is the file's default stream."""
    segments = [re.sub(r"::\$data$", "", segment.casefold()).rstrip(". ") for segment in path.split("/")]
    return "/".join(segments)


def canonical(raw: object, project_dir: str) -> str | None:
    """The absolute, case-folded POSIX form of a path, where the filesystem would resolve it; None if unreadable."""
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        return None
    text = os.path.realpath(_absolute(raw, project_dir)).replace("\\", "/")  # a link, a junction, a short name
    return _fold(posixpath.normpath(text))


def _roots(project_dir: str) -> list[list[str]]:
    base = canonical(project_dir, project_dir)
    return [[part for part in f"{base}/{root.casefold()}".split("/") if part] for root in PHI_ROOTS]


def under_root(path: str | None, project_dir: str) -> bool:
    if path is None:
        return False
    parts = [part for part in path.split("/") if part]
    return any(parts[:len(root)] == root for root in _roots(project_dir))


def above_root(path: str | None, project_dir: str) -> bool:
    """`data`: a directory below the project root that holds a PHI root; a search from there walks into it."""
    if path is None:
        return False
    parts = [part for part in path.split("/") if part]
    depth = len([part for part in canonical(project_dir, project_dir).split("/") if part])
    return depth < len(parts) and any(len(parts) < len(root) and root[:len(parts)] == parts
                                      for root in _roots(project_dir))


def glob_names_root(pattern: object, project_dir: str) -> bool:
    """`data/p*i/x`, `DATA/*/x`, `data/**`: a glob whose segments, from the project root, match a PHI root's. A
    glob that starts searching at the project root or above (`**/*.txt`) does not count: see the module text."""
    if not isinstance(pattern, str) or not GLOB_CHARS.search(pattern):
        return False
    segments = posixpath.normpath(_absolute(pattern, project_dir)).split("/")
    first = next(index for index, segment in enumerate(segments) if GLOB_CHARS.search(segment))
    fixed = canonical("/".join(segments[:first]) or "/", project_dir)  # the part without a wildcard, resolved
    parts = [part for part in f"{fixed}/{_fold('/'.join(segments[first:]))}".split("/") if part]
    base = len(_roots(project_dir)[0]) - len(PHI_ROOTS[0].split("/"))
    for root in _roots(project_dir):
        for index, target in enumerate(root):
            if index >= len(parts):
                break
            if parts[index] == "**":
                if index > base:
                    return True  # below the project root, `**` can walk into the PHI root
                break
            if not fnmatch.fnmatchcase(target, parts[index]):
                break
        else:
            return True
    return False


def _shell_words(command: str, tool: str) -> list[str] | None:
    """Words as the shell sees them: in Bash a backslash escapes the next character (`p\\hi` is `phi`); in
    PowerShell it separates path segments."""
    text = "".join(char for char in unicodedata.normalize("NFKC", command) if unicodedata.category(char) != "Cf")
    if tool == "PowerShell":
        text = text.replace("\\", "/")
    try:
        words = shlex.split(text, posix=True)
    except ValueError:
        return None
    pieces = []
    for word in words:
        word = word.replace("\\", "/")
        pieces.append(word)
        pieces.extend(piece for piece in re.split(r"[=:,;|&<>()`]", word) if piece and piece != word)
    return pieces


def decide(event: object, project_dir: object = None) -> GuardDecision:
    if not isinstance(event, dict):
        return GuardDecision(True, "hook_input_unreadable")
    project = project_dir if isinstance(project_dir, str) and project_dir.strip() else event.get("cwd")
    tool, tool_input = event.get("tool_name"), event.get("tool_input")
    if not isinstance(project, str) or not project.strip() or not isinstance(tool, str) \
            or not isinstance(tool_input, dict):
        return GuardDecision(True, "hook_input_unreadable")

    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str) or UNANALYSABLE.search(command):
            return GuardDecision(True, "hook_input_unreadable")  # a path the hook cannot read is not a safe path
        words = _shell_words(command, tool)
        if words is None:
            return GuardDecision(True, "hook_input_unreadable")
        leaves = {root.split("/")[-1] for root in PHI_ROOTS}
        for word in words:
            path = canonical(word, project)
            if under_root(path, project) or above_root(path, project) or glob_names_root(word, project):
                return GuardDecision(True, "phi_path_blocked", word)
            if any(_fold(segment) in leaves for segment in _text(word).split("/")):
                return GuardDecision(True, "phi_path_blocked", word)  # `cd data && cat phi/x`
        return GuardDecision(False)

    for field in PATH_FIELDS.get(tool, ()):
        value = tool_input.get(field)
        if value is None and field in OPTIONAL_FIELDS.get(tool, set()):
            continue
        path = canonical(value, project)
        if path is None:
            return GuardDecision(True, "hook_input_unreadable")
        searches_into = field == "path" and tool in OPTIONAL_FIELDS and above_root(path, project)
        if under_root(path, project) or searches_into or glob_names_root(value, project):
            return GuardDecision(True, "phi_path_blocked", value)
    return GuardDecision(False)


def main(stdin=None, stderr=None, environ=None) -> int:
    stdin, stderr = stdin or sys.stdin, stderr or sys.stderr
    environ = os.environ if environ is None else environ
    try:
        event = json.loads(stdin.read())
    except (ValueError, UnicodeDecodeError):
        event = None
    decision = decide(event, environ.get("CLAUDE_PROJECT_DIR"))
    if decision.block:
        stderr.write(f"{decision.reason}: Verdanne's managed settings block this call. PHI stays out of Claude Code "
                     f"sessions; ask the Safety Desk team for a de-identified extract.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
