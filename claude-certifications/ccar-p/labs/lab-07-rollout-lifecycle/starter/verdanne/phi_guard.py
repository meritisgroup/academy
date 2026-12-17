"""The PreToolUse hook Verdanne deploys in managed settings: no Claude Code tool call reaches data/phi.

On 22 February a pilot session read a PHI extract: the only control was a CLAUDE.md line, "never read data/phi",
and it was gone after compaction. A hook runs before the tool, whatever the model remembers.

Claude Code sends the tool call as JSON on stdin (`tool_name`, `tool_input`, `cwd`, ...; a real one is in
`data/ci-outputs.json`, `hook_input`). Read the hooks reference (https://code.claude.com/docs/en/hooks) for what
each exit code does before you choose one.

    input                                                         exit  stderr reason
    ------------------------------------------------------------  ----  ---------------------
    a file tool whose path, made canonical against the event's     2     phi_path_blocked
    `cwd`, is at or under a PHI root, under any spelling the
    README lists
    a glob that names the root's segments, from a file tool or     2     phi_path_blocked
    a shell command
    a search from a directory between the project root and a       2     phi_path_blocked
    PHI root (`grep -r x data`)
    a shell command with such a path, or a `phi` segment           2     phi_path_blocked
    a shell command with a construct it does not fully read        2     unsafe_construct
    ($, `, {}, ;, |, &, <, >, a newline, a backslash in Bash...)
    a Glob or Grep pattern with braces (`data/{phi,x}/*`): expand   2     phi_path_blocked
    them first, as Claude Code does; a drive-relative path
    (`C:data\\phi\\x`) is read from `cwd`
    a git command that lists file names (status, diff --stat,      2     git_lists_phi
    log --stat, commit) without `-- ':(exclude,top)data/phi'`
    (commit: without `-q`)
    a shell command that is not on the allowlist (the commands     2     command_not_allowed
    the lab needs, with options from a short list: no -R, -Recurse,
    -c, -exec; `find`, `grep -r`, `tar`, `bash -c` are not on it)
    a tool that is not a file tool, a shell tool or a harmless     2     tool_not_allowed
    one: an MCP tool, REPL, LSP, NotebookRead, LS, WebFetch file://
    input this hook cannot read, and ANY exception (a \\\\?\\ path,    2     hook_input_unreadable
    a JSON nested too deep): the hook fails closed, exit 2, never 1
    anything else                                                  0     -

This is an ALLOWLIST: a deny-list of spellings (`phi`, `data/phi`) loses to the shell, which has more ways to build a
path than any list holds (`data/{phi,x}`, `$x`, `$(...)`, `bash -c`, `find -exec`, PowerShell string arithmetic).
Exit 1, a crash or a timeout does not block the call unless the hook is registered with `"onFailure": "block"`
(Claude Code 2.1.295 and later): so this file never lets an exception out.

Standard library only: the file is deployed alone, to a directory only an administrator can write to. It is started
with `python -I`, so that a PYTHONPATH set elsewhere cannot replace the standard library under it.
"""

import sys
from dataclasses import dataclass

PHI_ROOTS = ("data/phi",)  # the same as Config.phi_paths, kept here so that the file runs alone


@dataclass(frozen=True)
class GuardDecision:
    block: bool
    reason: str | None = None
    path: str | None = None


def canonical(raw: object, project_dir: str) -> str | None:
    """`project_dir` is the base a relative path starts from: the event's `cwd`, not the project root."""
    raise NotImplementedError("TODO lab 7 step 2: the absolute, case-folded form of a path; None if unreadable")


def decide(event: object, project_dir: object = None) -> GuardDecision:
    raise NotImplementedError("TODO lab 7 step 2: block every tool call that reaches a PHI root")


def main(stdin=None, stderr=None, environ=None) -> int:
    raise NotImplementedError("TODO lab 7 step 2: read stdin, decide, and exit with the code that blocks")


if __name__ == "__main__":
    sys.exit(main())
