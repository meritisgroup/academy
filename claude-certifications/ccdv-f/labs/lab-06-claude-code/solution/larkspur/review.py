"""The CI review: one headless Claude Code run over a diff, read like any API result, after lab 6.

    the run ended with                                   ReviewResult(status, reason)        CI exit code
    ---------------------------------------------------  ----------------------------------  ------------
    no JSON on stdout (crash, wrong binary, auth)          no_review / no_json                 1
    claude not on PATH                                    no_review / claude_not_found        1
    no result within review_timeout_s                     no_review / timeout                 1
    subtype other than "success" (error_max_turns,        no_review / <the subtype>           1
      error_max_budget_usd, error_during_execution...)
    subtype "success" but is_error true (an API error,    no_review / is_error                1
      a refusal)
    no structured_output (declined, or never produced)    no_verdict / no_structured_output   1
    structured_output that breaks REVIEW_SCHEMA           no_verdict / bad_verdict            1
    verdict "approve" with a "blocker" finding            changes_requested / blocker_finding 1
    verdict "request_changes"                             changes_requested / ""              1
    verdict "approve", no blocker                         approved / ""                       0

Only "approved" lets CI pass: a review that did not happen is not an approval.

The command is capped and allowlisted: Read, Grep and Glob only (no Bash, no Edit, no web), --permission-mode
dontAsk (anything else is denied, nobody is asked), --max-turns, the project's settings only (its deny rules and its
hook), no saved session. Never --dangerously-skip-permissions: the review needs to read, nothing more. The prompt and
the diff go on stdin: no shell quoting, no length limit of a command line.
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
    """`claude -p` for an unattended run: JSON out, a schema for the verdict, read-only tools, capped."""
    return [
        config.claude_bin, "-p",
        "--output-format", "json",
        "--json-schema", json.dumps(REVIEW_SCHEMA),
        "--model", config.review_model,
        "--allowedTools", ",".join(config.review_tools),
        "--permission-mode", "dontAsk",
        "--max-turns", str(config.review_max_turns),
        "--setting-sources", "project",
        "--no-session-persistence",
    ]


def read_result(stdout: str) -> ReviewResult:
    """The CLI prints one JSON result (on stdout even when it exits 1). Everything that is not a clean verdict is not
    an approval."""
    result = None
    for line in reversed(stdout.strip().splitlines()):
        try:
            result = json.loads(line)
            break
        except ValueError:
            continue
    if not isinstance(result, dict):
        return ReviewResult("no_review", "no_json")
    turns, cost = result.get("num_turns") or 0, result.get("total_cost_usd") or 0.0
    if result.get("subtype") != "success":
        return ReviewResult("no_review", str(result.get("subtype") or "no_subtype"), turns=turns, cost_usd=cost)
    if result.get("is_error"):
        return ReviewResult("no_review", "is_error", turns=turns, cost_usd=cost)
    verdict = result.get("structured_output")
    if verdict is None:
        return ReviewResult("no_verdict", "no_structured_output", turns=turns, cost_usd=cost)
    if not _valid(verdict):
        return ReviewResult("no_verdict", "bad_verdict", turns=turns, cost_usd=cost)
    blockers = [finding for finding in verdict["findings"] if finding["severity"] == "blocker"]
    if verdict["verdict"] == "request_changes":
        status, reason = "changes_requested", ""
    elif blockers:
        status, reason = "changes_requested", "blocker_finding"  # code reads the findings, not only the verdict
    else:
        status, reason = "approved", ""
    return ReviewResult(status, reason, verdict["summary"], verdict["findings"], turns, cost)


def _valid(verdict: object) -> bool:
    """REVIEW_SCHEMA, checked again in code: the CLI validates it, this script does not take that on trust."""
    if not isinstance(verdict, dict) or verdict.get("verdict") not in ("approve", "request_changes"):
        return False
    if not isinstance(verdict.get("summary"), str) or not isinstance(verdict.get("findings"), list):
        return False
    return all(isinstance(f, dict) and f.get("severity") in ("blocker", "minor") and isinstance(f.get("file"), str)
               and isinstance(f.get("message"), str) for f in verdict["findings"])


def run_review(diff: str, cwd: Path, config: Config | None = None) -> ReviewResult:
    """One review of `diff`, with Claude Code started in `cwd` (the code base, with its CLAUDE.md and .claude/)."""
    config = config or Config()
    command = review_command(config)
    binary = shutil.which(command[0])
    if binary is None:
        return ReviewResult("no_review", "claude_not_found")
    try:
        done = subprocess.run([binary, *command[1:]], input=PROMPT.format(diff=diff), cwd=cwd, capture_output=True,
                              text=True, encoding="utf-8", timeout=config.review_timeout_s)
    except subprocess.TimeoutExpired:
        return ReviewResult("no_review", "timeout")
    return read_result(done.stdout or "")


def exit_code(result: ReviewResult) -> int:
    """What CI reads: 0 only for an approval."""
    return 0 if result.status == "approved" else 1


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
