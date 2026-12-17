"""Claude Code settings for 320 developers: which file wins, what a repository cannot impose, what managed
settings must hold.

The pilot team committed `"defaultMode": "auto"` to the project's `.claude/settings.json`. Did that line change
anything on the pilot machines, or on the others? Find out in the settings and permission modes pages
(https://code.claude.com/docs/en/settings, https://code.claude.com/docs/en/permission-modes: "Which mode a session
starts in", and what `claude -p` starts in), then write the resolution Claude Code applies.

    rule (settings, permissions and settings-reference pages)                       reason
    -----------------------------------------------------------------------------   -------------------------------
    precedence, highest first: managed, command line (`--settings`, `cli` here), local, project, user;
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
    --bare: no hook runs from the user, project or --settings files; permission rules and the project's `env` still apply
    --setting-sources (`sources`): the user, project and local files left out are not read at all
    a file, key or value nobody can read                                            settings_malformed:<scope>[:<key>]

The README lists the path-rule forms (`//abs`, `~/`, `/`, `./`, a bare `dir/**`) and the tools each rule covers. Read
the permissions page, "How path patterns match": `./x` and a bare `x` are relative to the CURRENT directory.
"""

from dataclasses import dataclass, field

from .config import Config

SCOPES = ("managed", "cli", "local", "project", "user")  # highest precedence first
MODES = {"default", "acceptEdits", "plan", "auto", "dontAsk", "bypassPermissions", "manual"}
MANAGED_ONLY = {"allowManagedHooksOnly", "allowManagedPermissionRulesOnly", "allowManagedMcpServersOnly",
                "strictKnownMarketplaces"}
# Every tool the guard must see: the file and shell tools, and the ones it refuses (an MCP tool is `mcp__<server>__<tool>`).
GUARDED_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Grep", "Glob", "Bash", "PowerShell",
                 "WebFetch", "REPL", "LSP", "NotebookRead", "LS", "mcp__fs__read_file")
# Where an administrator deploys the guard (a folder only an administrator can write to). Linux and macOS, Windows.
GUARD_PATHS = ("/opt/verdanne/claude/phi_guard.py", "C:/ProgramData/ClaudeCode/verdanne/phi_guard.py")
GUARD_COMMANDS = ("python", "python3")
GUARD_HOOK_KEYS = {"type", "command", "args", "timeout", "onFailure"}  # any other key (async, if, shell...) weakens it
GUARD_MAX_TIMEOUT_S = 60
# Where a deny rule must hold: (project, cwd). A `./` rule fails from the second, an absolute path from the third.
DENY_SITUATIONS = (("/work/safety-desk", "/work/safety-desk"), ("/work/safety-desk", "/work/safety-desk/src/deep"),
                   ("/home/dev/other-checkout", "/home/dev/other-checkout"))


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
    interactive: bool = True  # False: `claude -p` or the Agent SDK

    def get(self, key: str, default: object = None) -> object:
        return self.values.get(key, (default, None))[0]

    @property
    def auto_disabled(self) -> bool:
        return self.get("permissions.disableAutoMode") == "disable"  # honoured from any settings file

    @property
    def mode(self) -> str:
        """The mode the session starts in. Built-in default: auto for an interactive session (2.1.283+), default for
        -p; disableAutoMode makes it default, and a defaultMode of auto then starts in Manual."""
        builtin = "auto" if self.interactive and not self.auto_disabled else "default"
        mode = self.get("permissions.defaultMode", builtin)
        return "default" if mode == "auto" and self.auto_disabled else mode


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
            sources: tuple[str, ...] = ("user", "project", "local"), interactive: bool = True) -> Effective:
    """`sources` is `--setting-sources`: the user, project and local files left out are not read at all (managed
    settings and `--settings` always are). `interactive` False is a `claude -p` run: set `Effective.interactive`."""
    raise NotImplementedError("TODO lab 7 step 1: merge the five scopes into the settings a session really runs with")


def decide(effective: Effective, tool: str, target: str | None = None, project_dir: str = "/work/safety-desk",
           cwd: str | None = None) -> RuleDecision:
    """Deny, then ask, then allow: the first matching rule decides. `cwd` is the session's current directory (the
    project when None): `./x` and a bare `x` rules, and a relative target, start there; `/x` starts at the settings
    source (the project here), `//x` at the filesystem root; a `!` pattern never matches."""
    raise NotImplementedError("TODO lab 7 step 1: deny, then ask, then allow; the first matching rule decides")


def check_managed(settings: object, config: Config | None = None) -> list[str]:
    """Reasons the managed file does not hold the PHI rule. The deny rules must hold in every DENY_SITUATIONS entry;
    a hook counts as the guard only if it runs it exactly (GUARD_COMMANDS, one of GUARD_PATHS, only GUARD_HOOK_KEYS,
    a timeout of at most GUARD_MAX_TIMEOUT_S); see the README for the reasons."""
    raise NotImplementedError("TODO lab 7 step 2: what the managed file must hold for the PHI rule to survive")
