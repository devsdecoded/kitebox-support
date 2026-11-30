"""Lesson 6 in one function: search deeper, let a reranker reorder the shortlist, then fill the prompt.

The first search compares positions that were computed in advance, so it is fast and it never reads the
question and a chunk together. The reranker does read them together, which costs one model run per candidate:
`depth` runs for every question.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from lessons.l04_chunking.budget import fill_budget
from lessons.l04_chunking.strategies import Chunk


class PairScorer(Protocol):
    """Anything that reads a question with each text and returns one score per text (kitebox.rerank.Reranker does)."""

    def scores(self, question: str, texts: list[str]) -> list[float]: ...


def first_search(question_vector: np.ndarray, chunks: list[Chunk], vectors: np.ndarray,
                 allowed: set[str] | None = None) -> list[Chunk]:
    """Every chunk, closest first. `allowed` is a metadata filter on the page's status, for example {"current"}."""
    closest_first = np.argsort(-(vectors @ question_vector))
    return [chunks[i] for i in closest_first if allowed is None or chunks[i].status in allowed]


def retrieve_and_rerank(question: str, question_vector: np.ndarray, chunks: list[Chunk], vectors: np.ndarray,
                        reranker: PairScorer, depth: int = 30, budget: int = 4000,
                        allowed: set[str] | None = None) -> list[tuple[str, str]]:
    """The (page id, text) pieces the model will read, best first.

    The filter runs inside the first search, so it comes before the reranker and the reranker's `depth` places
    are not spent on pages that may not answer.
    """
    first = first_search(question_vector, chunks, vectors, allowed)
    candidates, rest = first[:depth], first[depth:]
    scores = reranker.scores(question, [chunk.text for chunk in candidates])
    best_first = sorted(range(len(candidates)), key=lambda i: -scores[i])
    reranked = [candidates[i] for i in best_first]
    return fill_budget(reranked + rest, budget)
