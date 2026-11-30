"""Exercise 04 starter: cut documents without cutting the facts in half, and measure it."""

import re

_MARKDOWN = re.compile(r"[*_`#>]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Already written, same rule as the course: lowercase, drop Markdown symbols and table pipes, collapse spaces."""
    text = _MARKDOWN.sub("", text.lower()).replace("|", " ")
    return _SPACES.sub(" ", text).strip()


def fixed_chunks(text: str, size: int) -> list[str]:
    """Already written: the lesson's baseline. Cut every `size` characters, wherever that lands."""
    return [text[start : start + size] for start in range(0, len(text), size) if text[start : start + size].strip()]


def recursive_split(text: str, size: int) -> list[str]:
    """Split `text` into pieces of at most `size` characters, cutting at the biggest boundary that works.

    Try the boundaries in this order and only go to the next one for a part that is still too long:
      1. paragraphs (separated by a blank line, "\\n\\n")
      2. lines ("\\n")
      3. sentences (the text after ". ", "! " or "? ")
      4. words (separated by a space)
    Neighbouring parts are packed back together, joined with the same separator they were split on
    ("\\n\\n", "\\n", " ", " "), for as long as the result still fits in `size`.
    A text that already fits is returned as one piece. If one single word is longer than `size`, cut it every
    `size` characters. No text may be lost: every word of the input must appear in the output, in order.
    """
    raise NotImplementedError("your code here")


def evidence_survival(chunks: list[str], quotes: list[str]) -> float:
    """Return the share of quotes (0.0 to 1.0) that sit whole inside at least one chunk.

    Compare normalize(quote) with normalize(chunk). A quote cut in half between two chunks does not survive.
    """
    raise NotImplementedError("your code here")
