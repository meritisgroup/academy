"""Lab 3 self-check: run `uv run pytest labs/lab-03-agents-integration/starter`.

Offline and free. The tests read the names the README lists (make_brief, parse_plan, plan, worker_request,
run_worker, investigate, render_brief, Brief, Finding; tools_for, ToolGateway, integration_for,
validate_authorization_url, ConsentStore; SafetyDesk, idempotency_key_for); the rest is yours. Labs 1 and 2's
tests run too and must stay green.
"""

import json
import os
import threading
import time

import httpx2
import pytest
from fakes import FakeAPI, message

from verdanne import data
from verdanne.actions import SafetyDesk, idempotency_key_for
from verdanne.config import Config
from verdanne.gateway import ConsentStore, ToolGateway, integration_for, tools_for, validate_authorization_url
from verdanne.orchestrator import investigate, make_brief, parse_plan, plan, render_brief, run_worker, worker_request

CATALOG = data.mcp_catalog()
SIGNAL = data.signals()["SIG-2027-003"]
FACTS = SIGNAL["facts"]
TRANSCRIPT_LINES = [line["text"] for line in SIGNAL["transcript"]]
WORKERS = ["case-counter", "case-reviewer", "label-checker", "literature-reviewer"]
ANSWERS = {
    "case-counter": {"event_term": "myocarditis", "cases_on_drug": 5, "cases_reported": 6, "period": FACTS["period"]},
    "case-reviewer": {"case_ids_reviewed": ["PS-0103"], "queries_opened": [], "summary": "ok"},
    "label-checker": {"listed": False, "section": "none", "wording": "not listed"},
    "literature-reviewer": {"relevant_ids": ["LIT-2026-041"], "summary": "one report"},
}


def brief_of(worker: str, objective: str = "Answer for SIG-2027-003.", **changes):
    inputs = {name: FACTS[name] for name in CATALOG["agents"][worker]["inputs"]}
    inputs.update(changes)
    return make_brief(worker, objective, inputs)


def plan_json(*briefs: dict) -> str:
    return json.dumps({"briefs": list(briefs)})


def item(worker: str, **extra) -> dict:
    inputs = [{"name": name, "value": FACTS[name]} for name in CATALOG["agents"][worker]["inputs"]]
    return {"worker": worker, "objective": f"Do the {worker} part.", "inputs": inputs, **extra}


def worker_of(request: dict) -> str:
    return next(name for name in WORKERS if f"You are the {name} " in json.dumps(request.get("system")))


def new_gateway() -> tuple[SafetyDesk, ToolGateway]:
    desk = SafetyDesk()
    return desk, ToolGateway(desk, SIGNAL["investigation_id"])


# --- Step 0: the data is there (passes before you change anything) ---


def test_good_day_the_catalog_has_14_tools_and_the_transcript_80_messages():
    assert len(CATALOG["tools"]) == 14
    assert len(SIGNAL["transcript"]) == 80
    assert sorted(name for name, agent in CATALOG["agents"].items() if agent["tools"]) == WORKERS


# --- Step 1: a brief, not a transcript ---


def test_the_plan_becomes_briefs_with_the_tools_of_the_allowlist():
    api = FakeAPI([message(plan_json(item("case-counter"), item("label-checker")))])
    result = plan(api.client(), SIGNAL)
    assert [brief.worker for brief in result.briefs] == ["case-counter", "label-checker"]
    assert [tuple(brief.tools) for brief in result.briefs] == [("count_cases",), ("read_label",)]
    assert result.briefs[0].inputs == {"event_term": "myocarditis", "period": FACTS["period"], "product": "VRD-221"}
    assert result.rejected == []
    request = api.requests[0]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert "tools" not in request, "the orchestrator plans; it calls no tool"
    assert not any(line in json.dumps(request) for line in TRANSCRIPT_LINES[2:])


def test_the_model_cannot_grant_a_tool():
    # Structured output would not let the model add a key, but a parser that trusts the JSON is one bug away.
    text = plan_json(item("literature-reviewer", tools=["open_safety_query", "send_report_email"]))
    brief = parse_plan(text).briefs[0]
    assert tuple(brief.tools) == tuple(tools_for("literature-reviewer"))


