"""Knowledge base retrieval. Lab 2, step 1: measure it, then make it good enough to ship.

Run `python -m fernbrook.retrieval` to print the numbers on `data/kb-queries.json`.
"""

import json
import re
from dataclasses import dataclass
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
    """TODO (step 1): one chunk per `##` section, each passage a paragraph or a list item."""
    title = markdown.splitlines()[0].lstrip("# ").strip()
    return [Chunk(article, title, "", (markdown,))]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", text.lower()))


def search(query: str, k: int = 2) -> list[Chunk]:
    """TODO (step 1): the keyword overlap of lab 1. Replace it with BM25 over the chunks."""
    wanted = _words(query)
    chunks = [chunk for name, text in data.articles().items() for chunk in chunk_article(name, text)]
    scored = sorted(
        ((len(wanted & _words(chunk.text)), chunk) for chunk in chunks),
        key=lambda pair: (pair[0], pair[1].article),
        reverse=True,
    )
    return [chunk for score, chunk in scored[:k] if score > 0]


def evaluate(search: Callable[[str], list[str]], queries: list[dict], k: int = 2) -> tuple[float, float]:
    """TODO (step 1): mean precision@k and recall@k. `search` returns ranked article ids, one per hit."""
    return 0.0, 0.0


def labeled_queries() -> list[dict]:
    return json.loads((data.data_dir() / "kb-queries.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    precision, recall = evaluate(lambda query: [chunk.article for chunk in search(query)], labeled_queries())
    print(f"precision@2 = {precision:.2f}   recall@2 = {recall:.2f}   ({len(labeled_queries())} queries)")
