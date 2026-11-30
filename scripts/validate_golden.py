"""Check that every evidence fragment in the golden set exists in its document.

A typo in an evidence fragment would silently turn a correct retrieval into a
"miss" in every later lesson, so this runs before any measurement.

Run: python -m scripts.validate_golden
"""

from __future__ import annotations

from collections import Counter

from evals.dataset import contains_evidence, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus


def main() -> None:
    docs = {d.id: d for d in load_corpus()}
    conversations = load_all_conversations()
    questions = load_all_golden() + [c.as_question() for c in conversations]
    problems = []
    for question in questions:
        for ev in question.ev:
            doc = docs.get(ev.doc)
            if doc is None:
                problems.append(f"{question.id}: unknown document '{ev.doc}'")
            elif not contains_evidence(doc.text, ev):
                problems.append(f"{question.id}: not found in {ev.doc}: {ev.quote[:70]}")
        if question.answerable and not question.ev:
            problems.append(f"{question.id}: answerable question without evidence")
    for line in problems:
        print("PROBLEM", line)
    cats = Counter(q.cat for q in questions)
    sets = Counter(q.set for q in questions)
    print("sets:", dict(sets))
    print(f"{len(questions)} questions, {len(docs)} documents, {len(problems)} problems")
    print(", ".join(f"{c}={n}" for c, n in sorted(cats.items())))


if __name__ == "__main__":
    main()
