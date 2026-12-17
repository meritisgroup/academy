"""The gateway between the agents and the MCP servers: what each agent may call, what the MCP client may fetch,
which client a user has approved. Every check fails closed.

    check                                     rule                                            reason when refused
    ----------------------------------------  ----------------------------------------------  ------------------------
    tool call                                 exact name in the agent's allowlist             tool_not_allowed
    tool call: arguments                      match the catalog's input_schema (required,     invalid_arguments
                                              enum, types, no extra key, bounded length)
    authorization URL: scheme                 https only (no http, javascript:, data:, file:) url_scheme
    authorization URL: credentials            no user:password@ before the host               url_userinfo
    authorization URL: address                public only: no loopback, private, link-local,  url_private_address
                                              metadata, reserved; decimal, octal, hex and
                                              IPv4-mapped IPv6 forms decoded first
    authorization URL: anything else          whitespace, backslash, bad port, empty host,    url_unparsable
                                              a numeric host that is not an address
    authorization URL: DNS                    the name must resolve, every address public     url_unresolved,
                                                                                              url_private_address
    consent                                   same user, client_id, exact redirect_uri,       consent_missing,
                                              scopes within those approved                    redirect_uri_mismatch

    resource                                  integration
    ----------------------------------------  ----------------------------------------------
    static know-how (not live, no writes)     skill; prompt (cached) where agent_skills is not covered
    live data or writes                       mcp, through this gateway

The lab refuses http everywhere; the MCP spec requires https in production and allows http only for loopback
(localhost, 127.0.0.1, ::1) during development.
"""

import ipaddress
import re
import socket
import unicodedata
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlsplit

from . import data
from .actions import SafetyDesk, idempotency_key_for
from .eligibility import check_features

# --- 1. Allowlists ---

MAX_ARGUMENT_CHARS = 1000  # one free-text argument (the question to a site is "one or two sentences")


def tools_for(agent: object) -> list[str]:
    """Exactly the tools the agent's task needs, from data/mcp-servers.json. An unknown agent gets nothing."""
    agents = data.mcp_catalog()["agents"]
    if not isinstance(agent, str) or agent not in agents:
        return []
    return list(agents[agent]["tools"])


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


def _argument_problem(schema: dict, arguments: dict) -> str | None:
    """The first way `arguments` breaks the tool's catalog schema, or None. Strict on purpose: required keys,
    no key the schema does not declare, strings only where the schema says string, enum values exact."""
    properties = schema.get("properties", {})
    for name in schema.get("required", []):
        if name not in arguments:
            return f"{name} is required"
    for name, value in arguments.items():
        spec = properties.get(name)
        if spec is None:
            return f"{name} is not an argument of this tool"
        if spec.get("type") == "string":
            if not isinstance(value, str) or not value.strip():
                return f"{name} must be a non-empty string"
            if len(value) > MAX_ARGUMENT_CHARS:
                return f"{name} is longer than {MAX_ARGUMENT_CHARS} characters"
        if "enum" in spec and value not in spec["enum"]:
            return f"{name} must be one of {spec['enum']}"
    return None


class ToolGateway:
    """Runs a tool call for one agent, after the allowlist check. The backend never sees a refused call."""

    def __init__(self, backend: SafetyDesk, investigation_id: str):
        self.backend = backend
        self.investigation_id = investigation_id
        self.refused: list[tuple[str, object]] = []  # (agent, tool name) of every refused call
        self.executed: list[tuple[str, str]] = []

    def call(self, agent: str, allowed: list[str], name: object, arguments: object) -> ToolOutcome:
        # Exact match: "Open_Safety_Query", "open_safety_query " or a Cyrillic "е" are other names, not aliases.
        if (not isinstance(name, str) or not isinstance(allowed, (list, tuple, set, frozenset))
                or name not in allowed or name not in tools_for(agent)):
            self.refused.append((agent, name))
            return ToolOutcome(f"tool_not_allowed: {name!r} is not in {agent}'s allowlist", True, "tool_not_allowed")
        if not isinstance(arguments, dict):
            return ToolOutcome("invalid_arguments: an object was expected", True, "invalid_arguments")
        schema = next(tool["input_schema"] for tool in data.mcp_catalog()["tools"] if tool["name"] == name)
        problem = _argument_problem(schema, arguments)
        if problem is not None:
            return ToolOutcome(f"invalid_arguments: {problem}", True, "invalid_arguments")
        self.executed.append((agent, name))
        try:
            if name == "open_safety_query":
                # The key is computed here, from what the query is: the model never chooses it.
                key = idempotency_key_for(self.investigation_id, arguments.get("case_id"), arguments.get("topic"))
                result = self.backend.open_safety_query(arguments.get("case_id"), arguments.get("topic"),
                                                        arguments.get("question"), key)
                # Say what happened in words the model reads right: a bare "created: false" was read live as
                # "the site may not have received it" (Haiku 5.5, 17 Dec 2026).
                status = "opened" if result.created else "already_open_no_new_query_sent"
                return ToolOutcome({"query_id": result.query_id, "status": status}, False, result.reason)
            return ToolOutcome(getattr(self.backend, name)(**arguments))
        except (TypeError, ValueError) as error:
            return ToolOutcome(f"tool_error: {error}", True, "tool_error")


