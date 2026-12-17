"""Lab 2 self-check: run `uv run pytest labs/lab-02-tool-catalogue/starter`.

Every test is offline: a fake API answers, and the real SDK client runs against it. The tests encode the decision
of ADR-002: each agent gets a small catalogue it can tell apart, errors say what happened and what to do, a failed
search is never an empty one, and the team's MCP configuration commits no secret.
"""

import json
from pathlib import Path

import pytest
from fakes import FakeAPI, message

from kestrel import assistant as assistant_module
from kestrel.assistant import Assistant
from kestrel.catalogue import CATALOGUE, CROSS_ROLE_TOOL, OLD_CATALOGUE, OLD_ROLE_TOOLS, ROLE_TOOLS, lint_catalogue, tools_for
from kestrel.config import Config
from kestrel.data import repairs, requests, tool_choice_cases
from kestrel.secret_scan import scan_for_secrets
from kestrel.tool_errors import tool_error
from kestrel.tools import Backend

LAB = Path(__file__).resolve().parents[1]
OWEN = {"tenant_id": "T-1044", "postcode": "KE2 3LP", "date_of_birth": "1958-01-30"}
FELIX = {"tenant_id": "T-1046", "postcode": "KE9 1AW", "date_of_birth": "1980-04-08"}
R2101, R2102, R2103 = (requests()[key] for key in ("R-2101", "R-2102", "R-2103"))
TOKEN = "kmt_live_7Qx2c9Lr4Vb8Np3K"


def tool_turn(*calls: tuple[str, dict]):
    return message(text="", stop_reason="tool_use", tool_uses=list(calls))


def make(api: FakeAPI, backend: Backend | None = None, **config) -> Assistant:
    return Assistant(client=api.client(), config=Config(**config), backend=backend or Backend())


def body(result: dict) -> dict:
    """A tool_result's JSON content, or {} when it is not JSON (the test then fails on its assertion)."""
    try:
        parsed = json.loads(result.get("content", ""))
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def results_sent(api: FakeAPI, call: int) -> list[dict]:
    return api.requests[call]["messages"][-1]["content"]


def codes(findings) -> set[tuple[str, str]]:
    return {(finding.code, finding.subject) for finding in findings}


# --- Good day (passes before you change anything) ---


def test_good_day_owen_has_three_open_repairs_in_the_maintenance_system():
    owen = sorted(r["reference"] for r in repairs().values() if r["tenant_id"] == "T-1044" and r["status"] != "completed")
    assert owen == ["RR-30412", "RR-30418", "RR-30425"]
    assert len(OLD_CATALOGUE) == 14 and sum(not c["ambiguous"] for c in tool_choice_cases()) == 32


# --- Step 1: a catalogue the model can tell apart ---


@pytest.mark.parametrize("code, subject", [
    ("overlap", "lookup_repairs/search_repairs"),
    ("overlap", "get_contractor_info/get_contractor_rates"),
    ("unconstrained_parameter", "get_data.sql"),
    ("unconstrained_parameter", "fetch_url.url"),
    ("too_short", "search_repairs"),
    ("no_when_to_use", "lookup_repairs"),
    ("too_many_tools", "intake"),
    ("too_many_tools", "reporting"),
])
def test_the_linter_finds_each_defect_of_the_old_catalogue(code, subject):
    assert (code, subject) in codes(lint_catalogue(OLD_CATALOGUE, OLD_ROLE_TOOLS))


def test_the_new_catalogue_passes_the_linter():
    assert CATALOGUE, "write the new catalogue in kestrel/catalogue.py"
    assert lint_catalogue(CATALOGUE, ROLE_TOOLS) == []


def test_the_overlapping_pair_and_the_generic_tools_are_gone():
    names = {tool["name"] for tool in CATALOGUE}
    assert {"find_open_repairs_for_tenant", "get_repair_by_reference"} <= names
    assert not names & {"search_repairs", "lookup_repairs", "get_data", "fetch_url"}


