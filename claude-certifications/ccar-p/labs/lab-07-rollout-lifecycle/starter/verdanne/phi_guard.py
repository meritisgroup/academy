"""The PreToolUse hook Verdanne deploys in managed settings: no Claude Code tool call reaches data/phi.

On 22 February a pilot session read a PHI extract: the only control was a CLAUDE.md line, "never read data/phi",
and it was gone after compaction. A hook runs before the tool, whatever the model remembers.

Claude Code sends the tool call as JSON on stdin (`tool_name`, `tool_input`, `cwd`, ...; a real one is in
`data/ci-outputs.json`, `hook_input`). Read the hooks reference (https://code.claude.com/docs/en/hooks) for what
each exit code does before you choose one.

    input                                                         exit  stderr reason
    ------------------------------------------------------------  ----  ---------------------
    a file tool whose path, made canonical, is at or under a       2     phi_path_blocked
    PHI root, under any spelling the README lists
    a glob that names the root's segments, from a file tool or     2     phi_path_blocked
    a shell command
    a search from a directory between the project root and a       2     phi_path_blocked
    PHI root (`grep -r x data`)
    a shell command with such a path, or a `phi` segment           2     phi_path_blocked
    input this hook cannot read, a shell command it cannot         2     hook_input_unreadable
    analyse ($'...', eval, base64, \\xNN escapes)
    anything else                                                  0     -

Standard library only: the file is deployed alone, to a directory only an administrator can write to.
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
    raise NotImplementedError("TODO lab 7 step 2: the absolute, case-folded form of a path; None if unreadable")


def decide(event: object, project_dir: object = None) -> GuardDecision:
    raise NotImplementedError("TODO lab 7 step 2: block every tool call that reaches a PHI root")


def main(stdin=None, stderr=None, environ=None) -> int:
    raise NotImplementedError("TODO lab 7 step 2: read stdin, decide, and exit with the code that blocks")


if __name__ == "__main__":
    sys.exit(main())
