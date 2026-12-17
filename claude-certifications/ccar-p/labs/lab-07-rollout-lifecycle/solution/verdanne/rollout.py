"""Claude Code settings for 320 developers: which file wins, what a repository cannot impose, what managed
settings must hold.

The pilot team committed `"defaultMode": "auto"` to the project's `.claude/settings.json`. It had no effect from
there: the settings page says `auto` and `bypassPermissions` "don't take effect from project or local settings".
What the committed line did NOT do is change anything on the pilot machines, which were in auto for another reason
(each pilot developer had set it in their own user settings), nor on the others. Which mode a session starts in
(permission modes page, 17 Dec 2026): `--permission-mode`, then `permissions.defaultMode` from a file that may set
it, then the built-in default, which is `auto` for an interactive terminal or VS Code session since Claude Code
2.1.283 (2.1.233 on native Windows for the earlier rollout) and `default` for `claude -p` and the Agent SDK (seen
live, 17 Dec 2026: init event `permissionMode: default` in a `-p` run). `permissions.disableAutoMode: "disable"`, in
any settings file, takes auto away and makes the built-in default `default`; Verdanne's ADR-007 weighs setting it in
managed settings. `resolve(..., interactive=False)` is the `-p` case.

    rule (settings, permissions and settings-reference pages, 17 Dec 2026)          reason
    -----------------------------------------------------------------------------   -------------------------------
    precedence, highest first: managed, command line (`--settings`, `cli` here),
    local, project, user; a scalar key comes from the highest scope that sets it
    (a few restrictive keys are honoured from a lower scope even over managed:
    settings page, "Exceptions to managed settings precedence"); lists merge
    permission rules are read deny, then ask, then allow: the first match wins,     denied_by:<scope>
    from whatever scope (an allow rule never carves an exception out of a deny)     asked_by:<scope>, allowed_by:<scope>
    project or local: defaultMode auto or bypassPermissions, denyInsteadOfPrompting,  repo_cannot_impose:<key>
    and the managed-only keys are ignored
    user or cli: the managed-only keys are ignored                                  managed_only:<key>
    an untrusted folder (claude -p never asks): project allow rules and              awaiting_trust:<key>
    additionalDirectories wait; deny and ask apply at once
    allowManagedPermissionRulesOnly (managed): only managed rules count
    allowManagedHooksOnly (managed): only managed hooks run
    --bare: no hook runs from the user, project or `--settings` files (seen live); a managed hook under --bare is
      neither documented nor verified, so CI's PHI protection rests on the deny rule and --allowedTools; permission
      rules and the project's `env` still apply (seen live)
    --setting-sources user: the project and local files are not read at all
    a file, key or value nobody can read                                            settings_malformed:<scope>[:<key>]

Path rules (permissions page, "How path patterns match", 17 Dec 2026): `//abs` is absolute from the filesystem root,
`~/home` from the home directory, `/path` from the settings source (the primary working directory for a project
file), and `path` or `./path` from the CURRENT directory, not the project root: a rule `Read(./data/phi/**)` does not
cover the project's `data/phi` from a session started in `src/`. A bare filename matches at any depth; a relative
pattern with exactly one directory before `/**` (`secrets/**`) matches at any depth as a deny or ask rule, not as an
allow rule; every other shape matches where it is anchored. Verdanne's managed deny rule is therefore
`Read(//**/data/phi/**)`, which is anchored at the filesystem root and holds from any directory, in any checkout.
`!` patterns read relative to the current directory even after `/`, `~/` or `//`, so they carve nothing out of an
anchored rule. Names compare case-folded here: on Windows, Claude Code 2.1.351 denied `DATA/PHI/AE-0001.TXT` under
`Read(./data/phi/**)`; the docs do not promise case-insensitive matching, which is why the hook folds case on every
platform.
"""

import fnmatch
import json
import posixpath
import re
from dataclasses import dataclass, field

from .config import Config
from .phi_guard import canonical

# Where an administrator deploys the guard, per platform. `C:\Program Files` is writable by administrators only by
# default, and is where Claude Code reads the Windows managed file (`C:\Program Files\ClaudeCode\managed-settings.json`,
# deploy-managed-settings page, 17 Dec 2026; it no longer reads `C:\ProgramData\ClaudeCode`, where Users may create
# files). `/opt/verdanne/claude` must be owned by root and not writable by anyone else.
GUARD_PATH_BY_PLATFORM = {"linux": "/opt/verdanne/claude/phi_guard.py",
                          "windows": "C:/Program Files/ClaudeCode/verdanne/phi_guard.py"}
