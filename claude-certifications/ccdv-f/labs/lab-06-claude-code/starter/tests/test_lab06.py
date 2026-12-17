"""Lab 6 self-check: run `uv run pytest labs/lab-06-claude-code/starter`.

Offline. The tests read this folder's CLAUDE.md and .claude/settings.json, run .claude/hooks/guard.py as Claude Code
does (the tool call as JSON on stdin, the verdict in the exit code), and run larkspur/review.py against a fake
`claude` (tests/fake_claude.py) put first on PATH. Nothing here calls Claude Code or the API, except the live test.
"""

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from larkspur.config import Config
from larkspur.review import REVIEW_SCHEMA, ReviewResult, exit_code, read_result, review_command, run_review

LAB = Path(__file__).resolve().parents[1]  # this lab folder: starter/ or solution/
SETTINGS = LAB / ".claude" / "settings.json"
GUARD = LAB / ".claude" / "hooks" / "guard.py"
CLAUDE_MD = LAB / "CLAUDE.md"


def run(callable_, *args, **kwargs):
    """Calls the code under test; a crash is a failed check, not an error of the test."""
    try:
        return callable_(*args, **kwargs)
    except NotImplementedError:
        raise
    except Exception as exc:
        raise AssertionError(f"crashed: {exc!r}") from exc


def settings() -> dict:
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def rules(kind: str) -> list[str]:
    return settings().get("permissions", {}).get(kind, [])


# --- Step 0: the project files (passes before you change anything) ---


def test_good_day_the_settings_parse_and_register_the_hook():
    hooks = settings().get("hooks", {}).get("PreToolUse", [])
    commands = [hook["command"] for group in hooks if group.get("matcher") == "Bash" for hook in group["hooks"]
                if hook.get("type") == "command"]
    assert any("$CLAUDE_PROJECT_DIR" in command and ".claude/hooks/guard.py" in command for command in commands)
    assert GUARD.exists() and CLAUDE_MD.exists()
    assert REVIEW_SCHEMA["required"] == ["verdict", "summary", "findings"]


# --- Step 1: guidance where guidance belongs ---


def claude_md() -> str:
    return CLAUDE_MD.read_text(encoding="utf-8")


def test_claude_md_is_under_200_lines():
    """Longer files consume more context and reduce adherence (Claude Code docs, "How Claude remembers your project")."""
    assert len(claude_md().splitlines()) < 200


def test_claude_md_gives_one_test_command():
    text = claude_md()
    assert "uv run pytest" in text
    others = re.findall(r"(?<!uv run )\bpytest\b", text)
    assert not others, f"a second way to run the tests: {len(others)} 'pytest' without 'uv run'"


def test_claude_md_states_the_line_length_once():
    values = set(re.findall(r"(\d{2,3})\s*(?:characters|chars|columns)", claude_md()))
    assert len(values) == 1, f"two instructions that contradict: Claude may pick either ({sorted(values)})"


def test_claude_md_says_where_the_rules_are_enforced():
    """The rules that must hold live in settings and in the hook; CLAUDE.md says so, and says what to do when blocked."""
    text = claude_md()
    assert ".claude/settings.json" in text and "guard.py" in text


# --- Step 2: rules that hold ---


def test_no_allow_rule_lets_every_command_through():
    for rule in rules("allow"):
        assert rule != "Bash" and not re.fullmatch(r"Bash\(\s*(:?\*)?\s*\)", rule), f"{rule} allows every command"
        assert not re.match(r"Bash\(\s*\*", rule), f"{rule} starts with a wildcard"


def test_a_trailing_wildcard_keeps_its_space():
    """`Bash(git commit*)` also matches `git commit-tree`; `Bash(git commit *)` matches `git commit` and its arguments."""
    loose = [rule for rule in rules("allow") + rules("deny")
             if rule.startswith("Bash(") and rule.endswith("*)") and not rule.endswith((" *)", ":*)"))]
    assert not loose, f"no space before the trailing *: {loose}"
    assert rules("allow"), "an allow list that names the commands Claude may run without asking"