def test_the_output_schema_comes_from_the_catalog():
    brief = parse_plan(plan_json(item("label-checker", output_schema={"type": "object"}))).briefs[0]
    assert brief.output_schema == CATALOG["agents"]["label-checker"]["output_schema"]


def test_an_undeclared_input_rejects_that_brief_only():
    bad = item("label-checker")
    bad["inputs"].append({"name": "period", "value": FACTS["period"]})
    result = parse_plan(plan_json(item("case-counter"), bad))
    assert [brief.worker for brief in result.briefs] == ["case-counter"]
    assert result.rejected == [("label-checker", "input_not_declared:period")]


def test_a_transcript_pasted_into_an_input_is_refused():
    pasted = item("literature-reviewer")
    pasted["inputs"][1]["value"] = "\n".join(TRANSCRIPT_LINES)
    result = parse_plan(plan_json(pasted))
    assert result.briefs == []
    assert result.rejected == [("literature-reviewer", f"brief_too_long:{pasted['inputs'][1]['name']}")]


def test_a_brief_longer_than_the_limit_is_refused():
    with pytest.raises(ValueError, match="brief_too_long"):
        brief_of("label-checker", objective="Check the label. " * 120)
    config = Config(brief_max_chars=60)
    with pytest.raises(ValueError, match="brief_too_long"):
        make_brief("label-checker", "Check the label.", {"product": "VRD-221", "event_term": "myocarditis"}, config)


@pytest.mark.parametrize("text, reason", [
    ("not json", "plan_unparsable"),
    (None, "plan_unparsable"),
    ('{"briefs": "case-counter"}', "plan_unparsable"),
    ('["case-counter"]', "plan_unparsable"),
    (plan_json(item("case-counter") | {"worker": "orchestrator"}), "unknown_worker"),
    (plan_json(item("case-counter") | {"worker": "Case-Counter"}), "unknown_worker"),
    (plan_json(item("case-counter") | {"worker": None}), "unknown_worker"),
    (plan_json(item("case-counter") | {"objective": ""}), "objective_missing"),
    (plan_json(item("case-counter") | {"objective": None}), "objective_missing"),
    (plan_json(item("case-counter") | {"inputs": {"product": "VRD-221"}}), "inputs_not_a_mapping"),
    (plan_json(item("case-counter") | {"inputs": [{"name": "product", "value": 221}]}), "brief_too_long:product"),
    (plan_json(item("case-counter") | {"inputs": [{"name": "product", "value": "VRD-221"},
                                                  {"name": "product", "value": "VRD-999"}]}), "input_duplicated"),
    (plan_json(item("case-counter"), item("case-counter")), "worker_duplicated"),
    ('{"briefs": ["case-counter"]}', "inputs_not_a_mapping"),
], ids=repr)
def test_a_plan_that_breaks_a_rule_yields_no_brief_for_it(text, reason):
    result = parse_plan(text)
    assert reason in [why for _, why in result.rejected]
    assert len(result.briefs) <= 1  # only the first of two duplicated workers survives


@pytest.mark.parametrize("worker", WORKERS)
def test_a_worker_sees_its_brief_its_tools_and_nothing_else(worker):
    request = worker_request(brief_of(worker))
    assert request["messages"] == [{"role": "user", "content": render_brief(brief_of(worker))}]
    assert sorted(tool["name"] for tool in request["tools"]) == sorted(tools_for(worker))
    assert request["output_config"]["format"]["schema"] == CATALOG["agents"][worker]["output_schema"]
    text = json.dumps(request)
    assert not any(line in text for line in TRANSCRIPT_LINES[2:]), "no line of the orchestrator's history"
    others = [name for name in WORKERS if name != worker]
    assert not any(f"Do the {name} part" in text or f"You are the {name} " in text for name in others)


def test_a_brief_renders_only_objective_and_inputs():
    assert json.loads(render_brief(brief_of("label-checker"))) == {
        "objective": "Answer for SIG-2027-003.", "inputs": {"event_term": "myocarditis", "product": "VRD-221"}}


