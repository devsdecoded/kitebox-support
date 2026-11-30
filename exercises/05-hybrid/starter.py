"""Exercise 05 starter: keyword search (BM25) and the merge of two rankings (reciprocal rank fusion)."""

import re

TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Already written, same tokenizer as the course: lowercase, then runs of letters and digits.

    "KBK30 charger, E-4021!" becomes ["kbk30", "charger", "e", "4021"].
    """
    return TOKEN.findall(text.lower())


def bm25_scores(query: str, documents: list[str], k1: float = 1.2, b: float = 0.75) -> list[float]:
    """Return one BM25 score per document, in the same order as `documents`.

    With N documents, for each DIFFERENT word of the query (a word repeated in the query counts once):
      df    = how many documents contain the word
      idf   = ln((N - df + 0.5) / (df + 0.5) + 1)             rare words weigh more
      tf    = how many times the word appears in this document
      norm  = 1 - b + b * (document length / average document length)    lengths are counted in tokens
      score += idf * tf * (k1 + 1) / (tf + k1 * norm)
    A document that does not contain the word adds nothing for it. Use math.log for ln.
    """
    raise NotImplementedError("your code here")


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[int]:
    """Merge several rankings (each a list of document numbers, best first) into one, best first.

    Every document earns 1 / (k + rank) from each ranking it appears in, where the first place has rank 1.
    The merged ranking sorts the documents by their total. A document missing from a ranking earns nothing there.
    """
    raise NotImplementedError("your code here")


def score_fusion(meaning: list[tuple[int, float]], words: list[tuple[int, float]], weight: float = 0.75) -> list[int]:
    """Merge two scored result lists by their scores, best first.

    Each list holds (document number, score) pairs. First put each list on a 0-to-1 scale on its own
    (min-max normalisation): its best score becomes 1.0, its lowest 0.0, the rest in between. If every score in a
    list is the same, every document in that list scales to 0.0, because the scores tell them apart by nothing.
    Then each document's total is  weight * meaning_scaled + (1 - weight) * words_scaled, where a document that is
    missing from a list gets 0.0 from it. weight = 1.0 is meaning search alone, 0.0 is keyword search alone.
    Sort by total, highest first; break a tie by the smaller document number.
    """
    raise NotImplementedError("your code here")
