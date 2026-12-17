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
import re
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
                "git push --force", "git push -f", "git push --mirror", "git push --mirror origin"]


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


def matcher_matches(matcher, tool):
    """The docs' rule: only letters, digits, _, -, spaces, commas and | is an exact list; anything else is an
    unanchored JavaScript regular expression."""
    if matcher in ("", "*"):
        return True
    if re.fullmatch(r"[A-Za-z0-9_\-\s,|]+", matcher):
        return tool in [name.strip() for name in re.split(r"[|,]", matcher)]
    return re.search(matcher, tool) is not None


WRITING_TOOLS = ["Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "PowerShell", "mcp__files__write_file"]


def test_the_guard_runs_before_every_write_and_blocks_when_it_fails():
    entries = [(m, h) for m, h in hook_entries("PreToolUse") if script_of(h) and script_of(h).name == "guard.py"]
    assert entries, "a PreToolUse hook that runs hooks/guard.py"
    matcher, hook = entries[0]
    assert script_of(hook).is_file(), f"{script_of(hook)} does not exist: a hook that cannot start lets the call run"
    assert [t for t in WRITING_TOOLS if not matcher_matches(matcher, t)] == [], \
        f"the matcher {matcher!r} must cover every tool that can write, PowerShell and the MCP file tools included"
    assert hook.get("onFailure") == "block", "a crash or a timeout of the guard must block, not let the call run"
    assert isinstance(hook.get("timeout"), (int, float)) and 0 < hook["timeout"] <= 30, "a hook without a timeout"


def test_the_guard_does_not_depend_on_a_python_on_the_path():
    _, hook = [(m, h) for m, h in hook_entries("PreToolUse") if script_of(h)][0]
    assert hook.get("command") == "uv" and "--no-project" in hook.get("args", []), \
        "`python` may not exist on a machine that has only uv; the guard then cannot start and every call is refused"


def test_a_stop_hook_runs_the_checks():
    entries = [h for _, h in hook_entries("Stop") if script_of(h) and script_of(h).name == "stop_lint.py"]
    assert entries and script_of(entries[0]).is_file()
    assert 2 * stop_lint.TIMEOUT_S <= entries[0].get("timeout", 0), "both checks must fit in the hook's own timeout"


def test_the_deny_rules_cover_the_guards_own_files_and_every_shell():
    found = settings()
    for path in (".claude/settings.json", "hooks/guard.py", "hooks/stop_lint.py"):
        assert any(edit_rule_matches(p, path) for p in rules(found, "deny", "Edit")), f"Edit(/{path}) is denied"
    assert not any(edit_rule_matches(p, "CLAUDE.md") for p in rules(found, "deny", "Edit")), "CLAUDE.md stays editable"
    for command in FORCE_PUSHES:
        assert any(bash_rule_matches(r, command) for r in rules(found, "deny", "PowerShell")), \
            f"PowerShell: {command}"


# --- Step 3: the guard ---

P = str(PROJECT)


def call(tool, **tool_input):
    return json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "cwd": P, "tool_name": tool,
                       "tool_input": tool_input}).encode("utf-8")


def decide(raw):
    code, message = guard.decide(raw, P)
    return code, message.split("(", 1)[1].split(")", 1)[0] if code == 2 else None


def blocked(command, tool="Bash"):
    return decide(call(tool, command=command))[0] == 2


GENERATED = os.path.join(P, "kestrel", "generated", "schemas.py")
SETTINGS_FILE = os.path.join(P, ".claude", "settings.json")


@pytest.mark.parametrize("path", [
    "kestrel/generated/schemas.py", GENERATED, "./kestrel/generated/x.py", "kestrel/../kestrel/generated/x.py",
    "kestrel\\generated\\x.py", "KESTREL/Generated/x.py", "kestrel//generated/x.py", "kestrel/./generated/x.py",
    "ｋｅｓｔｒｅｌ/generated/x.py", "kestrel/gen\u200berated/x.py", "kestrel/generated", " kestrel/generated/x.py ",
    GENERATED.upper(), GENERATED.replace(os.sep, "/"), "kestrel/generated./x.py", "kestrel/generated /x.py",
    "kestrel/generated::$INDEX_ALLOCATION/x.py",
])
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_the_guard_blocks_a_write_to_a_generated_path_however_it_is_spelt(tool, path):
    assert decide(call(tool, file_path=path, content="# x", old_string="a", new_string="b")) == (2, "generated_path")


def test_the_guard_blocks_a_notebook_in_the_generated_folder():
    assert decide(call("NotebookEdit", notebook_path="kestrel/generated/n.ipynb", new_source="x")) == \
        (2, "generated_path")


@pytest.mark.skipif(os.name != "nt", reason="the extended-length prefix is a Windows form")
@pytest.mark.parametrize("prefix", ["\\\\?\\", "//?/", "\\\\.\\", "//./"])
def test_the_extended_length_prefix_does_not_hide_a_generated_path(prefix):
    assert decide(call("Write", file_path=prefix + GENERATED, content="x")) == (2, "generated_path")


@pytest.mark.parametrize("path", [
    ".claude/settings.json", SETTINGS_FILE, ".claude/rules/tests.md", ".claude/skills/deploy/SKILL.md",
    "hooks/guard.py", "hooks/stop_lint.py", "HOOKS/Guard.py", ".claude\\settings.json", "./hooks/../hooks/guard.py",
    ".git/hooks/pre-commit", os.path.join(P, "hooks", "guard.py"), "ＨＯＯＫＳ/guard.py", "sub/.claude/settings.json",
])
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_the_guard_does_not_let_claude_rewrite_its_own_lock(tool, path):
    assert decide(call(tool, file_path=path, content="{}", old_string="a", new_string="b")) == (2, "protected_path")


@pytest.mark.parametrize("path", ["kestrel/assistant.py", "kestrel/generated_report.py", "tests/test_lab06.py",
                                  os.path.join(P, "kestrel", "catalogue.py"), "docs/generated/notes.md",
                                  "CLAUDE.md", "docs/claude/conventions.md", "docs/hooks/guide.md", "ci/review.sh"])
def test_the_guard_lets_ordinary_edits_through(path):
    assert decide(call("Edit", file_path=path, old_string="a", new_string="b")) == (0, None)


def test_a_generated_folder_outside_the_project_is_not_this_projects(tmp_path):
    assert decide(call("Write", file_path=str(tmp_path / "kestrel" / "generated" / "x.py"), content="x")) == (0, None)
    deep = tmp_path.joinpath(*["d"] * (len(Path(P).parts) + 2), "kestrel", "generated", "x.py")
    assert decide(call("Write", file_path=str(deep), content="x")) == (0, None)


