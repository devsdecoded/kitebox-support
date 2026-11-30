"""Lesson 2 scoreboard: the first RAG pipeline next to lesson 1, on the SAME questions.

Lesson 1 asked the 226 doc-phrased questions whose evidence sits in one page (plus the unanswerable ones), and its big-window run
answered every third of them (76: 70 with an answer, 6 without). This script scores lesson 2's graded answers on exactly those two
subsets, so the scoreboard rows can be compared. It reads saved files only: no model call, no GPU.

Run:  python -m lessons.l02_first_rag.scoreboard
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

from evals.dataset import load_golden

REPO = Path(__file__).resolve().parents[2]
VERDICTS = ("correct", "partial", "abstained", "incorrect", "invented")


def lesson_one_questions() -> list:
    """The questions lesson 1 used (same rule as lessons.l01_paste_everything.experiment.single_doc_questions)."""
    questions = load_golden()
    picked = [q for q in questions if q.answerable and len({e.doc for e in q.ev}) == 1]
    return picked + [q for q in questions if not q.answerable]


def load_rows(path: Path) -> dict[str, dict]:
    return {row["id"]: row for row in json.loads(path.read_text(encoding="utf-8"))}


def tally(rows: dict[str, dict], ids: list[str]) -> dict:
    present = [rows[i] for i in ids if i in rows]
    counts = Counter(row["verdict"] for row in present)
    return {
        "n": len(present),
        **{verdict: counts.get(verdict, 0) for verdict in VERDICTS},
        "median_prompt_tokens": statistics.median(row["prompt_tokens"] for row in present),
        "median_seconds": round(statistics.median(row["seconds"] for row in present), 1),
    }


def scoreboard() -> dict:
    questions = lesson_one_questions()
    every_third = questions[::3]
    answerable = {q.id for q in questions if q.answerable}
    rag = load_rows(REPO / "results" / "l02" / "answers.graded.json")
    paste_small = load_rows(REPO / "results" / "l01-final" / "A.graded.json")
    paste_big = load_rows(REPO / "results" / "l01-final" / "B.graded.json")
    out: dict = {}
    for name, subset in (("all 226", questions), ("every third, 76", every_third)):
        ids = [q.id for q in subset]
        ids_with = [i for i in ids if i in answerable]
        ids_without = [i for i in ids if i not in answerable]
        out[name] = {
            "with an answer": {"RAG": tally(rag, ids_with), "paste, default window": tally(paste_small, ids_with)},
            "without an answer": {"RAG": tally(rag, ids_without), "paste, default window": tally(paste_small, ids_without)},
        }
        if name.startswith("every"):
            out[name]["with an answer"]["paste, whole help center"] = tally(paste_big, ids_with)
            out[name]["without an answer"]["paste, whole help center"] = tally(paste_big, ids_without)
    return out


if __name__ == "__main__":
    result = scoreboard()
    (REPO / "results" / "l02" / "scoreboard.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
