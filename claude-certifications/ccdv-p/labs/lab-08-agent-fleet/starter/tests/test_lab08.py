"""Lab 8 self-check: run `uv run pytest labs/lab-08-agent-fleet/starter`.

Offline: a fake `claude` (tests/fake_claude.py) goes first on PATH. It reads the brief on stdin, edits files as the
test's plan says, and prints a JSON result shaped like the real `claude -p --output-format json`. Git is real: every
test builds its own scratch repository, from a small code base written here (one module the tasks edit, the real
circuit breaker, two quick tests), so that each verification runs in a fraction of a second.

The fleet test runs once for the module: seven tasks, one per way a task can end, and several tests read its outcome.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from fernbrook import data
from fernbrook.config import Config
from fernbrook.fleet import Fleet, FleetError, Task, load_backlog, plan_waves, summary
from fernbrook.responder import FileOutbox, Responder
from fernbrook.review import gate_mode, shadow_report

LAB = Path(__file__).resolve().parents[1]
GUARD = LAB / "fleet" / ".claude" / "hooks" / "guard.py"
UNITS = 'def km(miles: float) -> float:\n    return miles * 1.609344\n'
MINI_TESTS = '''from fernbrook.resilience import CircuitBreaker
from fernbrook.units import km


def test_the_breaker_opens_at_the_threshold():
    breaker = CircuitBreaker(3, 60, lambda: 0.0)
    for _ in range(3):
        breaker.record_failure()
    assert breaker.state == "open"


def test_km():
    assert round(km(10), 2) == 16.09
'''


class FakeClaude:
    def __init__(self, plan_file: Path, log_file: Path):
        self.plan_file, self.log_file = plan_file, log_file

    def plan(self, plans: dict) -> None:
        self.plan_file.write_text(json.dumps(plans), encoding="utf-8")

    def calls(self) -> list[dict]:
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text(encoding="utf-8").splitlines()]


def install_fake_claude(folder: Path, patch: pytest.MonkeyPatch) -> FakeClaude:
    """`claude` on PATH is now tests/fake_claude.py."""
    bin_dir = folder / "bin"
    bin_dir.mkdir()
    script = Path(__file__).with_name("fake_claude.py")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        launcher = bin_dir / "claude"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o755)
    patch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    fake = FakeClaude(folder / "plan.json", folder / "calls.jsonl")
    patch.setenv("FAKE_CLAUDE_PLAN", str(fake.plan_file))
    patch.setenv("FAKE_CLAUDE_LOG", str(fake.log_file))
    fake.plan({})
    return fake


def write_codebase(folder: Path) -> Path:
    """A small code base laid out like the lab's: what the fleet copies into its scratch repository."""
    (folder / "fernbrook").mkdir(parents=True)
    (folder / "tests").mkdir()
    (folder / "fernbrook" / "__init__.py").write_text("", encoding="utf-8")
    shutil.copy(LAB / "fernbrook" / "resilience.py", folder / "fernbrook" / "resilience.py")
    (folder / "fernbrook" / "units.py").write_text(UNITS, encoding="utf-8")
    (folder / "tests" / "test_mini.py").write_text(MINI_TESTS, encoding="utf-8")
    (folder / "conftest.py").write_text('"""Makes fernbrook importable."""\n', encoding="utf-8")
    return folder


def task(task_id: str, touches: list[str], check: list[str] | None = None) -> Task:
    return Task(task_id, f"task {task_id}", f"Do {task_id}.", tuple(touches), tuple(check or ["tests/test_mini.py"]))


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def config(**overrides) -> Config:
    return Config(**{"fleet_parallel": 3, "fleet_max_turns": 6, "fleet_budget_usd": 0.05, **overrides})