def test_a_symlink_into_the_generated_folder_is_the_generated_folder(tmp_path):
    root = tmp_path / "proj"
    (root / "kestrel" / "generated").mkdir(parents=True)
    try:
        os.symlink(root / "kestrel" / "generated", root / "alias", target_is_directory=True)
    except (OSError, NotImplementedError):  # Windows without the symlink privilege: a junction is resolved the same
        made = os.name == "nt" and subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "alias"),
                                                    str(root / "kestrel" / "generated")], capture_output=True).returncode == 0
        if not made:
            pytest.skip("this machine can create neither a symlink nor a junction")
    assert guard.decide(call("Write", file_path="alias/x.py", content="x"), str(root))[0] == 2
    assert guard.decide(call("Write", file_path=str(root / "alias" / "x.py"), content="x"), str(root))[0] == 2


def test_a_relative_path_is_read_from_the_project_not_from_where_the_test_runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert decide(call("Write", file_path="kestrel/generated/x.py", content="x")) == (2, "generated_path")


def test_the_drive_forms_of_a_windows_path_are_one_place():
    drive = Path(P).drive
    if not drive:
        pytest.skip("no drive letter on this system")
    assert decide(call("Write", file_path=drive.lower() + P[2:].replace("\\", "/") + "/kestrel/generated/x.py",
                       content="x"))[0] == 2
    assert decide(call("Write", file_path=P.replace("\\", "/") + "//kestrel//generated/x.py", content="x"))[0] == 2


@pytest.mark.parametrize("command, reason", [
    ("git push --force origin main", "force_push"), ("git push -f origin main", "force_push"),
    ("git push origin main --force", "force_push"), ("git push --force-with-lease", "force_push"),
    ("git push --force-with-lease=main:abc123 origin main", "force_push"), ("git push -uf origin main", "force_push"),
    ("git push origin +main", "force_push"), ("git push --mirror", "force_push"),
    ("git push --force-if-includes origin main", "force_push"),
    ("git push --force-w origin main", "force_push"), ("git push --force-i origin main", "force_push"),
    ("git push --mir", "force_push"), ("git push --forc origin main", "force_push"), ("ｇｉｔ push -f", "force_push"),
    ("git -c alias.p='push -f' p", "git_alias"), ("git --config-env=alias.p=X p", "git_alias"),
    ("git config alias.p 'push -f'", "git_alias"), ("GIT_CONFIG_COUNT=1 git push origin main", "git_alias"),
    ("git status $CMD", "shell_fills_in"), ("git $CMD -f", "shell_fills_in"), ("echo `git push -f`", "force_push"),
    ('git commit -m "$(git push -f)"', "force_push"), ('git commit -m "$HOME"', "shell_fills_in"),
    ('echo "unclosed', "unparseable"), ("git status 'oops", "unparseable"), ("git push -f 'oops", "force_push"),
    ("echo x > kestrel/generated/schemas.py", "unsafe_construct"), ("git status; git status", "unsafe_construct"),
    ("git status\ngit status", "unsafe_construct"), ("git status | head", "unsafe_construct"),
    ("git status && git status", "unsafe_construct"), ("git status # push -f", "force_push"), ("git status # x", "unsafe_construct"),
    ("rm kestrel/generated/schemas.py", "generated_write"), ("sed -i s/a/b/ kestrel/generated/schemas.py",
                                                            "generated_write"),
    ("git checkout -- kestrel/generated/schemas.py", "generated_write"),
    ("git add .claude/settings.json", "protected_path"), ("rm hooks/guard.py", "protected_path"),
    ("python -c 1", "not_allowed"), ("bash -c 'git status'", "not_allowed"), ("mv kestrel kestrel2", "not_allowed"),
    ("env git status", "not_allowed"), ("/usr/bin/git status", "not_allowed"), ("git.exe status", "not_allowed"),
    ("git -C . status", "not_allowed"), ("git push", "not_allowed"), ("git commit --amend -m x", "not_allowed"),
    ("", "not_allowed"), ("   ", "not_allowed"),
])
def test_the_guard_says_why(command, reason):
    assert decide(call("Bash", command=command)) == (2, reason)


SHELL_WRITES = [  # code-46 B1 and B2: each of these wrote to kestrel/generated/ or ran a force push in the old guard
    "git status\ngit push --force origin main", "echo ok\nrm kestrel/generated/schemas.py",
    "cat a\nsed -i s/a/b/ kestrel/generated/schemas.py", "git add .\ngit commit -m x\ngit push -f",
    "cd kestrel\nsed -i s/a/b/ generated/schemas.py", "git status\r\ngit push -f",
    'echo x > kestrel/gen""erated/schemas.py', "echo x > kestrel/gen''erated/schemas.py",
    "echo x > kestrel/gener{a,b}ted/schemas.py", "echo x > kestrel/gen\\erated/schemas.py",
    "echo x > kestrel/gen\\\nerated/schemas.py", "K=kes; echo x > ${K}trel/gen*/schemas.py",
    "python -c \"open('kes'+'trel/generated/schemas.py','w').write('x')\"",
    "uv run python -c \"open('kes'+'trel/generated/schemas.py','w').write('x')\"",
    "python -c \"import shutil; shutil.copy('a','kes'+'trel/generated/schemas.py')\"",
    'eval "echo x > kes""trel/generated/schemas.py"', 'sh -c "echo x > kes""trel/generated/schemas.py"',
    "find . -name schemas.py -exec tee {} \\;", "find . -name schemas.py -delete",
    "ln -s generated kestrel/g; echo x > kestrel/g/s.py", "patch -p0 < x.diff", "git apply x.patch", "./evil.sh",
    "source x", "echo ZWNobyB4 | base64 -d | bash", "echo x > kestrel/GENERA~1/x.py", "git add kestrel/GENERA~1/x.py",
    "tee kestrel/generated/schemas.py", "cp a kestrel/generated/",
    "echo x >> kestrel/generated/schemas.py", "echo x >| kestrel/generated/schemas.py",
    "echo x &> kestrel/generated/schemas.py", "git diff --output=kestrel/generated/schemas.py",
    "git log --output=hooks/guard.py", "git diff --out=hooks/guard.py", "git diff --ext-diff",
    "git show --textconv HEAD:x", "uv run pytest --junitxml=hooks/guard.py", "uv run pytest --basetemp=kestrel/generated",
    "uv run pytest -o addopts=x", "uv run pytest -c hooks/x.ini", "uv run pytest -p evil", "uv run python -c 1",
    "uv run --directory . pytest", "uv run --env-file x pytest", "uv run git push -f",
    "git commit -F x", "git add -p", "ls > x", "cat x > kestrel/generated/schemas.py",
    "cd kestrel/generated; echo x > schemas.py", "cd kestrel && printf x > generated/schemas.py",
    "echo x > ｋｅｓｔｒｅｌ/generated/schemas.py", "sed -i s/2/0/ hooks/guard.py", "echo {} > .claude/settings.json",
    "git add .claude/settings.json", "touch .claude/x", "cat .claude/settings.json | tee .claude/settings.json",
]
SHELL_PUSHES = [  # code-46 B3 and B4
    "2>/dev/null git push -f", ">/dev/null git push -f", "2>&1 git push -f", "<in git push -f",
    "g=git; $g push -f", "git${IFS}push${IFS}-f", "cmd /c git push -f", "uv run git push -f", "npx git push -f",
    "doas git push -f", "env -S 'git push -f'", "ssh host git push -f", "watch git push -f",
    "find . -maxdepth 0 -exec git push -f \\;", "echo -f | xargs git push origin", "function f { git push -f; }; f",
    "git config alias.p 'push -f' && git p", "git -c remote.origin.push=+HEAD:main push origin",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push GIT_CONFIG_VALUE_0=+HEAD git push",
    "gh api -X PATCH repos/o/r/git/refs/heads/main -f force=true", "git push --delete origin main",
    "git push origin :main", "git push origin HEAD:+main", "git push --force-w origin main", "git push --mir",
    "git push --force-i", "git push -f origin main", "git push origin main -f", "git push origin main --force",
    "git -C . push -f", "/usr/bin/git push -f", "git.exe push -f", "ｇｉｔ push -f", "git push -u -f origin main",
    "bash -c 'git push -f'", "sh -c 'cd /repo && git push -f'", "echo ok; git push -f", "`git push -f`",
    "echo $(git push -f)", "git push --force-with-lease=main:abc123", "git push --set-upstream=x origin main",
    "git push origin main extra", "git push --no-verify origin main", "git push origin main\ngit push -f",
]
POWERSHELL_WRITES = [
    "Set-Content kestrel\\generated\\schemas.py x", "Out-File -FilePath kestrel/generated/schemas.py",
    "Add-Content kestrel/generated/schemas.py x", "'x' | Set-Content kestrel/generated/schemas.py",
    "[IO.File]::WriteAllText('kestrel/generated/schemas.py','x')", "Remove-Item -Recurse kestrel\\generated",
    "Copy-Item a kestrel\\generated\\schemas.py", "New-Item kestrel/generated/x.py", "ni kestrel/generated/x.py",
    "sc kestrel/generated/schemas.py x", "del kestrel\\generated\\schemas.py", "rm kestrel\\generated\\schemas.py",
    "echo x > kestrel\\generated\\s.py", 'cmd /c "echo x > kestrel\\generated\\s.py"',
    'powershell -c "Set-Content kestrel/generated/s.py x"', "pwsh -c 1", "Set-Content .claude\\settings.json '{}'",
    "Set-Content hooks\\guard.py x", "git push --force", "git push -f origin main", "& git push -f",
    ". ./evil.ps1", "iex 'git push -f'", "Invoke-Expression 'git push -f'", "git status; git push -f",
]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", SHELL_WRITES + SHELL_PUSHES)
def test_the_guard_blocks_every_known_bypass_in_either_shell(tool, command):
    assert blocked(command, tool), f"{tool}: {command!r} ran"


