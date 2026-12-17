"""Claude Code settings for 320 developers: which file wins, what a repository cannot impose, what managed
settings must hold.

The pilot team committed `"defaultMode": "auto"` to the project's `.claude/settings.json`. It "worked" on the pilot
machines; on every other machine the session started in `default`. Find out why in the settings page
(https://code.claude.com/docs/en/settings), then write the resolution Claude Code applies.

    rule (settings, permissions and settings-reference pages)                       reason
    -----------------------------------------------------------------------------   -------------------------------
    precedence, highest first: managed, cli (--settings), local, project, user;
    a scalar key comes from the highest scope that sets it; lists merge
    permission rules are read deny, then ask, then allow: the first match wins,     denied_by:<scope>
    from whatever scope                                                             asked_by:<scope>, allowed_by:<scope>
    project or local: defaultMode auto or bypassPermissions, denyInsteadOfPrompting,  repo_cannot_impose:<key>
    and the managed-only keys are ignored
    user or cli: the managed-only keys are ignored                                  managed_only:<key>
    an untrusted folder (claude -p never asks): project allow rules and              awaiting_trust:<key>
    additionalDirectories wait; deny and ask apply at once
    allowManagedPermissionRulesOnly (managed): only managed rules count
    allowManagedHooksOnly (managed): only managed hooks run
    --bare: no hook runs, from any file; permission rules and the project's `env` still apply
    --setting-sources (`sources`): the user, project and local files left out are not read at all
    a file, key or value nobody can read                                            settings_malformed:<scope>[:<key>]

The README lists the path-rule forms (`//abs`, `~/`, `/`, `./`, a bare `dir/**`) and the tools each rule covers.
"""

from dataclasses import dataclass, field

from .config import Config

SCOPES = ("managed", "cli", "local", "project", "user")  # highest precedence first
MODES = {"default", "acceptEdits", "plan", "auto", "dontAsk", "bypassPermissions", "manual"}
MANAGED_ONLY = {"allowManagedHooksOnly", "allowManagedPermissionRulesOnly", "allowManagedMcpServersOnly",
                "strictKnownMarketplaces"}
GUARDED_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Grep", "Glob", "Bash", "PowerShell")


@dataclass(frozen=True)
class Rule:
    kind: str  # deny, ask or allow
    rule: str
    scope: str


@dataclass
class Effective:
    values: dict[str, tuple[object, str]] = field(default_factory=dict)  # dotted key -> (value, scope)
    rules: list[Rule] = field(default_factory=list)
    hooks: list[tuple[str, dict, str]] = field(default_factory=list)  # (event, matcher group, scope)
    reasons: list[str] = field(default_factory=list)

    def get(self, key: str, default: object = None) -> object:
        return self.values.get(key, (default, None))[0]

    @property
    def mode(self) -> str:
        return self.get("permissions.defaultMode", "default")


@dataclass(frozen=True)
class RuleDecision:
    outcome: str  # deny, ask, allow, or mode (no rule matched: the permission mode decides)
    rule: str | None = None
    scope: str | None = None

    @property
    def reason(self) -> str | None:
        return None if self.scope is None else \
            {"deny": "denied_by", "ask": "asked_by", "allow": "allowed_by"}[self.outcome] + f":{self.scope}"


def resolve(layers: object, trusted: object = True, bare: object = False,
            sources: tuple[str, ...] = ("user", "project", "local")) -> Effective:
    raise NotImplementedError("TODO lab 7 step 1: merge the five scopes into the settings a session really runs with")


def decide(effective: Effective, tool: str, target: str | None = None, project_dir: str = "/work/safety-desk") \
        -> RuleDecision:
    raise NotImplementedError("TODO lab 7 step 1: deny, then ask, then allow; the first matching rule decides")


def check_managed(settings: object, config: Config | None = None) -> list[str]:
    raise NotImplementedError("TODO lab 7 step 2: what the managed file must hold for the PHI rule to survive")
