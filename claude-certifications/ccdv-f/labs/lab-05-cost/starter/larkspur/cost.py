"""What a call costs, what a month will cost, and which model is enough: lab 5, steps 1 and 2.

The prices are in config.py: PRICES (with "cache_read", the price of a cache hit), CACHE_WRITE_5M, CACHE_WRITE_1H
and BATCH_DISCOUNT. The tests read cost_of, monthly_forecast and choose_model.
"""

from collections.abc import Mapping


def cost_of(usage: object, model: str, batch: bool = False) -> float:
    """USD for one call, from EVERY input field of `usage` (an SDK Usage or a dict with the same field names)."""
    # TODO step 1: input_tokens, cache_creation_input_tokens (or its 5m / 1h split in usage.cache_creation),
    #   cache_read_input_tokens and output_tokens, each at its price; half price in a batch; a field that is absent
    #   or None counts 0; a model with no price is an error (ValueError), never a cost of 0. If the 5m/1h split adds up to
    #   less than cache_creation_input_tokens (an all-zero split), price the whole total, never less.
    raise NotImplementedError("step 1: cost_of")


def monthly_forecast(costs: list[float], per_day: int, days: int = 30) -> float:
    """A month at `per_day` calls, from the measured cost of some sample calls."""
    # TODO step 1: the mean of the measured costs, times per_day, times days; no measured cost is an error.
    raise NotImplementedError("step 1: monthly_forecast")


def choose_model(results: Mapping, threshold: float) -> dict[str, str | None]:
    """{task: model}. `results` is {task: {model: {"slices": {slice: [passed, total]}, "cases": n, "cost_usd": x}}},
    the shape of data.model_results()["tasks"]."""
    # TODO step 2: per task, the cheapest model (measured cost per case) whose score on EVERY slice is at least
    #   `threshold`; a slice with no cases, or missing for that model, does not pass; no model passes: None. A task with no slice
    #   at all passes nothing (None). passed > total, or a negative count, is a ValueError. A run with no case is
    #   the dearest per case; a tie goes to the smaller model name.
    raise NotImplementedError("step 2: choose_model")
