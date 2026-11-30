"""Exercise 05 worked solution. Try the exercise first; compare afterwards."""

import math
import re
from collections import Counter

TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def bm25_scores(query: str, documents: list[str], k1: float = 1.2, b: float = 0.75) -> list[float]:
    docs = [Counter(tokenize(d)) for d in documents]
    lengths = [sum(d.values()) for d in docs]
    average = sum(lengths) / len(lengths)
    n = len(docs)
    scores = [0.0] * n
    for word in set(tokenize(query)):
        df = sum(1 for d in docs if word in d)
        if not df:
            continue
        idf = math.log((n - df + 0.5) / (df + 0.5) + 1)
        for i, doc in enumerate(docs):
            tf = doc.get(word, 0)
            if tf:
                norm = 1 - b + b * lengths[i] / average
                scores[i] += idf * tf * (k1 + 1) / (tf + k1 * norm)
    return scores


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[int]:
    totals: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, 1):
            totals[doc] = totals.get(doc, 0.0) + 1 / (k + rank)
    return sorted(totals, key=lambda doc: -totals[doc])


def _scaled(pairs: list[tuple[int, float]]) -> dict[int, float]:
    if not pairs:
        return {}
    low, high = min(s for _, s in pairs), max(s for _, s in pairs)
    return {doc: 0.0 if high == low else (s - low) / (high - low) for doc, s in pairs}


def score_fusion(meaning: list[tuple[int, float]], words: list[tuple[int, float]], weight: float = 0.75) -> list[int]:
    m, w = _scaled(meaning), _scaled(words)
    totals = {doc: weight * m.get(doc, 0.0) + (1 - weight) * w.get(doc, 0.0) for doc in set(m) | set(w)}
    return sorted(totals, key=lambda doc: (-totals[doc], doc))
