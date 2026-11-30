"""The simplest vector index: every chunk vector in one numpy matrix.

Searching compares the question vector with every chunk vector (exact search).
For a help center of a few hundred chunks this takes well under a millisecond,
which is why lesson 2 needs no vector database. Lesson 9 shows what finally
makes one necessary.
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel

from kitebox.chunking import Chunk
from kitebox.embeddings import embed


class Hit(BaseModel):
    chunk: Chunk
    score: float


class VectorIndex:
    def __init__(self, chunks: list[Chunk], vectors: np.ndarray):
        if len(chunks) != len(vectors):
            raise ValueError("one vector per chunk")
        self.chunks = chunks
        self.vectors = vectors

    @classmethod
    def build(cls, chunks: list[Chunk], model: str | None = None) -> "VectorIndex":
        return cls(chunks, embed([c.text for c in chunks], kind="document", model=model))

    def search(self, query_vector: np.ndarray, k: int = 5) -> list[Hit]:
        scores = self.vectors @ query_vector  # cosine similarity: all rows are unit length
        top = np.argsort(-scores)[:k]
        return [Hit(chunk=self.chunks[i], score=float(scores[i])) for i in top]
