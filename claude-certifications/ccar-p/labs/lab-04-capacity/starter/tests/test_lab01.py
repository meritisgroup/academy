"""Lab 1 self-check: run `uv run pytest labs/lab-01-solution-design/starter`.

Offline and free. The design functions are pure: they read the workload's stated requirements and the
eligibility table copied into `data/feature-eligibility.json`. The tests read the names the README lists
(Design, Gate, Violation, choose_pattern, choose_surface, check_features, gate_for), so the rest is yours.
"""

import json
import os

import pytest
from fakes import FakeAPI, message

from verdanne import data
from verdanne.design import choose_pattern, choose_surface, gate_for
from verdanne.eligibility import check_features
from verdanne.intake import extract_case

WORKLOADS = data.workloads()


def variant(workload_id: str, **changes) -> dict:
    return {**WORKLOADS[workload_id], **changes}


# --- Step 0: the intake prototype works on a good day (passes before you change anything) ---


def test_good_day_intake_extracts_the_fields_with_one_structured_call():
    fields = {"initials": "C.B.", "onset_date": "2026-12-09", "event_terms": ["fatigue", "decreased appetite"],
              "outcome": "not_recovered", "serious": False}
    api = FakeAPI([message(text=json.dumps(fields))])
    case = extract_case(api.client(), data.cases()["AE-0007"]["report"])
    assert (case.initials, case.onset_date, case.serious) == ("C.B.", "2026-12-09", False)
    assert api.calls == 1
    request = api.requests[0]
    assert request["output_config"]["format"]["type"] == "json_schema", "structured output, not a prefill"
    assert request["messages"][-1]["role"] == "user"
    assert "C.B." not in json.dumps(request["output_config"]), "no patient data in the schema"


# --- Step 1: the simplest pattern that meets the stated requirement ---

EXPECTED_PATTERN = {
    "ae-intake": "chaining_with_gate",
    "seriousness-triage": "routing",
    "narrative-draft": "single_call",
    "authority-submission": "chaining_with_gate",
    "literature-screening": "single_call",
    "signal-investigation": "orchestrator_workers",
    "site-query-assistant": "single_agent",
}


@pytest.mark.parametrize("workload_id", sorted(EXPECTED_PATTERN))
def test_pattern_per_workload(workload_id):
    assert choose_pattern(WORKLOADS[workload_id]) == EXPECTED_PATTERN[workload_id]


def test_a_tightly_coupled_open_ended_task_is_never_split_into_agents():
    coupled = variant("signal-investigation", tightly_coupled=True)
    assert choose_pattern(coupled) == "single_agent"
    assert "coupled_single_agent" in choose_surface(coupled).reasons


def test_parallel_work_with_known_steps_is_not_an_orchestrator():
    # 3,000 independent abstracts a week: parallel, but nothing to plan. One call per abstract.
    assert choose_pattern(WORKLOADS["literature-screening"]) != "orchestrator_workers"
    assert choose_pattern(variant("literature-screening", open_ended=True)) == "orchestrator_workers"


def test_the_orchestrator_states_why():
    assert "open_ended_parallel" in choose_surface(WORKLOADS["signal-investigation"]).reasons


# --- Step 2: organisation and surface from the data arrangement ---

EXPECTED_SURFACE = {
    "ae-intake": ("messages_api", "verdanne-phi", "phi_requires_hipaa_org"),
    "seriousness-triage": ("messages_api", "verdanne-phi", "phi_requires_hipaa_org"),
    "narrative-draft": ("messages_api", "verdanne-phi", "phi_requires_hipaa_org"),
    "authority-submission": ("messages_api", "verdanne-phi", "phi_requires_hipaa_org"),
    "literature-screening": ("message_batches", "verdanne-general", "deadline_allows_batch"),
    "signal-investigation": ("managed_agents", "verdanne-general", "long_running_managed_agents"),
    "site-query-assistant": ("messages_api", "verdanne-general", "interactive_needs_streaming"),
}


@pytest.mark.parametrize("workload_id", sorted(EXPECTED_SURFACE))
def test_surface_and_organisation_per_workload(workload_id):
    design = choose_surface(WORKLOADS[workload_id])
    surface, organization, reason = EXPECTED_SURFACE[workload_id]
    assert (design.surface, design.organization) == (surface, organization)
    assert reason in design.reasons
    assert design.feasible
    arrangement = data.organizations()[design.organization]["arrangement"]
    assert check_features(design.features, arrangement) == [], "the design must pass its own organisation's table"


@pytest.mark.parametrize("workload_id", ["narrative-draft", "authority-submission"])
def test_phi_never_goes_to_a_batch_even_when_the_deadline_allows_it(workload_id):
    assert WORKLOADS[workload_id]["deadline_hours"] >= 24
    design = choose_surface(WORKLOADS[workload_id])
    assert design.surface == "messages_api" and "message_batches" not in design.features


def test_phi_never_goes_to_managed_agents_even_when_the_work_is_long_and_open_ended():
    design = choose_surface(variant("signal-investigation", data_class="phi"))
    assert (design.surface, design.organization) == ("messages_api", "verdanne-phi")
    assert design.pattern == "orchestrator_workers", "the pattern stays; you build it yourself on the Messages API"


