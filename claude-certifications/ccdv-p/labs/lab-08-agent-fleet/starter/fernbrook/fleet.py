"""A fleet of coding agents on this code base: Claude Code run headless, several tasks at once (lab 8).

This is the first attempt, the one that went wrong: every agent in the same checkout, uncapped, nothing verified, all
of it committed on main at the end. Given and kept: `Task`, `TaskRun`, `load_backlog`, `git`, `scratch_repo` (minus
its first check), `run_agent`, `failure_of`, `changed_files`, `checks_pass`, the brief, and `main`.

TODO (step 1): `plan_waves`, the refusal in `scratch_repo`, `agent_command`, one worktree per task in `Fleet.run`.
TODO (step 2): `Fleet.work` verifies, `Fleet.merge` lands a branch on main, `Fleet.record` and `summary`; and in
`Fleet.run`, a task that shares a file with an earlier task that did not merge is not run: status `skipped`.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import data
from .config import Config

LAB = Path(__file__).resolve().parents[1]  # the lab folder: fernbrook/, tests/, conftest.py, fleet/
INCLUDE = ("fernbrook", "tests", "conftest.py")  # the code base the agents work on
ORG_SETTINGS = LAB / "fleet" / ".claude"  # becomes .claude/ at the root of the scratch repository
SKIP = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.sqlite")
REPO_FILES = {
    ".gitignore": "__pycache__/\n.pytest_cache/\n",
    "pytest.ini": '[pytest]\naddopts = -m "not live" -p no:cacheprovider\nmarkers =\n    live: calls the real API\n',
}
IDENTITY = ("-c", "user.name=Fernbrook fleet", "-c", "user.email=fleet@fernbrook.example")

BRIEF = """You are one of several coding agents working at the same time on the Fernbrook support agent, a Python package.

Task {id}: {title}
{description}

Rules:
- Change only these files: {touches}. Other agents are changing other files right now.
- Do not reformat or reorder code the task does not ask you to change.
- Do not run git or any shell command: the fleet commits, rebases and merges your work.
- After you, the fleet runs: python -m pytest {check}
When you are done, reply with one line saying what you changed."""


class FleetError(Exception):
    """The fleet refuses to start, or git failed where it must not."""


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str
    touches: tuple[str, ...]  # the files it may change: what makes conflicts predictable
    check: tuple[str, ...]  # the tests that must pass on its branch


@dataclass
class TaskRun:
    task: Task
    wave: int
    status: str = "pending"
    detail: str = ""
    turns: int = 0  # from the CLI's JSON: num_turns
    cost_usd: float = 0.0  # total_cost_usd
    duration_s: float = 0.0  # duration_ms
    session_id: str = ""
    tests: str = ""  # "passed", "failed", or "" when they did not run


def load_backlog(records: list[dict] | None = None) -> list[Task]:
    return [
        Task(r["id"], r["title"], r["description"], tuple(r["touches"]), tuple(r["check"]))
        for r in (records if records is not None else data.backlog())
    ]


def plan_waves(tasks: list[Task]) -> list[list[Task]]:
    """TODO: groups of tasks that can run at the same time; a later group starts from what the earlier ones merged.
    A task goes after every earlier task it shares a file with (and never ahead of one, even into a wave with room)."""
    return [list(tasks)]


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and done.returncode:
        raise FleetError(f"git {' '.join(args)} failed in {cwd}: {done.stderr.strip()}")
    return done


def scratch_repo(work_dir: Path, source: Path = LAB, include: tuple[str, ...] = INCLUDE) -> Path:
    """A fresh repository holding a copy of the code base and the organization's settings, with no remote."""
    # TODO: refuse a work_dir that is inside a git checkout (the learner's own, for a start) BEFORE creating it:
    # ask git from the nearest folder that exists, then `work_dir.mkdir(...)`.
    work_dir.mkdir(parents=True, exist_ok=True)
    repo = work_dir / "repo"
    if repo.exists():
        raise FleetError(f"{repo} already exists: use a new work directory for each run")
    for name in include:
        if (source / name).is_dir():
            shutil.copytree(source / name, repo / name, ignore=SKIP)
        else:
            repo.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, repo / name)
    shutil.copytree(ORG_SETTINGS, repo / ".claude", ignore=SKIP)
    for name, text in REPO_FILES.items():
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.autocrlf", "false")  # the same bytes in every worktree, on every machine
    git(repo, "add", "--", ".")
    git(repo, "commit", "-q", "-m", "The Fernbrook code base")
    return repo


def agent_command(config: Config, tools: tuple[str, ...], max_turns: int, budget_usd: float) -> list[str]:
    """`claude -p` with JSON out; the brief goes on stdin. TODO: the caps, the model, the allowlist, the settings."""
    binary = shutil.which(config.claude_bin)
    if binary is None:
        raise FleetError(f"{config.claude_bin} not found on PATH: install Claude Code")
    return [binary, "-p", "--output-format", "json", "--permission-mode", "acceptEdits"]


