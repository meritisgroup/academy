"""Claude Code settings for 320 developers: which file wins, what a repository cannot impose, what managed
settings must hold.

The pilot team committed `"defaultMode": "auto"` to the project's `.claude/settings.json`. It "worked" on the pilot
machines because each pilot developer had also set auto in their own user settings; on every other machine the
session started in `default` (seen live, 17 Dec 2026: init event `permissionMode: default`). The settings page says
why: `auto` and `bypassPermissions` "don't take effect from project or local settings".

    rule (settings, permissions and settings-reference pages, 17 Dec 2026)          reason
    -----------------------------------------------------------------------------   -------------------------------
    precedence, highest first: managed, cli (--settings), local, project, user;
    a scalar key comes from the highest scope that sets it; lists merge
    permission rules are read deny, then ask, then allow: the first match wins,     denied_by:<scope>
    from whatever scope (an allow rule never carves an exception out of a deny)     asked_by:<scope>, allowed_by:<scope>
    project or local: defaultMode auto or bypassPermissions, denyInsteadOfPrompting,  repo_cannot_impose:<key>
    and the managed-only keys are ignored
    user or cli: the managed-only keys are ignored                                  managed_only:<key>
    an untrusted folder (claude -p never asks): project allow rules and              awaiting_trust:<key>
    additionalDirectories wait; deny and ask apply at once
    allowManagedPermissionRulesOnly (managed): only managed rules count
    allowManagedHooksOnly (managed): only managed hooks run
    --bare: no hook runs, from any file; permission rules and the project's `env` still apply (seen live)
    --setting-sources user: the project and local files are not read at all
    a file, key or value nobody can read                                            settings_malformed:<scope>[:<key>]

Path rules follow the documented forms Verdanne uses: `//abs`, `~/home`, `/` from the settings source, `./` from the
project, and a bare `dir/**` that, as a deny or ask rule, matches at any depth. Names compare case-folded: on
Windows the live API denied `DATA/PHI/AE-0001.TXT` under `Read(./data/phi/**)`.
"""

import fnmatch
import posixpath
import re
from dataclasses import dataclass, field

from .config import Config
from .phi_guard import canonical

SCOPES = ("managed", "cli", "local", "project", "user")  # highest precedence first
REPO_SCOPES = ("project", "local")
MODES = {"default", "acceptEdits", "plan", "auto", "dontAsk", "bypassPermissions", "manual"}
REPO_FORBIDDEN_MODES = {"auto", "bypassPermissions"}
MANAGED_ONLY = {"allowManagedHooksOnly", "allowManagedPermissionRulesOnly", "allowManagedMcpServersOnly",
                "strictKnownMarketplaces"}
USER_OR_MANAGED = {"permissions.denyInsteadOfPrompting"}
TRUST_KEYS = ("permissions.allow", "permissions.additionalDirectories")
RULE_LISTS = ("deny", "ask", "allow")  # the order they are read in
# Which tool calls a file rule covers (permissions page, 17 Dec 2026). A Read deny also blocks Edit and Write.
RULE_TOOLS = {"Read": {"Read", "Grep", "Glob"}, "Edit": {"Edit", "Write", "MultiEdit", "NotebookEdit"}}
READ_DENY_ALSO = {"Edit", "Write", "MultiEdit"}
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


def _flatten(settings: dict, prefix: str = "") -> dict[str, object]:
    flat = {}
    for key, value in settings.items():
        dotted = f"{prefix}{key}"
        if isinstance(value, dict) and key not in ("hooks",) and dotted not in ("env",):
            flat.update(_flatten(value, dotted + "."))
        else:
            flat[dotted] = value
    return flat


def _readable(scope: str, flat: dict[str, object], reasons: list[str]) -> dict[str, object]:
    kept = {}
    for key, value in flat.items():
        if key in tuple(f"permissions.{kind}" for kind in RULE_LISTS) or key == "permissions.additionalDirectories":
            if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
                reasons.append(f"settings_malformed:{scope}:{key}")
                continue
        if key == "permissions.defaultMode" and not (isinstance(value, str) and value in MODES):
            reasons.append(f"settings_malformed:{scope}:{key}")
            continue
        if key == "hooks" and not isinstance(value, dict):
            reasons.append(f"settings_malformed:{scope}:hooks")
            continue
        kept[key] = value
    return kept


