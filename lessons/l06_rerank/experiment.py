"""Lesson 6 experiment: does a cross-encoder reranker fix "the right chunk is at rank 8"?

First stage: the same chunks (lesson 4's choice) and cached embeddings as lesson 5, top 30 by embeddings
(and by hybrid BM25 + embeddings with RRF). Second stage: rerank those 30 with a small and a large
cross-encoder. Measured per question set and category: hit@k for k = 1, 3, 4, 5 (we send the top 4
to the model) and the reranking time per question, on the device named in each row.

Every finished question is saved at once in results/l06/checkpoints, a progress line is printed, and
results/l06/rerank.json is rewritten after every finished (model, first stage) pair, so a stopped run
resumes where it ended. Setups run fastest first: the hours-long CPU run of the large model is last.

Run: python -m lessons.l06_rerank.experiment
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from evals.dataset import Question, load_all_conversations, load_all_golden
from kitebox.bm25 import BM25, reciprocal_rank_fusion
from kitebox.corpus import load_corpus
from kitebox.rerank import Reranker
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed, hits
from lessons.l06_rerank.checkpoint import Progress, RankingStore, SavedRanking, question_key

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l06"
CHECKPOINTS = RESULTS / "checkpoints"
KS = (1, 3, 4, 5)
DEPTH = 30


@dataclass(frozen=True)
class Setup:
    """One model on one device. The device is part of the name because the time depends on it."""

    model: str
    device: str  # "cpu" or "gpu"

    @property
    def short(self) -> str:
        return self.model.split("/")[-1]

    @property
    def label(self) -> str:
        return f"{self.short} ({self.device.upper()})"


SETUPS = (
    Setup("Xenova/ms-marco-MiniLM-L-6-v2", "cpu"),
    Setup("BAAI/bge-reranker-v2-m3", "gpu"),  # the real (unquantized) model; needs onnxruntime-gpu
    Setup("BAAI/bge-reranker-v2-m3-int8", "cpu"),  # what a viewer without a GPU runs: hours, last, resumable
)


class LazyReranker:
    """Loads the model on the first question that needs it, so a finished setup never loads a 2 GB model."""

    def __init__(self, setup: Setup):
        self.setup = setup
        self._model: Reranker | None = None

    def rerank(self, question: str, texts: list[str]) -> tuple[list[int], float]:
        if self._model is None:
            print(f"loading {self.setup.label} ...", flush=True)
            self._model = Reranker(self.setup.model, self.setup.device)
        return self._model.rerank(question, texts)


def first_stage(chunks: list[s.Chunk], questions: list[Question]) -> dict[str, list[list[int]]]:
    qvecs = cached_embed([q.q for q in questions], "query")
    vectors = cached_embed([c.text for c in chunks], "document")
    dense = [[int(i) for i in r] for r in np.argsort(-(qvecs @ vectors.T), axis=1)[:, :DEPTH]]  # plain ints: they are saved as JSON
    bm25 = BM25([c.text for c in chunks])
    keyword = [[i for i, _ in bm25.search(q.q, DEPTH)] for q in questions]
    hybrid = [reciprocal_rank_fusion([d, kw])[:DEPTH] for d, kw in zip(dense, keyword)]
    return {"embeddings": dense, "hybrid": hybrid}


def score(name: str, rankings: list[list[int]], chunks, questions, seconds: list[float] | None = None,
          device: str | None = None) -> dict:
    groups: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for question, ranking in zip(questions, rankings):
        ranked = [chunks[i] for i in ranking]
        for k in KS:
            ok = hits(question, ranked, k)
            for group in ("ALL", f"set:{question.set}", question.cat):
                groups[group][k].append(ok)
    row = {"method": name} | {g: {f"hit@{k}": round(float(np.mean(v)), 3) for k, v in ks.items()} | {"n": len(ks[1])}
                              for g, ks in sorted(groups.items())}
    if seconds:
        row["rerank_ms_median"] = round(1000 * statistics.median(seconds))
        row["device"] = device
    print(f"{name:62} ALL hit@4={row['ALL']['hit@4']:.3f}  customer hit@4={row.get('set:customer', {}).get('hit@4', 0):.3f}"
          + (f"  {row['rerank_ms_median']} ms/question" if seconds else ""), flush=True)
    return row


def reranked(setup: Setup, stage: str, model: LazyReranker, chunks, questions,
             first: list[list[int]]) -> tuple[list[list[int]], list[float]]:
    store = RankingStore(CHECKPOINTS / f"{setup.short}-{setup.device}-{stage}.jsonl")
    keys = [question_key(q.q, candidates) for q, candidates in zip(questions, first)]
    saved = [store.get(i, key) for i, key in enumerate(keys)]
    progress = Progress(f"{setup.label}, {stage}", len(questions), sum(entry is not None for entry in saved))
    for i, (question, candidates) in enumerate(zip(questions, first)):
        if saved[i] is None:
            order, took = model.rerank(question.q, [chunks[c].text for c in candidates])
            saved[i] = SavedRanking([candidates[j] for j in order], took)
            store.add(i, keys[i], saved[i].ranking, saved[i].seconds)
            progress.tick()
    return [entry.ranking for entry in saved], [entry.seconds for entry in saved]


def save(rows: list[dict]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "rerank.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


def chosen_setups(skip: list[str]) -> list[Setup]:
    """Every setup whose label contains none of the `--skip` words (e.g. `--skip int8` leaves out the CPU hours)."""
    return [setup for setup in SETUPS if not any(word.lower() in setup.label.lower() for word in skip)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip", nargs="*", default=[], help="leave out setups whose label contains a word")
    args = parser.parse_args()
    chunks = [c for d in load_corpus() for c in s.chosen(d)]
    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    stages = first_stage(chunks, questions)
    rows = [score(f"{name} (no reranker)", ranks, chunks, questions) for name, ranks in stages.items()]
    save(rows)
    for setup in chosen_setups(args.skip):
        model = LazyReranker(setup)
        for stage, ranks in stages.items():
            rankings, seconds = reranked(setup, stage, model, chunks, questions, ranks)
            rows.append(score(f"{stage} + {setup.label}", rankings, chunks, questions, seconds, setup.device))
            save(rows)
    print("L06 COMPLETE", flush=True)


if __name__ == "__main__":
    main()
