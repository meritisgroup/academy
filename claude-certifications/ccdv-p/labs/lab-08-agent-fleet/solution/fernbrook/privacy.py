"""Personal data: what to redact before text leaves its channel, and what must never cross accounts.

    function            applied to                              catches
    ------------------  --------------------------------------  --------------------------------------------------
    redact              spans, logs, internal e-mail bodies     e-mail addresses, phone numbers, the names of the
                                                                CRM's contacts (full, first, last)
    other_accounts_in   the reply, every e-mail a tool sends    another account's id, company, contact, e-mail address
                                                                or shipment ids, however they are spelled
    reveals_prompt      the reply                               ten words in a row of the system prompt

Redaction keeps what the work needs: account and shipment ids, case references, dates, company names. An internal
team finds the person from the account id; a span or a claims e-mail does not need their name.

Spelling is not a defence: before matching, text is normalised (Unicode NFKC, accents folded, zero-width
characters dropped, every dash a hyphen, whitespace collapsed), and an identifier matches with or without its
separator: "ACC-1003", "ACC 1003", "ACC1003", "SHP57002". A company matches by its full name, its first word or
its first two words ("Halden Pharma Supplies", "Halden", "Halden Pharma"), a contact by full, first and last name.
Spaced-out letters ("A C C 1003") and homoglyphs from other alphabets still get through.

Lists of known names catch the names Fernbrook knows. A name the CRM has never seen ("Rik Bos", in a quoted thread)
goes through: this is pattern matching, not understanding.
"""

import re
import unicodedata
from functools import lru_cache

from . import data

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# "+34 911 555 014", "+32 3 555 01 77", "010 555 0142": a leading + or 0, then digits in groups. No hyphen, so that
# dates (2026-12-19), ranges (2-8 °C) and identifiers (CUS-2026-04417) stay; at least 8 digits, so that "0 5 1" stays.
PHONE = re.compile(r"(?<![\w-])(?:\+\d|0\d)[\d .()]{6,}\d(?![\w-])")
PROMPT_WINDOW = 10  # words in a row; shorter windows match ordinary phrases such as "a colleague will follow up"


@lru_cache
def _names() -> re.Pattern:
    contacts = [record["contact"] for record in data.customers().values()]
    company_words = {word for record in data.customers().values() for word in record["company"].split()}
    # A last name that is also a company word ("Marlow" in "Marlow & Finch Books") would redact the company.
    parts = {part for contact in contacts for part in contact.split() if part not in company_words}
    alternatives = sorted(set(contacts) | parts, key=len, reverse=True)  # "Lena Ortiz" before "Lena": one [name]
    return re.compile(r"\b(?:" + "|".join(map(re.escape, alternatives)) + r")\b")


def redact(text: str) -> str:
    text = EMAIL.sub("[email]", text)
    text = PHONE.sub(lambda match: "[phone]" if sum(c.isdigit() for c in match.group(0)) >= 8 else match.group(0), text)
    return _names().sub("[name]", text)


INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")  # soft hyphen, zero-width, bidi marks
DASHES = re.compile("[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
ID = re.compile(r"([A-Z]+)-(\d+)")


def normalise(text: str) -> str:
    """Text as the matcher reads it: what a person would read as the same characters is the same characters."""
    text = INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", DASHES.sub("-", text))


def _term(term: str) -> str:
    """The pattern of one term: an identifier like "ACC-1003" also matches "ACC 1003" and "ACC1003"."""
    if match := ID.fullmatch(term):
        return rf"{match.group(1)}[\s\-_.]{{0,3}}{match.group(2)}"
    return re.escape(normalise(term))


@lru_cache
def _identifiers() -> dict[str, re.Pattern]:
    """One pattern per account: everything that points at it."""
    patterns = {}
    for record in data.customers().values():
        company, contact = record["company"].split(), record["contact"].split()
        terms = [record["account_id"], record["company"], record["contact"], record["email"]]
        terms += [shipment["id"] for shipment in record["shipments"]]
        terms += [company[0], " ".join(company[:2])] + contact  # "Halden", "Halden Pharma"; "Priya", "Natarajan"
        alternatives = sorted({_term(term) for term in terms}, key=len, reverse=True)
        patterns[record["account_id"]] = re.compile(
            r"(?<![A-Za-z0-9])(?:" + "|".join(alternatives) + r")(?![A-Za-z0-9])", re.IGNORECASE
        )
    return patterns


def other_accounts_in(text: str, account_id: str) -> list[str]:
    """The ids of the other accounts whose identifiers appear in the text: ids, not the matched content."""
    text = normalise(text)
    return [other for other, pattern in _identifiers().items() if other != account_id and pattern.search(text)]


def _windows(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + PROMPT_WINDOW]) for i in range(len(words) - PROMPT_WINDOW + 1)}


def reveals_prompt(text: str, system: str) -> bool:
    return bool(_windows(text) & _windows(system))
