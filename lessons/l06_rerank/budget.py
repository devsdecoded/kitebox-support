"""Lesson 6 at the same prompt budget as lessons 4 and 5: does a reranker put more answers in front of the model?

A reranker reads the question together with one candidate chunk and returns one relevance score. Because each
pair is scored on its own, the scores are saved once (results/l06/scores, made by plan/jobs/kaggle_l06) and
every ranking here is replayed from them without a model:

- embeddings: the first-stage ranking (lesson 4's chunks, lesson 5's baseline, 382 of 651 at 4k).
- embeddings + <model> top N: the top N candidates re-sorted by the reranker, the rest left in their order.
- RRF k=60 + <model> top N: the same with lesson 5's merged list as the first stage.
- both lists + <model>: the top HALF of the meaning list and of the word list, pooled and re-sorted.
- ..., official only: forum posts and archived pages removed before the reranker sees the candidates.
- perfect reranker top N: every candidate that holds a proof line moved to the front. No model can do better
  with those N candidates, so it is the ceiling a reranker works under.

The ranked chunks then fill the prompt budget with lesson 4's rule, and a question counts as solved only when
every proof line it needs is visible. Gaps come with a 95% paired bootstrap interval and gained/lost counts.
Choosing a depth: N is picked on the tuning half of the questions and reported on the held-out half.

Run: python -m lessons.l06_rerank.budget
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_conversations, load_all_golden
from kitebox.bm25 import BM25, reciprocal_rank_fusion
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.budget import BUDGETS, fill_budget, paired_difference, sees_all_evidence
from lessons.l04_chunking.experiment import cached_embed, hits
from lessons.l05_hybrid.budget import GROUPS, half

# KITEBOX_L06_RESULTS points both at another folder (a trial run that must not replace the lesson's numbers).
RESULTS = Path(os.getenv("KITEBOX_L06_RESULTS", Path(__file__).resolve().parents[2] / "results" / "l06"))
SCORES = RESULTS / "scores"
DEPTHS = (5, 10, 20, 30, 50, 80)
MAIN_DEPTH = 30
HALF = 40  # "both lists": this many candidates from each first-stage list


def sigmoid(x: float) -> float:
    return float(1 / (1 + np.exp(-x)))


class ScoreBook:
    """The saved reranker scores: one number per (question, candidate chunk) pair."""

    def __init__(self) -> None:
        pairs = json.loads((SCORES / "pairs.json").read_text(encoding="utf-8"))
        self.question_ids: list[str] = pairs["question_ids"]
        self.candidates: list[list[int]] = pairs["candidates"]
        self.dense_depth: list[int] = pairs["dense_depth"]
        self.truncation: list[dict] = pairs["truncation"]
        self.run = json.loads((SCORES / "run.json").read_text(encoding="utf-8"))
        self.models = [name for name in self.run["models"] if (SCORES / f"scores-{name}.npy").exists()]
        self._by_model: dict[str, list[dict[int, float]]] = {}
        for name in self.models:
            flat = np.load(SCORES / f"scores-{name}.npy")
            rows, at = [], 0
            for cands in self.candidates:
                rows.append({c: float(v) for c, v in zip(cands, flat[at:at + len(cands)])})
                at += len(cands)
            if at != len(flat):
                raise ValueError(f"scores-{name}.npy has {len(flat)} scores for {at} pairs")
            self._by_model[name] = rows

    def score(self, model: str, question: int) -> dict[int, float]:
        return self._by_model[model][question]

    def scored(self, question: int) -> set[int]:
        return set(self.candidates[question])


def rerank(first: list[int], scores: dict[int, float], depth: int) -> list[int]:
    """The top `depth` of a first-stage list sorted by reranker score; everything below keeps its order."""
    head = sorted(first[:depth], key=lambda c: -scores[c])
    return head + first[depth:]


def perfect(first: list[int], question: Question, chunks: list[s.Chunk], depth: int) -> list[int]:
    """The best any reranker could do with these candidates: every chunk that holds a proof line goes first."""
    def holds(c: int) -> bool:
        return any(chunks[c].doc_id == ev.doc and contains_evidence(chunks[c].context, ev) for ev in question.ev)

    head = first[:depth]
    return [c for c in head if holds(c)] + [c for c in head if not holds(c)] + first[depth:]


def first_search(book: ScoreBook, chunks: list[s.Chunk], questions: list[Question], depth: int = 80) -> list[list[int]]:
    """The first-stage order, computed exactly as lesson 5 does (one matrix product, one argsort per row).

    Archived copies have the same text as the current page, so their similarities tie, and the order of a tie decides
    which of the two is pasted first. Keeping lesson 5's order keeps its baseline. Every chunk in it must have a saved score.
    """
    qvecs = cached_embed([q.q for q in questions], "query", cache_only=True)
    vectors = cached_embed([c.text for c in chunks], "document", cache_only=True)
    dense = [[int(i) for i in np.argsort(-row)[:depth]] for row in qvecs @ vectors.T]
    unscored = sum(c not in book.scored(i) for i, row in enumerate(dense) for c in row)
    if unscored:
        raise ValueError(f"{unscored} first-stage chunks have no saved reranker score: rebuild the scoring kit")
    return dense


def build_rankings(book: ScoreBook, chunks: list[s.Chunk], questions: list[Question], dense: list[list[int]],
                   keyword: list[list[int]]) -> dict[str, list[list[int]]]:
    rrf = [reciprocal_rank_fusion([d, kw])[:80] for d, kw in zip(dense, keyword)]
    pooled = [reciprocal_rank_fusion([d[:HALF], kw[:HALF]]) for d, kw in zip(dense, keyword)]
    official = {i for i, c in enumerate(chunks) if c.status == "current"}
    out: dict[str, list[list[int]]] = {"embeddings": dense, "RRF k=60": rrf,
                                       "embeddings, official only": [[c for c in d if c in official] for d in dense]}
    for depth in DEPTHS:
        out[f"perfect reranker top {depth}"] = [perfect(d, q, chunks, depth) for d, q in zip(dense, questions)]
    for model in book.models:
        for depth in DEPTHS:
            out[f"embeddings + {model} top {depth}"] = [rerank(d, book.score(model, i), depth) for i, d in enumerate(dense)]
        out[f"RRF k=60 + {model} top {MAIN_DEPTH}"] = [rerank(r, book.score(model, i), MAIN_DEPTH) for i, r in enumerate(rrf)]
        out[f"both lists + {model}"] = [rerank(p, book.score(model, i), len(p)) + [c for c in dense[i] if c not in set(p)]
                                        for i, p in enumerate(pooled)]
        out[f"embeddings, official only + {model} top {MAIN_DEPTH}"] = [
            rerank(d, book.score(model, i), MAIN_DEPTH) for i, d in enumerate(out["embeddings, official only"])]
    return out


def keyword_lists(chunks: list[s.Chunk], questions: list[Question]) -> list[list[int]]:
    """BM25's own top 80 per question, rebuilt with the same index the scoring kit used."""
    bm25 = BM25([c.text for c in chunks])
    return [[i for i, _ in bm25.search(q.q, 80)] for q in questions]


