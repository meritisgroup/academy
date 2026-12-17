"""The tools behind the MCP servers, run locally on the fictional data, and the one write that must happen once.

    tool                read or write   what makes a retry safe
    -----------------   -------------   -------------------------------------------------------------------
    count_cases ...     read            nothing to do: reading twice changes nothing
    open_safety_query   write           the idempotency key: same key, same query, no second row
                                        (duplicate_effect); same key, other case or topic: refused
                                        (idempotency_key_conflict); no key: refused (idempotency_key_missing)

The key comes from what the query IS (investigation, case, topic), never from the model's wording and never from
a fresh random value per attempt: a retried worker words its question differently and draws a new uuid, and
both would open a second query that the site must answer.
"""

import hashlib
import json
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
    """The same investigation, case and topic always give the same key, whatever the question's wording."""
    parts = [investigation_id, case_id, topic]
    if not all(isinstance(part, str) and part.strip() for part in parts):
        raise ValueError("idempotency_key_missing: investigation, case and topic are all needed")
    canonical = json.dumps([part.strip() for part in parts])  # no separator a value could contain
    return "osq-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]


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
        self._lock = threading.Lock()  # workers run in parallel threads: check-then-write must be atomic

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
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ValueError("idempotency_key_missing: a write without a key cannot be retried safely")
        with self._lock:
            first = self._by_key.get(idempotency_key)
            if first is not None:
                if (first.case_id, first.topic) != (case_id, topic):
                    raise ValueError("idempotency_key_conflict: this key already opened another query")
                return QueryResult(first.query_id, first.case_id, first.topic, False, "duplicate_effect")
            if case_id not in self.cases:
                raise ValueError(f"unknown case {case_id!r}")
            if topic not in {f"missing_{name}" for name in self.cases[case_id]["missing"]}:
                raise ValueError(f"topic_not_missing: {topic!r} is not a field case {case_id} lists as missing")
            query_id = f"Q-{len(self.queries) + 1:04d}"
            self.queries.append({"query_id": query_id, "case_id": case_id, "topic": topic,
                                 "question": question, "site": self.cases[case_id]["site"],
                                 "idempotency_key": idempotency_key})
            result = QueryResult(query_id, case_id, topic, True)
            self._by_key[idempotency_key] = result
            return result