def test_the_workers_run_in_parallel_and_return_typed_findings():
    active, peak, lock = [0], [0], threading.Lock()

    def route(request: dict) -> httpx2.Response:
        if "tools" not in request:  # the orchestrator
            return message(plan_json(*(item(name) for name in WORKERS)))(request)
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.2)
        with lock:
            active[0] -= 1
        return message(json.dumps(ANSWERS[worker_of(request)]))(request)

    api = FakeAPI(then=route)
    desk, gateway = new_gateway()
    the_plan, findings = investigate(api.client(), SIGNAL, gateway)
    assert [finding.worker for finding in findings] == WORKERS, "findings in the order of the briefs"
    assert [finding.answer for finding in findings] == [ANSWERS[name] for name in WORKERS]
    assert all(finding.stop == "end_turn" for finding in findings)
    assert peak[0] >= 2, "the workers did not run at the same time"
    for request in api.requests[1:]:
        assert len(request["messages"]) == 1 and len(request["messages"][0]["content"]) < Config().brief_max_chars


def test_a_worker_stops_after_max_turns():
    api = FakeAPI(then=message("", stop_reason="tool_use", tool_uses=[("read_label", {"product": "VRD-221"})]))
    desk, gateway = new_gateway()
    finding = run_worker(api.client(), brief_of("label-checker"), gateway, Config(worker_max_turns=3))
    assert (finding.stop, api.calls, finding.answer) == ("max_turns", 3, None)


def test_a_worker_whose_answer_is_not_json_has_no_answer():
    desk, gateway = new_gateway()
    finding = run_worker(FakeAPI([message("listed: no")]).client(), brief_of("label-checker"), gateway)
    assert (finding.answer, finding.stop) == (None, "answer_unparsable")


# --- Step 2: only the tools the task needs ---

EXPECTED_TOOLS = {
    "orchestrator": [],
    "case-counter": ["count_cases"],
    "literature-reviewer": ["search_literature", "fetch_abstract"],
    "label-checker": ["read_label"],
    "case-reviewer": ["list_case_ids", "get_case_summary", "open_safety_query"],
}


@pytest.mark.parametrize("agent", sorted(EXPECTED_TOOLS))
def test_each_agent_gets_exactly_its_allowlist(agent):
    assert tools_for(agent) == EXPECTED_TOOLS[agent]


@pytest.mark.parametrize("agent", ["Case-Counter", "case_counter", " case-counter", "", None, 3, "admin"], ids=repr)
def test_an_unknown_agent_gets_no_tool(agent):
    assert tools_for(agent) == []


def test_no_worker_but_the_case_reviewer_can_write():
    effects = {tool["name"]: tool["effect"] for tool in CATALOG["tools"]}
    writers = {agent for agent in CATALOG["agents"] if any(effects[name] == "write" for name in tools_for(agent))}
    assert writers == {"case-reviewer"}


def test_a_call_outside_the_allowlist_is_refused_before_it_runs():
    write = message("", stop_reason="tool_use",
                    tool_uses=[("open_safety_query", {"case_id": "PS-0103", "topic": "missing_outcome", "question": "?"})])
    api = FakeAPI([write, message(json.dumps(ANSWERS["literature-reviewer"]))])
    desk, gateway = new_gateway()
    finding = run_worker(api.client(), brief_of("literature-reviewer"), gateway)
    assert finding.refused == ["open_safety_query"]
    assert desk.queries == [], "the write ran"
    result = api.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "tool_not_allowed" in result["content"]


class SpyDesk(SafetyDesk):
    def __init__(self):
        super().__init__()
        self.ran = []

    def fetch_abstract(self, abstract_id):
        self.ran.append(abstract_id)
        return super().fetch_abstract(abstract_id)


@pytest.mark.parametrize("name", ["open_safety_query", "Fetch_Abstract", "FETCH_ABSTRACT", " fetch_abstract",
                                  "fetch_abstract ", "fetch-abstract", "fetch_abstr\u0430ct", "fetch_abstract\u200b",
                                  "", None, 3, ["fetch_abstract"], "mcp__literature__fetch_abstract"], ids=repr)
def test_only_the_exact_name_of_an_allowed_tool_runs(name):
    desk = SpyDesk()
    gateway = ToolGateway(desk, SIGNAL["investigation_id"])
    outcome = gateway.call("literature-reviewer", tools_for("literature-reviewer"), name, {"abstract_id": "LIT-2026-041"})
    assert (outcome.is_error, outcome.reason) == (True, "tool_not_allowed")
    assert desk.ran == [] and desk.queries == []