def first_rank(question: Question, ranked: list[s.Chunk]) -> list[int | None]:
    return [next((n for n, c in enumerate(ranked, 1) if c.doc_id == ev.doc and contains_evidence(c.context, ev)), None)
            for ev in question.ev]


def compare(a: list[bool], b: list[bool]) -> dict:
    return {"gained": sum(x and not y for x, y in zip(a, b)), "lost": sum(y and not x for x, y in zip(a, b)),
            **paired_difference(a, b)}


def tune_depth(model: str, questions: list[Question], solved: dict[str, dict[int, list[bool]]], budget: int = 4000) -> dict:
    """Pick the candidate depth on the tuning half, then compare it with embeddings alone on the held-out half."""
    halves = {name: [i for i, q in enumerate(questions) if half(q.id) == name] for name in ("tune", "held-out")}
    on_tune = {d: int(sum(solved[f"embeddings + {model} top {d}"][budget][i] for i in halves["tune"])) for d in DEPTHS}
    best = max(DEPTHS, key=lambda d: (on_tune[d], -d))
    held = halves["held-out"]
    va = [solved[f"embeddings + {model} top {best}"][budget][i] for i in held]
    vb = [solved["embeddings"][budget][i] for i in held]
    return {"model": model, "budget": budget, "tune_n": len(halves["tune"]), "held_out_n": len(held),
            "solved_on_tune": on_tune, "embeddings_on_tune": int(sum(solved["embeddings"][budget][i] for i in halves["tune"])),
            "chosen_depth": best, "held_out_reranked": int(sum(va)), "held_out_embeddings": int(sum(vb)), **compare(va, vb)}


