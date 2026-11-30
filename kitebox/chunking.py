"""Split documents into chunks for retrieval.

Lesson 2 starts with the simplest splitter there is: fixed-size windows of
characters. Lesson 4 adds the other strategies to this module and measures them
against each other with the same golden set.
"""

from __future__ import annotations

from pydantic import BaseModel

from kitebox.corpus import Document


class Chunk(BaseModel):
    id: str  # "<doc id>#<n>"
    doc_id: str
    title: str
    region: str
    status: str
    text: str


def make_chunk(doc: Document, n: int, text: str) -> Chunk:
    return Chunk(
        id=f"{doc.id}#{n}",
        doc_id=doc.id,
        title=doc.title,
        region=doc.region,
        status=doc.status,
        text=text,
    )


def fixed_size_chunks(doc: Document, size: int = 1000, overlap: int = 0) -> list[Chunk]:
    """Cut the text every `size` characters, ignoring words, sentences and headings."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    step = size - overlap
    pieces = [doc.text[start : start + size] for start in range(0, len(doc.text), step)]
    return [make_chunk(doc, n, piece) for n, piece in enumerate(pieces) if piece.strip()]


def chunk_corpus(docs: list[Document], size: int = 1000, overlap: int = 0) -> list[Chunk]:
    return [chunk for doc in docs for chunk in fixed_size_chunks(doc, size, overlap)]
