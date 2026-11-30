"""Build a one-file labeling page so a PERSON can grade a sample of answers.

The LLM judge is a measuring instrument; lesson 3 checks it against human labels before trusting it.
This script picks a stratified sample (both question sets, every category, answerable and not), embeds
it in a self-contained HTML page, and the person exports their labels as JSON when done.

Run: python -m evals.labeling.build_page results/l02/answers.json --n 60
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from evals.dataset import Question, load_all_conversations, load_all_golden

HERE = Path(__file__).resolve().parent


def stratified_sample(rows: list[dict], questions: dict[str, Question], n: int, seed: int = 7) -> list[dict]:
    """Round-robin over (set, category) groups so every kind of question is represented."""
    rng = random.Random(seed)
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        q = questions.get(row["id"])
        if q:
            groups[(q.set, q.cat)].append(row)
    for items in groups.values():
        rng.shuffle(items)
    picked, keys = [], sorted(groups)
    while len(picked) < n and any(groups.values()):
        for key in keys:
            if groups[key] and len(picked) < n:
                picked.append(groups[key].pop())
    rng.shuffle(picked)
    return picked


def item(row: dict, q: Question) -> dict:
    return {"id": q.id, "set": q.set, "cat": q.cat, "region": q.region, "question": q.q,
            "reference": q.a, "facts": q.facts, "evidence": [f"{e.doc}: {e.quote}" for e in q.ev],
            "answerable": q.answerable, "answer": row["text"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("answers")
    parser.add_argument("--n", type=int, default=60)
    args = parser.parse_args()
    questions = {q.id: q for q in load_all_golden() + [c.as_question() for c in load_all_conversations()]}
    rows = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    items = [item(r, questions[r["id"]]) for r in stratified_sample(rows, questions, args.n)]
    name = Path(args.answers).stem
    page = (HERE / "template.html").read_text(encoding="utf-8")
    page = page.replace("__ITEMS__", json.dumps(items, ensure_ascii=False)).replace("__NAME__", name)
    out = HERE / f"label-{name}.html"
    out.write_text(page, encoding="utf-8")
    print(f"{len(items)} items -> {out}")


if __name__ == "__main__":
    main()
