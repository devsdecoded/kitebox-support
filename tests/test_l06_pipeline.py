"""Lesson 6's two-stage function: the reranker reorders only the shortlist, and a filter runs before it."""

from __future__ import annotations

import numpy as np

from lessons.l04_chunking.strategies import Chunk
from lessons.l06_rerank.pipeline import retrieve_and_rerank


def chunk(n: int, text: str, status: str = "current") -> Chunk:
    return Chunk(id=f"page-{n}#0", doc_id=f"page-{n}", title=f"Page {n}", region="all", status=status, text=text, context=text)


# Five chunks. The first search (a dot product with the question vector) ranks them 0, 1, 2, 3, 4.
CHUNKS = [chunk(0, "topic only"), chunk(1, "forum copy", "community"), chunk(2, "more topic"),
          chunk(3, "the answer"), chunk(4, "a late answer")]
VECTORS = np.array([[0.9], [0.8], [0.7], [0.6], [0.5]])
QUESTION_VECTOR = np.array([1.0])


class PrefersAnswers:
    """A stand-in reranker: a text that contains "answer" scores 1, any other text 0."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def scores(self, question: str, texts: list[str]) -> list[float]:
        self.seen = list(texts)
        return [1.0 if "answer" in text else 0.0 for text in texts]


def pages(shown: list[tuple[str, str]]) -> list[str]:
    return [doc for doc, _ in shown]


def test_the_reranker_reorders_the_shortlist_and_the_rest_keeps_its_place():
    reranker = PrefersAnswers()
    shown = retrieve_and_rerank("q", QUESTION_VECTOR, CHUNKS, VECTORS, reranker, depth=4, budget=1000)
    assert reranker.seen == ["topic only", "forum copy", "more topic", "the answer"]  # exactly the top four
    assert pages(shown) == ["page-3", "page-0", "page-1", "page-2", "page-4"]


def test_a_chunk_below_the_depth_is_never_read():
    reranker = PrefersAnswers()
    shown = retrieve_and_rerank("q", QUESTION_VECTOR, CHUNKS, VECTORS, reranker, depth=3, budget=1000)
    assert "the answer" not in reranker.seen
    assert pages(shown) == ["page-0", "page-1", "page-2", "page-3", "page-4"]  # nothing moved


def test_the_filter_runs_before_the_reranker():
    reranker = PrefersAnswers()
    shown = retrieve_and_rerank("q", QUESTION_VECTOR, CHUNKS, VECTORS, reranker, depth=3, budget=1000, allowed={"current"})
    assert reranker.seen == ["topic only", "more topic", "the answer"]  # the forum copy took none of the three places
    assert pages(shown) == ["page-3", "page-0", "page-2", "page-4"]


def test_the_budget_decides_what_the_model_reads():
    shown = retrieve_and_rerank("q", QUESTION_VECTOR, CHUNKS, VECTORS, PrefersAnswers(), depth=4, budget=15)
    assert shown == [("page-3", "the answer"), ("page-0", "topic")]  # 10 characters, then 5 of the next chunk
