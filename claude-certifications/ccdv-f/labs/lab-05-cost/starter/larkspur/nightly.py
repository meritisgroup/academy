"""The nightly triage of the inbox, first version: Hugo's. Lab 5, step 4, moves it to the Batches API.

Today `run_one_by_one` makes one live call per e-mail at full price, although nobody reads the queues before
morning. Hugo has started on a batch version: `submit` is still a stub, and `collect` reads the results in the
order they come back.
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


def run_one_by_one(emails: list[dict], triager: Triager | None = None) -> dict[str, Routed]:
    """What runs every night today: one live call per e-mail, at full price."""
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
        # TODO step 4: client.messages.batches.create, one request per e-mail: custom_id = the e-mail id,
        #   params = self.triager.request(email). Refuse an empty list or duplicate ids before any call.
        raise NotImplementedError("step 4: submit")

    def collect(self, batch_id: str, emails: list[dict] | None = None) -> NightlyReport:
        """Reads the batch's results; `emails` are the ones submitted (default: the whole inbox)."""
        # TODO step 4: return NightlyReport("in_progress") until the batch has ended; match each result by its
        #   custom_id, never by position; errored with a server error (api_error, overloaded_error), expired, canceled or missing ->
        #   resubmit; errored with any other error -> to_fix, not resubmit; a custom_id that was not sent -> ignored; a succeeded result -> self.triager.read(message, batch=True), then settle.
        emails = emails if emails is not None else data.inbox()
        report = NightlyReport("ended")
        for email, item in zip(emails, self.client.messages.batches.results(batch_id)):  # Hugo: n-th result, n-th e-mail
            if item.result.type == "succeeded":
                result = self.triager.read(item.result.message)
                report.routed[email["id"]] = self.triager.settle(email, result)
                report.cost_usd += result.cost_usd
        return report
