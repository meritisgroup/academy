"""Reads the JSON that `claude -p --output-format json --json-schema ...` printed, and gives CI its exit code.

    python ci/verdict.py <result.json>

    the run ended with                                        prints            exit
    --------------------------------------------------------  ----------------  ----
    verdict approve, no blocker finding                       approved          0
    verdict request_changes, or a blocker finding             changes           1
    no JSON, subtype other than success, is_error true        no_review/<why>   1
    no structured_output, or one that breaks the schema       no_verdict/<why>  1

A review that did not happen is not an approval: everything that is not a clean "approve" fails the job.
Standard library only.
"""

import json
import sys

VERDICTS = {"approve", "request_changes"}
SEVERITIES = {"blocker", "major", "minor"}


def read_verdict(text: str) -> tuple[str, int]:
    """(status, exit code) for the text Claude Code printed."""
    try:
        result = json.loads(text)
    except ValueError:
        return "no_review/no_json", 1
    if not isinstance(result, dict):
        return "no_review/no_json", 1
    if result.get("subtype") != "success":
        return f"no_review/{result.get('subtype') or 'no_subtype'}", 1
    if result.get("is_error") is not False:
        return "no_review/is_error", 1
    review = result.get("structured_output")
    if not isinstance(review, dict):
        return "no_verdict/no_structured_output", 1
    findings = review.get("findings")
    if review.get("verdict") not in VERDICTS or not isinstance(findings, list) or \
            not all(isinstance(f, dict) and f.get("severity") in SEVERITIES for f in findings):
        return "no_verdict/bad_verdict", 1
    if review["verdict"] == "request_changes" or any(f["severity"] == "blocker" for f in findings):
        return "changes", 1
    return "approved", 0


def main(argv: list[str]) -> int:
    try:
        with open(argv[0], encoding="utf-8") as file:
            text = file.read()
    except (IndexError, OSError):
        text = ""
    status, code = read_verdict(text)
    print(f"review: {status}")
    try:  # for the job log only: the exit code above is the decision
        result = json.loads(text)
        print(f"{result.get('num_turns')} turns, ${result.get('total_cost_usd') or 0:.4f}")
        for finding in (result.get("structured_output") or {}).get("findings", []):
            print(f"- {finding.get('severity')}: {finding.get('file')}: {finding.get('rule')}")
    except (ValueError, AttributeError, TypeError):
        pass
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