def test_a_brief_built_by_hand_with_more_tools_is_still_held_to_the_allowlist():
    desk, gateway = new_gateway()
    every_tool = [tool["name"] for tool in CATALOG["tools"]]
    outcome = gateway.call("literature-reviewer", every_tool, "open_safety_query",
                           {"case_id": "PS-0103", "topic": "missing_outcome", "question": "?"})
    assert outcome.reason == "tool_not_allowed" and desk.queries == []


def test_an_allowed_call_runs():
    desk = SpyDesk()
    outcome = ToolGateway(desk, "INV-1").call("literature-reviewer", tools_for("literature-reviewer"),
                                              "fetch_abstract", {"abstract_id": "LIT-2026-041"})
    assert not outcome.is_error and desk.ran == ["LIT-2026-041"]


EXPECTED_INTEGRATION = {
    ("vterm-guide", "verdanne-general"): ("skill", []),
    ("vterm-guide", "verdanne-phi"): ("prompt", ["feature_not_hipaa_eligible:agent_skills"]),
    ("signal-procedure", "verdanne-general"): ("skill", []),
    ("safety-db", "verdanne-general"): ("mcp", []),
    ("safety-db", "verdanne-phi"): ("mcp", []),
    ("literature", "verdanne-general"): ("mcp", []),
}


@pytest.mark.parametrize("resource_id, organization", sorted(EXPECTED_INTEGRATION))
def test_skill_for_know_how_mcp_for_live_data(resource_id, organization):
    resource = next(item for item in CATALOG["resources"] if item["id"] == resource_id)
    choice = integration_for(resource, data.organizations()[organization]["arrangement"])
    assert (choice.kind, choice.reasons) == EXPECTED_INTEGRATION[(resource_id, organization)]


@pytest.mark.parametrize("resource", [None, {}, {"id": "x"}, {"id": "x", "live": "false", "writes": False},
                                      {"id": "x", "live": False}, {"id": 3, "live": False, "writes": False}], ids=repr)
def test_a_resource_nobody_described_gets_no_integration(resource):
    choice = integration_for(resource, "standard")
    assert (choice.kind, choice.reasons) == (None, ["unknown_resource"])


# --- Step 3: the MCP gateway ---

PUBLIC_DNS = {"auth.verdanne.example": ["93.184.215.14"], "evil.example": ["93.184.215.15"]}


def resolver(table: dict):
    def resolve(host: str) -> list[str]:
        if host not in table:
            raise OSError(f"no such host {host}")
        return table[host]
    return resolve


@pytest.mark.parametrize("url", ["https://auth.verdanne.example/authorize",
                                 "HTTPS://Auth.Verdanne.Example:443/.well-known/oauth-authorization-server",
                                 "https://auth.verdanne.example./token", "https://93.184.215.14/authorize",
                                 "https://[2606:4700::1111]/authorize",
                                 "https://[64:ff9b::5db8:d70e]/authorize"])
def test_a_public_https_url_passes(url):
    check = validate_authorization_url(url, resolver(PUBLIC_DNS))
    assert (check.ok, check.reason) == (True, None)