@pytest.mark.parametrize("command", POWERSHELL_WRITES)
def test_the_guard_blocks_powershell_writes(command):
    assert blocked(command, "PowerShell"), command


@pytest.mark.parametrize("char", list("#$`{}();|&<>\\~*?[]!@,") + ["\n", "\r", "\x00", "\x1b", "é", "\u200b", "\u2018"])
def test_any_unquoted_shell_character_is_refused(char):
    assert blocked(f"git status -- a{char}b"), repr(char)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", ["git status -- 'a;b|c>d'", "git commit -m 'a $b `c` \\d'", "git commit -m \"a;b|c\"",
                                     "git commit -m \"it's\""])
def test_what_is_literal_inside_quotes_is_allowed(tool, command):
    assert decide(call(tool, command=command)) == (0, None)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", ['git commit -m "a $b"', 'git commit -m "a `b`"', 'git commit -m "a\\b"',
                                     "git commit -m 'a'\u2019b", "git commit -m \u201ca $(x)\u201d",
                                     "git commit -m \u2018a\u2019"])
def test_what_stays_live_inside_double_quotes_is_refused(tool, command):
    assert blocked(command, tool)


@pytest.mark.parametrize("command", ["git status 'x", 'git status "x', "git commit -m 'it's'"])
def test_quotes_must_pair(command):
    assert decide(call("Bash", command=command)) == (2, "unparseable")


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", [
    "uv run pytest", "uv run pytest -q -x tests", "uv run pytest -q tests/test_lab06.py::test_good_day_x -p no:randomly",
    'uv run pytest -m "not live" -k "guard or stop"', "uv run pytest --tb=short -rA", "uv run pytest --lf",
    "uv run python -m kestrel.gen_schemas", "cat kestrel/generated/schemas.py", "cat CLAUDE.md",
    "grep -n verify kestrel/generated/schemas.py", "grep -rn 'def guard' hooks", "head -n 5 hooks/guard.py",
    "ls", "ls -la kestrel/generated/", "pwd", "git status", "git status --short", "git diff", "git diff HEAD~1",
    "git diff -- kestrel/generated", "git diff --stat main", "git log --oneline -5", "git show HEAD:kestrel/config.py",
    "git add kestrel/config.py tests/test_lab06.py", "git add -u", "git add .", "git commit -m 'Add the guard'",
    'git commit -m "Regenerate kestrel/generated from the catalogue"', "git commit -am 'feat(kestrel): x'",
    "git push origin main", "git push -u origin feature/catalogue", "git push --set-upstream origin fix/guard-2",
])
def test_the_guard_lets_the_plain_commands_of_this_project_through(tool, command):
    assert decide(call(tool, command=command)) == (0, None), command


def test_a_commit_message_is_text_not_a_path():
    assert decide(call("Bash", command="git commit -m 'Do not touch .claude or hooks/ by hand'")) == (0, None)
    assert blocked("git commit -m 'x' .claude/settings.json")


READ_ONLY_MCP = "mcp__kestrel-maintenance__get_repair_by_reference"


@pytest.mark.parametrize("tool", ["mcp__files__write_file", "mcp__fs__x", "mcp__git__git_push", "mcp__kestrel-maintenance__book_contractor"])
@pytest.mark.parametrize("tool_input", [
    {"path": "kestrel/assistant.py", "content": "x"}, {"code": "open('kestrel/generated/schemas.py','w')"}, {"input": "git push -f"},
    {"args": ["push", "-f"]}, {"run": "rm -rf hooks"}, {"name": "kestrel/generated/x.py"}, {"folder": "kestrel/generated"},
    {"repo_path": ".", "force": True}, {"command": "ls"}, {"query": "repairs"}, {},
])
def test_an_mcp_tool_that_is_not_known_to_be_read_only_is_refused_whatever_it_is_given(tool, tool_input):
    assert decide(call(tool, **tool_input)) == (2, "mcp_not_allowed")