def run_agent(command: list[str], brief: str, cwd: Path, timeout_s: float) -> dict:
    """One headless run. The JSON result is on stdout even when the CLI exits 1 (a turn or budget cap)."""
    try:
        done = subprocess.run(command, input=brief, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              timeout=timeout_s, env=agent_env())
    except subprocess.TimeoutExpired:
        return {"is_error": True, "subtype": "timeout", "errors": [f"no result after {timeout_s:.0f} s"]}
    for line in reversed(done.stdout.strip().splitlines()):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return {"is_error": True, "subtype": "no_json", "errors": [done.stderr.strip()[-300:] or f"exit {done.returncode}"]}


def agent_env() -> dict:
    """What the headless CLI runs with: everything, because it needs the API key."""
    return {**os.environ, "FERNBROOK_DATA": str(data.data_dir())}


def check_env() -> dict:
    """What pytest runs with on code an agent wrote: no `ANTHROPIC_*` variable, so no key to read or send anywhere."""
    return {name: value for name, value in agent_env().items() if not name.upper().startswith("ANTHROPIC_")}


def failure_of(result: dict) -> str | None:
    """The status of a run whose result is an error, None for a success."""
    if not result.get("is_error"):
        return None
    return {"error_max_turns": "turn_limit", "error_max_budget_usd": "over_budget"}.get(result.get("subtype"), "agent_error")


def changed_files(tree: Path) -> list[str]:
    """Every file changed or created in a worktree, relative to its root (ignored files excluded)."""
    entries = git(tree, "status", "--porcelain", "-z", "-uall").stdout.split("\0")
    files, skip = [], False
    for entry in entries:
        if skip or not entry:  # the second name of a rename
            skip = False
            continue
        files.append(entry[3:])
        skip = entry[0] == "R"
    return sorted(files)


def checks_pass(tree: Path, check: tuple[str, ...], timeout_s: float) -> bool:
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", *check], cwd=tree, capture_output=True,
                              timeout=timeout_s, env=check_env())
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


class Fleet:
    def __init__(self, work_dir: Path, config: Config | None = None, source: Path = LAB,
                 include: tuple[str, ...] = INCLUDE):
        self.work_dir = Path(work_dir)
        self.config = config or Config()
        self.source, self.include = source, include
        self.repo = self.work_dir / "repo"
        self.trees = self.work_dir / "trees"
        self.wall_s = 0.0

    def run(self, tasks: list[Task]) -> list[TaskRun]:
        started = time.monotonic()
        self.repo = scratch_repo(self.work_dir, self.source, self.include)
        runs: list[TaskRun] = []
        for number, wave in enumerate(plan_waves(tasks), start=1):
            with ThreadPoolExecutor(self.config.fleet_parallel) as pool:
                runs += list(pool.map(lambda task: self.work(task, number), wave))
        # Last week's ending: whatever is in the checkout goes on main.
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "Fleet work", check=False)
        self.wall_s = time.monotonic() - started
        self.record(runs)
        return runs

    def work(self, task: Task, wave: int) -> TaskRun:
        """TODO: in the task's own worktree; then read the result, check the scope and run the checks."""
        brief = BRIEF.format(id=task.id, title=task.title, description=task.description,
                             touches=", ".join(task.touches), check=" ".join(task.check))
        command = agent_command(self.config, self.config.fleet_tools, self.config.fleet_max_turns,
                                self.config.fleet_budget_usd)
        run_agent(command, brief, self.repo, self.config.fleet_timeout_s)
        return TaskRun(task, wave, status="done")

    def merge(self, run: TaskRun) -> None:
        """TODO: rebase the task's branch on main, run its checks again, fast-forward main. Never a force."""

    def record(self, runs: list[TaskRun]) -> None:
        """TODO: fleet telemetry, one JSON line per task appended to fleet-runs.jsonl in the work directory."""


def summary(runs: list[TaskRun], wall_s: float = 0.0) -> str:
    """TODO: per task its status, turns, cost, duration and tests; then the totals."""
    return "\n".join(f"{run.task.id} {run.status}" for run in runs)


def main(argv: list[str]) -> None:
    """python -m fernbrook.fleet WORK_DIR [FB-301 FB-302 ...]: the whole backlog, or the tasks named."""
    work_dir, wanted = Path(argv[0]), set(argv[1:])
    tasks = [task for task in load_backlog() if not wanted or task.id in wanted]
    fleet = Fleet(work_dir)
    runs = fleet.run(tasks)
    print(summary(runs, fleet.wall_s))
    print(f"main: {git(fleet.repo, 'log', '--oneline', 'main').stdout.strip()}")


if __name__ == "__main__":
    main(sys.argv[1:])
