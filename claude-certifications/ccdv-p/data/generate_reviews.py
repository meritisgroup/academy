"""Generates fleet/reviews.jsonl: 40 past pull requests on the support agent, reviewed by a person and by the AI reviewer.

    python data/generate_reviews.py    # rewrites the file, byte for byte the same every time

One PR per line: {"pr", "opened", "title", "author", "human", "ai", "findings"}. "author" is "fleet" (a coding agent)
or "team" (a person). "human" is the reviewer's verdict, "approve" or "request_changes"; "ai" is the AI reviewer's,
in shadow mode: it requested changes whenever it had a finding. Each finding: {"severity": "high" | "medium" |
"low", "category", "file", "message"}.

What is in it, so that the lab can check the learner's numbers (do not read this before you have done step 4):
- 30 PRs the humans approved. The AI reviewer had nothing to say on 18 of them; on the other 12 it had findings,
  and on day one each finding blocked the merge: 12 of 30, the 40 % of the incident. Eleven of those twelve carry
  only low or medium findings (style, naming, docs, test coverage); one carries a high finding the human checked
  and dismissed (a query the AI took for an injection is parameterized).
- 10 PRs the humans sent back. The AI reviewer found 8 of them, 7 with a high finding (a bug, a security hole) and
  1 with a medium one; it missed 2.
"""

import json
import random
from pathlib import Path

DATA = Path(__file__).resolve().parent

FINDINGS = {
    "style": ("low", "style", "Line longer than 100 characters."),
    "naming": ("low", "naming", "`tmp` does not say what it holds."),
    "docs": ("low", "docs", "Public function without a docstring."),
    "coverage": ("medium", "test", "No test covers the new branch."),
    "duplication": ("medium", "maintainability", "The same parsing appears in two places."),
    "bug": ("high", "bug", "Off by one: the loop never reaches the last shipment."),
    "auth": ("high", "security", "The account id comes from the ticket body, not from the authenticated session."),
    "secret": ("high", "security", "An API key is written to the log."),
    "injection": ("high", "security", "Possible SQL injection in the query built here."),
}
# (human verdict, findings, how many PRs)
SPECS = [
    ("approve", (), 18),
    ("approve", ("style",), 3),
    ("approve", ("naming", "docs"), 2),
    ("approve", ("docs",), 1),
    ("approve", ("coverage",), 3),
    ("approve", ("duplication", "style"), 2),
    ("approve", ("injection",), 1),  # the human checked: the query is parameterized
    ("request_changes", ("bug",), 3),
    ("request_changes", ("auth",), 2),
    ("request_changes", ("secret", "style"), 1),
    ("request_changes", ("bug", "coverage"), 1),
    ("request_changes", ("coverage",), 1),
    ("request_changes", (), 2),  # what the AI reviewer missed
]
TITLES = [
    "Type hints in telemetry.py", "Unit tests for the circuit breaker", "Import Callable from collections.abc",
    "A readable repr for the circuit breaker", "Retry budget read from the config", "Cache the knowledge base index",
    "Log the request id of every API call", "Split the claims runner in two", "Rename the outbox fields",
    "Faster BM25 tokenizer", "Redact phone numbers in traces", "Nightly digest: skip empty days",
    "Fix the rollout hash for new accounts", "Lower the triage model's effort", "Move prices to one table",
    "Approval expiry after two days", "Bounded thread history", "Clearer escalation reasons",
    "Remove the unused sleep parameter", "Docstrings for the policy module",
]
FILES = ["fernbrook/agent.py", "fernbrook/claims.py", "fernbrook/state.py", "fernbrook/retrieval.py",
         "fernbrook/telemetry.py", "fernbrook/policy.py", "fernbrook/nightly.py", "fernbrook/routing.py"]


def main() -> None:
    rows = [(human, keys) for human, keys, count in SPECS for _ in range(count)]
    random.Random(8).shuffle(rows)
    lines = []
    for number, (human, keys) in enumerate(rows):
        findings = [
            {"severity": severity, "category": category, "file": FILES[(number + offset) % len(FILES)], "message": text}
            for offset, (severity, category, text) in enumerate(FINDINGS[key] for key in keys)
        ]
        lines.append(json.dumps({
            "pr": 1201 + number,
            "opened": f"2026-{11 + number // 30:02d}-{1 + number % 30:02d}",
            "title": TITLES[number % len(TITLES)],
            "author": "fleet" if number % 3 == 0 else "team",
            "human": human,
            "ai": "request_changes" if findings else "approve",
            "findings": findings,
        }))
    (DATA / "fleet" / "reviews.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
