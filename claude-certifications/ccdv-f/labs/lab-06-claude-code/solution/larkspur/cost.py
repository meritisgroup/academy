"""What a call costs, what a month will cost, and which model is enough, after lab 5.

    usage field                        what it counts                         price
    ---------------------------------  -------------------------------------  ---------------------------------
    input_tokens                       the input after the last cache          input price
                                       breakpoint (NOT the whole prompt)
    cache_creation_input_tokens        the prefix written to the cache         1.25x input (5 min), 2x (1 hour)
      cache_creation.ephemeral_5m/1h   the same, split by time to live
    cache_read_input_tokens            the prefix read from the cache          PRICES[model]["cache_read"]
    output_tokens                      the reply, thinking included            output price
    (batch=True)                       a Batches API request                   all of the above x 0.5

The whole prompt is input + cache_creation + cache_read. A cost from input_tokens alone misses the prefix.
A model with no price is an error, never a cost of 0.

    choose_model: per task, the cheapest model (measured cost per case) whose score on EVERY slice is at
    least the threshold. A slice with no cases, or missing for that model, does not pass. No model: None.
    A task with no slice at all passes nothing (None): there is nothing measured to trust. passed > total or a
    negative count is a ValueError: the numbers are wrong, and a wrong number is not a pass.
"""

from collections.abc import Mapping

from .config import BATCH_DISCOUNT, CACHE_WRITE_1H, CACHE_WRITE_5M, PRICES


def _field(record: object, name: str) -> object:
    """A usage field from an SDK object or a dict; None when it is absent."""
    if isinstance(record, Mapping):
        return record.get(name)
    return getattr(record, name, None)


def _count(record: object, name: str) -> int:
    return int(_field(record, name) or 0)


def cost_of(usage: object, model: str, batch: bool = False) -> float:
    """USD for one call, from every input field of `usage` (an SDK Usage or a dict)."""
    price = PRICES.get(model)
    if price is None:
        raise ValueError(f"no price for model {model!r}: add it to PRICES before you use it")
    split = _field(usage, "cache_creation")
    written = _count(usage, "cache_creation_input_tokens")
    split_5m, split_1h = _count(split, "ephemeral_5m_input_tokens"), _count(split, "ephemeral_1h_input_tokens")
    if split is not None and split_5m + split_1h >= written:  # the write split by time to live: a 1-hour write costs 2x
        writes = split_5m * CACHE_WRITE_5M + split_1h * CACHE_WRITE_1H
    else:  # no split, or a split that is smaller than the total (an all-zero one): never undercount the write
        writes = (written - split_5m - split_1h) * CACHE_WRITE_5M + split_5m * CACHE_WRITE_5M + split_1h * CACHE_WRITE_1H
    total = (
        (_count(usage, "input_tokens") + writes) * price["input"]
        + _count(usage, "cache_read_input_tokens") * price["cache_read"]
        + _count(usage, "output_tokens") * price["output"]
    ) / 1_000_000
    return total * BATCH_DISCOUNT if batch else total


def monthly_forecast(costs: list[float], per_day: int, days: int = 30) -> float:
    """A month at `per_day` calls, from the measured cost of some sample calls."""
    if not costs:
        raise ValueError("no measured call to forecast from")
    return sum(costs) / len(costs) * per_day * days


def _passes(slices: Mapping, required: set[str], threshold: float) -> bool:
    if not required:
        return False  # no slice measured: "every slice passes" would be true of nothing
    for name in required:
        passed, total = slices.get(name, (0, 0))
        if passed < 0 or total < 0 or passed > total:
            raise ValueError(f"slice {name!r}: {passed} passed of {total} is not a count")
        if total == 0 or passed / total < threshold:
            return False
    return True


def _per_case(run: Mapping) -> float:
    return run["cost_usd"] / run["cases"] if run.get("cases") else float("inf")


def choose_model(results: Mapping, threshold: float) -> dict[str, str | None]:
    """{task: model}. `results` is {task: {model: {"slices": {slice: [passed, total]}, "cases": n, "cost_usd": x}}}."""
    choice: dict[str, str | None] = {}
    for task, by_model in results.items():
        required = {name for run in by_model.values() for name in run["slices"]}  # every slice any run measured
        by_cost = sorted(by_model.items(), key=lambda item: (_per_case(item[1]), item[0]))
        choice[task] = next((model for model, run in by_cost if _passes(run["slices"], required, threshold)), None)
    return choice
