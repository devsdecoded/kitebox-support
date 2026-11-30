"""How often does a chunking strategy cut the answer in half?

Before any embedding or model: for each strategy, the share of golden evidence fragments that sit
whole inside at least one chunk. A fragment split across two chunks can never be retrieved whole,
so this is a hard ceiling on retrieval quality for that strategy.

Run: python -m lessons.l04_chunking.survival
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable
from pathlib import Path

from evals.dataset import contains_evidence, load_conversations, load_golden
from kitebox.corpus import Document, load_corpus
from lessons.l04_chunking import strategies as s

RESULTS = Path(__file__).resolve().parents[2] / "results" / "l04"

STRATEGIES: dict[str, Callable[[Document], list[s.Chunk]]] = {
    "fixed 500 chars": lambda d: s.fixed_chars(d, 500),
    "fixed 1000 chars": lambda d: s.fixed_chars(d, 1000),
    "fixed 2000 chars": lambda d: s.fixed_chars(d, 2000),
    "fixed 1000, 200 overlap": lambda d: s.fixed_chars(d, 1000, 200),
    "recursive 500": lambda d: s.recursive(d, 500),
    "recursive 1000": lambda d: s.recursive(d, 1000),
    "sentences 500": lambda d: s.sentences(d, 500),
    "sentences 1000": lambda d: s.sentences(d, 1000),
    "markdown sections 1500": lambda d: s.markdown_sections(d, 1500),
    "parent-child 300 (child)": lambda d: s.parent_child(d, 300),
    "whole document": lambda d: [s.make(d, 0, d.text)],
}


def survival(chunks: list[s.Chunk], fragments: list[tuple[str, object]]) -> float:
    by_doc: dict[str, list[s.Chunk]] = {}
    for chunk in chunks:
        by_doc.setdefault(chunk.doc_id, []).append(chunk)
    whole = sum(any(contains_evidence(c.text, ev) for c in by_doc.get(doc, [])) for doc, ev in fragments)
    return whole / len(fragments)


def main() -> None:
    docs = load_corpus()
    questions = load_golden() + [c.as_question() for c in load_conversations()]
    fragments = [(ev.doc, ev) for q in questions for ev in q.ev]
    rows = []
    for name, strategy in STRATEGIES.items():
        chunks = [chunk for doc in docs for chunk in strategy(doc)]
        sizes = [len(c.text) for c in chunks]
        row = {"strategy": name, "chunks": len(chunks), "median_chars": int(statistics.median(sizes)),
               "max_chars": max(sizes), "evidence_whole": round(survival(chunks, fragments), 3)}
        rows.append(row)
        print(json.dumps(row), flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "survival.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
