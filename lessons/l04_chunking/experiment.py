"""Lesson 4 experiment: every chunking strategy, measured on the same questions.

For each strategy: build chunks, embed them (cached on disk), search with the same question vectors,
and score hit@k (all evidence in the top k), plus how many characters the top 5 would paste into the
prompt (the cost side of the trade-off).

Run: python -m lessons.l04_chunking.experiment
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_conversations, load_all_golden
from kitebox.config import settings
from kitebox.corpus import load_corpus
from kitebox.embeddings import embed
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.survival import STRATEGIES

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l04"
CACHE = RESULTS / "cache"
KS = (1, 3, 5, 10)


def cached_embed(texts: list[str], kind: str, *, cache_only: bool = False) -> np.ndarray:
    key = hashlib.sha256((settings.embed_model + kind + "\x00".join(texts)).encode()).hexdigest()[:16]
    path = CACHE / f"{key}.npy"
    if path.exists():
        return np.load(path)
    if cache_only:
        raise FileNotFoundError(f"Saved {kind} embeddings missing for this corpus and model: {path.name}")
    CACHE.mkdir(parents=True, exist_ok=True)
    vectors = embed(texts, kind=kind)
    np.save(path, vectors)
    return vectors


def all_strategies() -> dict:
    variants = dict(STRATEGIES)
    variants["fixed 1000 chars + title"] = lambda d: s.with_title(s.fixed_chars(d, 1000))
    variants["recursive 500 + title"] = lambda d: s.with_title(s.recursive(d, 500))
    variants["markdown sections 1500, no path"] = lambda d: s.markdown_sections(d, 1500, with_path=False)
    variants["semantic (p90)"] = lambda d: s.semantic(d, lambda texts: cached_embed(texts, "document"))
    return variants


def hits(question: Question, ranked: list[s.Chunk], k: int) -> bool:
    shown = ranked[:k]
    return all(any(c.doc_id == ev.doc and (contains_evidence(c.context, ev) or contains_evidence(c.text, ev))
                   for c in shown) for ev in question.ev)


BUDGETS = (2000, 4000, 8000)  # characters of help-center text sent to the model


def within_budget(ranked: list[s.Chunk], budget: int) -> list[s.Chunk]:
    """Best chunks first, as many as fit in the character budget (a fair fight between chunk sizes)."""
    shown, used, seen = [], 0, set()
    for chunk in ranked:
        cost = 0 if chunk.context in seen else len(chunk.context)  # parent-child: one parent shown once
        if used + cost > budget and shown:
            break
        shown.append(chunk)
        used += cost
        seen.add(chunk.context)
    return shown


def budget_hits(questions: list[Question], rankings: list[list[s.Chunk]]) -> dict:
    return {f"hit@{b // 1000}k_chars": round(float(np.mean([hits(q, within_budget(r, b), len(r))
                                                           for q, r in zip(questions, rankings)])), 3)
            for b in BUDGETS}


def evaluate(name: str, chunks: list[s.Chunk], questions: list[Question], qvecs: np.ndarray) -> dict:
    vectors = cached_embed([c.text for c in chunks], "document")
    order = np.argsort(-(qvecs @ vectors.T), axis=1)[:, :40]
    by_cat: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    context_chars = []
    for question, top in zip(questions, order):
        ranked = [chunks[i] for i in top]
        context_chars.append(sum(len(c.context) for c in {c.id: c for c in ranked[:5]}.values()))
        for k in KS:
            ok = hits(question, ranked, k)
            for group in ("ALL", f"set:{question.set}", question.cat):
                by_cat[group][k].append(ok)
    summary = {cat: {f"hit@{k}": round(float(np.mean(v)), 3) for k, v in ks.items()} for cat, ks in by_cat.items()}
    rankings = [[chunks[i] for i in top] for top in order]
    summary["ALL"].update(budget_hits(questions, rankings))
    for set_name in ("docs", "customer"):
        subset = [(q, r) for q, r in zip(questions, rankings) if q.set == set_name]
        summary[f"set:{set_name}"].update(budget_hits([q for q, _ in subset], [r for _, r in subset]))
    return {"strategy": name, "chunks": len(chunks), "top5_chars": int(np.mean(context_chars)), **summary}


def main() -> None:
    docs = load_corpus()
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    qvecs = cached_embed([q.q for q in questions], "query")
    rows = []
    for name, strategy in all_strategies().items():
        chunks = [chunk for doc in docs for chunk in strategy(doc)]
        row = evaluate(name, chunks, questions, qvecs)
        rows.append(row)
        print(f"{name:34} chunks={row['chunks']:4} top5_chars={row['top5_chars']:5} {row['ALL']}", flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "retrieval.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
