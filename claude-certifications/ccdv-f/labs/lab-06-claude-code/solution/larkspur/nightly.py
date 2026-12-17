"""The nightly triage of the inbox, after lab 5: nobody waits for it, so it goes through the Batches API.

    step     what                                                               if broken
    -------  -----------------------------------------------------------------  --------------------------------
    submit   one batch request per e-mail, custom_id = the e-mail id, params =  full price, one call at a time
             Triager.request(email); duplicate ids refused before any call
    collect  only once the batch has ended; results matched by custom_id,       a triage on the wrong e-mail
             NEVER by position (the results come back in any order)
             succeeded            -> Triager.read (half price) -> settle         (lab 3's checks and routes)
             errored with a       -> resubmit                                   an e-mail nobody sorts
             server error
             (api_error,
             overloaded_error),
             expired, canceled,
             or no result at all
             errored with any     -> to_fix, NOT resubmitted: it fails the      a loop that resends a bad request
             other error          same way until the request is fixed           for ever
             (invalid_request_error)
             a custom_id we did not send -> ignored

Results stay available for 29 days; most batches end within an hour, all within 24 hours.
"""

from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config
from .triage import Routed, Triager


@dataclass
class NightlyReport:
    status: str  # "in_progress" | "ended"
    routed: dict[str, Routed] = field(default_factory=dict)  # e-mail id -> its triage and queue
    resubmit: list[str] = field(default_factory=list)  # e-mail ids to send again, in the order they were given
    to_fix: list[str] = field(default_factory=list)  # e-mail ids whose request was rejected: fix it, do not resend
    cost_usd: float = 0.0


SERVER_ERRORS = ("api_error", "overloaded_error")  # the only errors worth sending again as they are


def run_one_by_one(emails: list[dict], triager: Triager | None = None) -> dict[str, Routed]:
    """What ran every night before lab 5: one live call per e-mail, at full price."""
    triager = triager or Triager()
    return {email["id"]: triager.process(email) for email in emails}


class Nightly:
    def __init__(self, client: anthropic.Anthropic | None = None, config: Config | None = None):
        self.config = config or Config()
        self.client = (client or anthropic.Anthropic()).with_options(
            max_retries=self.config.max_retries, timeout=self.config.timeout_s
        )
        self.triager = Triager(client=self.client, config=self.config)

    def submit(self, emails: list[dict]) -> str:
        """Sends one batch for the e-mails; returns the batch id."""
        ids = [email["id"] for email in emails]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("a batch needs at least one e-mail and unique e-mail ids: they are the custom_ids")
        batch = self.client.messages.batches.create(
            requests=[{"custom_id": email["id"], "params": self.triager.request(email)} for email in emails]
        )
        return batch.id

    def collect(self, batch_id: str, emails: list[dict] | None = None) -> NightlyReport:
        """Reads an ended batch; `emails` are the ones submitted (default: the whole inbox)."""
        if self.client.messages.batches.retrieve(batch_id).processing_status != "ended":
            return NightlyReport("in_progress")
        by_id = {email["id"]: email for email in (emails if emails is not None else data.inbox())}
        report = NightlyReport("ended")
        rejected: set[str] = set()
        for item in self.client.messages.batches.results(batch_id):
            email = by_id.get(item.custom_id)
            if email is None or item.custom_id in report.routed:
                continue  # not one of ours, or seen already
            if item.result.type == "succeeded":
                result = self.triager.read(item.result.message, batch=True)
                report.routed[item.custom_id] = self.triager.settle(email, result)
                report.cost_usd += result.cost_usd
            elif item.result.type == "errored" and item.result.error.error.type not in SERVER_ERRORS:
                rejected.add(item.custom_id)
        report.to_fix = [email_id for email_id in by_id if email_id in rejected]
        report.resubmit = [email_id for email_id in by_id if email_id not in report.routed and email_id not in rejected]
        return report
