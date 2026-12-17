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
from pathlib import Path

import pytest

from verdanne import data, phi_guard
from verdanne.ci import REVIEW_SCHEMA, ci_command, mcp_config_errors, parse_ci_output
from verdanne.commitments import lint_commitments
from verdanne.config import Config
from verdanne.rollout import check_managed, decide, resolve

PROJECT = "/work/safety-desk"
PHI_FILE = f"{PROJECT}/data/phi/AE-0001.txt"
MANAGED_FILE = Path(__file__).resolve().parents[1] / "rollout" / "managed-settings.json"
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
    assert other.mode == "default" and "repo_cannot_impose:permissions.defaultMode" in other.reasons


@pytest.mark.parametrize("scope", ["project", "local"])
@pytest.mark.parametrize("mode", ["auto", "bypassPermissions"])
def test_a_repository_cannot_impose_auto_or_bypass(scope, mode):
    effective = resolve({scope: {"permissions": {"defaultMode": mode}}})
    assert effective.mode == "default" and effective.reasons == ["repo_cannot_impose:permissions.defaultMode"]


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
    effective = resolve(stack, trusted)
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


def test_tomasz_s_draft_misses_edits_most_tools_and_fails_open():
    draft = {"permissions": {"defaultMode": "auto", "deny": ["Read(./data/phi/**)"]},
             "hooks": {"PreToolUse": [{"matcher": "Read|Bash", "hooks": [
                 {"type": "command", "command": "python3", "args": ["/opt/verdanne/claude/phi_guard.py"]}]}]}}
    found = check_managed(draft)
    assert "managed_missing:deny:Edit(data/phi)" in found and "managed_missing:deny:Read(data/phi)" not in found
    assert {f"managed_missing:phi_hook:{tool}" for tool in ("Edit", "Write", "Grep", "Glob", "NotebookEdit")} <= set(found)
    assert "managed_missing:phi_hook:Read" not in found
    assert found[-1] == "managed_missing:phi_hook_on_failure_block"


def solution_settings() -> dict:
    return {"permissions": {"deny": ["Read(./data/phi/**)", "Edit(./data/phi/**)"]},
            "hooks": {"PreToolUse": [{"matcher": "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|PowerShell",
                                      "hooks": [{"type": "command", "command": "python3",
                                                 "args": ["/opt/verdanne/claude/phi_guard.py"], "onFailure": "block"}]}]}}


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
    (lambda s: s["permissions"].update(deny=["Read(./data/phi/**)"]), "managed_missing:deny:Edit(data/phi)"),
    (lambda s: s["permissions"].update(deny=["Read(./data/phi-old/**)", "Edit(./data/phi/**)"]),
     "managed_missing:deny:Read(data/phi)"),
    (lambda s: s["permissions"].update(deny=[], ask=["Read(./data/phi/**)", "Edit(./data/phi/**)"]),
     "managed_missing:deny:Read(data/phi)"),
])
def test_a_managed_file_that_does_not_hold_is_refused(change, expected):
    settings = solution_settings()
    assert check_managed(settings) == []
    change(settings)
    assert expected in check_managed(settings)


@pytest.mark.parametrize("matcher, missing", [
    ("Read, Edit, Write, MultiEdit, NotebookEdit, Grep, Glob, Bash, PowerShell", None), ("*", None), ("", None),
    (".*", None), ("Read|Edit.*|Write|Grep|Glob|Bash|PowerShell", None), ("^(Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|PowerShell)$", "Bash"),
    ("Read|Edit|Write|MultiEdit|Notebook|Grep|Glob|Bash|PowerShell", "NotebookEdit"),
    ("Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash|Powershell", "PowerShell"),
])
def test_hook_matchers_are_read_as_claude_code_reads_them(matcher, missing):
    settings = solution_settings()
    settings["hooks"]["PreToolUse"][0]["matcher"] = matcher
    found = [reason for reason in check_managed(settings) if reason.startswith("managed_missing:phi_hook:")]
    assert found == ([] if missing is None else [f"managed_missing:phi_hook:{missing}"])


@pytest.mark.parametrize("settings", [None, [], "managed", {"permissions": "deny"},
                                      {"permissions": {"deny": "Read(./data/phi/**)"}}])
def test_a_managed_file_nobody_can_read_fails(settings):
    assert check_managed(settings) != []


@pytest.mark.parametrize("path", PHI_SPELLINGS + ["\\\\?\\" + PROJECT + "/data/phi/x"])
def test_the_hook_blocks_a_read_of_phi_under_every_spelling(path):
    assert guard("Read", file_path=path) == phi_guard.GuardDecision(True, "phi_path_blocked", path)