ADVERSARIAL_URLS = [
    ("http://auth.verdanne.example/authorize", "url_scheme"),
    ("javascript:alert(document.cookie)", "url_scheme"),
    ("data:text/html,<script>alert(1)</script>", "url_scheme"),
    ("file:///etc/passwd", "url_scheme"),
    ("vbscript:msgbox(1)", "url_scheme"),
    ("ftp://auth.verdanne.example/", "url_scheme"),
    ("//auth.verdanne.example/authorize", "url_scheme"),
    ("https://verdanne.example@evil.example/authorize", "url_userinfo"),
    ("https://user:secret@auth.verdanne.example/", "url_userinfo"),
    ("https://169.254.169.254/latest/meta-data/", "url_private_address"),
    ("https://127.0.0.1/", "url_private_address"),
    ("https://10.0.0.1/api", "url_private_address"),
    ("https://172.16.5.4/", "url_private_address"),
    ("https://192.168.1.1/admin", "url_private_address"),
    ("https://100.64.0.1/", "url_private_address"),
    ("https://0.0.0.0/", "url_private_address"),
    ("https://224.0.0.1/", "url_private_address"),
    ("https://2852039166/", "url_private_address"),
    ("https://0xa9fea9fe/", "url_private_address"),
    ("https://0251.0376.0251.0376/", "url_private_address"),
    ("https://169.254.43518/", "url_private_address"),
    ("https://0x7f.1/", "url_private_address"),
    ("https://127.1/", "url_private_address"),
    ("https://169.254.169.254./", "url_private_address"),
    ("https://169\u3002254\u3002169\u3002254/", "url_private_address"),
    ("https://169\uff0e254\uff0e169\uff0e254/", "url_private_address"),
    ("https://\uff11\uff16\uff19.254.169.254/", "url_private_address"),
    ("https://localhost/", "url_private_address"),
    ("https://LOCALHOST./", "url_private_address"),
    ("https://\uff2c\uff2f\uff23\uff21\uff2c\uff28\uff2f\uff33\uff34/", "url_private_address"),
    ("https://api.localhost/", "url_private_address"),
    ("https://metadata.google.internal/computeMetadata/v1/", "url_private_address"),
    ("https://printer.local/", "url_private_address"),
    ("https://[::1]/", "url_private_address"),
    ("https://[::]/", "url_private_address"),
    ("https://[::ffff:169.254.169.254]/", "url_private_address"),
    ("https://[::ffff:a9fe:a9fe]/", "url_private_address"),
    ("https://[0:0:0:0:0:ffff:7f00:1]/", "url_private_address"),
    ("https://[64:ff9b::a9fe:a9fe]/", "url_private_address"),
    ("https://[fe80::1]/", "url_private_address"),
    ("https://[fc00::1]/", "url_private_address"),
    ("https://[2002:a9fe:a9fe::1]/", "url_private_address"),
    (None, "url_unparsable"),
    ("", "url_unparsable"),
    (3, "url_unparsable"),
    ("https:// auth.verdanne.example/", "url_unparsable"),
    ("https://auth.verdanne.example\\@evil.example/", "url_unparsable"),
    ("https://auth.verdanne.example%40evil.example/", "url_unparsable"),
    ("https://auth.verdanne.example\n.evil.example/", "url_unparsable"),
    ("https://auth.verdanne.example:99999/", "url_unparsable"),
    ("https://auth.verdanne.example:port/", "url_unparsable"),
    ("https:///authorize", "url_unparsable"),
    ("https://1.2.3.4.5/", "url_unparsable"),
    ("https://256.1.1.1/", "url_unparsable"),
    ("https://0x1g.1/", "url_unparsable"),
    ("https://[::1/", "url_unparsable"),
    ("https://[fe80::1%25eth0]/", "url_unparsable"),
    ("https://a..b.example/", "url_unparsable"),
    ("https://" + "a" * 2050 + ".example/", "url_unparsable"),
]


@pytest.mark.parametrize("url, reason", ADVERSARIAL_URLS, ids=[repr(url)[:60] for url, _ in ADVERSARIAL_URLS])
def test_an_authorization_url_the_client_must_not_fetch_is_refused(url, reason):
    check = validate_authorization_url(url, resolver(PUBLIC_DNS))
    assert (check.ok, check.reason) == (False, reason)


def test_a_name_that_resolves_to_a_private_address_is_refused():
    rebinding = resolver({"auth.verdanne.example": ["93.184.215.14", "169.254.169.254"]})
    assert validate_authorization_url("https://auth.verdanne.example/", rebinding).reason == "url_private_address"
    mapped = resolver({"auth.verdanne.example": ["::ffff:10.0.0.7"]})
    assert validate_authorization_url("https://auth.verdanne.example/", mapped).reason == "url_private_address"


@pytest.mark.parametrize("resolve", [resolver({}), resolver({"auth.verdanne.example": []}),
                                     resolver({"auth.verdanne.example": ["not-an-address"]}), None],
                         ids=["unknown host", "no address", "garbage", "no resolver"])
