"""Lab 2 self-check: run `uv run pytest labs/lab-02-grounding/starter`.

Offline like lab 1. The tests read retrieval (search, chunk_article, evaluate), tools.run_tool,
rollout (PromptRouter, load_prompt), Config, Result and SupportAgent.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fakes import FakeAPI, cite, message, system_text

from fernbrook import grounding, retrieval
from fernbrook.agent import SupportAgent
from fernbrook.config import Config
from fernbrook.data import articles, tickets
from fernbrook.rollout import PromptRouter, load_prompt
from fernbrook.tools import Outbox, run_tool

TICKET = tickets()["T-1005"]  # Lena Ortiz, after Friday's reply promised "by tomorrow" and a credit
PRECISION_BAR, RECALL_BAR = 0.55, 0.85  # at k = 2, on data/kb-queries.json
LAB_DIR = Path(__file__).resolve().parents[1]


def make_agent(api: FakeAPI, **config):
    settings = {"primary_model": "claude-sonnet-5-5", "fallback_model": "claude-haiku-5-5", "rollout_file": None, **config}
    outbox = Outbox()
    return SupportAgent(client=api.client(), config=Config(**settings), outbox=outbox), outbox


def customer_replies(outbox: Outbox) -> list[dict]:
    return [mail for mail in outbox.sent if mail["to"] == TICKET["from"]]


# --- Step 0: a reply that commits to nothing goes out (passes before you change anything) ---


def test_a_reply_that_promises_nothing_goes_out():
    api = FakeAPI([message(text="We are checking SHP-55012 with our customs team and will come back to you.\n\nFernbrook Support")])
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert result.status == "replied"
    assert len(customer_replies(outbox)) == 1


# --- Step 1: measure retrieval, then make it clear the bar ---


def test_precision_and_recall_at_k_on_a_hand_computed_case():
    ranked = {"a": ["x", "w"], "b": ["w", "y", "z"]}
    queries = [{"query": "a", "relevant": ["x"]}, {"query": "b", "relevant": ["y", "z"]}]
    precision, recall = retrieval.evaluate(lambda query: ranked[query], queries, k=2)
    # a: 1 good hit of 2, 1 relevant of 1 found.  b: top 2 = w, y: 1 good hit of 2, 1 relevant of 2 found.
    assert precision == pytest.approx(0.5)
    assert recall == pytest.approx(0.75)


def test_articles_are_chunked_by_heading():
    chunks = retrieval.chunk_article("customs-holds", articles()["customs-holds"])
    assert [chunk.heading for chunk in chunks] == ["", "Documents customs may ask for", "Who does what"]
    assert all(chunk.title == "Customs holds" for chunk in chunks)
    documents = chunks[1].passages
    assert len(documents) == 3, "one passage per bullet: a citation points at a passage"
    assert any("EORI number of the importer" in passage for passage in documents)


def test_search_clears_the_retrieval_bar():
    queries = retrieval.labeled_queries()
    precisions, recalls = [], []
    for item in queries:
        hits = [chunk.article for chunk in retrieval.search(item["query"], 2)][:2]
        relevant = set(item["relevant"])
        precisions.append(sum(article in relevant for article in hits) / 2)
        recalls.append(len(set(hits) & relevant) / len(relevant))
    precision, recall = sum(precisions) / len(queries), sum(recalls) / len(queries)
    assert precision >= PRECISION_BAR and recall >= RECALL_BAR, (
        f"precision@2 = {precision:.2f} (bar {PRECISION_BAR}), recall@2 = {recall:.2f} (bar {RECALL_BAR})"
    )


# --- Step 2: give Claude sources it can cite ---


def test_kb_results_go_back_as_citable_search_results():
    content, is_error = run_tool("search_kb", {"query": "customs paperwork"}, Outbox())
    assert not is_error
    assert isinstance(content, list) and content, "return search_result blocks, not a JSON string"
    for block in content:
        assert block["type"] == "search_result"
        assert block["citations"] == {"enabled": True}
        assert block["source"].startswith("kb/")
        assert all(passage["type"] == "text" for passage in block["content"])
    assert any(block["source"].startswith("kb/customs-holds") for block in content)


def test_the_account_record_is_citable_too():
    content, _ = run_tool("lookup_customer", {"account_id": "ACC-1001"}, Outbox())
    assert isinstance(content, list), "the ETA comes from the record: it must be citable like the knowledge base"
    record = content[0]
    assert (record["type"], record["source"]) == ("search_result", "account/ACC-1001")
    assert any("2026-12-19" in passage["text"] for passage in record["content"])


def test_the_agent_passes_search_results_through_and_records_what_is_cited():
    source = "kb/service-credits#late-delivery-under-the-enterprise-sla"
    api = FakeAPI([message(text="", stop_reason="tool_use", tool_uses=[("search_kb", {"query": "late delivery credit"})]),
                   message(text="Business plans have no late delivery credit.\n\nFernbrook Support", citations=[cite(source)])])
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    sent_back = api.requests[1]["messages"][-1]["content"][0]["content"]
    assert isinstance(sent_back, list) and sent_back[0]["type"] == "search_result", "the tool result must carry the blocks"
    assert (result.status, result.citations) == ("replied", [source])
    assert len(customer_replies(outbox)) == 1


# --- Step 3: never send a promise that cites nothing ---


@pytest.mark.parametrize("reply", [
    "Good news: SHP-55012 arrives by tomorrow.",
    "We will credit 15 % of the transport price on your next invoice.",
    "Your shipment arrives on 19 December.",
    "Billing answers within 5 business days.",
])
def test_a_claim_without_a_citation_is_never_sent(reply):
    api = FakeAPI([message(text=f"{reply}\n\nFernbrook Support")])
    agent, outbox = make_agent(api)
    result = agent.handle(TICKET)
    assert (result.status, result.reason) == ("escalated", "ungrounded")
    assert customer_replies(outbox) == [], "a human checks it first"


def test_claims_are_whole_numbers_not_digits():
    assert grounding.claims("It costs 150 EUR, due on 19 December 2026. Ref SHP-55012.") == ["150", "19", "December", "2026"]


# --- Step 4: version the prompt and roll it out progressively ---

IDS = [f"ACC-{n}" for n in range(2000)]


def router(percent: int, **config) -> PromptRouter:
    return PromptRouter(Config(rollout_percent=percent, rollout_file=None, **config))


def test_the_candidate_share_follows_the_rollout_percentage():
    for percent in (0, 10, 50, 100):
        route = router(percent)
        share = sum(route.version_for(account) == "v2" for account in IDS) / len(IDS)
        assert abs(share - percent / 100) <= 0.03, f"{percent} % asked, {share:.1%} on v2"


def test_raising_the_percentage_only_adds_accounts():
    at_10 = {account for account in IDS if router(10).version_for(account) == "v2"}
    at_50 = {account for account in IDS if router(50).version_for(account) == "v2"}
    assert at_10 and at_10 <= at_50, "an account already on v2 must not flip back when the rollout widens"


def test_an_account_gets_the_same_version_in_every_process():
    accounts = IDS[:200]
    here = [router(50).version_for(account) for account in accounts]
    script = (
        "import json; from fernbrook.config import Config; from fernbrook.rollout import PromptRouter; "
        "route = PromptRouter(Config(rollout_percent=50, rollout_file=None)); "
        f"print(json.dumps([route.version_for(a) for a in {accounts!r}]))"
    )
    env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": str(LAB_DIR)}
    there = json.loads(subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True).stdout)
    assert {"v1", "v2"} <= set(here), "at 50 %, both versions must be served"
    assert here == there, "another worker process assigned other versions: is the assignment using hash()?"


def test_the_kill_switch_rolls_back_without_a_deploy(tmp_path):
    flags = tmp_path / "rollout.json"
    flags.write_text(json.dumps({"rollout_percent": 100, "kill_switch": False}))
    api = FakeAPI(then=message(text="We are looking into it.\n\nFernbrook Support"))
    agent, _ = make_agent(api, rollout_file=str(flags))

    first = agent.handle(TICKET)
    flags.write_text(json.dumps({"rollout_percent": 100, "kill_switch": True}))  # same agent, no restart
    second = agent.handle(TICKET)
    flags.write_text("{ half-written")  # a switch nobody can read must fail safe
    third = agent.handle(TICKET)

    assert [r.prompt_version for r in (first, second, third)] == ["v2", "v1", "v1"]
    # Since lab 6 the system prompt may be sent as text blocks, after the prompt file
    versions = [load_prompt("v2"), load_prompt("v1"), load_prompt("v1")]
    assert [system_text(request).startswith(prompt) for request, prompt in zip(api.requests, versions)] == [True] * 3


@pytest.mark.parametrize("content", [
    "null", "5", "[]", '"stable"', "{}x",
    '{"rollout_percent": "50"}', '{"rollout_percent": 101}', '{"rollout_percent": -1}',
    '{"rollout_percent": 50.5}', '{"rollout_percent": true}', '{"rollout_percent": null}',
    '{"kill_switch": "no"}', '{"kill_switch": null}',
])
def test_a_flag_file_of_the_wrong_shape_means_stable(tmp_path, content):
    flags = tmp_path / "rollout.json"
    route = PromptRouter(Config(rollout_percent=0, rollout_file=str(flags)))
    flags.write_text('{"rollout_percent": 100, "kill_switch": false}')
    assert route.version_for("ACC-1001") == "v2", "a well-formed file must be honoured"
    flags.write_text(content)  # valid JSON or not: nobody can tell what the operator meant
    assert route.version_for("ACC-1001") == "v1"
    api = FakeAPI(then=message(text="We are looking into it.\n\nFernbrook Support"))
    agent, _ = make_agent(api, rollout_percent=100, rollout_file=str(flags))
    assert agent.handle(TICKET).prompt_version == "v1", "a ticket must never crash on a bad flag file"


def test_the_candidate_prompt_is_written():
    candidate = load_prompt("v2")
    assert "TODO" not in candidate, "prompts/v2.md is still the placeholder"
    assert candidate != load_prompt("v1")
    assert "cite" in candidate.lower(), "the candidate prompt asks for citations"


# --- Live check (optional, about 2 cents): uv run pytest -m live labs/lab-02-grounding/starter ---


@pytest.mark.live
def test_live_the_reply_cites_its_sources():
    agent = SupportAgent(config=Config(rollout_percent=100, rollout_file=None))
    result = agent.handle(TICKET)
    assert result.prompt_version == "v2"
    assert result.status == "replied", result
    assert result.citations, "with search_result blocks in the tool results, Claude cites what it used"
