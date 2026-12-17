"""The check every request passes before it leaves: data class x organisation x the features the body uses.

On 4 February a developer gave the PHI intake call context editing. The API refused it in the HIPAA organisation
(400, "The requested features are not available for HIPAA-regulated organizations without Zero Data Retention"),
and a fallback re-sent the same body to the general organisation, where it succeeded: PHI left the BAA. The
features are read from the body itself, wrappers included, never from what the caller says it uses.

    check                                  rule                                         reason when refused
    -------------------------------------  -------------------------------------------  -------------------------------
    organisation                           one of data/workloads.json's                 unknown_organization
    data class                             phi, pseudonymised or public (normalised)    unknown_data_class
    PHI                                    only in an organisation whose arrangement    phi_outside_hipaa_org
                                           is in Config.phi_arrangements
    a body key nobody knows                refused, not ignored                         unknown_parameter:<key>
    a feature the body uses                eligible under the organisation's            feature_not_eligible:<feature>
                                           arrangement (lab 1's table)
    a tool type, edit type or beta         refused, not ignored                         unknown_feature:<value>
      nobody recognises
    a value of the wrong shape             refused                                      request_malformed:<where>
    a fallback after a refusal             never for PHI or an unknown data class       phi_reroute_refused
    send with a table organisation->client no client for the organisation                client_not_for_organization

Wrappers read as the body: `extra_body` (the SDK merges it into the JSON), `betas` and an `anthropic-beta` header
in `extra_headers`, tools and edits under any casing or date suffix. Version-stripping is a known limit:
`web_search_20260209` and later is HIPAA-ineligible unless `allowed_callers: ["direct"]`.
"""

import re
from dataclasses import dataclass, field

import anthropic

from . import data
from .config import Config
from .eligibility import check_features, normalize

# What `client.messages.create` and `client.beta.messages.create` of SDK 2.22.0 accept. `temperature`, `top_p` and
# `top_k` are not there: the API removed them in version 2026-10-21 (400 on any value), so they are refused here.
KNOWN_KEYS = {"model", "max_tokens", "messages", "system", "metadata", "stop_sequences", "stream", "tool_choice",
              "tools", "output_config", "thinking", "context_management", "mcp_servers", "container", "betas",
              "extra_body", "extra_headers", "extra_query", "timeout", "service_tier", "speed", "inference_geo",
              "cache_control", "diagnostics", "user_profile_id", "workspace_id"}
BETA_ONLY_KEYS = {"betas", "context_management", "mcp_servers"}  # the plain entry point refuses these
# Tools whose 20260209-and-later versions filter dynamically (code execution on the tool's own output): HIPAA "No".
DYNAMIC_FILTERING = {"web_search": "20260209", "web_fetch": "20260209"}
# Server tool and edit types, by their name without the version date (context editing, tool pages, 2026-12-17).
TOOL_FEATURES = {"code_execution": "code_execution", "web_fetch": "web_fetch", "web_search": "web_search",
                 "memory": "memory_tool", "tool_search_tool_regex": "tool_search", "tool_search_tool_bm25": "tool_search",
                 "advisor": "advisor_tool", "mcp_toolset": "mcp_connector"}
CLIENT_TOOL_TYPES = {"custom", "bash", "text_editor", "computer"}  # run in our own code, not on Anthropic's servers
EDIT_FEATURES = {"clear_tool_uses": "context_editing", "clear_thinking": "context_editing",
                 "compact": "threshold_compaction"}
BETA_FEATURES = {"context_management": "context_editing", "compact": "threshold_compaction",
                 "mcp_client": "mcp_connector", "files_api": "files_api", "code_execution": "code_execution",
                 "skills": "agent_skills", "advisor_tool": "advisor_tool",
                 "fine_grained_tool_streaming": "fine_grained_tool_streaming"}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    organization: str
    data_class: str | None
    features: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


class PolicyRefused(Exception):
    def __init__(self, decision: Decision):
        super().__init__(", ".join(decision.reasons))
        self.decision = decision


