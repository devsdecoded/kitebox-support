"""Grade the lesson 1 answers and print the summary tables.

Run: python -m lessons.l01_paste_everything.grade
Writes results/l01/<condition>.graded.json (verdicts are cached, so re-runs are cheap).
"""

from __future__ import annotations

import os
import json
from collections import Counter, defaultdict
from pathlib import Path

from evals.dataset import load_golden
from evals.judge import grade

# KITEBOX_RESULTS_DIR lets the same experiment write the pilot and the final-corpus runs side by side.
RESULTS = Path(os.getenv("KITEBOX_RESULTS_DIR", Path(__file__).resolve().parents[2] / "results" / "l01"))


def grade_file(name: str) -> list[dict]:
    graded_path = RESULTS / f"{name}.graded.json"
    if graded_path.exists():
        return json.loads(graded_path.read_text(encoding="utf-8"))
    questions = {q.id: q for q in load_golden()}
    rows = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
    missing = [row["id"] for row in rows if row["id"] not in questions]
    if missing:  # questions renamed or removed after the run (e.g. un-08 became answerable shp-17)
        print(f"{name}: skipping {len(missing)} answers whose question no longer exists: {sorted(set(missing))}")
    rows = [row for row in rows if row["id"] in questions]
    partial_path = RESULTS / f"{name}.graded.partial.json"
    done = json.loads(partial_path.read_text(encoding="utf-8")) if partial_path.exists() else []
    seen = {(r["id"], r.get("position")) for r in done}
    for row in rows:
        if (row["id"], row.get("position")) in seen:
            continue
        verdict = grade(questions[row["id"]], row["text"])
        row["verdict"], row["reason"] = verdict.verdict, verdict.reason
        done.append(row)
        partial_path.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{name} {row['id']:9} {row.get('position', ''):6} {verdict.verdict}", flush=True)
    graded_path.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    partial_path.unlink(missing_ok=True)
    return done


def summarize(name: str, rows: list[dict], key: str | None = None) -> None:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row.get(key, "all") if key else "all"].append(row)
    print(f"\n== {name} ==")
    for group, items in groups.items():
        counts = Counter(r["verdict"] for r in items)
        tokens = sorted(r["prompt_tokens"] for r in items)
        seconds = sum(r["seconds"] for r in items) / len(items)
        print(f"{group:8} n={len(items):3} {dict(counts)} prompt_tokens={tokens[0]}..{tokens[-1]} avg {seconds:.1f}s")


def main() -> None:
    for name, key in (("A", None), ("B", None), ("C", "position")):
        if (RESULTS / f"{name}.json").exists():
            summarize(name, grade_file(name), key)


if __name__ == "__main__":
    main()
