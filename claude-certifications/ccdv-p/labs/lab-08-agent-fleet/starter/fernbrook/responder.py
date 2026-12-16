"""The CI first responder (lab 8, step 4): a failed pipeline starts one headless agent, unattended.

Given: `ResponderRun`, `FileOutbox`, `reproduce` (puts the failing commit on the scratch repository's main) and the
brief. Reuse what fleet.py already has: `scratch_repo`, `agent_command`, `run_agent`, `failure_of`, `changed_files`,
`checks_pass`.

TODO: `Responder.handle`. One agent in its own worktree, with the end of the log and the responder's caps; a checkpoint
file so that a restart never pays for the agent twice; a patch file and a message to the on-call engineer when the
checks pass with the agent's change, an escalation otherwise. Nothing pushed, nothing merged.

Four things the first version got wrong, and the tests check: (1) a restart that finds the outcome saved still
sends its message (the outbox drops a key it holds); (2) a crash after the scratch repository exists and before its
checkpoint is saved must not end in "repo already exists": clear it with `remove_tree` and do the stage again; (3) the
only paths a fix may touch are under `fernbrook/`: `tests/`, `conftest.py` and `pytest.ini` are `touched_tests`, any
other path is `out_of_scope`; (4) the failing checks run through `checks_pass`, which strips `ANTHROPIC_*`.
"""

import json
import os
import shutil
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .fleet import INCLUDE, LAB, git

CODE = "fernbrook/"  # the only place a fix may go
TEST_INFRASTRUCTURE = {"conftest.py", "pytest.ini", "setup.cfg", "tox.ini", "pyproject.toml"}  # they decide what runs
LOG_LINES = 60  # the end of the log is where pytest writes what failed; the whole log would only cost tokens

BRIEF = """You are the CI first responder of the Fernbrook support agent, a Python package. Nobody is watching: work alone.

Incident {id}: the pipeline {pipeline} failed on the commit "{commit}".
Failing checks: python -m pytest {check}
The end of the log:
{log}

Find the cause in the code under fernbrook/ and fix it there, with the smallest change that makes the checks pass.
Do not change anything under tests/: the tests are the specification.
The shell runs one command only, the failing checks: python -m pytest {check}
Any other shell command is denied: look around with Read, Grep and Glob.
Reply with one line: the cause, and your fix."""


@dataclass
class ResponderRun:
    status: str  # "proposed" or "escalated"
    reason: str = ""
    patch: str = ""  # path of the proposed patch
    turns: int = 0
    cost_usd: float = 0.0


class FileOutbox:
    """Messages to people, one JSON file each, named by its key: writing the same key twice writes nothing."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def send(self, key: str, to: str, subject: str, body: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{key}.json"
        if not path.exists():
            path.write_text(json.dumps({"to": to, "subject": subject, "body": body}, indent=2), encoding="utf-8")

    def messages(self) -> list[dict]:
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.folder.glob("*.json"))]


class Responder:
    def __init__(self, work_dir: Path, config: Config | None = None, outbox: FileOutbox | None = None,
                 source: Path = LAB, include: tuple[str, ...] = INCLUDE,
                 fault: Callable[[str], None] = lambda stage: None):
        self.work_dir = Path(work_dir)
        self.config = config or Config()
        self.outbox = outbox or FileOutbox(self.work_dir / "outbox")
        self.source, self.include = source, include
        self.fault = fault  # tests: the process dies at that stage

    def handle(self, incident: dict) -> ResponderRun:
        """TODO: call self.fault("verify") once the agent's result is saved, before checking its change."""
        return ResponderRun("not_started", "TODO")


def remove_tree(path: Path) -> None:
    """Given: deletes a folder this module made, git's read-only object files included."""
    def writable(function, name, _error):
        os.chmod(name, stat.S_IWRITE)
        function(name)

    if path.exists():
        shutil.rmtree(path, onerror=writable)


def reproduce(repo: Path, incident: dict) -> None:
    """The failing commit, on top of the scratch repository's main: what CI checked out."""
    regression = incident["regression"]
    path = repo / regression["path"]
    path.write_text(path.read_text(encoding="utf-8").replace(regression["old"], regression["new"]), encoding="utf-8")
    git(repo, "commit", "-q", "-am", incident["commit"])


def brief(incident: dict) -> str:
    tail = "\n".join(incident["log"].splitlines()[-LOG_LINES:])
    return BRIEF.format(id=incident["id"], pipeline=incident["pipeline"], commit=incident["commit"],
                        check=" ".join(incident["check"]), log=tail)
