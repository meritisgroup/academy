"""Which Managed Agents tool runs without a person, computed the way the platform resolves it, and the linter that
requires a person on every call that cannot be undone.

Resolution, from the permission policies, tools and MCP connector pages (checked 2026-12-17), and observed live the
same day (an agent created and updated through the API: a custom tool sent without `permission_policy` came back
`always_allow`, on create and on update; an MCP toolset without one came back `always_ask`):

    toolset                   default policy   a configs entry          tools it covers
    ------------------------  ---------------  -----------------------  -----------------------------------------
    agent_toolset_20260401    always_allow     overrides one tool       bash, read, write, edit, glob, grep,
                                                                        web_fetch, web_search
    mcp_toolset               always_ask       overrides one tool       every tool the server reports, including
                                                                        the ones it adds later (key `<server>.*`)
    custom                    always_allow     (its own                 itself
                                               permission_policy)

    `enabled: false` removes a tool; `default_config.enabled: false` with `enabled: true` entries is an allowlist.
    `auto` is not a human checkpoint: only `always_ask` makes a person approve each call.

    check                                                       reason
    ----------------------------------------------------------  ----------------------------------------------
    a key, type, policy or value the platform does not define   config_malformed:<where>  (fail closed: a policy
      (misspelt, null, nested toolset, duplicate entry,           nobody can read is not always_ask)
      dangling or unreferenced server, reserved custom name)
    an enabled tool whose effect is irreversible, or unknown,   irreversible_needs_always_ask:<tool>
      and whose policy is not exactly always_ask
    a non-terminated session whose tools differ from the        session_stale:<session>
      agent's latest version (sessions keep the toolset they
      were created with; an agent update reaches new sessions)
"""

import copy
from dataclasses import dataclass, field

from . import data
from .config import Config

AGENT_TOOLSET = "agent_toolset_20260401"
POLICIES = ("always_allow", "always_ask", "auto")
DEFAULTS = {AGENT_TOOLSET: "always_allow", "mcp_toolset": "always_ask", "custom": "always_allow"}
TOOLSET_KEYS = {AGENT_TOOLSET: {"type", "default_config", "configs"},
                "mcp_toolset": {"type", "mcp_server_name", "default_config", "configs"},
                "custom": {"type", "name", "description", "input_schema", "permission_policy"}}
CONFIG_KEYS = {AGENT_TOOLSET: {"name", "enabled", "permission_policy", "type", "allowed_domains", "blocked_domains"},
               "mcp_toolset": {"name", "enabled", "permission_policy"}}  # MCP entries take only these three
DEFAULT_CONFIG_KEYS = {"enabled", "permission_policy"}
UNREADABLE = "unreadable"


@dataclass
class Effective:
    policies: dict[str, str] = field(default_factory=dict)  # tool -> always_allow | always_ask | auto | unreadable
    reasons: list[str] = field(default_factory=list)  # config_malformed:<where>


def effective_policy(agent_config: object, session: object = None) -> Effective:
    """Tool -> policy that applies. With a session, what that session runs: its own snapshot, not the agent's
    latest version. Agent tools are bare (`bash`), MCP tools `<server>.<tool>`, custom tools bare."""
    raise NotImplementedError("TODO lab 6 step 2: resolve each tool's policy as the platform does")


def effect_of(tool: str) -> str:
    """read | write | irreversible; a tool nobody catalogued, and a server's future tools, count as irreversible."""
    raise NotImplementedError("TODO lab 6 step 2: read, write or irreversible, unknown counts as irreversible")


def lint(agent_config: object, session: object = None, config: Config | None = None) -> list[str]:
    """Empty when every irreversible tool waits for a person. Malformed configs fail."""
    raise NotImplementedError("TODO lab 6 step 2: always_ask on every irreversible tool, malformed fails")


def latest_version(agent: dict) -> dict:
    raise NotImplementedError("TODO lab 6 step 2: the agent's highest version")


def check_session(agent: dict, session: object) -> list[str]:
    """session_stale:<id> when a session that can still run does not run the agent's latest tools. A session whose
    status nobody can read is treated as running."""
    raise NotImplementedError("TODO lab 6 step 2: a running session keeps the tools it was created with")


def session_update(agent_version: dict, session: dict) -> dict:
    """The body of a session update that gives the session the agent's tools. Only an idle session can be updated
    (send user.interrupt first); every custom tool must carry its policy, or it goes back to always_allow."""
    raise NotImplementedError("TODO lab 6 step 2: the body that brings a session up to date")
