"""Lesson 2 experiment: the first RAG pipeline, measured.

1. Retrieval: fixed 1000-character chunks, local embeddings, exact cosine search.
   Score hit@k (all evidence in the top k) for every answerable golden question.
2. Answers: top-5 chunks pasted into the prompt; every question answered, so the
   unanswerable ones show whether the model admits it does not know.

Run:  python -m lessons.l02_first_rag.experiment [retrieval|answers|all]
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from evals.dataset import Question, load_all_conversations, load_all_golden
from evals.retrieval import score
from kitebox.chunking import Chunk, chunk_corpus
from kitebox.corpus import load_corpus
from kitebox.embeddings import embed
from kitebox.llm import chat
from kitebox.vector_index import VectorIndex

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l02"
KS = (1, 3, 5, 10)
PROMPT = """You are the customer support assistant for Kitebox, an online electronics store.
Answer the customer's question using only the help-center excerpts below.
If the excerpts do not contain the answer, say you don't know and offer to connect them with a person.
Keep answers short.

{context}"""


def build_index(size: int = 1000, overlap: int = 0) -> VectorIndex:
    chunks = chunk_corpus(load_corpus(), size=size, overlap=overlap)
    print(f"{len(chunks)} chunks from the help center", flush=True)
    return VectorIndex.build(chunks)


def ranked_chunks(index: VectorIndex, questions: list[Question], depth: int = 20) -> dict[str, list[Chunk]]:
    vectors = embed([q.q for q in questions], kind="query")
    return {q.id: [h.chunk for h in index.search(v, k=depth)] for q, v in zip(questions, vectors)}


def retrieval_report(index: VectorIndex, questions: list[Question]) -> dict:
    answerable = [q for q in questions if q.answerable]
    ranked = ranked_chunks(index, answerable)
    by_cat: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for q in answerable:
        for k in KS:
            hit = score(q, ranked[q.id], k).hit
            for group in ("ALL", f"set:{q.set}", q.cat):
                by_cat[group][k].append(hit)
    report = {cat: {f"hit@{k}": round(sum(v) / len(v), 3) for k, v in ks.items()} | {"n": len(ks[1])}
              for cat, ks in by_cat.items()}
    print(json.dumps(report, indent=1))
    return report


def context_block(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[{c.id}] {c.title}\n{c.text.strip()}" for c in chunks)


def answer_all(index: VectorIndex, questions: list[Question], k: int = 5) -> list[dict]:
    """Answer every question from its top-k chunks; saved after each answer and resumable."""
    ranked = ranked_chunks(index, questions, depth=k)
    path = RESULTS / "answers.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    done = {r["id"] for r in rows}
    for i, q in enumerate(questions, 1):
        if q.id in done:
            continue
        messages = [{"role": "system", "content": PROMPT.format(context=context_block(ranked[q.id]))},
                    {"role": "user", "content": q.q}]
        result = chat(messages)
        rows.append({"id": q.id, "set": q.set, "cat": q.cat, "chunks": [c.id for c in ranked[q.id]], **result.model_dump()})
        save("answers", rows)
        if i % 25 == 0:
            print(f"{i}/{len(questions)} answered", flush=True)
    return rows


def save(name: str, data) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def main(which: str) -> None:
    questions = load_all_golden() + [c.as_question() for c in load_all_conversations()]
    index = build_index()
    if which in ("retrieval", "all"):
        save("retrieval", retrieval_report(index, questions))
    if which in ("answers", "all"):
        save("answers", answer_all(index, questions))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
