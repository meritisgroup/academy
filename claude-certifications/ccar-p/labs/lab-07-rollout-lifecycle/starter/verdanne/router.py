"""Where a job runs, and what the traffic does when the API says no.

    job                                        surface           organisation       reason
    ---------------------------------------    ---------------   ----------------   -----------------------
    PHI (or a data class nobody recognises)    messages_api      verdanne-phi       phi_not_batchable
    deadline unknown, garbled or negative      messages_api      by data class      deadline_unknown
    deadline < batch_min_deadline_hours        messages_api      verdanne-general   deadline_needs_realtime
    otherwise                                  message_batches   verdanne-general   deadline_allows_batch

    Message Batches are "HIPAA eligible: No" (feature eligibility table and batch processing docs, checked
    2026-12-17): in a HIPAA-ready organisation the API refuses them with 400. A batch may take up to 24 h.

    error (errors and rate limits docs, checked 2026-12-17)          action   scope          reason
    --------------------------------------------------------------   ------   ------------   --------------------
    429, error_code enforced_spend_limit_reached (tier spend cap)     halt     organization   spend_limit_halt
    400 "You have reached your specified API usage limits"            halt     organization   spend_limit_halt
    400 "You have reached your specified workspace API usage limits"  halt     workspace      workspace_limit_halt
    429, error_code ramp_limit_exceeded                               retry    request        ramp_limit_retry
    429, any other                                                    retry    request        rate_limit_retry
    an error event after a 200, or a stream that drops                retry    request        stream_error_retry
    a timeout or a connection error (SDK retries are off)             retry    request        connection_error_retry
    500 and above                                                     retry    request        server_error_retry
    any other 4xx                                                     fail     request        request_invalid
    anything else                                                     fail     request        unknown_error

A halt is never retried: a spend cap keeps failing until the month ends or a person raises it. Retries are ours,
bounded by `Config.max_retries`, waiting `retry-after` when the response has one (a value that is not a finite,
non-negative number is ignored); the SDK's own retries are off, so a spend-cap 429 costs one HTTP call, not three,
and the timeouts and connection errors it would have retried are ours to retry. The SDK never retries an error
inside a stream. Divergence from the SDK's policy: it also honours `x-should-retry`, `retry-after-ms`, an HTTP-date
`retry-after`, and retries 408 and 409; this policy does not (408 and 409 are `request_invalid`).
"""

import copy
import math
import time
from dataclasses import dataclass, field
from typing import Callable

import anthropic
import httpx2

from . import data
from .config import Config
from .design import GENERAL_ORG, PHI_ORG, is_phi
from .eligibility import check_features

ORG_LIMIT_MESSAGE = "You have reached your specified API usage limits"
WORKSPACE_LIMIT_MESSAGE = "You have reached your specified workspace API usage limits"


@dataclass
class Route:
    job: str
    surface: str
    organization: str
    batches: int = 0  # Message Batches needed (100,000 requests each); 0 on the Messages API
    reasons: list[str] = field(default_factory=list)


