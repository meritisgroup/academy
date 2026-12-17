"""Post-tool step: contractor slots rewritten to ISO 8601 UTC before the model reads them.

Suppliers send three formats: Unix seconds (1798448400), ISO 8601 with an offset
("2026-12-29T09:00:00+00:00") and Harlow's own code "AVL-MMDD-HHMM" (UK local time, year implied).
The model must never see a raw value: a slot that cannot be read for certain is dropped and counted. That
includes a slot that cannot be a bookable time: before the request arrived, or more than a year after it
(Unix milliseconds read as seconds land a thousand years ahead).
"""

from datetime import datetime


def normalise_slots(slots: object, reference: datetime) -> tuple[list[str], int]:
    """(slots as ISO 8601 UTC strings such as "2026-12-28T09:00:00Z", number of slots dropped).

    `reference` is when the request was received: an AVL code means the next such date on or after it.
    Nothing may raise: a value the platform cannot convert (year 10000, 10**20) is a dropped slot.
    """
    # TODO step 4
    raise NotImplementedError("step 4: normalise_slots")


def normalise_result(tool_name: str, payload: object, reference: datetime) -> object:
    """Rewrite the availability of every contractor in a find_contractor result."""
    # TODO step 4: call normalise_slots on each contractor's availability, add "slots_dropped".
    raise NotImplementedError("step 4: normalise_result")