def resolve(layers: object, trusted: object = True, bare: object = False,
            sources: tuple[str, ...] = ("user", "project", "local")) -> Effective:
    """`sources` is `--setting-sources`: the user, project and local files left out are not read at all (managed
    settings and `--settings` always are)."""
    effective = Effective()
    if not isinstance(layers, dict):
        effective.reasons.append("settings_malformed:layers")
        return effective
    for scope in layers:
        if scope not in SCOPES:
            effective.reasons.append(f"settings_malformed:scope:{scope}")
    managed = layers.get("managed") if isinstance(layers.get("managed"), dict) else {}
    rules_lock = managed.get("allowManagedPermissionRulesOnly") is True
    hooks_lock = managed.get("allowManagedHooksOnly") is True

    for scope in reversed(SCOPES):  # lowest first, so that a higher scope overwrites
        settings = layers.get(scope)
        if settings is None or scope in ("user", "project", "local") and scope not in sources:
            continue
        if not isinstance(settings, dict):
            effective.reasons.append(f"settings_malformed:{scope}")
            continue
        if "permissions" in settings and not isinstance(settings["permissions"], dict):
            effective.reasons.append(f"settings_malformed:{scope}:permissions")
            settings = {key: value for key, value in settings.items() if key != "permissions"}
        flat = _readable(scope, _flatten(settings), effective.reasons)
        for key, value in flat.items():
            if key in MANAGED_ONLY and scope != "managed":
                effective.reasons.append(f"{'repo_cannot_impose' if scope in REPO_SCOPES else 'managed_only'}:{key}")
                continue
            if scope in REPO_SCOPES and (key in USER_OR_MANAGED or
                                         key == "permissions.defaultMode" and value in REPO_FORBIDDEN_MODES):
                effective.reasons.append(f"repo_cannot_impose:{key}")
                continue
            if scope == "project" and key in TRUST_KEYS and trusted is not True:
                effective.reasons.append(f"awaiting_trust:{key}")
                continue
            if key.startswith("permissions.") and key.split(".", 1)[1] in RULE_LISTS:
                if rules_lock and scope != "managed":
                    continue
                effective.rules.extend(Rule(key.split(".", 1)[1], rule, scope) for rule in value)
                continue
            if key == "hooks":
                if bare is not False or hooks_lock and scope != "managed":
                    continue
                for event, groups in value.items():
                    for group in groups if isinstance(groups, list) else [None]:
                        if not isinstance(group, dict):
                            effective.reasons.append(f"settings_malformed:{scope}:hooks.{event}")
                            continue
                        effective.hooks.append((event, group, scope))
                continue
            if isinstance(value, list):
                merged = list(effective.get(key, []) or [])
                effective.values[key] = (merged + [item for item in value if item not in merged], scope)
                continue
            effective.values[key] = (value, scope)
    return effective


def _rule_parts(rule: str) -> tuple[str, str | None]:
    match = re.fullmatch(r"\s*([A-Za-z_][\w-]*)\s*(?:\((.*)\))?\s*", rule)
    if not match:
        return "", None
    return match.group(1), match.group(2)


