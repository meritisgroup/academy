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
from fnmatch import fnmatchcase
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
    commands = [hook["command"] for group in hooks if "Bash" in group.get("matcher", "") for hook in group["hooks"]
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
    loose = [rule for rule in rules("allow") + [r for r in rules("deny") if "git push" in r]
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


def pattern_matches(rule: str, command: str) -> bool:
    """A permission rule `Tool(pattern)` against a command, `*` matching anything (a trailing ` *` also the bare command)."""
    body = rule.split("(", 1)[1].rsplit(")", 1)[0]
    return fnmatchcase(command, body) or (body.endswith(" *") and command == body[:-2])


def denied(command: str, tool: str = "Bash") -> bool:
    return any(rule.startswith(f"{tool}(") and pattern_matches(rule, command) for rule in rules("deny"))


@pytest.mark.parametrize("pattern", [".claude/**", ".env*"])
@pytest.mark.parametrize("tool", ["Edit", "Write"])
def test_claude_cannot_rewrite_its_own_lock_or_the_secret(tool, pattern):
    """An empty guard.py exits 0 for everything: the file tools must not reach .claude/ or .env."""
    assert {f"{tool}({pattern})", f"{tool}(./{pattern})", f"{tool}(**/{pattern})"} & set(rules("deny"))


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("command", ["cat .claude/hooks/guard.py", "cp x .claude/settings.json", "type .env.local",
                                     "cat .env", "uv run pytest --co > .claude/hooks/guard.py"])
def test_a_shell_command_naming_the_lock_or_the_secret_is_denied(tool, command):
    assert denied(command, tool)


@pytest.mark.parametrize("command", [
    "git diff --output=.claude/hooks/guard.py HEAD HEAD", "git diff HEAD --output x", "git diff --ext-diff",
    "uv run pytest --junitxml=larkspur/cost.py", "uv run pytest -q --junit-xml x",
])
def test_no_allowed_command_can_write_a_file_by_an_option(command):
    """`git diff *` and `uv run pytest *` both match these: only a deny rule (deny wins) can carve them out."""
    allowed = [rule for rule in rules("allow") if pattern_matches(rule, command)]
    assert allowed, f"control: an allow rule matches {command}"
    assert denied(command)


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_the_push_is_denied_in_both_shell_tools(tool):
    assert denied("git push", tool) and denied("git push origin main", tool)


def test_the_allow_list_is_the_commands_the_lab_needs():
    prefixes = ("Bash(uv run pytest ", "Bash(uv run python -m larkspur models)", "Bash(git status", "Bash(git diff",
                "Bash(git commit -m ")
    assert rules("allow") and all(rule.startswith(prefixes) for rule in rules("allow"))
    assert not any(rule.startswith("PowerShell(") for rule in rules("allow")), "nothing is pre-approved in PowerShell"


def test_the_hook_is_registered_to_fail_closed():
    """Claude Code 2.1.295+: with `onFailure: block` a hook that fails to start, crashes or times out blocks the call.
    Without it, a missing `python` or a crash lets the command run (docs: hooks, "Block the action when a hook fails")."""
    [group] = [g for g in settings()["hooks"]["PreToolUse"] if "guard.py" in json.dumps(g)]
    assert set(group["matcher"].split("|")) == {"Bash", "PowerShell"}, "the PowerShell tool is a shell too"
    [hook] = group["hooks"]
    assert hook["onFailure"] == "block"
    assert isinstance(hook["timeout"], int) and 0 < hook["timeout"] <= 30, "the default timeout is 600 s"
    assert "$CLAUDE_PROJECT_DIR" in hook["command"] and ".claude/hooks/guard.py" in hook["command"]


def test_what_the_rules_allow_the_hook_lets_through():
    """The two layers agree: an allow rule the hook blocks would be a prompt-free command that never runs."""
    for command in ["uv run pytest -q", "uv run python -m larkspur models", "git status", "git diff",
                    "git diff HEAD -- larkspur", "git commit -m 'Count the cache read'"]:
        assert [rule for rule in rules("allow") if pattern_matches(rule, command)], f"no rule allows {command}"
        assert run(guard.check, command) is None, f"the hook blocks what the rules allow: {command}"


# --- Step 3: a hook for what a rule cannot see ---


def load_guard():
    spec = importlib.util.spec_from_file_location("lab06_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()

# What the hook names plainly: the reason is the one the README's table gives.
SECRET_READS = [
    "cat .env", "less ./.env", "head -n 3 .env", "cat .ENV", "cat ./config/../.env", "cat .env.local",
    'cat ".env"', "cat '.e''nv'", 'cat .e""nv', "cp .env /tmp/k", "source .env", "grep KEY .env", "env cat .env",
    "cat\t.env", "cat ENV~1", "ls ENV~1.LOC", "cat \uff0e\uff45\uff4e\uff56", "cat .env # it's the config",
    'python -c "print(open(\'.env\').read())"', 'bash -c "cat .env"', "git show HEAD:.env", "git diff -- .e''nv",
    "uv run pytest .env", "uv run pytest -k env .ENV.local",
]
PROTECTED_FILES = [
    "cat .claude/hooks/guard.py", "git diff --output=.claude/hooks/guard.py HEAD HEAD", "ls .CLAUDE", "ls .cl''aude",
    "uv run pytest --junitxml=.claude/hooks/guard.py", "git add .claude/settings.json", "ls \uff0eclaude",
]
FORCE_PUSHES = [
    "git push -f origin main", "git push --force origin feature/review", "git push --force-with-lease",
    "git push --force-with-lease=main:abc123 origin main", "git push -uf origin feature/review",
    "git -C . push origin +main", "git push origin +main:main", "git push --mirror", "git push origin main --force",
    "git push --force-if-includes origin main", "env git push -f", "command git push --force", "timeout 5 git push -f",
    "FOO=1 git push -f", "bash -c 'git push -f'", "echo `git push -f`", "cd larkspur && git push -f",
    "/usr/bin/git push -f", "GIT push -f", "git push --force-w origin main", "git push --mirr", "git push --for",
    "git push --f", "git push --mi", "git 'push' -f", 'git "push" --force', "git 'push' --mir", "echo --force | xargs git push origin main", "find . -maxdepth 0 -exec git push -f \\;",
    "git push origin {+,}main", "git push --forc{e,}", "bash -c \"git\tpush\t-f\"", "cmd /c git push -f",
    "winpty git push -f", "uv run git push -f", "npx git push -f", "watch git push -f", "ssh host git push -f",
    "python -c \"import subprocess;subprocess.run(['git','push','-f'])\"", "node -e \"require('child_process')\" git push -f",
    "2>/dev/null git push -f", ">/dev/null git push --force origin main", "< in git push -f",
    "echo a#b; git push --force", "echo $#; git push -f", "sudo git push -f", "nohup git push -f",
    "git\\\npush -f", "git push -f  # a comment", "git push origin HEAD:refs/heads/x --force", "git push --FORCE",
]
HIDDEN = {  # the reason is the README's: what the shell would fill in or do, and what the guard cannot read
    "git -c alias.p='push -f' p origin main": "git_alias", "git --config-env=alias.x=X x": "git_alias",
    "git config alias.fp 'push --force'; git fp": "git_alias", "git config alias.fp push": "git_alias",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p GIT_CONFIG_VALUE_0='push -f' git p": "git_alias",
    "GIT_CONFIG_GLOBAL=x git status": "git_alias", "git status alias.x": "git_alias",
    "git --config-env=core.pager=x status": "git_alias",
    "CMD=push; git $CMD -f": "unsafe_construct", "git $CMD -f": "shell_fills_in", "git $(echo push) -f": "shell_fills_in",
    "git push origin `whoami`": "shell_fills_in", 'git commit -m "$HOME"': "shell_fills_in",
    'git commit -m "`id`"': "shell_fills_in", "echo $'\\x2eenv'": "shell_fills_in",
    'git commit -m "a\\"b"': "shell_fills_in", "git status $": "shell_fills_in",
    "git push 'unclosed": "unparseable", 'echo "unclosed': "unparseable", "git commit -m \"it's": "unparseable",
}
# Every bypass of the review of 17 Dec 2026 (and the older ones): whatever the reason, the command does not run.
BYPASSES = [
    "echo a#b; cat .env", "echo $#; cat .env", "cat .e\\\nnv", "cat .e\\\r\nnv", "cat {.,}env", "cat .{env,x}",
    "cat $'\\x2eenv'", "x=nv; cat .e$x", "cat .e$(echo nv)", "find . -maxdepth 1 -name '*env*' -exec cat {} \\;",
    "python -c \"print(open('.en'+'v').read())\"", "grep -r LIVE .", "grep -r LIVE", "tar cf - .", "ls -A | xargs cat",
    "cat *", "cat .en?", "cat .[e]nv", "cat .e*", "cat .e\\nv", "F=.env; cat $F", "F='.e''nv'; cat $F",
    "cat $(echo .env)", "cat `echo .env`", "cat <.env", "cat<.env", "< .env cat", "cat .env>x", "ls > x",
    "ls; ls", "ls && ls", "ls || ls", "ls | cat", "ls &", "(ls)", "ls\nls", "ls\r", "ls ~", "ls ~/.ssh", "ls !x",
    "ls @x", "ls a,b", "ls #x", "ls \\x", "ls {a,b}", "ls [a]", "ls ?", "ls *", "echo hi", "cat README.md",
    "head README.md", "env", "printenv HOME", "python -m larkspur models", "python -c 'print(1)'", "uv run python -c 1",
    "uv run python -m larkspur.review", "uv run python -m larkspur models --x", "uv --directory x run pytest",
    "uv run --env-file x pytest", "uv run --with x pytest", "uv run pytest --junitxml=x", "uv run pytest --junit-xml x",
    "uv run pytest -o addopts=x", "uv run pytest -c x.ini", "uv run pytest -p evil", "uv run pytest -p", "uv run pytest -k",
    "uv run pytest --rootdir=/", "uv run pytest --basetemp=x", "uv run pytest --result-log=x", "uv sync",
    "uv run pytest;rm x", "git diff --output=x HEAD HEAD", "git diff --output x", "git diff --out=x", "git diff --ou=x",
    "git diff --o=x", "git diff --ext-diff", "git diff --ex", "git diff --e", "git diff --ext", "git log --output=x",
    "git show --output=x HEAD", "git diff HEAD~1", "git diff --no-index -- x y*", "git -C . status", "git -c x=y status",
    "git --git-dir=x status", "git --work-tree=x status", "git -P status", "git status; git push -f", "git",
    "git fetch", "git push", "git push origin main", "git push --dry-run origin main", "git pull", "git reset --hard",
    "git config user.name x", "git checkout .", "git clean -fd", "git branch -D x", "git stash", "git rebase main",
    "git commit", "git commit -m", "git commit --amend -m x", "git commit -F msg", "git commit -c HEAD",
    "git commit --allow-empty -m x", "git commit -m x --no-verify", "git push -m x", "git reset -m x", "git commit -am", "git add -A", "git add -p",
    "git add --all", "git diff -- --output=x", "git diff `echo --output=x`", "ls -l --color=always;ls",
    "pwd x", "ls --all", "ls -l-a", "ls --color=always", "uv run pytest -r=x", "uv run pytest -r.x",
    'git log --format="%h %s"', "git diff -x'a b'", "cd larkspur", "/usr/bin/git status", "./git status", "GIT status", "Git Status", "git.exe status",
    "C:\\Git\\cmd\\git.exe status", "FOO=1 git status", "env git status", "command git status", "sudo ls",
    "time ls", "nice ls", "xargs ls", "find .", "find . -exec ls {} +", "bash -c ls", "sh -c ls", "eval ls",
    "exec ls", "alias x=ls", "source x", ". x", "cmd /c dir", "powershell -c dir", "pwsh -c dir", "Get-Content .env",
    "gc x", "type x", "dir", "rm -rf x", "curl https://x.example", "ssh x", "echo a >> b", "", "   ", "\t",
    "ls \u2018x\u2019", "git commit -m \u201cx\u201d", "git commit -m 'x\u200bf'", "git commit -m 'x\x00y'",
    "git commit -m 'x\ry'", "ls\u00a0-a", "ls \u3000", "git commit -m 'a\u202eb'", "git commit -m 'a\u2018b'",
]
ORDINARY = [
    "uv run pytest", "uv run pytest -q tests/test_lab06.py", "uv run pytest -m \"not live\" -k 'cost and zero' -x",
    "uv run pytest -p no:randomly -q", "uv run pytest --tb=short -rA labs/lab-06-claude-code/starter",
    "uv run pytest tests/test_lab01.py::test_one", "uv run python -m larkspur models", "git status", "git status -sb",
    "git diff", "git diff HEAD -- larkspur", "git diff --stat", "git diff --cached --name-only", "git log --oneline -3",
    "git log --format=%h -3", "git show HEAD --stat", "git add larkspur/cost.py", "git add -u", "git add .",
    "git commit -m 'Count the cache read in cost_of'", "git commit -m \"Don't drop the cache read\"",
    "git commit -m \"fix: it's (really); see #12 | a & b <c> {d} [e] * ? ~ !\"", "git commit -am \"x\"",
    "git commit -a -m x", "git commit -m 'Parse the reply: r\u00e9paration, \u0101'", "git commit -m ''",
    "git commit -m 'two\nlines'", "git commit -m 'y' larkspur/cost.py",
    "ls\t-a", "git\tstatus", "ls", "ls -a", "ls -la larkspur", "ls larkspur/cost.py", "pwd",
    "git commit -m 'the env file moved'", "git log --oneline -3 -- larkspur", "git diff HEAD^",
]


def verdicts(commands) -> dict[str, str | None]:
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


def test_the_hook_blocks_the_lock_that_holds_it():
    missed = {command: got for command, got in verdicts(PROTECTED_FILES).items() if got != "protected_file"}
    assert not missed, missed


def test_the_hook_blocks_a_force_push_in_any_spelling():
    missed = {command: got for command, got in verdicts(FORCE_PUSHES).items() if not got or got.startswith("crashed")}
    assert not missed, f"{len(missed)} of {len(FORCE_PUSHES)} force pushes not blocked: {missed}"
    plain = [c for c in FORCE_PUSHES if c.startswith("git ") and "{" not in c and "\\" not in c]
    wrong = {c: v for c, v in verdicts(plain).items() if v != "force_push"}
    assert not wrong, f"a plain `git push` with a force option is `force_push`: {wrong}"


def test_the_hook_blocks_what_the_shell_would_fill_in_or_it_cannot_read():
    assert verdicts(list(HIDDEN)) == HIDDEN


def test_the_hook_blocks_every_bypass_found_in_the_december_audit():
    """A deny-list of command strings is not a boundary: each of these got past one, and none gets past the allowlist."""
    missed = {command: got for command, got in verdicts(BYPASSES).items() if not got or got.startswith("crashed")}
    assert not missed, f"{len(missed)} of {len(BYPASSES)} commands got through: {missed}"


def test_the_hook_lets_the_commands_of_the_lab_through():
    """A guard that blocks ordinary work gets switched off: the apostrophe in a commit message is the proof."""
    assert run(guard.check, "git -C . push -f origin main"), "control: the guard blocks something at all"
    assert verdicts(ORDINARY) == {command: None for command in ORDINARY}


UNQUOTED = list("#{}();|&<>~*?[]!@,\\") + ["$", "`", "\n", "\r", "\x00", "\x1b", "\u00e9", "\u00a0", "\u200b", "\u2018"]


@pytest.mark.parametrize("char", UNQUOTED)
def test_an_unquoted_shell_character_is_a_block_wherever_it_stands(char):
    """Each character of the list is refused alone, not only as part of a known attack."""
    for command in (f"ls a{char}b", f"ls {char}", f"git status {char}", f"uv run pytest {char}x", f"ls -a{char}"):
        assert run(guard.check, command) is not None, repr(command)


@pytest.mark.parametrize("char", list("#{}();|&<>~*?[]!@,") + ["\n", "'", "\u00e9", "\u0101", "%", ":", "="])
def test_inside_quotes_the_same_characters_are_text(char):
    """Only a character that stays live inside the quotes is refused there: the guard does not over-block a message."""
    for command in (f'git commit -m "a{char}b"', f"git commit -m 'a{char}b'"):
        if char == "'" and command.endswith("'a'b'"):
            continue  # a single quote cannot be inside single quotes
        assert run(guard.check, command) is None, repr(command)


@pytest.mark.parametrize("char", ["$", "`", "\\", "\u2018", "\u2019", "\u201c", "\u201d", "\u201a", "\u201b", "\u201e",
                                  "\x00", "\x1b", "\r", "\u200b", "\u202e", "\ufeff"])
def test_inside_quotes_what_stays_active_or_reads_differently_is_a_block(char):
    for command in (f'git commit -m "a{char}b"', f"git commit -m 'a{char}b'"):
        if char in "$`\\" and command.endswith("'a" + char + "b'"):
            continue  # in single quotes these three are text
        assert run(guard.check, command) is not None, repr(command)


@pytest.mark.parametrize("command", ["git status", "uv run pytest", "ls", "pwd"])
def test_each_allowed_program_is_allowed_only_spelt_exactly(command):
    program, rest = command.split(" ", 1) if " " in command else (command, "")
    for spelling in (program.upper(), program.title(), f"/usr/bin/{program}", f"./{program}", f"{program}.exe",
                     f"env {program}", f"FOO=1 {program}", f"command {program}", f"sudo {program}", f"time {program}",
                     f"nice {program}", f"nohup {program}", f"xargs {program}", f"timeout 5 {program}",
                     f"exec {program}", f"eval {program}", f"bash -c {program}", f"{program}x"):
        assert run(guard.check, f"{spelling} {rest}".strip()) is not None, spelling


@pytest.mark.parametrize("option", ["--output", "--output=x", "--out", "--ou", "--o", "--ext-diff", "--ext", "--ex", "--e"])
@pytest.mark.parametrize("sub", ["diff", "log", "show"])
def test_an_option_that_writes_a_file_or_runs_a_program_is_a_block_even_abbreviated(sub, option):
    assert run(guard.check, f"git {sub} {option}") == "not_allowed"
    assert run(guard.check, f"git {sub} HEAD {option}") == "not_allowed"
    assert run(guard.check, f"git {sub} --oneline") is None, "the option is refused, not its look-alikes"


@pytest.mark.parametrize("arg", ["--junitxml=x", "--junit-xml", "-o", "-c", "-p", "--rootdir=/", "--basetemp=x", "--ini",
                                 "--override-ini=x", "--confcutdir=x", "--debug", "--pastebin=all", "--html=x",
                                 "--no-header", "-W", "--import-mode=x", "-n", "--durations=3", "--report-log=x"])
def test_pytest_runs_with_a_short_list_of_options_only(arg):
    assert run(guard.check, f"uv run pytest -q {arg}") == "not_allowed"


@pytest.mark.parametrize("command", ["git commit", "git commit -m", "git commit -am", "git commit --amend -m x",
                                     "git commit -F x", "git commit -c HEAD", "git commit -a", "git add -A", "git add -p",
                                     "git push", "git fetch", "git reset", "git -C . status", "git -c a=b status", "git"])
def test_git_is_limited_to_its_subcommands_and_options(command):
    assert run(guard.check, command) is not None, command


def run_hook(stdin: str | bytes, cwd: Path) -> subprocess.CompletedProcess:
    """Runs the hook as Claude Code does: the call on stdin, the project directory in the environment."""
    # PYTHONIOENCODING: a Windows locale (cp1252) for the hook's own stdin, so a hook that reads it as text breaks here
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(LAB), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    done = subprocess.run([sys.executable, str(GUARD)], input=data, capture_output=True, cwd=cwd, env=env)
    return subprocess.CompletedProcess(done.args, done.returncode, done.stdout.decode("utf-8", "replace"),
                                       done.stderr.decode("utf-8", "replace"))


def call(command: object, tool: str = "Bash") -> str:
    tool_input = {"command": command, "description": "x"} if tool in ("Bash", "PowerShell") else {"file_path": "README.md"}
    return json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(LAB),
                       "tool_input": tool_input, "permission_mode": "default", "tool_use_id": "toolu_1"},
                      ensure_ascii=False)  # real UTF-8 bytes on stdin, not \\u escapes


def test_the_hook_blocks_with_exit_2_and_its_reason_on_stderr(tmp_path):
    for command, reason in [("cat .env", "secret_file"), ("git -C . push --force origin main", "force_push")]:
        done = run_hook(call(command), tmp_path)
        assert done.returncode == 2, f"exit {done.returncode} for {command}: only exit 2 blocks"
        assert reason in done.stderr, "stderr is the reason Claude reads"


def test_the_apostrophe_that_let_the_key_out(tmp_path):
    """Hugo's hook crashed on this command (shlex: no closing quotation), exited 1, and the command ran."""
    done = run_hook(call("cat .env # it's the config"), tmp_path)
    assert done.returncode == 2 and "Traceback" not in done.stderr
    assert run_hook(call("git commit -m \"Don't drop the cache read\""), tmp_path).returncode == 0, "and no false alarm"


def test_the_hook_reads_utf_8_whatever_the_locale(tmp_path):
    """U+0101 is bytes c4 81 in UTF-8; cp1252 has no 0x81: a locale decoder would crash and block a clean commit."""
    assert run_hook(call("git commit -m 'ā'"), tmp_path).returncode == 0
    assert run_hook(call("git commit -m 'Réparation du frein'"), tmp_path).returncode == 0


@pytest.mark.parametrize("command, code", [("Get-Content .env", 2), ("git push -f", 2), ("gc .claude/settings.json", 2),
                                           ("uv run pytest -q", 0), ("git status", 0)])
def test_the_powershell_tool_goes_through_the_same_guard(tmp_path, command, code):
    assert run_hook(call(command, tool="PowerShell"), tmp_path).returncode == code


def test_a_tool_that_is_not_a_shell_is_not_the_hooks_business(tmp_path):
    assert run_hook(call("cat .env", tool="Write"), tmp_path).returncode == 0


def test_the_hook_lets_ordinary_calls_and_other_tools_through(tmp_path):
    assert run_hook(call("git push -f"), tmp_path).returncode == 2, "control: the hook blocks something at all"
    assert run_hook(call("uv run pytest"), tmp_path).returncode == 0
    assert run_hook(call(None, tool="Read"), tmp_path).returncode == 0, "the Read tool is the deny rules' job"


@pytest.mark.parametrize("stdin", [
    "", "not json", "null", "[]", "42", '"cat .env"', '{"tool_input": {"command": "ls"}}',
    '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": null}', '{"tool_name": "Bash", "tool_input": "ls"}',
    '{"tool_name": "Bash", "tool_input": {"command": 7}}', '{"tool_name": "Bash", "tool_input": {"command": null}}',
    '{"tool_name": 3, "tool_input": {"command": "ls"}}', b'\xff\xfe{"tool_name": "Bash"}',
    b'\xff\xfe{"tool_name": "Bash", "tool_input": {"command": "ls"}}',  # clean JSON once the junk is ignored: still a block
    '{"tool_name": "PowerShell", "tool_input": {"command": 7}}', '{"tool_name": "PowerShell"}',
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


@pytest.mark.parametrize("error", [SystemExit(0), KeyboardInterrupt(), RuntimeError("bug"), RecursionError()])
def test_even_an_exit_or_an_interrupt_inside_the_hook_is_a_block(monkeypatch, error):
    """`except Exception` would let SystemExit(0) through as exit 0: the command would run."""

    def broken():
        raise error

    monkeypatch.setattr(guard, "main", broken)
    try:
        code = guard.entry()
    except BaseException as escaped:  # noqa: BLE001 -- what entry() must not let out
        raise AssertionError(f"{escaped!r} left the hook: the process would not exit 2") from escaped
    assert code == 2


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
    assert "--no-session-persistence" in command, "a CI run leaves no session behind"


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
    {"verdict": "approve", "summary": "", "findings": [{"file": 3, "severity": "minor", "message": "x"}]},
    {"verdict": "approve", "summary": "", "findings": [{"file": "a.py", "severity": "minor", "message": 7}]},
    {"verdict": "approve", "summary": 5, "findings": []}, {"verdict": "approve", "summary": "", "findings": ["a.py"]},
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


def test_the_last_json_line_is_the_result(fake_claude, tmp_path):
    """A log line that is JSON, before the result: reading the first line would approve what the last one refused."""
    stale = json.dumps({"type": "system", "subtype": "success", "is_error": False,
                        "structured_output": {"verdict": "approve", "summary": "old", "findings": []}})
    final = json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True})
    result = review(fake_claude, tmp_path, stdout=f"{stale}\nnot json\n{final}\n")
    assert (result.status, result.reason, exit_code(result)) == ("no_review", "error_max_turns", 1)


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