def _hours(value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:  # an integer too large for a float
        return False


def route(job: object, config: Config | None = None) -> Route:
    config = config or Config()
    job = job if isinstance(job, dict) else {}
    name = str(job.get("id", "?"))
    deadline = job.get("deadline_hours")
    if is_phi(job):  # PHI, or a data class nobody recognised
        reasons = ["phi_not_batchable"] + ([] if _hours(deadline) else ["deadline_unknown"])
        return Route(name, "messages_api", PHI_ORG, 0, reasons)
    if not _hours(deadline):
        return Route(name, "messages_api", GENERAL_ORG, 0, ["deadline_unknown"])
    if deadline < config.batch_min_deadline_hours:
        return Route(name, "messages_api", GENERAL_ORG, 0, ["deadline_needs_realtime"])
    reasons = ["deadline_allows_batch"]
    requests = job.get("requests")
    if "requests" not in job:
        count = 1
    elif isinstance(requests, int) and not isinstance(requests, bool) and requests >= 1:
        count = requests
    else:
        count = 1  # a count that is present but garbled: one batch is a guess, so say so
        reasons.append("requests_unknown")
    batches = max(1, math.ceil(count / config.batch_max_requests))
    return Route(name, "message_batches", GENERAL_ORG, batches, reasons)


def check_route(surface: object, organization: object) -> list[str]:
    """A route written by hand, checked against the organisation's arrangement: [] when it may run."""
    org = data.organizations().get(organization) if isinstance(organization, str) else None
    if org is None:
        return ["unknown_organization"]
    return [violation.reason for violation in check_features([surface], org["arrangement"])]


# --- errors ---


@dataclass(frozen=True)
class ErrorAction:
    action: str  # "halt" | "retry" | "fail"
    scope: str  # "organization" | "workspace" | "request"
    reason: str


class Halted(Exception):
    """Raised instead of sending: the organisation or the workspace is stopped until a person lifts it."""

    def __init__(self, scope: str, reason: str, name: str):
        super().__init__(f"{reason}: {scope} {name} is halted")
        self.scope, self.reason, self.name = scope, reason, name


def _error_code(error: anthropic.APIStatusError) -> object:
    body = error.body if isinstance(error.body, dict) else {}
    details = (body.get("error") or {}).get("details") if isinstance(body.get("error"), dict) else None
    return details.get("error_code") if isinstance(details, dict) else None


def _message(error: anthropic.APIStatusError) -> str:
    body = error.body if isinstance(error.body, dict) else {}
    inner = body.get("error") if isinstance(body.get("error"), dict) else {}
    text = inner.get("message")
    return text.strip() if isinstance(text, str) else ""


def classify_error(error: object) -> ErrorAction:
    if isinstance(error, httpx2.TransportError):  # the connection dropped in mid-stream
        return ErrorAction("retry", "request", "stream_error_retry")
    if isinstance(error, anthropic.APIConnectionError):  # includes APITimeoutError: the SDK would have retried it
        return ErrorAction("retry", "request", "connection_error_retry")
    if not isinstance(error, anthropic.APIStatusError):
        return ErrorAction("fail", "request", "unknown_error")
    status, code = error.status_code, _error_code(error)
    if status == 200:  # an error event after the 200: the stream started, then failed
        return ErrorAction("retry", "request", "stream_error_retry")
    if status == 429 and code == "enforced_spend_limit_reached":
        return ErrorAction("halt", "organization", "spend_limit_halt")
    if status == 400 and _message(error).startswith(WORKSPACE_LIMIT_MESSAGE):
        return ErrorAction("halt", "workspace", "workspace_limit_halt")
    if status == 400 and _message(error).startswith(ORG_LIMIT_MESSAGE):
        return ErrorAction("halt", "organization", "spend_limit_halt")
    if status == 429:
        return ErrorAction("retry", "request", "ramp_limit_retry" if code == "ramp_limit_exceeded" else "rate_limit_retry")
    if status >= 500:
        return ErrorAction("retry", "request", "server_error_retry")
    if 400 <= status < 500:
        return ErrorAction("fail", "request", "request_invalid")
    return ErrorAction("fail", "request", "unknown_error")


class Traffic:
    """Sends Messages requests per workspace, one client (one API key) per workspace, and stops what a limit stops."""

    def __init__(self, clients: dict[str, anthropic.Anthropic], organization_of: dict[str, str] | None = None,
                 config: Config | None = None, sleep: Callable[[float], None] = time.sleep):
        self.clients = clients
        self.organization_of = organization_of or {name: workspace["organization"] for name, workspace
                                                   in data.traffic_profile()["workspaces"].items()}
        self.config = config or Config()
        self.sleep = sleep
        self.halted_organizations: dict[str, str] = {}
        self.halted_workspaces: dict[str, str] = {}
        self.events: list[dict] = []

    def _wait(self, error: Exception, attempt: int) -> float:
        response = getattr(error, "response", None)
        header = response.headers.get("retry-after") if response is not None else None
        try:
            seconds = float(header)
        except (TypeError, ValueError):
            seconds = math.nan
        if not math.isfinite(seconds) or seconds < 0:  # nan would crash time.sleep inside the except block
            seconds = self.config.retry_base_seconds * 2 ** (attempt - 1)
        return min(max(seconds, 0.0), self.config.retry_max_seconds)

    def send(self, workspace: str, request: dict) -> anthropic.types.Message:
        organization = self.organization_of.get(workspace) if isinstance(workspace, str) else None
        if organization is None or workspace not in self.clients:
            raise ValueError(f"unknown_workspace: {workspace!r}")
        client = self.clients[workspace].with_options(max_retries=0)  # our policy decides, not the SDK's
        attempt = 0
        while True:
            if organization in self.halted_organizations:
                raise Halted("organization", self.halted_organizations[organization], organization)
            if workspace in self.halted_workspaces:
                raise Halted("workspace", self.halted_workspaces[workspace], workspace)
            try:
                with client.messages.stream(**copy.deepcopy(request)) as stream:
                    return stream.get_final_message()
            except Exception as error:  # noqa: BLE001 - every error is classified, none is swallowed
                action = classify_error(error)
                self.events.append({"workspace": workspace, "attempt": attempt, **action.__dict__})
                if action.action == "halt":
                    if action.scope == "organization":
                        self.halted_organizations[organization] = action.reason
                    else:
                        self.halted_workspaces[workspace] = action.reason
                    raise Halted(action.scope, action.reason,
                                 organization if action.scope == "organization" else workspace) from error
                if action.action != "retry" or attempt >= self.config.max_retries:
                    raise
                attempt += 1
                self.sleep(self._wait(error, attempt))  # downstream writes are idempotent (lab 3)
