"""Where a job runs, and what the traffic does when the API says no.

Hamid's list: the night backlog (PHI) moved to Message Batches in verdanne-phi and refused with 400; a spend cap
retried for six hours. The tables of steps 2 and 4 in the README are your specification. The error shapes are on
the rate limits and errors pages (checked 2026-12-17) and in tests/fakes.py.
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


def route(job: object, config: Config | None = None) -> Route:
    """messages_api or message_batches, and the organisation, from the job's data class and deadline. A
    `requests` count that is present but not a positive integer adds `requests_unknown`."""
    raise NotImplementedError("TODO lab 4 step 2: PHI is never batched; only what may wait 24 h is")


def check_route(surface: object, organization: object) -> list[str]:
    """A route written by hand, checked with lab 1's check_features against the organisation's arrangement:
    [] when it may run, ["unknown_organization"] for an organisation nobody declared."""
    raise NotImplementedError("TODO lab 4 step 2: the 400 of the night job, before it is sent")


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
    """`error.details.error_code` of the response body, or None."""
    body = error.body if isinstance(error.body, dict) else {}
    details = (body.get("error") or {}).get("details") if isinstance(body.get("error"), dict) else None
    return details.get("error_code") if isinstance(details, dict) else None


def _message(error: anthropic.APIStatusError) -> str:
    """`error.message` of the response body, stripped, or ""."""
    body = error.body if isinstance(error.body, dict) else {}
    inner = body.get("error") if isinstance(body.get("error"), dict) else {}
    text = inner.get("message")
    return text.strip() if isinstance(text, str) else ""


def classify_error(error: object) -> ErrorAction:
    """halt, retry or fail, with its scope and reason (README, step 4). A timeout or a connection error
    (`anthropic.APIConnectionError`, which includes `APITimeoutError`) is a retry, `connection_error_retry`:
    the SDK's own retries are off in `Traffic`."""
    raise NotImplementedError("TODO lab 4 step 4: a spend cap is a 429 too; read the error code")


class Traffic:
    """Sends Messages requests per workspace, one client (one API key) per workspace, and stops what a limit stops."""

    def __init__(self, clients: dict[str, anthropic.Anthropic], organization_of: dict[str, str] | None = None,
                 config: Config | None = None, sleep: Callable[[float], None] = time.sleep):
        self.clients = clients
        self.organization_of = organization_of or {name: workspace["organization"] for name, workspace
                                                   in data.traffic_profile()["workspaces"].items()}
        self.config = config or Config()
        self.sleep = sleep
        self.halted_organizations: dict[str, str] = {}  # organisation -> reason
        self.halted_workspaces: dict[str, str] = {}  # workspace -> reason
        self.events: list[dict] = []  # one per error: workspace, attempt, action, scope, reason

    def _wait(self, error: Exception, attempt: int) -> float:
        """The `retry-after` header in seconds, else retry_base_seconds x 2^(attempt - 1); at most
        retry_max_seconds."""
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
        """Stream `request` with the workspace's client (SDK retries off: with_options(max_retries=0)) and return
        the final message. Halted before sending if the organisation or the workspace is halted; ValueError
        unknown_workspace for a workspace without a client or an organisation."""
        raise NotImplementedError("TODO lab 4 step 4: halt what a limit stops, retry what a retry can fix")
