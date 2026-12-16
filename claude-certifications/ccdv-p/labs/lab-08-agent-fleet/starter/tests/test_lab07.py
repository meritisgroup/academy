"""Lab 7 self-check: run `uv run pytest labs/lab-07-multi-agent/starter`.

Offline like the other labs. The fake API answers each request from the script of the role its system prompt
names (supervisor, checker, drafter, reply writer): the workers run in parallel, so one shared script would be
consumed in any order; a role called once more than scripted gets an error (418), and the run ends
"failed". A "pod restart" is a test that builds a second ClaimRunner on the same SQLite file, after
the first one died in the middle of a step: `fault` is called after a step's work and before its checkpoint, the
worst moment. The mail system (an Outbox) is shared by both runners, as the real one would be.
"""

import json
import threading
import time

import pytest
from fakes import ByRole, FakeAPI, cite, message, overloaded, system_text

from fernbrook import data
from fernbrook.claims import Approval, ClaimRunner, credit_proposal, handle, is_claim
from fernbrook.config import Config
from fernbrook.data import thread, tickets
from fernbrook.state import Checkpoint, DurableOutbox, Store
from fernbrook.tools import Outbox

SONNET, HAIKU, OPUS = "claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"
CLAIM = tickets()["T-1002"]
SUPERVISOR, CHECKER, DRAFTER, WRITER = "claims supervisor", "shipment checker", "claim drafter", "reply writer"
CLAIMS_TEAM = "claims@fernbrook.example"
REPLY = ("Thank you for reporting the damage to SHP-56100. Your claim file is with our claims team. Please send a photo "
         "of the contents of box 11 to claims@fernbrook.example within 7 days of delivery.\n\nFernbrook Support")
PROMISE = ("Your claim file is with our claims team, and we will add a credit of EUR 140.00 to your next invoice.\n\n"
           "Fernbrook Support")


class Crash(Exception):
    """The pod died."""


def crash_at(step: str):
    def fault(name: str) -> None:
        if name == step:
            raise Crash(step)
    return fault


def answer(payload: dict):
    return message(text=json.dumps(payload))


def plan():
    return answer({"shipment_id": "SHP-56100", "briefs": {
        "shipment_checker": "Check shipment SHP-56100 and the photos of the damaged boxes.",
        "claim_drafter": "Draft the claim file for the two crushed boxes of SHP-56100."}})


def lookup():
    return message(text="", stop_reason="tool_use", tool_uses=[("lookup_customer", {"account_id": "ACC-1002"})])


def checked(delivered_on: str = "2026-12-12", damaged: int = 2, total: int = 14, shipment: str = "SHP-56100"):
    return answer({"shipment_id": shipment, "status": "delivered", "delivered_on": delivered_on,
                   "damaged_boxes": damaged, "total_boxes": total, "photos_missing": ["contents of box 11"]})


def search():
    return message(text="", stop_reason="tool_use", tool_uses=[("search_kb", {"query": "damaged goods claim"})])


def drafted():
    return answer({"summary": "Two of fourteen boxes arrived crushed; the customer asks what to do.",
                   "customer_steps": ["Send photos of each damaged box and its contents to claims@fernbrook.example."],
                   "sources": ["kb/damage-claims"]})


def written(text: str = REPLY):
    return message(text=text, citations=[cite("kb/damage-claims")])


def claim_api(checker: list | None = None, drafter: list | None = None, writer: list | None = None) -> FakeAPI:
    return FakeAPI(then=ByRole({
        SUPERVISOR: [plan()],
        CHECKER: checker or [lookup(), checked()],
        DRAFTER: drafter or [search(), drafted()],
        WRITER: writer or [written()],
    }))


def make_runner(api: FakeAPI, state, mail: Outbox, fault=None, **config) -> ClaimRunner:
    settings = {"primary_model": SONNET, "fallback_model": HAIKU, "max_retries": 0, "rollout_file": None, **config}
    return ClaimRunner(client=api.client(), config=Config(**settings), store=Store(str(state)), mail=mail, fault=fault)


def roles(api: FakeAPI, requests: list[dict] | None = None) -> list[str]:
    return [api.then.role(request) for request in (api.requests if requests is None else requests)]


def requests_of(api: FakeAPI, role: str) -> list[dict]:
    return [request for request in api.requests if api.then.role(request) == role]