def test_the_test_command_runs_without_a_prompt():
    assert {"Bash(uv run pytest *)", "Bash(uv run pytest:*)"} & set(rules("allow"))


def test_the_env_file_is_denied_to_the_file_tools():
    deny = set(rules("deny"))
    assert {"Read(.env)", "Read(./.env)", "Read(**/.env)"} & deny, "Read(.env): the Read tool, Grep, Glob, cat..."
    assert {"Read(.env.*)", "Read(./.env.*)", "Read(**/.env.*)"} & deny, ".env.local, .env.production..."
    assert not any(".env" in rule for rule in rules("allow")), "deny wins anyway; an allow on .env says the opposite"


def test_claude_does_not_push():
    assert {"Bash(git push *)", "Bash(git push:*)"} & set(rules("deny")), "the deny rule also matches a bare `git push`"


# --- Step 3: a hook for what a rule cannot see ---


def load_guard():
    spec = importlib.util.spec_from_file_location("lab06_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()

SECRET_READS = [
    "cat .env", "less ./.env", "head -n 3 .env", "cat .ENV", "cat ./config/../.env", "cat .env.local",
    'cat ".env"', "cat '.e''nv'", "F='.e''nv'; cat $F", 'cat .e""nv', "cat .e\\nv", "F=.env; cat $F",
    "cp .env /tmp/k", "source .env", "grep KEY .env", "env cat .env", "cat\t.env", "cat .en?", "cat .[e]nv", "cat .e*", "cat $(echo .env)",
    "cat `echo .env`", 'python -c "print(open(\'.env\').read())"', 'bash -c "cat .env"',
    "cat .env # it's the config", "cat \uff0e\uff45\uff4e\uff56",
]
FORCE_PUSHES = [
    "git push -f origin main", "git push --force origin feature/review", "git push --force-with-lease",
    "git push --force-with-lease=main:abc123 origin main", "git push -uf origin feature/review",
    "git -C . push origin +main", "git push origin +main:main", "git push --mirror", "git push origin main --force",
    "git push --force-if-includes origin main", "env git push -f", "command git push --force", "timeout 5 git push -f",
    "FOO=1 git push -f", "bash -c 'git push -f'", "echo `git push -f`", "cd larkspur && git push -f",
    "/usr/bin/git push -f", "GIT push -f",
]
HIDDEN = {
    "git -c alias.p='push -f' p origin main": "git_alias", "git --config-env=alias.x=X x": "git_alias",
    "CMD=push; git $CMD -f": "shell_fills_in", "git $(echo push) -f": "shell_fills_in",
    "git push origin `whoami`": "shell_fills_in", "git push 'unclosed": "unparseable", 'echo "unclosed': "unparseable",
}
ORDINARY = [
    "env", "printenv HOME", "uv run pytest", "uv run pytest -q tests/test_lab06.py", "timeout 60 uv run pytest",
    "git push origin main", "git push origin feature/review", "git push --dry-run origin main", "git fetch --force",
    "git status && git log --oneline -3", "git diff", "git commit -m 'Count the cache read in cost_of'",
    "git log --format=%h -3", "cat README.md", "cat larkspur/config.py", "grep -n environ larkspur/config.py",
    "ls -a", "ls *.py", "cat my.env.txt", "cat .environment", "echo $HOME", "python -m larkspur models",
]


def verdicts(commands: list[str]) -> dict[str, str | None]:
    """guard.check on each command; a crash is noted as the exception, so one spelling does not hide the others."""
    found = {}
    for command in commands:
        try:
            found[command] = guard.check(command)
        except Exception as exc:  # noqa: BLE001 -- a crash in the hook is exit 1: the command runs
            found[command] = f"crashed: {exc!r}"
    return found


def test_the_hook_blocks_every_spelling_of_reading_env():
    missed = {command: got for command, got in verdicts(SECRET_READS).items() if got != "secret_file"}
    assert not missed, f"{len(missed)} of {len(SECRET_READS)} spellings not blocked as secret_file: {missed}"


def test_the_hook_blocks_a_force_push_in_any_spelling():
    missed = {command: got for command, got in verdicts(FORCE_PUSHES).items() if got != "force_push"}
    assert not missed, f"{len(missed)} of {len(FORCE_PUSHES)} force pushes not blocked: {missed}"


def test_the_hook_blocks_what_the_shell_would_fill_in_or_it_cannot_read():
    assert verdicts(list(HIDDEN)) == HIDDEN


def test_the_hook_lets_ordinary_work_through():
    """A guard that blocks ordinary work gets switched off. A plain push is the deny rule's job, not the hook's."""
    assert run(guard.check, "git -C . push -f origin main"), "control: the guard blocks something at all"
    assert [run(guard.check, command) for command in ORDINARY] == [None] * len(ORDINARY)


def run_hook(stdin: str | bytes, cwd: Path) -> subprocess.CompletedProcess:
    """Runs the hook as Claude Code does: the call on stdin, the project directory in the environment."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(LAB)}
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    done = subprocess.run([sys.executable, str(GUARD)], input=data, capture_output=True, cwd=cwd, env=env)
    return subprocess.CompletedProcess(done.args, done.returncode, done.stdout.decode("utf-8", "replace"),
                                       done.stderr.decode("utf-8", "replace"))


def call(command: object, tool: str = "Bash") -> str:
    tool_input = {"command": command, "description": "x"} if tool == "Bash" else {"file_path": "README.md"}
    return json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(LAB),
                       "tool_input": tool_input, "permission_mode": "default", "tool_use_id": "toolu_1"})


def test_the_hook_blocks_with_exit_2_and_its_reason_on_stderr(tmp_path):
    for command, reason in [("cat .env", "secret_file"), ("git -C . push --force origin main", "force_push")]:
        done = run_hook(call(command), tmp_path)
        assert done.returncode == 2, f"exit {done.returncode} for {command}: only exit 2 blocks"
        assert reason in done.stderr, "stderr is the reason Claude reads"


def test_the_apostrophe_that_let_the_key_out(tmp_path):
    """Hugo's hook crashed on this command (shlex: no closing quotation), exited 1, and the command ran."""
    done = run_hook(call("cat .env # it's the config"), tmp_path)
    assert done.returncode == 2 and "Traceback" not in done.stderr


def test_the_hook_lets_ordinary_calls_and_other_tools_through(tmp_path):
    assert run_hook(call("git push -f"), tmp_path).returncode == 2, "control: the hook blocks something at all"
    assert run_hook(call("uv run pytest"), tmp_path).returncode == 0
    assert run_hook(call(None, tool="Read"), tmp_path).returncode == 0, "the Read tool is the deny rules' job"


@pytest.mark.parametrize("stdin", [
    "", "not json", "null", "[]", "42", '"cat .env"', '{"tool_input": {"command": "ls"}}',
    '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": null}', '{"tool_name": "Bash", "tool_input": "ls"}',
    '{"tool_name": "Bash", "tool_input": {"command": 7}}', '{"tool_name": "Bash", "tool_input": {"command": null}}',
    '{"tool_name": 3, "tool_input": {"command": "ls"}}', b'\xff\xfe{"tool_name": "Bash"}',
])
def test_the_hook_fails_closed(tmp_path, stdin):
    done = run_hook(stdin, tmp_path)
    assert done.returncode == 2, f"a guard that cannot read its input must block, not crash (exit 1 lets it run): {done}"
    assert "bad_input" in done.stderr and "Traceback" not in done.stderr


def test_any_exception_in_the_hook_is_a_block(monkeypatch):
    """Whatever the bug, the process exits 2: a traceback exits 1, and exit 1 lets the command run."""

    def broken(command):
        raise RuntimeError("a bug in the guard")

    monkeypatch.setattr(guard, "check", broken)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(call("uv run pytest").encode("utf-8")), "utf-8"))
    assert run(lambda: guard.entry()) == 2


