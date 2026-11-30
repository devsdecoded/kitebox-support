"""BM25 keyword search, written out in full.

BM25 scores a chunk higher when it contains the question's words, especially rare words
(a model number like "KBK30" appears in few chunks, so it counts a lot), and less when the chunk
is long (a long chunk contains many words by chance). k1 controls how fast repeated words stop
adding score; b controls how much length is punished. 1.2 and 0.75 are Elasticsearch's defaults.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable

TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.2, b: float = 0.75,
                 tokenizer: Callable[[str], list[str]] = tokenize):
        self.k1, self.b, self.tokenize = k1, b, tokenizer
        self.docs = [Counter(tokenizer(t)) for t in texts]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_length = sum(self.lengths) / len(self.lengths)
        document_frequency = Counter(term for d in self.docs for term in d)
        n = len(self.docs)
        self.idf = {t: math.log((n - df + 0.5) / (df + 0.5) + 1) for t, df in document_frequency.items()}

    def score(self, query: str, i: int) -> float:
        doc, norm = self.docs[i], 1 - self.b + self.b * self.lengths[i] / self.avg_length
        total = 0.0
        for term in set(self.tokenize(query)):
            tf = doc.get(term, 0)
            if tf:
                total += self.idf[term] * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        return total

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]:
        scored = ((i, self.score(query, i)) for i in range(len(self.docs)))
        return sorted(scored, key=lambda pair: -pair[1])[:k]


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60, weights: list[float] | None = None) -> list[int]:
    """Merge several ranked lists: each item earns weight / (k + rank) from every list it appears in."""
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights or [1.0] * len(rankings)):
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0.0) + weight / (k + rank)
    return sorted(scores, key=lambda item: -scores[item])