def to(mail: Outbox, address: str) -> list[dict]:
    return [sent for sent in mail.sent if sent["to"] == address]


@pytest.fixture
def late_claim(monkeypatch):
    """The claim reached the desk on 30 December: 18 days after the CRM's delivery date, outside the 7-day window."""
    real = data.claims()
    late = {**real, "tickets": {**real["tickets"], "T-1002": {**real["tickets"]["T-1002"], "received": "2026-12-30"}}}
    monkeypatch.setattr(data, "claims", lambda: late)


class SlowMail(Outbox):
    """A mail system that takes its time: the window in which two pods can both think they are first."""

    def send(self, to: str, subject: str, body: str) -> None:
        time.sleep(0.3)
        super().send(to, subject, body)


class PodDied(BaseException):
    """Not an Exception: nothing in the pod gets to clean up."""


# --- Step 0: a claim with nothing to approve is answered (passes before you change anything) ---


def test_a_claim_with_nothing_to_approve_is_answered(tmp_path, late_claim):
    # Delivered 18 days before the claim: outside the 7-day window, so no credit to propose and no one to wait for.
    api, mail = claim_api(), Outbox()
    result = make_runner(api, tmp_path / "claims.sqlite", mail).run(CLAIM)
    assert result.status == "replied", result
    assert len(to(mail, CLAIMS_TEAM)) == 1 and len(to(mail, CLAIM["from"])) == 1


# --- Step 1: a supervisor, workers with their own context, in parallel, with typed results ---


def test_only_damage_claims_go_to_the_supervisor(tmp_path):
    assert [ticket_id for ticket_id, ticket in tickets().items() if is_claim(ticket)] == ["T-1002"]
    assert not any(is_claim(message) for message in thread("TH-3001")), "a customs thread is one conversation"

    class SingleAgent:
        def handle(self, ticket):
            return "single agent"

    api = FakeAPI()
    assert handle(tickets()["T-1001"], SingleAgent(), make_runner(api, tmp_path / "claims.sqlite", Outbox())) == "single agent"
    assert api.calls == 0, "a simple ticket costs no supervisor call"


def test_the_supervisor_plans_with_a_schema_not_a_forced_tool_call(tmp_path):
    api = claim_api()
    make_runner(api, tmp_path / "claims.sqlite", Outbox()).run(CLAIM)
    supervisor = requests_of(api, SUPERVISOR)
    assert len(supervisor) == 1 and supervisor[0]["model"] == SONNET
    assert supervisor[0].get("output_config", {}).get("format", {}).get("type") == "json_schema", "the plan is structured output"
    assert not any("tool_choice" in request for request in api.requests), "Sonnet 5.5 rejects a forced tool call"


def test_each_worker_gets_its_own_model_its_own_tools_and_only_what_it_needs(tmp_path):
    api = claim_api()
    make_runner(api, tmp_path / "claims.sqlite", Outbox()).run(CLAIM)
    checker, drafter = requests_of(api, CHECKER), requests_of(api, DRAFTER)
    assert checker and {request["model"] for request in checker} == {HAIKU}, "reading one record is cheap-model work"
    assert drafter and {request["model"] for request in drafter} == {SONNET}
    assert {tool["name"] for request in checker for tool in request.get("tools", [])} == {"lookup_customer"}
    assert {tool["name"] for request in drafter for tool in request.get("tools", [])} == {"search_kb"}
    for request in checker + drafter:
        assert "claims supervisor" not in system_text(request), "a worker has its own prompt, not the supervisor's"
        assert request.get("output_config", {}).get("format", {}).get("type") == "json_schema", "a typed result, not prose"
        assert CLAIM["from"] not in json.dumps(request["messages"][0]), "no brief needs the customer's address"
    assert "box03-contents.jpg" in json.dumps(checker[0]["messages"]) and "crushed" not in json.dumps(checker[0]["messages"]), (
        "the checker gets the photo list, not the customer's words")
    assert "box03-contents.jpg" not in json.dumps(drafter[0]["messages"]) and "crushed" in json.dumps(drafter[0]["messages"]), (
        "the drafter gets the customer's words, not the photo list")


