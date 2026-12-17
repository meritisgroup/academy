"""PreToolUse hook of the kestrel code base: no write to kestrel/generated/, no force push. Standard library only.

Claude Code runs it before every Edit, Write and Bash call (`.claude/settings.json`), with the call as JSON on stdin:
{"tool_name": "Edit", "tool_input": {"file_path": "/abs/path", ...}, "cwd": ..., "hook_event_name": "PreToolUse"}.
Exit 2 blocks the call, and stderr goes back to Claude as the reason. Exit 0 hands the call to the permission rules.
Any other exit code is a non-blocking error: the call RUNS, unless the hook is registered with "onFailure": "block"
(Claude Code 2.1.295+). This file fails closed on its own as well: whatever it cannot read, it blocks.

    reason            blocked                                              why a deny rule is not enough
    ----------------  ---------------------------------------------------  -------------------------------------------
    generated_path    Edit, Write, MultiEdit or NotebookEdit on a path      the deny rule is the first line; the hook
                      under kestrel/generated/, however it is spelt: ./,    also resolves symlinks and case, and holds
                      .., backslashes, any case, absolute, fullwidth        if someone deletes the rule
    generated_write   a Bash command line that names kestrel/generated     Edit rules reach only redirections and the
                      (or cd's into kestrel, then names generated/) and    file commands Claude Code recognises; not
                      has any command that can write: a redirect, sed,     python -c "open(...)", cp, bash -c "..."
                      tee, cp, python, bash -c ... Reading (cat, grep,
                      head, ls, git diff...) stays allowed
    shell_fills_in    a writing command line that names kestrel and        the shell fills the path in after the hook
                      holds a $ or a backtick; a git command with one      looked
    force_push        git push with -f (also -uf), --force,                Bash(git push --force *) misses
                      --force-with-lease, --force-if-includes, --mirror,   `git -C . push -f`, `env git push -f`,
                      or a +refspec, behind any wrapper or bash -c         `git push origin main --force`
    git_alias         git -c alias.x=... or --config-env                   an alias can push without the word push
    unparseable       a command line shlex cannot split                    a guard that cannot read a command blocks it
    bad_input         stdin empty, not UTF-8 JSON, not an object; no
                      string tool_name; a write without a string path; a
                      Bash call without a string command
    guard_error       any exception in the hook                            a Python traceback exits 1: fails OPEN

To change a generated file: change kestrel/catalogue.py and run `python -m kestrel.gen_schemas` (it names no path).
"""

import json
import os
import posixpath
import re
import shlex
import sys
import unicodedata
from fnmatch import fnmatchcase as fnmatch  # the same on every OS: clean() folds case

GENERATED = ("kestrel", "generated")
WRITE_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
READ_ONLY = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ls", "wc", "diff", "file", "stat",
             "nl", "cd", "pushd", "popd", "pwd", "echo", "printf", "true"}  # echo writes only through a redirect
