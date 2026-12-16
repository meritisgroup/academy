"""Durable state of the claim runs: one SQLite file that every worker pod opens (lab 7, step 2).

TODO (step 2): nothing here keeps anything yet. Write the tables, then each method, with `sqlite3` from the standard
library. What a run must find after a restart: its ticket, the output and the model of every step it finished, the
approval it waits for (and the decision, once a person made it), and which e-mails already went out.
"""

from dataclasses import dataclass

from .tools import Outbox


@dataclass(frozen=True)
class Checkpoint:
    output: dict  # the step's typed result, as JSON
    model: str  # the model id the API answered with; "" for a step that calls no model


class Store:
    """Checkpoints, approvals and the outbox of the claim runs."""

    def __init__(self, path: str):
        self.path = path

    def start(self, ticket: dict) -> None:
        """TODO: opens a run, or does nothing if the ticket already has one."""

    def ticket(self, ticket_id: str) -> dict:
        """TODO: the ticket of a run, so that any pod can resume it from its id alone."""
        raise KeyError(f"no claim run for {ticket_id}")

    def status(self, ticket_id: str) -> tuple[str, str]:
        """TODO: (status, reason) of a run."""
        return "", ""

    def set_status(self, ticket_id: str, status: str, reason: str = "") -> None:
        """TODO"""

    def steps(self, ticket_id: str) -> dict[str, Checkpoint]:
        """TODO: the checkpoints of a run, by step name."""
        return {}

    def save(self, ticket_id: str, step: str, output: dict, model: str) -> None:
        """TODO: the checkpoint of one step, written once."""

    def request_approval(self, ticket_id: str, proposal: str) -> None:
        """TODO: what a person must approve, asked once."""

    def decide(self, ticket_id: str, approved: bool, by: str, note: str = "") -> bool:
        """TODO: a person's decision. False if there was nothing to decide."""
        return False

    def approval(self, ticket_id: str) -> dict | None:
        """TODO: {"proposal", "approved" (None while pending), "by", "note"}, or None if nothing was asked."""
        return None


class DurableOutbox:
    """Sends each e-mail once per idempotency key, however often the step that sends it is replayed."""

    def __init__(self, store: Store, mail: Outbox):
        self.store = store
        self.mail = mail  # the mail system: it receives what this outbox delivers

    def send(self, key: str, to: str, subject: str, body: str) -> bool:
        """TODO (step 2): True if the e-mail was delivered now, False if this key was delivered before.
        Today every call delivers."""
        self.mail.send(to, subject, body)
        return True
