"""Load the Kitebox help center and product pages from Markdown files.

Every file starts with a small front-matter block (id, title, region, ...).
The loader keeps that metadata next to the text, because later lessons filter
on it (region, archived pages) instead of trusting the text alone.
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel

# KITEBOX_DATA_DIR lets an experiment run on a frozen snapshot of the help center.
DATA_DIR = Path(os.getenv("KITEBOX_DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
SOURCES = ("help_center", "products")


class Document(BaseModel):
    """One help-center article or product page."""

    id: str
    title: str
    region: str  # "all", "us" or "eu"
    category: str
    updated: str
    status: str = "current"  # "current" or "archived"
    text: str  # the Markdown body, without front matter
    source: str  # "help_center" or "products"


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Split a Markdown file into its front-matter fields and its body."""
    if not raw.startswith("---\n"):
        raise ValueError("document has no front matter")
    header, body = raw[4:].split("\n---\n", 1)
    fields = {}
    for line in header.splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body.lstrip("\n")


def load_document(path: Path, source: str) -> Document:
    fields, body = parse_front_matter(path.read_text(encoding="utf-8"))
    return Document(text=body, source=source, **fields)


def load_corpus(include_archived: bool = True) -> list[Document]:
    """Load every document, sorted by id so runs are reproducible."""
    docs = [
        load_document(path, source)
        for source in SOURCES
        for path in sorted((DATA_DIR / source).glob("*.md"))
    ]
    if not include_archived:
        docs = [d for d in docs if d.status != "archived"]
    return sorted(docs, key=lambda d: d.id)
