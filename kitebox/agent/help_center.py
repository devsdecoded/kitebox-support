"""Help-center search for the agent: lesson 4's best chunking plus vector search.

The agent gets the same retrieval the course built earlier, wrapped as something a tool can
call. The index is built once per process; chunk vectors are cached on disk by lesson 4's
``cached_embed``, so only the first run pays for embedding the corpus.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache

import numpy as np
from pydantic import BaseModel

from kitebox.corpus import Document, load_corpus
from kitebox.store.models import Region
from lessons.l04_chunking import strategies
from lessons.l04_chunking.experiment import cached_embed

CHUNK_SIZE = 500
RESULT_COUNT = 5
Embedder = Callable[[list[str], str], np.ndarray]


class HelpChunk(BaseModel):
    """What the model sees of one retrieved passage."""

    id: str
    title: str
    text: str


class HelpCenterIndex:
    """Chunks of the current help-center articles, searchable by meaning."""

    def __init__(self, documents: list[Document], embedder: Embedder = cached_embed) -> None:
        self._embedder = embedder
        self._documents = {doc.id: doc for doc in documents}
        self._chunks = [chunk for doc in documents for chunk in strategies.recursive(doc, CHUNK_SIZE)]
        self._vectors = embedder([chunk.text for chunk in self._chunks], "document")

    def search(self, query: str, region: Region, count: int = RESULT_COUNT) -> list[HelpChunk]:
        """The best passages for a question, from pages that apply to the customer's region."""
        scores = self._vectors @ self._embedder([query], "query")[0]
        hits = []
        for position in np.argsort(-scores):
            chunk = self._chunks[position]
            if self._applies(self._documents[chunk.doc_id], region):
                hits.append(HelpChunk(id=chunk.id, title=chunk.title, text=chunk.context))
            if len(hits) == count:
                break
        return hits

    @staticmethod
    def _applies(document: Document, region: Region) -> bool:
        """Archived pages are history, and a page for the other region would give a wrong answer."""
        return (document.source == "help_center" and document.status == "current"
                and document.region in ("all", region.value))


@cache
def default_index() -> HelpCenterIndex:
    """The index over the real corpus; the whole corpus is chunked so lesson 4's vector cache is reused."""
    return HelpCenterIndex(load_corpus())