GIT_READS = {"status", "diff", "log", "show", "blame", "ls-files", "grep", "add", "commit"}  # write no working file
SEPARATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")", "\n"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<>"}
WRAPPERS = {  # programs that run the command after them; value: their options that take a value
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, "command": set(), "builtin": set(),
    "exec": {"-a"}, "sudo": {"-u", "-g", "-C", "-h", "-p", "-r", "-t", "-U"}, "time": {"-f", "-o"},
    "nice": {"-n"}, "nohup": set(), "setsid": set(), "stdbuf": {"-i", "-o", "-e"}, "timeout": {"-s", "-k"},
    "xargs": {"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a"}, "!": set(), "then": set(), "do": set(),
    "else": set(), "{": set(), "if": set(), "while": set(), "until": set(), "elif": set(),
}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "eval"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}
FORCE = {"--force", "--force-with-lease", "--force-if-includes", "--mirror"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
TOKEN_SPLIT = re.compile(r"[\s'\"=;&|<>()`,{}]+")

EXPLAIN = {
    "generated_path": "kestrel/generated/ is written by `python -m kestrel.gen_schemas` from kestrel/catalogue.py; "
                      "change the catalogue and run the generator",
    "generated_write": "this command line can write under kestrel/generated/; read it with cat or grep alone, or "
                       "change kestrel/catalogue.py and run `python -m kestrel.gen_schemas`",
    "shell_fills_in": "a variable or a substitution in a writing command is filled in after the guard looked",
    "force_push": "a force push rewrites history other people have; a person does it, outside Claude Code",
    "git_alias": "a git alias defined on the command line can hide a force push",
    "unparseable": "the guard cannot parse this command line",
    "bad_input": "the guard cannot read this tool call",
    "guard_error": "the guard failed",
}


def clean(text: str) -> str:
    """NFKC (fullwidth letters become ASCII), format characters (zero-width) removed, / for \\, case folded."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return text.replace("\\", "/").casefold()


def _segments(path: str) -> list[str]:
    drive = re.match(r"^([a-z]):/", path)  # C:/x and /c/x are one place on Windows (Git Bash spells it /c/x)
    if drive:
        path = f"/{drive.group(1)}/{path[3:]}"
    return [part for part in posixpath.normpath(re.sub(r"/+", "/", path)).split("/") if part]


def _under_generated(parts: list[str]) -> bool:
    """True when the path parts contain kestrel/generated, a glob that could match it included."""
    return any(fnmatch(GENERATED[0], parts[i]) and fnmatch(GENERATED[1], parts[i + 1])
               for i in range(len(parts) - 1))


def check_path(path: object, project_dir: str) -> str | None:
    """The reason to block a write to `path` (absolute, or relative to the project), or None."""
    if not isinstance(path, str) or not path.strip():
        return "bad_input"
    raw = path.strip()
    if not os.path.isabs(raw) and not re.match(r"^[A-Za-z]:[\\/]", raw):
        raw = os.path.join(project_dir, raw)
    try:
        raw = os.path.realpath(raw)  # a symlink into kestrel/generated/ is kestrel/generated/
    except (OSError, ValueError):
        return "bad_input"
    target, root = _segments(clean(raw)), _segments(clean(os.path.realpath(project_dir)))
    if target[:len(root)] != root:
        return None  # outside the project: not this project's generated files
    return "generated_path" if _under_generated(target[len(root):]) else None


def commands(text: str) -> list[list[str]]:
    """The simple commands of a command line, as words; redirection operators stay as words. ValueError if unparseable."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    found, current = [], []
    for token in lexer:
        if token in SEPARATORS or (set(token) <= set(";&|()") and token not in REDIRECTS):
            found.append(current)
            current = []
        else:
            current.append(token)
    return [words for words in found + [current] if words]


def unwrap(words: list[str]) -> list[str]:
    """The command itself, without `VAR=value` prefixes, shell keywords and wrappers (and their options)."""
    i = 0
    while i < len(words):
        program = _program(words[i])
        if ASSIGNMENT.match(words[i]):
            i += 1
        elif program in WRAPPERS:
            takes_value, i = WRAPPERS[program], i + 1
            while i < len(words) and (words[i].startswith("-") or ASSIGNMENT.match(words[i])):
                i += 2 if words[i] in takes_value else 1
            if program == "timeout" and i < len(words):
                i += 1  # its first plain word is a duration
        else:
            break
    return words[i:]


def _program(word: str) -> str:
    return clean(word).rsplit("/", 1)[-1].removesuffix(".exe")


def writes(words: list[str]) -> bool:
    """Can this simple command write a file? Anything not known to be read-only can."""
    for i, word in enumerate(words):
        if word in REDIRECTS or word == ">&":
            target = words[i + 1] if i + 1 < len(words) else ""
            if word == ">&" and (target.isdigit() or target == "-"):
                continue  # 2>&1: a descriptor, not a file
            if clean(target) != "/dev/null":
                return True
    words = unwrap([word for word in words if word not in REDIRECTS and word != ">&"])
    if not words:
        return False
    program = _program(words[0])
    if program == "git":
        rest = [w for w in words[1:] if not w.startswith("-")]
        return not rest or rest[0].casefold() not in GIT_READS or any(w.startswith("--output") for w in words)
    return program not in READ_ONLY


def mentions_generated(text: str) -> bool:
    """Does the command line name kestrel/generated, or cd into kestrel and name generated/?"""
    tokens = [_segments(token) for token in TOKEN_SPLIT.split(clean(text)) if token]
    if any(_under_generated(parts) for parts in tokens):
        return True
    in_kestrel = any(parts and fnmatch(GENERATED[0], parts[-1]) for parts in tokens)
    return in_kestrel and any(parts and fnmatch(GENERATED[1], parts[0]) for parts in tokens)


def git_reason(args: list[str]) -> str | None:
    """args: what follows `git`. Global options such as `-C path` come before the subcommand."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        value = args[i + 1] if args[i] in GIT_OPTIONS_WITH_VALUE and i + 1 < len(args) else ""
        if "alias." in args[i].casefold() or "alias." in value.casefold() or args[i].startswith("--config-env"):
            return "git_alias"
        i += 2 if args[i] in GIT_OPTIONS_WITH_VALUE else 1
    if args[i:i + 1] != ["push"]:
        return None
    rest = args[i + 1:]
    flags = [arg for arg in rest if arg.startswith("-")]
    short = "".join(flag[1:] for flag in flags if not flag.startswith("--"))
    positional = [arg for arg in rest if not arg.startswith("-")]
    if any(flag.split("=")[0] in FORCE for flag in flags) or "f" in short or any(p.startswith("+") for p in positional):
        return "force_push"
    return None


def push_reason(parsed: list[list[str]], depth: int = 0) -> str | None:
    """force_push or git_alias anywhere in the parsed command line, inside bash -c "..." included."""
    for words in parsed:
        words = unwrap(words)
        if not words:
            continue
        program = _program(words[0])
        if program == "git":
            if any("$" in word or "`" in word for word in words[1:]):
                return "shell_fills_in"  # git $CMD -f: the shell fills it in after the guard looked
            if reason := git_reason(words[1:]):
                return reason
        for word in words[1:]:
            if program in SHELLS:  # bash -c "git push -f", eval "..."
                if depth > 3:
                    return "unparseable"
                try:
                    nested = commands(word)
                except ValueError:
                    return "unparseable"
                if reason := push_reason(nested, depth + 1):
                    return reason
            elif "push" in clean(word):  # python -c "subprocess.run(['git', 'push', '-f'])"
                tokens = SCRIPT_WORDS.findall(word)
                if "git" in tokens and (reason := git_reason(tokens[tokens.index("git") + 1:])):
                    return reason
    return None


SCRIPT_WORDS = re.compile(r"[^\s'\"\[\](),;{}]+")


def check_command(command: object) -> str | None:
    """The reason to block a Bash command, or None."""
    if not isinstance(command, str):
        return "bad_input"
    text = unicodedata.normalize("NFKC", command)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    variants = [text] + ([text.replace("`", ";")] if "`" in text else [])  # the command inside backticks, alone
    try:
        parsed = [words for variant in variants for words in commands(variant)]
    except ValueError:
        return "unparseable"
    if reason := push_reason(parsed):
        return reason
    writing = any(writes(words) for words in parsed)
    if writing and mentions_generated(text):
        return "generated_write"
    if writing and ("$" in text or "`" in text) and "kestrel" in clean(text):
        return "shell_fills_in"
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
    if tool not in WRITE_TOOLS and tool != "Bash":
        return 0, ""  # Read, Grep, Glob...: not this hook's job
    if not isinstance(tool_input, dict):
        return block("bad_input")
    reason = check_command(tool_input.get("command")) if tool == "Bash" else \
        check_path(tool_input.get(WRITE_TOOLS[tool]), project_dir)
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
