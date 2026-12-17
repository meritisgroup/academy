"""Claude Code in CI: a headless review that cannot be steered by the checkout, and whose answer is checked before
anything uses it.

On 19 February the review job ran `claude -p` on a contributor's fork without `--bare`. The headless page says what
that means: "If you omit `--bare`, `claude -p` runs the hooks in a project's `.claude/settings.json` and connects the
MCP servers in its `.mcp.json`, even in a folder you've never trusted." The fork's settings were the fork author's.

    rule                                                                    reason when it fails
    ----------------------------------------------------------------------  --------------------------------------------
    every checkout runs with --bare --setting-sources user, unless the      (ci_command adds both)
    caller says exactly True that it is trusted: --bare skips the
    project's hooks, skills, CLAUDE.md and .mcp.json, but still applies
    the `env` block of its settings (seen live); --setting-sources user
    does not read the project's settings at all
    --output-format json and --json-schema, always; the schema an object    ValueError schema_invalid
    the run is a `result` with subtype success and is_error false           unvalidated_output:<not_json|not_a_result|
                                                                            is_error|subtype:<x>>
    `structured_output` is present: never parse the free text instead       unvalidated_output:structured_output_missing
    `structured_output` matches the schema, checked here again              unvalidated_output:schema:<where>:<what>
    no --mcp-config entry was skipped (the exit code stays 0 when one is)   mcp_config_error:<name>:<type>

Running it (`run_ci`): Claude Code is looked up with `shutil.which("claude")`, which finds `claude.exe` and the
`claude.cmd` shim of an npm install on Windows, and is started from an argument list, never with `shell=True`. A
`.cmd` or `.bat` shim goes through cmd.exe, so an argument holding a cmd metacharacter (`& | < > ^ % !`) or a line
break is refused first (`ci_shim_unsafe_argument`). Every run gets an empty `CLAUDE_CONFIG_DIR`, so the learner's own
`~/.claude` settings do not leak into it. `--bare` authenticates with `ANTHROPIC_API_KEY` (or an `apiKeyHelper` in
`--settings`), never with a claude.ai or Console login or `CLAUDE_CODE_OAUTH_TOKEN`, and skips hooks, MCP servers and
CLAUDE.md that are found by discovery. `--permission-mode dontAsk --allowedTools Read,Grep,Glob` still lets Claude
run the read-only Bash commands the permissions page lists; a CI that must not run any adds `--disallowedTools Bash`.

Recorded live on 17 Dec 2026 (Claude Code 2.1.351, Haiku 5.5): `data/ci-outputs.json`.
"""

import json
import math
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from .config import Config

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["pass", "fail"]},
                   "findings": {"type": "array", "items": {"type": "string", "maxLength": 400}, "maxItems": 20}},
    "required": ["verdict", "findings"],
    "additionalProperties": False,
}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


@dataclass
class CIResult:
    ok: bool
    data: dict | None = None
    reasons: list[str] = field(default_factory=list)
    cost_usd: float | None = None
    session_id: str | None = None


def ci_command(prompt: str, schema: dict, trusted_checkout: object = False, config: Config | None = None) -> list[str]:
    config = config or Config()
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError("schema_invalid: --json-schema must describe an object")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt_missing")
    command = ["claude", "-p", prompt, "--output-format", "json",
               "--json-schema", json.dumps(schema, separators=(",", ":")),
               "--model", config.ci_model, "--max-budget-usd", f"{config.ci_max_budget_usd:g}",
               "--permission-mode", "dontAsk", "--allowedTools", "Read,Grep,Glob"]
    if trusted_checkout is not True:
        command[1:1] = ["--bare", "--setting-sources", "user"]  # --bare alone still applies the project's env
    return command


SHIM_UNSAFE = set("&|<>^%!\r\n\x00")


def claude_executable(which=shutil.which) -> str:
    """The full path of Claude Code, as the shell would find it: `claude.exe`, or the `claude.cmd` of an npm install.
    FileNotFoundError `claude_not_found` when it is not installed (check with `claude --version`)."""
    found = which("claude")
    if not found:
        raise FileNotFoundError("claude_not_found: install Claude Code and check it with `claude --version`")
    return found


