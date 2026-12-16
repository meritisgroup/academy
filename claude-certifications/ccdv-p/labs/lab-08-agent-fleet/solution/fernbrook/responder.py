"""The CI first responder: a failed pipeline starts one headless agent, unattended. It proposes a patch, or a person.

    stage      does                                                        checkpoint holds
    ---------  ----------------------------------------------------------  -------------------------------------
    repo       a scratch repository at the failing commit, no remote       the failing commit
    agent      one `claude -p` in its own worktree: the log's tail, the    the CLI's JSON result: a restart never
               failing checks, turn and budget caps, an allowlist          pays for the agent twice
    outcome    verify, then a patch file and a message, or an escalation   the outcome: a rerun sends nothing new

    escalated, reason   when
    ------------------  -----------------------------------------------------------------
    turn_limit          the CLI stopped at --max-turns
    over_budget         at --max-budget-usd, or its reported cost is over the budget anyway
    agent_error         any other error result, no JSON, a timeout
    no_change           it changed nothing
    touched_tests       it changed a test, or what runs the tests (conftest.py, pytest.ini): the tests are the
                        specification, a person decides
    out_of_scope        it changed anything else outside fernbrook/ (.claude/, a README): not the code under test
    tests_failing       the failing checks still fail with its change

Nothing is pushed, nothing is merged: the patch waits in a file for the on-call engineer, and the only side effect is
a message in the outbox, written once per incident and outcome. A restart does every stage that has no checkpoint,
including the message: a process that died between saving the outcome and sending it sends it when it comes back,
and the outbox drops a key it already holds.
"""

import json
import os
import shutil
import stat
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from . import data
from .config import Config
from .fleet import (INCLUDE, LAB, agent_command, changed_files, checks_pass, failure_of, git, run_agent,
                    scratch_repo)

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
        home = self.work_dir / incident["id"]
        checkpoint_file = home / "checkpoint.json"
        state = json.loads(checkpoint_file.read_text(encoding="utf-8")) if checkpoint_file.exists() else {}

        def save(**stage) -> None:
            state.update(stage)
            checkpoint_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

        if "outcome" in state:  # decided before the crash: say it again, the outbox sends it once
            outcome = ResponderRun(**state["outcome"])
            self.notify(incident, outcome)
            return outcome
        repo, tree = home / "repo", home / "fix"
        if "repo" not in state:
            for leftover in (repo, tree):  # a crash after the repository, before its checkpoint: start the stage again
                remove_tree(leftover)
            reproduce(scratch_repo(home, self.source, self.include), incident)
            git(repo, "worktree", "add", "-q", "-b", f"responder/{incident['id']}", str(tree), "main")
            save(repo=git(repo, "rev-parse", "main").stdout.strip())
        if "agent" not in state:
            command = agent_command(self.config, self.config.responder_tools, self.config.responder_max_turns,
                                    self.config.responder_budget_usd)
            save(agent=run_agent(command, brief(incident), tree, self.config.fleet_timeout_s))

        self.fault("verify")
        outcome = self.verify(incident, state["agent"], repo, tree, home)
        save(outcome=asdict(outcome))
        self.notify(incident, outcome)
        return outcome

    def verify(self, incident: dict, result: dict, repo: Path, tree: Path, home: Path) -> ResponderRun:
        run = ResponderRun("escalated", turns=result.get("num_turns", 0), cost_usd=result.get("total_cost_usd", 0.0))
        changed = changed_files(tree)
        if failure := failure_of(result):
            run.reason = failure
        elif run.cost_usd > self.config.responder_budget_usd:  # the CLI's cap is an estimate: check what it reports
            run.reason = "over_budget"
        elif not changed:
            run.reason = "no_change"
        elif any(path.startswith("tests/") or Path(path).name in TEST_INFRASTRUCTURE for path in changed):
            run.reason = "touched_tests"
        elif any(not path.startswith(CODE) for path in changed):
            run.reason = "out_of_scope"
        elif not checks_pass(tree, tuple(incident["check"]), self.config.fleet_timeout_s):
            run.reason = "tests_failing"
        else:
            git(tree, "add", "--", *changed)
            patch = home / f"{incident['id']}.patch"
            patch.write_text(git(tree, "diff", "--cached", "main").stdout, encoding="utf-8")
            run.status, run.patch = "proposed", str(patch)
        return run

    def notify(self, incident: dict, run: ResponderRun) -> None:
        if run.status == "proposed":
            subject = f"[CI {incident['id']}] a patch is ready for review"
            body = (f"The checks {' '.join(incident['check'])} pass with the patch {run.patch}. It is not applied and "
                    f"not pushed: review it, then apply it yourself. Agent: {run.turns} turns, ${run.cost_usd:.4f}.")
        else:
            subject = f"[CI {incident['id']}] escalated: {run.reason}"
            body = (f"The first responder stopped ({run.reason}) after {run.turns} turns, ${run.cost_usd:.4f}. "
                    f"Nothing was changed on main. Its worktree is left for you in {self.work_dir / incident['id']}.")
        self.outbox.send(f"{incident['id']}-{run.status}", self.config.oncall_address, subject, body)


def remove_tree(path: Path) -> None:
    """Deletes a folder this module made, git's read-only object files included."""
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


def main(argv: list[str]) -> None:
    """python -m fernbrook.responder WORK_DIR CI-0412"""
    responder = Responder(Path(argv[0]))
    run = responder.handle(data.incident(argv[1]))
    print(run)
    for message in responder.outbox.messages():
        print(f"[outbox] to={message['to']} subject={message['subject']!r}\n{message['body']}")


if __name__ == "__main__":
    main(sys.argv[1:])