def test_each_role_has_at_most_five_tools_and_every_tool_has_a_role():
    names = {tool["name"] for tool in CATALOGUE}
    assert set(ROLE_TOOLS) == {"intake", "scheduling", "reporting"}
    for role, tools in ROLE_TOOLS.items():
        assert len(set(tools) - {CROSS_ROLE_TOOL}) <= 5, role
        assert set(tools) <= names, f"{role} lists a tool the catalogue does not define"
    assert names == {name for tools in ROLE_TOOLS.values() for name in tools}, "a tool no agent can reach"


def test_every_schema_is_strict_and_closed():
    def objects(schema):
        if isinstance(schema, dict):
            if schema.get("type") == "object":
                yield schema
            for value in schema.values():
                yield from objects(value)
    assert CATALOGUE
    for tool in CATALOGUE:
        assert tool.get("strict") is True, tool["name"]
        for schema in objects(tool["input_schema"]):
            assert schema.get("additionalProperties") is False, tool["name"]


@pytest.mark.parametrize("tool, code", [
    ({"name": "x", "description": "Lists things. Use when asked. Do not use otherwise."}, "too_short"),
    ({"name": "x", "description": "Lists the open repairs of a tenant. Returns references. It never fails silently."}, "no_when_to_use"),
    ({"name": "x", "description": "Lists the open repairs of a tenant. Returns references and status. Use when the "
                                  "tenant asks about their repairs."}, "no_when_to_use"),
    ({"name": "x", "description": None}, "too_short"),
    ({"name": "x", "description": "Loads a page. Returns its text. Use when asked. Do not use for data.",
      "input_schema": {"type": "object", "properties": {"filter": {"type": "object", "properties": {"Query": {"type": "string"}}}}}},
     "unconstrained_parameter"),
    ("not a tool", "too_short"),
])
def test_the_linter_reads_awkward_tools_and_fails_closed(tool, code):
    assert code in {finding.code for finding in lint_catalogue([tool], {})}


def test_the_linter_flags_a_near_copy_and_a_role_with_six_own_tools():
    first = CATALOGUE[1] if len(CATALOGUE) > 1 else {"name": "a", "description": ""}
    copy = {**first, "name": "list_repairs_of_tenant", "description": first["description"].replace("Lists", "Shows")}
    assert ("overlap", "/".join(sorted((first["name"], "list_repairs_of_tenant")))) in codes(lint_catalogue([first, copy], {}))
    six = {"big": ["a", "b", "c", "d", "e", "f"], "ok": ["a", "b", "c", "d", "e", CROSS_ROLE_TOOL]}
    assert {(f.code, f.subject) for f in lint_catalogue([], six)} == {("too_many_tools", "big")}


# --- Step 2: errors that say what happened ---


def test_a_tool_error_has_a_category_a_retry_flag_and_a_next_step():
    error = tool_error("transient", "The repairs database timed out.", True, "Try once more, then escalate.")
    assert error == {"category": "transient", "retryable": True, "message": "The repairs database timed out.",
                     "next_step": "Try once more, then escalate."}
    assert json.loads(json.dumps(error)) == error


@pytest.mark.parametrize("args", [
    ("Transient", "m", True, "n"), ("timeout", "m", True, "n"), ("", "m", False, "n"), (None, "m", False, "n"),
    ("business", "m", True, "n"), ("validation", "m", True, "n"), ("transient", "m", "yes", "n"),
    ("transient", "m", 1, "n"), ("permission", "", False, "n"), ("permission", "m", False, None),
])
def test_a_tool_error_refuses_what_it_cannot_vouch_for(args):
    with pytest.raises(ValueError):
        tool_error(*args)


def test_during_the_outage_owen_is_never_told_he_has_no_repair():
    api = FakeAPI([tool_turn(("verify_tenant", OWEN)), tool_turn(("find_open_repairs_for_tenant", {"tenant_id": "T-1044"})),
                   message(text="Good news: you have no open repairs with us.")])
    assistant = make(api, Backend(repairs_online=False))
    outcome = assistant.run(R2101)
    result = results_sent(api, 2)[0]
    assert result["is_error"] is True
    assert (body(result).get("category"), body(result).get("retryable")) == ("transient", True)
    assert outcome.code == "escalated/tool_unavailable"
    assert outcome.reply == assistant_module.UNAVAILABLE_REPLY
    assert [t["reason"] for t in assistant.backend.escalations] == ["tool_unavailable"]


