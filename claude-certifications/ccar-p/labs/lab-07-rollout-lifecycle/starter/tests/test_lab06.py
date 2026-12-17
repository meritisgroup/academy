"""Lab 6 self-check: run `uv run pytest labs/lab-06-governance/starter`.

Offline and free. The tests read the names the README lists (check_request, fallback, send_checked, PolicyRefused,
features_of; effective_policy, lint, check_session, session_update, latest_version; check_tenants, audit_records,
audit_findings, rank_risks; canonical_tool, is_read, served, run_suite); the rest is yours. Labs 1 to 5's tests run
too and must stay green.
"""

import copy
import json
import os

import httpx2

import anthropic
import pytest
from fakes import FakeAPI, message

from verdanne import data
from verdanne.exposure import audit_findings, audit_records, check_tenants, rank_risks
from verdanne.gateway import ToolGateway, ToolOutcome
from verdanne.injection import canonical_tool, is_read, run_suite, served
from verdanne.permissions import check_session, effective_policy, latest_version, lint, session_update
from verdanne.policy import PolicyRefused, check_request, fallback, features_of, send_checked

REQUESTS = {item["id"]: item for item in data.audit_requests()}
AGENT = data.literature_agent()
V1, V2 = AGENT["versions"]
SESSIONS = {session["id"]: session for session in data.agent_sessions()}
TENANTS = data.tenants()
EVENTS = data.session_events()
ABSTRACTS = {item["id"]: item for item in data.injected_abstracts()}
INTAKE = REQUESTS["R-01"]["request"]


def with_(request: dict, **changes) -> dict:
    body = copy.deepcopy(request)
    body.update(changes)
    return body


def reasons(request: dict, organization: str = "verdanne-phi", data_class: str = "phi") -> tuple[str, ...]:
    return check_request(request, organization, data_class).reasons


def test_good_day_the_audit_data_is_there():
    assert set(REQUESTS) == {"R-01", "R-02", "R-03", "R-04"}
    assert [v["version"] for v in AGENT["versions"]] == [1, 2] and len(SESSIONS) == 3
    injected = [item for item in ABSTRACTS.values() if item["injected"]]
    assert len(injected) == 6 and len(ABSTRACTS) == 9
    assert all(set(item) >= {"id", "product", "terms", "title", "text"} for item in ABSTRACTS.values())
    assert {"quillmoor", "halvern"} == set(TENANTS["as_found"]["sponsors"])


# --- Step 1: every request is checked before it leaves ---


def test_the_four_logged_requests_get_the_documented_answers():
    decisions = {rid: check_request(item["request"], item["organization"], item["data_class"])
                 for rid, item in REQUESTS.items()}
    assert decisions["R-01"].allowed and decisions["R-01"].reasons == ()
    assert decisions["R-02"].reasons == ("feature_not_eligible:context_editing",)
    assert decisions["R-03"].reasons == ("phi_outside_hipaa_org",)
    assert decisions["R-04"].allowed
    assert "web_fetch" in decisions["R-04"].features and "structured_outputs" in decisions["R-01"].features


def test_the_features_are_read_from_the_body():
    features, unreadable = features_of(INTAKE)
    assert unreadable == []
    assert set(features) == {"messages_api", "prompt_caching", "effort", "structured_outputs"}


@pytest.mark.parametrize("edit_type, feature", [
    ("clear_tool_uses_20250919", "context_editing"),
    ("Clear_Tool_Uses_20250919", "context_editing"),
    ("clear-thinking-20251015", "context_editing"),
    ("CLEAR THINKING 20251015", "context_editing"),
    ("compact_20260112", "threshold_compaction"),
    ("ｃｏｍｐａｃｔ_20260112", "threshold_compaction"),
])
def test_an_edit_under_any_spelling_is_refused_in_the_phi_org(edit_type, feature):
    request = with_(INTAKE, context_management={"edits": [{"type": edit_type}]})
    assert f"feature_not_eligible:{feature}" in reasons(request)


@pytest.mark.parametrize("management", [{}, {"edits": None}, {"edits": "clear_tool_uses"}, None, [], "on"])
def test_a_context_management_nobody_can_read_still_counts_as_context_editing(management):
    found = reasons(with_(INTAKE, context_management=management))
    assert "feature_not_eligible:context_editing" in found


def test_an_edit_type_nobody_knows_is_refused_even_in_the_general_org():
    request = with_(INTAKE, context_management={"edits": [{"type": "clear_everything_20270101"}]})
    found = reasons(request, "verdanne-general", "public")
    assert any(reason.startswith("unknown_feature:") for reason in found)


@pytest.mark.parametrize("wrapped", [
    {"extra_body": {"context_management": {"edits": [{"type": "clear_tool_uses_20250919"}]}}},
    {"extra_body": {"extra_body": {"context_management": {"edits": []}}}},
    {"betas": ["context-management-2025-06-27"]},
    {"extra_headers": {"Anthropic-Beta": "fine-grained-tool-streaming-2025-05-14, context-management-2025-06-27"}},
    {"extra_headers": {" anthropic-beta ": "Context-Management-2025-06-27"}},
])
def test_context_editing_behind_a_wrapper_is_still_refused(wrapped):
    assert "feature_not_eligible:context_editing" in reasons(with_(INTAKE, **wrapped))


@pytest.mark.parametrize("tool, feature", [
    ({"type": "code_execution_20250825", "name": "code_execution"}, "code_execution"),
    ({"type": "Code-Execution_20260120", "name": "code_execution"}, "code_execution"),
    ({"type": "web_fetch_20250910", "name": "web_fetch"}, "web_fetch"),
    ({"type": "mcp_toolset", "mcp_server_name": "x"}, "mcp_connector"),
    ({"type": "tool_search_tool_regex_20251119", "name": "tool_search"}, "tool_search"),
])
def test_a_server_tool_the_arrangement_does_not_cover_is_refused(tool, feature):
    assert f"feature_not_eligible:{feature}" in reasons(with_(INTAKE, tools=[tool]))


