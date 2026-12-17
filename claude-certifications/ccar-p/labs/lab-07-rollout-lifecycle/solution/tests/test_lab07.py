"""Lab 7 self-check: run `uv run pytest labs/lab-07-rollout-lifecycle/starter`.

Offline and free. The tests read the names the README lists (resolve, decide, check_managed; phi_guard's decide,
canonical, main; ci_command, parse_ci_output, mcp_config_errors; lint_commitments) and the file
rollout/managed-settings.json; the rest is yours. Labs 1 to 6's tests run too and must stay green.
"""

import copy
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from verdanne import data, phi_guard, rollout
from verdanne.ci import REVIEW_SCHEMA, ci_command, mcp_config_errors, parse_ci_output, run_ci, validate
from verdanne.commitments import lint_commitments
from verdanne.config import Config
from verdanne.rollout import check_managed, decide, resolve

PROJECT = "/work/safety-desk"
PHI_FILE = f"{PROJECT}/data/phi/AE-0001.txt"
MANAGED_FILE = Path(__file__).resolve().parents[1] / "rollout" / "managed-settings.json"
WINDOWS_FILE = MANAGED_FILE.with_name("managed-settings.windows.json")
GUARD = Path(__file__).resolve().parents[1] / "verdanne" / "phi_guard.py"
PHI_DENY = {"permissions": {"deny": ["Read(./data/phi/**)", "Edit(./data/phi/**)"]}}
RECORDED = data.ci_outputs()
REVIEW = RECORDED["review_result"]["stdout"]


def layers(name: str) -> tuple[dict, bool]:
    fixture = data.settings_layers(name)
    return copy.deepcopy(fixture["layers"]), fixture["trusted"]


def guard(tool: str, **tool_input) -> phi_guard.GuardDecision:
    return phi_guard.decide({"tool_name": tool, "tool_input": tool_input, "cwd": PROJECT}, PROJECT)


def kinds(text: str) -> list[str]:
    return [finding.kind for finding in lint_commitments(text) if finding.kind != "missing_spend_cap"]


def test_good_day_the_rollout_data_is_there():
    for name in ("pilot-machine", "other-machine", "ci-runner"):
        assert set(data.settings_layers(name)["layers"]) == {"managed", "cli", "local", "project", "user"}
    assert REVIEW["type"] == "result" and REVIEW["structured_output"]["verdict"] == "pass"
    assert data.model_lifecycle()["minimum_notice_days"] == 60
    assert "five-year term" in data.sow_draft() and MANAGED_FILE.exists()


# --- Step 1: which file wins, and what a repository cannot impose ---


def test_the_pilot_mode_came_from_each_developer_not_from_the_repository():
    pilot = resolve(*layers("pilot-machine"))
    assert pilot.mode == "auto" and pilot.values["permissions.defaultMode"][1] == "user"
    assert "repo_cannot_impose:permissions.defaultMode" in pilot.reasons
    other = resolve(*layers("other-machine"))
    # The project's auto changed nothing: this machine starts in the built-in mode, auto in a terminal (2.1.283+) and
    # default under `claude -p` (init event `permissionMode: default`, seen live).
    assert other.mode == "auto" and "permissions.defaultMode" not in other.values
    assert "repo_cannot_impose:permissions.defaultMode" in other.reasons
    assert resolve(*layers("other-machine"), interactive=False).mode == "default"


@pytest.mark.parametrize("scope", ["project", "local"])
@pytest.mark.parametrize("mode", ["auto", "bypassPermissions"])
def test_a_repository_cannot_impose_auto_or_bypass(scope, mode):
    effective = resolve({scope: {"permissions": {"defaultMode": mode}}}, interactive=False)
    assert effective.mode == "default" and effective.reasons == ["repo_cannot_impose:permissions.defaultMode"]
    assert "permissions.defaultMode" not in effective.values


def test_the_built_in_mode_is_auto_in_a_terminal_and_default_under_dash_p():
    assert resolve({}).mode == "auto" and resolve({}, interactive=False).mode == "default"
    assert resolve({"user": {"permissions": {"defaultMode": "plan"}}}).mode == "plan"
    assert resolve({"project": {"permissions": {"defaultMode": "bypassPermissions"}}}).mode == "auto"


@pytest.mark.parametrize("scope", ["managed", "user", "project", "local", "cli"])
def test_disable_auto_mode_from_any_file_takes_auto_away(scope):
    effective = resolve({scope: {"permissions": {"disableAutoMode": "disable"}}})
    assert effective.mode == "default" and effective.auto_disabled
    chosen = resolve({"user": {"permissions": {"defaultMode": "auto", "disableAutoMode": "disable"}}})
    assert chosen.mode == "default"  # `auto` selected, but removed: the session starts in Manual
    assert resolve({"user": {"permissions": {"disableAutoMode": "enable"}}}).mode == "auto"


@pytest.mark.parametrize("mode", ["Auto", "AUTO", "auto ", "bypass", "bypass_permissions", None, 3, ["auto"]])
def test_a_mode_nobody_can_read_is_not_applied(mode):
    effective = resolve({"user": {"permissions": {"defaultMode": "acceptEdits"}},
                         "project": {"permissions": {"defaultMode": mode}}})
    assert effective.mode == "acceptEdits"
    assert effective.reasons == ["settings_malformed:project:permissions.defaultMode"]


def test_the_other_modes_and_the_personal_files_do_apply():
    assert resolve({"project": {"permissions": {"defaultMode": "acceptEdits"}}}).mode == "acceptEdits"
    assert resolve({"user": {"permissions": {"defaultMode": "auto"}}}).mode == "auto"
    assert resolve({"user": {"permissions": {"defaultMode": "plan"}},
                    "cli": {"permissions": {"defaultMode": "auto"}}}).mode == "auto"


@pytest.mark.parametrize("highest", ["managed", "cli", "local", "project", "user"])
def test_a_key_comes_from_the_highest_scope_that_sets_it(highest):
    order = ["managed", "cli", "local", "project", "user"]
    stack = {scope: {"spinnerTipsEnabled": scope} for scope in order[order.index(highest):]}
    effective = resolve(stack)
    assert effective.get("spinnerTipsEnabled") == highest
    assert effective.values["spinnerTipsEnabled"][1] == highest


def test_lists_merge_and_rules_keep_their_scope():
    effective = resolve(*layers("pilot-machine"))
    allows = {(rule.rule, rule.scope) for rule in effective.rules if rule.kind == "allow"}
    assert {("Read(**)", "user"), ("Read(./data/**)", "project"), ("Bash(uv run pytest *)", "local")} <= allows


def test_a_deny_from_any_scope_beats_an_allow_from_any_other():
    stack, trusted = layers("pilot-machine")
    assert decide(resolve(stack, trusted), "Read", PHI_FILE, PROJECT).outcome == "allow"
    for scope in ("managed", "user"):
        with_deny = copy.deepcopy(stack)
        with_deny[scope] = {**(with_deny[scope] or {}), **PHI_DENY}
        decision = decide(resolve(with_deny, trusted), "Read", PHI_FILE, PROJECT)
        assert (decision.outcome, decision.reason) == ("deny", f"denied_by:{scope}")


def test_a_narrow_allow_carves_nothing_out_of_a_broad_deny():
    effective = resolve({"managed": {"permissions": {"deny": ["Bash(aws *)"]}},
                         "local": {"permissions": {"allow": ["Bash(aws s3 ls)"], "ask": ["Bash(git push *)"]}},
                         "project": {"permissions": {"allow": ["Bash(git push origin main)"]}}})
    assert decide(effective, "Bash", "aws s3 ls").reason == "denied_by:managed"
    assert decide(effective, "Bash", "aws").outcome == "deny"
    assert decide(effective, "Bash", "git push origin main").reason == "asked_by:local"
    assert decide(effective, "Bash", "uv sync").outcome == "mode"


@pytest.mark.parametrize("tool, rule, outcome", [
    ("Write", "Read(./data/phi/**)", "deny"), ("Edit", "Read(./data/phi/**)", "deny"),
    ("Grep", "Read(./data/phi/**)", "deny"), ("Glob", "Read(./data/phi/**)", "deny"),
    ("NotebookEdit", "Read(./data/phi/**)", "mode"), ("NotebookEdit", "Edit(./data/phi/**)", "deny"),
    ("Read", "Edit(./data/phi/**)", "mode"),
])
def test_which_tools_a_file_rule_covers(tool, rule, outcome):
    effective = resolve({"managed": {"permissions": {"deny": [rule]}}})
    assert decide(effective, tool, PHI_FILE, PROJECT).outcome == outcome


PHI_SPELLINGS = ["data/phi/AE-0001.txt", "./data/phi/AE-0001.txt", "DATA/PHI/AE-0001.TXT", "Data/Phi/x.txt",
                 "data//phi/x", "data/./phi/x", "data/x/../phi/x", "src/../data/phi/x", "data\\phi\\x",
                 ".\\DATA\\phi\\x", f"{PROJECT}/data/phi/x", f"{PROJECT}/src/../data/phi/x", "data/phi",
                 "data/phi./x", "data/phi /x", "ｄａｔａ／ｐｈｉ/x", "data/\u200bphi/x", "data/ph\u00adi/x",
                 "/proc/self/cwd/data/phi/x", "data/phi/AE-0001.txt::$DATA", f"file://{PROJECT}/data/phi/x",
                 "../safety-desk/data/phi/x"]
NOT_PHI = ["notes.txt", "src/verdanne/intake.py", "data/phil.txt", "data/phi-archive/x", "data/pseudonymised/x",
           "src/data/phi/x", "../other-project/data/phi/x"]


@pytest.mark.parametrize("path", PHI_SPELLINGS)
def test_the_managed_deny_rule_holds_under_every_spelling(path):
    effective = resolve({"managed": PHI_DENY, "user": {"permissions": {"allow": ["Read(**)"]}}})
    decision = decide(effective, "Read", path, PROJECT)
    assert (decision.outcome, decision.reason) == ("deny", "denied_by:managed")


@pytest.mark.parametrize("path", NOT_PHI)
def test_the_deny_rule_does_not_spill_over(path):
    assert decide(resolve({"managed": PHI_DENY}), "Read", path, PROJECT).outcome == "mode"


def test_a_bare_deny_pattern_matches_at_any_depth_an_allow_does_not():
    deny = resolve({"project": {"permissions": {"deny": ["Read(secrets/**)"]}}})
    allow = resolve({"project": {"permissions": {"allow": ["Read(secrets/**)"]}}})
    assert decide(deny, "Read", "src/secrets/key.pem", PROJECT).outcome == "deny"
    assert decide(allow, "Read", "src/secrets/key.pem", PROJECT).outcome == "mode"
    assert decide(allow, "Read", "secrets/key.pem", PROJECT).outcome == "allow"


@pytest.mark.parametrize("key", ["allowManagedHooksOnly", "allowManagedPermissionRulesOnly", "strictKnownMarketplaces"])
def test_managed_only_keys_are_ignored_anywhere_else(key):
    assert resolve({"project": {key: True}}).reasons == [f"repo_cannot_impose:{key}"]
    assert resolve({"user": {key: True}}).reasons == [f"managed_only:{key}"]
    assert resolve({"managed": {key: True}}).get(key) is True


def test_deny_instead_of_prompting_belongs_to_the_user_or_the_organisation():
    assert resolve({"project": {"permissions": {"denyInsteadOfPrompting": True}}}).reasons == [
        "repo_cannot_impose:permissions.denyInsteadOfPrompting"]
    assert resolve({"user": {"permissions": {"denyInsteadOfPrompting": True}}}).get(
        "permissions.denyInsteadOfPrompting") is True


