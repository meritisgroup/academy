"""Structured tool errors: what went wrong, whether trying again can help, and what to do instead.

    category     example                                   retryable   the model should
    -----------  ----------------------------------------  ----------  ---------------------------------------
    transient    the repairs database timed out            yes         try once more, then hand over
    validation   a reference that does not exist          no          fix the input (ask the tenant)
    business     a booking above the limit                 no          follow the rule's redirect
    permission   another tenant's repair                   no          stop; never work around it

"Operation failed" tells the model nothing, and an empty list for a failed search tells it something false.
A search that ran and found nothing is not an error: it returns an empty result.
"""

CATEGORIES = ("transient", "validation", "business", "permission")


def tool_error(category: str, message: str, retryable: bool, next_step: str) -> dict:
    """The JSON body of a tool_result sent with is_error: true. Raises ValueError on anything it cannot vouch for."""
    if not isinstance(category, str) or category not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}, not {category!r}")
    if not isinstance(retryable, bool):
        raise ValueError("retryable must be True or False")
    if retryable and category != "transient":  # the same call fails the same way: only a transient error may pass
        raise ValueError(f"a {category} error is not retryable: the same call would fail again")
    for field, text in (("message", message), ("next_step", next_step)):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{field} must say something the model can act on")
    return {"category": category, "retryable": retryable, "message": message, "next_step": next_step}
