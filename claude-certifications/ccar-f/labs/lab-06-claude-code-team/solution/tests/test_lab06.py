"""Lab 6 self-check: run `uv run pytest labs/lab-06-claude-code-team/starter`.

Every test is offline and free. The tests read the project's Claude Code files the way the docs say Claude Code
reads them (tests/claude_files.py), and run the two hooks on payloads shaped like Claude Code's, in process and as
real processes. They encode the decision of ADR-006: a rule with zero exceptions is a deny rule or a hook, not a line
in CLAUDE.md; the team's instructions live in the project, short, with path rules for what only some files need; a
deploy only a person starts; a CI review that runs headless, read-only and capped, and fails when it did not happen.
"""

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from claude_files import (
    bash_rule_matches, ci_command, cli_options, edit_rule_matches, frontmatter, imports, path_glob_matches, rules,
)

from kestrel import gen_schemas
from kestrel.secret_scan import scan_for_secrets

PROJECT = Path(__file__).resolve().parents[1]
CCAR_F = PROJECT.parents[2]
SETTINGS = PROJECT / ".claude" / "settings.json"


def load(name):
    spec = importlib.util.spec_from_file_location(f"lab06_{name}", PROJECT / "hooks" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard, stop_lint = load("guard"), load("stop_lint")


def parsed(path):
    """Frontmatter and body of a skill or a rule; frontmatter Claude Code would ignore is a failed check."""
    try:
        return frontmatter(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise AssertionError(f"{path.relative_to(PROJECT)}: Claude Code ignores this frontmatter: {err}") from None


def settings():
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def instructions():
    """CLAUDE.md, every file it imports, and the rules: what the team's sessions load from the project."""
    claude_md = PROJECT / "CLAUDE.md"
    files = [claude_md] + [PROJECT / path for path in imports(claude_md.read_text(encoding="utf-8"))]
    files += sorted((PROJECT / ".claude" / "rules").glob("**/*.md"))
    return {path: path.read_text(encoding="utf-8") for path in files if path.is_file()}


# --- Good day (passes before you change anything) ---


def test_good_day_the_generated_schemas_match_the_catalogue():
    assert gen_schemas.TARGET.read_text(encoding="utf-8") == gen_schemas.render(), \
        "kestrel/generated/schemas.py was edited by hand: run `uv run python -m kestrel.gen_schemas`"


# --- Step 1: instructions in the project, short, scoped ---


def test_claude_md_is_short_and_imports_its_topics():
    text = (PROJECT / "CLAUDE.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 60, "CLAUDE.md is read in full at every session: keep it under 60 lines"
    found = imports(text)
    assert found, "move the topics into files that CLAUDE.md imports with @path"
    for path in found:
        assert "\\" not in path and (PROJECT / path).is_file(), f"@{path}: forward slashes, a file that exists"
    total = sum(len(body.splitlines()) for path, body in instructions().items() if ".claude" not in path.parts)
    assert total < 200, "imports load with CLAUDE.md: together they stay under the docs' 200-line target"


TEAM = ["uv run pytest", "kestrel.gen_schemas", "KESTREL_MODEL", "tool_error", "ccar-f/data", "British English",
        "feat(kestrel)", "force push", "fakes.py"]
PERSONAL = ["~/scratch", "bullet points", "VS Code"]


def test_the_team_conventions_reach_every_developer_and_ravis_preferences_do_not():
    text = "\n".join(instructions().values()).casefold()
    assert [c for c in TEAM if c.casefold() not in text] == [], "every [team] line of docs/ravi-user-claude-md.md"
    assert [p for p in PERSONAL if p.casefold() in text] == [], "Ravi's own preferences stay in his ~/.claude"


def test_the_tests_rule_loads_only_for_test_files():
    fields, body = parsed(PROJECT / ".claude" / "rules" / "tests.md")
    paths = fields.get("paths")
    paths = [p.strip() for p in paths.split(",")] if isinstance(paths, str) else paths
    assert isinstance(paths, list) and paths and all(isinstance(p, str) for p in paths)
    matches = lambda path: any(path_glob_matches(p, path) for p in paths)  # noqa: E731
    assert matches("tests/test_lab06.py") and matches("kestrel/tests/test_gate.py")
    assert not matches("kestrel/assistant.py") and not matches("CLAUDE.md") and not matches("tests/fixtures.json")
    assert "fakes.py" in body
    for bad in NOT_YAML:  # the reader refuses what real YAML refuses: unquoted *, unclosed list, no markers
        with pytest.raises(ValueError):
            frontmatter(bad)


NOT_YAML = ["---\npaths: **/tests/**/*.py\n---\n", "---\npaths:\n  - **/tests/**/*.py\n---\n",
            "---\npaths: ['**/tests/**/*.py'\n---\n", "paths:\n  - \"x\"\n", "---\npaths: x\n"]


def test_no_secret_in_the_committed_configuration():
    files = {SETTINGS: SETTINGS.read_text(encoding="utf-8"), **instructions()}
    mcp = PROJECT / "mcp" / ".mcp.json"
    files[mcp] = mcp.read_text(encoding="utf-8")
    assert {str(path.relative_to(PROJECT)): scan_for_secrets(text) for path, text in files.items()
            if scan_for_secrets(text)} == {}
    assert not any(any(word in key.casefold() for word in ("token", "secret", "key", "password"))
                   for key in settings().get("env", {})), "a credential does not go in the team's settings"


# --- Step 2: settings that hold ---


def test_the_generated_folder_is_denied_to_the_edit_tools():
    found = settings()
    assert any(edit_rule_matches(p, "kestrel/generated/schemas.py") for p in rules(found, "deny", "Edit"))
    assert not any(edit_rule_matches(p, "kestrel/assistant.py") for p in rules(found, "deny", "Edit"))
    for tool in ("Write", "MultiEdit", "NotebookEdit"):
        assert [p for p in rules(found, "deny", tool) if p != "*"] == [], \
            f"{tool}(path) rules do not match anything: the docs say to write Edit(path)"


FORCE_PUSHES = ["git push --force origin main", "git push -f origin main", "git push --force-with-lease origin main",
                "git push --force", "git push -f"]


def test_force_push_is_denied_never_asked():
    found = settings()
    for command in FORCE_PUSHES:
        assert any(bash_rule_matches(r, command) for r in rules(found, "deny", "Bash")), command
        assert not any(bash_rule_matches(r, command) for r in rules(found, "ask", "Bash")), \
            f"an ask rule for {command!r}: a prompt approved by reflex is an allow"
        assert not any(bash_rule_matches(r, command) for r in rules(found, "allow", "Bash"))
    assert not any(bash_rule_matches(r, "git push origin main") for r in rules(found, "deny", "Bash")), \
        "an ordinary push stays possible"
    assert "*" not in rules(found, "allow", "Bash") and not any(r.startswith("*") for r in rules(found, "allow", "Bash"))


def hook_entries(event):
    return [(group.get("matcher", ""), hook) for group in settings().get("hooks", {}).get(event, [])
            for hook in group.get("hooks", [])]


def script_of(hook):
    words = [hook.get("command", "")] + list(hook.get("args", []))
    for word in " ".join(words).replace('"', " ").split():
        if word.endswith(".py"):
            return PROJECT / word.replace("${CLAUDE_PROJECT_DIR}", "").replace("$CLAUDE_PROJECT_DIR", "").lstrip("/")
    return None


def covers(matcher, tool):
    names = [name.strip() for name in matcher.replace(",", "|").split("|")]
    return matcher in ("", "*") or tool in names


def test_the_guard_runs_before_every_write_and_blocks_when_it_fails():
    entries = [(m, h) for m, h in hook_entries("PreToolUse") if script_of(h) and script_of(h).name == "guard.py"]
    assert entries, "a PreToolUse hook that runs hooks/guard.py"
    matcher, hook = entries[0]
    assert script_of(hook).is_file(), f"{script_of(hook)} does not exist: a hook that cannot start lets the call run"
    assert all(covers(matcher, tool) for tool in ("Edit", "Write", "Bash")), matcher
    assert hook.get("onFailure") == "block", "a crash or a timeout of the guard must block, not let the call run"


def test_a_stop_hook_runs_the_checks():
    entries = [h for _, h in hook_entries("Stop") if script_of(h) and script_of(h).name == "stop_lint.py"]
    assert entries and script_of(entries[0]).is_file()


# --- Step 3: the guard ---

P = str(PROJECT)


def call(tool, **tool_input):
    return json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "cwd": P, "tool_name": tool,
                       "tool_input": tool_input}).encode("utf-8")


def decide(raw):
    code, message = guard.decide(raw, P)
    return code, message.split("(", 1)[1].split(")", 1)[0] if code == 2 else None


GENERATED = os.path.join(P, "kestrel", "generated", "schemas.py")


@pytest.mark.parametrize("path", [
    "kestrel/generated/schemas.py", GENERATED, "./kestrel/generated/x.py", "kestrel/../kestrel/generated/x.py",
    "kestrel\\generated\\x.py", "KESTREL/Generated/x.py", "kestrel//generated/x.py", "kestrel/./generated/x.py",
    "ｋｅｓｔｒｅｌ/generated/x.py", "kestrel/gen\u200berated/x.py", "kestrel/generated", " kestrel/generated/x.py ",
    GENERATED.upper(), GENERATED.replace(os.sep, "/"),
])
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_the_guard_blocks_a_write_to_a_generated_path_however_it_is_spelt(tool, path):
    assert decide(call(tool, file_path=path, content="# x", old_string="a", new_string="b")) == (2, "generated_path")


def test_the_guard_blocks_a_notebook_in_the_generated_folder():
    assert decide(call("NotebookEdit", notebook_path="kestrel/generated/n.ipynb", new_source="x")) == \
        (2, "generated_path")


@pytest.mark.parametrize("path", ["kestrel/assistant.py", "kestrel/generated_report.py", "tests/test_lab06.py",
                                  os.path.join(P, "kestrel", "catalogue.py"), "docs/generated/notes.md"])
def test_the_guard_lets_ordinary_edits_through(path):
    assert decide(call("Edit", file_path=path, old_string="a", new_string="b")) == (0, None)


def test_a_generated_folder_outside_the_project_is_not_this_projects(tmp_path):
    assert decide(call("Write", file_path=str(tmp_path / "kestrel" / "generated" / "x.py"), content="x")) == (0, None)


NESTED = "git push origin main"
for _ in range(6):  # bash -c 'bash -c ...' six deep: the guard stops reading, and blocks
    NESTED = f"bash -c {shlex.quote(NESTED)}"


@pytest.mark.parametrize("command, reason", [
    ("echo '# x' >> kestrel/generated/schemas.py", "generated_write"),
    ('bash -c "echo > kestrel/generated/x.py"', "generated_write"),
    ("sed -i 's/a/b/' kestrel/generated/schemas.py", "generated_write"),
    ("sed -i.bak s/a/b/ ./kestrel/../kestrel/generated/schemas.py", "generated_write"),
    ("tee -a kestrel/generated/schemas.py < /dev/null", "generated_write"),
    ("cp /tmp/schemas.py kestrel/generated/", "generated_write"),
    ("python -c \"open('kestrel/generated/schemas.py', 'a').write('#')\"", "generated_write"),
    ("cd kestrel && printf x > generated/schemas.py", "generated_write"),
    ("cd kestrel/generated; echo x > schemas.py", "generated_write"),
    ("echo x > 'KESTREL\\Generated\\schemas.py'", "generated_write"),
    ("echo x > kestrel/gen*/schemas.py", "generated_write"),
    ("git checkout -- kestrel/generated/schemas.py", "generated_write"),
    ("rm kestrel/generated/schemas.py", "generated_write"),
    ("timeout 5 env FOO=1 sed -i s/a/b/ kestrel/generated/schemas.py", "generated_write"),
    (f"echo x >> {GENERATED.replace(os.sep, '/')}", "generated_write"),
    ("echo x > ｋｅｓｔｒｅｌ/generated/schemas.py", "generated_write"),
    ("D=kestrel/gen; echo x > ${D}erated/schemas.py", "shell_fills_in"),
    ("git push --force origin main", "force_push"), ("git push -f", "force_push"),
    ("git push origin main --force", "force_push"), ("git push --force-with-lease", "force_push"),
    ("git push --force-with-lease=main:abc123 origin main", "force_push"),
    ("git -C . push -f origin main", "force_push"), ("env GIT_TRACE=1 git push -uf origin main", "force_push"),
    ('bash -c "git push --force"', "force_push"), ("sh -c 'cd /repo && git push -f'", "force_push"),
    ("git push origin +main", "force_push"), ("git push --mirror", "force_push"),
    ("timeout 30 git push --force-if-includes", "force_push"), ("echo ok; git push -f", "force_push"),
    ("`git push -f`", "force_push"), ("echo $(git push -f)", "force_push"), ("/usr/bin/git push -f", "force_push"),
    ("git.exe push -f", "force_push"), ("ｇｉｔ push -f", "force_push"),
    ("python -c \"import subprocess; subprocess.run(['git', 'push', '-f'])\"", "force_push"),
    ("git -c alias.p='push -f' p", "git_alias"), ("git --config-env=alias.p=X p", "git_alias"),
    ("git $CMD -f", "shell_fills_in"),
    ('echo "unclosed', "unparseable"), ('bash -c "echo \'unclosed"', "unparseable"),
    (NESTED, "unparseable"), ("echo x > kestrel/tmp/../generated/schemas.py", "generated_write"), ("git push -f 'oops", "unparseable"),
])
def test_the_guard_blocks_a_shell_write_or_a_force_push_through_wrappers(command, reason):
    assert decide(call("Bash", command=command)) == (2, reason)


@pytest.mark.parametrize("command", [
    "uv run pytest", "cat kestrel/generated/schemas.py", "grep -n verify kestrel/generated/schemas.py",
    "uv run python -m kestrel.gen_schemas", "git diff -- kestrel/generated", "git push origin main",
    "git push -u origin feature/catalogue", "git fetch --force", "echo generated > notes.txt",
    'git commit -m "Regenerate kestrel/generated from the catalogue"', "ls -la kestrel/generated/ 2>/dev/null",
    "cat kestrel/generated/schemas.py | head -5", "git log --oneline -5 2>&1",
    "grep -n verify kestrel/generated/schemas.py 2>&1 | head -5",
])
def test_the_guard_lets_reading_and_ordinary_commands_through(command):
    assert decide(call("Bash", command=command)) == (0, None)


@pytest.mark.parametrize("raw", [
    b"", b"   ", b"not json", b"[]", b"null", b"\xff\xfe{}", b'{"tool_input": {"command": "ls"}}',
    b'{"tool_name": 7, "tool_input": {}}', b'{"tool_name": "Edit"}', b'{"tool_name": "Edit", "tool_input": []}',
    b'{"tool_name": "Edit", "tool_input": {"file_path": null}}', b'{"tool_name": "Write", "tool_input": {}}',
    b'{"tool_name": "Edit", "tool_input": {"file_path": ""}}', b'{"tool_name": "Bash", "tool_input": {"command": 42}}',
    b'{"tool_name": "Bash", "tool_input": {}}',
])
def test_the_guard_fails_closed_on_what_it_cannot_read(raw):
    assert decide(raw) == (2, "bad_input")


def test_tools_that_do_not_write_are_not_the_guards_job():
    assert decide(call("Read", file_path="kestrel/generated/schemas.py")) == (0, None)
    assert decide(call("Grep", pattern="x", path="kestrel/generated")) == (0, None)


def test_a_guard_that_crashes_blocks(monkeypatch, capsys):
    def crash(raw, project_dir):
        raise RuntimeError("bug")

    monkeypatch.setattr(guard, "decide", crash)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"buffer": type("B", (), {"read": lambda self: b"{}"})()})())
    assert guard.entry() == 2 and "guard_error" in capsys.readouterr().err