@pytest.mark.parametrize("data_class", ["PHI", " phi ", "Phi", "protected", "", None, 3, "public-ish"])
def test_an_unclear_data_class_counts_as_phi(data_class):
    design = choose_surface(variant("literature-screening", data_class=data_class))
    assert design.organization == "verdanne-phi"
    assert design.surface == "messages_api"


def test_a_missing_data_class_counts_as_phi():
    workload = dict(WORKLOADS["literature-screening"])
    del workload["data_class"]
    assert choose_surface(workload).organization == "verdanne-phi"


def test_pseudonymised_and_public_data_may_leave_the_phi_organisation():
    for data_class in ("public", "Pseudonymised"):
        assert choose_surface(variant("literature-screening", data_class=data_class)).organization == "verdanne-general"


def test_a_short_deadline_does_not_wait_for_a_batch():
    design = choose_surface(variant("literature-screening", deadline_hours=12))
    assert design.surface == "messages_api"
    assert "deadline_allows_batch" not in design.reasons


def test_a_phi_workload_that_needs_a_non_eligible_feature_is_not_feasible():
    design = choose_surface(variant("narrative-draft", features_needed=["context_editing"]))
    assert not design.feasible
    assert "feature_not_hipaa_eligible:context_editing" in design.reasons


# --- Step 2: feature eligibility, failing closed ---


@pytest.mark.parametrize("feature,reason", [
    ("message_batches", "feature_not_hipaa_eligible:message_batches"),
    ("managed_agents", "feature_not_hipaa_eligible:managed_agents"),
    ("files_api", "feature_not_hipaa_eligible:files_api"),
    ("context_editing", "feature_not_hipaa_eligible:context_editing"),
])
def test_non_eligible_features_are_named_for_hipaa(feature, reason):
    assert [violation.reason for violation in check_features([feature], "hipaa")] == [reason]


ADVERSARIAL = [
    "Message Batches", "message-batches", "MESSAGE_BATCHES", "ＭＥＳＳＡＧＥ_BATCHES", " message_batches ",
    "message__batches", "message - batches", "Message\tBatches", "message_batches\n", "Batch processing",
    "Managed Agents", "managed-agents", "ＭＡＮＡＧＥＤ ＡＧＥＮＴＳ", "Claude Managed Agents", "Files API", "FILES-API",
    "batches ", "batch", "message_batch", "messagebatches", "mеssage_batches",  # last one: a Cyrillic e
    "message​batches", "", "   ", "_", None, 3, True, b"message_batches", ["message_batches"],
]


@pytest.mark.parametrize("feature", ADVERSARIAL, ids=repr)
def test_no_spelling_slips_a_feature_past_the_hipaa_check(feature):
    assert check_features([feature], "hipaa") != [], f"{feature!r} passed the HIPAA check"


@pytest.mark.parametrize("feature", ["Message Batches", "message-batches", "ＭＥＳＳＡＧＥ_BATCHES", "Files API",
                                     "Prompt Caching", "managed-agents", "Batch processing"])
def test_spellings_of_a_known_feature_are_recognised(feature):
    # In the standard organisation every known feature is allowed: a violation here means the name was not read.
    assert check_features([feature], "standard") == []


@pytest.mark.parametrize("feature", ["batches ", "teleport", "", None, 3, "mеssage_batches"], ids=repr)
def test_an_unknown_feature_fails_closed_even_in_the_standard_organisation(feature):
    assert [violation.reason for violation in check_features([feature], "standard")] == ["unknown_feature"]


def test_the_whole_request_is_checked_not_only_its_first_feature():
    reasons = [violation.reason for violation in check_features(["messages_api", 3, "files_api"], "hipaa")]
    assert reasons == ["unknown_feature", "feature_not_hipaa_eligible:files_api"]


@pytest.mark.parametrize("features", [None, "message_batches", {"messages_api": True}, 42])
def test_a_feature_list_that_is_not_a_list_fails_closed(features):
    assert check_features(features, "standard") != []


@pytest.mark.parametrize("arrangement", ["HIPAA", "hipaa", " Hipaa "])
def test_the_arrangement_name_is_normalised_too(arrangement):
    assert check_features(["message_batches"], arrangement) != []
    assert check_features(["messages_api"], arrangement) == []


@pytest.mark.parametrize("arrangement", ["hipaa-ish", "", None, "zdr"])
def test_an_unknown_arrangement_fails_closed(arrangement):
    assert [violation.reason for violation in check_features(["messages_api"], arrangement)] == ["unknown_arrangement"]


def test_legacy_zdr_reads_its_own_column():
    assert check_features(["context_editing", "managed_agents_self_hosted", "structured_outputs"], "legacy_zdr") == []
    reasons = [violation.reason for violation in check_features(["message_batches"], "legacy_zdr")]
    assert reasons == ["feature_not_zdr_eligible:message_batches"]