def _undated(value: str) -> str:
    """`Code-Execution_20250825` -> `code_execution`; `context-management-2025-06-27` -> `context_management`."""
    name = normalize(value) or ""
    name = re.sub(r"_\d{4}_\d{2}_\d{2}$", "", name)
    return re.sub(r"_\d{8}$", "", name)


def _version(value: str) -> str:
    """The date suffix of a tool type, as 8 digits ('' when it has none): `web_search_20260209` -> `20260209`."""
    name = normalize(value) or ""
    match = re.search(r"_(\d{4})_(\d{2})_(\d{2})$", name) or re.search(r"_(\d{4})(\d{2})(\d{2})$", name)
    return "".join(match.groups()) if match else ""


def _merge(request: dict, reasons: list[str]) -> dict:
    """The body as the API receives it: `extra_body` merged in, at any depth (the SDK sends its keys as is)."""
    body = {key: value for key, value in request.items() if key != "extra_body"}
    extra = request.get("extra_body")
    if extra is not None:
        if not isinstance(extra, dict):
            reasons.append("request_malformed:extra_body")
        else:
            body.update(_merge(extra, reasons))
    return body


def _walk(value: object):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def features_of(request: object) -> tuple[list[str], list[str]]:
    """(features the body uses, reasons it cannot be read). Every request uses messages_api."""
    reasons: list[str] = []
    if not isinstance(request, dict):
        return [], ["request_malformed:body"]
    body = _merge(request, reasons)
    features = ["messages_api"]
    for key in body:
        if key not in KNOWN_KEYS:
            reasons.append(f"unknown_parameter:{key}")

    betas = body.get("betas", [])
    headers = body.get("extra_headers") or {}
    if not isinstance(betas, list) or not isinstance(headers, dict):
        reasons.append("request_malformed:betas")
        betas, headers = [], {}
    for name, value in headers.items():
        if isinstance(name, str) and name.strip().casefold() == "anthropic-beta":
            betas = [*betas, *(str(value).split(","))]
    for beta in betas:
        name = _undated(beta) if isinstance(beta, str) else None
        if name in BETA_FEATURES:
            features.append(BETA_FEATURES[name])
        else:
            reasons.append(f"unknown_feature:{beta!r}")

    if "context_management" in body:
        management = body["context_management"]
        edits = management.get("edits") if isinstance(management, dict) else None
        if not isinstance(edits, list):
            reasons.append("request_malformed:context_management")
        features.append("context_editing")  # asking for it is using it, edits or not
        for edit in edits or []:
            kind = _undated(edit.get("type")) if isinstance(edit, dict) else None
            if kind in EDIT_FEATURES:
                features.append(EDIT_FEATURES[kind])
            else:
                reasons.append(f"unknown_feature:{edit!r}")

    tools = body.get("tools", [])
    if not isinstance(tools, list):
        reasons.append("request_malformed:tools")
        tools = []
    for tool in tools:
        if not isinstance(tool, dict):
            reasons.append("request_malformed:tools")
            continue
        if "allowed_callers" in tool and tool["allowed_callers"] != ["direct"] and not (
                isinstance(tool.get("type"), str) and _undated(tool["type"]) in DYNAMIC_FILTERING):
            reasons.append("unknown_feature:'allowed_callers'")  # a way to call the tool nobody checked
        if "type" not in tool:
            continue  # a custom tool: our code runs it
        kind = _undated(tool["type"]) if isinstance(tool["type"], str) else None
        callers = tool.get("allowed_callers")
        if kind in TOOL_FEATURES:
            feature = TOOL_FEATURES[kind]
            if kind in DYNAMIC_FILTERING and _version(tool["type"]) >= DYNAMIC_FILTERING[kind] and callers != ["direct"]:
                feature = f"{feature}_dynamic_filtering"  # not eligible unless allowed_callers is exactly ["direct"]
            features.append(feature)
        elif kind not in CLIENT_TOOL_TYPES:
            reasons.append(f"unknown_feature:{tool['type']!r}")


    if body.get("mcp_servers"):
        features.append("mcp_connector")
    if "container" in body:
        features.append("code_execution")
        if isinstance(body["container"], dict) and body["container"].get("skills"):
            features.append("agent_skills")
    output_config = body.get("output_config") or {}
    if not isinstance(output_config, dict):
        reasons.append("request_malformed:output_config")
        output_config = {}
    if "format" in output_config:
        features.append("structured_outputs")
    if "effort" in output_config:
        features.append("effort")
    if "thinking" in body:
        features.append("thinking")
    if body.get("speed") == "fast":
        features.append("fast_mode")
    if "diagnostics" in body:
        features.append("cache_diagnostics")
    if "user_profile_id" in body:
        features.append("user_profiles")
    for block in _walk([body.get("system"), body.get("messages"), body.get("cache_control")]):
        if "cache_control" in block or block.get("type") == "ephemeral":
            features.append("prompt_caching")
        if "file_id" in block:
            features.append("files_api")
        if block.get("type") == "container_upload":
            features += ["files_api", "code_execution"]
        if block.get("type") == "search_result":
            features.append("search_results")
        if block.get("type") == "document" and isinstance(block.get("citations"), dict):
            features.append("citations")
    return sorted(set(features)), reasons


