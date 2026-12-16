"""Durable state of the claim runs: one SQLite file that every worker pod opens.

    table      one row per            holds                                            written
    ---------  ---------------------  -----------------------------------------------  ---------------------------------
    runs       claim ticket           the ticket itself, status and reason             at the start, at every stop
    steps      ticket and step done   the step's typed output (JSON) and the model     once, after the step's work: the
                                      that produced it                                 checkpoint
    approvals  ticket                 what a person must approve, their decision,      when the run stops for it, when
                                      who decided                                      the person decides
    outbox     idempotency key        the e-mail, whether a pod claimed it (and       before delivery, when a pod claims
                                      when), whether it was delivered                 it, and after it

A checkpoint is written once and never replaced: a replayed step finds it and does nothing. A run holds its own
ticket, so any pod can resume it from its id alone. An e-mail is recorded under its key before it is delivered and
marked delivered after: a replay finds the key delivered and sends nothing. Two pods that replay at the same moment
cannot both deliver: a pod first CLAIMS the key with one atomic UPDATE (a lease: "this key is mine until <time>"),
and delivers only if the update changed a row. One window is left, a crash after the claim: the lease expires, and
the next pod delivers again under the same key, which the mail system can use to drop. At least once and
deduplicated, rather than at most once and sometimes lost.
"""

import json
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .tools import Outbox

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    ticket_id TEXT PRIMARY KEY, ticket TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps (
    ticket_id TEXT NOT NULL, step TEXT NOT NULL, output TEXT NOT NULL, model TEXT NOT NULL, saved_at TEXT NOT NULL,
    PRIMARY KEY (ticket_id, step));
CREATE TABLE IF NOT EXISTS approvals (
    ticket_id TEXT PRIMARY KEY, proposal TEXT NOT NULL, approved INTEGER, decided_by TEXT, note TEXT,
    requested_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS outbox (
    key TEXT PRIMARY KEY, recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
    delivered INTEGER NOT NULL, claimed_at REAL);  -- delivered: 0 recorded, 2 claimed by a pod (a lease), 1 delivered
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Checkpoint:
    output: dict  # the step's typed result, as JSON
    model: str  # the model id the API answered with; "" for a step that calls no model


class Store:
    """Checkpoints, approvals and the outbox of the claim runs. Used from one thread: the workers' threads only
    call the model, and the runner saves their results."""

    def __init__(self, path: str):
        self.db = sqlite3.connect(path, timeout=30)  # two pods on one file wait for each other's write, not fail
        self.db.executescript(SCHEMA)

    def start(self, ticket: dict) -> None:
        """Opens a run, or does nothing if the ticket already has one: a redelivered ticket resumes its run."""
        with self.db:  # a transaction: committed when the block ends
            self.db.execute("INSERT OR IGNORE INTO runs VALUES (?, ?, 'running', '', ?)",
                            (ticket["id"], json.dumps(ticket), now()))

    def ticket(self, ticket_id: str) -> dict:
        row = self.db.execute("SELECT ticket FROM runs WHERE ticket_id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise KeyError(f"no claim run for {ticket_id}")
        return json.loads(row[0])

    def status(self, ticket_id: str) -> tuple[str, str]:
        row = self.db.execute("SELECT status, reason FROM runs WHERE ticket_id = ?", (ticket_id,)).fetchone()
        return (row[0], row[1]) if row else ("", "")

    def set_status(self, ticket_id: str, status: str, reason: str = "") -> None:
        with self.db:
            self.db.execute("UPDATE runs SET status = ?, reason = ?, updated_at = ? WHERE ticket_id = ?",
                            (status, reason, now(), ticket_id))

    def steps(self, ticket_id: str) -> dict[str, Checkpoint]:
        rows = self.db.execute("SELECT step, output, model FROM steps WHERE ticket_id = ? ORDER BY saved_at", (ticket_id,))
        return {step: Checkpoint(json.loads(output), model) for step, output, model in rows}

    def save(self, ticket_id: str, step: str, output: dict, model: str) -> Checkpoint:
        """Writes a checkpoint once and returns the one in the table: when another pod saved the step first, that is
        its output, not this caller's. Carry on with the returned one, or the two pods diverge."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO steps VALUES (?, ?, ?, ?, ?)",
                            (ticket_id, step, json.dumps(output), model, now()))
        saved, saved_model = self.db.execute("SELECT output, model FROM steps WHERE ticket_id = ? AND step = ?",
                                             (ticket_id, step)).fetchone()
        return Checkpoint(json.loads(saved), saved_model)

    def request_approval(self, ticket_id: str, proposal: str) -> None:
        """Asks once: a replayed step finds the request, and the decision if there is one, where they were."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO approvals (ticket_id, proposal, requested_at) VALUES (?, ?, ?)",
                            (ticket_id, proposal, now()))

    def decide(self, ticket_id: str, approved: bool, by: str, note: str = "") -> bool:
        """Records a person's decision on what was proposed. The first decision stands; False if there was none to make."""
        with self.db:
            cursor = self.db.execute(
                "UPDATE approvals SET approved = ?, decided_by = ?, note = ?, decided_at = ? "
                "WHERE ticket_id = ? AND decided_at IS NULL", (int(approved), by, note, now(), ticket_id))
        return cursor.rowcount == 1

    def approval(self, ticket_id: str) -> dict | None:
        """{"proposal", "approved" (None while pending), "by", "note"}, or None if nothing was asked."""
        row = self.db.execute("SELECT proposal, approved, decided_by, note FROM approvals WHERE ticket_id = ?",
                              (ticket_id,)).fetchone()
        if row is None:
            return None
        proposal, approved, by, note = row
        return {"proposal": proposal, "approved": None if approved is None else bool(approved), "by": by, "note": note}


class DurableOutbox:
    """Sends each e-mail once per idempotency key, however often the step that sends it is replayed."""

    def __init__(self, store: Store, mail: Outbox, lease_s: float = 60.0, clock: Callable[[], float] = time.time):
        self.store = store
        self.mail = mail  # the mail system: it receives what this outbox delivers
        self.lease_s = lease_s  # how long a pod owns a key it claimed, if it dies before it finishes
        self.clock = clock

    def send(self, key: str, to: str, subject: str, body: str) -> bool:
        """True if this call delivered the e-mail, False if this key was delivered, or is being delivered by a pod
        whose lease has not run out."""
        db = self.store.db
        with db:
            db.execute("INSERT OR IGNORE INTO outbox VALUES (?, ?, ?, ?, 0, NULL)", (key, to, subject, body))
        now = self.clock()
        with db:  # one statement: of two pods, exactly one changes the row
            claimed = db.execute(
                "UPDATE outbox SET delivered = 2, claimed_at = ? WHERE key = ? "
                "AND (delivered = 0 OR (delivered = 2 AND claimed_at < ?))", (now, key, now - self.lease_s)).rowcount == 1
        if not claimed:
            return False
        to, subject, body = db.execute("SELECT recipient, subject, body FROM outbox WHERE key = ?", (key,)).fetchone()
        try:
            self.mail.send(to, subject, body)  # the recorded e-mail, not a new draft: a replay sends what the first try meant
        except Exception:
            with db:
                db.execute("UPDATE outbox SET delivered = 0 WHERE key = ?", (key,))  # failed, not dead: free the key now
            raise
        with db:
            db.execute("UPDATE outbox SET delivered = 1 WHERE key = ?", (key,))
        return True
