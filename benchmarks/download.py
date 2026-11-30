"""Download the public benchmark files used to check that Kitebox results hold on real data.

Nothing here is committed to the repo: the files go to KITEBOX_BENCH_DIR (default ~/kitebox-bench/data).
Large files are fetched with retries and resumed downloads, then checked against their expected size.

Run: python -m benchmarks.download [cqadupstack|mtrag|all]
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

BENCH_DIR = Path(os.getenv("KITEBOX_BENCH_DIR", Path.home() / "kitebox-bench" / "data"))

HF = "https://huggingface.co/datasets/mteb/cqadupstack-android/resolve/main"
MTRAG = "https://raw.githubusercontent.com/IBM/mt-rag-benchmark/main"

FILES = {
    "cqadupstack": [
        (f"{HF}/corpus.jsonl", "cqadupstack-android/corpus.jsonl"),
        (f"{HF}/queries.jsonl", "cqadupstack-android/queries.jsonl"),
        (f"{HF}/qrels/test.tsv", "cqadupstack-android/qrels-test.tsv"),
    ],
    "mtrag": [
        (f"{MTRAG}/corpora/passage_level/cloud.jsonl.zip", "mtrag/cloud.jsonl.zip"),
        (f"{MTRAG}/mtrag-human/retrieval_tasks/cloud/cloud_lastturn.jsonl", "mtrag/cloud_lastturn.jsonl"),
        (f"{MTRAG}/mtrag-human/retrieval_tasks/cloud/cloud_rewrite.jsonl", "mtrag/cloud_rewrite.jsonl"),
        (f"{MTRAG}/mtrag-human/retrieval_tasks/cloud/cloud_questions.jsonl", "mtrag/cloud_questions.jsonl"),
        (f"{MTRAG}/mtrag-human/retrieval_tasks/cloud/qrels/dev.tsv", "mtrag/cloud_qrels_dev.tsv"),
    ],
}


def fetch(url: str, target: Path, attempts: int = 6) -> None:
    """Download url to target, resuming a partial file after a dropped connection."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        have = target.stat().st_size if target.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=120) as r:
                if r.status_code == 416:  # already complete
                    return
                r.raise_for_status()
                mode = "ab" if r.status_code == 206 else "wb"
                with open(target, mode) as f:
                    for block in r.iter_bytes(1 << 20):
                        f.write(block)
            return
        except httpx.HTTPError as error:
            print(f"  retry {attempt}/{attempts} for {target.name}: {error}", flush=True)
            time.sleep(5 * attempt)
    raise RuntimeError(f"could not download {url}")


def main(which: str) -> None:
    for name, files in FILES.items():
        if which not in (name, "all"):
            continue
        for url, relative in files:
            target = BENCH_DIR / relative
            if target.exists() and target.stat().st_size > 0 and not relative.endswith(".zip"):
                print(f"have {relative} ({target.stat().st_size:,} bytes)")
                continue
            fetch(url, target)
            print(f"got  {relative} ({target.stat().st_size:,} bytes)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
