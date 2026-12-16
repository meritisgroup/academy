"""The grounding gate: a reply that commits to something must cite where it comes from.

Rule: if the reply contains a claim marker (a number, a day or month name, "tomorrow", a credit,
refund or discount) and its text blocks carry no citation at all, it is not sent; the ticket goes
to a human as `escalated / ungrounded`.

A marker is a whole number ("150"), not a digit. Spelled-out numbers ("in two days", "next week")
are not detected: they slip through the gate.

It is deliberately coarse. It does not check that the citation supports the claim, and one
citation anywhere lets every other sentence through. It catches the reply that grounds nothing.
"""

import re

# Identifiers carry digits but state nothing: SHP-55012, ACC-1001, T-1005, and since 21 December the
# customs team's case references, CUS-2026-04417 (lab 3: the old pattern left "-04417", a "claim").
IDENTIFIER = re.compile(r"\b[A-Z]{1,4}(?:-\d+)+\b")
CLAIM = re.compile(
    r"\d+"
    r"|\b(today|tonight|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
    r"|\b(january|february|march|april|june|july|august|september|october|november|december)\b"  # not "may"
    r"|\b(credit|refund|discount|compensation|reimburse)",
    re.IGNORECASE,
)


def claims(reply: str) -> list[str]:
    """The claim markers found in a reply, identifiers left out."""
    return [match.group(0) for match in CLAIM.finditer(IDENTIFIER.sub("", reply))]


def is_grounded(reply: str, citations: list[str]) -> bool:
    return not claims(reply) or bool(citations)