def _pattern_regex(pattern: str) -> str:
    """gitignore-style: `*` stays within a segment, `**` crosses any number of them (none included)."""
    segments = pattern.split("/")
    out = ""
    for index, segment in enumerate(segments):
        last = index == len(segments) - 1
        if segment == "**":
            out = out[:-1] + "(?:/.*)?" if last else out + "(?:[^/]+/)*"
            continue
        out += "".join("[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char) for char in segment)
        out += "" if last else "/"
    return out


def path_matches(spec: str, kind: str, scope: str, path: str, project_dir: str, home: str = "~") -> bool:
    """Does a Read or Edit rule's path pattern cover `path`? A pattern that matches a directory covers what is
    below it."""
    spec = spec.strip()
    if not spec or spec.startswith("!"):
        return False
    target = canonical(path, project_dir)
    if target is None:
        return kind != "allow"  # an unreadable path is covered by deny and ask, never by allow
    project = canonical(project_dir, project_dir)
    if spec.startswith("//"):
        anchor, rest = "", spec[1:]
    elif spec.startswith("~/"):
        anchor, rest = canonical(home, project_dir), spec[1:]
    elif spec.startswith("/"):
        anchor = canonical(f"{home}/.claude", project_dir) if scope == "user" else project
        rest = spec
    elif spec.startswith("./"):
        anchor, rest = project, spec[1:]
    else:
        anchor, rest = project, "/" + spec
        if kind in ("deny", "ask") and not spec.startswith("**"):
            rest = "/**/" + spec  # a bare deny or ask pattern matches at any depth
    full = posixpath.normpath(f"{anchor}{rest}".replace("\\", "/")).casefold()
    drive = re.match(r"^/([a-z])(/|$)", full)  # `//c/**/.env`: Windows paths are matched in POSIX form
    if drive:
        full = f"{drive.group(1)}:/{full[3:]}"
    elif full.startswith("/") and re.match(r"^[a-z]:/", target):
        full = target[:2] + full  # on Windows, a path without a drive is on the current one
    return re.fullmatch(_pattern_regex(full) + "(?:/.*)?", target) is not None


def rule_matches(rule: Rule, tool: str, target: str | None, project_dir: str) -> bool:
    name, spec = _rule_parts(rule.rule)
    if name in RULE_TOOLS:
        covered = RULE_TOOLS[name] | (READ_DENY_ALSO if name == "Read" and rule.kind == "deny" else set())
        if tool not in covered:
            return False
        return spec is None or spec.strip() in ("*", "**") or \
            (target is not None and path_matches(spec, rule.kind, rule.scope, target, project_dir))
    if name != tool:
        return False
    if spec is None or spec.strip() == "*":
        return True
    if target is None:
        return False
    command = " ".join(target.split())
    pattern = spec.strip()
    if pattern.endswith(" *") and pattern.count("*") == 1 and command == pattern[:-2]:
        return True  # `Bash(ls *)` also matches `ls`
    return fnmatch.fnmatchcase(command, pattern)


def decide(effective: Effective, tool: str, target: str | None = None, project_dir: str = "/work/safety-desk") \
        -> RuleDecision:
    """Deny, then ask, then allow: the first matching rule decides, whatever its scope or how narrow it is."""
    for kind in RULE_LISTS:
        for rule in effective.rules:
            if rule.kind == kind and rule_matches(rule, tool, target, project_dir):
                return RuleDecision(kind, rule.rule, rule.scope)
    return RuleDecision("mode")


def _matcher_covers(matcher: object, tool: str) -> bool:
    if matcher in (None, "", "*"):
        return True
    if not isinstance(matcher, str):
        return False
    # Hooks page, matcher patterns: letters, digits, `_`, `-`, spaces, `,` and `|` make a list of exact names;
    # anything else is an unanchored regular expression (`Edit.*` also matches NotebookEdit).
    if re.fullmatch(r"[A-Za-z0-9_\- ,|]+", matcher):
        return tool in [name.strip() for name in re.split(r"[|,]", matcher)]
    try:
        return re.search(matcher, tool) is not None
    except re.error:
        return False


def _is_guard(hook: object) -> bool:
    if not isinstance(hook, dict) or hook.get("type") != "command":
        return False
    parts = [hook.get("command")] + (hook.get("args") if isinstance(hook.get("args"), list) else [])
    return any(isinstance(part, str) and part.replace("\\", "/").rstrip("\"' ").endswith("phi_guard.py")
               for part in parts) or (isinstance(hook.get("command"), str) and "phi_guard.py" in hook["command"])


def check_managed(settings: object, config: Config | None = None) -> list[str]:
    """What Verdanne's managed settings must hold for the PHI rule to survive every other file and every mode:
    a deny rule for reads and one for edits of each PHI root (a deny holds in every mode, bypassPermissions
    included, and no allow rule from any scope reopens it), and the guard hook on every tool that names a path,
    registered so that its own failure blocks. Nothing more is required here: the other managed-only switches
    (allowManagedHooksOnly, allowManagedPermissionRulesOnly, disableBypassPermissionsMode) are ADR choices with a
    cost, not conditions of the PHI rule."""
    config = config or Config()
    effective = resolve({"managed": settings})
    reasons = list(effective.reasons)
    if not isinstance(settings, dict):
        return reasons or ["settings_malformed:managed"]
    project = "/work/safety-desk"
    for root in config.phi_paths:
        # A Read deny already blocks Edit and Write, not NotebookEdit: that one needs the Edit rule.
        for rule, tool in (("Read", "Read"), ("Edit", "NotebookEdit")):
            if decide(effective, tool, f"{project}/{root}/AE-0001.txt", project).outcome != "deny":
                reasons.append(f"managed_missing:deny:{rule}({root})")
    if effective.get("disableAllHooks") is not None and effective.get("disableAllHooks") is not False:
        reasons.append("managed_disables_hooks")  # in managed settings it turns off the managed hooks too
    guards = [(group.get("matcher"), hook) for event, group, _ in effective.hooks if event == "PreToolUse"
              for hook in (group.get("hooks") if isinstance(group.get("hooks"), list) else [])
              if _is_guard(hook)]
    for tool in GUARDED_TOOLS:
        if not any(_matcher_covers(matcher, tool) for matcher, _ in guards):
            reasons.append(f"managed_missing:phi_hook:{tool}")
    if guards and not all(hook.get("onFailure") == "block" for _, hook in guards):
        reasons.append("managed_missing:phi_hook_on_failure_block")
    return reasons