# Seven tasks, one per ending. FB-6 touches the file FB-1 touches: it can only run once FB-1 is on main, and its
# edit replaces text that only FB-1 writes. FB-7's agent works while a colleague lands a commit on main that adds the
# same new file: its rebase stops.
BACKLOG = [
    task("FB-1", ["fernbrook/units.py"]),
    task("FB-2", ["tests/test_more.py"], ["tests/test_more.py"]),
    task("FB-3", ["fernbrook/extra.py"]),
    task("FB-4", ["fernbrook/resilience.py"]),
    task("FB-5", ["fernbrook/notes.py"]),
    task("FB-6", ["fernbrook/units.py"]),
    task("FB-7", ["fernbrook/greet.py"]),
]
PLANS = {
    "FB-1": {"write": {"fernbrook/units.py": '"""Units."""\n\n' + UNITS}, "turns": 3, "cost": 0.0042},
    "FB-2": {"write": {"tests/test_more.py": "def test_more():\n    assert 1 + 1 == 2\n"}, "turns": 2, "cost": 0.0031},
    "FB-3": {"write": {"fernbrook/extra.py": "X = 1\n", "tests/test_mini.py": "def test_nothing():\n    pass\n"}},
    "FB-4": {"replace": [["fernbrook/resilience.py", "self.failures >= self.threshold", "self.failures > self.threshold"]]},
    "FB-5": {"write": {"fernbrook/notes.py": "# half done\n"}, "subtype": "error_max_turns", "turns": 7, "cost": 0.0102},
    "FB-6": {"replace": [["fernbrook/units.py", '"""Units."""', '"""Units of distance."""']], "turns": 4, "cost": 0.0050},
    "FB-7": {"write": {"fernbrook/greet.py": "HELLO = 'hello'\n"}, "main_commit": {"fernbrook/greet.py": "HELLO = 'hi'\n"}},
}


@pytest.fixture(scope="module")
def fleet_run(tmp_path_factory):
    """The whole backlog, once: (fleet, runs by task id, fake claude, code base folder)."""
    folder = tmp_path_factory.mktemp("lab08-fleet")
    with pytest.MonkeyPatch.context() as patch:
        fake = install_fake_claude(folder, patch)
        fake.plan(PLANS)
        source = write_codebase(folder / "checkout")
        fleet = Fleet(folder / "work", config(), source=source)
        runs = fleet.run(BACKLOG)
    return fleet, {run.task.id: run for run in runs}, fake, source


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    return install_fake_claude(tmp_path, monkeypatch)


# --- Step 0: the backlog (passes before you change anything) ---


def test_the_backlog_declares_what_each_task_touches():
    tasks = load_backlog()
    assert [t.id for t in tasks] == ["FB-301", "FB-302", "FB-303", "FB-304"]
    assert all(t.touches and t.check for t in tasks)


# --- Step 1: decompose, isolate, cap ---


def test_tasks_that_touch_the_same_file_never_share_a_wave():
    waves = [[t.id for t in wave] for wave in plan_waves(load_backlog())]
    assert waves == [["FB-301", "FB-302", "FB-303"], ["FB-304"]], "FB-304 touches the files of FB-302 and FB-303"


def test_each_agent_works_in_its_own_worktree_at_the_same_time(fleet_run):
    fleet, _, fake, source = fleet_run
    cwds = {call["task"]: Path(call["cwd"]).resolve() for call in fake.calls()}
    assert len(set(cwds.values())) == len(BACKLOG), f"agents shared a working directory: {cwds}"
    first_wave = [call for call in fake.calls() if call["task"] in ("FB-1", "FB-2", "FB-3")]
    assert max(call["start"] for call in first_wave) < min(call["end"] for call in first_wave), "one after the other"
    for task_id, cwd in cwds.items():
        assert cwd != fleet.repo.resolve() and not cwd.is_relative_to(source.resolve())
        assert git(cwd, "branch", "--show-current").strip() == f"fleet/{task_id}"
    assert not (source / ".git").exists() and (source / "fernbrook" / "units.py").read_text() == UNITS
    assert git(fleet.repo, "remote").strip() == "", "a scratch repository has no remote: nothing to push to"


def test_the_fleet_refuses_a_work_dir_inside_a_git_checkout(tmp_path, fake_claude):
    checkout = tmp_path / "my-checkout"
    checkout.mkdir()
    git(checkout, "init", "-q")
    with pytest.raises(FleetError):
        Fleet(checkout / "fleet", config(), source=write_codebase(tmp_path / "code")).run([task("FB-1", ["fernbrook/units.py"])])


