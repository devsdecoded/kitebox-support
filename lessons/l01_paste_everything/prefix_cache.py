"""Does Ollama reuse the pasted help center between questions, or re-read all of it every time?

Sends three requests at the full-help-center window, all with the SAME system prompt (the pasted help center)
and a different or repeated question, and records how many prompt tokens the server really evaluated and how
long prefill took:

  1. question X  (cold: the whole help center is read)
  2. question Y  (same help center first: is the prefix reused?)
  3. question X again (identical prompt to request 1: the best case for a cache)

If request 2 or 3 evaluates far fewer tokens than request 1, the cache works and condition B costs far less.
If all three evaluate the full prompt, every question pays the full prefill.

Run: python -m lessons.l01_paste_everything.prefix_cache
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from evals.dataset import load_golden
from kitebox.config import settings
from kitebox.corpus import load_corpus
from lessons.l01_paste_everything.experiment import CHAT_TEMPLATE_TOKENS, SYSTEM, render_help_center, single_doc_questions, tokens_in
from lessons.l01_paste_everything.probe import RESULTS, gpu_memory_mib, processor_split

NUM_CTX = 176128  # the probe's full-help-center window


def request(system: str, question: str) -> dict:
    body = {
        "model": settings.chat_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
        "stream": False,
        "think": False,
        "options": {"num_ctx": NUM_CTX, "num_predict": 64, "temperature": 0, "presence_penalty": 0, "seed": settings.seed},
    }
    data = httpx.post(f"{settings.ollama_url}/api/chat", json=body, timeout=4 * 3600).json()
    return {
        "question": question,
        "prompt_tokens_evaluated": data["prompt_eval_count"],
        "prefill_s": round(data["prompt_eval_duration"] / 1e9, 2),
        "gen_tokens": data["eval_count"],
        "gen_s": round(data["eval_duration"] / 1e9, 2),
        "load_s": round(data["load_duration"] / 1e9, 2),
        "total_s": round(data["total_duration"] / 1e9, 2),
        "placement": processor_split(),
        "gpu_mib": gpu_memory_mib(),
        "answer": data["message"]["content"],
    }


def main() -> None:
    system = SYSTEM.format(help_center=render_help_center(load_corpus(include_archived=False)))
    x, y = (q.q for q in single_doc_questions(load_golden())[1:3])
    sent = tokens_in(system, x) + CHAT_TEMPLATE_TOKENS
    print(f"full prompt for question X = {sent} tokens", flush=True)
    rows = []
    for label, question in (("1 cold X", x), ("2 new question Y", y), ("3 repeat X", x)):
        row = {"step": label, "tokens_sent": sent, **request(system, question)}
        rows.append(row)
        print(json.dumps({k: v for k, v in row.items() if k != "answer"}), flush=True)
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / "prefix-cache.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
