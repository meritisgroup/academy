"""The gateway between the agents and the MCP servers: what each agent may call, what the MCP client may fetch,
which client a user has approved.

Soren's review of the prototype: every worker received all 14 tools, open_safety_query included; the MCP proxy
forwarded a consent granted to one client to another; and the client fetched an authorization_url of
http://169.254.169.254/... that a test server had sent. Every check here fails closed.
"""

import ipaddress  # noqa: F401  (the address checks)
import socket
import unicodedata  # noqa: F401  (unicode dots and full-width digits)
from dataclasses import dataclass, field
from typing import Callable

from . import data
from .actions import SafetyDesk, idempotency_key_for  # noqa: F401
from .eligibility import check_features  # noqa: F401  (lab 1: is agent_skills covered by the arrangement?)

# --- 1. Allowlists ---


def tools_for(agent: object) -> list[str]:
    """Exactly the tools the agent's task needs, from data/mcp-servers.json. An unknown agent gets nothing."""
    raise NotImplementedError("TODO lab 3 step 2: the agent's allowlist, and nothing for an agent nobody declared")


def tool_definitions(names: list[str]) -> list[dict]:
    """The API definitions of these tools, in name order (a stable order keeps the prompt cache warm)."""
    by_name = {tool["name"]: tool for tool in data.mcp_catalog()["tools"]}
    return [{"name": name, "description": by_name[name]["description"], "input_schema": by_name[name]["input_schema"]}
            for name in sorted(names) if name in by_name]


@dataclass
class ToolOutcome:
    content: object
    is_error: bool = False
    reason: str | None = None


class ToolGateway:
    """Runs a tool call for one agent, after the allowlist check. The backend never sees a refused call."""

    def __init__(self, backend: SafetyDesk, investigation_id: str):
        self.backend = backend
        self.investigation_id = investigation_id
        self.refused: list[tuple[str, object]] = []
        self.executed: list[tuple[str, str]] = []

    def call(self, agent: str, allowed: list[str], name: object, arguments: object) -> ToolOutcome:
        """Refuse (is_error, reason "tool_not_allowed") unless `name` is exactly in the agent's allowlist; run
        the backend method of that name otherwise. For open_safety_query, compute the idempotency key here
        and return {"query_id", "status"} with a status the model cannot misread on a replay. Then check the
        arguments against the tool's `input_schema` in the catalog (required, enum, string types, no extra key,
        a bounded length): refuse with reason "invalid_arguments" before the backend runs."""
        raise NotImplementedError("TODO lab 3 steps 2 and 4: allowlist first, then the backend")


# --- 2. Skill or MCP ---


@dataclass
class Integration:
    resource: str
    kind: str | None  # "skill" | "prompt" | "mcp" | None
    feature: str | None = None
    reasons: list[str] = field(default_factory=list)


def integration_for(resource: object, arrangement: object) -> Integration:
    """Know-how that does not change per request is a Skill (or a cached prompt block where agent_skills is not
    covered); live data and side effects go through MCP. A resource nobody described: unknown_resource."""
    raise NotImplementedError("TODO lab 3 step 2: Skill or MCP, and the arrangement")


# --- 3. Authorization URLs (SSRF) ---


@dataclass(frozen=True)
class UrlCheck:
    """`addresses`: the IP addresses that were judged; `url`: the NFKC text that was judged. Fetch that, not the input."""
    ok: bool
    reason: str | None = None
    host: str | None = None
    addresses: tuple[str, ...] = ()
    url: str | None = None


Resolver = Callable[[str], list[str]]


def _system_resolver(host: str) -> list[str]:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)})


def is_public_address(address) -> bool:
    """True only for a globally routable address: not loopback, private, link-local, site-local (fec0::/10),
    multicast, reserved, unspecified, nor a tunnel (6to4, Teredo) or NAT64 form of a private IPv4 address."""
    raise NotImplementedError("TODO lab 3 step 3: which addresses may an OAuth endpoint have")


def validate_authorization_url(url: object, resolve: Resolver | None = _system_resolver) -> UrlCheck:
    """May the MCP client fetch or open this OAuth URL? Reasons: url_scheme, url_userinfo, url_private_address,
    url_unparsable, url_unresolved. `resolve` maps a host name to its addresses (tests pass a fake one)."""
    raise NotImplementedError("TODO lab 3 step 3: https, a public address in every notation, or nothing")


# --- 4. Consent per client ---


@dataclass(frozen=True)
class ConsentDecision:
    allowed: bool
    reason: str | None = None


class ConsentStore:
    """The MCP proxy's own consent registry: per user, client_id, exact redirect_uri, and scopes."""

    def __init__(self) -> None:
        self.registered: dict[str, str] = {}  # client_id -> redirect_uri, exactly as registered
        self.granted: dict[tuple[str, str, str], frozenset[str]] = {}

    def register(self, client_id: str, redirect_uri: str) -> None:
        raise NotImplementedError("TODO lab 3 step 3: remember the client's redirect URI exactly")

    def grant(self, user: str, client_id: str, redirect_uri: str, scopes: list[str]) -> None:
        raise NotImplementedError("TODO lab 3 step 3: store the consent the user gave, to that client only")

    def check(self, user: object, client_id: object, redirect_uri: object, scopes: object) -> ConsentDecision:
        raise NotImplementedError("TODO lab 3 step 3: consent_missing, redirect_uri_mismatch, or allowed")