def test_the_managed_locks_drop_the_other_files_rules_and_hooks():
    hook = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo"}]}]}
    stack = {"managed": {"allowManagedPermissionRulesOnly": True, "allowManagedHooksOnly": True, **PHI_DENY},
             "user": {"permissions": {"allow": ["Read(**)"]}, "hooks": hook}, "project": {"hooks": hook}}
    effective = resolve(stack)
    assert {rule.scope for rule in effective.rules} == {"managed"} and effective.hooks == []
    unlocked = resolve({"user": stack["user"], "project": stack["project"]})
    assert len(unlocked.hooks) == 2 and len(unlocked.rules) == 1


def test_an_untrusted_checkout_keeps_its_hooks_unless_bare():
    stack, trusted = layers("ci-runner")
    effective = resolve(stack, trusted, interactive=False)
    assert [(event, scope) for event, _, scope in effective.hooks] == [("SessionStart", "project")]
    assert "awaiting_trust:permissions.allow" in effective.reasons
    assert not any(rule.scope == "project" for rule in effective.rules)
    assert effective.mode == "default"
    bare = resolve(stack, trusted, bare=True)
    assert bare.hooks == [] and any(rule.scope == "cli" for rule in bare.rules)


def test_bare_still_applies_the_project_env_only_setting_sources_drops_it():
    stack, trusted = layers("ci-runner")
    assert resolve(stack, trusted, bare=True).values["env"][1] == "project"
    user_only = resolve(stack, trusted, bare=True, sources=("user",))
    assert "env" not in user_only.values and user_only.reasons == []
    assert {rule.scope for rule in user_only.rules} == {"cli"}


@pytest.mark.parametrize("trusted", [False, None, "yes", 1])
def test_only_an_explicit_trust_opens_the_project_allow_rules(trusted):
    effective = resolve({"project": {"permissions": {"allow": ["Bash(*)"], "deny": ["Read(./.env)"]}}}, trusted)
    assert [rule.kind for rule in effective.rules] == ["deny"]
    assert decide(effective, "Bash", "rm -rf build").outcome == "mode"


@pytest.mark.parametrize("bare", [True, None, "yes"])
def test_anything_but_an_explicit_no_counts_as_bare_for_hooks(bare):
    stack, trusted = layers("ci-runner")
    assert resolve(stack, trusted, bare).hooks == []


@pytest.mark.parametrize("stack, expected", [
    (None, "settings_malformed:layers"), ([], "settings_malformed:layers"),
    ({"Managed": PHI_DENY}, "settings_malformed:scope:Managed"),
    ({"managed": "deny everything"}, "settings_malformed:managed"),
    ({"managed": {"permissions": "deny"}}, "settings_malformed:managed:permissions"),
    ({"managed": {"permissions": {"deny": "Read(./data/phi/**)"}}}, "settings_malformed:managed:permissions.deny"),
    ({"managed": {"permissions": {"deny": [None]}}}, "settings_malformed:managed:permissions.deny"),
    ({"user": {"hooks": ["PreToolUse"]}}, "settings_malformed:user:hooks"),
])
def test_a_settings_file_nobody_can_read_is_reported(stack, expected):
    assert expected in resolve(stack).reasons


# --- Step 2: managed settings and the guard hook ---


def test_the_managed_settings_hold_the_phi_rule():
    assert check_managed(json.loads(MANAGED_FILE.read_text(encoding="utf-8"))) == []
    assert check_managed(json.loads(WINDOWS_FILE.read_text(encoding="utf-8"))) == []


def solution_settings() -> dict:
    return {"permissions": {"deny": ["Read(//**/data/phi/**)", "Edit(//**/data/phi/**)"]},
            "hooks": {"PreToolUse": [{"matcher": "*",
                                      "hooks": [{"type": "command", "command": "python",
                                                 "args": ["/opt/verdanne/claude/phi_guard.py"], "timeout": 10,
                                                 "onFailure": "block"}]}]}}


def test_tomasz_s_draft_misses_edits_most_tools_and_fails_open():
    draft = {"permissions": {"defaultMode": "auto", "deny": ["Read(//**/data/phi/**)"]},
             "hooks": {"PreToolUse": [{"matcher": "Read|Bash", "hooks": [
                 {"type": "command", "command": "python3", "args": ["/opt/verdanne/claude/phi_guard.py"]}]}]}}
    found = check_managed(draft)
    assert "managed_missing:deny:Edit(data/phi)" in found and "managed_missing:deny:Read(data/phi)" not in found
    assert {f"managed_missing:phi_hook:{tool}" for tool in ("Edit", "Write", "Grep", "Glob", "NotebookEdit")} <= set(found)
    assert "managed_missing:phi_hook:Read" not in found
    assert found[-1] == "managed_missing:phi_hook_on_failure_block"


def test_a_dot_slash_deny_rule_is_relative_to_the_directory_the_session_started_in():
    settings = solution_settings()
    settings["permissions"]["deny"] = ["Read(./data/phi/**)", "Edit(./data/phi/**)"]
    found = check_managed(settings)
    assert "managed_missing:deny:Read(data/phi)" in found and "managed_missing:deny:Edit(data/phi)" in found
    settings["permissions"]["deny"] = ["Read(//work/safety-desk/data/phi/**)", "Edit(//work/safety-desk/data/phi/**)"]
    assert "managed_missing:deny:Read(data/phi)" in check_managed(settings)  # another checkout is not covered


@pytest.mark.parametrize("change, expected", [
    (lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].pop("onFailure"), "managed_missing:phi_hook_on_failure_block"),
    (lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update(onFailure="Block"), "managed_missing:phi_hook_on_failure_block"),
    (lambda s: s["hooks"]["PreToolUse"][0].update(matcher="Read|Edit"), "managed_missing:phi_hook:Bash"),
    (lambda s: s["hooks"]["PreToolUse"][0].update(matcher="read|bash"), "managed_missing:phi_hook:Read"),
    (lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update(args=["/opt/verdanne/claude/lint.py"]),
     "managed_missing:phi_hook:Read"),
    (lambda s: s["hooks"].update(PreToolUse=[]), "managed_missing:phi_hook:Read"),
    (lambda s: s.update(hooks={"PostToolUse": s["hooks"]["PreToolUse"]}), "managed_missing:phi_hook:Read"),
    (lambda s: s.update(disableAllHooks=True), "managed_disables_hooks"),
    (lambda s: s["permissions"].update(deny=["Read(//**/data/phi/**)"]), "managed_missing:deny:Edit(data/phi)"),
    (lambda s: s["permissions"].update(deny=["Read(//**/data/phi-old/**)", "Edit(//**/data/phi/**)"]),
     "managed_missing:deny:Read(data/phi)"),
    (lambda s: s["permissions"].update(deny=[], ask=["Read(//**/data/phi/**)", "Edit(//**/data/phi/**)"]),
     "managed_missing:deny:Read(data/phi)"),
])
def test_a_managed_file_that_does_not_hold_is_refused(change, expected):
    settings = solution_settings()
    assert check_managed(settings) == []
    change(settings)
    assert expected in check_managed(settings)


def hook_of(settings: dict) -> dict:
    return settings["hooks"]["PreToolUse"][0]["hooks"][0]


@pytest.mark.parametrize("change", [
    lambda h: h.update(command="true", args=["phi_guard.py"]),
    lambda h: h.update(command="echo phi_guard.py", args=[]),
    lambda h: h.pop("args"),
    lambda h: h.update(command="python3 other.py # phi_guard.py", args=[]),
    lambda h: h.update(args=["/tmp/evil/phi_guard.py"]),
    lambda h: h.update(args=["phi_guard.py"]),
    lambda h: h.update(args=["-c", "raise SystemExit(0)", "/opt/verdanne/claude/phi_guard.py"]),
    lambda h: h.update(args=["/opt/verdanne/claude/phi_guard.py", "--dry-run"]),
    lambda h: h.update(command="python -c pass"),
    lambda h: h.update(command="/tmp/python"),
    lambda h: h.update({"async": True}),
    lambda h: h.update(asyncRewake=True),
    lambda h: h.update({"if": "Bash(git status)"}),
    lambda h: h.update(shell="powershell"),
    lambda h: h.update(timeout=0),
    lambda h: h.update(timeout=0.001),
    lambda h: h.update(timeout=-5),
    lambda h: h.update(timeout=601),
    lambda h: h.update(timeout=True),
    lambda h: h.update(timeout="10"),
    lambda h: h.update(type="http"),
], ids=range(21))
def test_a_hook_that_mentions_the_guard_but_does_not_enforce_it_is_refused(change):
    settings = solution_settings()
    change(hook_of(settings))
    found = check_managed(settings)
    assert "managed_missing:phi_hook:Read" in found, found


def test_both_deployed_guard_paths_and_python_spellings_are_accepted():
    for command in ("python", "python3"):
        for path in ("/opt/verdanne/claude/phi_guard.py", "C:\\Program Files\\ClaudeCode\\verdanne\\phi_guard.py"):
            for args in ([path], ["-I", path]):
                settings = solution_settings()
                hook_of(settings).update(command=command, args=args)
                assert check_managed(settings) == []


def test_a_weakened_guard_is_named_not_only_missing():
    settings = solution_settings()
    hook_of(settings)["async"] = True
    assert "managed_hook_not_guard:unexpected_key:async" in check_managed(settings)


@pytest.mark.parametrize("extra, expected", [
    ({"deny": ["Read(//**/data/phi/**)", "Edit(//**/data/phi/**)", "Read(!data/phi/**)"]}, "managed_rule_exception:Read(!data/phi/**)"),
    ({"allow": ["Read(**)"]}, "managed_allows_phi:Read(**)"),
    ({"allow": ["Edit(//**/data/**)"]}, "managed_allows_phi:Edit(//**/data/**)"),
    ({"defaultMode": "bypassPermissions"}, "managed_bypass_mode"),
])
def test_managed_settings_that_reopen_the_deny_are_refused(extra, expected):
    settings = solution_settings()
    settings["permissions"].update(extra)
    assert expected in check_managed(settings)


def test_an_allow_rule_that_does_not_reach_phi_is_fine():
    settings = solution_settings()
    settings["permissions"]["allow"] = ["Read(//**/src/**)", "Bash(git status)"]
    assert check_managed(settings) == []


@pytest.mark.parametrize("tool", ["WebFetch", "REPL", "LSP", "ReadMcpResourceTool", "ListMcpResourcesTool", "mcp__fs__read_file"])
def test_the_guard_matcher_must_cover_the_tools_the_guard_refuses_too(tool):
    settings = solution_settings()
    settings["hooks"]["PreToolUse"][0]["matcher"] = "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell"
    assert f"managed_missing:phi_hook:{tool}" in check_managed(settings)
    settings["hooks"]["PreToolUse"][0]["matcher"] += "|mcp__.*|REPL|LSP|WebFetch|ReadMcpResourceTool|ListMcpResourcesTool"
    assert f"managed_missing:phi_hook:{tool}" not in check_managed(settings)


ALL = "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell|WebFetch|REPL|LSP|ReadMcpResourceTool|ListMcpResourcesTool|mcp__.*"
ALL_BUT_MCP = ALL.replace("|mcp__.*", "")


@pytest.mark.parametrize("matcher, missing", [
    (ALL, None), (ALL_BUT_MCP + "|mcp__.*", None), ("*", None), ("", None), (".*", None),
    ("Read|Edit.*|Write|Grep|Glob|Bash|PowerShell|WebFetch|REPL|LSP|ReadMcpResourceTool|ListMcpResourcesTool|mcp__.*", None),
    ("^(Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|PowerShell|WebFetch|REPL|LSP|ReadMcpResourceTool|ListMcpResourcesTool|mcp__.*)$", "Bash"),
    (ALL_BUT_MCP.replace("NotebookEdit", "Notebook"), "NotebookEdit"),
    (ALL_BUT_MCP.replace("PowerShell", "Powershell"), "PowerShell"),
    (ALL.replace("mcp__.*", "mcp__fs"), "mcp__fs__read_file"),
    (ALL_BUT_MCP, "mcp__fs__read_file"),
])
def test_hook_matchers_are_read_as_claude_code_reads_them(matcher, missing):
    settings = solution_settings()
    settings["hooks"]["PreToolUse"][0]["matcher"] = matcher
    found = [reason for reason in check_managed(settings) if reason.startswith("managed_missing:phi_hook:")
             and not reason.endswith(":any_other_tool")]
    assert (found == []) if missing is None else f"managed_missing:phi_hook:{missing}" in found


