"""Replay one ticket from the saved section embeddings; requires no model service."""
import argparse

import numpy as np

from evals.dataset import contains_evidence, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus
from lessons.l04_chunking.budget import DEPTH, fill_budget
from lessons.l04_chunking.experiment import cached_embed
from lessons.l04_chunking.strategies import markdown_sections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", help="answerable question ID, e.g. ret-04 or ret-08")
    parser.add_argument("--budget", type=int, default=2000, help="number of evidence characters that fit")
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("Use a positive evidence budget.")

    questions = [q for q in load_all_golden() if q.answerable] + [c.as_question() for c in load_all_conversations()]
    index = next((i for i, q in enumerate(questions) if q.id == args.ticket), None)
    if index is None:
        parser.error(f"Unknown answerable ticket {args.ticket}.")
    q = questions[index]
    print(f"{q.id} | {q.q}\nBudget: {args.budget:,} evidence characters")
    docs = load_corpus()
    try:
        qvec = cached_embed([item.q for item in questions], "query", cache_only=True)[index]
        for with_path, name in ((False, "Without heading paths"), (True, "With heading paths")):
            chunks = [chunk for doc in docs for chunk in markdown_sections(doc, 1500, with_path)]
            vectors = cached_embed([c.text for c in chunks], "document", cache_only=True)
            ranks = [chunks[i] for i in np.argsort(-(qvec @ vectors.T))[:DEPTH]]
            visible = fill_budget(ranks, args.budget)
            print(f"\n{name}")
            for ev in q.ev:
                print(f"  Source: {ev.doc} | {ev.quote}")
                match = next(((n, c) for n, c in enumerate(ranks, 1)
                              if c.doc_id == ev.doc and contains_evidence(c.context, ev)), None)
                if match:
                    rank, chunk = match
                    print(f"  First matching rank: {rank} ({chunk.id})")
                else:
                    print(f"  First matching rank: outside the first {DEPTH}")
                found = any(doc_id == ev.doc and contains_evidence(text, ev) for doc_id, text in visible)
                print(f"  Whole fragment in visible text: {'yes' if found else 'no'}")
            if visible:
                doc_id, tail = visible[-1]
                print(f"  Last visible portion: {doc_id}, {len(tail)} characters, beginning {tail[:50]!r}")
    except FileNotFoundError as exc:
        parser.exit(2, f"{exc}. The recorded budget outcomes are in results/l04/budget-hits.json.\n")


if __name__ == "__main__":
    main()
