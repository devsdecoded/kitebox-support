"""Lesson 2: does the embedding model silently read only the start of a long text?

Ollama's /api/embed has `truncate`, true by default: an input longer than the model's window is cut to fit, without an error.
This script (1) finds the longest help-center page, (2) embeds it whole and embeds only its first N characters for growing N,
and prints how close the two vectors are (cosine similarity; 1.000 means identical), and (3) asks with truncate=false, which
raises an error at the limit, so the limit in tokens is known. If the whole-page vector equals the vector of its first N
characters, everything after N is invisible to search.

Run:  python -m lessons.l02_first_rag.truncation
"""

from __future__ import annotations

import json

import httpx
import numpy as np

from kitebox.config import settings
from kitebox.corpus import load_corpus
from lessons.l02_first_rag.demo import RESULTS

MODEL = settings.embed_model


def raw_embed(text: str, truncate: bool) -> np.ndarray | str:
    response = httpx.post(f"{settings.ollama_url}/api/embed", json={"model": MODEL, "input": text, "truncate": truncate}, timeout=600)
    if response.status_code != 200:
        return f"HTTP {response.status_code}: {response.text[:160]}"
    vector = np.asarray(response.json()["embeddings"][0], dtype=np.float32)
    return vector / np.linalg.norm(vector)


def token_count(text: str) -> int:
    response = httpx.post(f"{settings.ollama_url}/api/embed", json={"model": MODEL, "input": text, "truncate": True}, timeout=600)
    return int(response.json().get("prompt_eval_count", -1))


def huge_input(page: str) -> dict:
    """The same page forty times over: with truncate=true Ollama answers 200 and reads only the start; with false it refuses."""
    huge = (page + "\n") * 40
    cut = httpx.post(f"{settings.ollama_url}/api/embed", json={"model": MODEL, "input": huge, "truncate": True}, timeout=900)
    strict = httpx.post(f"{settings.ollama_url}/api/embed", json={"model": MODEL, "input": huge, "truncate": False}, timeout=900)
    whole = np.asarray(cut.json()["embeddings"][0], dtype=np.float32)
    start = raw_embed(huge[:30000], truncate=True)
    return {"characters": len(huge), "truncate_true": {"http": cut.status_code, "tokens_read": cut.json().get("prompt_eval_count")},
            "truncate_false": {"http": strict.status_code, "body": strict.text[:120]},
            "similarity_to_first_30000_characters": round(float(whole / np.linalg.norm(whole) @ start), 4)}


def main() -> None:
    docs = load_corpus(include_archived=False)
    longest = max(docs, key=lambda d: len(d.text))
    print(f"longest current page: {longest.id}, {len(longest.text)} characters, {len(longest.text.split())} words")
    whole = raw_embed(longest.text, truncate=True)
    strict = raw_embed(longest.text, truncate=False)
    report: dict = {"page": longest.id, "characters": len(longest.text), "whole_page_truncate_false": strict if isinstance(strict, str) else "ok",
                    "tokens_reported_for_whole_page": token_count(longest.text), "similarity_to_whole": {}}
    for n in (2000, 4000, 6000, 8000, 10000, 12000, 16000, 24000, len(longest.text)):
        if n > len(longest.text):
            continue
        prefix = raw_embed(longest.text[:n], truncate=True)
        report["similarity_to_whole"][n] = round(float(whole @ prefix), 4)
    # a page that is short enough is never cut: the same page, first half only, is a different vector
    half = raw_embed(longest.text[: len(longest.text) // 2], truncate=True)
    report["similarity_whole_vs_first_half"] = round(float(whole @ half), 4)
    report["huge_input"] = huge_input(longest.text)
    (RESULTS / "truncation.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
