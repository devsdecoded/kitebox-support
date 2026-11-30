"""Lesson 4: the fair fight. Every strategy gets the same number of characters in the prompt.

hit@5 compares strategies at the same NUMBER of chunks, and that flatters big chunks: five whole documents
paste about 14,000 characters into the prompt, five 500-character chunks about 1,800. Here every strategy
gets the same budget of characters instead. The best-ranked chunks go in, in order, until the budget is
spent, and the chunk that does not fit is cut to the space that is left, which is what a real prompt
builder has to do. A question counts as a hit when every piece of its evidence is in what the model sees.

Differences between two strategies come with a 95% paired bootstrap interval: both strategies answer the
same questions, so we resample questions and look at how much the gap moves.

Uses only the embeddings that `lessons.l04_chunking.experiment` cached in results/l04/cache.
Run: python -m lessons.l04_chunking.budget
"""

from __future__ import annotations

import json
from collections import defaultdict

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import RESULTS, all_strategies, cached_embed

BUDGETS = (2000, 4000, 8000)  # characters of help-center text the model is shown
DEPTH = 80  # ranked chunks considered per question: enough to fill the largest budget with the smallest chunks
COMPARE = (
    ("markdown sections 1500", "recursive 500 + title"),
    ("markdown sections 1500", "markdown sections 1500, no path"),
    ("recursive 500 + title", "recursive 500"),
    ("markdown sections 1500", "whole document"),
    ("markdown sections 1500", "semantic (p90)"),
    ("fixed 1000, 200 overlap", "fixed 1000 chars"),
)


def fill_budget(ranked: list[s.Chunk], budget: int) -> list[tuple[str, str]]:
    """(document id, text) the model would see: best chunks first, the last one cut to fit the budget."""
    shown: list[tuple[str, str]] = []
    pasted: set[str] = set()
    used = 0
    for chunk in ranked:
        if chunk.context in pasted:  # parent-child: a parent already in the prompt is not pasted twice
            continue
        room = budget - used
        if room <= 0:
            break
        piece = chunk.context[:room]
        shown.append((chunk.doc_id, piece))
        pasted.add(chunk.context)
        used += len(piece)
    return shown


def sees_all_evidence(question: Question, ranked: list[s.Chunk], budget: int) -> bool:
    shown = fill_budget(ranked, budget)
    return all(any(doc == ev.doc and contains_evidence(text, ev) for doc, text in shown) for ev in question.ev)


def per_question(questions: list[Question], rankings: list[list[s.Chunk]]) -> dict[int, list[bool]]:
    return {b: [sees_all_evidence(q, r, b) for q, r in zip(questions, rankings)] for b in BUDGETS}


def summarize(questions: list[Question], results: dict[int, list[bool]]) -> dict:
    groups: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for budget, oks in results.items():
        for question, ok in zip(questions, oks):
            for group in ("ALL", f"set:{question.set}", question.cat):
                groups[group][budget].append(ok)
    return {group: {f"{b // 1000}k": round(float(np.mean(v)), 3) for b, v in by_budget.items()}
            for group, by_budget in groups.items()}


def paired_difference(a: list[bool], b: list[bool], rounds: int = 5000, seed: int = 7) -> dict:
    """Mean of a - b (hit rate points), with a 95% paired bootstrap interval over questions."""
    diff = np.array(a, dtype=float) - np.array(b, dtype=float)
    picks = np.random.default_rng(seed).integers(0, len(diff), size=(rounds, len(diff)))
    means = diff[picks].mean(axis=1)
    return {"diff": round(float(diff.mean()), 3), "low": round(float(np.percentile(means, 2.5)), 3),
            "high": round(float(np.percentile(means, 97.5)), 3)}


def compare(results: dict[str, dict[int, list[bool]]]) -> list[dict]:
    rows = []
    for a, b in COMPARE:
        for budget in BUDGETS:
            row = {"a": a, "b": b, "budget": budget, **paired_difference(results[a][budget], results[b][budget])}
            rows.append(row)
            print(f"  {a} - {b} @ {budget // 1000}k: {row['diff']:+.3f}  [{row['low']:+.3f}, {row['high']:+.3f}]")
    return rows


def main() -> None:
    docs = load_corpus()
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    qvecs = cached_embed([q.q for q in questions], "query")
    rows, results = [], {}
    for name, strategy in all_strategies().items():
        chunks = [chunk for doc in docs for chunk in strategy(doc)]
        vectors = cached_embed([c.text for c in chunks], "document")
        order = np.argsort(-(qvecs @ vectors.T), axis=1)[:, :DEPTH]
        results[name] = per_question(questions, [[chunks[i] for i in top] for top in order])
        row = {"strategy": name, "chunks": len(chunks), **summarize(questions, results[name])}
        rows.append(row)
        print(f"{name:34} ALL {row['ALL']}  docs {row['set:docs']}  customer {row['set:customer']}", flush=True)
    print(f"\n{len(questions)} questions; differences with 95% paired bootstrap intervals:")
    comparisons = compare(results)
    hit_ids = {name: {str(b): [q.id for q, ok in zip(questions, oks) if ok] for b, oks in by_budget.items()}
               for name, by_budget in results.items()}
    (RESULTS / "budget.json").write_text(json.dumps({"strategies": rows, "comparisons": comparisons}, indent=1),
                                         encoding="utf-8")
    (RESULTS / "budget-hits.json").write_text(json.dumps(hit_ids, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
