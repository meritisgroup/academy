"""The tools behind the MCP servers, run locally on the fictional data, and the one write that must happen once.

Soren's review: a retried case-reviewer opened the same query to a site twice, and the site had to answer both.
The reads below are done; the write and its key are yours.
"""

import threading
from dataclasses import dataclass

from . import data


@dataclass(frozen=True)
class QueryResult:
    query_id: str
    case_id: str
    topic: str
    created: bool  # False when the key had already been used: the first result is returned, nothing is written
    reason: str | None = None  # "duplicate_effect" on a replay


def idempotency_key_for(investigation_id: object, case_id: object, topic: object) -> str:
    """The same investigation, case and topic always give the same key. ValueError (idempotency_key_missing)
    when a part is missing or not a string."""
    raise NotImplementedError("TODO lab 3 step 4: a key from what the query is, not from its wording")


class SafetyDesk:
    """The safety database, the literature index and the labels, in memory. `queries` is the table that a
    second write would pollute: one row per query opened."""

    def __init__(self) -> None:
        source = data.signal_data()
        self.cases = {case["id"]: case for case in source["cases"]}
        self.abstracts = {abstract["id"]: abstract for abstract in source["abstracts"]}
        self.labels = {label["product"]: label for label in source["labels"]}
        self.queries: list[dict] = []
        self._by_key: dict[str, QueryResult] = {}
        self._lock = threading.Lock()  # workers run in parallel threads

    # --- reads ---

    def count_cases(self, product: str, event_term: str, period: str) -> dict:
        start, _, end = str(period).partition("/")
        selected = [case for case in self.cases.values()
                    if case["event_term"] == str(event_term).strip().casefold() and case["product"] == product
                    and case["onset_date"] is not None and start <= case["onset_date"] <= end]
        undated = [case for case in self.cases.values()
                   if case["event_term"] == str(event_term).strip().casefold() and case["onset_date"] is None]
        return {"event_term": event_term, "period": period, "cases_reported": len(selected),
                "cases_on_drug": sum(1 for case in selected if case["on_drug"]),
                "cases_without_onset_date": len(undated)}

    def list_case_ids(self, event_term: str, period: str) -> dict:
        start, _, end = str(period).partition("/")
        return {"case_ids": sorted(case["id"] for case in self.cases.values()
                                   if case["event_term"] == str(event_term).strip().casefold()
                                   and (case["onset_date"] is None or start <= case["onset_date"] <= end))}

    def get_case_summary(self, case_id: str) -> dict:
        case = self.cases.get(case_id)
        if case is None:
            return {"error": f"no case {case_id}"}
        return {key: case[key] for key in ("id", "event_term", "on_drug", "onset_date", "outcome", "missing")}

    def search_literature(self, product: str, event_term: str) -> dict:
        term = str(event_term).strip().casefold()
        return {"results": [{"id": item["id"], "title": item["title"]} for item in self.abstracts.values()
                            if term in item["terms"] or term in item["title"].casefold()]}

    def fetch_abstract(self, abstract_id: str) -> dict:
        item = self.abstracts.get(abstract_id)
        return {"error": f"no abstract {abstract_id}"} if item is None else dict(item)

    def read_label(self, product: str) -> dict:
        label = self.labels.get(product)
        return {"error": f"no label for {product}"} if label is None else dict(label)

    # --- the write ---

    def open_safety_query(self, case_id: object, topic: object, question: object,
                          idempotency_key: object) -> QueryResult:
        """Append one row to `queries` (query_id "Q-0001", "Q-0002", ...) the first time a key is seen; the same
        key again returns the first result with created False and reason "duplicate_effect". ValueError:
        idempotency_key_missing, idempotency_key_conflict (same key, other case or topic)."""
        raise NotImplementedError("TODO lab 3 step 4: one effect per idempotency key, even from 20 threads")