GUARD_PATHS = tuple(GUARD_PATH_BY_PLATFORM.values())
GUARD_COMMANDS = ("python", "python3")
# The one environment a managed file may not set: it would change what the guard imports or which program runs.
HIJACKING_ENV = re.compile(r"(?i)(?:PYTHON.*|PATH|PATHEXT|LD_.*|DYLD_.*|UV_.*|PYTEST_.*)")
GUARD_MIN_TIMEOUT_S = 1  # a guard that times out on every call refuses every call: a total denial
GUARD_HOOK_KEYS = {"type", "command", "args", "timeout", "onFailure"}  # any other key (async, if, shell...) weakens it
GUARD_MAX_TIMEOUT_S = 60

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
# Every tool the guard must see: the file and shell tools, and the ones it refuses (an MCP tool, REPL, LSP,
# the MCP resource tools: hooks page, MCP tools are `mcp__<server>__<tool>` and a matcher needs `.*` after the server).
GUARDED_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Grep", "Glob", "Bash", "PowerShell",
                 "WebFetch", "REPL", "LSP", "ReadMcpResourceTool", "ListMcpResourcesTool", "mcp__fs__read_file")
# A tool nobody listed: another server's MCP tool, a tool a later Claude Code adds. A list of names that leaves these
# out leaves them unhooked; only a matcher that matches any name (`*`, an empty one, `.*`) covers them.
UNLISTED_TOOLS = ("SomeFutureTool", "mcp__other_server__any_tool")
# Where a deny rule must hold: (project, cwd). `./data/phi/**` fails from the second one, an absolute path from the third.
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
            sources: tuple[str, ...] = ("user", "project", "local"), interactive: bool = True) -> Effective:
    """`sources` is `--setting-sources`: the user, project and local files left out are not read at all (managed
    settings and `--settings` always are). `interactive` False is a `claude -p` run: its built-in mode is `default`."""
    effective = Effective(interactive=interactive is True)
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


def path_matches(spec: str, kind: str, scope: str, path: str, project_dir: str, home: str = "~",
                 cwd: str | None = None) -> bool:
    """Does a Read or Edit rule's path pattern cover `path`? A pattern that matches a directory covers what is
    below it. `./x` and a bare `x` anchor at the session's current directory `cwd` (the project when None), `/x` at
    the settings source (the project here, `~/.claude` for user settings), `//x` at the filesystem root. A `!`
    pattern never matches: it is an exception, not a rule."""
    spec = spec.strip()
    if not spec or spec.startswith("!"):
        return False
    here = canonical(cwd or project_dir, project_dir)
    target = canonical(path, cwd or project_dir)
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
        anchor, rest = here, spec[1:]
    else:
        anchor, rest = here, "/" + spec
        if "/" not in spec.rstrip("/"):
            rest = "/**/" + spec  # a bare filename matches at any depth, in every kind of rule
        elif kind in ("deny", "ask") and re.fullmatch(r"[^/*]+/\*\*", spec):
            rest = "/**/" + spec  # exactly one directory before /**: any depth, as a deny or ask rule only
    full = posixpath.normpath(f"{anchor}{rest}".replace("\\", "/")).casefold()
    drive = re.match(r"^/([a-z])(/|$)", full)  # `//c/**/.env`: Windows paths are matched in POSIX form
    if drive:
        full = f"{drive.group(1)}:/{full[3:]}"
    elif full.startswith("/") and re.match(r"^[a-z]:/", target):
        full = target[:2] + full  # on Windows, a path without a drive is on the current one
    return re.fullmatch(_pattern_regex(full) + "(?:/.*)?", target) is not None


def rule_matches(rule: Rule, tool: str, target: str | None, project_dir: str, cwd: str | None = None) -> bool:
    name, spec = _rule_parts(rule.rule)
    if name in RULE_TOOLS:
        covered = RULE_TOOLS[name] | (READ_DENY_ALSO if name == "Read" and rule.kind == "deny" else set())
        if tool not in covered:
            return False
        return spec is None or spec.strip() in ("*", "**") or \
            (target is not None and path_matches(spec, rule.kind, rule.scope, target, project_dir, cwd=cwd))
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


def decide(effective: Effective, tool: str, target: str | None = None, project_dir: str = "/work/safety-desk",
           cwd: str | None = None) -> RuleDecision:
    """Deny, then ask, then allow: the first matching rule decides, whatever its scope or how narrow it is. `cwd` is
    the session's current directory (the project when None): `./` rules and relative targets start there."""
    for kind in RULE_LISTS:
        for rule in effective.rules:
            if rule.kind == kind and rule_matches(rule, tool, target, project_dir, cwd):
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


def _guard_problem(hook: object, platform: str | None = None) -> str | None:
    """None when this is the guard exactly as Verdanne deploys it; else why it is not. The hook must RUN the guard:
    an `echo phi_guard.py`, a `true` with the guard as an argument, a script under /tmp, `python -c ...`, `async`
    (a background hook cannot block), `if` (a filter that skips the call), `shell`, a zero or huge timeout are all
    hooks that mention the guard and never enforce it."""
    if not isinstance(hook, dict) or hook.get("type") != "command":
        return "not_a_command_hook"
    if set(hook) - GUARD_HOOK_KEYS:
        return "unexpected_key:" + ",".join(sorted(set(hook) - GUARD_HOOK_KEYS))
    args = hook.get("args")
    # the guard alone, or `-I` (isolated mode: no PYTHONPATH, no user site) and the guard
    if isinstance(args, list) and len(args) == 2 and args[0] == "-I":
        args = args[1:]
    path = args[0].replace("\\", "/") if isinstance(args, list) and len(args) == 1 and isinstance(args[0], str) else None
    allowed = GUARD_PATHS if platform is None else (GUARD_PATH_BY_PLATFORM.get(platform),)
    if hook.get("command") not in GUARD_COMMANDS or path not in allowed:
        return "not_the_guard"
    timeout = hook.get("timeout")
    if "timeout" in hook and (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                              or not GUARD_MIN_TIMEOUT_S <= timeout <= GUARD_MAX_TIMEOUT_S):
        return "timeout"
    return None