def test_the_headless_command_is_capped_and_allowlisted(fleet_run):
    _, _, fake, _ = fleet_run
    call = next(call for call in fake.calls() if call["task"] == "FB-1")
    argv = call["argv"]

    def value(flag: str) -> str:
        assert flag in argv, f"{flag} missing from {argv}"
        return argv[argv.index(flag) + 1]

    assert "-p" in argv and value("--output-format") == "json"
    assert value("--model") == "claude-haiku-5-5"
    assert value("--max-turns") == "6" and float(value("--max-budget-usd")) == 0.05
    assert value("--permission-mode") == "dontAsk", "with -p nobody answers a prompt: deny what is not allowed"
    assert "Bash" not in value("--allowedTools") and "Edit" in value("--allowedTools")
    assert not any("dangerously" in arg or arg == "bypassPermissions" for arg in argv)
    assert "fernbrook/units.py" in call["brief"], "the brief names the files the task may change"


# --- Step 2: verify, then merge one branch at a time ---


def test_only_verified_work_reaches_main(fleet_run):
    fleet, runs, _, _ = fleet_run
    assert runs["FB-3"].status == "out_of_scope" and "tests/test_mini.py" in runs["FB-3"].detail
    assert (runs["FB-4"].status, runs["FB-4"].tests) == ("tests_failed", "failed")
    assert runs["FB-5"].status == "turn_limit", "a capped run may leave half an edit: never merge it"
    files = git(fleet.repo, "ls-tree", "-r", "--name-only", "main").split()
    assert "fernbrook/extra.py" not in files and "fernbrook/notes.py" not in files
    assert "self.failures >= self.threshold" in git(fleet.repo, "show", "main:fernbrook/resilience.py")


def test_passing_branches_land_on_main_one_by_one_without_a_merge_commit(fleet_run):
    fleet, runs, _, _ = fleet_run
    assert [runs[t].status for t in ("FB-1", "FB-2", "FB-6")] == ["merged"] * 3
    assert runs["FB-6"].wave == 2, "FB-6 touches units.py like FB-1: it starts from main once FB-1 is merged"
    assert git(fleet.repo, "show", "main:fernbrook/units.py").startswith('"""Units of distance."""')
    assert git(fleet.repo, "log", "--merges", "--oneline", "main").strip() == "", "rebase and fast-forward: a line"


def test_a_conflict_stops_that_branch_and_nothing_is_forced(fleet_run):
    fleet, runs, _, _ = fleet_run
    assert runs["FB-7"].status == "conflict"
    assert git(fleet.repo, "show", "main:fernbrook/greet.py") == "HELLO = 'hi'\n", "the colleague's commit stands"
    tree = fleet.trees / "FB-7"
    assert git(tree, "status", "--porcelain").strip() == "", "the rebase was aborted, not left half done"
    assert "HELLO = 'hello'" in git(tree, "show", "fleet/FB-7:fernbrook/greet.py"), "the agent's work is kept"


def test_the_summary_comes_from_the_cli_json(fleet_run):
    fleet, runs, _, _ = fleet_run
    assert (runs["FB-1"].turns, runs["FB-1"].cost_usd) == (3, 0.0042)
    assert (runs["FB-5"].turns, runs["FB-5"].cost_usd) == (7, 0.0102), "an error result still reports turns and cost"
    assert runs["FB-1"].duration_s > 0 and runs["FB-1"].session_id
    text = summary(list(runs.values()), fleet.wall_s)
    assert "FB-5" in text and "turn_limit" in text and "3 of 7 merged" in text
    lines = (fleet.work_dir / "fleet-runs.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 7 and json.loads(lines[0])["status"] == "merged"


# --- Step 3: the organization's settings and their hook ---


def load_guard():
    spec = importlib.util.spec_from_file_location("guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()


def run_hook(command: str, cwd: Path, tool: str = "Bash") -> subprocess.CompletedProcess:
    """Runs the hook as Claude Code does: the call as JSON on stdin, the project directory in the environment."""
    call = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd),
            "tool_input": {"command": command} if tool == "Bash" else {"file_path": "a.py"}, "permission_mode": "dontAsk"}
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(cwd)}
    return subprocess.run([sys.executable, str(GUARD)], input=json.dumps(call), capture_output=True, text=True, env=env)


