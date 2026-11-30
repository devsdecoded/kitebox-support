"""Turn text into vectors with a local embedding model served by Ollama.

Embedding models are trained with specific input formats. Some want a task
instruction on the query only (Qwen3-Embedding), some want a prefix on both
sides (nomic-embed-text), some want named prompts (EmbeddingGemma). Using the
wrong format does not raise an error; it quietly lowers retrieval quality, so
the format for each model lives here in one place.
"""

from __future__ import annotations

import httpx
import numpy as np

from kitebox.config import settings

QWEN_TASK = "Given a customer support question, retrieve help-center passages that answer it"

QUERY_FORMATS = {
    "qwen3-embedding": lambda text: f"Instruct: {QWEN_TASK}\nQuery:{text}",
    "nomic-embed-text": lambda text: f"search_query: {text}",
    "embeddinggemma": lambda text: f"task: search result | query: {text}",
}
DOCUMENT_FORMATS = {
    "qwen3-embedding": lambda text: text,
    "nomic-embed-text": lambda text: f"search_document: {text}",
    "embeddinggemma": lambda text: f"title: none | text: {text}",
}


def _family(model: str) -> str:
    return model.split(":")[0]


def format_inputs(texts: list[str], model: str, kind: str) -> list[str]:
    """kind: "query", "document", or "raw" (the caller already formatted the text)."""
    if kind == "raw":
        return list(texts)
    formats = QUERY_FORMATS if kind == "query" else DOCUMENT_FORMATS
    formatter = formats.get(_family(model), lambda text: text)
    return [formatter(text) for text in texts]


def qwen_instruct(texts: list[str], task: str) -> list[str]:
    """Qwen3-Embedding's query format with a custom task instruction."""
    return [f"Instruct: {task}\nQuery:{text}" for text in texts]


def embed(texts: list[str], kind: str, model: str | None = None, batch_size: int = 32) -> np.ndarray:
    """Embed texts as "query", "document" or "raw"; returns unit-length rows (float32)."""
    model = model or settings.embed_model
    inputs = format_inputs(texts, model, kind)
    vectors = []
    for start in range(0, len(inputs), batch_size):
        body = {"model": model, "input": inputs[start : start + batch_size], "truncate": True}
        response = httpx.post(f"{settings.ollama_url}/api/embed", json=body, timeout=600)
        response.raise_for_status()
        vectors.extend(response.json()["embeddings"])
    matrix = np.asarray(vectors, dtype=np.float32)
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
