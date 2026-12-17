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
    """(status, exit code) for the text Claude Code printed. Never raises: what it cannot read (not JSON, nested too deep,
    a verdict that is a list, a severity that is not text) is no review, not a traceback."""
    raise NotImplementedError('step 5: (status, exit code); only a clean approve exits 0')


def cost_of(result: dict) -> str:
    """The cost for the job log: a number that does not format (a 400-digit integer) must not end the job."""
    cost = result.get("total_cost_usd")
    try:
        return f"{float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else 0:.4f}"
    except (OverflowError, ValueError):
        return "?"


def main(argv: list[str]) -> int:
    try:
        with open(argv[0], "rb") as file:
            text = file.read().decode("utf-8")
    except (IndexError, OSError, ValueError):  # no argument, no file, or not UTF-8 (UnicodeDecodeError)
        text = ""
    status, code = read_verdict(text)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # a console that cannot print a file name must not end the job
    print(f"review: {status}")
    try:  # for the job log only: the exit code above is the decision
        result = json.loads(text)
        print(f"{result.get('num_turns')} turns, ${cost_of(result)}")
        for finding in (result.get("structured_output") or {}).get("findings", []):
            print(f"- {finding.get('severity')}: {finding.get('file')}: {finding.get('rule')}")
    except (ValueError, RecursionError, AttributeError, TypeError, OverflowError):
        pass
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