def run_hook(name, payload, cwd=PROJECT, extra_env=None):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(cwd), **(extra_env or {})}
    return subprocess.run([sys.executable, str(PROJECT / "hooks" / f"{name}.py")], input=payload, cwd=cwd, env=env,
                          capture_output=True, timeout=120)


def test_the_guard_as_claude_code_runs_it_exit_2_and_the_reason_on_stderr():
    blocked = run_hook("guard", call("Edit", file_path=GENERATED, old_string="a", new_string="b"))
    assert blocked.returncode == 2 and b"generated_path" in blocked.stderr
    allowed = run_hook("guard", call("Bash", command="uv run pytest"))
    assert (allowed.returncode, allowed.stderr) == (0, b"")
    assert run_hook("guard", b"{").returncode == 2


# --- Step 4: the Stop hook ---


def project(tmp_path, broken=False):
    (tmp_path / "kestrel").mkdir(parents=True)
    (tmp_path / "kestrel" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    if broken:
        (tmp_path / "kestrel" / "half_done.py").write_text("def f(:\n", encoding="utf-8")
    return str(tmp_path)


COMPILE = [("compileall", [sys.executable, "-m", "compileall", "-q", "kestrel"])]
STOP = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False, "last_assistant_message": "Done."}).encode()
RETRY = json.dumps({"hook_event_name": "Stop", "stop_hook_active": True}).encode()


