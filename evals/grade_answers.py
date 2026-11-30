"""Grade any answer file and print the scoreboard by question set and category.

An answer file is a JSON list of rows with at least {id, text}; rows from the grounded pipeline also carry
"abstained" (decided in code), which is trusted without asking the judge. Questions with a trap (an archived
page or a forum post that states a wrong answer) get a second check: did the answer repeat the trap's claim?
Verdicts are cached next to the input (<name>.graded.json), so re-runs only grade new rows.

Run: python -m evals.grade_answers results/l08/grounded.json [more files...]
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from evals.dataset import Question, load_all_conversations, load_all_golden
from evals.judge import Verdict, grade, repeats_claim


def questions_by_id() -> dict[str, Question]:
    qs = load_all_golden() + [c.as_question() for c in load_all_conversations()]
    return {q.id: q for q in qs}


def verdict_for(question: Question, row: dict) -> Verdict:
    if row.get("abstained"):
        return Verdict(verdict="abstained", reason="the pipeline handed off in code")
    return grade(question, row["text"])


def grade_file(path: Path) -> list[dict]:
    graded_path = path.with_name(path.stem + ".graded.json")
    graded = {r["id"]: r for r in json.loads(graded_path.read_text(encoding="utf-8"))} if graded_path.exists() else {}
    questions = questions_by_id()
    for row in json.loads(path.read_text(encoding="utf-8")):
        if row["id"] in graded or row["id"] not in questions:
            continue
        question = questions[row["id"]]
        verdict = verdict_for(question, row)
        out = {**row, "verdict": verdict.verdict, "reason": verdict.reason}
        if question.trap and not row.get("abstained"):
            out["repeated_trap"] = repeats_claim(question, row["text"])
        graded[row["id"]] = out
        graded_path.write_text(json.dumps(list(graded.values()), indent=1, ensure_ascii=False), encoding="utf-8")
    return list(graded.values())


def scoreboard(name: str, rows: list[dict]) -> None:
    groups: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        for g in ("ALL", f"set:{r.get('set', 'docs')}", r.get("cat", "?")):
            groups[g][r["verdict"]] += 1
            if r.get("repeated_trap"):
                groups[g]["repeated_trap"] += 1
    print(f"\n== {name} ==")
    for g, c in sorted(groups.items(), key=lambda kv: (kv[0] != "ALL", not kv[0].startswith("set:"), kv[0])):
        n = sum(v for k, v in c.items() if k != "repeated_trap")
        share = {k: f"{100 * v / n:.0f}%" for k, v in sorted(c.items()) if k != "repeated_trap"}
        trap = f"  repeated trap: {c['repeated_trap']}" if c["repeated_trap"] else ""
        print(f"  {g:18} n={n:3} {share}{trap}")


def main(paths: list[str]) -> None:
    for p in map(Path, paths):
        scoreboard(p.stem, grade_file(p))


if __name__ == "__main__":
    main(sys.argv[1:])
