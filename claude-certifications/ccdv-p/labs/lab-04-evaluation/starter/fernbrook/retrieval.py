"""Knowledge base retrieval: BM25 over article sections, and the numbers that say it works.

    step        what it does                                   why
    ----------  ---------------------------------------------  ------------------------------------------
    chunk       one chunk per `##` section, title kept         a citation points at a section, and a long
                passages = paragraphs and bullets              article no longer wins by sheer size
    tokenize    lowercase words, plural/past suffixes cut      "delayed" finds "delay", "credits" "credit"
    score       BM25: idf x saturated tf x length norm         a rare word ("eori") outweighs "the"
    evaluate    precision@k and recall@k on labeled queries    compare two searches before shipping one

Run `python -m fernbrook.retrieval` to print the numbers on `data/kb-queries.json`.
"""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from . import data


@dataclass(frozen=True)
class Chunk:
    article: str  # file stem, e.g. "customs-holds"
    title: str  # the article's "# " title
    heading: str  # the "## " heading, "" for the text before the first one
    passages: tuple[str, ...]  # paragraphs and bullets: the units Claude can cite

    @property
    def source(self) -> str:
        anchor = re.sub(r"[^a-z0-9]+", "-", self.heading.lower()).strip("-")
        return f"kb/{self.article}" + (f"#{anchor}" if anchor else "")

    @property
    def label(self) -> str:
        return f"{self.title} — {self.heading}" if self.heading else self.title

    @property
    def text(self) -> str:
        return "\n".join(self.passages)


def chunk_article(article: str, markdown: str) -> list[Chunk]:
    """One chunk per `##` section; the text before the first section is a chunk of its own."""
    lines = markdown.splitlines()
    title = lines[0].lstrip("# ").strip()
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in lines[1:]:
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        else:
            sections[-1][1].append(line)
    chunks = []
    for heading, body in sections:
        passages = _passages(body)
        if passages:
            chunks.append(Chunk(article, title, heading, tuple(passages)))
    return chunks


def _passages(lines: list[str]) -> list[str]:
    """Split a section into paragraphs and list items; indented lines continue the item above."""
    passages: list[str] = []
    current: list[str] = []
    for line in lines:
        starts_item = re.match(r"(- |\d+\. )", line)
        if not line.strip() or starts_item:
            if current:
                passages.append(" ".join(current))
            current = [line.strip().removeprefix("- ")] if line.strip() else []
        else:
            current.append(line.strip())
    if current:
        passages.append(" ".join(current))
    return passages


def tokenize(text: str) -> list[str]:
    return [_stem(word) for word in re.findall(r"[a-z0-9_]+", text.lower())]


def _stem(word: str) -> str:
    # Crude on purpose: "delayed"/"delay", "disputes"/"dispute", "promised"/"promise" meet, no dependency.
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.2, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        # The title is indexed with every section so "Customs holds — Who does what" still matches "customs".
        self.docs = [Counter(tokenize(f"{c.title} {c.heading} {c.text}")) for c in chunks]
        self.lengths = [sum(doc.values()) for doc in self.docs]
        self.average_length = sum(self.lengths) / len(self.lengths)
        frequency = Counter(term for doc in self.docs for term in doc)
        n = len(chunks)
        self.idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5)) for term, df in frequency.items()}

    def score(self, terms: set[str], index: int) -> float:
        doc, norm = self.docs[index], 1 - self.b + self.b * self.lengths[index] / self.average_length
        return sum(
            self.idf[term] * doc[term] * (self.k1 + 1) / (doc[term] + self.k1 * norm) for term in terms if term in doc
        )

    def search(self, query: str, k: int) -> list[Chunk]:
        terms = set(tokenize(query))
        scored = [(self.score(terms, index), index) for index in range(len(self.chunks))]
        ranked = sorted((pair for pair in scored if pair[0] > 0), key=lambda pair: -pair[0])
        return [self.chunks[index] for _, index in ranked[:k]]


@lru_cache
def index() -> BM25:
    return BM25([chunk for name, text in data.articles().items() for chunk in chunk_article(name, text)])


def search(query: str, k: int = 2) -> list[Chunk]:
    return index().search(query, k)


def evaluate(search: Callable[[str], list[str]], queries: list[dict], k: int = 2) -> tuple[float, float]:
    """Mean precision@k and recall@k. `search` returns ranked article ids, one per hit."""
    precisions, recalls = [], []
    for item in queries:
        retrieved, relevant = search(item["query"])[:k], set(item["relevant"])
        # Precision counts hits, so two sections of one relevant article are two good hits.
        precisions.append(sum(article in relevant for article in retrieved) / k)
        recalls.append(len(set(retrieved) & relevant) / len(relevant))
    return sum(precisions) / len(queries), sum(recalls) / len(queries)


def labeled_queries() -> list[dict]:
    return json.loads((data.data_dir() / "kb-queries.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    precision, recall = evaluate(lambda query: [chunk.article for chunk in search(query)], labeled_queries())
    print(f"precision@2 = {precision:.2f}   recall@2 = {recall:.2f}   ({len(labeled_queries())} queries)")
