"""Lesson 8 experiment: grounded answers, checked in code.

Same retrieval for every variant (lesson 4's chunks, embeddings, top 5), so only the answering
step changes:
  plain      the lesson-2 prompt (free text)
  grounded   JSON answer + citations + answerable flag, citations checked in code, hand-off if ungrounded
  grounded+  the same, searching only CURRENT official pages (archived pages and forum posts removed)
Answers are saved after each question (resumable); the judge grades them in grade.py.

Run: python -m lessons.l08_grounded.experiment [plain|grounded|grounded-official|all]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from evals.dataset import Question, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus
from kitebox.grounded import grounded_answer
from kitebox.llm import chat
from lessons.l02_first_rag.experiment import PROMPT as PLAIN_PROMPT
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l08"
TOP_K = 5


def all_questions() -> list[Question]:
    return load_all_golden() + [c.as_question() for c in load_all_conversations()]


def retriever(official_only: bool):
    docs = [d for d in load_corpus() if not official_only or d.status not in ("archived", "community")]
    chunks = [c for d in docs for c in s.chosen(d)]
    vectors = cached_embed([c.text for c in chunks], "document")

    def top(questions: list[Question]) -> list[list[s.Chunk]]:
        qvecs = cached_embed([q.q for q in questions], "query")
        return [[chunks[i] for i in row] for row in np.argsort(-(qvecs @ vectors.T), axis=1)[:, :TOP_K]]
    return top


def load_rows(name: str) -> list[dict]:
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save_rows(name: str, rows: list[dict]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


def answer_one(variant: str, question: Question, chunks: list[s.Chunk]) -> dict:
    excerpts = {c.id: c.context for c in chunks}
    if variant == "plain":
        context = "\n\n".join(f"[{c.id}] {c.title}\n{c.context.strip()}" for c in chunks)
        result = chat([{"role": "system", "content": PLAIN_PROMPT.format(context=context)},
                       {"role": "user", "content": question.q}])
        return {"text": result.text, "abstained": None, "citations": [], "invented_citations": []}
    checked = grounded_answer(question.q, excerpts)
    return checked.model_dump()


def run(variant: str) -> None:
    questions = all_questions()
    top = retriever(official_only=(variant == "grounded-official"))(questions)
    rows = load_rows(variant)
    done = {r["id"] for r in rows}
    for i, (question, chunks) in enumerate(zip(questions, top), 1):
        if question.id in done:
            continue
        rows.append({"id": question.id, "set": question.set, "cat": question.cat,
                     "chunks": [c.id for c in chunks], **answer_one(variant, question, chunks)})
        save_rows(variant, rows)
        if i % 25 == 0:
            print(f"[{variant}] {i}/{len(questions)}", flush=True)
    print(f"[{variant}] done: {len(rows)} answers", flush=True)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for variant in ("plain", "grounded", "grounded-official"):
        if which in (variant, "all"):
            run(variant)
