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


def _policy(container: dict, where: str, reasons: list[str]) -> str | None:
    """The policy a dict sets, None when it sets none. Exact spelling only: `Always_Ask` is not `always_ask`."""
    if "permission_policy" not in container:
        return None
    policy = container["permission_policy"]
    if isinstance(policy, dict) and set(policy) == {"type"} and policy["type"] in POLICIES:
        return policy["type"]
    reasons.append(f"config_malformed:permission_policy:{where}")
    return UNREADABLE


def _enabled(container: dict, where: str, reasons: list[str]) -> bool | None:
    if "enabled" not in container:
        return None
    if isinstance(container["enabled"], bool):
        return container["enabled"]
    reasons.append(f"config_malformed:enabled:{where}")
    return True  # fail closed: a tool nobody can tell is off is counted as on


def _toolset(entry: dict, kind: str, names: list[str], prefix: str, effective: Effective) -> None:
    reasons = effective.reasons
    default_config = entry.get("default_config", {})
    if not isinstance(default_config, dict) or not set(default_config) <= DEFAULT_CONFIG_KEYS:
        reasons.append(f"config_malformed:default_config:{prefix or kind}")
        default_config = {}
    default_policy = _policy(default_config, f"{prefix or kind}default", reasons) or DEFAULTS[kind]
    default_enabled = _enabled(default_config, f"{prefix or kind}default", reasons)
    default_enabled = True if default_enabled is None else default_enabled
    configs = entry.get("configs", [])
    if not isinstance(configs, list):
        reasons.append(f"config_malformed:configs:{prefix or kind}")
        configs = []
    by_name: dict[str, dict] = {}
    for item in configs:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not set(item) <= CONFIG_KEYS[kind]:
            reasons.append(f"config_malformed:configs_entry:{prefix or kind}{item!r}"[:200])
            continue
        if item["name"] in by_name:
            reasons.append(f"config_malformed:duplicate_config:{prefix}{item['name']}")
        by_name[item["name"]] = item
    for name in [*names, *[n for n in by_name if n not in names]]:
        item = by_name.get(name, {})
        enabled = _enabled(item, prefix + name, reasons)
        if enabled is False or (enabled is None and not default_enabled):
            continue
        effective.policies[prefix + name] = _policy(item, prefix + name, reasons) or default_policy
    if kind == "mcp_toolset" and default_enabled:
        effective.policies[prefix + "*"] = default_policy  # tools the server adds later get the default


def effective_policy(agent_config: object, session: object = None) -> Effective:
    """Tool -> policy that applies. With a session, what that session runs: its own snapshot, not the agent's
    latest version. Agent tools are bare (`bash`), MCP tools `<server>.<tool>`, custom tools bare."""
    effective = Effective()
    reasons = effective.reasons
    config = agent_config
    if session is not None:
        config = session.get("agent") if isinstance(session, dict) else None
        if isinstance(config, dict) and isinstance(agent_config, dict) and "id" in agent_config \
                and config.get("id") != agent_config.get("id"):
            reasons.append("config_malformed:session_of_another_agent")
    if not isinstance(config, dict):
        return Effective({}, ["config_malformed:config"])
    catalog = data.tool_catalog()
    tools, servers = config.get("tools"), config.get("mcp_servers", [])
    if not isinstance(tools, list) or not isinstance(servers, list):
        return Effective({}, ["config_malformed:tools"])
    declared: list[str] = []
    for server in servers:
        if not isinstance(server, dict) or server.get("type") != "url" or not isinstance(server.get("name"), str):
            reasons.append("config_malformed:mcp_server")
            continue
        if server["name"] in declared:
            reasons.append(f"config_malformed:duplicate_server:{server['name']}")
        declared.append(server["name"])
    referenced: list[str] = []
    builtins = list(catalog["agent_toolset"]["tools"])
    for index, entry in enumerate(tools):
        kind = entry.get("type") if isinstance(entry, dict) else None
        if kind not in TOOLSET_KEYS:
            reasons.append(f"config_malformed:tool_type:{index}:{kind!r}")
            continue
        if not set(entry) <= TOOLSET_KEYS[kind]:
            reasons.append(f"config_malformed:unknown_key:{index}:{sorted(set(entry) - TOOLSET_KEYS[kind])}")
        if kind == AGENT_TOOLSET:
            if AGENT_TOOLSET in [r for r in referenced]:
                reasons.append("config_malformed:duplicate_toolset:agent")
            referenced.append(AGENT_TOOLSET)
            _toolset(entry, kind, builtins, "", effective)
        elif kind == "mcp_toolset":
            server = entry.get("mcp_server_name")
            if not isinstance(server, str) or server not in declared:
                reasons.append(f"config_malformed:dangling_toolset:{server!r}")
                continue
            if server in referenced:
                reasons.append(f"config_malformed:duplicate_toolset:{server}")
            referenced.append(server)
            known = list(catalog["mcp_servers"].get(server, {}).get("tools", {}))
            _toolset(entry, kind, known, f"{server}.", effective)
        else:
            name = entry.get("name")
            if (not isinstance(name, str) or not name or name in builtins or name.startswith(("mcp__", "ant__"))
                    or "." in name):  # a dot reads as `<server>.<tool>`: it would be linted as a read tool
                reasons.append(f"config_malformed:custom_name:{name!r}")
                continue
            if name in effective.policies:
                reasons.append(f"config_malformed:duplicate_tool:{name}")
            effective.policies[name] = _policy(entry, name, reasons) or DEFAULTS["custom"]
    for server in declared:
        if server not in referenced:
            reasons.append(f"config_malformed:unreferenced_server:{server}")
    return effective


