"""The CI review: one headless Claude Code run over a diff -- Hugo's draft. Lab 6, step 4.

Hugo wants every change reviewed in CI, "but nothing that can push". His draft skips every permission check so that
nothing stops the run, prints text, and reads "LGTM" in it. The tests read review_command, read_result, run_review and
exit_code; REVIEW_SCHEMA and ReviewResult are given.
"""

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["approve", "request_changes"]},
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "severity": {"type": "string", "enum": ["blocker", "minor"]},
                    "message": {"type": "string"},
                },
                "required": ["file", "severity", "message"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["verdict", "summary", "findings"],
    "additionalProperties": False,
}

PROMPT = """You review a change to the larkspur package (the Larkspur Cycles desk assistant) before it is merged.
The diff is below, between <diff> tags. Read the files it touches if you need their context; do not change anything.
Report a "blocker" for a bug, a broken test, a secret in the code, or a call to the Claude API that a rule in
CLAUDE.md forbids; anything else is "minor". Verdict "request_changes" if there is at least one blocker.

<diff>
{diff}
</diff>"""


@dataclass
class ReviewResult:
    status: str  # approved | changes_requested | no_review | no_verdict
    reason: str = ""
    summary: str = ""
    findings: list[dict] = field(default_factory=list)
    turns: int = 0
    cost_usd: float = 0.0


def review_command(config: Config) -> list[str]:
    # TODO step 4: --output-format json, --json-schema with REVIEW_SCHEMA, --model config.review_model,
    #   --allowedTools from config.review_tools, --permission-mode dontAsk, --max-turns config.review_max_turns,
    #   --setting-sources project, --no-session-persistence. Never --dangerously-skip-permissions.
    return [config.claude_bin, "-p", "--dangerously-skip-permissions"]


def read_result(stdout: str) -> ReviewResult:
    """What the CLI printed, as a ReviewResult (see the README's table of statuses and reasons)."""
    # TODO step 4: the last JSON line of stdout; subtype other than success -> no_review / <subtype>; is_error ->
    #   no_review / is_error; no structured_output -> no_verdict / no_structured_output; a verdict that breaks
    #   REVIEW_SCHEMA -> no_verdict / bad_verdict; a blocker finding under "approve" -> changes_requested.
    raise NotImplementedError("step 4: read_result")


def run_review(diff: str, cwd: Path, config: Config | None = None) -> ReviewResult:
    """One review of `diff`, with Claude Code started in `cwd` (the code base, with its CLAUDE.md and .claude/)."""
    config = config or Config()
    command = review_command(config)
    binary = shutil.which(command[0])
    if binary is None:
        return ReviewResult("no_review", "claude_not_found")
    done = subprocess.run([binary, *command[1:]], input=PROMPT.format(diff=diff), cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8")
    if "LGTM" in done.stdout:
        return ReviewResult("approved")
    return ReviewResult("changes_requested", summary=done.stdout[-500:])


def exit_code(result: ReviewResult) -> int:
    """What CI reads."""
    return 1 if result.status == "changes_requested" else 0


def main(argv: list[str]) -> int:
    """git diff main | python -m larkspur.review   (run from the code base's folder)"""
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    result = run_review(sys.stdin.read(), Path.cwd())
    print(f"=== {result.status}{' / ' + result.reason if result.reason else ''} · {result.turns} turns · "
          f"${result.cost_usd:.4f}")
    if result.summary:
        print(result.summary)
    for finding in result.findings:
        print(f"- [{finding['severity']}] {finding['file']}: {finding['message']}")
    return exit_code(result)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