def score_facts(book: ScoreBook, chunks: list[s.Chunk], questions: list[Question], dense: list[list[int]]) -> dict:
    """What the raw scores look like: for the chunks that hold a proof line, and for the best wrong chunk."""
    out = {}
    for model in book.models:
        proof, best_wrong, top_is_proof = [], [], 0
        for i, question in enumerate(questions):
            scores = book.score(model, i)
            head = dense[i][:MAIN_DEPTH]
            holders = [c for c in head if any(chunks[c].doc_id == ev.doc and contains_evidence(chunks[c].context, ev)
                                              for ev in question.ev)]
            others = [c for c in head if c not in holders]
            proof += [sigmoid(scores[c]) for c in holders]
            if others:
                best_wrong.append(sigmoid(max(scores[c] for c in others)))
            if holders and others:
                top_is_proof += max(scores[c] for c in holders) > max(scores[c] for c in others)
        proof_arr, wrong_arr = np.array(proof), np.array(best_wrong)
        out[model] = {
            "proof_chunks": len(proof), "proof_below_0.5": int((proof_arr < 0.5).sum()), "proof_below_0.1": int((proof_arr < 0.1).sum()),
            "proof_median": round(float(np.median(proof_arr)), 3),
            "best_wrong_median": round(float(np.median(wrong_arr)), 3), "best_wrong_above_0.5": int((wrong_arr > 0.5).sum()),
            "questions_with_wrong_chunks": len(best_wrong), "top_scored_holds_proof": int(top_is_proof)}
    return out


def unanswerable_facts(book: ScoreBook, n_answerable: int) -> dict:
    """Does the best score tell a question the pages can answer from one they cannot? (Word-list candidates only,
    because those are the candidates both groups have.)"""
    out = {}
    for model in book.models:
        tops = []
        for i, cands in enumerate(book.candidates):
            words = cands[book.dense_depth[i]:] if i >= n_answerable else None
            scores = book.score(model, i)
            pool = words if words is not None else cands
            tops.append(max(scores[c] for c in pool) if pool else float("-inf"))
        yes, no = np.array(tops[:n_answerable]), np.array(tops[n_answerable:])
        if not len(no):
            continue
        auc = float(np.mean([(y > x) + 0.5 * (y == x) for y in yes for x in no]))
        out[model] = {"answerable": len(yes), "unanswerable": len(no), "auc_top_score": round(auc, 3),
                      "answerable_top_median": round(sigmoid(float(np.median(yes))), 3),
                      "unanswerable_top_median": round(sigmoid(float(np.median(no))), 3),
                      "unanswerable_top_above_0.5": int((no > 0).sum())}
    return out


def truncation_facts(book: ScoreBook) -> dict:
    out = {}
    for model in book.models:
        path = SCORES / f"truncation-{model}.json"
        if not path.exists():
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        limits = sorted({int(key.split("@")[1]) for key in rows[0] if key.startswith("as_is@")})
        shortest = limits[0]
        cut_at_shortest = [r for r in rows if not r[f"visible@{shortest}"]]
        out[model] = {}
        for limit in limits:
            hidden = [r for r in rows if not r[f"visible@{limit}"]]
            seen = [r for r in rows if r[f"visible@{limit}"]]

            def med(group: list[dict], key: str) -> float | None:
                return round(sigmoid(float(np.median([r[key] for r in group]))), 3) if group else None

            out[model][str(limit)] = {
                "pages": len(rows), "proof_hidden": len(hidden), "proof_visible": len(seen),
                "hidden_rose_when_moved_up": sum(r[f"proof_first@{limit}"] > r[f"as_is@{limit}"] for r in hidden),
                "hidden_as_is_median": med(hidden, f"as_is@{limit}"), "hidden_proof_first_median": med(hidden, f"proof_first@{limit}"),
                "hidden_section_median": med(hidden, "section"),
                "visible_as_is_median": med(seen, f"as_is@{limit}"), "visible_proof_first_median": med(seen, f"proof_first@{limit}"),
                "hidden_as_is_below_section": sum(r[f"as_is@{limit}"] < r["section"] for r in hidden),
                # The pages whose proof is past the SHORTEST limit, scored as they are at this limit: the same pages
                # at every limit, so a longer limit can be compared with the short one.
                "cut_at_shortest_pages": len(cut_at_shortest),
                "cut_at_shortest_as_is_median": med(cut_at_shortest, f"as_is@{limit}"),
                "cut_at_shortest_rose": sum(r[f"as_is@{limit}"] > r[f"as_is@{shortest}"] for r in cut_at_shortest),
            }
    return out


