"""Lesson 2 live demos: one question at a time through the first RAG pipeline, with every number the video shows.

For each question it prints and saves: the top-5 chunks with their cosine scores, the answer, the tokens the model read, the
seconds it took, and the timings of the retrieval steps. Five questions: lesson 1's earbuds question, a clean success, a stale-page
failure, a retrieval miss and an invented answer (all real golden questions). A throw-away call first warms the model up.

Run:  python -m lessons.l02_first_rag.demo
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from evals.dataset import Question, load_all_conversations, load_all_golden
from kitebox.chunking import chunk_corpus
from kitebox.corpus import load_corpus
from kitebox.embeddings import embed
from kitebox.llm import chat
from kitebox.vector_index import VectorIndex
from lessons.l02_first_rag.experiment import PROMPT, context_block

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l02"
EARBUDS = "I opened my Kite Buds 2 and I don't like them. Can I return them? I'm in the US."
GOLDEN_IDS = {"success": "shp-09", "stale": "sit-x005", "miss": "sit-p055", "invented": "un-05"}


def build_index() -> tuple[VectorIndex, dict]:
    """The 778-chunk index; its vectors are cached next to the results so a re-run takes seconds."""
    chunks = chunk_corpus(load_corpus(), size=1000, overlap=0)
    cache = RESULTS / "cache" / "fixed1000.npy"
    started = time.perf_counter()
    if cache.exists():
        vectors, source = np.load(cache), "cache"
    else:
        vectors, source = embed([c.text for c in chunks], kind="document"), "embedded"
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, vectors)
    facts = {"chunks": len(chunks), "dimensions": int(vectors.shape[1]), "megabytes": round(vectors.nbytes / 1e6, 2),
             "seconds_to_build": round(time.perf_counter() - started, 1), "vectors_from": source}
    return VectorIndex(chunks, vectors), facts


def best_rank(index: VectorIndex, query: np.ndarray, doc_ids: set[str]) -> dict | None:
    """Where the best chunk of the answering page(s) ranks among all chunks, and its score."""
    scores = index.vectors @ query
    order = np.argsort(-scores)
    for rank, i in enumerate(order, 1):
        if index.chunks[i].doc_id in doc_ids:
            return {"rank": rank, "of": len(order), "id": index.chunks[i].id, "score": round(float(scores[i]), 3)}
    return None


def ask(index: VectorIndex, text: str, k: int = 5, evidence_docs: set[str] | None = None) -> dict:
    t0 = time.perf_counter()
    query = embed([text], kind="query")[0]
    t1 = time.perf_counter()
    hits = index.search(query, k=k)
    where = best_rank(index, query, evidence_docs) if evidence_docs else None
    t2 = time.perf_counter()
    result = chat([{"role": "system", "content": PROMPT.format(context=context_block([h.chunk for h in hits]))},
                   {"role": "user", "content": text}])
    return {
        "question": text,
        "embed_question_ms": round((t1 - t0) * 1000), "search_ms": round((t2 - t1) * 1000, 2),
        "hits": [{"id": h.chunk.id, "title": h.chunk.title, "status": h.chunk.status, "score": round(h.score, 3),
                  "chars": len(h.chunk.text)} for h in hits],
        "context_chars": sum(len(h.chunk.text) for h in hits), "answering_page_rank": where,
        "answer": result.text, "prompt_tokens": result.prompt_tokens, "output_tokens": result.output_tokens,
        "finish_reason": result.finish_reason, "seconds": round(result.seconds, 1),
    }


def main() -> None:
    index, facts = build_index()
    print(json.dumps(facts))
    golden: dict[str, Question] = {q.id: q for q in load_all_golden() + [c.as_question() for c in load_all_conversations()]}
    ask(index, "Do you ship to Canada?")  # warm-up: the first call loads the model, which would inflate the first timing
    out = {"index": facts, "demos": {"earbuds": ask(index, EARBUDS)}}
    for name, qid in GOLDEN_IDS.items():
        out["demos"][name] = {"id": qid, "reference_answer": golden[qid].a, **ask(index, golden[qid].q, evidence_docs={e.doc for e in golden[qid].ev})}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "demos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, demo in out["demos"].items():
        print(f"\n== {name}: {demo['question']}")
        for hit in demo["hits"]:
            print(f"   {hit['score']:.3f}  {hit['id']:42s} {hit['status']:9s} {hit['title']}")
        print(f"   read {demo['prompt_tokens']} tokens, {demo['seconds']} s, search {demo['search_ms']} ms\n   -> {demo['answer'][:300]!r}")


if __name__ == "__main__":
    main()