def run_ci(command: list[str], cwd: str, timeout: int = 300, which=shutil.which, run=subprocess.run):
    """Run a `ci_command` list: the executable resolved, no shell, an empty CLAUDE_CONFIG_DIR."""
    if not isinstance(command, list) or not command or command[0] != "claude":
        raise ValueError("command_invalid: expected the list ci_command returns")
    argv = [claude_executable(which), *command[1:]]
    if argv[0].lower().endswith((".cmd", ".bat")) and any(SHIM_UNSAFE & set(arg) for arg in argv[1:]):
        raise ValueError("ci_shim_unsafe_argument: a cmd shim would hand this argument to cmd.exe")
    with tempfile.TemporaryDirectory() as config_dir:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": config_dir}
        return run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def _type_ok(value: object, kind: object) -> bool:
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)  # True is an int in Python, not in JSON
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    expected = TYPES.get(kind) if isinstance(kind, str) else None
    return expected is not None and isinstance(value, expected)


def validate(value: object, schema: dict, where: str = "$") -> list[str]:
    """The subset of JSON Schema Verdanne's CI schemas use. Anything else in a schema is refused, not ignored."""
    reasons = []
    known = {"type", "properties", "required", "additionalProperties", "items", "enum", "maxItems", "maxLength",
             "minimum", "maximum"}
    if not isinstance(schema, dict) or set(schema) - known:
        return [f"{where}:schema_unsupported"]
    if "type" in schema and not _type_ok(value, schema["type"]):
        return [f"{where}:type"]
    if "enum" in schema and not any(value == option and type(value) is type(option) for option in schema["enum"]):
        reasons.append(f"{where}:enum")
    if isinstance(value, str) and "maxLength" in schema and len(value) > schema["maxLength"]:
        reasons.append(f"{where}:maxLength")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            reasons.append(f"{where}:minimum")
        if "maximum" in schema and value > schema["maximum"]:
            reasons.append(f"{where}:maximum")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                reasons.append(f"{where}.{name}:required")
        for name, item in value.items():
            if name in properties:
                reasons.extend(validate(item, properties[name], f"{where}.{name}"))
            elif schema.get("additionalProperties") is False:
                reasons.append(f"{where}.{name}:additionalProperties")
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            reasons.append(f"{where}:maxItems")
        for index, item in enumerate(value):
            reasons.extend(validate(item, schema.get("items", {}), f"{where}[{index}]"))
    return reasons


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate key")  # {"verdict": "fail", "verdict": "pass"}: which one did the model mean?
    return dict(pairs)


def _refuse_constant(name: str) -> None:
    raise ValueError(f"not JSON: {name}")


def parse_ci_output(stdout: object, schema: dict = REVIEW_SCHEMA) -> CIResult:
    """What `claude -p --output-format json` printed, checked before any step of the pipeline uses it."""
    try:
        if not isinstance(stdout, (str, bytes)):
            raise ValueError("not text")
        event = json.loads(stdout, object_pairs_hook=_strict_object, parse_constant=_refuse_constant)
    except (ValueError, UnicodeDecodeError):
        return CIResult(False, reasons=["unvalidated_output:not_json"])
    if not isinstance(event, dict) or event.get("type") != "result":
        return CIResult(False, reasons=["unvalidated_output:not_a_result"])
    result = CIResult(False, cost_usd=event.get("total_cost_usd"), session_id=event.get("session_id"))
    if event.get("is_error") is not False:
        result.reasons.append("unvalidated_output:is_error")
    if event.get("subtype") != "success":
        result.reasons.append(f"unvalidated_output:subtype:{event.get('subtype')}")
    if "structured_output" not in event:
        result.reasons.append("unvalidated_output:structured_output_missing")  # never fall back to the text
    else:
        result.reasons.extend(f"unvalidated_output:schema:{reason}" for reason in
                              validate(event["structured_output"], schema))
    if not result.reasons:
        result.ok, result.data = True, event["structured_output"]
    return result


def mcp_config_errors(stream: object) -> list[str]:
    """From `--output-format stream-json --verbose`: the init event lists the --mcp-config entries it skipped."""
    lines = stream.splitlines() if isinstance(stream, str) else stream if isinstance(stream, list) else None
    if lines is None:
        return ["unvalidated_output:no_init_event"]
    for line in lines:
        try:
            event = json.loads(line) if isinstance(line, str) else line
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "system" and event.get("subtype") == "init":
            errors = event.get("mcp_server_errors", [])
            if not isinstance(errors, list):
                return ["mcp_config_error:?:unreadable"]
            return [f"mcp_config_error:{error.get('name', '?')}:{error.get('type', '?')}"
                    if isinstance(error, dict) else "mcp_config_error:?:unreadable" for error in errors]
    return ["unvalidated_output:no_init_event"]
