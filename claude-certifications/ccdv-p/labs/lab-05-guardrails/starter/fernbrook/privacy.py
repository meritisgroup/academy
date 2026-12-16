"""Personal data: what to redact before text leaves its channel, and what must never cross accounts. Lab 5, step 3."""


def redact(text: str) -> str:
    """TODO (step 3): replace e-mail addresses, phone numbers and the CRM's contact names."""
    return text


def other_accounts_in(text: str, account_id: str) -> list[str]:
    """TODO (step 3): the ids of the other accounts whose identifiers appear in the text."""
    return []


def reveals_prompt(text: str, system: str) -> bool:
    """TODO (step 3): True when the text repeats a long run of the system prompt."""
    return False