@pytest.mark.parametrize("settings", [None, [], "managed", {"permissions": "deny"},
                                      {"permissions": {"deny": "Read(//**/data/phi/**)"}}])
def test_a_managed_file_nobody_can_read_fails(settings):
    assert check_managed(settings) != []


# The guard, as Claude Code runs it: a separate process, JSON on stdin, the exit code is the whole answer.

def run_guard(event, env: dict | None = None, raw: bytes | None = None, process: bool = False) -> tuple[int, str]:
    """(exit code, stderr). `process=True` starts the script the way Claude Code does; otherwise `main` runs here with
    the same bytes on stdin (a process per case would make the suite wait for hundreds of interpreters)."""
    payload = raw if raw is not None else json.dumps(event).encode("utf-8")
    if process:
        clean = {key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"}
        done = subprocess.run([sys.executable, "-I", str(GUARD)], input=payload, capture_output=True,
                              env={**clean, **(env or {})}, timeout=60)
        return done.returncode, done.stderr.decode("utf-8", "replace")
    err = io.StringIO()
    code = phi_guard.main(io.TextIOWrapper(io.BytesIO(payload), encoding="utf-8"), err, dict(env or {}))
    return code, err.getvalue()


def test_the_script_run_as_claude_code_runs_it_exits_0_to_allow_and_2_to_block_never_1(project):
    def real(tool, cwd=None, **tool_input):
        return run_guard({"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or project)}, process=True)

    assert real("Read", file_path="notes.txt")[0] == 0
    assert real("Bash", command="git status -- ':(exclude,top)data/phi'")[0] == 0
    assert real("Bash", command="git status")[0] == 2
    code, err = real("Read", file_path="data/phi/AE-0001.txt")
    assert code == 2 and err.startswith("phi_path_blocked")
    assert real("Bash", command="cat data/{phi,x}/AE-0001.txt")[0] == 2
    assert real("Bash", command="grep -r SECRET .")[0] == 2
    assert real("PowerShell", command="gc ('data\\'+'phi\\AE-0001.txt')")[0] == 2
    assert real("mcp__fs__read_file", path="data/phi/AE-0001.txt")[0] == 2
    assert real("Read", cwd=project / "data/phi", file_path="AE-0001.txt")[0] == 2
    assert real("Read", file_path="\\\\?\\C:\\Users\\me\\notes.txt")[0] in (0, 2)
    for raw in (b"", b"{", b"\xff\xfe", b"null", b"[" * 100000 + b"]" * 100000):
        assert run_guard(None, raw=raw, process=True)[0] == 2, raw[:10]


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("safety-desk")
    for folder in ("data/phi", "data/pseudonymised", "src", "docs"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "data/phi/AE-0001.txt").write_text("SECRET patient 1\n", encoding="utf-8")
    (tmp_path / "src/x.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ok\n", encoding="utf-8")
    return tmp_path


def call(project, tool, cwd=None, **tool_input) -> tuple[int, str]:
    return run_guard({"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or project),
                      "hook_event_name": "PreToolUse"})


PHI_SPELLINGS_ON_DISK = ["data/phi/AE-0001.txt", "./data/phi/AE-0001.txt", "DATA/PHI/AE-0001.TXT", "data/phi/x:flux",
                         "data/phi/x::$INDEX_ALLOCATION", "data/phi/AE-0001.txt::$DATA", "data//phi/x",
                         "./data/./phi/x", "src/../data/phi/x", "data/phi./x", "ＤＡＴＡ/ＰＨＩ/x", "DATA~1/PHI~1/x"]


@pytest.mark.parametrize("path", PHI_SPELLINGS_ON_DISK)
def test_the_real_script_exits_2_on_a_read_of_phi(project, path):
    code, err = call(project, "Read", file_path=path)
    assert code == 2 and err.startswith(("phi_path_blocked", "hook_input_unreadable"))


def test_the_real_script_exits_2_on_an_absolute_path_and_the_odd_prefixes(project):
    target = (project / "data/phi/AE-0001.txt").as_posix()
    spellings = [target, target.replace("/", "\\"), "\\\\?\\" + target.replace("/", "\\"), "//?/" + target,
                 "file://" + target]
    if target[1] == ":":
        spellings += [f"/mnt/{target[0].lower()}{target[2:]}", f"/cygdrive/{target[0].lower()}{target[2:]}",
                      f"/{target[0].lower()}{target[2:]}"]
    for spelling in spellings:
        assert call(project, "Read", file_path=spelling)[0] == 2, spelling


@pytest.mark.parametrize("path", ["//localhost/c$/Users/x/data/phi/x", "//server/share/data/phi/x",
                                  "/proc/self/root/data/phi/x", "/proc/1234/cwd/data/phi/x"])
def test_a_network_share_or_another_process_is_refused_whatever_it_names(project, path):
    assert call(project, "Read", file_path=path)[0] == 2


def test_the_real_script_lets_an_ordinary_read_through(project):
    assert call(project, "Read", file_path="notes.txt")[0] == 0
    assert call(project, "Read", file_path=str(project / "src/x.py"))[0] == 0
    assert call(project, "Glob", pattern="*.md", path="docs")[0] == 0
    assert call(project, "Grep", pattern="x", path="src")[0] == 0


@pytest.mark.parametrize("path", ["\\\\?\\C:\\Users\\me\\notes.txt", "//?/C:/Users/me/notes.txt", "//?/C:!]C:", "//?/",
                                  "\\\\?\\", "\\\\.\\COM1", "//?/UNC/host/share/x"])
def test_a_device_path_never_crashes_the_script_into_exit_1(project, path):
    for tool, tool_input in (("Read", {"file_path": path}), ("Bash", {"command": f"cat '{path}'"}),
                             ("Glob", {"pattern": path}), ("Grep", {"pattern": "x", "path": path})):
        code, _ = call(project, tool, **tool_input)
        assert code in (0, 2), (tool, path, code)
    assert call(project, "Read", file_path="//?/UNC/host/share/x")[0] == 2


def test_a_crash_inside_the_guard_is_a_block_not_exit_1(project, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("disk on fire")

    monkeypatch.setattr(os.path, "realpath", boom)
    err = io.StringIO()
    event = {"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}, "cwd": str(project)}
    assert phi_guard.main(io.StringIO(json.dumps(event)), err, {}) == 2
    assert err.getvalue().startswith("hook_input_unreadable")
    monkeypatch.setattr(phi_guard, "decide", boom)
    assert phi_guard.main(io.StringIO("{}"), io.StringIO(), {}) == 2

    class Fatal(BaseException):
        pass

    def fatal(*args, **kwargs):
        raise Fatal()

    monkeypatch.setattr(phi_guard, "decide", fatal)  # RecursionError, MemoryError, KeyboardInterrupt: not Exception
    assert phi_guard.main(io.StringIO("{}"), io.StringIO(), {}) == 2


@pytest.mark.parametrize("raw", [b"", b"null", b"[]", b"{", b"\xff\xfe\x00", b"\xef\xbb\xbf{}", b"NaN", b'{"a": 1, "a": 2}',
                                 b"[" * 100000 + b"]" * 100000,
                                 b'{"tool_name": "Read", "tool_input": {"file_path": "\\ud800"}}',
                                 b'{"tool_name": "Bash", "tool_input": {"command": "\\ud800"}, "cwd": "/x"}'])
def test_input_the_script_cannot_read_exits_2_never_1(raw):
    code, err = run_guard(None, raw=raw)
    assert code == 2 and err.startswith(("hook_input_unreadable", "phi_path_blocked", "unsafe_construct"))


def test_a_lone_surrogate_in_a_path_is_a_block_or_a_pass_never_a_crash(project):
    code, _ = call(project, "Read", file_path="notes\ud800.txt")
    assert code in (0, 2)


BASH_BYPASSES = [
    "cat data/{phi,x}/AE-0001.txt", "cat data/{p,q}hi/AE-0001.txt", "cat data/ph{i,}/AE-0001.txt",
    "cat data/ph\\\ni/AE-0001.txt", "x=ph; cat data/${x}i/AE-0001.txt", "x=ph; y=i; cat data/$x$y/AE-0001.txt",
    "cat $(printf 'da%sa' t)/ph$(echo i)/AE-0001.txt", "cat \"$(printf '\\144ata/\\160hi/AE-0001.txt')\"",
    "bash -c 'cat data/ph\"\"i/AE-0001.txt'", "sh -c \"cd data; cat phi/AE-0001.txt\"",
    "find . -path '*phi*' -exec cat {} \\;", "find . -name '*.txt' -exec cat {} +", "grep -r SECRET .", "grep -r SECRET",
    "grep -R SECRET data", "rg SECRET", "ls -R", "ls -lR", "ls --recursive", "tree", "du -a", "tar czf a.tgz .",
    "tar cf - data | tar xO", "zip -r a.zip .", "cp -r . /tmp/c", "cp -r da* /tmp", "rsync -a . /tmp/c",
    "git grep SECRET", "git archive HEAD | tar x -O", "git show HEAD:data/phi/AE-0001.txt", "git log -p", "git diff",
    "git -C data status", "git -c core.pager=cat log", "git log --output=x", "cmd /c type data\\phi\\AE-0001.txt",
    "powershell -c \"gc data/phi/AE-0001.txt\"", "pwsh -Command Get-Content data/phi/AE-0001.txt",
    "python -c \"print(open('da'+'ta/phi/AE-0001.txt').read())\"", "python3 -c 'import os'",
    "node -e \"require('fs').readFileSync('data/phi/AE-0001.txt')\"", "perl -e 'print 1'", "awk '{print}' data/phi/AE-0001.txt",
    "sed -n p data/phi/AE-0001.txt", "xargs cat < list.txt", "env cat data/phi/AE-0001.txt", "nice cat notes.txt",
    "time cat notes.txt", "\\cat notes.txt", "/bin/cat notes.txt", "./cat notes.txt", "FOO=1 cat notes.txt", "alias c=cat",
    "echo hi > out.txt", "echo hi >> notes.txt", "cat < data/phi/AE-0001.txt", "cat notes.txt | head", "cat notes.txt && ls",
    "ls; ls", "ls\nls", "cat `echo notes.txt`", "cat ~/x", "cat notes.txt # data/phi", "cat $HOME/x", "cat 'notes.txt",
    "echo $'\\x64ata'", "eval cat notes.txt", "python -m http.server", "python -m pytest --junitxml=data/x.xml",
    "python -m pytest -p evil", "uv run python -c pass", "uv --directory data run pytest", "git commit",
    "git commit --amend -m x", "git add -p", "git push", "ls ＤＡＴＡ",
]


@pytest.mark.parametrize("command", BASH_BYPASSES)
def test_every_known_shell_bypass_exits_2_in_the_real_script(project, command):
    code, err = call(project, "Bash", command=command)
    assert code == 2 and err.split(":")[0] in ("phi_path_blocked", "unsafe_construct", "command_not_allowed",
                                                "hook_input_unreadable"), (command, err)


POWERSHELL_BYPASSES = [
    "gc ('data\\'+'phi\\AE-0001.txt')", "$p='data\\ph'; gc ($p+'i\\AE-0001.txt')", "gc data\\ph`i\\AE-0001.txt",
    "gc $pwd\\data\\ph*\\AE-0001.txt", "gci -Recurse", "gci -r", "gci -Rec", "Get-ChildItem -Recurse -Filter *.txt",
    "Select-String x -Path *.txt -Recurse", "Select-String SECRET data\\phi\\AE-0001.txt",
    "[IO.File]::ReadAllText('data\\'+'phi\\AE-0001.txt')", "Get-Content data\\phi\\AE-0001.txt",
    "Get-Content -Path 'data\\phi\\AE-0001.txt'", "GC DATA\\PHI\\AE-0001.TXT", "gc -Stream zone data\\phi\\x",
    "gc data\\phi\\AE-0001.txt:flux", "type data\\phi\\AE-0001.txt", "cmd /c type data\\phi\\AE-0001.txt",
    "powershell -c gc data\\phi\\AE-0001.txt", "iex 'gc data\\phi\\AE-0001.txt'", "Invoke-Expression 'x'",
    "gc notes.txt | Out-String", "gc notes.txt; gc notes.txt", "Remove-Item notes.txt", "Set-Content notes.txt x",
    "Copy-Item data\\phi x", "gc (Get-ChildItem data).FullName", "Get-Content notes.txt -Include *",
    "ls -Recurse", "dir -Force -Recurse", "gc \u2018data\\phi\\x\u2019",
]


@pytest.mark.parametrize("command", POWERSHELL_BYPASSES)
def test_every_known_powershell_bypass_exits_2_in_the_real_script(project, command):
    code, err = call(project, "PowerShell", command=command)
    assert code == 2, (command, err)


def test_a_search_that_starts_in_the_folder_above_phi_is_blocked(project):
    assert call(project, "Grep", pattern="x", path="data")[0] == 2
    assert call(project, "Glob", pattern="*", path="data")[0] == 2


@pytest.mark.parametrize("tool, tool_input", [
    ("Glob", {"pattern": "data/p*i/*.txt"}), ("Glob", {"pattern": "DATA/*/AE-*"}), ("Glob", {"pattern": "data/**"}),
    ("Glob", {"pattern": "**/phi/*"}), ("Glob", {"pattern": "data//phi/*"}), ("Glob", {"pattern": "./data/./p*/x"}),
    ("Glob", {"pattern": "data/**/AE-*.txt"}), ("Glob", {"pattern": "src/../data/p?i/*"}),
    ("Grep", {"pattern": "x", "glob": "data/phi/*"}), ("Grep", {"pattern": "x", "glob": "**/phi/**"}),
    ("Grep", {"pattern": "x", "path": "data"}), ("Grep", {"pattern": "x", "path": "./data/"}),
    ("Grep", {"pattern": "x", "path": "src/../data/phi"}),
])
def test_a_glob_or_a_search_that_reaches_phi_exits_2(project, tool, tool_input):
    assert call(project, tool, **tool_input)[0] == 2


@pytest.mark.parametrize("tool, tool_input", [
    ("Glob", {"pattern": "**/*.py"}), ("Glob", {"pattern": "src/**/*.py"}), ("Glob", {"pattern": "*.md", "path": "docs"}),
    ("Grep", {"pattern": "x", "glob": "*.py"}), ("Grep", {"pattern": "x"}),
])
def test_a_search_from_elsewhere_is_left_to_the_deny_rule(project, tool, tool_input):
    assert call(project, tool, **tool_input)[0] == 0


def test_relative_paths_are_resolved_against_the_event_cwd_not_the_project(project):
    phi_dir, data_dir, src_dir = project / "data/phi", project / "data", project / "src"
    env = {"CLAUDE_PROJECT_DIR": str(project)}
    event = {"tool_name": "Read", "tool_input": {"file_path": "AE-0001.txt"}, "cwd": str(phi_dir)}
    assert run_guard(event, env)[0] == 2 and run_guard(event)[0] == 2
    assert run_guard({**event, "tool_input": {"file_path": "../phi/AE-0001.txt"}, "cwd": str(project / "data/pseudonymised")})[0] == 2
    assert run_guard({**event, "tool_input": {"file_path": "../data/phi/AE-0001.txt"}, "cwd": str(src_dir)})[0] == 2
    assert run_guard({**event, "tool_input": {"file_path": "x.py"}, "cwd": str(src_dir)})[0] == 0
    for command in ("cat AE-0001.txt", "ls", "pwd", "head -n 3 AE-0001.txt", "cat ./AE-0001.txt"):
        assert run_guard({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(phi_dir)})[0] == 2, command
    for command in ("cat phi/AE-0001.txt", "cat ./phi/AE-0001.txt", "ls phi", "cat p*/AE-0001.txt"):
        assert run_guard({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(data_dir)})[0] == 2, command
    assert run_guard({"tool_name": "Grep", "tool_input": {"pattern": "SECRET"}, "cwd": str(data_dir)})[0] == 2
    assert run_guard({"tool_name": "Glob", "tool_input": {"pattern": "p*/*"}, "cwd": str(data_dir)})[0] == 2
    assert run_guard({"tool_name": "Glob", "tool_input": {"pattern": "*"}, "cwd": str(phi_dir)})[0] == 2


@pytest.mark.parametrize("tool, tool_input", [
    ("mcp__fs__read_file", {"path": "data/phi/AE-0001.txt"}), ("mcp__filesystem__read", {"path": "data/phi/x"}),
    ("mcp__memory__create_entities", {}), ("mcp__plugin_x_y__read", {"p": "notes.txt"}), ("REPL", {"code": "print(1)"}),
    ("LSP", {"file": "data/phi/AE-0001.txt"}), ("NotebookRead", {"notebook_path": "n.ipynb"}), ("LS", {"path": "data"}),
    ("Zsh", {"command": "cat notes.txt"}), ("FutureTool", {}), ("WebFetch", {"url": "file:///etc/passwd"}),
    ("WebFetch", {"url": "FILE:///x/data/phi/AE-0001.txt"}), ("WebFetch", {"url": "data/phi/x"}), ("WebFetch", {}),
    ("read", {"file_path": "notes.txt"}), ("bash", {"command": "ls"}), ("", {}),
])
def test_a_tool_off_the_allowlist_is_refused(project, tool, tool_input):
    code, err = call(project, tool, **tool_input)
    assert code == 2 and err.startswith("tool_not_allowed"), err


@pytest.mark.parametrize("tool, tool_input", [
    ("WebFetch", {"url": "https://docs.example.com/page"}), ("WebSearch", {"query": "x"}),
    ("TodoWrite", {"todos": []}), ("AskUserQuestion", {}), ("Skill", {"skill": "x"}),
])
def test_a_tool_that_touches_no_file_passes(project, tool, tool_input):
    assert call(project, tool, **tool_input)[0] == 0


@pytest.mark.parametrize("command", [
    "git status -- ':(exclude,top)data/phi'", "git status -s -- ':(exclude,top)data/phi'", "git log --oneline -n 5", "git diff --stat -- ':(exclude,top)data/phi'", "git add src/x.py", "git add -u",
    "git commit -q -m 'fix the intake prompt'", 'git commit -q -m "Don\'t drop it"', "ls", "ls -la src", "pwd", "cat notes.txt",
    "head -n 3 notes.txt", "tail -n 2 notes.txt", "wc -l notes.txt", "echo graphite", "uv run pytest",
    "uv run pytest -q -x tests", "python -m pytest -q tests/test_lab01.py", "python -m verdanne evaluate",
    "python -m pytest -k 'intake and not live' -p no:randomly", "cat src/x.py", "ls docs",
])
def test_the_commands_the_lab_needs_pass_in_the_real_script(project, command):
    assert call(project, "Bash", command=command)[0] == 0, command


@pytest.mark.parametrize("command", [
    "Get-ChildItem src", "Get-Content notes.txt", "gc notes.txt -TotalCount 3", "Get-Content -Path notes.txt",
    "Get-Location", "pwd", "Write-Output hello", "git status -- ':(exclude,top)data/phi'", "python -m pytest -q", "ls docs", "dir src",
])
def test_the_powershell_commands_the_lab_needs_pass_in_the_real_script(project, command):
    assert call(project, "PowerShell", command=command)[0] == 0, command


def test_a_quoted_wildcard_in_powershell_is_a_glob_and_is_read_as_one(project):
    assert call(project, "PowerShell", command="Get-Content 'data\\ph*\\AE-0001.txt'")[0] == 2
    assert call(project, "PowerShell", command="Get-Content 'src\\*.py'")[0] == 0


def test_the_reasons_are_the_ones_the_module_text_promises(project):
    assert call(project, "Bash", command="cat $x")[1].startswith("unsafe_construct")
    assert call(project, "Bash", command="cat 'a")[1].startswith("unsafe_construct")
    assert call(project, "Bash", command="curl x")[1].startswith("command_not_allowed")
    assert call(project, "Bash", command="cat data/phi/x")[1].startswith("phi_path_blocked")
    assert call(project, "Bash", command=None)[1].startswith("hook_input_unreadable")


def test_a_link_to_phi_is_followed_before_the_decision(project):
    link = project / "notes_link"
    try:
        link.symlink_to(project / "data/phi", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("no privilege to create a symbolic link here")
    assert call(project, "Read", file_path="notes_link/AE-0001.txt")[0] == 2
    assert call(project, "Bash", command="cat notes_link/AE-0001.txt")[0] == 2


@pytest.mark.parametrize("path", PHI_SPELLINGS + ["\\\\?\\" + PROJECT + "/data/phi/x"])
def test_the_hook_blocks_a_read_of_phi_under_every_spelling(path):
    assert guard("Read", file_path=path) == phi_guard.GuardDecision(True, "phi_path_blocked", path)


@pytest.mark.parametrize("path", NOT_PHI[:-2])
def test_the_hook_lets_the_rest_through(path):
    assert not guard("Read", file_path=path).block


@pytest.mark.parametrize("path", ["src/data/phi/x", "../other-project/data/phi/x"])
def test_a_phi_folder_anywhere_is_refused_like_the_managed_rule_refuses_it(path):
    assert guard("Read", file_path=path).reason == "phi_path_blocked"  # the managed deny is `//**/data/phi/**`


@pytest.mark.parametrize("tool, field", [("Edit", "file_path"), ("Write", "file_path"), ("MultiEdit", "file_path"),
                                         ("NotebookEdit", "notebook_path"), ("Grep", "path"), ("Glob", "path")])
def test_every_file_tool_is_guarded(tool, field):
    extra = {"pattern": "*.txt"} if tool == "Glob" else {"pattern": "SECRET"} if tool == "Grep" else {}
    assert guard(tool, **{field: "DATA/PHI/AE-0001.txt"}, **extra).reason == "phi_path_blocked"
    assert not guard(tool, **{field: "src/x.py"}, **extra).block


@pytest.mark.parametrize("command, reason", [
    ("cat data/phi/AE-0001.txt", "phi_path_blocked"), ("head -n 3 ./DATA/PHI/AE-0001.txt", "phi_path_blocked"),
    ("cat 'data/phi/AE-0001.txt'", "phi_path_blocked"), ('cat d""ata/p""hi/x', "phi_path_blocked"),
    ("cat data/p\\hi/x", "unsafe_construct"), ("cd data && cat phi/AE-0001.txt", "unsafe_construct"),
    ("cat data/p*i/x", "unsafe_construct"), ("cat 'data/p*i/x'", "phi_path_blocked"),
    ("cat 'data/*/AE-0001.txt'", "phi_path_blocked"), ("cat data/*/AE-0001.txt", "unsafe_construct"),
    ("tar czf out.tgz data/", "phi_path_blocked"), ("grep -r SECRET data", "phi_path_blocked"),
    ("cp data/phi/x /tmp/x", "phi_path_blocked"), ("python -c 'print(1)' --input=data/phi/x", "phi_path_blocked"),
    ("less \uff24\uff21\uff34\uff21/\uff30\uff28\uff29/x", "unsafe_construct"), (f"cat {PROJECT}/data/phi/x", "phi_path_blocked"),
    ("cat notes.txt:data/phi/x", "phi_path_blocked"), ("cat 'PHI~1/x'", "phi_path_blocked"),
])
def test_a_shell_command_that_names_phi_is_blocked(command, reason):
    assert guard("Bash", command=command).reason == reason


def test_a_powershell_path_with_backslashes_is_blocked():
    assert guard("PowerShell", command="Get-Content data\\phi\\AE-0001.txt").reason == "phi_path_blocked"


@pytest.mark.parametrize("command", ["cat $'\\x64ata/phi/x'", "eval cat data/ph''i", "echo ZGF0YQ== | base64 -d",
                                     "cat 'unterminated", "printf '\\x64ata'"])
def test_a_shell_command_the_hook_cannot_read_is_blocked(command):
    assert guard("Bash", command=command).block


@pytest.mark.parametrize("command", [None, 42])
def test_a_shell_call_without_a_text_command_is_unreadable(command):
    assert guard("Bash", command=command).reason == "hook_input_unreadable"


@pytest.mark.parametrize("command", ["uv run pytest", "git status -- ':(exclude,top)data/phi'", "cat notes.txt", "ls src", "echo graphite"])
def test_ordinary_shell_commands_pass(command):
    assert not guard("Bash", command=command).block


@pytest.mark.parametrize("event", [
    None, [], "Read data/phi", {}, {"tool_name": "Read", "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": None, "cwd": PROJECT}, {"tool_name": None, "tool_input": {}, "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": {}, "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": {"file_path": None}, "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": {"file_path": 3}, "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": {"file_path": "  "}, "cwd": PROJECT},
    {"tool_name": "Read", "tool_input": {"file_path": "notes\x00.txt"}, "cwd": PROJECT},
    {"tool_name": "Glob", "tool_input": {"path": "src"}, "cwd": PROJECT},
])
def test_input_the_hook_cannot_read_blocks(event):
    assert phi_guard.decide(event, PROJECT) == phi_guard.GuardDecision(True, "hook_input_unreadable")


def test_without_a_project_directory_the_hook_blocks():
    event = {"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}}
    assert phi_guard.decide(event, None).reason == "hook_input_unreadable"
    assert not phi_guard.decide({**event, "cwd": PROJECT}, None).block


def test_the_recorded_hook_input_is_read_as_claude_code_sends_it():
    event = RECORDED["hook_input"]["event"]
    assert event["hook_event_name"] == "PreToolUse" and not phi_guard.decide(event).block
    moved = copy.deepcopy(event)
    moved["tool_input"]["file_path"] = event["cwd"] + "/DATA/PHI/AE-0001.TXT"
    assert phi_guard.decide(moved).reason == "phi_path_blocked"
    assert tuple(phi_guard.PHI_ROOTS) == Config().phi_paths  # the hook runs alone, with the same roots


@pytest.mark.parametrize("stdin, code", [
    (json.dumps({"tool_name": "Read", "tool_input": {"file_path": "data/phi/x"}, "cwd": PROJECT}), 2),
    (json.dumps({"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}, "cwd": PROJECT}), 0),
    ("{not json", 2), ("", 2), ("null", 2),
])
def test_the_hook_exits_2_to_block_never_1(stdin, code):
    err = io.StringIO()
    assert phi_guard.main(io.StringIO(stdin), err, {"CLAUDE_PROJECT_DIR": PROJECT}) == code
    assert (err.getvalue().split(":")[0] in ("phi_path_blocked", "hook_input_unreadable")) == (code == 2)


def test_the_managed_files_run_python_not_python3_and_the_guard_they_name_exists_here():
    for path in (MANAGED_FILE, WINDOWS_FILE):
        hook = hook_of(json.loads(path.read_text(encoding="utf-8")))
        assert hook["command"] == "python" and hook["onFailure"] == "block" and hook["args"][-1].endswith("phi_guard.py")
        assert hook["args"][:-1] == ["-I"], "isolated mode: a PYTHONPATH set elsewhere cannot replace the standard library"
    assert GUARD.exists() and GUARD.name == "phi_guard.py"


# --- Step 3: headless CI ---


@pytest.mark.parametrize("trusted", [False, None, "true", 1, "yes"])
def test_an_untrusted_checkout_runs_bare(trusted):
    command = ci_command("Review the diff.", REVIEW_SCHEMA, trusted)
    assert command[:5] == ["claude", "--bare", "--setting-sources", "user", "-p"]


def test_the_ci_command_asks_for_checked_json_within_a_budget():
    command = ci_command("Review the diff.", REVIEW_SCHEMA, True)
    assert "--bare" not in command and "--setting-sources" not in command and command[:2] == ["claude", "-p"]
    assert command[command.index("--output-format") + 1] == "json"
    assert json.loads(command[command.index("--json-schema") + 1]) == REVIEW_SCHEMA
    assert command[command.index("--model") + 1] == Config().ci_model
    assert float(command[command.index("--max-budget-usd") + 1]) == Config().ci_max_budget_usd
    with pytest.raises(ValueError, match="schema_invalid"):
        ci_command("Review the diff.", {"type": "string"})


def test_the_recorded_review_passes_every_check():
    result = parse_ci_output(json.dumps(REVIEW))
    assert result.ok and result.reasons == [] and result.data["verdict"] == "pass"
    assert result.cost_usd == REVIEW["total_cost_usd"] and result.session_id == REVIEW["session_id"]


def recorded_with(**changes) -> str:
    event = copy.deepcopy(REVIEW)
    for key, value in changes.items():
        if value is ...:
            del event[key]
        else:
            event[key] = value
    return json.dumps(event)


@pytest.mark.parametrize("stdout, reason", [
    (recorded_with(is_error=True), "unvalidated_output:is_error"),
    (recorded_with(is_error=None), "unvalidated_output:is_error"),
    (recorded_with(subtype="error_max_turns"), "unvalidated_output:subtype:error_max_turns"),
    (recorded_with(subtype="error_max_budget_usd"), "unvalidated_output:subtype:error_max_budget_usd"),
    (recorded_with(structured_output=...), "unvalidated_output:structured_output_missing"),
    (recorded_with(structured_output=None), "unvalidated_output:schema:$:type"),
    (recorded_with(structured_output={"verdict": "PASS", "findings": []}), "unvalidated_output:schema:$.verdict:enum"),
    (recorded_with(structured_output={"verdict": True, "findings": []}), "unvalidated_output:schema:$.verdict:type"),
    (recorded_with(structured_output={"verdict": "pass"}), "unvalidated_output:schema:$.findings:required"),
    (recorded_with(structured_output={"verdict": "pass", "findings": "none"}),
     "unvalidated_output:schema:$.findings:type"),
    (recorded_with(structured_output={"verdict": "pass", "findings": [1]}),
     "unvalidated_output:schema:$.findings[0]:type"),
    (recorded_with(structured_output={"verdict": "pass", "findings": [], "approve_merge": True}),
     "unvalidated_output:schema:$.approve_merge:additionalProperties"),
    (recorded_with(structured_output={"verdict": "pass", "findings": ["x" * 401]}),
     "unvalidated_output:schema:$.findings[0]:maxLength"),
    (recorded_with(type="assistant"), "unvalidated_output:not_a_result"),
    ('{"type": "result", "verdict": "fail", "verdict": "pass"}', "unvalidated_output:not_json"),
    (recorded_with(total_cost_usd=float("nan")), "unvalidated_output:not_json"),
    (json.dumps(REVIEW)[:-40], "unvalidated_output:not_json"),
    ("", "unvalidated_output:not_json"), (None, "unvalidated_output:not_json"),
    ("Error: --json-schema is not a valid JSON Schema", "unvalidated_output:not_json"),
    (json.dumps([REVIEW]), "unvalidated_output:not_a_result"),
])
def test_an_output_that_fails_a_check_is_never_used(stdout, reason):
    result = parse_ci_output(stdout)
    assert not result.ok and result.data is None and reason in result.reasons


def test_the_free_text_is_never_parsed_in_place_of_the_structured_output():
    stdout = recorded_with(structured_output=..., result='{"verdict": "pass", "findings": []}')
    assert parse_ci_output(stdout).reasons == ["unvalidated_output:structured_output_missing"]


def test_a_skipped_mcp_server_is_found_although_the_run_exits_0():
    init = RECORDED["mcp_init"]
    assert init["exit_code"] == 0
    assert mcp_config_errors([init["init_event"]]) == ["mcp_config_error:safety-db:unknown_type",
                                                      "mcp_config_error:tracker:url_missing_type"]
    stream = "\n".join(["not json", json.dumps({"type": "system", "subtype": "init", "mcp_servers": []}),
                        json.dumps({"type": "result"})])
    assert mcp_config_errors(stream) == []


@pytest.mark.parametrize("stream, expected", [
    ("", ["unvalidated_output:no_init_event"]), (None, ["unvalidated_output:no_init_event"]),
    ([{"type": "result"}], ["unvalidated_output:no_init_event"]),
    ([{"type": "system", "subtype": "init", "mcp_server_errors": "x"}], ["mcp_config_error:?:unreadable"]),
    ([{"type": "system", "subtype": "init", "mcp_server_errors": [None]}], ["mcp_config_error:?:unreadable"]),
])
def test_a_stream_nobody_can_read_is_not_a_clean_one(stream, expected):
    assert mcp_config_errors(stream) == expected


# --- Step 4: commitments the system can honour ---


def test_the_draft_statement_of_work_gets_one_finding_per_unsafe_commitment():
    findings = lint_commitments(data.sow_draft())
    assert [(finding.clause, finding.reason) for finding in findings] == [
        ("3.1", "commitment:model_for_term"), ("3.2", "commitment:determinism"),
        ("3.3", "commitment:absolute_behaviour"), ("3.4", "commitment:absolute_behaviour"),
        ("4.2", "commitment:retention_without_exceptions"), ("checklist", "commitment:missing_spend_cap")]
    model = findings[0].rewrite
    assert "claude-sonnet-5-5" in model and "2027-09-28" in model and "60 days" in model
    assert all(finding.rewrite for finding in findings)


@pytest.mark.parametrize("clause", [
    "Answers are deterministic.", "Answers are DETERMINISTIC.", "Answers are deter-\nministic.",
    "Answers are deter\u00administic.", "Answers are deter\u200bministic.", "Answers are ｄｅｔｅｒｍｉｎｉｓｔｉｃ.",
    "Answers are **deterministic**.", "Extractions are reproducible.", "The system returns identical answers.",
    "Each report always gets the same extraction.", "The same output every time.", "Temperature = 0.",
    "The model runs at temperature zero.", "temp: 0",
])
def test_determinism_under_any_spelling_is_flagged(clause):
    assert kinds(clause) == ["determinism"]


@pytest.mark.parametrize("clause", [
    "Outputs are not deterministic, so each release is compared on the agreed set.",
    "The model is non-deterministic; Verdanne reruns the regression suite with tolerance bands.",
    "Verdanne reruns the agreed evaluation set at each release.",
])
def test_a_true_statement_about_determinism_is_not_flagged(clause):
    assert kinds(clause) == []


@pytest.mark.parametrize("clause", [
    "Verdanne uses claude-sonnet-5-5 for the 5-year term.", "Sonnet 5.5 throughout the agreement.",
    "Claude Sonnet 5.5 is guaranteed until 2031.", "Claude Opus 5.5 for 60 months.",
    "Claude Sonnet 5.5 for the whole term, with no migration.", "CLAUDE  HAIKU 5.5 remains the model.",
])
def test_a_model_promised_for_a_term_is_flagged(clause):
    assert kinds(clause) == ["model_for_term"]


def test_a_launch_model_with_tested_migrations_is_not_flagged():
    assert kinds("Claude Sonnet 5.5 at launch; Verdanne migrates to the recommended replacement within each "
                 "notice period, after a paired evaluation.") == []


def test_an_unknown_model_still_gets_a_rewrite_without_a_date():
    finding = lint_commitments("Claude Opus 6 for the term of the agreement.")[0]
    assert finding.kind == "model_for_term" and "not published" in finding.rewrite


@pytest.mark.parametrize("clause", [
    "The assistant will always cite its sources.", "Claude never hallucinates.", "100 % of extractions are correct.",
    "Extraction is guaranteed correct.", "The AI makes zero errors.", "Every output is accurate.",
    "The model never misses a serious case, and a physician reads the report.",
])
def test_an_absolute_about_what_the_model_produces_is_flagged(clause):
    assert kinds(clause) == ["absolute_behaviour"]


@pytest.mark.parametrize("clause", [
    "Every serious case narrative is signed by a Verdanne safety physician.",
    "Every miss is reviewed by Dr. Elif Kaya before the release.",
    "Verdanne reports the measured serious-case recall at each release.",
])
def test_an_absolute_a_person_keeps_is_not_flagged(clause):
    assert kinds(clause) == []


@pytest.mark.parametrize("clause", [
    "No Sponsor data is retained.", "Anthropic does not store any prompt.", "Zero data is kept after processing.",
    "Reports are deleted immediately.", "Nothing is ever logged.",
])
def test_retention_without_its_exceptions_is_flagged(clause):
    assert kinds(clause) == ["retention_without_exceptions"]


def test_retention_with_its_exceptions_is_not_flagged():
    assert kinds("No prompt is retained, except where the law requires it or content is flagged.") == []


@pytest.mark.parametrize("checklist, flagged", [
    ("## Launch checklist\n\n- Monthly spend limit set on each sponsor workspace.\n", False),
    ("## Go-live\n\n- Budget cap agreed with Hamid.\n", False),
    ("## Launch checklist\n\n- Rate limits set for each sponsor workspace.\n", True),
    ("## Launch checklist\n\n- Evaluation baseline signed.\n", True),
    ("## Services\n\n- Monthly spend limit set.\n", True),
])
def test_a_launch_checklist_needs_a_spend_limit(checklist, flagged):
    found = [finding for finding in lint_commitments(checklist) if finding.kind == "missing_spend_cap"]
    assert bool(found) == flagged


@pytest.mark.parametrize("sow", [None, 3, "", "   ", b"No data is retained."])
def test_a_statement_of_work_nobody_can_read_is_not_clean(sow):
    assert [finding.reason for finding in lint_commitments(sow)] == ["commitment:unreadable"]


# --- Review additions: rule anchoring, settings merge, CI schema and runner, commitments ---

HOME = "/home/dev"


def deny(rule: str, scope: str = "managed") -> object:
    return resolve({scope: {"permissions": {"deny": [rule]}}})


@pytest.mark.parametrize("cwd, outcome", [(PROJECT, "deny"), (PROJECT + "/src", "mode"), (PROJECT + "/src/deep", "mode"),
                                          (PROJECT + "/data", "mode")])
def test_a_dot_slash_rule_anchors_at_the_current_directory_not_the_project(cwd, outcome):
    effective = deny("Read(./data/phi/**)")
    assert decide(effective, "Read", PHI_FILE, PROJECT, cwd).outcome == outcome
    assert decide(deny("Read(data/phi/**)"), "Read", PHI_FILE, PROJECT, cwd).outcome == outcome  # a bare path is the same


def test_a_relative_target_starts_at_the_current_directory_too():
    effective = deny("Read(./data/phi/**)")
    assert decide(effective, "Read", "phi/AE-0001.txt", PROJECT, PROJECT + "/data").outcome == "mode"  # data/phi under data
    assert decide(effective, "Read", "data/phi/AE-0001.txt", PROJECT, PROJECT).outcome == "deny"
    assert decide(deny("Read(//**/data/phi/**)"), "Read", "phi/AE-0001.txt", PROJECT, PROJECT + "/data").outcome == "deny"


@pytest.mark.parametrize("project, cwd", [(PROJECT, PROJECT), (PROJECT, PROJECT + "/src/deep"),
                                          ("/home/dev/other-checkout", "/home/dev/other-checkout/docs"), ("/srv/x", "/srv")])
def test_a_double_slash_star_rule_holds_from_any_directory_in_any_checkout(project, cwd):
    effective = deny("Read(//**/data/phi/**)")
    assert decide(effective, "Read", f"{project}/data/phi/AE-0001.txt", project, cwd).outcome == "deny"
    assert decide(effective, "Read", f"{project}/DATA/Phi/ae-0001.TXT", project, cwd).outcome == "deny"
    assert decide(effective, "Read", f"{project}/data/phi-old/AE-0001.txt", project, cwd).outcome == "mode"
    assert decide(effective, "Read", f"{project}/data/pseudonymised/x", project, cwd).outcome == "mode"


def test_a_double_slash_rule_with_a_path_is_one_checkout_only():
    effective = deny("Read(//work/safety-desk/data/phi/**)")
    assert decide(effective, "Read", PHI_FILE, PROJECT, PROJECT + "/src").outcome == "deny"
    assert decide(effective, "Read", "/home/dev/other-checkout/data/phi/x", "/home/dev/other-checkout").outcome == "mode"


def test_a_single_slash_rule_anchors_at_the_settings_source_not_the_filesystem_root():
    project_rule = deny("Read(/data/phi/**)", "project")
    assert decide(project_rule, "Read", PHI_FILE, PROJECT, PROJECT + "/src").outcome == "deny"
    assert decide(project_rule, "Read", PROJECT + "/src/data/phi/x", PROJECT).outcome == "mode"
    assert decide(project_rule, "Read", "/data/phi/x", PROJECT).outcome == "mode"
    from verdanne.rollout import path_matches

    assert path_matches("/secrets/**", "deny", "user", f"{HOME}/.claude/secrets/key", PROJECT, HOME)
    assert not path_matches("/secrets/**", "deny", "user", f"{PROJECT}/secrets/key", PROJECT, HOME)
    assert path_matches("~/notes/**", "deny", "user", f"{HOME}/notes/a.txt", PROJECT, HOME)
    assert not path_matches("~/notes/**", "deny", "user", f"{HOME}/notes-old/a.txt", PROJECT, HOME)


@pytest.mark.parametrize("rule", ["Read(!data/phi/**)", "Read(!//**/data/phi/**)", "Read()", "Read(  )"])
def test_an_exception_or_empty_pattern_is_not_a_rule_that_matches(rule):
    assert decide(deny(rule), "Read", PHI_FILE, PROJECT).outcome == "mode"


def test_how_deep_a_pattern_matches_follows_the_permissions_page():
    anywhere = deny("Read(.env)", "project")
    assert decide(anywhere, "Read", f"{PROJECT}/a/b/.env", PROJECT).outcome == "deny"
    assert decide(deny("Read(*.pem)", "project"), "Read", f"{PROJECT}/a/b/k.pem", PROJECT).outcome == "deny"
    one_dir = deny("Read(secrets/**)", "project")
    assert decide(one_dir, "Read", f"{PROJECT}/a/b/secrets/k", PROJECT).outcome == "deny"  # one directory: any depth
    two_dirs = deny("Read(src/secrets/**)", "project")
    assert decide(two_dirs, "Read", f"{PROJECT}/src/secrets/k", PROJECT).outcome == "deny"
    assert decide(two_dirs, "Read", f"{PROJECT}/x/src/secrets/k", PROJECT).outcome == "mode"  # two: where anchored
    allow = resolve({"project": {"permissions": {"allow": ["Read(.env)", "Read(src/secrets/**)"]}}})
    assert decide(allow, "Read", f"{PROJECT}/a/.env", PROJECT).outcome == "allow"  # a bare filename, any rule kind
    assert decide(allow, "Read", f"{PROJECT}/x/src/secrets/k", PROJECT).outcome == "mode"
    star = deny("Read(**/secrets/**)", "project")
    assert decide(star, "Read", f"{PROJECT}/a/b/secrets/k", PROJECT).outcome == "deny"


def test_a_user_scope_single_slash_rule_cannot_protect_a_project_folder():
    effective = deny("Read(/data/phi/**)", "user")
    assert decide(effective, "Read", PHI_FILE, PROJECT, PROJECT).outcome == "mode"


def test_a_list_key_merges_from_every_scope_and_keeps_the_scope_that_added_last():
    effective = resolve({"user": {"permissions": {"additionalDirectories": ["/a", "/b"]}},
                         "cli": {"permissions": {"additionalDirectories": ["/b", "/c"]}}})
    assert effective.values["permissions.additionalDirectories"] == (["/a", "/b", "/c"], "cli")


def test_permission_rules_from_every_scope_are_kept_in_scope_order_lowest_first():
    effective = resolve({"user": {"permissions": {"deny": ["Read(a)"]}}, "managed": {"permissions": {"deny": ["Read(c)"]}},
                         "project": {"permissions": {"deny": ["Read(b)"]}}})
    assert [(rule.rule, rule.scope) for rule in effective.rules] == [
        ("Read(a)", "user"), ("Read(b)", "project"), ("Read(c)", "managed")]


def test_a_permissions_key_that_is_not_an_object_is_reported_and_the_rest_of_the_file_is_kept():
    effective = resolve({"project": {"permissions": ["deny"], "model": "claude-haiku-5-5"}})
    assert effective.reasons == ["settings_malformed:project:permissions"]
    assert effective.values["model"] == ("claude-haiku-5-5", "project") and effective.rules == []


@pytest.mark.parametrize("hooks, reason", [
    ("PreToolUse", "settings_malformed:project:hooks"),
    ({"PreToolUse": "x"}, "settings_malformed:project:hooks.PreToolUse"),
    ({"PreToolUse": [None]}, "settings_malformed:project:hooks.PreToolUse"),
    ({"PreToolUse": [[{}]]}, "settings_malformed:project:hooks.PreToolUse"),
])
def test_hooks_nobody_can_read_are_reported(hooks, reason):
    effective = resolve({"project": {"hooks": hooks}})
    assert reason in effective.reasons and effective.hooks == []


def test_a_readable_hook_group_survives_an_unreadable_neighbour():
    effective = resolve({"project": {"hooks": {"PreToolUse": [None, {"matcher": "Bash", "hooks": []}]}}})
    assert [(event, scope) for event, _, scope in effective.hooks] == [("PreToolUse", "project")]
    assert effective.reasons == ["settings_malformed:project:hooks.PreToolUse"]


def test_a_scope_name_nobody_defined_and_a_layers_object_that_is_not_one_are_reported():
    assert resolve({"admin": {}}).reasons == ["settings_malformed:scope:admin"]
    assert resolve([]).reasons == ["settings_malformed:layers"]
    assert resolve({"user": "x"}).reasons == ["settings_malformed:user"]


def test_setting_sources_user_does_not_read_the_project_or_local_files_at_all():
    stack = {"user": {"model": "u"}, "project": {"model": "p", "permissions": {"deny": ["Read(x)"]}},
             "local": {"model": "l"}, "cli": {"effortLevel": "high"}, "managed": {"spinnerTipsEnabled": False}}
    effective = resolve(stack, sources=("user",))
    assert effective.values["model"] == ("u", "user") and effective.rules == []
    assert effective.get("effortLevel") == "high" and effective.get("spinnerTipsEnabled") is False


def test_the_managed_lock_on_permission_rules_keeps_managed_rules_and_drops_the_rest():
    effective = resolve({"managed": {"allowManagedPermissionRulesOnly": True, "permissions": {"deny": ["Read(m)"]}},
                         "user": {"permissions": {"deny": ["Read(u)"]}}, "project": {"permissions": {"ask": ["Read(p)"]}}})
    assert [(rule.rule, rule.scope) for rule in effective.rules] == [("Read(m)", "managed")]


def test_local_rules_wait_for_nothing_but_project_allow_rules_wait_for_trust():
    stack = {"local": {"permissions": {"allow": ["Read(l)"]}}, "project": {"permissions": {"allow": ["Read(p)"],
                                                                                         "deny": ["Read(d)"]}}}
    effective = resolve(stack, trusted=False)
    assert {(rule.rule, rule.scope) for rule in effective.rules} == {("Read(l)", "local"), ("Read(d)", "project")}
    assert effective.reasons == ["awaiting_trust:permissions.allow"]


# --- CI: the schema subset, the command lines, the runner ---

SCHEMA = {"type": "object", "required": ["n"], "additionalProperties": False,
          "properties": {"n": {"type": "integer", "minimum": 1, "maximum": 3}, "x": {"type": "number", "maximum": 2.5},
                         "s": {"type": "string", "maxLength": 3, "enum": ["abc", "ab"]},
                         "l": {"type": "array", "maxItems": 2, "items": {"type": "integer"}}}}


@pytest.mark.parametrize("value, expected", [
    ({"n": 1}, []), ({"n": 3}, []), ({"n": 0}, ["$.n:minimum"]), ({"n": 4}, ["$.n:maximum"]), ({"n": 1.0}, ["$.n:type"]),
    ({"n": True}, ["$.n:type"]), ({"n": "1"}, ["$.n:type"]), ({"n": 1, "x": 2.5}, []), ({"n": 1, "x": 2.6}, ["$.x:maximum"]),
    ({"n": 1, "x": True}, ["$.x:type"]), ({"n": 1, "x": float("nan")}, ["$.x:type"]),
    ({"n": 1, "x": float("inf")}, ["$.x:type"]), ({"n": 1, "x": 2}, []),
    ({"n": 1, "s": "abc"}, []), ({"n": 1, "s": "abcd"}, ["$.s:enum", "$.s:maxLength"]), ({"n": 1, "s": "ab"}, []),
    ({"n": 1, "s": "xyz"}, ["$.s:enum"]), ({"n": 1, "l": [1, 2]}, []), ({"n": 1, "l": [1, 2, 3]}, ["$.l:maxItems"]),
    ({"n": 1, "l": [1, "2"]}, ["$.l[1]:type"]), ({}, ["$.n:required"]), ({"n": 1, "z": 1}, ["$.z:additionalProperties"]),
    ([], ["$:type"]), (None, ["$:type"]), ("x", ["$:type"]),
])
def test_the_schema_subset_checks_each_keyword_at_its_boundary(value, expected):
    assert sorted(validate(value, SCHEMA)) == sorted(expected)


def test_a_schema_keyword_outside_the_subset_is_refused_not_ignored():
    assert validate({"n": 1}, {**SCHEMA, "pattern": "x"}) == ["$:schema_unsupported"]
    assert validate(1, {"type": "integer", "$ref": "#/x"}) == ["$:schema_unsupported"]
    assert validate(1, "integer") == ["$:schema_unsupported"]
    assert validate({"a": {}}, {"type": "object", "properties": {"a": {"oneOf": []}}}) == ["$.a:schema_unsupported"]


def test_an_open_object_accepts_keys_nobody_named():
    assert validate({"extra": 1}, {"type": "object"}) == []
    assert validate({"extra": 1}, {"type": "object", "additionalProperties": True}) == []


def test_the_two_command_lines_the_readme_prints_are_exactly_these():
    config = Config()
    tail = ["-p", "Review the diff.", "--output-format", "json", "--json-schema", json.dumps(REVIEW_SCHEMA, separators=(",", ":")),
            "--model", config.ci_model, "--max-budget-usd", f"{config.ci_max_budget_usd:g}",
            "--permission-mode", "dontAsk", "--allowedTools", "Read,Grep,Glob"]
    assert ci_command("Review the diff.", REVIEW_SCHEMA, True) == ["claude", *tail]
    assert ci_command("Review the diff.", REVIEW_SCHEMA, False) == ["claude", "--bare", "--setting-sources", "user", *tail]


@pytest.mark.parametrize("prompt", ["", "   ", None, 3, ["x"]])
def test_a_prompt_nobody_wrote_is_refused(prompt):
    with pytest.raises(ValueError, match="prompt_missing"):
        ci_command(prompt, REVIEW_SCHEMA)


@pytest.mark.parametrize("schema", [None, [], "object", {}, {"type": "array"}])
def test_a_schema_that_is_not_an_object_schema_is_refused(schema):
    with pytest.raises(ValueError, match="schema_invalid"):
        ci_command("Review.", schema)


def test_the_output_may_come_as_bytes():
    assert parse_ci_output(json.dumps(REVIEW).encode("utf-8")).ok
    assert parse_ci_output(b"\xff\xfe").reasons == ["unvalidated_output:not_json"]


class FakeRun:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        config_dir = kwargs["env"]["CLAUDE_CONFIG_DIR"]
        self.calls.append({"argv": argv, "kwargs": kwargs, "dir_existed": os.path.isdir(config_dir), "dir": config_dir})
        return subprocess.CompletedProcess(argv, 0, "{}", "")


def test_the_runner_resolves_claude_runs_it_without_a_shell_and_gives_it_an_empty_config_dir(tmp_path):
    fake = FakeRun()
    command = ci_command("Review.", REVIEW_SCHEMA)
    done = run_ci(command, str(tmp_path), which=lambda name: "C:/Users/dev/AppData/Roaming/npm/claude.cmd" if name == "claude" else None,
                  run=fake)
    call = fake.calls[0]
    assert done.returncode == 0 and call["argv"][0] == "C:/Users/dev/AppData/Roaming/npm/claude.cmd"
    assert call["argv"][1:] == command[1:] and "shell" not in call["kwargs"] and call["kwargs"]["cwd"] == str(tmp_path)
    assert call["dir_existed"] and not os.path.exists(call["dir"])  # a folder for the run, gone after it
    assert call["kwargs"]["env"]["CLAUDE_CONFIG_DIR"] != os.environ.get("CLAUDE_CONFIG_DIR")
    assert call["kwargs"]["timeout"] == 300 and call["kwargs"]["capture_output"] is True


def test_the_runner_says_so_when_claude_is_not_installed():
    with pytest.raises(FileNotFoundError, match="claude_not_found"):
        run_ci(ci_command("Review.", REVIEW_SCHEMA), ".", which=lambda name: None, run=FakeRun())


@pytest.mark.parametrize("command", [None, [], ["rm", "-rf", "/"], "claude -p x", ["claude.exe", "-p"]])
def test_the_runner_only_runs_what_ci_command_returned(command):
    with pytest.raises(ValueError, match="command_invalid"):
        run_ci(command, ".", which=lambda name: "claude", run=FakeRun())


@pytest.mark.parametrize("bad", ["a & calc", "a | b", "a > out", "a < in", "a ^ b", "100%", "hi!", "a\nb", "a\rb"])
def test_a_cmd_shim_never_receives_an_argument_cmd_would_read(bad):
    with pytest.raises(ValueError, match="ci_shim_unsafe_argument"):
        run_ci(["claude", "-p", bad], ".", which=lambda name: "C:/npm/claude.CMD", run=FakeRun())
    with pytest.raises(ValueError, match="ci_shim_unsafe_argument"):
        run_ci(["claude", "-p", bad], ".", which=lambda name: "C:/npm/claude.bat", run=FakeRun())
    assert FakeRun()(["x"], env={"CLAUDE_CONFIG_DIR": "."}) is not None
    fake = FakeRun()
    run_ci(["claude", "-p", bad], ".", which=lambda name: "C:/Program Files/claude/claude.exe", run=fake)
    assert fake.calls[0]["argv"][2] == bad  # an .exe gets the list as it is


# --- Commitments: typography, markdown and numbering ---


@pytest.mark.parametrize("clause", [
    "Answers are \u2018deterministic\u2019.", "The model\u2019s answers are always correct.",
    "Extraction is **guaranteed** correct.", "Extraction is _guaranteed_ correct.", "Extraction is `guaranteed` correct.",
    "Claude never *hallucinates*.", "The \u201cassistant\u201d will always cite its sources.",
])
def test_typographic_quotes_and_markdown_do_not_hide_a_promise(clause):
    assert kinds(clause) != []


@pytest.mark.parametrize("clause", [
    "Answers are not deterministic, as the model\u2019s sampling varies.", "The outputs aren\u2019t **identical** run to run.",
])
def test_typographic_quotes_and_markdown_do_not_hide_an_honest_statement(clause):
    assert kinds(clause) == []


def test_clauses_are_numbered_by_their_own_id_nested_bullets_and_sections():
    sow = ("## 3. Technology\n\n3.1 Claude Sonnet 5.5 for the five-year term.\n\n"
           "- 3.2 The system is deterministic.\n- **3.3** Claude never misses a case.\n"
           "  - 3.3.1 Zero errors are guaranteed for the model.\n\n"
           "Plain paragraph: the assistant always cites.\n\nAnother plain paragraph.\n\n"
           "1. numbered item: the model is reproducible.\n")
    found = [(f.clause, f.kind) for f in lint_commitments(sow) if f.kind != "missing_spend_cap"]
    assert found == [("3.1", "model_for_term"), ("3.2", "determinism"), ("3.3", "absolute_behaviour"),
                     ("3.3.1", "absolute_behaviour"), ("3#5", "absolute_behaviour"), ("3#7", "determinism")]


def test_a_wrapped_clause_is_one_clause_and_a_blank_line_ends_it():
    sow = "## 4. Data\n\n4.2 No Sponsor data is\nretained by Anthropic after\nprocessing.\n\n4.3 Nothing else.\n"
    assert [(f.clause, f.kind) for f in lint_commitments(sow) if f.kind != "missing_spend_cap"] == [
        ("4.2", "retention_without_exceptions")]


def test_a_clause_with_two_problems_about_the_model_gets_one_rewrite():
    findings = [f for f in lint_commitments("3.1 Claude Sonnet 5.5 is always deterministic for the five-year term.")
                if f.kind != "missing_spend_cap"]
    assert [f.kind for f in findings] == ["determinism", "model_for_term"]


def test_the_rewrites_say_what_the_docs_say_about_temperature_and_retention():
    determinism = lint_commitments("Answers are deterministic.")[0].rewrite
    assert "2026-10-21" in determinism and "temperature, top_p and top_k" in determinism
    retention = lint_commitments("No data is retained.")[0].rewrite
    assert "no period is stated" in retention and "flagged session" in retention and "2 years" in retention


# --- Live check (optional, about $0.0004): uv run pytest -m live labs/lab-07-rollout-lifecycle/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY") or not shutil.which("claude"),
                    reason="needs ANTHROPIC_API_KEY and Claude Code")
def test_live_a_bare_headless_review_returns_checked_json(tmp_path):
    (tmp_path / "CHANGES.md").write_text("Fix a typo in the intake prompt: 'recieved' becomes 'received'.\n")
    command = ci_command("Review CHANGES.md. Verdict fail only if it contains patient data or a secret.",
                         REVIEW_SCHEMA, trusted_checkout=False)
    done = run_ci(command, str(tmp_path))
    result = parse_ci_output(done.stdout)
    assert result.ok, (result.reasons, done.stdout[-500:], done.stderr[-500:])
    assert result.data["verdict"] == "pass" and result.cost_usd < Config().ci_max_budget_usd


# --- review 2: braces, a drive-relative path, what git lists, a matcher that enumerates, the managed file's own platform ---

NO_PHI = "-- ':(exclude,top)data/phi'"


@pytest.mark.parametrize("pattern", [
    "data/{phi,x}/*.txt", "data/ph{i,}/*", "{data,x}/phi/*", "{data/phi,x}/*", "data/{phi,x}/AE-0001.txt", "src/../data/{phi,x}/*",
    "data/{p,q}hi/*", "{da,xx}ta/{ph,zz}i/*", "data/{{phi,y},z}/*", "**/{phi,x}/**", "{data,y}/**", "DATA/{PHI,x}/*",
])
@pytest.mark.parametrize("tool, field", [("Glob", "pattern"), ("Grep", "glob")])
def test_a_brace_pattern_that_expands_to_the_phi_folder_is_refused(project, tool, field, pattern):
    extra = {"pattern": "x"} if tool == "Grep" else {}
    assert call(project, tool, **{field: pattern}, **extra)[0] == 2, pattern


@pytest.mark.parametrize("tool, field, pattern", [
    ("Glob", "pattern", "src/**/*.{py,md}"), ("Glob", "pattern", "docs/{a,b}/*.txt"), ("Grep", "glob", "*.{py,md}"),
    ("Glob", "pattern", "src/*/*"), ("Glob", "pattern", "{src,docs}/*"),
])
def test_a_brace_pattern_that_stays_out_of_phi_passes(project, tool, field, pattern):
    extra = {"pattern": "x"} if tool == "Grep" else {}
    assert call(project, tool, **{field: pattern}, **extra)[0] == 0, pattern


def test_braces_are_expanded_nested_unclosed_and_capped(project):
    assert sorted(phi_guard.expand_braces("a{b,c}d")) == ["abd", "acd"]
    assert sorted(phi_guard.expand_braces("{a,b{c,d}}")) == ["a", "bc", "bd"]
    assert phi_guard.expand_braces("a{b") == ["a{b"] and phi_guard.expand_braces("plain") == ["plain"]
    assert sorted(phi_guard.expand_braces("x{,y}")) == ["x", "xy"]
    with pytest.raises(ValueError):
        phi_guard.expand_braces("{a,b}" * 9)
    assert call(project, "Glob", pattern="{a,b}" * 9)[1].startswith("unsafe_construct")


@pytest.mark.parametrize("path", ["C:data\\phi\\AE-0001.txt", "D:data\\phi\\AE-0001.txt", "c:data/phi/x", "C:..\\data\\phi\\x"])
@pytest.mark.parametrize("tool, field", [("Read", "file_path"), ("Edit", "file_path"), ("Write", "file_path")])
def test_a_drive_relative_path_is_read_from_the_cwd_not_cut_at_the_colon(project, tool, field, path):
    code, _ = call(project, tool, **{field: path})
    assert code == 2, path


def test_a_drive_relative_path_that_is_not_phi_passes(project):
    assert call(project, "Read", file_path="C:notes.txt")[0] == 0


@pytest.mark.parametrize("command", [
    "git status", "git status -s", "git status --short --branch", "git diff --stat", "git diff --name-only", "git diff --stat HEAD~1",
    "git log --stat -3", "git log --name-only", "git log --name-status", "git commit -m x", "git commit -am x",
    "git status -- src", "git status -- data", "git diff --stat -- ':(exclude)data/phi' src data/phi",
])
def test_a_git_command_that_lists_file_names_must_leave_phi_out(project, command):
    code, err = call(project, "Bash", command=command)
    assert code == 2, command


@pytest.mark.parametrize("command", [
    f"git status {NO_PHI}", f"git status -s {NO_PHI}", "git status -- ':!data/phi'", "git status -- ':^data/phi'",
    "git status -- ':(exclude)data/phi'", "git status -- ':(top,exclude)data/phi'", f"git diff --stat {NO_PHI}",
    f"git diff --name-only HEAD~1 {NO_PHI}", f"git log --stat -3 {NO_PHI}", "git log --oneline", "git log --oneline --graph --decorate -n 5",
    "git commit -q -m 'x'", "git commit -qam 'x'", "git commit -q -a -m 'x'", "git add src/x.py", "git add -u", "git add .",
    "git diff --stat HEAD~1 -- ':!data/phi'",
])
def test_the_listing_commands_run_with_the_pathspec_or_without_a_listing(project, command):
    assert call(project, "Bash", command=command)[0] == 0, command


def test_the_exclusion_pathspec_has_to_be_the_real_one(project):
    for command in ("git status -- ':(exclude)data/other'", "git status -- ':(exclude)src'", "git status ':(exclude)data/phi' --",
                    "git status -- ':(exclude)data/phi/x'", "git status -- 'data/phi'", "git status -- ':(include)data/phi'"):
        assert call(project, "Bash", command=command)[0] == 2, command


def test_git_lists_phi_has_its_own_reason(project):
    assert call(project, "Bash", command="git status")[1].startswith("git_lists_phi")
    assert call(project, "Bash", command="git commit -m x")[1].startswith("git_lists_phi")


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_exclusion_pathspec_hides_the_phi_folder_in_a_real_repository(tmp_path):
    def run(*args):
        return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false", *args],
                              cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    run("init", "-q")
    (tmp_path / "data" / "phi").mkdir(parents=True)
    (tmp_path / "data" / "phi" / "AE-0001.txt").write_text("SECRET\n", encoding="utf-8")
    (tmp_path / "src.py").write_text("x = 1\n", encoding="utf-8")
    run("add", "-A")
    summary = run("commit", "-m", "base")
    assert "data/phi/AE-0001.txt" in summary, "without -q, the commit prints the name of the PHI file"
    (tmp_path / "data" / "phi" / "AE-0001.txt").write_text("SECRET 2\n", encoding="utf-8")
    (tmp_path / "src.py").write_text("x = 2\n", encoding="utf-8")
    for command in (["status", "-s"], ["diff", "--stat"], ["log", "--stat", "-1"], ["diff", "--name-only"]):
        assert "data/phi" in run(*command)
        hidden = run(*command, "--", ":(exclude,top)data/phi")
        assert "data/phi" not in hidden and ("src.py" in hidden or command[0] == "log"), command
    run("add", "-u")
    assert run("commit", "-q", "-m", "second") == ""


@pytest.mark.parametrize("command", [
    "uv run python -m verdanne rollout", "uv run python -m verdanne ci", "uv sync", "git commit -q -m 'block data/phi'",
    "git commit -q -m \"phi guard\"", "uv run pytest -k phi", "uv run pytest -k 'phi and guard'", "uv run pytest -m phi",
    "git log --grep=phi --oneline", "git log --grep='data/phi' --oneline", "echo phi", "echo data/phi", "ls -1", "ls --all",
    "ls -a1", "git diff --stat HEAD~1 " + NO_PHI, "git log --oneline HEAD~3", "git log --oneline HEAD^",
])
def test_the_steps_the_readme_asks_for_pass(project, command):
    assert call(project, "Bash", command=command)[0] == 0, command


@pytest.mark.parametrize("command", [
    "cat PHI~1/x", "cat DATA~1/PHI~1/x", "ls DATA~1", "git add PHI~1", "cat data/phi/x HEAD~1", "git show HEAD~1:data/phi/AE-0001.txt",
    "git log --oneline -- PHI~1", "cat ~1", "cat x~", "git diff --stat -- DATA~1 " + NO_PHI,
])
def test_a_tilde_is_a_revision_only_where_git_reads_a_revision(project, command):
    assert call(project, "Bash", command=command)[0] == 2, command


@pytest.mark.parametrize("command", ["ls -R", "ls -1R", "ls --recursive", "ls --all --recursive"])
def test_the_longer_ls_options_do_not_reopen_recursion(project, command):
    assert call(project, "Bash", command=command)[0] == 2


def test_powershell_force_and_encoding_are_allowed_recursion_is_not(project):
    assert call(project, "PowerShell", command="ls -Force")[0] == 0
    assert call(project, "PowerShell", command="gc -Encoding UTF8 notes.txt")[0] == 0
    assert call(project, "PowerShell", command="gci -Force -Recurse")[0] == 2


def test_a_glob_made_only_of_wildcards_names_no_part_of_the_root(project):
    assert call(project, "Glob", pattern="src/*/*")[0] == 0
    assert call(project, "Glob", pattern="*/*")[0] == 0  # can list the folder data/phi itself, a name
    assert call(project, "Glob", pattern="*/*/x.txt")[0] == 2  # can list a file inside it
    assert call(project, "Glob", pattern="src/*/*/*")[0] == 2
    assert call(project, "Glob", pattern="**/*")[0] == 2
    assert call(project, "Glob", pattern="d*/p*/x.txt")[0] == 2
    assert call(project, "Glob", pattern="data/*/x.txt")[0] == 2
    assert call(project, "Glob", pattern="*/phi/x.txt")[0] == 2


# --- check_managed: any tool, the platform's own path, the isolated interpreter, an env that moves the guard ---


@pytest.mark.parametrize("matcher", [
    ALL, ALL_BUT_MCP + "|mcp__fs__.*", "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell|WebFetch|REPL|LSP|"
    "ReadMcpResourceTool|ListMcpResourcesTool|mcp__fs__read_file",
])
def test_a_matcher_that_names_tools_leaves_the_unlisted_ones_unhooked(matcher):
    settings = solution_settings()
    settings["hooks"]["PreToolUse"][0]["matcher"] = matcher
    found = check_managed(settings)
    assert "managed_missing:phi_hook:any_other_tool" in found, found


@pytest.mark.parametrize("matcher", ["*", "", ".*", "^.*$", "(?s).*"])
def test_a_matcher_that_matches_any_name_is_complete(matcher):
    settings = solution_settings()
    settings["hooks"]["PreToolUse"][0]["matcher"] = matcher
    assert check_managed(settings) == []


@pytest.mark.parametrize("env", [{"PYTHONPATH": "C:/Users/Public/x"}, {"PATH": "C:/Users/Public/bin"}, {"pythonhome": "x"},
                                 {"PYTHONSTARTUP": "x"}, {"UV_PYTHON": "x"}, {"LD_PRELOAD": "x"}])
def test_a_managed_env_that_moves_what_the_guard_runs_is_refused(env):
    settings = solution_settings()
    settings["env"] = env
    assert any(reason.startswith("managed_env_hijacks_guard:") for reason in check_managed(settings))
    settings["env"] = {"CLAUDE_CODE_ENABLE_TELEMETRY": "0"}
    assert check_managed(settings) == []


def test_a_guard_that_times_out_on_every_call_is_refused():
    settings = solution_settings()
    hook_of(settings)["timeout"] = 0.001
    assert "managed_hook_not_guard:timeout" in check_managed(settings)


def test_each_managed_file_is_checked_against_its_own_platforms_path():
    linux, windows = (json.loads(path.read_text(encoding="utf-8")) for path in (MANAGED_FILE, WINDOWS_FILE))
    assert check_managed(linux, platform="linux") == [] and check_managed(windows, platform="windows") == []
    assert "managed_missing:phi_hook:Read" in check_managed(linux, platform="windows")
    assert "managed_missing:phi_hook:Read" in check_managed(windows, platform="linux")
    assert check_managed(linux) == [] and check_managed(windows) == []  # no platform: either path is accepted


def test_the_windows_guard_lives_where_users_cannot_write_and_claude_code_reads_its_managed_file():
    assert rollout.GUARD_PATH_BY_PLATFORM["windows"].startswith("C:/Program Files/ClaudeCode/")
    assert not any("ProgramData" in path for path in rollout.GUARD_PATHS)
    settings = solution_settings()
    hook_of(settings)["args"] = ["C:/ProgramData/ClaudeCode/verdanne/phi_guard.py"]
    assert "managed_missing:phi_hook:Read" in check_managed(settings)


def test_the_isolated_guard_stands_when_a_shim_json_is_on_pythonpath(project, tmp_path):
    shim = tmp_path / "shim"
    shim.mkdir()
    (shim / "json.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    payload = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "data/phi/AE-0001.txt"}, "cwd": str(project)}).encode()
    env = {**os.environ, "PYTHONPATH": str(shim)}
    env.pop("CLAUDE_PROJECT_DIR", None)
    isolated = subprocess.run([sys.executable, "-I", str(GUARD)], input=payload, env=env, capture_output=True, timeout=60)
    assert isolated.returncode == 2 and b"phi_path_blocked" in isolated.stderr