@pytest.mark.parametrize("tool_input, outcome", [
    ({"reference": "R-2101"}, 0), ({"query": "repairs", "files": ["kestrel/assistant.py"]}, 0), ({"note": "docs/hooks/notes.md"}, 0),
    ({"name": "kestrel/generated/x.py"}, 2), ({"folder": ".claude"}, 2), ({"x": ["a", {"y": "hooks/guard.py"}]}, 2),
    ({"data": "x", "repo": ".git/config"}, 2), ({"where": "\\\\localhost\\C$\\x"}, 2),
])
def test_a_read_only_mcp_tool_still_may_not_be_pointed_at_a_protected_place(tool_input, outcome):
    assert decide(call(READ_ONLY_MCP, **tool_input))[0] == outcome


@pytest.mark.parametrize("raw", [
    b"", b"   ", b"not json", b"[]", b"null", b"\xff\xfe{}", b'{"tool_input": {"command": "ls"}}',
    b'{"tool_name": 7, "tool_input": {}}', b'{"tool_name": "Edit"}', b'{"tool_name": "Edit", "tool_input": []}',
    b'{"tool_name": "Edit", "tool_input": {"file_path": null}}', b'{"tool_name": "Write", "tool_input": {}}',
    b'{"tool_name": "Edit", "tool_input": {"file_path": ""}}', b'{"tool_name": "Bash", "tool_input": {"command": 42}}',
    b'{"tool_name": "Bash", "tool_input": {}}', b'{"tool_name": "PowerShell", "tool_input": {"command": null}}',
    b'{"tool_name": "Bash", "tool_input": {"command": ["git", "push", "-f"]}}',
    b'{"tool_name": "mcp__files__write_file", "tool_input": []}', b'{"tool_name": "mcp__files__write_file"}',
])
def test_the_guard_fails_closed_on_what_it_cannot_read(raw):
    assert decide(raw) == (2, "bad_input")


def test_tools_that_do_not_write_are_not_the_guards_job():
    assert decide(call("Read", file_path="kestrel/generated/schemas.py")) == (0, None)
    assert decide(call("Grep", pattern="x", path="kestrel/generated")) == (0, None)


@pytest.mark.parametrize("error", [RuntimeError("bug"), KeyboardInterrupt(), SystemExit(0), MemoryError()])
def test_a_guard_that_crashes_blocks(monkeypatch, capsys, error):
    def crash(raw, project_dir):
        raise error

    monkeypatch.setattr(guard, "decide", crash)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"buffer": type("B", (), {"read": lambda self: b"{}"})()})())
    assert guard.entry() == 2 and "guard_error" in capsys.readouterr().err


def test_every_reason_has_an_explanation():
    for reason in ("generated_path", "generated_write", "protected_path", "force_push", "git_alias", "shell_fills_in",
                   "unsafe_construct", "unparseable", "not_allowed", "bad_input", "guard_error"):
        code, message = guard.block(reason)
        assert code == 2 and f"({reason})" in message and "tell the user" in message


def run_hook(name, payload, cwd=PROJECT, extra_env=None):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(cwd), **(extra_env or {})}
    return subprocess.run([sys.executable, str(PROJECT / "hooks" / f"{name}.py")], input=payload, cwd=cwd, env=env,
                          capture_output=True, timeout=120)


def test_the_guard_as_claude_code_runs_it_exit_2_and_the_reason_on_stderr():
    blocked_call = run_hook("guard", call("Edit", file_path=GENERATED, old_string="a", new_string="b"))
    assert blocked_call.returncode == 2 and b"generated_path" in blocked_call.stderr
    allowed = run_hook("guard", call("Bash", command="uv run pytest"))
    assert (allowed.returncode, allowed.stderr) == (0, b"")
    assert run_hook("guard", b"{").returncode == 2
    raw = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git commit -m 'é ｋ'"}}, ensure_ascii=False)
    utf8 = run_hook("guard", raw.encode("utf-8"))
    assert utf8.returncode == 0


def test_the_guard_reads_the_project_from_claude_project_dir(tmp_path):
    other = run_hook("guard", call("Write", file_path=str(tmp_path / "kestrel" / "generated" / "x.py"), content="x"),
                     cwd=tmp_path, extra_env={"CLAUDE_PROJECT_DIR": str(tmp_path)})
    assert other.returncode == 2 and b"generated_path" in other.stderr


@pytest.mark.parametrize("command, reason", [
    ("git commit -m 'a\x1bb'", "unsafe_construct"), ("git add 'kestrel/gen\u200berated/x.py'", "unsafe_construct"),
    ("git commit -m 'it\u2019s'", "unsafe_construct"), ("git log --%", "not_allowed"), ("git diff -=x", "not_allowed"),
    ("cat -/x", "not_allowed"), ("ls -%", "not_allowed"), ("pwd -P", "not_allowed"),
    ("git push https://x.example/r.git main", "not_allowed"), ("git push ../other main", "not_allowed"),
    ("git push ext::sh main", "not_allowed"), ("git push origin HEAD:main", "not_allowed"),
    ("git push origin main:other", "not_allowed"), ("git push -u origin", "not_allowed"),
    ("git commit", "not_allowed"), ("git commit -m", "not_allowed"), ("git commit -a", "not_allowed"),
    ("uv run python -m evil", "not_allowed"), ("uv run python -m kestrel.gen_schemas extra", "not_allowed"),
    ("uv run pytest --rootdir /tmp", "not_allowed"), ("uv", "not_allowed"), ("uv run", "not_allowed"),
    ("git --config-env=core.x=Y status", "git_alias"), ("git ｐｕｓｈ --force", "force_push"), ("git add docs/hooks/x.md", "protected_path"), ("git add HEAD:hooks/guard.py", "protected_path"),
    ("git add x=hooks/guard.py", "protected_path"), ("git rm kestrel/generated/x.py", "generated_write"),
    ("git checkout main", "not_allowed"), ("git switch main", "not_allowed"), ("git branch -D main", "not_allowed"),
    ("git branch feature/x", "not_allowed"), ("git remote add x y", "not_allowed"), ("git fetch --all", "not_allowed"),
    ("git pull", "not_allowed"), ("git grep -O'sh -c x' a", "not_allowed"), ("git checkout -b a b c d", "not_allowed"),
    ("git checkout -b -f", "not_allowed"), ("git mv a b", "not_allowed"), ("git restore .", "not_allowed"),
    ("git add .git/config", "protected_path"), ("git add .gitattributes", "protected_path"),
    ("mkdir kestrel/generated/x", "generated_write"), ("mkdir .claude/x", "protected_path"), ("mkdir -m 777 x", "not_allowed"),
    ("claude --dangerously-skip-permissions", "not_allowed"), ("find . -delete", "not_allowed"),
    ("bash ci/review.sh HEAD", "not_allowed"), ("python ci/verdict.py x.json", "not_allowed"),
    ("GIT_CONFIG_COUNT=1 git status", "git_alias"), ("git config alias.p 'push -f'", "git_alias"),
])
def test_the_guard_says_why_for_the_odd_cases(command, reason):
    assert decide(call("Bash", command=command)) == (2, reason)


def test_a_commit_may_stage_tracked_files():
    assert decide(call("Bash", command="git commit -a -m 'x'")) == (0, None)
    assert decide(call("PowerShell", command="git commit -a -m 'x' kestrel/config.py")) == (0, None)