# --- Step 4: unattended, with an allowlist ---


class FakeClaude:
    def __init__(self, folder: Path):
        self.plan_file, self.log_file = folder / "plan.json", folder / "calls.jsonl"

    def plan(self, **plan) -> None:
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")

    def calls(self) -> list[dict]:
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def fake_claude(tmp_path, monkeypatch) -> FakeClaude:
    """`claude` on PATH is now tests/fake_claude.py."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = Path(__file__).with_name("fake_claude.py")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        launcher = bin_dir / "claude"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    fake = FakeClaude(tmp_path)
    monkeypatch.setenv("FAKE_CLAUDE_PLAN", str(fake.plan_file))
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(fake.log_file))
    fake.plan()
    return fake


DIFF = """--- a/larkspur/cost.py
+++ b/larkspur/cost.py
@@ -40,1 +40,1 @@
-    price = PRICES.get(model)
+    price = PRICES.get(model.strip())
"""


def review(fake: FakeClaude, tmp_path: Path, config: Config | None = None, **plan) -> ReviewResult:
    fake.plan(**plan)
    return run(run_review, DIFF, tmp_path, config)


def value(command: list[str], flag: str) -> str:
    assert flag in command, f"{flag} missing"
    return command[command.index(flag) + 1]


def test_the_review_command_is_read_only_capped_and_asks_nobody():
    config = Config()
    command = run(review_command, config)
    assert command[:2] == [config.claude_bin, "-p"]
    assert value(command, "--output-format") == "json"
    assert json.loads(value(command, "--json-schema")) == REVIEW_SCHEMA
    assert value(command, "--model") == config.review_model == "claude-haiku-5-5"
    assert value(command, "--allowedTools").split(",") == ["Read", "Grep", "Glob"], "no shell, no edit, no web"
    assert value(command, "--permission-mode") == "dontAsk", "in CI nobody answers a prompt: what is not allowed is denied"
    assert int(value(command, "--max-turns")) == config.review_max_turns == 5
    assert value(command, "--setting-sources") == "project", "the repository's deny rules and hook, not the runner's"
    assert "--dangerously-skip-permissions" not in command and "bypassPermissions" not in command


def test_an_approval_passes_ci(fake_claude, tmp_path):
    result = review(fake_claude, tmp_path)
    assert (result.status, result.reason, exit_code(result)) == ("approved", "", 0)
    assert (result.turns, result.cost_usd) == (3, 0.0061)
    [logged] = fake_claude.calls()
    assert logged["argv"] == review_command(Config())[1:], "the command of review_command, unchanged"
    assert DIFF in logged["stdin"] and "<diff>" in logged["stdin"], "the prompt and the diff on stdin"
    assert Path(logged["cwd"]).resolve() == tmp_path.resolve(), "started in the code base, with its settings"


def test_a_request_for_changes_fails_ci_with_its_findings(fake_claude, tmp_path):
    finding = {"file": "larkspur/cost.py", "severity": "blocker", "message": "strip() hides a misspelt model id"}
    result = review(fake_claude, tmp_path, result={"structured_output": {
        "verdict": "request_changes", "summary": "One blocker.", "findings": [finding]}})
    assert (result.status, result.findings, result.summary, exit_code(result)) == \
        ("changes_requested", [finding], "One blocker.", 1)


def test_a_blocker_under_an_approval_is_read_as_changes_requested(fake_claude, tmp_path):
    finding = {"file": "larkspur/cost.py", "severity": "blocker", "message": "a model with no price costs 0 again"}
    result = review(fake_claude, tmp_path, result={"structured_output": {
        "verdict": "approve", "summary": "Fine.", "findings": [finding]}})
    assert (result.status, result.reason, exit_code(result)) == ("changes_requested", "blocker_finding", 1)


@pytest.mark.parametrize("subtype", ["error_max_turns", "error_max_budget_usd", "error_during_execution",
                                     "error_max_structured_output_retries"])
def test_a_run_that_ended_on_an_error_is_no_review(fake_claude, tmp_path, subtype):
    """The CLI exits 1, and its JSON is still on stdout: read it. A capped run may carry a stale verdict: ignore it."""
    result = review(fake_claude, tmp_path, result={"subtype": subtype, "is_error": True}, drop=["result"])
    assert (result.status, result.reason, exit_code(result)) == ("no_review", subtype, 1)


def test_an_error_result_is_no_review_even_when_the_subtype_says_success(fake_claude, tmp_path):
    result = review(fake_claude, tmp_path, result={"is_error": True, "result": "API Error: 529 overloaded"})
    assert (result.status, result.reason, exit_code(result)) == ("no_review", "is_error", 1)


def test_a_review_without_structured_output_is_not_an_approval(fake_claude, tmp_path):
    """Declined, or never produced: success, is_error false, and no structured_output field (Claude Code docs)."""
    result = review(fake_claude, tmp_path, result={"result": "I can't review this change."}, drop=["structured_output"])
    assert (result.status, result.reason, exit_code(result)) == ("no_verdict", "no_structured_output", 1)


@pytest.mark.parametrize("verdict", [
    {"verdict": "lgtm", "summary": "", "findings": []}, {"verdict": "approve", "summary": "", "findings": "none"},
    {"verdict": "approve", "summary": "", "findings": [{"file": "a.py", "severity": "critical", "message": "x"}]},
    {"verdict": "approve", "findings": []}, "approve", None,
])
def test_a_verdict_that_breaks_the_schema_is_not_an_approval(fake_claude, tmp_path, verdict):
    result = review(fake_claude, tmp_path, result={"structured_output": verdict})
    assert (result.status, exit_code(result)) == ("no_verdict", 1), verdict


@pytest.mark.parametrize("stdout", ["Error: Invalid API key", "", "[]", "Credit balance is too low"])
def test_output_that_is_not_a_result_is_no_review(fake_claude, tmp_path, stdout):
    result = review(fake_claude, tmp_path, stdout=stdout)
    assert (result.status, result.reason, exit_code(result)) == ("no_review", "no_json", 1)


def test_a_review_that_cannot_run_or_never_ends_is_not_an_approval(fake_claude, tmp_path):
    missing = review(fake_claude, tmp_path, Config(claude_bin="claude-not-installed-here"))
    assert (missing.status, missing.reason, exit_code(missing)) == ("no_review", "claude_not_found", 1)
    stuck = review(fake_claude, tmp_path, Config(review_timeout_s=0.5), sleep=3)
    assert (stuck.status, stuck.reason, exit_code(stuck)) == ("no_review", "timeout", 1)


def test_ci_passes_only_on_an_approval():
    statuses = {"approved": 0, "changes_requested": 1, "no_review": 1, "no_verdict": 1, "anything else": 1}
    assert {status: run(exit_code, ReviewResult(status)) for status in statuses} == statuses
    assert run(read_result, "not json at all").status == "no_review"


# --- Live check (optional, about 1 cent, needs Claude Code): uv run pytest -m live labs/lab-06-claude-code/starter ---


@pytest.mark.live
@pytest.mark.skipif(shutil.which("claude") is None, reason="needs Claude Code on PATH")
def test_live_one_review_on_haiku(tmp_path):
    for name in ("larkspur", ".claude"):
        shutil.copytree(LAB / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(CLAUDE_MD, tmp_path / "CLAUDE.md")
    diff = ("--- a/larkspur/assistant.py\n+++ b/larkspur/assistant.py\n@@ -1,1 +1,2 @@\n"
            "+# A friendlier chat: send temperature=0.9 with every request.\n+TEMPERATURE = 0.9\n")
    result = run_review(diff, tmp_path)
    assert result.status in ("approved", "changes_requested"), result
    assert 0 < result.cost_usd < 0.05, result  # 17 Dec 2026: 7 turns (num_turns counts past --max-turns), $0.0054