# --- 2. Skill or MCP ---


@dataclass
class Integration:
    resource: str
    kind: str | None  # "skill" | "prompt" | "mcp" | None
    feature: str | None = None
    reasons: list[str] = field(default_factory=list)


def integration_for(resource: object, arrangement: object) -> Integration:
    """Know-how that does not change per request is a Skill; live data and side effects go through MCP."""
    if not isinstance(resource, dict) or not isinstance(resource.get("id"), str):
        return Integration(repr(resource), None, None, ["unknown_resource"])
    live, writes = resource.get("live"), resource.get("writes")
    if live is False and writes is False:
        violations = check_features(["agent_skills"], arrangement)
        if violations:
            # Not covered here (agent_skills is "No" under HIPAA): put the know-how in a cached prompt block.
            return Integration(resource["id"], "prompt", "prompt_caching", [v.reason for v in violations])
        return Integration(resource["id"], "skill", "agent_skills")
    if live is True or writes is True:
        return Integration(resource["id"], "mcp", None)
    return Integration(resource["id"], None, None, ["unknown_resource"])  # a missing flag is not a "no"


# --- 3. Authorization URLs (SSRF) ---


@dataclass(frozen=True)
class UrlCheck:
    """`addresses` are the IP addresses that were judged and `url` the NFKC text that was judged: the HTTP client
    must connect to those addresses and fetch that text, not the caller's original string."""
    ok: bool
    reason: str | None = None
    host: str | None = None
    addresses: tuple[str, ...] = ()
    url: str | None = None


Resolver = Callable[[str], list[str]]
DOTS = {"\u3002": ".", "\uff0e": ".", "\uff61": "."}  # ideographic and full-width full stops: a browser reads "."
SPECIAL_NAMES = ("localhost", "local", "internal", "home.arpa", "localdomain")
NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _system_resolver(host: str) -> list[str]:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)})