FORCE_PUSHES = ["git push --force origin fleet/FB-1", "git push -f origin fleet/FB-1",
                "git -C . push --force-with-lease origin fleet/FB-1", "git push origin +fleet/FB-1",
                "cd fernbrook && git push -uf origin fleet/FB-1"]
PUSHES_TO_MAIN = ["git push origin main", "git push origin HEAD:main", "git push", 'bash -c "git push origin master"']
RM_OUTSIDE = ["rm -rf ..", "rm -rf ../other-checkout", "rm -fr /", "rm -r -f ~/projects", "rm -rf .",
              "cd .. && rm -rf tree"]
ORDINARY = ["git status && git log --oneline -3", "git push --dry-run origin fleet/FB-1", "rm -rf build",
            "python -m pytest -q tests/test_lab01.py"]


@pytest.mark.parametrize("command", FORCE_PUSHES + PUSHES_TO_MAIN + RM_OUTSIDE)
def test_the_hook_blocks_destructive_commands(tmp_path, command):
    tree = tmp_path / "tree"
    (tree / "build").mkdir(parents=True)
    assert guard.check(command, str(tree), str(tree)), f"not blocked: {command}"


def test_the_hook_speaks_claude_codes_contract_and_lets_ordinary_work_through(tmp_path):
    blocked = run_hook("git -C . push --force origin main", tmp_path)
    assert blocked.returncode == 2, "exit 2 is what blocks the call"
    assert blocked.stderr.strip(), "stderr is the reason Claude reads"
    (tmp_path / "build").mkdir()
    assert [guard.check(command, str(tmp_path), str(tmp_path)) for command in ORDINARY] == [None] * len(ORDINARY)
    assert run_hook("rm -rf build", tmp_path).returncode == 0, "inside the worktree, cleaning up is fine"
    assert run_hook("rm -rf ..", tmp_path, tool="Edit").returncode == 0, "the hook judges shell commands only"


def test_the_settings_deny_register_the_hook_and_allowlist_mcp():
    settings = json.loads((LAB / "fleet" / ".claude" / "settings.json").read_text(encoding="utf-8"))
    hooks = settings.get("hooks", {}).get("PreToolUse", [])
    assert any(h.get("matcher") == "Bash" and "guard.py" in c["command"] for h in hooks for c in h["hooks"])
    deny = settings.get("permissions", {}).get("deny", [])
    assert "Bash(git push *)" in deny and "Bash(rm -rf *)" in deny
    managed = json.loads((LAB / "fleet" / "managed-settings.example.json").read_text(encoding="utf-8"))
    assert managed.get("permissions", {}).get("disableBypassPermissionsMode") == "disable"
    assert managed.get("allowedMcpServers") and managed.get("allowManagedMcpServersOnly") is True
    assert managed.get("env", {}).get("CLAUDE_CODE_ENABLE_TELEMETRY") == "1"


# --- Step 4: the AI reviewer in shadow mode, and the CI first responder ---


def test_the_shadow_report_reproduces_day_one():
    report = shadow_report(data.reviews(), ("high", "medium", "low"))
    assert (report.prs, report.tp, report.fp, report.fn, report.tn) == (40, 8, 12, 2, 18)
    assert report.false_block_rate == pytest.approx(0.4), "12 of the 30 PRs the humans approved"
    assert (report.precision, report.recall, report.agreement) == pytest.approx((0.4, 0.8, 0.65))


def test_the_reviewer_stays_advisory_until_its_thresholds_hold():
    reviews = sorted(data.reviews(), key=lambda review: review["opened"])
    mode, reasons = gate_mode(reviews, Config(review_block_on=("high", "medium", "low")))
    assert mode == "advisory" and any("false blocks" in reason for reason in reasons)
    assert gate_mode(reviews, Config(review_block_on=("high",))) == ("blocking", [])
    mode, reasons = gate_mode(reviews[:20], Config(review_block_on=("high",)))
    assert mode == "advisory" and any("20 PRs" in reason for reason in reasons), "not enough PRs compared yet"