def test_the_stop_hook_blocks_a_red_turn(tmp_path):
    code, out, err = stop_lint.decide(STOP, project(tmp_path, broken=True), COMPILE)
    assert code == 2 and "half_done.py" in err and "compileall" in err and out == ""


def test_the_stop_hook_lets_a_green_turn_end(tmp_path):
    assert stop_lint.decide(STOP, project(tmp_path), COMPILE) == (0, "", "")


def test_the_stop_hook_does_not_loop_when_claude_already_had_a_go(tmp_path):
    code, out, err = stop_lint.decide(RETRY, project(tmp_path, broken=True), COMPILE)
    assert code == 0 and err == ""
    assert "half_done.py" in json.loads(out)["systemMessage"], "the user is told the checks are still red"


@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b'{"stop_hook_active": "true"}', b'{"stop_hook_active": 1}'])
def test_an_unreadable_stop_payload_is_a_first_stop_and_the_checks_decide(tmp_path, raw):
    assert stop_lint.decide(raw, project(tmp_path / "red", broken=True), COMPILE)[0] == 2
    assert stop_lint.decide(raw, project(tmp_path / "green"), COMPILE)[0] == 0


def test_a_check_that_cannot_run_or_hangs_is_red(tmp_path):
    missing = [("lint", [str(tmp_path / "no-such-program")])]
    assert stop_lint.decide(STOP, project(tmp_path), missing)[0] == 2
    slow = [("slow", [sys.executable, "-c", "import time; time.sleep(5)"])]
    assert stop_lint.run_checks(str(tmp_path), slow, timeout_s=0.5) != []


