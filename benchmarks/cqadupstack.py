"""Reproduce a published retrieval score to check our pipeline: BEIR CQADupStack (android subforum).

MTEB publishes nDCG@10 for this exact task: BM25s 0.397 and Qwen3-Embedding-0.6B 0.534. If our
code (our BM25, our Ollama embeddings, our nDCG) lands near those numbers, the Kitebox numbers that
come out of the same code can be trusted. Ollama serves a Q8 quantized model, so a small gap is expected.

Run: python -m benchmarks.cqadupstack [bm25|dense|all]
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from benchmarks.download import BENCH_DIR
from kitebox.bm25 import BM25
from kitebox.embeddings import embed, qwen_instruct

DATA = BENCH_DIR / "cqadupstack-android"
RESULTS = Path(__file__).resolve().parents[1] / "results" / "benchmarks"
CACHE = RESULTS / "cache"
TASK = ("Given a question, retrieve detailed question descriptions from Stackexchange "
        "that are duplicates to the given question")  # Qwen3-Embedding evaluation/task_prompts.json


def load() -> tuple[list[str], list[str], dict[str, str], dict[str, set[str]]]:
    corpus = [json.loads(line) for line in (DATA / "corpus.jsonl").open(encoding="utf-8")]
    doc_ids = [d["_id"] for d in corpus]
    doc_texts = [f"{d.get('title', '')} {d['text']}".strip() for d in corpus]
    qrels: dict[str, set[str]] = {}
    for line in (DATA / "qrels-test.tsv").open(encoding="utf-8").read().splitlines()[1:]:
        qid, did, score = line.split("\t")
        if int(score) > 0:
            qrels.setdefault(qid, set()).add(did)
    queries = {q["_id"]: q["text"] for q in map(json.loads, (DATA / "queries.jsonl").open(encoding="utf-8"))
               if q["_id"] in qrels}
    return doc_ids, doc_texts, queries, qrels


def ndcg_at_10(ranked: list[str], relevant: set[str]) -> float:
    dcg = sum(1 / math.log2(rank + 1) for rank, d in enumerate(ranked[:10], 1) if d in relevant)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), 10) + 1))
    return dcg / ideal


def recall_at(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant)


def report(name: str, rankings: dict[str, list[str]], qrels: dict[str, set[str]]) -> dict:
    row = {
        "method": name,
        "queries": len(rankings),
        "ndcg@10": round(float(np.mean([ndcg_at_10(r, qrels[q]) for q, r in rankings.items()])), 4),
        "recall@10": round(float(np.mean([recall_at(r, qrels[q], 10) for q, r in rankings.items()])), 4),
        "recall@100": round(float(np.mean([recall_at(r, qrels[q], 100) for q, r in rankings.items()])), 4),
    }
    print(json.dumps(row), flush=True)
    return row


def cached_vectors(name: str, texts: list[str], kind: str) -> np.ndarray:
    path = CACHE / f"cqa-android-{name}.npy"
    if path.exists():
        return np.load(path)
    CACHE.mkdir(parents=True, exist_ok=True)
    vectors = embed(texts, kind=kind, batch_size=64)
    np.save(path, vectors)
    return vectors


def dense_rankings(doc_ids, doc_vectors, query_ids, query_vectors, depth=100) -> dict[str, list[str]]:
    rankings = {}
    for start in range(0, len(query_ids), 256):
        scores = query_vectors[start : start + 256] @ doc_vectors.T
        top = np.argsort(-scores, axis=1)[:, :depth]
        for qid, row in zip(query_ids[start : start + 256], top):
            rankings[qid] = [doc_ids[i] for i in row if doc_ids[i] != qid]
    return rankings


def main(which: str) -> None:
    doc_ids, doc_texts, queries, qrels = load()
    print(f"{len(doc_ids)} documents, {len(queries)} test queries", flush=True)
    rows = []
    if which in ("bm25", "all"):
        bm25 = BM25(doc_texts)
        rows.append(report("BM25 (ours)", {q: [doc_ids[i] for i, _ in bm25.search(t, 101) if doc_ids[i] != q]
                                             for q, t in queries.items()}, qrels))
    if which in ("dense", "all"):
        qids = list(queries)
        qvecs = cached_vectors("queries-instruct", qwen_instruct([queries[q] for q in qids], TASK), "raw")
        plain_docs = cached_vectors("docs-plain", doc_texts, "raw")
        rows.append(report("qwen3-embedding 0.6b, instruction on queries", dense_rankings(doc_ids, plain_docs, qids, qvecs), qrels))
        instr_docs = cached_vectors("docs-instruct", qwen_instruct(doc_texts, TASK), "raw")
        rows.append(report("qwen3-embedding 0.6b, instruction on both sides", dense_rankings(doc_ids, instr_docs, qids, qvecs), qrels))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"cqadupstack-android-{which}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
