"""Lesson 5 experiment: keyword search (BM25) vs embeddings vs both fused with RRF.

Same chunks (lesson 4's choice: Markdown sections with their heading path), same questions. Scores hit@k
per question category, because the point of the lesson is WHERE each method wins: identifiers and error
codes vs paraphrased questions.

Run: python -m lessons.l05_hybrid.experiment [bm25|all]
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from evals.dataset import Question, load_all_conversations, load_all_golden
from kitebox.bm25 import BM25, reciprocal_rank_fusion
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed, hits

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l05"
KS = (1, 3, 5, 10)
DEPTH = 50


def score_rankings(name: str, rankings: list[list[int]], chunks: list[s.Chunk], questions: list[Question]) -> dict:
    by_cat: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for question, ranking in zip(questions, rankings):
        ranked = [chunks[i] for i in ranking]
        for k in KS:
            ok = hits(question, ranked, k)
            for group in ("ALL", f"set:{question.set}", question.cat):
                by_cat[group][k].append(ok)
    table = {cat: {f"hit@{k}": round(float(np.mean(v)), 3) for k, v in ks.items()} | {"n": len(ks[1])}
             for cat, ks in sorted(by_cat.items())}
    print(f"\n== {name} ==")
    for cat, row in table.items():
        print(f"  {cat:15} n={row['n']:3}  hit@1={row['hit@1']:.2f}  hit@5={row['hit@5']:.2f}  hit@10={row['hit@10']:.2f}")
    return {"method": name, **table}


def main(which: str) -> None:
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    bm25 = BM25([c.text for c in chunks])
    keyword = [[i for i, _ in bm25.search(q.q, DEPTH)] for q in questions]
    rows = [score_rankings("BM25", keyword, chunks, questions)]
    if which == "all":
        qvecs = cached_embed([q.q for q in questions], "query")
        vectors = cached_embed([c.text for c in chunks], "document")
        dense = [list(r) for r in np.argsort(-(qvecs @ vectors.T), axis=1)[:, :DEPTH]]
        rows.append(score_rankings("embeddings", dense, chunks, questions))
        fused = [reciprocal_rank_fusion([d, kw])[:DEPTH] for d, kw in zip(dense, keyword)]
        rows.append(score_rankings("hybrid (RRF k=60)", fused, chunks, questions))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"retrieval-{which}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
