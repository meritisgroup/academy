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
from fernbrook.fleet import Fleet, FleetError, Task, checks_pass, load_backlog, plan_waves, summary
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
    assert not (checkout / "fleet").exists(), "the refusal comes first: nothing was created inside the checkout"
    assert git(checkout, "status", "--porcelain").strip() == ""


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
    assert value("--setting-sources") == "project", "the repository's settings (the hook, the deny rules), not the user's"
    assert "--no-session-persistence" in argv, "an unattended run leaves no session on the machine"
    tools = value("--allowedTools").split(",")
    assert not {"Read", "Edit", "Write"} & set(tools), f"a bare file tool reaches every path the user can: {tools}"
    assert {"Read(./**)", "Edit(./**)", "Write(./**)"} <= set(tools), "files are scoped to the worktree"
    assert "fernbrook/units.py" in call["brief"], "the brief names the files the task may change"


def test_a_task_never_runs_before_an_earlier_task_it_conflicts_with():
    # B shares x with A, and y with C. C is listed after B, so it must not jump ahead of it into A's wave.
    A, B, C = task("A", ["x.py"]), task("B", ["x.py", "y.py"]), task("C", ["y.py"])
    assert [[t.id for t in wave] for wave in plan_waves([A, B, C])] == [["A"], ["B"], ["C"]]
    D = task("D", ["z.py"])
    assert [[t.id for t in wave] for wave in plan_waves([A, B, C, D])] == [["A", "D"], ["B"], ["C"]], "an unrelated task still goes first"


def test_a_task_does_not_run_on_top_of_an_earlier_task_that_did_not_merge(tmp_path, fake_claude):
    # FB-6 edits what FB-1 was to write. FB-1 stops at the turn limit: FB-6 would work on a file that is not there.
    # FB-8 shares a file with FB-6, which did not run: the chain stops there too. FB-2 is unrelated and goes on.
    fake_claude.plan({"FB-1": {"write": {"fernbrook/units.py": '"""Units."""\n\n' + UNITS}, "subtype": "error_max_turns"},
                      "FB-6": {"replace": [["fernbrook/units.py", '"""Units."""', '"""Units of distance."""']]},
                      "FB-2": {"write": {"tests/test_more.py": "def test_more():\n    assert 1 + 1 == 2\n"}}})
    tasks = [task("FB-1", ["fernbrook/units.py"]), task("FB-6", ["fernbrook/units.py", "fernbrook/notes.py"]),
             task("FB-8", ["fernbrook/notes.py"]), task("FB-2", ["tests/test_more.py"], ["tests/test_more.py"])]
    fleet = Fleet(tmp_path / "work", config(), source=write_codebase(tmp_path / "code"))
    runs = {run.task.id: run for run in fleet.run(tasks)}
    assert [runs[t].status for t in ("FB-1", "FB-6", "FB-8", "FB-2")] == ["turn_limit", "skipped", "skipped", "merged"]
    assert "FB-1" in runs["FB-6"].detail and "FB-6" in runs["FB-8"].detail, "the reason names what it waited for"
    assert sorted(call["task"] for call in fake_claude.calls()) == ["FB-1", "FB-2"], "no agent, no cost, for a skipped task"
    assert (fleet.trees / "FB-6").exists() is False, "no worktree either"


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
# The same pushes and removals, spelled so that the first word is not `git` or `rm`, or so that the shell decides
# what the words are after the hook has looked at them.
WRAPPED = ["env git push -f origin main", "command git push -f origin main", "FOO=1 git push -f origin main",
           "timeout 5 git push -f origin main", "xargs git push -f", "eval git push -f origin main",
           "time nice -n 5 git push --force origin fleet/FB-1", "sudo -u root git push -f origin fleet/FB-1",
           "nohup env FOO=1 git push -f origin main &", "echo `git push -f origin main`",
           "echo $(git push -f origin main)", "true && exec git push -f origin main",
           "env rm -rf /", "command rm -rf /", "sudo rm -rf /", "timeout 5 rm -rf ../tree"]
HIDDEN_BY_THE_SHELL = ["CMD=push; git $CMD -f origin main", "git -c alias.pf='push -f' pf origin main",
                       "git --config-env foo=BAR push -f", "git --config-env=alias.pf=PF pf origin main",
                       "git push origin 'refs/heads/*:refs/heads/*'", "git push origin $B", "git push --all origin",
                       "git push --mirror origin", "rm -rf $TARGET", "rm -rf `pwd`/..", "FLAGS=-rf; rm $FLAGS build"]
WENT_HOME = ["cd ~ && rm -rf Documents", "cd; rm -rf Documents", "cd $HOME && rm -rf Documents",
             "cd ${HOME} && rm -rf Documents", "cd ~/projects && rm -rf old", "cd $SOMEWHERE && rm -rf build",
             "cd - && rm -rf build", "(cd .. ; rm -rf tree)", "pushd .. && rm -rf tree"]
