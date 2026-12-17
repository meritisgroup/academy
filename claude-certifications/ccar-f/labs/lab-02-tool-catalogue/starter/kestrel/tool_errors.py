"""Structured tool errors: what went wrong, whether trying again can help, and what to do instead.

Today the tools answer "Operation failed", or worse, an empty list when the repairs database did not answer.
"""

CATEGORIES = ("transient", "validation", "business", "permission")


def tool_error(category: str, message: str, retryable: bool, next_step: str) -> dict:
    """The JSON body of a tool_result sent with is_error: true. Raises ValueError on anything it cannot vouch for."""
    raise NotImplementedError("TODO step 3: {category, retryable, message, next_step}, checked")
