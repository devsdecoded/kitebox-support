"""Lesson 2 diagnosis: WHY the first RAG pipeline answers wrongly, from saved files only (no model call).

For every graded answer it asks two questions: did the right text reach the model (retrieval hit: every evidence quote inside
the top-5 chunks), and was the answer right. Wrong answers then split into "the page never arrived" (a retrieval miss) and
"the page arrived and the model still got it wrong" (a generation miss). Also breaks results down by question wording
(doc-phrased vs customer-phrased) and by category, and counts answers drawn from an archived (stale) page.

Run:  python -m lessons.l02_first_rag.diagnose
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from evals.dataset import Question, load_all_conversations, load_all_golden
from evals.retrieval import score
from kitebox.chunking import chunk_corpus
from kitebox.corpus import load_corpus
from lessons.l02_first_rag.scoreboard import lesson_one_questions

REPO = Path(__file__).resolve().parents[2]


def graded_rows() -> dict[str, dict]:
    rows = json.loads((REPO / "results" / "l02" / "answers.graded.json").read_text(encoding="utf-8"))
    return {row["id"]: row for row in rows}


def all_questions() -> dict[str, Question]:
    return {q.id: q for q in load_all_golden() + [c.as_question() for c in load_all_conversations()]}


def top5_hit(question: Question, chunk_ids: list[str], chunks_by_id: dict) -> bool:
    return score(question, [chunks_by_id[i] for i in chunk_ids], 5).hit


def split_by(rows: dict, questions: dict, ids: list[str], hits: dict[str, bool]) -> dict:
    """verdict counts for questions whose evidence reached the model and for those whose evidence did not."""
    result: dict[str, Counter] = {"page arrived": Counter(), "page missing": Counter()}
    for qid in ids:
        key = "page arrived" if hits[qid] else "page missing"
        result[key][rows[qid]["verdict"]] += 1
    return {k: dict(v) | {"n": sum(v.values())} for k, v in result.items()}


def main() -> None:
    rows, questions = graded_rows(), all_questions()
    chunks = chunk_corpus(load_corpus(), size=1000, overlap=0)
    by_id = {c.id: c for c in chunks}
    hits = {qid: top5_hit(questions[qid], rows[qid]["chunks"], by_id) for qid in rows if questions[qid].answerable}
    stale_ids = {c.id for c in chunks if c.status == "archived"}

    ours = [q.id for q in lesson_one_questions() if q.answerable]
    print("== the 210 lesson-1 questions with an answer: hit@5 =", round(sum(hits[i] for i in ours) / len(ours), 3))
    print(json.dumps(split_by(rows, questions, ours, hits), indent=1))

    print("== by wording, all answerable questions (705 minus unanswerable)")
    groups: dict[str, list[str]] = defaultdict(list)
    for qid, q in questions.items():
        if q.answerable and qid in rows:
            groups[f"set:{q.set}"].append(qid)
            groups[f"cat:{q.cat}"].append(qid)
    for name in sorted(groups):
        ids = groups[name]
        verdicts = Counter(rows[i]["verdict"] for i in ids)
        hit = sum(hits[i] for i in ids) / len(ids)
        print(f"{name:28s} n={len(ids):4d}  hit@5={hit:.2f}  correct={verdicts['correct'] / len(ids):.2f}  "
              f"wrong={(verdicts['incorrect'] + verdicts['invented']) / len(ids):.2f}  abstained={verdicts['abstained'] / len(ids):.2f}")

    print("== unanswerable questions (all sets)")
    unanswerable = [qid for qid, q in questions.items() if not q.answerable and qid in rows]
    print(dict(Counter(rows[i]["verdict"] for i in unanswerable)), "n =", len(unanswerable))

    print("== stale-trap questions: archived page in the top 5?")
    trap = [qid for qid, q in questions.items() if q.trap and qid in rows]
    in_top5 = [i for i in trap if any(c in stale_ids for c in rows[i]["chunks"])]
    print("trap questions:", len(trap), " with an archived chunk in the top 5:", len(in_top5),
          " verdicts among those:", dict(Counter(rows[i]["verdict"] for i in in_top5)))
    print("sample archived ids:", sorted(stale_ids)[:5])


if __name__ == "__main__":
    main()