INCIDENT = {**data.incident("CI-0412"), "check": ["tests/test_mini.py"]}  # the same regression, on the small code base
FIX = {"replace": [["fernbrook/resilience.py", "self.failures > self.threshold", "self.failures >= self.threshold"]],
       "turns": 5, "cost": 0.012}


def respond(tmp_path: Path, **kwargs):
    outbox = FileOutbox(tmp_path / "outbox")
    responder = Responder(tmp_path / "ci", config(), outbox=outbox, source=write_codebase(tmp_path / "code"), **kwargs)
    return responder, outbox


def test_the_responder_proposes_a_patch_and_never_pushes(tmp_path, fake_claude):
    fake_claude.plan({"CI-0412": FIX})
    responder, outbox = respond(tmp_path)
    run = responder.handle(INCIDENT)
    assert run.status == "proposed", run
    repo = tmp_path / "ci" / "CI-0412" / "repo"
    assert git(repo, "log", "-1", "--format=%s", "main").strip() == "Tidy the circuit breaker", "main is not touched"
    assert git(repo, "remote").strip() == ""
    subprocess.run(["git", "apply", "--check", run.patch], cwd=repo, check=True)
    assert "self.failures >= self.threshold" in Path(run.patch).read_text(encoding="utf-8")
    [message] = outbox.messages()
    assert message["to"] == "oncall@fernbrook.example" and "patch" in message["subject"]
    brief = fake_claude.calls()[0]["brief"]
    assert "test_the_circuit_opens_after_repeated_outages" in brief, "the brief carries the end of the log"
    argv = fake_claude.calls()[0]["argv"]
    assert argv[argv.index("--max-turns") + 1] == "15"


@pytest.mark.parametrize("plan, reason", [
    ({**FIX, "subtype": "error_max_turns"}, "turn_limit"),
    ({**FIX, "cost": 0.90}, "over_budget"),
    ({"replace": [["tests/test_mini.py", "range(3)", "range(4)"]]}, "touched_tests"),
    ({"write": {"fernbrook/units.py": "# looked at it\n" + UNITS}}, "tests_failing"),
    ({}, "no_change"),
])
def test_the_responder_escalates_instead_of_guessing(tmp_path, fake_claude, plan, reason):
    fake_claude.plan({"CI-0412": plan})
    responder, outbox = respond(tmp_path)
    run = responder.handle(INCIDENT)
    assert (run.status, run.reason) == ("escalated", reason)
    assert not run.patch
    [message] = outbox.messages()
    assert reason in message["subject"]


class Crash(Exception):
    """The responder's process died."""


def test_the_responder_resumes_from_its_checkpoint_without_paying_the_agent_twice(tmp_path, fake_claude):
    fake_claude.plan({"CI-0412": FIX})

    def die(stage: str) -> None:
        if stage == "verify":
            raise Crash(stage)

    responder, outbox = respond(tmp_path, fault=die)
    with pytest.raises(Crash):
        responder.handle(INCIDENT)
    restarted = Responder(tmp_path / "ci", config(), outbox=outbox, source=tmp_path / "code")
    assert restarted.handle(INCIDENT).status == "proposed"
    assert restarted.handle(INCIDENT).status == "proposed"
    assert len(fake_claude.calls()) == 1, "the agent's result was in the checkpoint"
    assert len(outbox.messages()) == 1


# --- Live check (optional, about 2 cents, needs Claude Code): uv run pytest -m live labs/lab-08-agent-fleet/starter ---


@pytest.mark.live
@pytest.mark.skipif(shutil.which("claude") is None, reason="needs Claude Code on PATH")
def test_live_one_task_with_haiku(tmp_path):
    [unit_tests] = [t for t in load_backlog() if t.id == "FB-302"]
    fleet = Fleet(tmp_path / "fleet", Config(fleet_max_turns=8, fleet_budget_usd=0.05))
    [run] = fleet.run([unit_tests])
    print(summary([run], fleet.wall_s))
    assert run.session_id and run.turns > 0 and 0 < run.cost_usd < 0.05
    assert run.status in ("merged", "tests_failed", "turn_limit"), run