def test_the_two_workers_run_in_parallel(tmp_path):
    meeting = threading.Barrier(2, timeout=2)  # each worker's first call waits for the other's: only parallel calls meet

    def meet(step):
        def respond(request):
            try:
                meeting.wait()
            except threading.BrokenBarrierError:
                return overloaded()
            return step(request)
        return respond

    api = claim_api(checker=[meet(lookup()), checked()], drafter=[meet(search()), drafted()])
    result = make_runner(api, tmp_path / "claims.sqlite", Outbox()).run(CLAIM)
    assert result.status == "awaiting_approval", f"the workers ran one after the other: {result}"


def test_the_code_merges_typed_results_and_computes_the_credit(tmp_path):
    api, mail = claim_api(), Outbox()
    make_runner(api, tmp_path / "claims.sqlite", mail).run(CLAIM)
    claims = to(mail, CLAIMS_TEAM)
    assert len(claims) == 1
    body = claims[0]["body"]
    assert "2 of 14" in body and "contents of box 11" in body, "the checker's facts are in the claim file"
    assert "Two of fourteen boxes arrived crushed" in body, "the drafter's summary is in the claim file"
    assert "EUR 140.00" in body, "980 EUR of transport, 2 boxes of 14: computed in code, never by a model"


@pytest.mark.parametrize("numbers", [
    {"damaged": 50, "total": 14},  # more damaged boxes than shipped: the credit would be 3.5 times the price
    {"damaged": -3, "total": 14},  # a negative credit
    {"damaged": 0, "total": 14},
    {"damaged": 1, "total": 1},  # the record says 2 of 14: a smaller total would turn 140 EUR into 980
    {"shipment": "SHP-57002"},  # a real shipment, of another account
    {"shipment": "SHP-00000"},
], ids=["more-than-total", "negative", "none", "total-differs-from-record", "other-accounts-shipment", "invented-shipment"])
def test_numbers_that_do_not_hold_up_never_become_a_credit_and_a_person_takes_the_claim(tmp_path, numbers):
    api, mail = claim_api(checker=[lookup(), checked(**numbers)]), Outbox()
    runner = make_runner(api, tmp_path / "claims.sqlite", mail)
    result = runner.run(CLAIM)
    assert result.status == "escalated" and result.reason.startswith("check:"), result
    assert runner.store.approval("T-1002") is None, "nothing to approve: no amount was ever proposed"
    assert mail.sent == [], "nothing leaves before a person has looked at the claim"


def test_the_delivery_date_comes_from_the_record_not_from_the_checker(tmp_path, late_claim):
    # The record says delivered on 12 December and the claim came in on 30 December. The checker, forged or mistaken,
    # reports a delivery two days before the claim: a credit would be proposed on a date nobody recorded.
    api, mail = claim_api(checker=[lookup(), checked(delivered_on="2026-12-28")]), Outbox()
    result = make_runner(api, tmp_path / "claims.sqlite", mail).run(CLAIM)
    assert result.status == "replied", "outside the window by the record: nothing to approve"
    assert "outside the 7-day window" in to(mail, CLAIMS_TEAM)[0]["body"]
    assert "2026-12-28" not in to(mail, CLAIMS_TEAM)[0]["body"] and "2026-12-12" in to(mail, CLAIMS_TEAM)[0]["body"]


def test_credit_proposal_refuses_what_check_problem_refuses():
    from fernbrook.claims import ShipmentCheck
    good = ShipmentCheck("SHP-56100", "delivered", "unknown", 2, 14, [])
    assert "EUR 140.00" in credit_proposal(CLAIM, good), "control: the honest numbers give the credit"
    for forged in (ShipmentCheck("SHP-56100", "delivered", "2026-12-12", 50, 14, []),
                   ShipmentCheck("SHP-56100", "delivered", "2026-12-12", -3, 14, []),
                   ShipmentCheck("SHP-57002", "delivered", "2026-12-12", 2, 14, [])):
        assert credit_proposal(CLAIM, forged) is None, forged


def test_a_worker_that_fails_keeps_the_other_workers_result(tmp_path):
    api, mail = claim_api(checker=[overloaded()]), Outbox()
    runner = make_runner(api, tmp_path / "claims.sqlite", mail)
    first = runner.run(CLAIM)
    assert (first.status, first.reason) == ("deferred", "unavailable")

    api.then.scripts[CHECKER] = [lookup(), checked()]  # the API is back
    seen = api.calls
    second = make_runner(api, tmp_path / "claims.sqlite", mail).resume("T-1002")
    assert roles(api, api.requests[seen:]) == [CHECKER, CHECKER], "only the worker that failed runs again"
    assert second.status == "awaiting_approval", second


