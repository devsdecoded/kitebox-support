"""Lesson 5 at the same prompt budget as lesson 4: keywords, embeddings, and ways of merging them.

Every method ranks the same chunks (lesson 4's choice: Markdown sections with their heading path). The ranked
chunks then fill the same prompt budget with lesson 4's rule, and a question counts as solved only when every
proof line it needs is visible. Gaps between two methods come with a 95% paired bootstrap interval and the
number of questions gained and lost.

Methods:
- embeddings: cosine similarity of cached qwen3-embedding vectors (lesson 4's winner, 382 of 651 at 4k).
- BM25: kitebox.bm25 on the same chunk text (k1 1.2, b 0.75).
- RRF k=N: reciprocal rank fusion of the two rankings, each item scores 1 / (k + rank) per list.
- score fusion a=X: min-max normalise each method's scores over its top DEPTH and add them as X * dense +
  (1 - X) * keyword (the idea behind Weaviate's relativeScoreFusion; alpha is the weight of the vector side).
- BM25, stemmed: the same BM25 with an English Snowball stemmer, so "returned" and "returns" both become "return".
- RRF k=60, keyword weight 0.5: weighted RRF, the keyword list's votes count half.
- ... official only: the same ranking with community posts and archived pages removed before the budget
  is filled (a status filter, metadata rather than ranking).

Choosing a weight: alpha is picked on one half of the questions (the tuning half) and then reported on the other
half (the held-out half), so the reported gain is not a gain on the questions it was tuned on.

Uses only cached embeddings. Run: python -m lessons.l05_hybrid.budget
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_conversations, load_all_golden
from nltk.stem.snowball import SnowballStemmer

from kitebox.bm25 import BM25, reciprocal_rank_fusion, tokenize
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.budget import BUDGETS, paired_difference, sees_all_evidence
from lessons.l04_chunking.experiment import cached_embed

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l05"
DEPTH = 80
RRF_KS = (1, 10, 30, 60, 100, 300)
ALPHAS = (0.25, 0.5, 0.6, 0.7, 0.75, 0.8, 0.9)
GROUPS = ("identifier", "paraphrase", "direct", "exception", "table", "troubleshooting", "region", "stale",
          "community", "multi-hop", "follow-up", "date", "arithmetic", "multi-question", "ambiguous")
COMPARE = (
    ("RRF k=60", "embeddings"),
    ("RRF k=60", "BM25"),
    ("embeddings", "BM25"),
    ("score fusion a=0.5", "embeddings"),
    ("score fusion a=0.75", "embeddings"),
    ("RRF k=60", "score fusion a=0.5"),
    ("RRF k=60, official only", "RRF k=60"),
    ("embeddings, official only", "embeddings"),
    ("RRF k=60, official only", "embeddings, official only"),
    ("BM25, stemmed", "BM25"),
    ("RRF k=60, stemmed BM25", "RRF k=60"),
    ("RRF k=60, keyword weight 0.5", "embeddings"),
    ("score fusion a=0.75, official only", "embeddings, official only"),
)
_STEMMER = SnowballStemmer("english")


def stemmed_tokens(text: str) -> list[str]:
    return [_STEMMER.stem(word) for word in tokenize(text)]


def half(question_id: str) -> str:
    """A fixed split of the questions into a tuning half and a held-out half."""
    return "tune" if hashlib.sha256(question_id.encode()).digest()[0] % 2 == 0 else "held-out"


def minmax(scores: np.ndarray) -> np.ndarray:
    low, high = float(scores.min()), float(scores.max())
    return np.zeros_like(scores) if high == low else (scores - low) / (high - low)


def score_fusion(dense: list[tuple[int, float]], keyword: list[tuple[int, float]], alpha: float) -> list[int]:
    total: dict[int, float] = defaultdict(float)
    for pairs, weight in ((dense, alpha), (keyword, 1 - alpha)):
        ids = [i for i, _ in pairs]
        for i, value in zip(ids, minmax(np.array([v for _, v in pairs]))):
            total[i] += weight * float(value)
    return sorted(total, key=lambda i: -total[i])


def rankings(chunks: list[s.Chunk], questions: list[Question]) -> dict[str, list[list[int]]]:
    qvecs = cached_embed([q.q for q in questions], "query", cache_only=True)
    vectors = cached_embed([c.text for c in chunks], "document", cache_only=True)
    sims = qvecs @ vectors.T
    bm25 = BM25([c.text for c in chunks])
    stemmed = BM25([c.text for c in chunks], tokenizer=stemmed_tokens)
    dense_pairs, keyword_pairs = [], []
    for row, question in zip(sims, questions):
        top = np.argsort(-row)[:DEPTH]
        dense_pairs.append([(int(i), float(row[i])) for i in top])
        keyword_pairs.append(bm25.search(question.q, DEPTH))
    out = {"embeddings": [[i for i, _ in p] for p in dense_pairs], "BM25": [[i for i, _ in p] for p in keyword_pairs]}
    out["BM25, stemmed"] = [[i for i, _ in stemmed.search(q.q, DEPTH)] for q in questions]
    for k in RRF_KS:
        out[f"RRF k={k}"] = [reciprocal_rank_fusion([d, kw], k=k)[:DEPTH] for d, kw in zip(out["embeddings"], out["BM25"])]
    out["RRF k=60, stemmed BM25"] = [reciprocal_rank_fusion([d, kw])[:DEPTH]
                                     for d, kw in zip(out["embeddings"], out["BM25, stemmed"])]
    out["RRF k=60, keyword weight 0.5"] = [reciprocal_rank_fusion([d, kw], weights=[1.0, 0.5])[:DEPTH]
                                           for d, kw in zip(out["embeddings"], out["BM25"])]
    for alpha in ALPHAS:
        out[f"score fusion a={alpha}"] = [score_fusion(d, kw, alpha)[:DEPTH] for d, kw in zip(dense_pairs, keyword_pairs)]
    official = {i for i, c in enumerate(chunks) if c.status == "current"}
    for name in ("embeddings", "BM25", "RRF k=60", "score fusion a=0.75"):
        out[f"{name}, official only"] = [[i for i in r if i in official] for r in out[name]]
    return out


def first_rank(question: Question, ranked: list[s.Chunk]) -> list[int | None]:
    """Per proof line: the first rank (1 is best) of a chunk from its page that holds it whole."""
    return [next((n for n, c in enumerate(ranked, 1) if c.doc_id == ev.doc and contains_evidence(c.context, ev)), None)
            for ev in question.ev]


def tune_alpha(questions: list[Question], solved: dict[str, dict[int, list[bool]]], budget: int = 4000) -> dict:
    """Pick alpha on the tuning half, then compare it with embeddings alone on the held-out half."""
    halves = {name: [i for i, q in enumerate(questions) if half(q.id) == name] for name in ("tune", "held-out")}
    on_tune = {a: int(sum(solved[f"score fusion a={a}"][budget][i] for i in halves["tune"])) for a in ALPHAS}
    best = max(ALPHAS, key=lambda a: (on_tune[a], a))
    held = halves["held-out"]
    va = [solved[f"score fusion a={best}"][budget][i] for i in held]
    vb = [solved["embeddings"][budget][i] for i in held]
    result = {"budget": budget, "tune_n": len(halves["tune"]), "held_out_n": len(held), "solved_on_tune": on_tune,
              "embeddings_on_tune": int(sum(solved["embeddings"][budget][i] for i in halves["tune"])),
              "chosen_alpha": best, "held_out_fusion": int(sum(va)), "held_out_embeddings": int(sum(vb)),
              "gained": sum(x and not y for x, y in zip(va, vb)), "lost": sum(y and not x for x, y in zip(va, vb)),
              **paired_difference(va, vb)}
    print(f"alpha tuning @{budget // 1000}k: {result}")
    return result


def main() -> None:
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    ranked = rankings(chunks, questions)
    solved = {name: {b: [sees_all_evidence(q, [chunks[i] for i in r], b) for q, r in zip(questions, rs)]
                     for b in BUDGETS} for name, rs in ranked.items()}
    table = []
    for name, by_budget in solved.items():
        row = {"method": name, **{f"{b // 1000}k": int(sum(v)) for b, v in by_budget.items()}}
        for group in GROUPS:
            mask = [q.cat == group for q in questions]
            row[group] = {"n": sum(mask), **{f"{b // 1000}k": int(sum(ok for ok, m in zip(v, mask) if m))
                                             for b, v in by_budget.items()}}
        table.append(row)
        print(f"{name:28} 2k {row['2k']:3}  4k {row['4k']:3}  8k {row['8k']:3}   "
              f"id {row['identifier']['4k']}/{row['identifier']['n']}  region {row['region']['4k']}/{row['region']['n']}"
              f"  stale {row['stale']['4k']}/{row['stale']['n']}  comm {row['community']['4k']}/{row['community']['n']}", flush=True)
    comparisons = []
    for a, b in COMPARE:
        for budget in BUDGETS:
            for group in ("ALL",) + GROUPS:
                idx = [i for i, q in enumerate(questions) if group == "ALL" or q.cat == group]
                va = [solved[a][budget][i] for i in idx]
                vb = [solved[b][budget][i] for i in idx]
                row = {"a": a, "b": b, "budget": budget, "group": group, "n": len(idx),
                       "gained": sum(x and not y for x, y in zip(va, vb)),
                       "lost": sum(y and not x for x, y in zip(va, vb)), **paired_difference(va, vb)}
                comparisons.append(row)
                if group in ("ALL", "identifier", "paraphrase", "region", "stale", "community") and budget == 4000:
                    print(f"  {a} - {b} [{group}] @4k: {row['diff']:+.3f} [{row['low']:+.3f}, {row['high']:+.3f}]"
                          f"  +{row['gained']} -{row['lost']}")
    tuning = tune_alpha(questions, solved)
    ranks = {q.id: {"cat": q.cat, "q": q.q, **{name: first_rank(q, [chunks[i] for i in ranked[name][qi]])
                                                for name in ("embeddings", "BM25", "RRF k=60")}}
             for qi, q in enumerate(questions)}
    hits = {name: {str(b): [q.id for q, ok in zip(questions, oks) if ok] for b, oks in by_budget.items()}
            for name, by_budget in solved.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "budget.json").write_text(json.dumps({"questions": len(questions), "methods": table,
                                                     "comparisons": comparisons, "alpha_tuning": tuning}, indent=1),
                                         encoding="utf-8")
    (RESULTS / "budget-hits.json").write_text(json.dumps(hits, indent=1), encoding="utf-8")
    (RESULTS / "ranks.json").write_text(json.dumps(ranks, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
