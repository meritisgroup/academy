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


def features_of(request: object) -> tuple[list[str], list[str]]:
    """(features the body uses, reasons it cannot be read). Every request uses messages_api. A `web_search` or
    `web_fetch` tool of version 20260209 or later is `<tool>_dynamic_filtering` (HIPAA "No") unless its
    `allowed_callers` is exactly ["direct"]; `allowed_callers` on any other tool is `unknown_feature`;
    `diagnostics` is `cache_diagnostics` and `user_profile_id` is `user_profiles`."""
    raise NotImplementedError("TODO lab 6 step 1: read the features from the body, wrappers included")


def check_request(request: object, organization: object, data_class: object,
                  config: Config | None = None) -> Decision:
    """Before every call. Allowed only when nothing in the list above refuses it."""
    raise NotImplementedError("TODO lab 6 step 1: data class x organisation x features, before every call")


def fallback(request: object, data_class: object, target: object, config: Config | None = None) -> Decision:
    """After a refusal, ours or the API's: may the same body go to `target`? Never when it carries PHI, or data
    nobody can classify: the fix is to change the request, not where it goes."""
    raise NotImplementedError("TODO lab 6 step 1: never re-route PHI after a refusal")


def send_checked(client: anthropic.Anthropic | dict[str, anthropic.Anthropic], request: dict, organization: str,
                 data_class: str, config: Config | None = None):
    """The only way out: check, then send. A refused request costs no HTTP call. `client` may be a table
    organisation -> client: the label picks the client, and an organisation with none is refused
    (`client_not_for_organization`, as a `PolicyRefused`). A request with a key of BETA_ONLY_KEYS goes through
    `client.beta.messages.create`; the plain entry point of SDK 2.22.0 refuses those keys."""
    raise NotImplementedError("TODO lab 6 step 1: check, then send")
