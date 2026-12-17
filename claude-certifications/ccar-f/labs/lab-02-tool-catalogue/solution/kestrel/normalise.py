"""Post-tool step: contractor slots rewritten to ISO 8601 UTC before the model reads them.

Suppliers send three formats: Unix seconds (1798448400), ISO 8601 with an offset
("2026-12-29T09:00:00+00:00") and Harlow's own code "AVL-MMDD-HHMM" (UK local time, year implied).
The model must never see a raw value: a slot that cannot be read for certain is dropped and counted. That
includes a slot that cannot be a bookable time: before the request arrived, or more than a year after it
(Unix milliseconds read as seconds land a thousand years ahead).
"""

import math
import re
from datetime import date, datetime, timedelta, timezone

AVL = re.compile(r"AVL-([0-9]{2})([0-9]{2})-([0-9]{2})([0-9]{2})")
HORIZON = timedelta(days=366)  # a slot further away than this is not an availability, it is a unit mistake


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _last_sunday(year: int, month: int) -> date:
    day = date(year, month + 1, 1) - timedelta(days=1)
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _uk_to_utc(local: datetime) -> datetime:
    """UK local time to UTC: British Summer Time (UTC+1) from the last Sunday of March to the last Sunday of
    October, at 01:00 UTC. Written out because Windows Python has no tz database without the tzdata package."""
    start = datetime.combine(_last_sunday(local.year, 3), datetime.min.time()).replace(hour=1, tzinfo=timezone.utc)
    end = datetime.combine(_last_sunday(local.year, 10), datetime.min.time()).replace(hour=1, tzinfo=timezone.utc)
    as_gmt = local.replace(tzinfo=timezone.utc)
    as_bst = as_gmt - timedelta(hours=1)
    return as_bst if start <= as_bst < end else as_gmt


def _avl(code: str, reference: datetime) -> datetime | None:
    match = AVL.fullmatch(code)
    if not match:
        return None
    month, day, hour, minute = (int(part) for part in match.groups())
    for year in (reference.year, reference.year + 1):  # the next such date on or after the reference day
        try:
            local = datetime(year, month, day, hour, minute)
        except ValueError:  # AVL-1340-2500, or 29 February in a year without one
            continue
        if local.date() >= reference.date():
            return _uk_to_utc(local)
    return None


def _parse(slot: object, reference: datetime) -> datetime | None:
    """The slot as an aware datetime, or None. Anything the platform cannot convert is unreadable, never an error."""
    if isinstance(slot, bool):
        return None
    try:
        if isinstance(slot, (int, float)):
            return datetime.fromtimestamp(slot, timezone.utc) if math.isfinite(slot) and slot > 0 else None
        if not isinstance(slot, str):
            return None
        text = slot.strip()
        if text.startswith("AVL-"):
            return _avl(text, reference)
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        # no offset: which clock? Unreadable, so dropped. astimezone raises OverflowError at the year 1 and 9999 edges.
        return moment.astimezone(timezone.utc) if moment.tzinfo is not None else None
    except (OverflowError, OSError, ValueError):
        return None


def normalise_slots(slots: object, reference: datetime) -> tuple[list[str], int]:
    """(slots as ISO 8601 UTC strings, number of slots dropped)."""
    if not isinstance(slots, list):
        return [], 1
    kept, dropped = [], 0
    for slot in slots:
        moment = _parse(slot, reference)
        if moment is None or not reference <= moment <= reference + HORIZON:
            dropped += 1
        else:
            kept.append(_iso(moment))
    return kept, dropped


def normalise_result(tool_name: str, payload: object, reference: datetime) -> object:
    """Rewrite the availability of every contractor in a find_contractor result."""
    if tool_name != "find_contractor" or not isinstance(payload, list):
        return payload
    rewritten = []
    for contractor in payload:
        if not isinstance(contractor, dict):  # not a contractor: nothing the model should read
            continue
        slots, dropped = normalise_slots(contractor.get("availability"), reference)
        rewritten.append({**contractor, "availability": slots, "slots_dropped": dropped})
    return rewritten