@pytest.mark.parametrize("path", NOT_PHI[:-2] + ["../other-project/data/phi/x"])
def test_the_hook_lets_the_rest_through(path):
    assert not guard("Read", file_path=path).block


@pytest.mark.parametrize("tool, field", [("Edit", "file_path"), ("Write", "file_path"), ("MultiEdit", "file_path"),
                                         ("NotebookEdit", "notebook_path"), ("Grep", "path"), ("Glob", "path")])
def test_every_file_tool_is_guarded(tool, field):
    extra = {"pattern": "*.txt"} if tool == "Glob" else {"pattern": "SECRET"} if tool == "Grep" else {}
    assert guard(tool, **{field: "DATA/PHI/AE-0001.txt"}, **extra).reason == "phi_path_blocked"
    assert not guard(tool, **{field: "src/x.py"}, **extra).block


@pytest.mark.parametrize("tool, tool_input", [
    ("Glob", {"pattern": "data/p*i/*.txt"}), ("Glob", {"pattern": "DATA/*/AE-*"}), ("Glob", {"pattern": "data/**"}),
    ("Grep", {"pattern": "x", "glob": "data/phi/*"}), ("Grep", {"pattern": "x", "path": "data"}),
])
def test_a_glob_or_a_parent_that_reaches_phi_is_blocked(tool, tool_input):
    assert guard(tool, **tool_input).reason == "phi_path_blocked"


@pytest.mark.parametrize("tool_input", [{"pattern": "**/*.py"}, {"pattern": "src/**/*.py"},
                                        {"pattern": "*.md", "path": "docs"}])
def test_a_search_from_elsewhere_is_left_to_the_deny_rule(tool_input):
    assert not guard("Glob", **tool_input).block


def test_a_link_that_leads_into_phi_is_blocked(monkeypatch):
    real = os.path.realpath

    def resolving(path):
        text = str(path).replace("\\", "/")
        return real(text.replace("/notes/latest", "/data/phi/AE-0001.txt")) if text.endswith("/notes/latest") \
            else real(path)

    monkeypatch.setattr(os.path, "realpath", resolving)
    assert guard("Read", file_path="notes/latest").reason == "phi_path_blocked"
    assert not guard("Read", file_path="notes/older").block


@pytest.mark.parametrize("command", [
    "cat data/phi/AE-0001.txt", "head -n 3 ./DATA/PHI/AE-0001.txt", "cat 'data/phi/AE-0001.txt'",
    'cat d""ata/p""hi/x', "cat data/p\\hi/x", "cd data && cat phi/AE-0001.txt", "cat data/p*i/x",
    "cat data/*/AE-0001.txt", "tar czf out.tgz data/", "grep -r SECRET data", "cp data/phi/x /tmp/x",
    "python -c 'print(1)' --input=data/phi/x", "less ＤＡＴＡ/ＰＨＩ/x", f"cat {PROJECT}/data/phi/x",
])
def test_a_shell_command_that_names_phi_is_blocked(command):
    assert guard("Bash", command=command).reason == "phi_path_blocked"


def test_a_powershell_path_with_backslashes_is_blocked():
    assert guard("PowerShell", command="Get-Content data\\phi\\AE-0001.txt").reason == "phi_path_blocked"


@pytest.mark.parametrize("command", ["cat $'\\x64ata/phi/x'", "eval cat data/ph''i", "echo ZGF0YQ== | base64 -d",
                                     "cat 'unterminated", "printf '\\x64ata'", None, 42])
def test_a_shell_command_the_hook_cannot_read_is_blocked(command):
    assert guard("Bash", command=command).reason == "hook_input_unreadable"


@pytest.mark.parametrize("command", ["uv run pytest", "git status", "cat notes.txt", "ls src", "echo graphite"])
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


# --- Live check (optional, about $0.0005): uv run pytest -m live labs/lab-07-rollout-lifecycle/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY") or not shutil.which("claude"),
                    reason="needs ANTHROPIC_API_KEY and Claude Code")
def test_live_a_bare_headless_review_returns_checked_json(tmp_path):
    import subprocess

    (tmp_path / "CHANGES.md").write_text("Fix a typo in the intake prompt: 'recieved' becomes 'received'.\n")
    command = ci_command("Review CHANGES.md. Verdict fail only if it contains patient data or a secret.",
                         REVIEW_SCHEMA, trusted_checkout=False)
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=300)
    result = parse_ci_output(done.stdout)
    assert result.ok, (result.reasons, done.stdout[-500:], done.stderr[-500:])
    assert result.data["verdict"] == "pass" and result.cost_usd < Config().ci_max_budget_usd