def test_a_retry_that_succeeds_clears_the_failure():
    backend = Backend(repairs_online=False)
    search = tool_turn(("find_open_repairs_for_tenant", {"tenant_id": "T-1044"}))

    def database_back_then_search_again(request):
        backend.repairs_online = True  # the outage ends while the model reads the transient error
        return search(request)

    api = FakeAPI([tool_turn(("verify_tenant", OWEN)), search, database_back_then_search_again,
                   message(text="You have three open repairs.")])
    outcome = make(api, backend).run(R2101)
    assert body(results_sent(api, 2)[0]).get("category") == "transient"
    assert len(body(results_sent(api, 3)[0]).get("open_repairs") or []) == 3
    assert outcome.code == "replied" and backend.escalations == []


def test_an_empty_search_is_an_answer_not_an_error():
    api = FakeAPI([tool_turn(("verify_tenant", FELIX)), tool_turn(("find_open_repairs_for_tenant", {"tenant_id": "T-1046"})),
                   message(text="You have nothing outstanding.")])
    outcome = make(api).run(R2102)
    result = results_sent(api, 2)[0]
    assert result["is_error"] is False
    assert body(result).get("open_repairs") == []
    assert outcome.code == "replied"


def test_owens_repairs_come_back_with_the_fields_the_next_step_needs():
    api = FakeAPI([tool_turn(("verify_tenant", OWEN)), tool_turn(("find_open_repairs_for_tenant", {"tenant_id": "T-1044"})),
                   message(text="Three repairs are open.")])
    make(api).run(R2101)
    found = body(results_sent(api, 2)[0]).get("open_repairs") or []
    assert sorted(r["reference"] for r in found) == ["RR-30412", "RR-30418", "RR-30425"]
    assert all(set(r) == {"reference", "trade", "status", "appointment", "summary"} for r in found), "no internal fields"


@pytest.mark.parametrize("reference, category", [("RR-99999", "validation"), ("rr 30418", "validation"),
                                                  ("RR-30401", "permission"), (" rr-30418 ", None)])
def test_a_reference_lookup_fails_in_the_right_category(reference, category):
    api = FakeAPI([tool_turn(("verify_tenant", OWEN)), tool_turn(("get_repair_by_reference", {"reference": reference})),
                   message(text="Done.")])
    make(api).run(R2103)
    result = results_sent(api, 2)[0]
    if category is None:
        assert result["is_error"] is False and body(result).get("reference") == "RR-30418"
    else:
        assert result["is_error"] is True and body(result).get("category") == category
        assert body(result).get("retryable") is False
        assert "Gwen" not in result["content"] and "kitchen" not in result["content"], "nothing of another tenant's repair"


@pytest.mark.parametrize("call, state_calls, category", [
    (("book_contractor", {"tenant_id": "T-1044", "contractor_id": "C-02", "slot": "2026-12-29T08:00:00Z",
                          "estimate_gbp": 200, "description": "Sockets"}), [], "permission"),
    (("find_open_repairs_for_tenant", {"tenant_id": "T-1041"}), [("verify_tenant", OWEN)], "permission"),
    (("fetch_url", {"url": "http://169.254.169.254/"}), [], "validation"),
    (("cancel_booking", {"booking_id": "BK-0001"}), [], "validation"),
])
def test_a_denied_call_is_a_structured_error(call, state_calls, category):
    script = [tool_turn(c) for c in state_calls] + [tool_turn(call), message(text="Sorry.")]
    api = FakeAPI(script)
    make(api).run(R2101)
    result = results_sent(api, len(state_calls) + 1)[0]
    assert result["is_error"] is True
    assert body(result).get("category") == category and body(result).get("next_step")


# --- Step 3: each agent gets its role's tools, and the model chooses ---