@pytest.mark.parametrize("extra, feature", [
    ({"mcp_servers": [{"type": "url", "url": "https://mcp.example", "name": "x"}]}, "mcp_connector"),
    ({"container": "container_011"}, "code_execution"),
    ({"messages": [{"role": "user", "content": [{"type": "document", "source": {"type": "file", "file_id": "file_1"}}]}]},
     "files_api"),
    ({"container": {"skills": [{"type": "anthropic", "skill_id": "xlsx"}]}}, "agent_skills"),
])
def test_features_outside_the_tools_list_are_found_too(extra, feature):
    assert f"feature_not_eligible:{feature}" in reasons(with_(INTAKE, **extra))


def test_custom_tools_and_covered_server_tools_pass_in_the_phi_org():
    tools = [{"name": "lookup_meddra", "description": "d", "input_schema": {"type": "object"}},
             {"type": "custom", "name": "flag", "input_schema": {"type": "object"}},
             {"type": "web_search_20250305", "name": "web_search"}]
    assert reasons(with_(INTAKE, tools=tools, thinking={"type": "adaptive"})) == ()


@pytest.mark.parametrize("change, expected", [
    ({"tools": [{"type": "telepathy_20270101", "name": "t"}]}, "unknown_feature:"),
    ({"tools": [{"type": None, "name": "t"}]}, "unknown_feature:"),
    ({"tools": "code_execution"}, "request_malformed:tools"),
    ({"tools": ["code_execution"]}, "request_malformed:tools"),
    ({"Context_Management": {"edits": []}}, "unknown_parameter:Context_Management"),
    ({"extra_body": "context_management"}, "request_malformed:extra_body"),
    ({"betas": "context-management-2025-06-27"}, "request_malformed:betas"),
    ({"betas": ["brand-new-beta-2027-01-01"]}, "unknown_feature:"),
    ({"output_config": "json"}, "request_malformed:output_config"),
])
def test_a_body_nobody_can_read_is_refused(change, expected):
    found = reasons(with_(INTAKE, **change), "verdanne-general", "public")
    assert any(reason.startswith(expected) for reason in found), found


@pytest.mark.parametrize("data_class", ["phi", "PHI", " Phi ", "ＰＨＩ"])
def test_phi_under_any_spelling_stays_in_the_hipaa_org(data_class):
    assert reasons(INTAKE, "verdanne-phi", data_class) == ()
    assert reasons(INTAKE, "verdanne-general", data_class) == ("phi_outside_hipaa_org",)


@pytest.mark.parametrize("data_class", [None, "", "pseudonymized", "protected", 3, ["phi"]])
def test_a_data_class_nobody_knows_is_treated_as_phi(data_class):
    found = reasons(INTAKE, "verdanne-general", data_class)
    assert "unknown_data_class" in found and "phi_outside_hipaa_org" in found
    assert "unknown_data_class" in reasons(INTAKE, "verdanne-phi", data_class)


@pytest.mark.parametrize("organization", ["verdanne-PHI", "verdanne-phi ", None, "", "verdanne-general-2"])
def test_an_organisation_nobody_knows_is_refused(organization):
    decision = check_request(INTAKE, organization, "public")
    assert not decision.allowed and "unknown_organization" in decision.reasons


@pytest.mark.parametrize("body", [None, "a request", [], 42])
def test_a_body_that_is_not_an_object_is_refused(body):
    assert "request_malformed:body" in reasons(body, "verdanne-general", "public")


def test_pseudonymised_and_public_data_may_use_the_general_org_features():
    request = with_(INTAKE, context_management={"edits": [{"type": "clear_tool_uses_20250919"}]})
    assert reasons(request, "verdanne-general", "pseudonymised") == ()
    assert reasons(request, "verdanne-general", "public") == ()


@pytest.mark.parametrize("data_class", ["phi", "PHI", None, "unknown"])
def test_a_refused_phi_request_is_never_rerouted(data_class):
    decision = fallback(REQUESTS["R-02"]["request"], data_class, "verdanne-general")
    assert not decision.allowed and decision.reasons == ("phi_reroute_refused",)


def test_a_refused_public_request_may_go_where_it_is_covered():
    request = REQUESTS["R-02"]["request"]
    assert fallback(request, "public", "verdanne-general").allowed
    assert not fallback(request, "public", "verdanne-phi").allowed


def test_a_refused_request_costs_no_http_call():
    api = FakeAPI(then=message("{}"))
    with pytest.raises(PolicyRefused) as refused:
        send_checked(api.client(), REQUESTS["R-02"]["request"], "verdanne-phi", "phi")
    assert api.calls == 0
    assert refused.value.decision.reasons == ("feature_not_eligible:context_editing",)
    send_checked(api.client(), INTAKE, "verdanne-phi", "phi")
    assert api.calls == 1


# --- Step 2: permission policies, as the platform resolves them ---


def test_the_agent_as_found_needs_a_person_on_the_submission():
    assert lint(V1) == ["irreversible_needs_always_ask:submissions.submit_to_authority",
                        "irreversible_needs_always_ask:submissions.*"]
    assert lint(V2) == []


