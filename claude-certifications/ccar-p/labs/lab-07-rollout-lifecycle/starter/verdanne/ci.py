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

A real run, recorded live: `data/ci-outputs.json`.
"""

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


def ci_command(prompt: str, schema: dict, trusted_checkout: object = False, config: Config | None = None) -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: the claude -p command line the CI job runs")


def validate(value: object, schema: dict, where: str = "$") -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: check a value against the JSON Schema subset REVIEW_SCHEMA uses")


def parse_ci_output(stdout: object, schema: dict = REVIEW_SCHEMA) -> CIResult:
    raise NotImplementedError("TODO lab 7 step 3: accept the output only if every check passes")


def mcp_config_errors(stream: object) -> list[str]:
    raise NotImplementedError("TODO lab 7 step 3: read the skipped MCP servers from the init event")