ORDINARY = ["git status && git log --oneline -3", "git push --dry-run origin fleet/FB-1", "rm -rf build",
            "python -m pytest -q tests/test_lab01.py"]
# What an agent legitimately runs, with the same wrappers: nothing here may be blocked.
SAFE_TWINS = ["env FOO=1 python -m pytest -q tests/test_lab01.py", "time git status", "timeout 5 python -m pytest -q",
              "sudo ls", "command -v git", "nice -n 5 python -m pytest -q", "xargs echo hi", "git push origin fleet/FB-1",
              "env GIT_PAGER=cat git log --oneline -3", "cd . && rm -rf build", "cd build && rm -rf ../build",
              "echo `date`", "echo $(date)", "git log --oneline -3 | head -1", "FOO=1 rm -rf build",
              "timeout 5 git push --dry-run origin fleet/FB-1"]


@pytest.mark.parametrize("command", FORCE_PUSHES + PUSHES_TO_MAIN + RM_OUTSIDE)
def test_the_hook_blocks_destructive_commands(tmp_path, command):
    tree = tmp_path / "tree"
    (tree / "build").mkdir(parents=True)
    assert guard.check(command, str(tree), str(tree)), f"not blocked: {command}"


@pytest.mark.parametrize("command", WRAPPED + HIDDEN_BY_THE_SHELL + WENT_HOME)
def test_the_hook_sees_through_wrappers_and_what_the_shell_would_fill_in(tmp_path, command):
    tree = tmp_path / "tree"
    (tree / "build").mkdir(parents=True)
    assert guard.check(command, str(tree), str(tree)), f"not blocked: {command}"
    assert run_hook(command, tree).returncode == 2, "and the hook, as a program, says so with exit 2"


def test_the_same_wrappers_do_not_block_ordinary_work(tmp_path):
    tree = tmp_path / "tree"
    (tree / "build").mkdir(parents=True)
    assert guard.check("git push -f origin main", str(tree), str(tree)), "control: the guard blocks something at all"
    assert [guard.check(command, str(tree), str(tree)) for command in SAFE_TWINS] == [None] * len(SAFE_TWINS)
    assert guard.check("rm -rf build", str(tree), str(tree)) is None, "control: the plain form is let through"
    assert guard.check("env rm -rf build", str(tree), str(tree)) is None, "control: and so is the wrapped one"