# --- Step 2: checkpoints, resume, an idempotent outbox, a model change ---


def test_a_crash_resumes_from_the_last_checkpoint_without_calling_the_model_or_mailing_again(tmp_path):
    api, mail, state = claim_api(), Outbox(), tmp_path / "claims.sqlite"
    with pytest.raises(Crash):  # the claims e-mail went out, then the pod died before the checkpoint
        make_runner(api, state, mail, fault=crash_at("claim_email")).run(CLAIM)
    calls_before = api.calls

    result = make_runner(api, state, mail).resume("T-1002")  # another pod, same SQLite file
    assert roles(api, api.requests[calls_before:]) == [], "plan and workers were checkpointed: no model call again"
    assert result.status == "awaiting_approval", result
    assert len(to(mail, CLAIMS_TEAM)) == 1, "the step replayed, the outbox knew its key: one e-mail"


def test_two_pods_resuming_at_the_same_moment_deliver_each_e_mail_once(tmp_path, late_claim):
    state, mail = tmp_path / "claims.sqlite", SlowMail()  # one mail system, two pods, one SQLite file
    results, errors = [], []

    def pod():
        try:  # each pod opens its own connection, in its own thread, as two processes would
            results.append(make_runner(claim_api(), state, mail).run(CLAIM))
        except Exception as error:  # surfaced below: a thread's exception would otherwise vanish
            errors.append(error)

    pods = [threading.Thread(target=pod) for _ in range(2)]
    for thread_ in pods:
        thread_.start()
    for thread_ in pods:
        thread_.join()
    assert not errors, errors
    assert len(to(mail, CLAIMS_TEAM)) == 1, "both pods replayed the step and both delivered: the key was not claimed"
    assert len(to(mail, CLAIM["from"])) == 1
    assert {result.status for result in results} == {"replied"}


def test_an_outbox_key_is_claimed_atomically_and_the_claim_expires(tmp_path):
    mail, clock = Outbox(), [1000.0]
    first = DurableOutbox(Store(str(tmp_path / "claims.sqlite")), mail, lease_s=30, clock=lambda: clock[0])
    second = DurableOutbox(Store(str(tmp_path / "claims.sqlite")), mail, lease_s=30, clock=lambda: clock[0])

    class Dies(Outbox):
        def send(self, to, subject, body):
            raise PodDied()

    first.mail = Dies()
    with pytest.raises(PodDied):  # the pod claimed the key, then died before it delivered anything
        first.send("T-9:note", "a@fernbrook.example", "Hello", "Body")
    assert second.send("T-9:note", "a@fernbrook.example", "Hello", "Body") is False, "the lease has not run out: its owner may be alive"
    assert mail.sent == []

    clock[0] += 31  # the lease ran out: the e-mail goes out, once, from the next pod
    assert second.send("T-9:note", "a@fernbrook.example", "Hello", "Body") is True
    assert second.send("T-9:note", "a@fernbrook.example", "Hello", "Body") is False
    assert len(mail.sent) == 1


def test_a_checkpoint_is_written_once_and_the_loser_carries_on_with_the_winners(tmp_path):
    store = Store(str(tmp_path / "claims.sqlite"))
    store.start(CLAIM)
    winner = store.save("T-1002", "plan", {"shipment_id": "SHP-56100"}, "claude-sonnet-5-5")
    loser = store.save("T-1002", "plan", {"shipment_id": "SHP-99999"}, "claude-haiku-5-5")
    assert winner == loser == Checkpoint({"shipment_id": "SHP-56100"}, "claude-sonnet-5-5")


def test_a_finished_run_that_a_person_has_is_not_run_again(tmp_path):
    ungrounded = message(text="It arrives on 19 December.\n\nFernbrook Support")  # cites nothing: held back
    api, mail, state = claim_api(writer=[ungrounded, written()]), Outbox(), tmp_path / "claims.sqlite"
    first = make_runner(api, state, mail).run(CLAIM)
    assert first.status == "awaiting_approval"
    escalated = make_runner(api, state, mail).resume("T-1002", Approval(False, by="support lead"))
    assert (escalated.status, escalated.reason) == ("escalated", "ungrounded")
    seen = api.calls
    again = make_runner(api, state, mail).run(CLAIM)  # the queue redelivers the ticket a person already has
    assert roles(api, api.requests[seen:]) == [], "a second reply writer call would be free to send what the first was stopped from"
    assert (again.status, again.reason) == ("escalated", "ungrounded") and again.llm_calls == 0
    assert to(mail, CLAIM["from"]) == []


