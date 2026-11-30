"""Chunking strategies for lesson 4, each written from scratch so the viewer sees what it does.

Every strategy takes one Document and returns Chunks. Retrieval then runs on chunk.text
(what gets embedded) and the model is shown chunk.context (what gets pasted into the prompt),
which lets parent-child chunking embed a small piece but show its whole section.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import numpy as np
from pydantic import BaseModel

from kitebox.corpus import Document

SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9*\"(])")
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


class Chunk(BaseModel):
    id: str
    doc_id: str
    title: str
    region: str
    status: str
    text: str  # what is embedded and searched
    context: str  # what the model is shown (equal to text unless a strategy says otherwise)


def make(doc: Document, n: int, text: str, context: str | None = None) -> Chunk:
    return Chunk(id=f"{doc.id}#{n}", doc_id=doc.id, title=doc.title, region=doc.region,
                 status=doc.status, text=text, context=context if context is not None else text)


# 1. Fixed size in characters: cuts anywhere, even mid-word.
def fixed_chars(doc: Document, size: int, overlap: int = 0) -> list[Chunk]:
    step = size - overlap
    pieces = [doc.text[i : i + size] for i in range(0, len(doc.text), step)]
    return [make(doc, n, p) for n, p in enumerate(pieces) if p.strip()]


# 2. Recursive: try to split on paragraphs, then lines, then spaces, then characters.
def recursive_split(text: str, size: int, separators: tuple[str, ...] = ("\n\n", "\n", " ", "")) -> list[str]:
    if len(text) <= size:
        return [text]
    sep = next((s for s in separators if s and s in text), "")
    if not sep:
        return [text[i : i + size] for i in range(0, len(text), size)]
    rest = separators[separators.index(sep) + 1 :]
    pieces, current = [], ""
    for part in text.split(sep):
        candidate = f"{current}{sep}{part}" if current else part
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            pieces.append(current)
        current = part if len(part) <= size else ""
        if len(part) > size:
            pieces.extend(recursive_split(part, size, rest))
    if current:
        pieces.append(current)
    return pieces


def recursive(doc: Document, size: int) -> list[Chunk]:
    return [make(doc, n, p) for n, p in enumerate(recursive_split(doc.text, size)) if p.strip()]


# 3. Sentences packed up to a size: never cuts a sentence in half.
def split_sentences(text: str) -> list[str]:
    sentences = []
    for block in text.split("\n"):
        sentences.extend(s for s in SENTENCE_END.split(block) if s.strip())
    return sentences


def pack(units: list[str], size: int, joiner: str = " ") -> list[str]:
    pieces, current = [], ""
    for unit in units:
        candidate = f"{current}{joiner}{unit}" if current else unit
        if current and len(candidate) > size:
            pieces.append(current)
            current = unit
        else:
            current = candidate
    return pieces + ([current] if current else [])


def sentences(doc: Document, size: int) -> list[Chunk]:
    return [make(doc, n, p) for n, p in enumerate(pack(split_sentences(doc.text), size))]


# 4. Markdown structure: one chunk per section, tables kept whole, heading path in front.
def sections(doc: Document) -> list[tuple[list[str], str]]:
    """Split the Markdown body into (heading path, section text) pairs."""
    path: list[str] = [doc.title]
    out, lines = [], []
    for line in doc.text.splitlines():
        match = HEADING.match(line)
        if match:
            if "".join(lines).strip():
                out.append((list(path), "\n".join(lines).strip()))
            level, name = len(match.group(1)), match.group(2).strip()
            path = path[: max(level - 1, 1)] + [name] if level > 1 else [doc.title]
            lines = []
        else:
            lines.append(line)
    if "".join(lines).strip():
        out.append((list(path), "\n".join(lines).strip()))
    return out


def markdown_sections(doc: Document, size: int, with_path: bool = True) -> list[Chunk]:
    chunks = []
    for path, body in sections(doc):
        header = " > ".join(dict.fromkeys(path)) + "\n" if with_path else ""
        for piece in (pack(body.split("\n\n"), size, "\n\n") if len(body) > size else [body]):
            chunks.append(make(doc, len(chunks), header + piece))
    return chunks


# 5. Contextual header on any strategy: "Document title > section" prepended to the text.
def with_title(chunks: list[Chunk]) -> list[Chunk]:
    return [c.model_copy(update={"text": f"{c.title}\n{c.text}", "context": f"{c.title}\n{c.context}"})
            for c in chunks]


# 6. Parent-child: embed small pieces, show the model the whole section they came from.
def parent_child(doc: Document, child_size: int) -> list[Chunk]:
    chunks = []
    for path, body in sections(doc):
        parent = " > ".join(dict.fromkeys(path)) + "\n" + body
        for piece in pack(split_sentences(body), child_size):
            chunks.append(make(doc, len(chunks), piece, context=parent))
    return chunks


# 7. Semantic: start a new chunk where the meaning of consecutive sentences jumps.
def semantic(doc: Document, embed_fn: Callable[[list[str]], np.ndarray], percentile: float = 90,
             max_size: int = 1500) -> list[Chunk]:
    sents = split_sentences(doc.text)
    if len(sents) < 3:
        return [make(doc, 0, doc.text)]
    vectors = embed_fn(sents)
    distances = 1 - np.sum(vectors[:-1] * vectors[1:], axis=1)
    cut = np.percentile(distances, percentile)
    groups, current = [], [sents[0]]
    for sentence, distance in zip(sents[1:], distances):
        if distance > cut or len(" ".join(current)) > max_size:
            groups.append(" ".join(current))
            current = []
        current.append(sentence)
    groups.append(" ".join(current))
    return [make(doc, n, g) for n, g in enumerate(groups)]


# The strategy lesson 4 chose, used by every later lesson. With the same characters in the prompt it beats or
# ties every other strategy (results/l04/budget.json), and its heading path tells the model where each piece
# comes from.
def chosen(doc: Document) -> list[Chunk]:
    return markdown_sections(doc, 1500)
