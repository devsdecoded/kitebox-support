"""Lesson 7 experiment: questions as customers really ask them.

1. Follow-ups ("and for the Pro?"): search with the raw last message, with the whole conversation
   pasted together, or with a standalone question the local model writes from the conversation.
2. Two questions in one message: search once, or split it into separate questions and merge.
3. HyDE: search with a made-up help-center passage instead of the question (measured on everything).
Same chunks (lesson 4's choice) and embeddings as lessons 5-6; every model output is cached in
results/l07/cache.json so re-runs only redo the search.

Run: python -m lessons.l07_followups.experiment
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from evals.dataset import Conversation, Question, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus
from kitebox.llm import chat
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed, hits

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l07"
CACHE_FILE = RESULTS / "cache.json"

REWRITE = """Rewrite the customer's LAST message as one standalone question that someone could search a store's
help center with, without seeing the conversation. Keep every detail that matters: product names, the
country or region, dates, what they want. Output only the question.

Conversation:
{history}"""
SPLIT = """The customer message below may contain more than one question. Write each question on its own line,
each one complete on its own. If there is only one question, write it once. Output only the questions.

Message: {message}"""
HYDE = """Write a short passage (3-4 sentences) from an electronics store's help center that would answer this
customer question. If you do not know the store's real policy, write a plausible one.

Question: {question}"""


class Cache:
    def __init__(self) -> None:
        self.data = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}

    def llm(self, key: str, prompt: str) -> str:
        if key not in self.data:
            self.data[key] = chat([{"role": "user", "content": prompt}], max_tokens=300).text.strip()
            RESULTS.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        return self.data[key]


def history_text(conversation: Conversation) -> str:
    return "\n".join(f"{t.role}: {t.content}" for t in conversation.turns)


def search(texts: list[str], chunks: list[s.Chunk], vectors: np.ndarray, depth: int = 10) -> list[list[s.Chunk]]:
    qvecs = cached_embed(texts, "query")
    return [[chunks[i] for i in row] for row in np.argsort(-(qvecs @ vectors.T), axis=1)[:, :depth]]


def merged_search(parts: list[list[str]], chunks, vectors, depth: int = 10) -> list[list[s.Chunk]]:
    """Search each sub-question and interleave their results, best first, without duplicates."""
    flat = [p for sub in parts for p in sub]
    results = iter(search(flat, chunks, vectors, depth))
    merged = []
    for sub in parts:
        lists = [next(results) for _ in sub]
        seen, out = set(), []
        for rank in range(depth):
            for ranked in lists:
                if rank < len(ranked) and ranked[rank].id not in seen:
                    seen.add(ranked[rank].id)
                    out.append(ranked[rank])
        merged.append(out[:depth])
    return merged


def hit_rate(questions: list[Question], ranked: list[list[s.Chunk]], k: int = 5) -> dict:
    by: dict[str, list[bool]] = defaultdict(list)
    for q, r in zip(questions, ranked):
        for group in ("ALL", f"set:{q.set}"):
            by[group].append(hits(q, r, k))
    return {g: round(float(np.mean(v)), 3) for g, v in by.items()} | {"n": len(questions)}


def run_followups(cache: Cache, chunks, vectors) -> dict:
    convs = load_all_conversations()
    questions = [c.as_question() for c in convs]
    raw = search([c.last_question for c in convs], chunks, vectors)
    joined = search([" ".join(t.content for t in c.turns if t.role == "user") for c in convs], chunks, vectors)
    rewritten = [cache.llm(f"rewrite:{c.id}", REWRITE.format(history=history_text(c))) for c in convs]
    rewrite = search(rewritten, chunks, vectors)
    return {"raw last message": hit_rate(questions, raw), "whole conversation": hit_rate(questions, joined),
            "LLM rewrite": hit_rate(questions, rewrite), "examples": dict(list(zip([c.id for c in convs], rewritten))[:8])}


def run_split(cache: Cache, chunks, vectors, questions: list[Question]) -> dict:
    multi = [q for q in questions if q.cat == "multi-question"]
    parts = [[line.strip("-• ").strip() for line in cache.llm(f"split:{q.id}", SPLIT.format(message=q.q)).splitlines()
              if line.strip()] or [q.q] for q in multi]
    return {"one search": hit_rate(multi, search([q.q for q in multi], chunks, vectors)),
            "split and merge": hit_rate(multi, merged_search(parts, chunks, vectors))}


def run_hyde(cache: Cache, chunks, vectors, questions: list[Question]) -> dict:
    passages = [cache.llm(f"hyde:{q.id}", HYDE.format(question=q.q)) for q in questions]
    vecs = cached_embed(passages, "document")  # a passage is embedded like a document
    ranked = [[chunks[i] for i in row] for row in np.argsort(-(vecs @ vectors.T), axis=1)[:, :10]]
    return {"question": hit_rate(questions, search([q.q for q in questions], chunks, vectors)),
            "HyDE passage": hit_rate(questions, ranked)}


def main() -> None:
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    vectors = cached_embed([c.text for c in chunks], "document")
    questions = [q for q in load_all_golden() if q.answerable]
    cache = Cache()
    report = {"follow-ups (hit@5)": run_followups(cache, chunks, vectors),
              "multi-question (hit@5)": run_split(cache, chunks, vectors, questions),
              "HyDE (hit@5)": run_hyde(cache, chunks, vectors, questions)}
    print(json.dumps({k: {m: v for m, v in r.items() if m != "examples"} for k, r in report.items()}, indent=1))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "followups.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