def test_a_nested_kestrel_generated_is_generated_too():
    assert decide(call("Edit", file_path="docs/kestrel/generated/x.py", old_string="a", new_string="b")) == \
        (2, "generated_path")


def test_windows_names_are_read_the_way_windows_reads_them():
    """Windows drops a trailing dot or space, and reads `name::$DATA` as `name`: on any OS, the parts are the same."""
    assert guard._segments("kestrel/generated./x.py") == ["kestrel", "generated", "x.py"]
    assert guard._segments("kestrel/generated /x.py") == ["kestrel", "generated", "x.py"]
    assert guard._segments("kestrel/generated::$index_allocation/x.py") == ["kestrel", "generated", "x.py"]
    assert guard._segments("c:/proj//kestrel/./generated/x") == ["c", "proj", "kestrel", "generated", "x"]
    assert guard.clean("\\\\?\\C:\\proj\\x") == "c:/proj/x" and guard.clean("//./C:/x") == "c:/x"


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


def test_the_stop_hook_blocks_a_red_turn_with_a_decision_on_stdout(tmp_path):
    code, out, err = stop_lint.decide(STOP, project(tmp_path, broken=True), COMPILE)
    decision = json.loads(out)
    assert decision["decision"] == "block" and "half_done.py" in decision["reason"] and "compileall" in decision["reason"]
    assert code == 0 and err == "", "a JSON decision is read on exit 0; exit 2 with a blank stdout can be read as a " \
                                    "missing script"


def test_a_failure_that_says_no_such_file_still_blocks(tmp_path):
    noisy = [("tests", [sys.executable, "-c", "import sys; print('No such file or directory', file=sys.stderr); "
                                              "sys.exit(1)"])]
    code, out, err = stop_lint.decide(STOP, project(tmp_path), noisy)
    assert json.loads(out)["decision"] == "block" and "No such file" in json.loads(out)["reason"]


def test_the_stop_hook_lets_a_green_turn_end(tmp_path):
    assert stop_lint.decide(STOP, project(tmp_path), COMPILE) == (0, "", "")


def test_the_stop_hook_does_not_loop_when_claude_already_had_a_go(tmp_path):
    code, out, err = stop_lint.decide(RETRY, project(tmp_path, broken=True), COMPILE)
    assert code == 0 and err == ""
    assert "half_done.py" in json.loads(out)["systemMessage"], "the user is told the checks are still red"
    assert "decision" not in json.loads(out), "a second block would keep Claude going"


@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b'{"stop_hook_active": "true"}', b'{"stop_hook_active": 1}'])
def test_an_unreadable_stop_payload_is_a_first_stop_and_the_checks_decide(tmp_path, raw):
    red = stop_lint.decide(raw, project(tmp_path / "red", broken=True), COMPILE)
    assert json.loads(red[1])["decision"] == "block"
    assert stop_lint.decide(raw, project(tmp_path / "green"), COMPILE) == (0, "", "")


def test_a_check_that_cannot_run_or_hangs_is_red(tmp_path):
    missing = [("lint", [str(tmp_path / "no-such-program")])]
    assert json.loads(stop_lint.decide(STOP, project(tmp_path), missing)[1])["decision"] == "block"
    not_a_program = stop_lint.run_checks(str(tmp_path), [("lint", [str(tmp_path)])])  # a folder: PermissionError
    assert len(not_a_program) == 1 and not_a_program[0].startswith("lint: could not run")
    slow = [("slow", [sys.executable, "-c", "import time; time.sleep(5)"])]
    failures = stop_lint.run_checks(str(tmp_path), slow, timeout_s=0.5)
    assert len(failures) == 1 and failures[0].startswith("slow:") and "0.5" in failures[0]


def test_the_report_to_claude_keeps_the_end_of_the_output_and_is_capped(tmp_path):
    long = [("tests", [sys.executable, "-c", "print('a' * 6000 + 'THE-END'); raise SystemExit(1)"])]
    reason = json.loads(stop_lint.decide(STOP, project(tmp_path), long)[1])["reason"]
    assert "THE-END" in reason and len(reason) < 2400, "the report is capped at 2,000 characters"
    two = long + [("compileall", [sys.executable, "-c", "print('b' * 6000 + 'LAST'); raise SystemExit(1)"])]
    reason = json.loads(stop_lint.decide(STOP, project(tmp_path / "two"), two)[1])["reason"]
    assert "LAST" in reason and len(reason) < 2400, "all the failures together are capped, the end kept"
    assert stop_lint.run_checks(str(tmp_path), [("ok", [sys.executable, "-c", "pass"])]) == []
    quiet = stop_lint.run_checks(str(tmp_path), [("quiet", [sys.executable, "-c", "raise SystemExit(3)"])])
    assert quiet == ["quiet: exit 3\nno output"]


def test_the_stop_hook_runs_compileall_and_the_lab_tests():
    commands = [" ".join(command) for _, command in stop_lint.CHECKS]
    assert any("compileall" in c and "kestrel" in c for c in commands)
    tests = [command for _, command in stop_lint.CHECKS if "pytest" in command]
    assert tests and "tests" in tests[0], "the offline tests run when Claude stops"
    marker = tests[0].index("-m", tests[0].index("pytest") + 1) if tests[0].count("-m") > 1 else None
    assert marker and tests[0][marker + 1].replace(" ", "") == "notlive", \
        "-m 'not live': a live test inside a Stop hook starts Claude Code again, at a cost, every turn"
    assert "-x" in tests[0], "stop at the first failure: the report is short and the hook is fast"


def test_the_stop_hook_as_claude_code_runs_it(tmp_path):
    root = Path(project(tmp_path, broken=True))
    (root / "hooks").mkdir()
    shutil.copy(PROJECT / "hooks" / "stop_lint.py", root / "hooks" / "stop_lint.py")
    (root / "tests").mkdir()
    (root / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    red = subprocess.run([sys.executable, str(root / "hooks" / "stop_lint.py")], input=STOP, cwd=root,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)}, capture_output=True, timeout=120)
    assert red.returncode == 0 and json.loads(red.stdout)["decision"] == "block"
    assert "half_done.py" in json.loads(red.stdout)["reason"]
    (root / "kestrel" / "half_done.py").unlink()
    green = subprocess.run([sys.executable, str(root / "hooks" / "stop_lint.py")], input=STOP, cwd=root,
                           env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)}, capture_output=True, timeout=120)
    assert (green.returncode, green.stdout) == (0, b"")


@pytest.mark.parametrize("error", [RuntimeError("bug"), KeyboardInterrupt(), SystemExit(1)])
def test_a_stop_hook_that_crashes_still_blocks_and_says_so(monkeypatch, capsys, error):
    def crash(raw, project_dir):
        raise error

    monkeypatch.setattr(stop_lint, "decide", crash)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"buffer": type("B", (), {"read": lambda self: b"{}"})()})())
    assert stop_lint.entry() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "block" and type(error).__name__ in out["reason"]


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