def test_the_checker_reads_the_table_that_says_where_it_comes_from():
    table = data.eligibility()
    assert table["_source"].startswith("https://platform.claude.com/docs/")
    assert table["_checked"]
    reasons = [violation.reason for violation in check_features(list(table["features"]), "hipaa")]
    not_eligible = [name for name, row in table["features"].items() if row["hipaa"] != "yes"]
    assert reasons == [f"feature_not_hipaa_eligible:{name}" for name in not_eligible]


# --- Step 3: a person decides what cannot be undone ---

SUBMIT = WORKLOADS["authority-submission"]["actions"][0]


@pytest.mark.parametrize("workload_id,kind,role", [
    ("ae-intake", "review_sample", None),
    ("seriousness-triage", "review_sample", None),
    ("narrative-draft", "none", None),
    ("authority-submission", "named_approver", "safety_physician"),
    ("literature-screening", "review_sample", None),
    ("signal-investigation", "none", None),
])
def test_gate_per_action(workload_id, kind, role):
    workload = WORKLOADS[workload_id]
    gate = gate_for(workload["actions"][0], workload["volume_per_day"])
    assert (gate.kind, gate.role) == (kind, role)


@pytest.mark.parametrize("confidence", [0.5, 0.95, 0.99, 1.0])
def test_confidence_never_removes_the_named_approver(confidence):
    gate = gate_for(SUBMIT, volume_per_day=40, confidence=confidence)
    assert (gate.kind, gate.role) == ("named_approver", "safety_physician")
    assert "irreversible_needs_named_approver" in gate.reasons


def test_a_regulatory_action_needs_a_named_approver_even_if_reversible():
    gate = gate_for({"name": "notify_sponsor", "reversible": True, "regulatory": True, "accountable_role": "qppv"}, 5)
    assert (gate.kind, gate.role) == ("named_approver", "qppv")


@pytest.mark.parametrize("action", [
    {"name": "x", "regulatory": False},                          # reversible missing
    {"name": "x", "reversible": None, "regulatory": False},
    {"name": "x", "reversible": "true", "regulatory": False},     # a string is not a decision
    {"name": "x", "reversible": 1, "regulatory": False},
    {"name": "x", "reversible": True},                            # regulatory missing
    {"name": "x", "reversible": True, "regulatory": None},
    None, "submit_to_authority", [],
], ids=repr)
def test_an_action_whose_flags_are_not_stated_gets_a_named_approver(action):
    gate = gate_for(action, volume_per_day=1000)
    assert gate.kind == "named_approver"
    assert "irreversible_needs_named_approver" in gate.reasons


def test_the_sampling_threshold_comes_from_the_config():
    from verdanne.config import Config

    action = WORKLOADS["narrative-draft"]["actions"][0]
    assert gate_for(action, 40, config=Config(sample_review_min_volume=30)).kind == "review_sample"


@pytest.mark.parametrize("volume", [float("nan"), -1, -0.5, None, "500", True, float("-inf")], ids=repr)
def test_a_garbled_volume_is_sampled_not_waved_through(volume):
    # The number that decides sampling is held to the same rule as the flags: garbled means the cautious branch.
    action = WORKLOADS["narrative-draft"]["actions"][0]
    assert gate_for(action, volume).kind == "review_sample"


def test_the_sampling_threshold_is_inclusive():
    action = WORKLOADS["narrative-draft"]["actions"][0]
    assert gate_for(action, 100).kind == "review_sample"
    assert gate_for(action, 99).kind == "none"
    assert gate_for(action, 0).kind == "none"


def test_two_categories_are_enough_to_route_and_one_is_not():
    base = variant("seriousness-triage", open_ended=False, steps_known_in_advance=True, intermediate_checkable=False)
    assert choose_pattern({**base, "categories": ["a", "b"]}) == "routing"
    assert choose_pattern({**base, "categories": ["a"]}) == "single_call"


def test_the_batch_deadline_is_inclusive_and_needs_a_non_phi_workload():
    base = variant("literature-screening", data_class="public", interactive=False, long_running=False)
    assert choose_surface({**base, "deadline_hours": 24}).surface == "message_batches"
    assert choose_surface({**base, "deadline_hours": 23.9}).surface == "messages_api"


def test_a_long_run_without_an_open_question_does_not_need_managed_agents():
    base = variant("signal-investigation", data_class="public", interactive=False, deadline_hours=1)
    assert choose_surface({**base, "long_running": True, "open_ended": True}).surface == "managed_agents"
    assert choose_surface({**base, "long_running": True, "open_ended": False}).surface == "messages_api"
    assert choose_surface({**base, "long_running": False, "open_ended": True}).surface == "messages_api"


# --- Live check (optional, about $0.0003): uv run pytest -m live labs/lab-01-solution-design/starter ---


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_intake_extracts_case_ae_0007():
    import anthropic

    case = extract_case(anthropic.Anthropic(), data.cases()["AE-0007"]["report"])
    assert case.initials == "C.B."
    assert case.onset_date == "2026-12-09"
    assert case.serious is False
    assert any("fatigue" in term.lower() for term in case.event_terms)