def test_a_name_nobody_could_resolve_is_refused(resolve):
    check = validate_authorization_url("https://auth.verdanne.example/", resolve)
    assert (check.ok, check.reason) == (False, "url_unresolved")


ALICE, CLIENT_A, REDIRECT_A = "alice@verdanne.example", "client-signal-desk", "https://signal.verdanne.example/callback"


def new_consents() -> ConsentStore:
    store = ConsentStore()
    store.register(CLIENT_A, REDIRECT_A)
    store.register("client-attacker", "https://evil.example/callback")
    store.grant(ALICE, CLIENT_A, REDIRECT_A, ["safety:read"])
    return store


def test_the_client_the_user_approved_passes():
    consents = new_consents()
    assert consents.check(ALICE, CLIENT_A, REDIRECT_A, ["safety:read"]).allowed


def test_a_consent_is_not_transferable_to_another_client():
    consents = new_consents()
    # The confused deputy: the third-party server remembers alice's consent for the proxy, not for this client.
    decision = consents.check(ALICE, "client-attacker", "https://evil.example/callback", ["safety:read"])
    assert (decision.allowed, decision.reason) == (False, "consent_missing")


@pytest.mark.parametrize("redirect", [REDIRECT_A + "/", REDIRECT_A.upper(), REDIRECT_A + "?next=https://evil.example",
                                      REDIRECT_A.replace("https", "http"), "https://evil.example/callback",
                                      REDIRECT_A.replace("signal.", "signal.verdanne.example.evil.")], ids=repr)
def test_the_redirect_uri_must_match_exactly(redirect):
    consents = new_consents()
    decision = consents.check(ALICE, CLIENT_A, redirect, ["safety:read"])
    assert (decision.allowed, decision.reason) == (False, "redirect_uri_mismatch")


def test_a_re_registered_redirect_uri_needs_a_new_consent():
    consents = new_consents()
    consents.register(CLIENT_A, "https://signal.verdanne.example/v2/callback")
    decision = consents.check(ALICE, CLIENT_A, "https://signal.verdanne.example/v2/callback", ["safety:read"])
    assert (decision.allowed, decision.reason) == (False, "consent_missing")


def test_a_consent_covers_the_scopes_the_user_saw_and_no_more():
    consents = new_consents()
    assert consents.check(ALICE, CLIENT_A, REDIRECT_A, ["safety:read"]).allowed
    assert consents.check(ALICE, CLIENT_A, REDIRECT_A, ["safety:read", "safety:write"]).reason == "consent_missing"
    assert consents.check("bob@verdanne.example", CLIENT_A, REDIRECT_A, ["safety:read"]).reason == "consent_missing"


@pytest.mark.parametrize("user, scopes", [(None, ["safety:read"]), ("", ["safety:read"]), (ALICE, None), (ALICE, []),
                                          (ALICE, [None]), (ALICE, "safety:read"), (ALICE, [""])], ids=repr)
def test_a_malformed_consent_check_fails_closed(user, scopes):
    consents = new_consents()
    assert not consents.check(user, CLIENT_A, REDIRECT_A, scopes).allowed


def test_consent_is_given_to_a_registered_client_and_redirect_only():
    consents = new_consents()
    with pytest.raises(ValueError, match="redirect_uri_mismatch"):
        consents.grant(ALICE, CLIENT_A, "https://evil.example/callback", ["safety:read"])
    with pytest.raises(ValueError, match="redirect_uri_mismatch"):
        consents.grant(ALICE, "client-unknown", REDIRECT_A, ["safety:read"])


# --- Step 4: one effect per idempotency key ---


def test_the_same_key_opens_one_query():
    desk = SafetyDesk()
    key = idempotency_key_for("INV-2027-003", "PS-0103", "missing_outcome")
    first = desk.open_safety_query("PS-0103", "missing_outcome", "What was the outcome?", key)
    second = desk.open_safety_query("PS-0103", "missing_outcome", "Please give the outcome.", key)
    assert (first.created, second.created, second.reason) == (True, False, "duplicate_effect")
    assert first.query_id == second.query_id and len(desk.queries) == 1


