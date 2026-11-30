"""Measure what a bigger context window costs on this machine.

For each num_ctx, send the whole help center once and record:
- prompt tokens actually read (prompt_eval_count),
- prefill speed (prompt tokens per second) and generation speed,
- where the model ended up (GPU, CPU or split) and GPU memory in use.

Run: python -m lessons.l01_paste_everything.probe
"""

from __future__ import annotations

import os
import json
import subprocess
from pathlib import Path

import httpx

from kitebox.config import settings
from kitebox.corpus import load_corpus
from lessons.l01_paste_everything.experiment import SYSTEM, render_help_center

# KITEBOX_RESULTS_DIR lets the same experiment write the pilot and the final-corpus runs side by side.
RESULTS = Path(os.getenv("KITEBOX_RESULTS_DIR", Path(__file__).resolve().parents[2] / "results" / "l01"))
# The last three reach the size of the FULL help center (about 175,000 tokens): 176,128 is the smallest multiple
# of 1024 that holds it plus a 64-token answer. Whether it still runs on a 6 GB card is part of what we measure.
CONTEXTS = (4096, 8192, 16384, 32768, 49152, 65536, 98304, 131072, 176128)
QUESTION = "Can I return opened earbuds? I'm in the US."


def gpu_memory_mib() -> int:
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True,
    )
    return int(out.stdout.strip().splitlines()[0])


def processor_split() -> str:
    data = httpx.get(f"{settings.ollama_url}/api/ps", timeout=30).json()
    for model in data.get("models", []):
        if model["name"].startswith(settings.chat_model):
            total, vram = model.get("size", 0), model.get("size_vram", 0)
            return f"{100 * vram / total:.0f}% GPU" if total else "unknown"
    return "not loaded"


def measure(system: str, num_ctx: int) -> dict:
    body = {
        "model": settings.chat_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": QUESTION}],
        "stream": False,
        "think": False,
        "options": {"num_ctx": num_ctx, "num_predict": 64, "temperature": 0, "presence_penalty": 0, "seed": settings.seed},
    }
    data = httpx.post(f"{settings.ollama_url}/api/chat", json=body, timeout=4 * 3600).json()  # a 175k prompt may prefill for an hour
    prompt_s = data["prompt_eval_duration"] / 1e9
    gen_s = data["eval_duration"] / 1e9
    return {
        "num_ctx": num_ctx,
        "prompt_tokens": data["prompt_eval_count"],
        "prefill_tok_per_s": round(data["prompt_eval_count"] / prompt_s, 1),
        "gen_tok_per_s": round(data["eval_count"] / gen_s, 1),
        "load_s": round(data["load_duration"] / 1e9, 1),
        "total_s": round(data["total_duration"] / 1e9, 1),
        "placement": processor_split(),
        "gpu_mib": gpu_memory_mib(),
        "answer": data["message"]["content"],
    }


def main() -> None:
    """Saves after every window size and skips sizes already measured, so a stop loses at most one."""
    system = SYSTEM.format(help_center=render_help_center(load_corpus(include_archived=False)))
    path = RESULTS / "probe.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    done = {row["num_ctx"] for row in rows}
    RESULTS.mkdir(parents=True, exist_ok=True)
    for num_ctx in (c for c in CONTEXTS if c not in done):
        row = measure(system, num_ctx)
        rows.append(row)
        path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: v for k, v in row.items() if k != "answer"}), flush=True)
        print("   answer:", row["answer"][:160].replace("\n", " "), flush=True)


if __name__ == "__main__":
    main()
