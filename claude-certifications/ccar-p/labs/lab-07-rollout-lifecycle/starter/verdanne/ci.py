"""Claude Code in CI: a headless review that cannot be steered by the checkout, and whose answer is checked before
anything uses it.

On 19 February the review job ran `claude -p` on a contributor's fork without `--bare`. Read the headless page
(https://code.claude.com/docs/en/headless) for what that loads from the checkout.

    rule                                                                    reason when it fails
    ----------------------------------------------------------------------  --------------------------------------------
    every checkout runs with --bare --setting-sources user, unless the      (ci_command adds both)
    caller says exactly True that it is trusted (find out what --bare
    alone still reads from the project)
    --output-format json and --json-schema, always; the schema an object    ValueError schema_invalid
    the run is a `result` with subtype success and is_error false           unvalidated_output:<not_json|not_a_result|
                                                                            is_error|subtype:<x>>
    `structured_output` is present: never parse the free text instead       unvalidated_output:structured_output_missing
    `structured_output` matches the schema, checked here again              unvalidated_output:schema:<where>:<what>
    no --mcp-config entry was skipped (the exit code stays 0 when one is)   mcp_config_error:<name>:<type>

A real run, recorded live: `data/ci-outputs.json`. `run_ci` (given) starts it: Claude Code looked up with
`shutil.which("claude")`, no shell, an empty CLAUDE_CONFIG_DIR.
"""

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


@dataclass
class CIResult:
    ok: bool
    data: dict | None = None
    reasons: list[str] = field(default_factory=list)
    cost_usd: float | None = None
    session_id: str | None = None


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


def ci_command(prompt: str, schema: dict, trusted_checkout: object = False, config: Config | None = None) -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: the claude -p command line the CI job runs")


def validate(value: object, schema: dict, where: str = "$") -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: check a value against the JSON Schema subset REVIEW_SCHEMA uses")


def parse_ci_output(stdout: object, schema: dict = REVIEW_SCHEMA) -> CIResult:
    raise NotImplementedError("TODO lab 7 step 3: accept the output only if every check passes")


def mcp_config_errors(stream: object) -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: read the skipped MCP servers from the init event")