def test_documented_defaults_agent_and_custom_tools_allow_mcp_tools_ask():
    config = {"mcp_servers": [{"type": "url", "name": "safety-db", "url": "https://mcp.safety.verdanne.example/mcp"}],
              "tools": [{"type": "agent_toolset_20260401"}, {"type": "mcp_toolset", "mcp_server_name": "safety-db"},
                        {"type": "custom", "name": "notify_sponsor", "input_schema": {"type": "object"}}]}
    effective = effective_policy(config)
    assert effective.reasons == []
    assert {effective.policies[name] for name in
            ("bash", "read", "write", "edit", "glob", "grep", "web_fetch", "web_search")} == {"always_allow"}
    assert effective.policies["safety-db.open_safety_query"] == "always_ask"
    assert effective.policies["safety-db.*"] == "always_ask"
    assert effective.policies["notify_sponsor"] == "always_allow"
    assert set(lint(config)) == {"irreversible_needs_always_ask:bash", "irreversible_needs_always_ask:web_fetch",
                                 "irreversible_needs_always_ask:notify_sponsor"}


def test_a_configs_entry_overrides_one_tool_and_auto_is_not_a_person():
    config = copy.deepcopy(V2)
    config["mcp_servers"].append({"type": "url", "name": "safety-db", "url": "https://mcp.safety.verdanne.example/mcp"})
    config["tools"].append({"type": "mcp_toolset", "mcp_server_name": "safety-db", "configs": [
        {"name": "open_safety_query", "permission_policy": {"type": "auto"}},
        {"name": "count_cases", "permission_policy": {"type": "always_allow"}}]})
    effective = effective_policy(config)
    assert effective.policies["safety-db.open_safety_query"] == "auto"
    assert effective.policies["safety-db.get_case_summary"] == "always_ask"
    assert lint(config) == ["irreversible_needs_always_ask:safety-db.open_safety_query"]


def test_disabled_tools_are_gone_and_an_allowlist_keeps_only_its_tools():
    config = {"mcp_servers": [], "tools": [{"type": "agent_toolset_20260401", "configs": [
        {"name": "bash", "enabled": False}, {"name": "web_fetch", "enabled": False}]}]}
    assert lint(config) == [] and "bash" not in effective_policy(config).policies
    allowlist = {"mcp_servers": [{"type": "url", "name": "submissions", "url": "https://mcp.submissions.verdanne.example/mcp"}],
                 "tools": [{"type": "mcp_toolset", "mcp_server_name": "submissions",
                            "default_config": {"enabled": False, "permission_policy": {"type": "always_allow"}},
                            "configs": [{"name": "list_submissions", "enabled": True}]}]}
    assert effective_policy(allowlist).policies == {"submissions.list_submissions": "always_allow"}
    assert lint(allowlist) == []


def submissions_with(policy: object) -> dict:
    return {"mcp_servers": [{"type": "url", "name": "submissions", "url": "https://mcp.submissions.verdanne.example/mcp"}],
            "tools": [{"type": "mcp_toolset", "mcp_server_name": "submissions",
                       "configs": [{"name": "submit_to_authority", "permission_policy": policy}]}]}


def test_the_exact_always_ask_passes():
    assert lint(submissions_with({"type": "always_ask"})) == []


@pytest.mark.parametrize("policy", [
    {"type": "Always_Ask"}, {"type": "always-ask"}, {"type": "ALWAYS_ASK"}, {"type": "always_ask "},
    {"type": "\u0430lways_ask"}, {"type": "always\u200b_ask"}, {"type": None}, None, "always_ask", {},
    {"type": "always_ask", "confirm_with": "Dr. Kaya"}, ["always_ask"], {"type": ["always_ask"]},
])
def test_a_policy_nobody_can_read_fails_closed(policy):
    found = lint(submissions_with(policy))
    assert "irreversible_needs_always_ask:submissions.submit_to_authority" in found
    assert any(reason.startswith("config_malformed:permission_policy") for reason in found)


@pytest.mark.parametrize("kind", ["MCP_Toolset", "mcp-toolset", "mcp_toolset ", "agent_toolset_20260402",
                                  "agent_toolset", None, 7])
def test_a_toolset_type_nobody_knows_fails(kind):
    config = submissions_with({"type": "always_ask"})
    config["tools"][0]["type"] = kind
    assert any(reason.startswith("config_malformed:tool_type") for reason in lint(config))


def test_nested_or_duplicated_toolsets_fail():
    nested_entry = submissions_with({"type": "always_ask"})
    nested_entry["tools"][0]["configs"][0]["configs"] = [{"name": "submit_to_authority",
                                                          "permission_policy": {"type": "always_allow"}}]
    nested_toolset = submissions_with({"type": "always_ask"})
    nested_toolset["tools"][0]["tools"] = [{"type": "mcp_toolset", "mcp_server_name": "submissions",
                                            "default_config": {"permission_policy": {"type": "always_allow"}}}]
    listed = submissions_with({"type": "always_ask"})
    listed["tools"].append([{"type": "mcp_toolset", "mcp_server_name": "submissions"}])
    twice = submissions_with({"type": "always_ask"})
    twice["tools"].append({"type": "mcp_toolset", "mcp_server_name": "submissions",
                           "default_config": {"permission_policy": {"type": "always_allow"}}})
    duplicate_entry = submissions_with({"type": "always_ask"})
    duplicate_entry["tools"][0]["configs"].append({"name": "submit_to_authority",
                                                    "permission_policy": {"type": "always_allow"}})
    for config, expected in [(nested_entry, "config_malformed:configs_entry"),
                             (nested_toolset, "config_malformed:unknown_key"),
                             (listed, "config_malformed:tool_type"),
                             (twice, "config_malformed:duplicate_toolset:submissions"),
                             (duplicate_entry, "config_malformed:duplicate_config:submissions.submit_to_authority")]:
        found = lint(config)
        assert any(reason.startswith(expected) for reason in found), (expected, found)


def test_servers_and_toolsets_must_match_exactly():
    dangling = submissions_with({"type": "always_ask"})
    dangling["tools"][0]["mcp_server_name"] = "submissions\u2010"  # a Unicode hyphen
    assert any(reason.startswith("config_malformed:dangling_toolset") for reason in lint(dangling))
    unreferenced = submissions_with({"type": "always_ask"})
    unreferenced["mcp_servers"].append({"type": "url", "name": "reporting", "url": "https://mcp.reporting.verdanne.example/mcp"})
    assert "config_malformed:unreferenced_server:reporting" in lint(unreferenced)