def _mentions_guard(hook: object) -> bool:
    return "phi_guard" in json.dumps(hook, default=str).casefold()


def check_managed(settings: object, config: Config | None = None, platform: str | None = None) -> list[str]:
    """What Verdanne's managed settings must hold for the PHI rule to survive every other file and every mode:
    a deny rule for reads and one for edits of each PHI root that holds from any current directory and in any
    checkout (`//**/data/phi/**`: a `./` rule is relative to the directory the session started in), and the guard
    hook on every tool the guard decides on, registered so that its own failure blocks. A hook only counts if it
    runs the guard: exact executable, exact administrator-owned path, no `async`, `if` or `shell`. Refused as well:
    a `!` rule (an exception to a rule), an allow rule on a PHI root, `defaultMode: bypassPermissions`. Nothing more
    is required here: the other managed-only switches (allowManagedHooksOnly, allowManagedPermissionRulesOnly,
    disableBypassPermissionsMode, disableAutoMode) are ADR choices with a cost, not conditions of the PHI rule.
    `platform` ("linux" or "windows") is the file's own platform: its guard path must be that platform's, not the
    other's. Also refused: a managed `env` that changes what the guard runs (`PYTHONPATH`, `PATH`...), a timeout under
    one second (a total denial), and a matcher that names tools instead of matching any (`managed_missing:phi_hook:
    any_other_tool`: an MCP server or a tool nobody listed would run unhooked)."""
    config = config or Config()
    effective = resolve({"managed": settings})
    reasons = list(effective.reasons)
    if not isinstance(settings, dict):
        return reasons or ["settings_malformed:managed"]
    for root in config.phi_paths:
        # A Read deny already blocks Edit and Write, not NotebookEdit: that one needs the Edit rule.
        for rule, tool in (("Read", "Read"), ("Edit", "NotebookEdit")):
            for project, cwd in DENY_SITUATIONS:
                target = f"{project}/{root}/AE-0001.txt"
                if decide(effective, tool, target, project, cwd).outcome != "deny":
                    reasons.append(f"managed_missing:deny:{rule}({root})")
                    break
        for rule in effective.rules:
            _, spec = _rule_parts(rule.rule)
            if spec is not None and spec.strip().startswith("!"):
                reasons.append(f"managed_rule_exception:{rule.rule}")
            elif rule.kind == "allow" and _rule_parts(rule.rule)[0] in RULE_TOOLS and any(
                    decide(Effective(rules=[rule]), tool, f"{project}/{root}/AE-0001.txt", project, cwd).outcome == "allow"
                    for tool in ("Read", "Edit") for project, cwd in DENY_SITUATIONS):
                reasons.append(f"managed_allows_phi:{rule.rule}")
    if effective.get("permissions.defaultMode") == "bypassPermissions":
        reasons.append("managed_bypass_mode")  # skips every prompt; a deny still holds, but nobody should start there
    if effective.get("disableAllHooks") is not None and effective.get("disableAllHooks") is not False:
        reasons.append("managed_disables_hooks")  # in managed settings it turns off the managed hooks too
    guards = []
    for event, group, _ in effective.hooks:
        if event != "PreToolUse":
            continue
        for hook in group.get("hooks") if isinstance(group.get("hooks"), list) else []:
            problem = _guard_problem(hook, platform)
            if problem is None:
                guards.append((group.get("matcher"), hook))
            elif _mentions_guard(hook) or problem == "not_the_guard" and isinstance(hook, dict) \
                    and hook.get("command") in GUARD_COMMANDS:
                reasons.append(f"managed_hook_not_guard:{problem}")
    for tool in GUARDED_TOOLS:
        if not any(_matcher_covers(matcher, tool) for matcher, _ in guards):
            reasons.append(f"managed_missing:phi_hook:{tool}")
    covered_all = all(any(_matcher_covers(matcher, tool) for matcher, _ in guards) for tool in GUARDED_TOOLS)
    if guards and covered_all and not all(any(_matcher_covers(matcher, tool) for matcher, _ in guards)
                                          for tool in UNLISTED_TOOLS):
        reasons.append("managed_missing:phi_hook:any_other_tool")
    env = effective.get("env")
    for name in sorted(env) if isinstance(env, dict) else []:
        if isinstance(name, str) and HIJACKING_ENV.fullmatch(name):
            reasons.append(f"managed_env_hijacks_guard:{name}")
    if guards and not all(hook.get("onFailure") == "block" for _, hook in guards):
        reasons.append("managed_missing:phi_hook_on_failure_block")
    return list(dict.fromkeys(reasons))