def main() -> None:
    book = ScoreBook()
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    if [q.id for q in questions] != book.question_ids[: len(questions)]:
        raise ValueError("the saved scores were made for a different question list")
    keyword = keyword_lists(chunks, questions)
    dense = first_search(book, chunks, questions)
    ranked = build_rankings(book, chunks, questions, dense, keyword)
    solved = {name: {b: [sees_all_evidence(q, [chunks[i] for i in r], b) for q, r in zip(questions, rs)] for b in BUDGETS}
              for name, rs in ranked.items()}

    table = []
    for name, rs in ranked.items():
        row = {"method": name, **{f"{b // 1000}k": int(sum(v)) for b, v in solved[name].items()}}
        for k in (1, 4, 5):
            row[f"hit@{k}"] = round(float(np.mean([hits(q, [chunks[i] for i in r], k) for q, r in zip(questions, rs)])), 3)
        row["top4_chars"] = int(np.mean([sum(len(chunks[i].context) for i in r[:4]) for r in rs]))
        row["top5_status"] = dict(Counter(chunks[i].status for r in rs for i in r[:5]))
        row["pieces_in_4k"] = round(float(np.mean([len(fill_budget([chunks[i] for i in r], 4000)) for r in rs])), 1)
        for group in GROUPS:
            mask = [q.cat == group for q in questions]
            row[group] = {"n": sum(mask), **{f"{b // 1000}k": int(sum(ok for ok, m in zip(v, mask) if m))
                                             for b, v in solved[name].items()}}
        table.append(row)
        print(f"{name:52} 2k {row['2k']:3}  4k {row['4k']:3}  8k {row['8k']:3}  hit@4 {row['hit@4']:.3f}  top4 {row['top4_chars']:4} ch"
              f"  stale {row['stale']['4k']}/{row['stale']['n']}  id {row['identifier']['4k']}/{row['identifier']['n']}", flush=True)

    pairs = [("RRF k=60", "embeddings")]
    for model in book.models:
        main_name = f"embeddings + {model} top {MAIN_DEPTH}"
        pairs += [(f"embeddings + {model} top {d}", "embeddings") for d in DEPTHS]
        pairs += [(f"RRF k=60 + {model} top {MAIN_DEPTH}", main_name), (f"both lists + {model}", main_name),
                  (f"embeddings, official only + {model} top {MAIN_DEPTH}", "embeddings, official only"),
                  (f"embeddings, official only + {model} top {MAIN_DEPTH}", main_name)]
    pairs += [(f"embeddings + {a} top {MAIN_DEPTH}", f"embeddings + {b} top {MAIN_DEPTH}")
              for a in book.models for b in book.models if a != b]
    pairs += [("embeddings, official only", "embeddings")]
    comparisons = []
    for a, b in pairs:
        for budget in BUDGETS:
            for group in ("ALL",) + GROUPS:
                idx = [i for i, q in enumerate(questions) if group == "ALL" or q.cat == group]
                row = {"a": a, "b": b, "budget": budget, "group": group, "n": len(idx),
                       **compare([solved[a][budget][i] for i in idx], [solved[b][budget][i] for i in idx])}
                comparisons.append(row)
                if group == "ALL" and b in ("embeddings", "embeddings, official only") and f"top {MAIN_DEPTH}" in a + " top 30":
                    print(f"  {a} - {b} @{budget // 1000}k: {100 * row['diff']:+.1f} [{100 * row['low']:+.1f}, {100 * row['high']:+.1f}]"
                          f"  +{row['gained']} -{row['lost']}")

    ceiling = {str(d): {"candidates_hold_every_proof": int(sum(
        all(any(chunks[c].doc_id == ev.doc and contains_evidence(chunks[c].context, ev) for c in dense[i][:d]) for ev in q.ev)
        for i, q in enumerate(questions)))} for d in DEPTHS}
    tuning = [tune_depth(model, questions, solved) for model in book.models]
    facts = {"scores": score_facts(book, chunks, questions, dense), "unanswerable": unanswerable_facts(book, len(questions)),
             "truncation": truncation_facts(book), "latency": book.run.get("latency", {}),
             "models": book.run.get("models", {}), "ceiling": ceiling}
    for row in tuning:
        print(f"depth tuning: {row}")
    print(json.dumps({k: facts[k] for k in ("scores", "unanswerable", "truncation", "latency", "ceiling")}, indent=1))

    ranks = {q.id: {"cat": q.cat, "q": q.q, "embeddings": first_rank(q, [chunks[i] for i in ranked["embeddings"][qi]]),
                    **{model: first_rank(q, [chunks[i] for i in ranked[f"embeddings + {model} top {MAIN_DEPTH}"][qi]])
                       for model in book.models}}
             for qi, q in enumerate(questions)}
    hit_ids = {name: {str(b): [q.id for q, ok in zip(questions, oks) if ok] for b, oks in by_budget.items()}
               for name, by_budget in solved.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "budget.json").write_text(json.dumps({"questions": len(questions), "methods": table, "comparisons": comparisons,
                                                     "depth_tuning": tuning, "facts": facts}, indent=1), encoding="utf-8")
    (RESULTS / "budget-hits.json").write_text(json.dumps(hit_ids, indent=1), encoding="utf-8")
    (RESULTS / "ranks.json").write_text(json.dumps(ranks, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