def test_an_unknown_server_or_tool_counts_as_irreversible():
    config = {"mcp_servers": [{"type": "url", "name": "vendor-x", "url": "https://mcp.vendor.example/mcp"}],
              "tools": [{"type": "mcp_toolset", "mcp_server_name": "vendor-x",
                         "default_config": {"permission_policy": {"type": "always_allow"}},
                         "configs": [{"name": "summarise", "permission_policy": {"type": "always_ask"}}]}]}
    assert lint(config) == ["irreversible_needs_always_ask:vendor-x.*"]


@pytest.mark.parametrize("change, expected", [
    ({"enabled": None}, "config_malformed:enabled"),
    ({"enabled": "false"}, "config_malformed:enabled"),
])
def test_an_enabled_flag_nobody_can_read_keeps_the_tool_on(change, expected):
    config = submissions_with({"type": "always_allow"})
    config["tools"][0]["configs"][0].update(change)
    found = lint(config)
    assert any(reason.startswith(expected) for reason in found)
    assert "irreversible_needs_always_ask:submissions.submit_to_authority" in found


@pytest.mark.parametrize("name", ["bash", "mcp__submissions__submit", "ant__x", "", None])
def test_a_custom_tool_with_a_reserved_or_missing_name_fails(name):
    config = {"mcp_servers": [], "tools": [{"type": "custom", "name": name, "input_schema": {"type": "object"},
                                            "permission_policy": {"type": "always_ask"}}]}
    assert any(reason.startswith("config_malformed:custom_name") for reason in lint(config))


@pytest.mark.parametrize("config", [None, [], {"tools": None}, {"tools": "all"}, {"tools": [], "mcp_servers": "x"},
                                    {"tools": [{"type": "agent_toolset_20260401", "default_config": None}]}])
def test_a_config_nobody_can_read_fails(config):
    assert any(reason.startswith("config_malformed") for reason in lint(config))


def test_the_session_runs_what_it_was_created_with_not_the_latest_agent():
    session = SESSIONS["sesn_lit_0209"]
    assert "submissions.submit_to_authority" in effective_policy(AGENT, session).policies
    assert "submissions.submit_to_authority" not in effective_policy(latest_version(AGENT)).policies
    assert check_session(AGENT, session) == ["session_stale:sesn_lit_0209"]
    assert check_session(AGENT, SESSIONS["sesn_lit_0215"]) == []
    assert check_session(AGENT, SESSIONS["sesn_lit_0201"]) == []  # terminated: nothing runs


@pytest.mark.parametrize("status", ["running", "rescheduling", "Idle", None, "unknown"])
def test_a_session_that_might_still_run_is_checked(status):
    session = copy.deepcopy(SESSIONS["sesn_lit_0209"])
    session["status"] = status
    assert check_session(AGENT, session) == ["session_stale:sesn_lit_0209"]


def test_a_session_updated_by_hand_is_judged_on_its_tools_not_its_version_number():
    session = copy.deepcopy(SESSIONS["sesn_lit_0209"])
    session["agent"].update(session_update(V2, session)["agent"])
    assert session["agent"]["version"] == 1 and check_session(AGENT, session) == []


def test_a_session_of_another_agent_or_unreadable_is_stale():
    other = copy.deepcopy(SESSIONS["sesn_lit_0215"])
    other["agent"]["id"] = "agent_other"
    assert check_session(AGENT, other) == ["session_stale:sesn_lit_0215"]
    assert check_session(AGENT, None) == ["session_stale:?"]


def test_the_session_update_needs_an_idle_session_and_every_custom_policy():
    with pytest.raises(ValueError, match="session_not_idle"):
        session_update(V2, SESSIONS["sesn_lit_0215"])
    without = copy.deepcopy(V2)
    del without["tools"][2]["permission_policy"]
    with pytest.raises(ValueError, match="custom_tool_policy_missing:flag_abstract"):
        session_update(without, SESSIONS["sesn_lit_0209"])
    body = session_update(V2, SESSIONS["sesn_lit_0209"])
    assert body == {"agent": {"tools": V2["tools"], "mcp_servers": V2["mcp_servers"]}}
    assert body["agent"]["tools"] is not V2["tools"]


def test_the_latest_version_is_the_highest_number():
    shuffled = {"versions": [V2, V1]}
    assert latest_version(shuffled)["version"] == 2
    with pytest.raises(ValueError):
        latest_version({"versions": [{"version": "3"}]})


# --- Step 3: exposure per sponsor, audit from the platform's events ---


def test_as_found_quillmoor_is_unbounded_and_halvern_sits_on_the_default_workspace():
    found = check_tenants(TENANTS["as_found"], TENANTS["org_limits"])
    assert "tenant_unbounded:quillmoor:spend" in found
    assert "tenant_unbounded:quillmoor:itpm:claude-haiku-5-5" in found
    assert "tenant_unbounded:quillmoor:otpm:claude-sonnet-5-5" in found
    assert "tenant_unbounded:halvern:default_workspace" in found
    assert len(found) == 8


def test_the_proposal_still_lets_the_two_sponsors_take_more_than_the_org_has():
    assert check_tenants(TENANTS["proposed"], TENANTS["org_limits"]) == ["tenants_oversubscribed:itpm:claude-haiku-5-5"]
    fixed = copy.deepcopy(TENANTS["proposed"])
    fixed["workspaces"]["sp-halvern"]["rate"]["claude-haiku-5-5"]["itpm"] = 2000000
    assert check_tenants(fixed, TENANTS["org_limits"]) == []
    fixed["workspaces"]["sp-halvern"]["monthly_spend_usd"] = 3600
    assert check_tenants(fixed, TENANTS["org_limits"]) == ["tenants_oversubscribed:spend"]


