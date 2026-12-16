"""A fleet of coding agents on this code base: Claude Code run headless, one git worktree per task.

    backlog ─► waves ─► per task: a worktree, one `claude -p`, in parallel ─► verify ─► merge, one branch at a time
               no two tasks    capped: model, turns, budget, tool allowlist,   only the     rebase on main, run the
               of a wave       permission mode dontAsk, JSON out; the hook     declared     checks again, fast-forward;
               touch a file    and deny rules of fleet/.claude in every tree   files; the   a conflict stops that
                                                                               checks pass  branch, never a force

    status                     what happened                                               on main?
    -------------------------  ----------------------------------------------------------  --------
    merged                     verified, rebased on main, verified again, fast-forwarded   yes
    turn_limit                 the CLI stopped at --max-turns (subtype error_max_turns)    no
    over_budget                the CLI stopped at --max-budget-usd                         no
    agent_error                any other error result, no JSON at all, or a timeout        no
    no_change                  the agent changed nothing                                   no
    out_of_scope               it changed a file its task did not declare                  no
    tests_failed               the task's checks fail on its branch                        no
    conflict                   the rebase on main stopped: a person takes the branch       no
    tests_failed_after_rebase  green alone, red on top of what merged before it            no
    skipped                    an earlier task on the same files did not merge: no agent ran  no

Where the safety comes from, outermost first: a scratch repository with no remote, so nothing can be pushed and the
learner's checkout is never touched; the deny rules and the PreToolUse hook of fleet/.claude, copied into every
worktree; the tool allowlist and the caps on the command line; `git merge --ff-only`, so main is never rewritten.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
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
    """A task goes one wave after the last earlier task it shares a file with, and in wave 1 if there is none. A later
    wave starts from the main branch the earlier waves merged into, so two tasks on the same file never work on the
    same version of it, and never in the opposite order from the backlog (a task listed later does not jump ahead of
    an earlier one it conflicts with, even into a wave that has room)."""
    level: dict[str, int] = {}
    waves: list[list[Task]] = []
    for task in tasks:
        mine = set(task.touches)
        earlier = [level[other.id] for other in tasks[:tasks.index(task)] if mine & set(other.touches)]
        level[task.id] = 1 + max(earlier) if earlier else 0
        while len(waves) <= level[task.id]:
            waves.append([])
        waves[level[task.id]].append(task)
    return waves


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and done.returncode:
        raise FleetError(f"git {' '.join(args)} failed in {cwd}: {done.stderr.strip()}")
    return done


def scratch_repo(work_dir: Path, source: Path = LAB, include: tuple[str, ...] = INCLUDE) -> Path:
    """A fresh repository holding a copy of the code base and the organization's settings, with no remote."""
    # Ask git from the nearest folder that exists, and refuse before creating anything inside a checkout.
    nearest = next(parent for parent in (work_dir.resolve(), *work_dir.resolve().parents) if parent.exists())
    if git(nearest, "rev-parse", "--is-inside-work-tree", check=False).returncode == 0:
        raise FleetError(f"{work_dir} is inside a git checkout: the fleet only works in a scratch directory")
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
    """`claude -p`, capped. The brief goes on stdin: no prompt on a command line, nothing for a shell to mangle."""
    binary = shutil.which(config.claude_bin)
    if binary is None:
        raise FleetError(f"{config.claude_bin} not found on PATH: install Claude Code")
    return [
        binary, "-p",
        "--output-format", "json",
        "--model", config.fleet_model,
        "--max-turns", str(max_turns),
        "--max-budget-usd", f"{budget_usd:.2f}",
        "--permission-mode", "dontAsk",  # a tool outside the allowlist is denied, nobody is asked
        "--allowedTools", ",".join(tools),
        "--setting-sources", "project",  # the repository's .claude/settings.json, not the user's own
        "--no-session-persistence",
    ]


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
        self.trees = self.work_dir / "trees"  # beside the repository, so its own status stays clean
        self.wall_s = 0.0

    def run(self, tasks: list[Task]) -> list[TaskRun]:
        started = time.monotonic()
        self.repo = scratch_repo(self.work_dir, self.source, self.include)
        runs: list[TaskRun] = []
        for number, wave in enumerate(plan_waves(tasks), start=1):
            # A task built on files an earlier task was to change does not run if that task did not merge.
            ready = []
            for task in wave:
                blocker = self.blocker(task, runs)
                if blocker:
                    runs.append(TaskRun(task, number, "skipped", f"waits for {blocker.task.id}, which ended {blocker.status}"))
                else:
                    ready.append(task)
            # Worktrees one after the other (git locks its own files), then the agents in parallel.
            for task in ready:
                git(self.repo, "worktree", "add", "-q", "-b", f"fleet/{task.id}", str(self.trees / task.id), "main")
            with ThreadPoolExecutor(self.config.fleet_parallel) as pool:
                wave_runs = list(pool.map(lambda task: self.work(task, number), ready))
            for task_run in wave_runs:  # in backlog order, one at a time
                if task_run.status == "verified":
                    self.merge(task_run)
            runs += wave_runs
        self.wall_s = time.monotonic() - started
        self.record(runs)
        return runs

    @staticmethod
    def blocker(task: Task, runs: list[TaskRun]) -> TaskRun | None:
        """The earlier run on one of this task's files that did not end merged, if any."""
        return next((run for run in runs if run.status != "merged" and set(task.touches) & set(run.task.touches)), None)

    def work(self, task: Task, wave: int) -> TaskRun:
        run, tree = TaskRun(task, wave), self.trees / task.id
        brief = BRIEF.format(id=task.id, title=task.title, description=task.description,
                             touches=", ".join(task.touches), check=" ".join(task.check))
        command = agent_command(self.config, self.config.fleet_tools, self.config.fleet_max_turns,
                                self.config.fleet_budget_usd)
        result = run_agent(command, brief, tree, self.config.fleet_timeout_s)
        run.turns, run.cost_usd = result.get("num_turns", 0), result.get("total_cost_usd", 0.0)
        run.duration_s, run.session_id = result.get("duration_ms", 0) / 1000, result.get("session_id", "")

        if failure := failure_of(result):
            run.status, run.detail = failure, "; ".join(result.get("errors", []))[:200]
            return run
        changed = changed_files(tree)
        stray = [path for path in changed if path not in task.touches]
        if not changed:
            run.status = "no_change"
        elif stray:
            run.status, run.detail = "out_of_scope", ", ".join(stray)
        else:
            git(tree, "add", "--", *changed)
            git(tree, "commit", "-q", "-m", f"{task.id}: {task.title}")
            passed = checks_pass(tree, task.check, self.config.fleet_timeout_s)
            run.tests = "passed" if passed else "failed"
            run.status = "verified" if passed else "tests_failed"
        return run

    def merge(self, run: TaskRun) -> None:
        """Rebase the branch on main, check it again, fast-forward main. Main only ever moves forward."""
        tree = self.trees / run.task.id
        if git(tree, "rebase", "main", check=False).returncode:
            git(tree, "rebase", "--abort", check=False)
            run.status, run.detail = "conflict", "the rebase on main stopped: a person takes the branch"
            return
        if not checks_pass(tree, run.task.check, self.config.fleet_timeout_s):
            run.status, run.tests = "tests_failed_after_rebase", "failed"
            return
        git(self.repo, "merge", "-q", "--ff-only", f"fleet/{run.task.id}")
        run.status = "merged"

    def record(self, runs: list[TaskRun]) -> None:
        """Fleet telemetry: one JSON line per task, appended, for dashboards and for the next calibration."""
        with open(self.work_dir / "fleet-runs.jsonl", "a", encoding="utf-8") as log:
            for run in runs:
                line = {**asdict(run), "task": run.task.id, "model": self.config.fleet_model}
                log.write(json.dumps(line) + "\n")


def summary(runs: list[TaskRun], wall_s: float = 0.0) -> str:
    lines = [f"{'task':<8} {'wave':>4}  {'status':<26} {'turns':>5} {'cost':>8} {'time':>7}  tests  detail"]
    for run in runs:
        lines.append(f"{run.task.id:<8} {run.wave:>4}  {run.status:<26} {run.turns:>5} ${run.cost_usd:>7.4f} "
                     f"{run.duration_s:>6.1f}s  {run.tests or '-':<6} {run.detail}")
    merged = sum(run.status == "merged" for run in runs)
    agents_s = sum(run.duration_s for run in runs)
    lines.append(f"{merged} of {len(runs)} merged, ${sum(run.cost_usd for run in runs):.4f}, "
                 f"{sum(run.turns for run in runs)} turns, agents {agents_s:.1f} s in total, {wall_s:.1f} s wall clock")
    return "\n".join(lines)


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