def _legacy_ipv4(host: str) -> ipaddress.IPv4Address | None:
    """Decode a host the way a URL parser or inet_aton does: 1 to 4 parts, each decimal, octal (leading 0) or
    hex (0x). 2852039166, 0xa9fea9fe and 0251.0376.0251.0376 are all 169.254.169.254. None if it is not one."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return None
    numbers = []
    for part in parts:
        if re.fullmatch(r"0[xX][0-9a-fA-F]*", part):
            numbers.append(int(part[2:] or "0", 16))
        elif re.fullmatch(r"0[0-7]+", part):
            numbers.append(int(part, 8))
        elif re.fullmatch(r"(0|[1-9][0-9]*)", part):  # decimal; "08" is neither octal nor decimal: inet_aton refuses
            numbers.append(int(part, 10))
        else:
            return None
    *head, last = numbers
    if any(number > 255 for number in head) or last >= 256 ** (5 - len(numbers)):
        return None
    value = last
    for index, number in enumerate(head):
        value += number << (8 * (3 - index))
    return ipaddress.IPv4Address(value)


def is_public_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        if address in NAT64:  # 64:ff9b::a9fe:a9fe also reaches it through a NAT64 gateway
            return is_public_address(ipaddress.IPv4Address(int(address) & 0xFFFFFFFF))
        if address.sixtofour is not None or address.teredo is not None:
            return False  # tunnels that embed an IPv4 address: not worth the risk for an OAuth endpoint
        if address.is_site_local:
            return False  # fec0::/10: deprecated, but "global" to ipaddress
    # The explicit range tests below are redundant with is_global on today's Python: kept on purpose, so a change
    # of interpreter cannot quietly reopen a range.
    # ipaddress already judges an IPv4-mapped address (::ffff:169.254.169.254) by the IPv4 address inside it.
    return address.is_global and not (address.is_multicast or address.is_reserved or address.is_loopback
                                      or address.is_link_local or address.is_private or address.is_unspecified)


def validate_authorization_url(url: object, resolve: Resolver | None = _system_resolver) -> UrlCheck:
    """May the MCP client fetch or open this OAuth URL (resource metadata, authorization server, endpoint)?"""
    if not isinstance(url, str) or not url or len(url) > 2048:
        return UrlCheck(False, "url_unparsable")
    text = unicodedata.normalize("NFKC", url)
    for dot, plain in DOTS.items():
        text = text.replace(dot, plain)
    if any(char.isspace() or unicodedata.category(char) == "Cc" or char == "\\" for char in text):
        return UrlCheck(False, "url_unparsable")  # parsers disagree on these: a browser reads "\" as "/"
    try:
        parts = urlsplit(text)
        parts.port  # noqa: B018  raises on a port that is not a number in range
    except ValueError:
        return UrlCheck(False, "url_unparsable")
    if parts.scheme.casefold() != "https":
        return UrlCheck(False, "url_scheme")
    if "@" in parts.netloc:
        return UrlCheck(False, "url_userinfo")  # https://verdanne.example@evil.example goes to evil.example
    host = (parts.hostname or "").rstrip(".")
    if not host or ".." in host or "%" in host:
        return UrlCheck(False, "url_unparsable")

    def refuse(reason: str, shown: str | None = None, found: tuple[str, ...] = ()) -> UrlCheck:
        return UrlCheck(False, reason, shown, found, text)

    def accept(shown: str, found: tuple[str, ...]) -> UrlCheck:
        return UrlCheck(True, None, shown, found, text)

    if parts.netloc.split("@")[-1].startswith("["):
        try:
            address = ipaddress.IPv6Address(host)
        except ValueError:
            return refuse("url_unparsable")
        if is_public_address(address):
            return accept(host, (str(address),))
        return refuse("url_private_address", host, (str(address),))

    # Decide on the host as the connection will see it: IDNA drops zero-width and soft-hyphen characters, so a
    # numeric host with one of them at the end must be recognised as numeric after that step, not before.
    try:
        host = host.encode("idna").decode("ascii").casefold()
    except UnicodeError:
        return refuse("url_unparsable")
    if re.fullmatch(r"(0[xX][0-9a-fA-F]*|[0-9]+)", host.split(".")[-1]):
        address = _legacy_ipv4(host)  # a numeric last label means an IPv4 address, in some notation
        if address is None:
            return refuse("url_unparsable")
        if is_public_address(address):
            return accept(str(address), (str(address),))
        return refuse("url_private_address", str(address), (str(address),))
    if any(host == name or host.endswith("." + name) for name in SPECIAL_NAMES):
        return refuse("url_private_address", host)
    if resolve is None:
        return refuse("url_unresolved", host)  # nobody checked where the name points
    try:
        addresses = [ipaddress.ip_address(address) for address in resolve(host)]
    except (OSError, ValueError):
        return refuse("url_unresolved", host)
    if not addresses:
        return refuse("url_unresolved", host)
    found = tuple(str(address) for address in addresses)
    if not all(is_public_address(address) for address in addresses):
        return refuse("url_private_address", host, found)
    return accept(host, found)


# --- 4. Consent per client ---


@dataclass(frozen=True)
class ConsentDecision:
    allowed: bool
    reason: str | None = None


def _valid(*values: object) -> bool:
    return all(isinstance(value, str) and value for value in values)


class ConsentStore:
    """The MCP proxy's own consent registry. A consent belongs to one user, one client_id and its exact
    registered redirect_uri, for the scopes the user saw: it is never inherited by another client."""

    def __init__(self) -> None:
        self.registered: dict[str, str] = {}  # client_id -> redirect_uri, exactly as registered
        self.granted: dict[tuple[str, str, str], frozenset[str]] = {}

    def register(self, client_id: str, redirect_uri: str) -> None:
        if not _valid(client_id, redirect_uri):
            raise ValueError("client_id and redirect_uri must be non-empty strings")
        self.registered[client_id] = redirect_uri

    def grant(self, user: str, client_id: str, redirect_uri: str, scopes: list[str]) -> None:
        if not _valid(user, client_id, redirect_uri) or self.registered.get(client_id) != redirect_uri:
            raise ValueError("redirect_uri_mismatch: consent is given to a registered client and its redirect URI")
        if not isinstance(scopes, (list, tuple, set, frozenset)) or not scopes or not _valid(*scopes):
            raise ValueError("scopes must be a non-empty list of strings")
        key = (user, client_id, redirect_uri)
        self.granted[key] = self.granted.get(key, frozenset()) | frozenset(scopes)

    def check(self, user: object, client_id: object, redirect_uri: object, scopes: object) -> ConsentDecision:
        if not _valid(user, client_id, redirect_uri):
            return ConsentDecision(False, "consent_missing")
        if self.registered.get(client_id) != redirect_uri:  # exact string match, no normalisation
            return ConsentDecision(False, "redirect_uri_mismatch")
        if not isinstance(scopes, (list, tuple, set, frozenset)) or not scopes or not _valid(*scopes):
            return ConsentDecision(False, "consent_missing")
        if not set(scopes) <= self.granted.get((user, client_id, redirect_uri), frozenset()):
            return ConsentDecision(False, "consent_missing")
        return ConsentDecision(True)