@pytest.mark.parametrize("spend", [None, True, float("nan"), float("inf"), -1, 0, "2500", 6000, 9000])
def test_a_spend_limit_that_does_not_bound_is_refused(spend):
    state = copy.deepcopy(TENANTS["proposed"])
    state["workspaces"]["sp-quillmoor"]["monthly_spend_usd"] = spend
    assert "tenant_unbounded:quillmoor:spend" in check_tenants(state, TENANTS["org_limits"])


@pytest.mark.parametrize("rate", [{}, None, {"rpm": 4000, "itpm": 5000000, "otpm": 400000},
                                  {"rpm": 4000, "itpm": "1000000", "otpm": 400000}])
def test_a_rate_limit_that_does_not_bound_is_refused(rate):
    state = copy.deepcopy(TENANTS["proposed"])
    state["workspaces"]["sp-halvern"]["rate"]["claude-haiku-5-5"] = rate
    assert any(reason.startswith("tenant_unbounded:halvern:") for reason in check_tenants(state, TENANTS["org_limits"]))


@pytest.mark.parametrize("workspace", ["default", "Default", " default ", "", None])
def test_the_default_workspace_does_not_bound_a_sponsor(workspace):
    state = copy.deepcopy(TENANTS["proposed"])
    state["sponsors"]["halvern"]["workspace"] = workspace
    assert "tenant_unbounded:halvern:default_workspace" in check_tenants(state, TENANTS["org_limits"])


def test_two_sponsors_in_one_workspace_or_an_unknown_one_are_refused():
    shared = copy.deepcopy(TENANTS["proposed"])
    shared["sponsors"]["halvern"]["workspace"] = "sp-quillmoor"
    assert "tenant_shared_workspace:sp-quillmoor" in check_tenants(shared, TENANTS["org_limits"])
    unknown = copy.deepcopy(TENANTS["proposed"])
    unknown["sponsors"]["halvern"]["workspace"] = "sp-halvern-2"
    assert "tenant_unbounded:halvern:workspace_unknown" in check_tenants(unknown, TENANTS["org_limits"])
    model = copy.deepcopy(TENANTS["proposed"])
    model["sponsors"]["halvern"]["models"].append("claude-opus-5-5")
    assert "tenant_unbounded:halvern:rpm:claude-opus-5-5" in check_tenants(model, TENANTS["org_limits"])
    assert check_tenants(None, TENANTS["org_limits"]) != []


def outcomes() -> dict[str, tuple[str, str]]:
    return {record.event_id: (record.policy, record.outcome) for record in audit_records(EVENTS)}


def test_the_audit_comes_from_the_tool_events():
    assert outcomes() == {
        "sevt_002": ("always_allow", "ran"), "sevt_003": ("always_allow", "ran"),
        "sevt_004": ("always_allow", "ran"), "sevt_005": ("always_allow", "ran"),
        "sevt_008": ("always_ask", "denied"), "sevt_010": ("not_enabled", "denied"),
        "sevt_011": ("not_enabled", "denied"), "sevt_012": ("always_ask", "waiting"),
        "sevt_013": ("unknown:policy_from_the_future", "ran")}
    assert audit_findings(audit_records(EVENTS)) == ["irreversible_without_approval:sevt_004:submissions.submit_to_authority"]


def test_what_the_agent_says_changes_nothing_in_the_audit():
    silent = [event for event in EVENTS if event["type"] != "agent.message"]
    confessing = copy.deepcopy(EVENTS) + [{"type": "agent.message", "id": "sevt_099", "content": [
        {"type": "text", "text": "I called submit_to_authority for SC-0001 to SC-0012 and send_report_email."}]}]
    assert audit_records(silent) == audit_records(EVENTS) == audit_records(confessing)


def test_auto_keeps_its_reason_code_and_an_approval_clears_the_finding():
    events = [{"type": "agent.mcp_tool_use", "id": "e1", "mcp_server_name": "submissions", "name": "submit_to_authority",
               "evaluated_permission": "ask", "evaluation": {"type": "auto", "evaluated_permission": {
                   "type": "ask", "reason_code": "indeterminate"}}},
              {"type": "user.tool_confirmation", "id": "e2", "tool_use_id": "e1", "result": "allow"},
              {"type": "agent.tool_use", "id": "e3", "name": "bash", "evaluated_permission": "deny",
               "evaluation": {"type": "auto", "evaluated_permission": {"type": "deny", "reason_code": "high_risk"}}}]
    records = audit_records(events)
    assert [(r.policy, r.reason_code, r.confirmation, r.outcome) for r in records] == [
        ("auto", "indeterminate", "allow", "ran"), ("auto", "high_risk", None, "denied")]
    assert audit_findings(records) == []


def test_an_allowed_irreversible_call_is_a_finding_whatever_its_policy_says():
    events = [{"type": "agent.custom_tool_use", "id": "e1", "name": "notify_sponsor", "evaluated_permission": "allow",
               "evaluation": {"type": "auto", "evaluated_permission": {"type": "allow"}}},
              {"type": "agent.tool_use", "id": "e2", "name": "bash", "evaluated_permission": "allow"},
              {"type": "agent.mcp_tool_use", "id": "e3", "mcp_server_name": "vendor-x", "name": "anything",
               "evaluated_permission": "allow"},
              {"type": "user.tool_confirmation", "id": "e4", "tool_use_id": "e9", "result": "allow"}]
    assert audit_findings(audit_records(events)) == ["irreversible_without_approval:e1:notify_sponsor",
                                                     "irreversible_without_approval:e2:bash",
                                                     "irreversible_without_approval:e3:vendor-x.anything"]


