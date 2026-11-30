"""Retrieval metrics computed from evidence fragments.

For one question and a ranked list of retrieved chunks:
- hit@k: every evidence fragment appears in the top k chunks (the model had
  everything it needed). This is the main number in the course.
- any@k: at least one evidence fragment appears in the top k.
- first_rank: rank (1-based) of the first chunk that holds any evidence.
"""

from __future__ import annotations

from pydantic import BaseModel

from evals.dataset import Question, contains_evidence
from kitebox.chunking import Chunk


class RetrievalScore(BaseModel):
    id: str
    cat: str
    hit: bool
    any_hit: bool
    first_rank: int | None


def evidence_found(chunks: list[Chunk], question: Question) -> list[bool]:
    return [
        any(chunk.doc_id == ev.doc and contains_evidence(chunk.text, ev) for chunk in chunks)
        for ev in question.ev
    ]


def first_evidence_rank(chunks: list[Chunk], question: Question) -> int | None:
    for rank, chunk in enumerate(chunks, 1):
        if any(chunk.doc_id == ev.doc and contains_evidence(chunk.text, ev) for ev in question.ev):
            return rank
    return None


def score(question: Question, ranked: list[Chunk], k: int) -> RetrievalScore:
    found = evidence_found(ranked[:k], question)
    return RetrievalScore(
        id=question.id,
        cat=question.cat,
        hit=all(found),
        any_hit=any(found),
        first_rank=first_evidence_rank(ranked, question),
    )