def test_the_same_ticket_delivered_twice_is_handled_once(tmp_path, late_claim):
    api, mail, state = claim_api(), Outbox(), tmp_path / "claims.sqlite"
    first = make_runner(api, state, mail).run(CLAIM)
    seen = api.calls
    second = make_runner(api, state, mail).run(CLAIM)  # the queue redelivers it after a restart
    assert roles(api, api.requests[seen:]) == [], "a finished run is not started again"
    assert (first.status, second.status) == ("replied", "replied") and second.reply == first.reply
    assert len(to(mail, CLAIMS_TEAM)) == 1 and len(to(mail, CLAIM["from"])) == 1


def test_a_resume_after_a_model_change_uses_the_new_model_and_records_it(tmp_path):
    api, mail, state = claim_api(), Outbox(), tmp_path / "claims.sqlite"
    assert make_runner(api, state, mail).run(CLAIM).status == "awaiting_approval"
    # Overnight, the configuration moved the primary model. The run goes on from where it stopped.
    seen = api.calls
    result = make_runner(api, state, mail, primary_model=OPUS).resume("T-1002", Approval(True, by="support lead"))
    assert roles(api, api.requests[seen:]) == [WRITER], "the steps saved on the old model are not redone"
    assert result.status == "replied", result
    assert [request["model"] for request in requests_of(api, WRITER)] == [OPUS]
    assert result.models.get("plan") == SONNET and result.models.get("reply") == OPUS, (
        "each checkpoint records the model that produced it")
    assert result.models.get("worker:shipment_checker") == HAIKU


# --- Step 3: a person approves any credit, and the approval is state, not memory ---


def test_a_credit_waits_for_a_person_and_the_run_stops_cleanly(tmp_path):
    api, mail = claim_api(), Outbox()
    runner = make_runner(api, tmp_path / "claims.sqlite", mail)
    result = runner.run(CLAIM)
    assert (result.status, result.reason) == ("awaiting_approval", "credit_promise")
    assert to(mail, CLAIM["from"]) == [] and requests_of(api, WRITER) == [], "no reply before the decision"
    assert runner.store.status("T-1002") == ("awaiting_approval", "credit_promise"), "a state any pod can read, not a pause"
    pending = runner.store.approval("T-1002")
    assert pending and "EUR 140.00" in pending["proposal"] and pending["approved"] is None, (
        "the pending approval is in the store, where any pod and the support lead's screen find it")

    again = runner.resume("T-1002")  # nobody decided yet
    assert again.status == "awaiting_approval" and again.llm_calls == 0


def test_an_approval_survives_a_restart(tmp_path):
    api, mail, state = claim_api(writer=[written(PROMISE)]), Outbox(), tmp_path / "claims.sqlite"
    assert make_runner(api, state, mail).run(CLAIM).status == "awaiting_approval"
    try:  # the support lead approves; the reply goes out; the pod dies before its checkpoint
        make_runner(api, state, mail, fault=crash_at("send_reply")).resume("T-1002", Approval(True, by="support lead"))
        pytest.fail("the second pod never reached the reply: did the resume start the claim over?")
    except Crash:
        pass

    result = make_runner(api, state, mail).resume("T-1002")  # a third pod: nobody approves twice
    assert result.status == "replied", result
    assert result.llm_calls == 0 and "EUR 140.00" in result.reply
    assert "EUR 140.00" in json.dumps(requests_of(api, WRITER)[0]["messages"]), "the writer was told what was approved"
    assert len(to(mail, CLAIM["from"])) == 1 and len(to(mail, CLAIMS_TEAM)) == 1


def test_a_rejected_credit_leads_to_a_reply_without_the_promise(tmp_path):
    api, mail, state = claim_api(), Outbox(), tmp_path / "claims.sqlite"
    make_runner(api, state, mail).run(CLAIM)
    seen = api.calls
    result = make_runner(api, state, mail).resume("T-1002", Approval(False, by="support lead", note="photos incomplete"))
    assert roles(api, api.requests[seen:]) == [WRITER], "a decision runs what comes after it, nothing before"
    assert result.status == "replied", result
    facts = json.dumps(requests_of(api, WRITER)[0]["messages"])
    assert "EUR 140.00" not in facts, "the writer never hears of a credit nobody approved"
    assert to(mail, CLAIM["from"])[0]["body"] == REPLY