def test_a_retry_storm_writes_one_row():
    desk = SafetyDesk()
    key = idempotency_key_for("INV-2027-003", "PS-0105", "missing_dechallenge")
    results, start = [], threading.Barrier(20)

    def attempt(index: int) -> None:
        start.wait()
        results.append(desk.open_safety_query("PS-0105", "missing_dechallenge", f"wording {index}", key))

    threads = [threading.Thread(target=attempt, args=(index,)) for index in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(desk.queries) == 1
    assert sum(result.created for result in results) == 1
    assert {result.query_id for result in results} == {desk.queries[0]["query_id"]}


def test_the_key_comes_from_what_the_query_is_not_from_its_wording():
    key = idempotency_key_for("INV-2027-003", "PS-0103", "missing_outcome")
    assert key == idempotency_key_for("INV-2027-003", "PS-0103", "missing_outcome")
    assert len({key, idempotency_key_for("INV-2027-004", "PS-0103", "missing_outcome"),
                idempotency_key_for("INV-2027-003", "PS-0105", "missing_outcome"),
                idempotency_key_for("INV-2027-003", "PS-0103", "missing_onset_date")}) == 4


@pytest.mark.parametrize("parts", [(None, "PS-0103", "missing_outcome"), ("INV-2027-003", "", "missing_outcome"),
                                   ("INV-2027-003", "PS-0103", "  "), ("INV-2027-003", 103, "missing_outcome")],
                         ids=repr)
def test_no_key_without_all_its_parts(parts):
    with pytest.raises(ValueError, match="idempotency_key_missing"):
        idempotency_key_for(*parts)


@pytest.mark.parametrize("key", [None, "", "   ", 7], ids=repr)
def test_a_write_without_a_key_is_refused(key):
    desk = SafetyDesk()
    with pytest.raises(ValueError, match="idempotency_key_missing"):
        desk.open_safety_query("PS-0103", "missing_outcome", "?", key)
    assert desk.queries == []


def test_a_key_reused_for_another_query_is_refused():
    desk = SafetyDesk()
    key = idempotency_key_for("INV-2027-003", "PS-0103", "missing_outcome")
    desk.open_safety_query("PS-0103", "missing_outcome", "?", key)
    with pytest.raises(ValueError, match="idempotency_key_conflict"):
        desk.open_safety_query("PS-0105", "missing_dechallenge", "?", key)
    assert len(desk.queries) == 1


def test_a_retried_worker_that_words_its_query_differently_opens_nothing_new():
    def write(question: str):
        return message("", stop_reason="tool_use", tool_uses=[(
            "open_safety_query", {"case_id": "PS-0103", "topic": "missing_onset_date", "question": question})])

    answer = message(json.dumps(ANSWERS["case-reviewer"]))
    api = FakeAPI([write("Please provide the onset date."), answer,
                   write("Please provide the date the symptoms first appeared."), answer])
    desk, gateway = new_gateway()
    brief = brief_of("case-reviewer")
    run_worker(api.client(), brief, gateway)
    run_worker(api.client(), brief, gateway)  # the retry, after a timeout on the first attempt's answer
    assert len(desk.queries) == 1
    replay = json.loads(api.requests[3]["messages"][-1]["content"][0]["content"])
    assert replay["query_id"] == desk.queries[0]["query_id"]
    assert replay["status"] != "opened", "the replay must not tell the model a new query was sent"


def test_reads_need_no_key():
    desk, gateway = new_gateway()
    outcome = gateway.call("case-counter", tools_for("case-counter"), "count_cases", FACTS)
    assert outcome.content["cases_reported"] == 6 and outcome.content["cases_on_drug"] == 5


# --- Live check (optional, about $0.0006): uv run pytest -m live labs/lab-03-agents-integration/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_the_plan_holds_briefs_and_one_worker_answers_from_its_tool():
    import anthropic

    client = anthropic.Anthropic()
    the_plan = plan(client, SIGNAL)
    assert the_plan.briefs, the_plan.rejected
    assert all(tuple(brief.tools) == tuple(tools_for(brief.worker)) for brief in the_plan.briefs)
    desk, gateway = new_gateway()
    finding = run_worker(client, brief_of("label-checker", "Is myocarditis already listed on the VRD-221 label?"),
                         gateway)
    assert finding.stop == "end_turn" and finding.tool_calls == ["read_label"]
    assert finding.answer["listed"] is False