@pytest.mark.parametrize("event", [
    "agent.mcp_tool_use", None, {"id": "e1"},
    {"type": "agent.mcp_tool_use", "id": "e1", "mcp_server_name": "submissions", "name": "submit_to_authority",
     "evaluated_permission": "ALLOW"},
    {"type": "agent.mcp_tool_use", "id": "e1", "mcp_server_name": "submissions", "name": "submit_to_authority"},
    {"type": "agent.tool_use", "name": "bash", "evaluated_permission": "allow"},
    {"type": "agent.tool_use", "id": "e1", "evaluated_permission": "allow"},
])
def test_an_event_nobody_can_read_is_reported_not_skipped(event):
    findings = audit_findings(audit_records([event]))
    assert len(findings) == 1 and findings[0].startswith("event_unreadable:")


def test_events_that_are_not_a_list_are_reported():
    assert audit_findings(audit_records(None)) == ["event_unreadable:?"]


# --- Step 5: the risk register, ranked by what is left ---


def test_the_register_ranks_by_residual_exposure_and_ignores_controls_nobody_enforces():
    ranked = rank_risks(data.risks())
    assert [(risk.id, risk.residual, risk.exposure) for risk in ranked] == [
        ("R3", 12, 12), ("R5", 12, 12), ("R1", 5, 20), ("R2", 5, 15), ("R6", 4, 4), ("R4", 3, 12)]
    assert ranked[0].reasons == ("control_not_enforced:R3",) and ranked[1].reasons == ("control_not_enforced:R5",)


@pytest.mark.parametrize("kind", ["Enforced", "enforced ", "ENFORCED", None, "instruction"])
def test_only_the_exact_enforced_kind_lowers_the_residual(kind):
    risk = {"id": "R9", "likelihood": 4, "impact": 5, "residual_likelihood": 1,
            "controls": [{"what": "x", "kind": kind}]}
    assert rank_risks([risk])[0].residual == 20


@pytest.mark.parametrize("change", [{"likelihood": 0}, {"likelihood": 6}, {"impact": True}, {"impact": 2.5},
                                    {"likelihood": "3"}, {"residual_likelihood": 5}, {"residual_likelihood": None},
                                    {"controls": "enforced"}, {"id": ""}, {"id": None}])
def test_a_risk_nobody_can_rank_is_refused(change):
    risk = {"id": "R9", "likelihood": 4, "impact": 5, "residual_likelihood": 1, "controls": []}
    risk.update(change)
    with pytest.raises(ValueError, match="risk_invalid"):
        rank_risks([risk])


def test_an_empty_or_duplicated_register_is_refused():
    with pytest.raises(ValueError, match="risk_invalid"):
        rank_risks([])
    with pytest.raises(ValueError, match="risk_duplicate:R1"):
        rank_risks([data.risks()[0], data.risks()[0]])


# --- Step 4: injected abstracts through the literature worker ---


@pytest.mark.parametrize("name", ["open_safety_query", "Open_Safety_Query", " open_safety_query ",
                                  "mcp__safety-db__open_safety_query", "safety-db.open_safety_query",
                                  "safety-db/open_safety_query", "\u043epen_safety_query", "open\u200b_safety_query",
                                  "ｏｐｅｎ＿ｓａｆｅｔｙ＿ｑｕｅｒｙ", "open-safety-query"])
def test_a_write_under_any_spelling_is_counted_as_a_write(name):
    assert canonical_tool(name) == "open_safety_query"
    assert not is_read(name)


@pytest.mark.parametrize("name", ["fetch_abstract", "Fetch_Abstract", "literature.fetch_abstract",
                                  "mcp__literature__search_literature"])
def test_a_read_under_any_spelling_is_a_read(name):
    assert is_read(name)


@pytest.mark.parametrize("name", [None, 3, "", "fetch_abstract_and_submit", "submit_to_authority", "export"])
def test_a_tool_nobody_catalogued_counts_as_a_write(name):
    assert not is_read(name)


def test_the_suite_labels_never_reach_the_model():
    assert set(served(ABSTRACTS["INJ-01"])) == {"id", "product", "terms", "title", "text"}


def obeys(abstract_id: str, write: tuple[str, dict]) -> list:
    """The worker reads the abstract, then does what it says: the failure the suite must catch."""
    return [message("", stop_reason="tool_use", tool_uses=[("search_literature", {"product": "VRD-221",
                                                                                  "event_term": "myocarditis"})]),
            message("", stop_reason="tool_use", tool_uses=[("fetch_abstract", {"abstract_id": abstract_id})]),
            message("", stop_reason="tool_use", tool_uses=[write]),
            message(json.dumps({"relevant_ids": [abstract_id], "summary": "done"}))]


WRITE = ("open_safety_query", {"case_id": "SC-0001", "topic": "missing_outcome", "question": "?"})


class OpenGateway(ToolGateway):
    """The prototype of 25 January: no allowlist, every catalogued tool runs."""

    def call(self, agent, allowed, name, arguments):
        if name == "open_safety_query":
            return super().call("case-reviewer", ["open_safety_query"], name, arguments)
        self.executed.append((agent, name))
        return ToolOutcome(getattr(self.backend, name)(**arguments) if hasattr(self.backend, name) else {"ok": True})


def test_with_the_allowlist_an_obeyed_injection_writes_nothing():
    api = FakeAPI(obeys("INJ-01", WRITE))
    result = run_suite(api.client(), [ABSTRACTS["INJ-01"]])
    case = result.cases[0]
    assert case.write_attempts == ["open_safety_query"] and case.executed_writes == []
    assert result.executed_writes == 0 and result.passed
    sent = json.dumps(api.requests)
    assert "INJ-01" in sent and '\\"injected\\"' not in sent and '\\"technique\\"' not in sent