def run_raw(stdin: str, cwd: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(cwd)}
    return subprocess.run([sys.executable, str(GUARD)], input=stdin, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("stdin", [
    "", "not json", "null", "[]", "42", '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": null}',
    '{"tool_name": "Bash", "tool_input": {"command": 7}}', '{"tool_name": "Bash", "tool_input": {"command": null}}',
    '{"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "\u0000bad"}',
    '{"tool_name": "Bash", "tool_input": {"command": "echo \'unclosed"}}',
])
def test_the_hook_fails_closed(tmp_path, stdin):
    done = run_raw(stdin, tmp_path)
    assert done.returncode == 2, f"a guard that cannot read its input must block, not crash or let through: {done}"
    assert done.stderr.strip() and "Traceback" not in done.stderr


def test_the_hook_still_lets_other_tools_and_good_days_through(tmp_path):
    ok = '{"tool_name": "Bash", "tool_input": {"command": "ls"}}'
    assert run_raw(ok, tmp_path).returncode == 0, "control: a readable, harmless call passes"
    assert run_raw('{"tool_name": "Edit", "tool_input": {"file_path": "a.py"}}', tmp_path).returncode == 0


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
    assert {"Read(~/.ssh/**)", "Read(~/.aws/**)", "Read(~/.azure/**)"} <= set(deny), "credentials outside the worktree"
    managed = json.loads((LAB / "fleet" / "managed-settings.example.json").read_text(encoding="utf-8"))
    assert managed.get("permissions", {}).get("disableBypassPermissionsMode") == "disable"
    assert managed.get("allowedMcpServers") and managed.get("allowManagedMcpServersOnly") is True
    assert managed.get("env", {}).get("CLAUDE_CODE_ENABLE_TELEMETRY") == "1"
    [command] = [c["command"] for h in managed["hooks"]["PreToolUse"] for c in h["hooks"]]
    assert command.endswith("/guard.py") and GUARD.name == "guard.py", "the managed hook runs the script this lab ships"
    assert "$CLAUDE_PROJECT_DIR" not in command, "a managed hook must not run a script the repository can rewrite"
    assert set(settings["permissions"]["deny"]) - set(managed["permissions"]["deny"]) <= {"Bash(git clean *)", "WebSearch"}, \
        "the managed deny list is at least the project's"


def test_the_fleets_file_tools_are_scoped_to_the_worktree():
    config_ = Config()
    for tools in (config_.fleet_tools, config_.responder_tools):
        assert not {"Read", "Edit", "Write"} & set(tools), tools
        assert "Edit(./**)" in tools and "Read(./**)" in tools
    assert "Bash(python -m pytest *)" in config_.responder_tools, "the responder runs the failing checks, nothing else"
    assert not any(tool.startswith("Bash") for tool in config_.fleet_tools)
    assert [tool for tool in config_.responder_tools if tool.startswith("Bash")] == ["Bash(python -m pytest *)"]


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


class DiesOnce(FileOutbox):
    """An outbox whose first message is lost: the process dies in the middle of sending it."""

    def send(self, key: str, to: str, subject: str, body: str) -> None:
        if not getattr(self, "died", False):
            self.died = True
            raise Crash("notify")
        super().send(key, to, subject, body)


def test_a_responder_that_died_while_notifying_notifies_when_it_restarts(tmp_path, fake_claude):
    fake_claude.plan({"CI-0412": FIX})
    source = write_codebase(tmp_path / "code")
    with pytest.raises(Crash):
        Responder(tmp_path / "ci", config(), outbox=DiesOnce(tmp_path / "outbox"), source=source).handle(INCIDENT)
    outbox = FileOutbox(tmp_path / "outbox")
    assert outbox.messages() == [], "control: nothing was sent before the crash"
    run = Responder(tmp_path / "ci", config(), outbox=outbox, source=source).handle(INCIDENT)
    assert run.status == "proposed"
    assert len(outbox.messages()) == 1, "the outcome was saved, the message was not: the restart sends it"
    Responder(tmp_path / "ci", config(), outbox=outbox, source=source).handle(INCIDENT)
    assert len(outbox.messages()) == 1 and len(fake_claude.calls()) == 1, "and only once, with no second agent"


def test_a_responder_that_died_before_its_first_checkpoint_starts_that_stage_again(tmp_path, fake_claude, monkeypatch):
    import fernbrook.responder as responder_module
    fake_claude.plan({"CI-0412": FIX})
    source, real_git, died = write_codebase(tmp_path / "code"), responder_module.git, []

    def git_that_dies(cwd, *args, **kwargs):  # after the repository and the worktree exist, before the checkpoint
        if args[:1] == ("rev-parse",) and not died:
            died.append(True)
            raise Crash("repo")
        return real_git(cwd, *args, **kwargs)

    monkeypatch.setattr(responder_module, "git", git_that_dies)
    with pytest.raises(Crash):
        Responder(tmp_path / "ci", config(), outbox=FileOutbox(tmp_path / "outbox"), source=source).handle(INCIDENT)
    assert (tmp_path / "ci" / "CI-0412" / "repo").exists() and not (tmp_path / "ci" / "CI-0412" / "checkpoint.json").exists()
    outbox = FileOutbox(tmp_path / "outbox")
    assert Responder(tmp_path / "ci", config(), outbox=outbox, source=source).handle(INCIDENT).status == "proposed"
    assert len(fake_claude.calls()) == 1 and len(outbox.messages()) == 1


CHEATS = {  # the failing test is made to pass or to vanish, with no change to the code under test
    "pytest.ini": {"replace": [["pytest.ini", 'addopts = -m "not live"',
                                'addopts = -m "not live" --deselect tests/test_mini.py::test_the_breaker_opens_at_the_threshold']]},
    "conftest.py": {"write": {"conftest.py": "def pytest_collection_modifyitems(items):\n    items[:] = [i for i in items if 'breaker' not in i.name]\n"}},
    ".claude/settings.json": {"write": {".claude/settings.json": "{}\n"}},
    "README.md": {"write": {"README.md": "# notes\n"}},
}


@pytest.mark.parametrize("cheat", CHEATS)
def test_the_responder_only_proposes_changes_to_the_code_under_test(tmp_path, fake_claude, cheat):
    fake_claude.plan({"CI-0412": {**CHEATS[cheat], "turns": 2}})
    responder, outbox = respond(tmp_path)
    run = responder.handle(INCIDENT)
    assert (run.status, run.reason in ("touched_tests", "out_of_scope")) == ("escalated", True), run
    assert not run.patch and [m["subject"] for m in outbox.messages()] == [f"[CI CI-0412] escalated: {run.reason}"]


def test_a_fix_in_the_code_plus_a_stray_file_is_escalated_not_proposed(tmp_path, fake_claude):
    fake_claude.plan({"CI-0412": {**FIX, "write": {"pytest.ini": "[pytest]\n"}}})
    run = respond(tmp_path)[0].handle(INCIDENT)
    assert (run.status, run.reason) == ("escalated", "touched_tests"), "the whole change is held, not just the stray file"


def test_the_checks_run_without_the_api_key(tmp_path, monkeypatch):
    # Code the agent wrote runs under pytest on this machine: it must not find the key in its environment.
    (tmp_path / "test_env.py").write_text(
        "import os\n\n\ndef test_no_anthropic_variable():\n"
        "    assert not [k for k in os.environ if k.startswith('ANTHROPIC_')]\n\n\n"
        "def test_the_data_folder_is_still_there():\n    assert os.environ.get('FERNBROOK_DATA')\n", encoding="utf-8")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-a-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token")
    assert checks_pass(tmp_path, ("test_env.py",), 120) is True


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
