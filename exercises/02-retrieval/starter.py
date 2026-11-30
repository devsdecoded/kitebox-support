"""Exercise 02 starter: search by meaning, then check the answer was in what you found."""

import re

import numpy as np

_MARKDOWN = re.compile(r"[*_`#>]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Already written, same rule as the course: lowercase, drop Markdown symbols and table pipes, collapse spaces."""
    text = _MARKDOWN.sub("", text.lower()).replace("|", " ")
    return _SPACES.sub(" ", text).strip()


def cosine_top_k(query_vector: np.ndarray, vectors: np.ndarray, k: int) -> list[int]:
    """Return the row numbers of the k vectors most similar to query_vector, best first.

    `vectors` has one row per chunk. The rows are NOT guaranteed to have length 1, so compute the
    cosine similarity (dot product divided by both lengths), not just the dot product.
    If k is larger than the number of rows, return every row.
    """
    raise NotImplementedError("your code here")


def hit_at_k(evidence_quotes: list[str], ranked_chunks: list[str], k: int) -> bool:
    """True when EVERY evidence quote sits whole inside one of the first k chunks.

    Compare normalize(quote) with normalize(chunk), so capital letters, Markdown symbols and extra
    whitespace do not matter. A quote cut in half between two chunks does not count.
    """
    raise NotImplementedError("your code here")
