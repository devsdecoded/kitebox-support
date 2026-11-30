"""Lesson 2 claim checks: the measurements behind four sentences of the script, so none rests on a guess.

1. Why does turning ONE question into numbers take about 2 s? (Ollama's own timing fields for a short query.)
2. Is the embedding window the model's, or Ollama's default? (/api/ps context, and the same huge input with a larger num_ctx.)
3. Where does the vector stop changing as a text grows? (similarity of the cut text to the full huge text.)
4. Are product names what pulled the wrong pages for the charger question? (the same question with the names replaced by "charger".)

Run:  python -m lessons.l02_first_rag.checks
"""

from __future__ import annotations

import json

import httpx
import numpy as np

from evals.dataset import load_all_conversations, load_all_golden
from kitebox.config import settings
from kitebox.corpus import load_corpus
from lessons.l02_first_rag.demo import RESULTS, build_index
from kitebox.embeddings import embed

URL = f"{settings.ollama_url}/api/embed"
MODEL = settings.embed_model


def post(text: str, **extra) -> dict:
    body = {"model": MODEL, "input": text, "truncate": True} | extra
    response = httpx.post(URL, json=body, timeout=900)
    response.raise_for_status()
    return response.json()


def unit(vector: list[float]) -> np.ndarray:
    v = np.asarray(vector, dtype=np.float32)
    return v / np.linalg.norm(v)


def latency() -> dict:
    post("warm up")
    rows = []
    for text in ("Can I return opened earbuds?", "How long does standard shipping take in the US?", "Do you ship to Canada?"):
        reply = post(text)
        rows.append({"total_ms": round(reply["total_duration"] / 1e6), "load_ms": round(reply["load_duration"] / 1e6), "tokens": reply["prompt_eval_count"]})
    return {"short_queries": rows}


def window_and_plateau() -> dict:
    page = max(load_corpus(include_archived=False), key=lambda d: len(d.text)).text
    huge = (page + "\n") * 40
    default = post(huge)
    big = post(huge, options={"num_ctx": 8192})
    full = unit(default["embeddings"][0])
    plateau = {n: round(float(full @ unit(post(huge[:n])["embeddings"][0])), 4) for n in (10000, 14000, 16000, 18000, 20000, 24000, 30000, 100000)}
    ps = httpx.get(f"{settings.ollama_url}/api/ps", timeout=30).json()
    return {"default_tokens_read": default["prompt_eval_count"], "num_ctx_8192_tokens_read": big["prompt_eval_count"],
            "similarity_of_prefix_to_full_text": plateau,
            "loaded_context": {m["name"]: m.get("context_length") for m in ps.get("models", [])}}


def names_stripped() -> dict:
    index, _ = build_index()
    golden = {q.id: q for q in load_all_golden() + [c.as_question() for c in load_all_conversations()]}
    question = golden["sit-p055"].q
    stripped = question.replace("Kite Charge 100 Quad", "charger").replace("Kite Charge 65 Duo", "charger")
    out = {}
    for label, text in (("original", question), ("names replaced by 'charger'", stripped)):
        query = embed([text], kind="query")[0]
        scores = index.vectors @ query
        order = np.argsort(-scores)
        rank = next(r for r, i in enumerate(order, 1) if index.chunks[i].doc_id == "damaged-or-wrong-item")
        out[label] = {"question": text, "top5": [index.chunks[i].id for i in order[:5]], "damaged_or_wrong_item_rank": rank}
    return out


if __name__ == "__main__":
    report = {"latency": latency(), "window": window_and_plateau(), "names": names_stripped()}
    (RESULTS / "checks.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