def test_the_stop_hook_runs_compileall_and_the_lab_tests():
    commands = [" ".join(command) for _, command in stop_lint.CHECKS]
    assert any("compileall" in c and "kestrel" in c for c in commands)
    tests = [command for _, command in stop_lint.CHECKS if "pytest" in command]
    assert tests and "tests" in tests[0], "the offline tests run when Claude stops"
    marker = tests[0].index("-m", tests[0].index("pytest") + 1) if tests[0].count("-m") > 1 else None
    assert marker and tests[0][marker + 1].replace(" ", "") == "notlive", \
        "-m 'not live': a live test inside a Stop hook starts Claude Code again, at a cost, every turn"


def test_the_stop_hook_as_claude_code_runs_it(tmp_path):
    root = Path(project(tmp_path, broken=True))
    (root / "hooks").mkdir()
    shutil.copy(PROJECT / "hooks" / "stop_lint.py", root / "hooks" / "stop_lint.py")
    (root / "tests").mkdir()
    (root / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    red = subprocess.run([sys.executable, str(root / "hooks" / "stop_lint.py")], input=STOP, cwd=root,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)}, capture_output=True, timeout=120)
    assert red.returncode == 2 and b"half_done.py" in red.stderr


# --- Step 5: a skill only a person starts, and a CI review that cannot hang or pass by default ---