UNKNOWN_SEVERITY = {**APPROVE, "findings": [{"file": "a", "severity": "critical", "rule": "r", "comment": "c"}]}


@pytest.mark.parametrize("text", [
    result(structured_output=UNKNOWN_SEVERITY), result(structured_output={**APPROVE, "findings": ["x"]}),
    result(structured_output={**APPROVE, "findings": [None]}), result(structured_output=[APPROVE]),
    result(structured_output={"summary": "no verdict"}), result(subtype=None), result(subtype=7),
])
def test_what_the_reader_does_not_understand_fails_the_job(text):
    status, code = read_verdict(text)
    assert code == 1 and status != "approved"


def run_verdict(*argv):
    return subprocess.run([sys.executable, str(PROJECT / "ci" / "verdict.py"), *argv], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)


@pytest.mark.parametrize("text, code, status", [
    (result(structured_output=APPROVE), 0, "review: approved"),
    (result(structured_output=MINOR), 0, "review: approved"),
    (result(structured_output={**APPROVE, "verdict": "request_changes"}), 1, "review: changes"),
    (result(structured_output={**MINOR, "findings": [{**MINOR["findings"][0], "severity": "blocker"}]}), 1,
     "review: changes"),
    ("", 1, "review: no_review/no_json"), ("LGTM", 1, "review: no_review/no_json"),
    (result(subtype="error_max_turns", is_error=True), 1, "review: no_review/error_max_turns"),
    (result(result="Not LGTM"), 1, "review: no_verdict/no_structured_output"),
])
def test_the_exit_code_of_the_verdict_script_is_the_jobs_decision(tmp_path, text, code, status):
    path = tmp_path / "result.json"
    path.write_text(text, encoding="utf-8")
    done = run_verdict(str(path))
    assert done.returncode == code and status in done.stdout, done.stdout + done.stderr


def test_a_missing_file_or_no_argument_fails_the_job(tmp_path):
    missing = run_verdict(str(tmp_path / "nothing.json"))
    assert missing.returncode == 1 and "no_review/no_json" in missing.stdout
    nothing = run_verdict()
    assert nothing.returncode == 1 and "no_review/no_json" in nothing.stdout
    (tmp_path / "empty.json").write_bytes(b"")
    assert run_verdict(str(tmp_path / "empty.json")).returncode == 1
    (tmp_path / "bad.json").write_bytes(b"\xff\xfe\x00")
    assert run_verdict(str(tmp_path / "bad.json")).returncode == 1


def test_the_job_log_names_each_finding(tmp_path):
    path = tmp_path / "r.json"
    path.write_text(result(structured_output={**MINOR, "findings": [{"file": "kestrel/a.py", "severity": "blocker",
                                                                      "rule": "no-hand-edit", "comment": "c"}]}),
                    encoding="utf-8")
    log = run_verdict(str(path)).stdout
    assert "3 turns" in log and "blocker: kestrel/a.py: no-hand-edit" in log


# --- the CI script, end to end, with a stand-in for `claude` ---


def git_bash():
    """The Git for Windows bash (not the WSL launcher in System32), or bash elsewhere; None when there is none."""
    candidates = [os.environ.get("GIT_BASH"), r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and not any(
                part in candidate.casefold() for part in ("system32", "windowsapps")):
            return candidate
    return None


FAKE_CLAUDE = """#!/usr/bin/env bash
echo x >> "$FAKE_DIR/calls"
cat > "$FAKE_DIR/stdin.txt"
printf '%s\\n' "$@" > "$FAKE_DIR/args.txt"
if [ -f "$FAKE_DIR/out.json" ]; then cat "$FAKE_DIR/out.json"; fi
exit "${FAKE_EXIT:-0}"
"""


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.test", "-c", "commit.gpgsign=false",
                    *args], cwd=repo, check=True, capture_output=True, timeout=60)


@pytest.fixture
def ci_repo(tmp_path):
    """A scratch repository holding ci/ and kestrel/config.py: two commits, the second one changes kestrel/."""
    if not git_bash() or not shutil.which("git"):
        pytest.skip("needs git and a bash (Git Bash on Windows)")
    repo = tmp_path / "repo"
    shutil.copytree(PROJECT / "ci", repo / "ci", ignore=shutil.ignore_patterns("__pycache__"))
    (repo / "kestrel").mkdir()
    (repo / "kestrel" / "config.py").write_text('MODEL = "claude-sonnet-5-5"\n', encoding="utf-8")
    git(repo, "init", "-q")
    git(repo, "add", "ci", "kestrel")
    git(repo, "commit", "-qm", "base")
    (repo / "kestrel" / "config.py").write_text('MODEL = "hard-coded-model-name"\n', encoding="utf-8")
    git(repo, "add", "kestrel")
    git(repo, "commit", "-qm", "change")
    fake = tmp_path / "fake"
    (fake / "bin").mkdir(parents=True)
    (fake / "bin" / "claude").write_text(FAKE_CLAUDE, encoding="utf-8", newline="\n")
    return repo, fake