def test_the_intake_agent_receives_its_role_tools_and_no_forced_choice():
    api = FakeAPI([tool_turn(("verify_tenant", OWEN)), message(text="Verified.")])
    make(api).run(R2101)
    assert ROLE_TOOLS.get("intake")
    for request in api.requests:
        assert [tool["name"] for tool in request["tools"]] == ROLE_TOOLS["intake"]
        assert request.get("tool_choice", {"type": "auto"}).get("type") in ("auto", None), "any/tool is a 400 on Sonnet 5.5"
    assert [tool["name"] for tool in tools_for("scheduling")] == ROLE_TOOLS["scheduling"]


def test_the_system_prompt_leaves_the_choice_of_lookup_to_the_descriptions():
    lookups = ("search_repairs", "lookup_repairs", "find_open_repairs_for_tenant", "get_repair_by_reference")
    named = [name for name in lookups if name in assistant_module.SYSTEM]
    assert named == [], "an 'always use X' line in the prompt beats any description"


# --- Step 4: the team's MCP configuration ---


def test_the_committed_mcp_config_names_its_token_and_holds_none():
    text = (LAB / "mcp" / ".mcp.json").read_text(encoding="utf-8")
    server = json.loads(text)["mcpServers"]["kestrel-maintenance"]
    assert server["type"] == "http"
    assert server["headers"]["Authorization"] == "Bearer ${KESTREL_MAINTENANCE_TOKEN}"
    assert scan_for_secrets(text) == []


@pytest.mark.parametrize("text", [
    '{"headers": {"Authorization": "Bearer %s"}}' % TOKEN,
    '{"HEADERS": {"AUTHORIZATION": "BEARER %s"}}' % TOKEN,
    '{"token": "%s"}' % TOKEN,
    '{"x-API-key": "%s"}' % TOKEN,
    '{"X-Client": "a210X2xpdmVfN1F4MmM5THI0VmI4TnAzSzE5"}',
    '"Authorization": "Bearer kmt_" + "live_7Qx2" + "c9Lr4Vb8"',
    '{"X-Extra": "\\u0042earer %s"}' % TOKEN,
    '{"headers": {"Authorization": "Bearer ${KESTREL_MAINTENANCE_TOKEN:-%s}"}}' % TOKEN,
    '{"url": "https://$MAINTENANCE_HOST/mcp"}',
    '{"url": "https://ravi:Kx9p2mQ7@maintenance.kestrel-housing.example/mcp"}',
    '{"X-Extra": "Ｂｅａｒｅｒ %s"}' % TOKEN,
    None,
    b'{"token": "x"}',
])
def test_the_secret_scan_finds_every_spelling_of_a_secret(text):
    assert scan_for_secrets(text) != []


@pytest.mark.parametrize("text", [
    '{"headers": {"Authorization": "Bearer ${KESTREL_MAINTENANCE_TOKEN}"}}',
    '{"url": "${KESTREL_MAINTENANCE_URL:-https://maintenance.kestrel-housing.example/mcp}"}',
    '{"type": "http", "url": "https://maintenance.kestrel-housing.example/mcp", "env": {"LOG_LEVEL": "info"}}',
    "",
])
def test_the_secret_scan_lets_references_and_plain_settings_through(text):
    assert scan_for_secrets(text) == []


# --- Live check (optional, about 1 cent): uv run pytest -m live -s labs/lab-02-tool-catalogue/starter ---


@pytest.mark.live
def test_live_tool_choice_on_the_eight_ambiguous_requests():
    import anthropic

    from kestrel.tool_choice import measure

    cases = [case for case in tool_choice_cases() if case["ambiguous"]]
    results = measure(anthropic.Anthropic(), Config().cheap_model, cases)
    for name, result in results.items():
        print(f"\n{name}: {result['correct']}/{result['total']} right, ${result['cost_usd']:.4f}")
        for case_id, expected, picked in result["picks"]:
            print(f"    {case_id} expected {expected} picked {picked}")
        assert result["total"] == 8
    assert sum(result["cost_usd"] for result in results.values()) < 0.05