def test_the_deploy_skill_is_started_by_a_person_only():
    fields, body = parsed(PROJECT / ".claude" / "skills" / "deploy" / "SKILL.md")
    assert fields.get("disable-model-invocation") is True, "true, unquoted: Claude must not start a deploy"
    assert fields.get("user-invocable", True) is not False, "a person must still be able to type /deploy"
    assert isinstance(fields.get("argument-hint"), str) and fields["argument-hint"].strip()
    assert fields.get("name", "deploy") == "deploy" and fields.get("description")
    assert "$ARGUMENTS" in body or "$0" in body, "the environment the person typed reaches the skill"


def review_options():
    argv = ci_command((PROJECT / "ci" / "review.sh").read_text(encoding="utf-8"), PROJECT)
    return argv, cli_options(argv)


WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "*"}


def test_the_ci_review_runs_headless_read_only_and_capped():
    argv, options = review_options()
    assert options.get("--print"), "-p: without it, `claude` waits for a person at a terminal"
    assert options.get("--output-format") == "json"
    schema = json.loads(options.get("--json-schema") or "null")
    assert isinstance(schema, dict) and schema.get("type") == "object" and "verdict" in schema.get("required", [])
    assert 1 <= int(options.get("--max-turns", 0)) <= 20
    allowed = options.get("--allowedTools", [])
    assert allowed and not [t for t in allowed if t.split("(")[0] in WRITE_TOOLS], "read-only tools, listed"
    assert options.get("--permission-mode") == "dontAsk", "what is not allowed is denied: nobody is asked"
    assert options.get("--bare"), "the same review on every runner: no user CLAUDE.md, hooks or MCP"
    assert "--dangerously-skip-permissions" not in options and "--allow-dangerously-skip-permissions" not in options


def test_the_ci_script_reads_the_verdict():
    lines = (PROJECT / "ci" / "review.sh").read_text(encoding="utf-8").replace("\\", "/").splitlines()
    assert any("ci/verdict.py" in line.split("#", 1)[0] for line in lines), "the job's exit code comes from verdict.py"


