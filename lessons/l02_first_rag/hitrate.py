"""Lesson 2 hit rate: how often the page that answers the question is among the top k chunks.

hit@k means every evidence quote of the question sits inside the top-k chunks. Scored on three groups: lesson 1's 210 answerable
questions, all doc-phrased questions, and all customer-phrased questions (written from real situations, in the customer's own words).
Uses the cached vectors from demo.py and embeds only the questions (about a minute on the laptop GPU).

Run:  python -m lessons.l02_first_rag.hitrate
"""

from __future__ import annotations

import json

from evals.dataset import load_all_conversations, load_all_golden
from evals.retrieval import score
from lessons.l02_first_rag.demo import RESULTS, build_index
from lessons.l02_first_rag.experiment import ranked_chunks
from lessons.l02_first_rag.scoreboard import lesson_one_questions

KS = (1, 3, 5, 10, 20)


def rates(ranked: dict, questions: list) -> dict:
    return {f"hit@{k}": round(sum(score(q, ranked[q.id], k).hit for q in questions) / len(questions), 3) for k in KS} | {"n": len(questions)}


def main() -> None:
    index, _ = build_index()
    everything = load_all_golden() + [c.as_question() for c in load_all_conversations()]
    answerable = [q for q in everything if q.answerable]
    ranked = ranked_chunks(index, answerable, depth=max(KS))
    ours = {q.id for q in lesson_one_questions() if q.answerable}
    groups = {
        "lesson 1's 210": [q for q in answerable if q.id in ours],
        "doc-phrased (249)": [q for q in answerable if q.set == "docs"],
        "customer-phrased (402)": [q for q in answerable if q.set == "customer"],
    }
    report = {name: rates(ranked, qs) for name, qs in groups.items()}
    (RESULTS / "hitrate.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