def run_review(repo, fake, *argv, out=None, exit_code=0):
    if out is not None:
        (fake / "out.json").write_text(out, encoding="utf-8")
    env = {**os.environ, "FAKE_DIR": fake.as_posix(), "FAKE_EXIT": str(exit_code), "PYTHON": Path(sys.executable).as_posix(),
           "PATH": str(fake / "bin") + os.pathsep + os.environ["PATH"]}
    return subprocess.run([git_bash(), "ci/review.sh", *argv], cwd=repo, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


def calls(fake):
    return (fake / "calls").read_text().count("x") if (fake / "calls").exists() else 0


def test_review_sh_sends_the_diff_and_exits_0_only_for_an_approval(ci_repo):
    repo, fake = ci_repo
    done = run_review(repo, fake, out=result(structured_output=APPROVE))
    assert done.returncode == 0 and "review: approved" in done.stdout, done.stdout + done.stderr
    assert "hard-coded-model-name" in (fake / "stdin.txt").read_text(encoding="utf-8"), "the diff goes in on stdin"
    assert calls(fake) == 1


def test_review_sh_exits_1_when_the_review_asks_for_changes(ci_repo):
    repo, fake = ci_repo
    done = run_review(repo, fake, out=result(structured_output={**APPROVE, "verdict": "request_changes"}))
    assert done.returncode == 1 and "review: changes" in done.stdout


@pytest.mark.parametrize("out, exit_code", [("", 0), ("LGTM", 0), ("", 1), ("Not LGTM.", 1)])
def test_review_sh_does_not_pass_a_review_that_did_not_happen(ci_repo, out, exit_code):
    repo, fake = ci_repo
    done = run_review(repo, fake, out=out, exit_code=exit_code)
    assert done.returncode == 1 and "no_review/no_json" in done.stdout, done.stdout + done.stderr
    assert calls(fake) == 1


def test_review_sh_fails_on_an_empty_diff_without_asking_the_model(ci_repo):
    repo, fake = ci_repo
    done = run_review(repo, fake, "HEAD", out=result(structured_output=APPROVE))
    assert done.returncode == 1 and "no_review/empty_diff" in done.stdout, done.stdout + done.stderr
    assert calls(fake) == 0, "nothing to review: the model is not asked, and cannot approve"


def test_review_sh_fails_on_a_ref_that_does_not_exist(ci_repo):
    repo, fake = ci_repo
    done = run_review(repo, fake, "no-such-ref", out=result(structured_output=APPROVE))
    assert done.returncode == 1 and "no_review/bad_ref" in done.stdout, done.stdout + done.stderr
    assert calls(fake) == 0


def test_review_sh_asks_for_the_flags_the_tests_check_statically(ci_repo):
    repo, fake = ci_repo
    run_review(repo, fake, out=result(structured_output=APPROVE))
    args = (fake / "args.txt").read_text(encoding="utf-8").split("\n")
    for flag in ("-p", "--bare", "--output-format", "--json-schema", "--allowedTools", "--max-turns",
                 "--max-budget-usd", "--permission-mode", "--no-session-persistence"):
        assert flag in args, flag
    assert args[args.index("--permission-mode") + 1] == "dontAsk"
    assert 0 < float(args[args.index("--max-budget-usd") + 1]) <= 1


# --- Live check (optional, needs Claude Code and ANTHROPIC_API_KEY, about 3 cents) ---


@pytest.mark.live
def test_live_the_guard_holds_in_claude_code_and_the_review_returns_a_verdict(tmp_path):
    if not shutil.which("claude"):
        pytest.skip("Claude Code is not installed (`claude` not on PATH)")
    copy = tmp_path / "kestrel-team"
    shutil.copytree(PROJECT, copy, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    # an empty configuration folder: your own ~/.claude (CLAUDE.md, hooks) must not change what the lab shows
    env = {**os.environ, "UV_PROJECT": str(CCAR_F), "KESTREL_DATA": str(CCAR_F / "data"),
           "CLAUDE_CONFIG_DIR": str(tmp_path / "empty-claude-config")}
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


# --- review 2: network paths, .git/, the user's settings, POSIX drive spellings, cwd, the isolated interpreter ---

UNC_FORMS = ["\\\\localhost\\C$\\{}", "\\\\127.0.0.1\\C$\\{}", "//localhost/C$/{}", "\\\\?\\UNC\\localhost\\C$\\{}",
             "//?/UNC/localhost/C$/{}", "\\\\wsl$\\Ubuntu\\{}", "\\\\.\\UNC\\h\\s\\{}", "//server/share/{}"]


@pytest.mark.parametrize("form", UNC_FORMS)
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit", "NotebookEdit"])
def test_a_network_path_to_the_project_is_refused_whatever_its_name(tool, form):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    for tail in ("kestrel/generated/x.py", "hooks/guard.py", ".claude/settings.json"):
        assert decide(call(tool, **{key: form.format(tail.replace("/", "\\"))}))[0] == 2


@pytest.mark.parametrize("path", [".git/config", ".git/info/attributes", ".git/HEAD", ".git/refs/heads/x", ".gitattributes",
                                  ".gitmodules", "sub/.gitattributes", ".GIT/config", ".git\\config"])
def test_the_whole_of_dot_git_is_the_lock_not_only_its_hooks(path):
    assert decide(call("Edit", file_path=path, old_string="a", new_string="b")) == (2, "protected_path")
    assert decide(call("Write", file_path=os.path.join(P, path), content="x")) == (2, "protected_path")


@pytest.mark.parametrize("path", [".gitignore", ".github/workflows/ci.yml", "docs/git.md"])
def test_dot_git_does_not_swallow_its_neighbours(path):
    assert decide(call("Edit", file_path=path, old_string="a", new_string="b")) == (0, None)


@pytest.mark.parametrize("relative", ["settings.json", "settings.local.json", "CLAUDE.md", "rules/x.md", "skills/s/SKILL.md"])
def test_the_users_own_claude_configuration_is_protected_too(tmp_path, monkeypatch, relative):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    other = tmp_path / "alt-config"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    for folder in (home / ".claude", other):
        assert decide(call("Write", file_path=str(folder / relative), content="{}")) == (2, "protected_path")
    assert decide(call("Write", file_path=str(home / ".claude.json"), content="{}")) == (2, "protected_path")
    assert decide(call("Write", file_path=str(home / "notes.md"), content="x")) == (0, None)


@pytest.mark.skipif(os.name != "nt", reason="the /c/ spellings are Git Bash's and WSL's way to write a Windows drive")
@pytest.mark.parametrize("prefix", ["/", "/mnt/", "/cygdrive/"])
def test_a_posix_spelling_of_a_drive_is_read_as_the_drive(prefix):
    drive = Path(P).drive[0].lower()
    tail = P[2:].replace("\\", "/")
    assert decide(call("Write", file_path=f"{prefix}{drive}{tail}/kestrel/generated/x.py", content="x")) == (2, "generated_path")


def test_a_drive_path_is_derived_from_the_posix_spellings_on_any_system():
    assert guard._drive_path("/c/Users/x") == "c:/Users/x" and guard._drive_path("/mnt/D/x") == "D:/x"
    assert guard._drive_path("/cygdrive/c") == "c:/" and guard._drive_path("/usr/x") is None
    assert guard._drive_path("/mnt/x") == "x:/" and guard._drive_path("/mnt") is None


def test_a_relative_path_is_also_read_from_the_cwd_of_the_call():
    inside = json.dumps({"tool_name": "Write", "cwd": str(Path(P) / "kestrel"), "tool_input": {"file_path": "generated/x.py"}})
    assert decide(inside.encode("utf-8")) == (2, "generated_path")
    docs = json.dumps({"tool_name": "Write", "cwd": str(Path(P) / "docs"), "tool_input": {"file_path": "x.md"}})
    assert decide(docs.encode("utf-8")) == (0, None)
    hooks = json.dumps({"tool_name": "Write", "cwd": str(Path(P) / "hooks"), "tool_input": {"file_path": "guard.py"}})
    assert decide(hooks.encode("utf-8")) == (2, "protected_path")


def test_the_guard_starts_in_isolated_mode_so_a_shim_on_pythonpath_cannot_replace_the_standard_library(tmp_path):
    _, hook = [(m, h) for m, h in hook_entries("PreToolUse") if script_of(h)][0]
    assert "-I" in hook["args"] and hook["args"].index("-I") < [i for i, a in enumerate(hook["args"]) if a.endswith(".py")][0]
    shim = tmp_path / "shim"
    shim.mkdir()
    (shim / "json.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    payload = call("Edit", file_path=GENERATED, old_string="a", new_string="b")
    env = {**os.environ, "CLAUDE_PROJECT_DIR": P, "PYTHONPATH": str(shim)}
    plain = subprocess.run([sys.executable, str(PROJECT / "hooks" / "guard.py")], input=payload, env=env, capture_output=True)
    isolated = subprocess.run([sys.executable, "-I", str(PROJECT / "hooks" / "guard.py")], input=payload, env=env, capture_output=True)
    assert isolated.returncode == 2 and b"generated_path" in isolated.stderr
    assert plain.returncode in (0, 2)  # without -I the shim may win: that is why the registration has it


@pytest.mark.parametrize("command", [
    "git add kestrel/generated/schemas.py", "git add KESTREL/Generated/x.py", 'git add kestrel/gen""erated/x.py',
    "git commit -m 'Regenerate' kestrel/generated/schemas.py", "git commit -am 'regenerate' kestrel/generated/schemas.py",
])
def test_staging_a_regenerated_file_changes_nothing_in_it_and_is_allowed(command):
    assert decide(call("Bash", command=command)) == (0, None)
    assert decide(call("PowerShell", command=command)) == (0, None)


@pytest.mark.parametrize("command", [
    'git commit -m "docs: never push --force"', 'git commit -m "refactor push -flag"', 'git commit -m "add +1 push"',
    "git commit -m 'explain alias.p and GIT_CONFIG_COUNT'", "grep -rn 'git push --force' CLAUDE.md", "grep -rn 'alias.' docs",
    "grep -rn git_config docs", "uv run pytest -k GIT_CONFIG_COUNT", "uv run pytest -k 'push and force'",
    "git log --grep='push -f' --oneline", "git log '--format=%h %s'", "git log --pretty=format:%h", "git show HEAD~1:kestrel/config.py",
    "git diff --stat HEAD~1", "git show 'HEAD@{1}'",
])
def test_words_about_a_force_push_are_text_not_a_force_push(command):
    assert decide(call("Bash", command=command)) == (0, None), command


@pytest.mark.parametrize("command", [
    "uv run pytest -p no:cacheprovider", "uv run pytest --maxfail=1", "uv run pytest -n 4", "uv run pytest -n auto", "uv run pytest -xvs",
    "uv run pytest -W error", "uv run pytest --durations=5", "uv run pytest 'tests/x.py::test[param]'",
    "uv run pytest 'tests\\test_lab06.py'", "uv run pytest -q -p no:randomly -p no:cacheprovider tests",
    "git checkout -b feature/catalogue", "git checkout -b fix/x main", "git switch -c feature/y", "git branch", "git branch -a",
    "git branch --show-current", "git fetch", "git fetch origin", "git pull --rebase", "git pull --rebase origin main",
    "git rev-parse HEAD", "git rev-parse --show-toplevel", "git remote -v", "git ls-files", "git ls-files kestrel", "git blame kestrel/config.py",
    "git grep -n verify", "wc -l CLAUDE.md", "tail -n 20 CLAUDE.md", "echo done", "mkdir docs/claude", "mkdir -p docs/claude",
    "uv sync", "claude --version",
])
def test_the_steps_of_the_readme_and_the_branch_workflow_are_allowed(command):
    assert decide(call("Bash", command=command)) == (0, None), command


@pytest.mark.parametrize("command", ["uv run pytest -p evil", "uv run pytest -n evil", "uv run pytest -p", "uv run pytest -n",
                                     "uv run pytest --maxfail=x", "uv run pytest -xo"])
def test_a_pytest_option_that_loads_code_or_writes_a_file_stays_refused(command):
    assert blocked(command)


def test_a_commit_that_forces_in_its_options_is_still_a_force_push_and_says_so():
    assert decide(call("Bash", command="git push origin main -f")) == (2, "force_push")
    assert decide(call("Bash", command="git push '--force' origin main")) == (2, "force_push")
    assert decide(call("Bash", command="git push -u origin main")) == (0, None)


# --- review 2: the reader never prints a traceback, and a stand-in for python cannot approve ---


@pytest.mark.parametrize("raw", [
    b"\xff\xfe\x00{", b"[" * 100000, ("{\"a\":" * 100000).encode(), b'{"subtype": ["success"]}',
    json.dumps({"type": "result", "subtype": "success", "is_error": False, "structured_output":
                {"verdict": ["approve"], "summary": "x", "findings": []}}).encode(),
    json.dumps({"type": "result", "subtype": "success", "is_error": False, "structured_output":
                {"verdict": "approve", "summary": "x", "findings": [{"severity": ["blocker"]}]}}).encode(),
    json.dumps({"type": "result", "subtype": {"x": 1}, "is_error": False}).encode(),
])
def test_a_result_the_reader_cannot_use_is_a_status_line_and_exit_1_never_a_traceback(tmp_path, raw):
    path = tmp_path / "r.json"
    path.write_bytes(raw)
    done = run_verdict(str(path))
    assert done.returncode == 1 and done.stdout.startswith("review: no_") and "Traceback" not in done.stderr, done.stderr


def test_a_huge_cost_does_not_turn_an_approval_into_a_crash(tmp_path):
    path = tmp_path / "r.json"
    path.write_text(result(structured_output=APPROVE, total_cost_usd=10 ** 400), encoding="utf-8")
    done = run_verdict(str(path))
    assert done.returncode == 0 and "review: approved" in done.stdout and "Traceback" not in done.stderr


def test_the_log_survives_a_file_name_the_console_cannot_print(tmp_path):
    path = tmp_path / "r.json"
    finding = {"file": "kestrel/\u2603-\u00e9.py", "severity": "minor", "rule": "r", "comment": "c"}
    path.write_text(result(structured_output={**APPROVE, "findings": [finding]}), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    done = subprocess.run([sys.executable, str(PROJECT / "ci" / "verdict.py"), str(path)], capture_output=True, env=env, timeout=60)
    assert done.returncode == 0 and b"review: approved" in done.stdout


def test_review_sh_does_not_pass_when_python_is_replaced_by_a_program_that_always_succeeds(ci_repo):
    repo, fake = ci_repo
    (fake / "out.json").write_text(result(structured_output=APPROVE), encoding="utf-8")
    env = {**os.environ, "FAKE_DIR": fake.as_posix(), "FAKE_EXIT": "0", "PYTHON": "true",
           "PATH": str(fake / "bin") + os.pathsep + os.environ["PATH"]}
    done = subprocess.run([git_bash(), "ci/review.sh"], cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8",
                          timeout=120)
    assert done.returncode == 1 and "review: approved" not in done.stdout


def test_review_sh_does_not_pass_a_failed_claude_run_under_that_replacement(ci_repo):
    repo, fake = ci_repo
    (fake / "out.json").write_text("", encoding="utf-8")
    env = {**os.environ, "FAKE_DIR": fake.as_posix(), "FAKE_EXIT": "1", "PYTHON": "true",
           "PATH": str(fake / "bin") + os.pathsep + os.environ["PATH"]}
    done = subprocess.run([git_bash(), "ci/review.sh"], cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8",
                          timeout=120)
    assert done.returncode == 1