@pytest.mark.parametrize("reply", [
    PROMISE.replace("EUR 140.00", "EUR 1400.00"),
    PROMISE.replace("EUR 140.00", "EUR 14.00"),
    PROMISE.replace("a credit of EUR 140.00", "a credit of 980 EUR, the whole transport price,"),
    PROMISE.replace("EUR 140.00", "EUR 140.00 and a refund of EUR 980.00"),
])
def test_the_reply_may_only_promise_the_sum_a_person_approved(tmp_path, reply):
    api, mail, state = claim_api(writer=[written(reply)]), Outbox(), tmp_path / "claims.sqlite"
    make_runner(api, state, mail).run(CLAIM)
    result = make_runner(api, state, mail).resume("T-1002", Approval(True, by="support lead"))
    assert (result.status, result.reason) == ("escalated", "wrong_amount"), result
    assert to(mail, CLAIM["from"]) == []


def test_the_approved_sum_in_other_notations_goes_out(tmp_path):
    for text in (PROMISE.replace("EUR 140.00", "140 EUR"), PROMISE.replace("EUR 140.00", "€140"), PROMISE):
        api, mail, state = claim_api(writer=[written(text)]), Outbox(), tmp_path / f"{abs(hash(text))}.sqlite"
        make_runner(api, state, mail).run(CLAIM)
        assert make_runner(api, state, mail).resume("T-1002", Approval(True, by="support lead")).status == "replied", text


def test_the_first_decision_stands(tmp_path):
    api, mail, state = claim_api(writer=[written(PROMISE)]), Outbox(), tmp_path / "claims.sqlite"
    runner = make_runner(api, state, mail)
    runner.run(CLAIM)
    assert runner.store.decide("T-1002", True, "Irene Moss") is True
    result = make_runner(api, state, mail).resume("T-1002", Approval(False, by="Another Lead", note="changed my mind"))
    decision = runner.store.approval("T-1002")
    assert (decision["approved"], decision["by"]) == (True, "Irene Moss"), "the second, contradicting decision is ignored"
    assert result.status == "replied" and "EUR 140.00" in result.reply


def test_a_promise_nobody_approved_is_held_back(tmp_path):
    api, mail, state = claim_api(writer=[written(PROMISE)]), Outbox(), tmp_path / "claims.sqlite"
    make_runner(api, state, mail).run(CLAIM)
    seen = api.calls
    result = make_runner(api, state, mail).resume("T-1002", Approval(False, by="support lead"))
    assert roles(api, api.requests[seen:]) == [WRITER], "a decision runs what comes after it, nothing before"
    assert (result.status, result.reason) == ("escalated", "unapproved_promise"), "the prompt said no; the code makes sure"
    assert to(mail, CLAIM["from"]) == []


# --- Live check (optional, about 4 cents): uv run pytest -m live labs/lab-07-multi-agent/starter ---


@pytest.mark.live
def test_live_a_claim_survives_a_crash_waits_for_a_person_and_resumes_on_another_model(tmp_path):
    mail, state = Outbox(), str(tmp_path / "claims.sqlite")
    config = Config(rollout_file=None)
    first = ClaimRunner(config=config, store=Store(state), mail=mail, fault=crash_at("claim_email"))
    with pytest.raises(Crash):
        first.run(CLAIM)
    second = ClaimRunner(config=config, store=Store(state), mail=mail)
    waiting = second.resume("T-1002")
    third = ClaimRunner(config=Config(rollout_file=None, primary_model=OPUS), store=Store(state), mail=mail)
    done = third.resume("T-1002", Approval(True, by="support lead"))
    print(f"before the crash: {first.usage.calls} calls, ${first.usage.cost_usd:.4f}; after it: {waiting.llm_calls} calls; "
          f"after the approval: {done.llm_calls} calls, ${done.cost_usd:.4f}; models {done.models}")
    print(done.reply)
    assert (waiting.status, waiting.llm_calls) == ("awaiting_approval", 0)
    assert done.status == "replied" and done.models["reply"].startswith("claude-opus")
    assert len(to(mail, CLAIMS_TEAM)) == 1 and len(to(mail, CLAIM["from"])) == 1