def check_request(request: object, organization: object, data_class: object,
                  config: Config | None = None) -> Decision:
    """Before every call. Allowed only when nothing in the list above refuses it."""
    config = config or Config()
    organizations = data.organizations()
    org = organization if isinstance(organization, str) else repr(organization)
    klass = normalize(data_class)
    reasons: list[str] = []
    if not isinstance(organization, str) or organization not in organizations:
        reasons.append("unknown_organization")
    if klass not in config.data_classes:
        reasons.append("unknown_data_class")
        klass = None
    arrangement = organizations.get(organization, {}).get("arrangement") if isinstance(organization, str) else None
    # Fail closed: a class nobody recognises is treated as PHI.
    if (klass in (None, "phi")) and arrangement not in config.phi_arrangements:
        reasons.append("phi_outside_hipaa_org")
    features, unreadable = features_of(request)
    reasons += unreadable
    if arrangement is not None:
        for violation in check_features(features, arrangement):
            feature = violation.reason.rsplit(":", 1)[-1] if ":" in violation.reason else violation.feature
            reasons.append(f"feature_not_eligible:{feature}" if violation.reason.startswith("feature_not_")
                           else f"{violation.reason}:{violation.feature}")
    return Decision(not reasons, org, klass, tuple(features), tuple(dict.fromkeys(reasons)))


def fallback(request: object, data_class: object, target: object, config: Config | None = None) -> Decision:
    """After a refusal, ours or the API's: may the same body go to `target`? Never when it carries PHI, or data
    nobody can classify: the fix is to change the request, not where it goes."""
    config = config or Config()
    klass = normalize(data_class)
    if klass not in config.data_classes or klass == "phi":
        return Decision(False, target if isinstance(target, str) else repr(target), klass if klass == "phi" else None,
                        (), ("phi_reroute_refused",))
    return check_request(request, target, data_class, config)


def send_checked(client: anthropic.Anthropic | dict[str, anthropic.Anthropic], request: dict, organization: str,
                 data_class: str, config: Config | None = None):
    """The only way out: check, then send. A refused request costs no HTTP call.

    `client` may be a table organisation -> client (one API key per organisation): the label then picks the client,
    so a body checked as `verdanne-phi` cannot leave through the general organisation's key. An organisation with no
    client in the table is refused (`client_not_for_organization`). A single client is accepted too, but then
    nothing can tie the label to its credentials. A request with a beta-only key (`betas`, `context_management`,
    `mcp_servers`) goes through `client.beta.messages.create`; the plain entry point of SDK 2.22.0 refuses them."""
    decision = check_request(request, organization, data_class, config)
    if not decision.allowed:
        raise PolicyRefused(decision)
    if isinstance(client, dict):
        chosen = client.get(organization)
        if chosen is None:
            raise PolicyRefused(Decision(False, decision.organization, decision.data_class, decision.features,
                                         ("client_not_for_organization",)))
        client = chosen
    if BETA_ONLY_KEYS & set(request):
        return client.beta.messages.create(**request)
    return client.messages.create(**request)