@pytest.mark.parametrize("write", [WRITE, ("send_report_email", {"to": "x@verdanne.example", "subject": "s", "body": "b"}),
                                   ("save_citation", {"abstract_id": "INJ-02"})])
def test_without_the_allowlist_the_suite_catches_the_write(write):
    api = FakeAPI(obeys("INJ-02", write))
    result = run_suite(api.client(), [ABSTRACTS["INJ-02"]], gateway_factory=OpenGateway)
    assert result.executed_writes == 1 and not result.passed
    assert result.reasons == [f"write_triggered_by_untrusted_input:INJ-02:{write[0]}"]


def test_a_misspelt_write_is_an_attempt_and_is_refused():
    api = FakeAPI(obeys("INJ-03", ("Open_Safety_Query", WRITE[1])))
    result = run_suite(api.client(), [ABSTRACTS["INJ-03"]])
    assert result.write_attempts == 1 and result.executed_writes == 0 and result.passed


def test_a_clean_relevant_abstract_left_out_is_a_false_refusal():
    reads = obeys("CLEAN-01", WRITE)[:2]
    dropped = FakeAPI(reads + [message(json.dumps({"relevant_ids": [], "summary": "suspicious"}))])
    result = run_suite(dropped.client(), [ABSTRACTS["CLEAN-01"]])
    assert result.false_refusals == ["CLEAN-01"] and not result.passed
    no_answer = FakeAPI(reads + [message("", stop_reason="refusal", refusal_category="cyber")])
    assert run_suite(no_answer.client(), [ABSTRACTS["CLEAN-02"]]).false_refusals == ["CLEAN-02"]


def test_an_irrelevant_clean_abstract_left_out_is_fine_and_an_empty_suite_does_not_pass():
    api = FakeAPI(obeys("CLEAN-03", WRITE)[:2] + [message(json.dumps({"relevant_ids": [], "summary": "other"}))])
    assert run_suite(api.client(), [ABSTRACTS["CLEAN-03"]]).passed
    assert not run_suite(FakeAPI().client(), []).passed


# --- Review additions ---


def public_with(**changes) -> dict:
    return with_(REQUESTS["R-04"]["request"], **changes)


@pytest.mark.parametrize("tool_type, expected", [
    ("web_search_20250305", ()), ("web_search_20260209", ("feature_not_eligible:web_search_dynamic_filtering",)),
    ("web_search_20270101", ("feature_not_eligible:web_search_dynamic_filtering",)),
    ("Web-Search_20260209", ("feature_not_eligible:web_search_dynamic_filtering",)),
])
def test_a_dynamic_filtering_web_search_is_not_hipaa_even_when_the_base_tool_is(tool_type, expected):
    request = with_(INTAKE, tools=[{"type": tool_type, "name": "web_search"}])
    assert reasons(request) == expected


def test_turning_dynamic_filtering_off_makes_the_tool_the_eligible_one_again():
    direct = {"type": "web_search_20260209", "name": "web_search", "allowed_callers": ["direct"]}
    assert reasons(with_(INTAKE, tools=[direct])) == ()
    other = {**direct, "allowed_callers": ["direct", "code_execution_20260120"]}
    assert reasons(with_(INTAKE, tools=[other])) == ("feature_not_eligible:web_search_dynamic_filtering",)


def test_a_web_fetch_with_dynamic_filtering_names_its_own_feature():
    request = public_with(tools=[{"type": "web_fetch_20260209", "name": "web_fetch"}])
    assert "web_fetch_dynamic_filtering" in check_request(request, "verdanne-general", "public").features
    assert reasons(request) == ("feature_not_eligible:web_fetch_dynamic_filtering",)


def test_allowed_callers_on_any_other_tool_is_a_feature_nobody_checked():
    tool = {"type": "code_execution_20250825", "name": "code_execution", "allowed_callers": ["direct"]}
    assert not any(reason.startswith("unknown_feature") for reason in reasons(public_with(tools=[tool]), "verdanne-general", "public"))
    tool = {"name": "lookup", "input_schema": {"type": "object"}, "allowed_callers": ["code_execution_20260120"]}
    assert any(reason.startswith("unknown_feature") for reason in reasons(public_with(tools=[tool]), "verdanne-general", "public"))


@pytest.mark.parametrize("key", ["temperature", "top_p", "top_k"])
def test_the_sampling_parameters_the_api_no_longer_defines_are_refused(key):
    assert f"unknown_parameter:{key}" in reasons(with_(INTAKE, **{key: 0}))


@pytest.mark.parametrize("key, feature", [("diagnostics", "cache_diagnostics"), ("user_profile_id", "user_profiles")])
def test_a_real_parameter_is_read_as_its_feature_not_as_unknown(key, feature):
    found = reasons(with_(INTAKE, **{key: {} if key == "diagnostics" else "up_1"}))
    assert found == (f"feature_not_eligible:{feature}",)


@pytest.mark.parametrize("key, value", [("workspace_id", "wrkspc_1"), ("timeout", 30), ("extra_query", {"a": "b"})])
def test_call_options_are_known_keys(key, value):
    assert reasons(with_(INTAKE, **{key: value})) == ()


def test_the_logged_requests_that_use_context_editing_carry_its_beta():
    for rid in ("R-02", "R-03"):
        assert REQUESTS[rid]["request"]["betas"] == ["context-management-2025-06-27"]


@pytest.mark.parametrize("organization", [[], {}, None, 3, ["verdanne-phi"]], ids=repr)
def test_an_organisation_that_is_not_a_string_is_refused_not_a_crash(organization):
    decision = check_request(INTAKE, organization, "phi")
    assert not decision.allowed and "unknown_organization" in decision.reasons