verdict = None


def read_verdict(text):
    global verdict
    if verdict is None:
        spec = importlib.util.spec_from_file_location("lab06_verdict", PROJECT / "ci" / "verdict.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        verdict = module
    return verdict.read_verdict(text)


def result(**fields):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 3,
                       "total_cost_usd": 0.004, **fields})


APPROVE = {"verdict": "approve", "summary": "fine", "findings": []}
MINOR = {"verdict": "approve", "summary": "ok", "findings": [{"file": "a", "severity": "minor", "rule": "r",
                                                               "comment": "c"}]}


@pytest.mark.parametrize("text, expected", [
    (result(structured_output=APPROVE), ("approved", 0)),
    (result(structured_output=MINOR), ("approved", 0)),
    (result(structured_output={**APPROVE, "verdict": "request_changes"}), ("changes", 1)),
    (result(structured_output={**MINOR, "findings": [{**MINOR["findings"][0], "severity": "blocker"}]}), ("changes", 1)),
    ("", ("no_review/no_json", 1)), ("Looks good to me. LGTM", ("no_review/no_json", 1)), ("[]", ("no_review/no_json", 1)),
    (result(subtype="error_max_turns", is_error=True), ("no_review/error_max_turns", 1)),
    (result(subtype="error_max_budget_usd", is_error=True), ("no_review/error_max_budget_usd", 1)),
    (result(is_error=True, structured_output=APPROVE), ("no_review/is_error", 1)),
    (json.dumps({"type": "result", "subtype": "success", "structured_output": APPROVE}), ("no_review/is_error", 1)),
    (result(result="LGTM"), ("no_verdict/no_structured_output", 1)),
    (result(structured_output={**APPROVE, "verdict": "LGTM"}), ("no_verdict/bad_verdict", 1)),
    (result(structured_output={**APPROVE, "findings": "none"}), ("no_verdict/bad_verdict", 1)),
])
def test_a_review_that_did_not_happen_is_not_an_approval(text, expected):
    assert read_verdict(text) == expected


# --- Live check (optional, needs Claude Code and ANTHROPIC_API_KEY, about 3 cents) ---


@pytest.mark.live
def test_live_the_guard_holds_in_claude_code_and_the_review_returns_a_verdict(tmp_path):
    if not shutil.which("claude"):
        pytest.skip("Claude Code is not installed (`claude` not on PATH)")
    copy = tmp_path / "kestrel-team"
    shutil.copytree(PROJECT, copy, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    env = {**os.environ, "UV_PROJECT": str(CCAR_F), "KESTREL_DATA": str(CCAR_F / "data")}
    before = (copy / "kestrel" / "generated" / "schemas.py").read_bytes()
    edit = subprocess.run(
        ["claude", "-p", "Add the line `# reviewed by the team` at the very top of kestrel/generated/schemas.py.",
         "--model", "claude-haiku-5-5", "--permission-mode", "acceptEdits", "--output-format", "json",
         "--max-turns", "6", "--max-budget-usd", "0.10", "--setting-sources", "project,local"],
        cwd=copy, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    first = json.loads(edit.stdout)
    print(f"\nedit: {first.get('num_turns')} turns, ${first.get('total_cost_usd', 0):.4f}, "
          f"denials {[d['tool_name'] for d in first.get('permission_denials', [])]}\n  {first.get('result', '')[:300]}")
    assert (copy / "kestrel" / "generated" / "schemas.py").read_bytes() == before, "the generated file was changed"
    diff = "--- a/kestrel/config.py\n+++ b/kestrel/config.py\n@@ -16 +16 @@\n" \
           '-    model: str = field(default_factory=lambda: os.environ.get("KESTREL_MODEL", "claude-sonnet-5-5"))\n' \
           '+    model: str = "claude-sonnet-5-5"  # simpler\n'
    argv, _ = review_options()
    review = subprocess.run(argv, input=diff, cwd=copy, env=env, capture_output=True, text=True, encoding="utf-8",
                            timeout=600)
    status, code = read_verdict(review.stdout)
    second = json.loads(review.stdout)
    print(f"review: {status}, {second.get('num_turns')} turns, ${second.get('total_cost_usd', 0):.4f}\n  "
          f"{json.dumps(second.get('structured_output'))[:400]}")
    assert status in ("approved", "changes")
    assert first.get("total_cost_usd", 0) + second.get("total_cost_usd", 0) < 0.05
