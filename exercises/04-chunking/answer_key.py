"""One solution to the exercise's paragraph, line, sentence and word splitting rules."""
import re

from evals.dataset import normalize

BOUNDARIES = ((r"\n\n", "\n\n"), (r"\n", "\n"), (r"(?<=[.!?]) +", " "), (r" +", " "))


def recursive_split(text: str, size: int) -> list[str]:
    if size < 1:
        raise ValueError("size must be positive")

    def split(piece: str, depth: int) -> list[str]:
        if len(piece) <= size:
            return [piece] if piece else []
        if depth == len(BOUNDARIES):
            return [piece[i:i + size] for i in range(0, len(piece), size)]

        boundary, separator = BOUNDARIES[depth]
        parts = re.split(boundary, piece)
        if len(parts) == 1:
            return split(piece, depth + 1)

        result = []
        current = ""
        for part in parts:
            packed = current + separator + part if current else part
            if len(packed) <= size:
                current = packed
            else:
                if current:
                    result.append(current)
                if len(part) > size:
                    result.extend(split(part, depth + 1))
                    current = ""
                else:
                    current = part
        if current:
            result.append(current)
        return result

    return split(text, 0)


def evidence_survival(chunks: list[str], quotes: list[str]) -> float:
    if not quotes:
        return 0.0
    normalized = [normalize(chunk) for chunk in chunks]
    found = sum(any(normalize(quote) in chunk for chunk in normalized) for quote in quotes)
    return found / len(quotes)