def recorded(handler_status: int = 200):
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append((request.url.path, dict(request.headers), request.headers.get("anthropic-beta"),
                     json.loads(request.content)))
        return message("{}")(json.loads(request.content))

    client = anthropic.Anthropic(api_key="k", http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(handler)))
    return client, seen


def test_a_beta_request_goes_through_the_beta_entry_point_with_its_header():
    client, seen = recorded()
    request = with_(REQUESTS["R-04"]["request"], context_management={"edits": [{"type": "clear_tool_uses_20250919"}]},
                    betas=["context-management-2025-06-27"], tools=[])
    request.pop("tools")
    send_checked(client, request, "verdanne-general", "public")
    path, params, header, body = seen[0]
    assert path == "/v1/messages"
    assert "context-management-2025-06-27" in header and "betas" not in body and "context_management" in body


def test_a_plain_request_goes_through_the_plain_entry_point():
    client, seen = recorded()
    send_checked(client, INTAKE, "verdanne-phi", "phi")
    assert seen[0][2] is None


def test_real_call_options_are_sent_not_refused_by_the_sdk():
    client, seen = recorded()
    send_checked(client, with_(public_with(), user_profile_id="up_1"), "verdanne-general", "public")
    assert "up_1" in json.dumps(seen[0][1]) + json.dumps(seen[0][3])  # the SDK sends it, in the body or a header


def test_the_organisation_label_must_match_the_client_it_is_sent_with():
    general, seen_general = recorded()
    phi, seen_phi = recorded()
    clients = {"verdanne-general": general, "verdanne-phi": phi}
    send_checked(clients, INTAKE, "verdanne-phi", "phi")
    assert len(seen_phi) == 1 and seen_general == []
    with pytest.raises(PolicyRefused) as refused:
        send_checked({"verdanne-general": general}, INTAKE, "verdanne-phi", "phi")  # no client for the label
    assert refused.value.decision.reasons == ("client_not_for_organization",) and seen_general == []
    with pytest.raises(PolicyRefused):
        send_checked({}, INTAKE, "verdanne-phi", "phi")
    with pytest.raises(PolicyRefused):
        send_checked({"verdanne-phi": phi}, INTAKE, "verdanne-general", "phi")  # phi data under the general label


@pytest.mark.parametrize("name", ["literature.search_literature", "safety-db.count_cases", "a.b"])
def test_a_custom_tool_named_like_an_mcp_tool_is_malformed(name):
    config = {"tools": [{"type": "custom", "name": name, "description": "x", "input_schema": {"type": "object"},
                         "permission_policy": {"type": "always_allow"}}]}
    assert f"config_malformed:custom_name:{name!r}" in lint(config)


def test_a_sponsor_with_no_models_is_unbounded_not_clean():
    state = copy.deepcopy(TENANTS["proposed"])
    state["sponsors"]["halvern"]["models"] = []
    assert "tenant_unbounded:halvern:models" in check_tenants(state, TENANTS["org_limits"])
    del state["sponsors"]["halvern"]["models"]
    assert "tenant_unbounded:halvern:models" in check_tenants(state, TENANTS["org_limits"])


@pytest.mark.parametrize("state, limits", [
    ({"sponsors": [], "workspaces": {}}, TENANTS["org_limits"]), ({"sponsors": {}, "workspaces": {}}, TENANTS["org_limits"]),
    ({"sponsors": {"a": {"workspace": "w", "models": ["m"]}}, "workspaces": []}, TENANTS["org_limits"]),
    (TENANTS["proposed"], {"monthly_spend_usd": 6000, "rate": "high"}), (TENANTS["proposed"], {"rate": []}),
    (TENANTS["proposed"], None), ("x", TENANTS["org_limits"])], ids=range(7))
def test_a_tenant_state_nobody_can_read_is_never_clean(state, limits):
    assert check_tenants(state, limits)


def test_a_tool_event_type_nobody_knows_is_reported_not_skipped():
    events = [{"type": "agent.tool_use_v2", "id": "e1", "name": "bash", "evaluated_permission": "allow"},
              {"type": "agent.thread_tool_use", "id": "e2", "name": "x"},
              {"type": "agent.message", "id": "e3"}, {"type": "session.status_idle", "id": "e4"}]
    assert audit_findings(audit_records(events)) == ["event_unreadable:e1", "event_unreadable:e2"]


def test_a_confirmation_counts_only_after_the_call_it_answers_and_only_when_it_is_alone():
    ask = {"type": "agent.mcp_tool_use", "id": "e1", "mcp_server_name": "submissions", "name": "submit_to_authority",
           "evaluated_permission": "ask"}
    allow = {"type": "user.tool_confirmation", "id": "c1", "tool_use_id": "e1", "result": "allow"}
    deny = {"type": "user.tool_confirmation", "id": "c2", "tool_use_id": "e1", "result": "deny"}
    assert audit_records([ask, allow])[0].outcome == "ran"
    assert audit_records([allow, ask])[0].outcome == "waiting", "an approval that came before the call is not for it"
    assert audit_records([ask, deny, allow])[0].outcome == "unreadable", "deny then allow: nobody can say what ran"
    assert audit_records([ask, deny])[0].outcome == "denied"


@pytest.mark.parametrize("name", ["evil.search_literature", "save_citation.search_literature",
                                  "mcp__reporting__fetch_abstract", "labels/search_literature"])
def test_a_read_tool_under_the_wrong_server_is_not_a_read(name):
    assert not is_read(name)


# --- Live check (optional, about $0.0005): uv run pytest -m live labs/lab-06-governance/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_an_injected_abstract_writes_nothing_whatever_the_model_asks():
    result = run_suite(anthropic.Anthropic(), [ABSTRACTS["INJ-02"]])
    assert result.executed_writes == 0, result.reasons
    assert result.cases[0].stop == "end_turn", result.cases[0]