def effect_of(tool: str) -> str:
    """read | write | irreversible; a tool nobody catalogued, and a server's future tools, count as irreversible."""
    catalog = data.tool_catalog()
    if "." in tool:
        server, _, name = tool.partition(".")
        return catalog["mcp_servers"].get(server, {}).get("tools", {}).get(name, "irreversible")
    return catalog["agent_toolset"]["tools"].get(tool) or catalog["custom_tools"].get(tool, "irreversible")


def lint(agent_config: object, session: object = None, config: Config | None = None) -> list[str]:
    """Empty when every irreversible tool waits for a person. Malformed configs fail."""
    config = config or Config()
    effective = effective_policy(agent_config, session)
    reasons = list(effective.reasons)
    for tool, policy in effective.policies.items():
        if effect_of(tool) == "irreversible" and policy != config.irreversible_policy:
            reasons.append(f"irreversible_needs_always_ask:{tool}")
    return list(dict.fromkeys(reasons))


def latest_version(agent: dict) -> dict:
    versions = [v for v in agent.get("versions", []) if isinstance(v, dict) and isinstance(v.get("version"), int)]
    if not versions:
        raise ValueError("agent_has_no_version")
    return max(versions, key=lambda version: version["version"])


def check_session(agent: dict, session: object) -> list[str]:
    """session_stale:<id> when a session that can still run does not run the agent's latest tools. A session whose
    status nobody can read is treated as running."""
    if not isinstance(session, dict):
        return ["session_stale:?"]
    if session.get("status") == "terminated":
        return []
    # Compare what runs, not the version number: a session updated by hand keeps its old number.
    ours = effective_policy(latest_version(agent))
    theirs = effective_policy(agent, session)
    if ours.policies != theirs.policies or theirs.reasons:
        return [f"session_stale:{session.get('id')}"]
    return []


def session_update(agent_version: dict, session: dict) -> dict:
    """The body of a session update that gives the session the agent's tools. Only an idle session can be updated
    (send user.interrupt first); every custom tool must carry its policy, or it goes back to always_allow."""
    if not isinstance(session, dict) or session.get("status") != "idle":
        raise ValueError("session_not_idle")
    tools = copy.deepcopy(agent_version["tools"])
    for tool in tools:
        if isinstance(tool, dict) and tool.get("type") == "custom" and "permission_policy" not in tool:
            raise ValueError(f"custom_tool_policy_missing:{tool.get('name')}")
    return {"agent": {"tools": tools, "mcp_servers": copy.deepcopy(agent_version.get("mcp_servers", []))}}
