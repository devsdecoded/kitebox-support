"""Replay the three Lesson 3 experiments offline. Run from the course repo."""
import json
from collections import Counter
from pathlib import Path
from statistics import median

from evals.agreement import cohen_kappa
from evals.compare import compare, format_result, row_passed
from evals.gate import evaluate_gate

RESULTS = Path(__file__).resolve().parents[2] / "results"


def read(relative):
    return json.loads((RESULTS / relative).read_text(encoding="utf-8"))


def indexed(rows):
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate question ID")
    return by_id


def answer_pair():
    a, b = (indexed(read(f"l08/{arm}.graded.json")) for arm in ("plain", "grounded"))
    if a.keys() != b.keys() or any((a[i]["chunks"], a[i]["set"], a[i]["cat"]) !=
                                    (b[i]["chunks"], b[i]["set"], b[i]["cat"]) for i in a):
        raise ValueError("Inputs or retrieved chunk IDs differ between answer runs")
    return a, b


def strip_one_bracket_pair(source_id):
    return source_id[1:-1] if source_id.startswith("[") and source_id.endswith("]") else source_id


def bracket_only_handoffs(baseline, checked):
    """Handoffs made in code where every proposed source ID was one bracketed copy of a supplied passage ID.

    Returns the IDs of those handoffs, the number of handoffs in code and the lost answers among them.
    """
    handoffs = {i: r for i, r in checked.items() if r["reason"] == "the pipeline handed off in code"}
    bracket_only = [i for i, r in handoffs.items() if r["invented_citations"] and
                    all(strip_one_bracket_pair(c) in r["chunks"] for c in r["invented_citations"])]
    lost = [i for i in bracket_only if row_passed(baseline[i]) and not row_passed(checked[i])]
    return bracket_only, len(handoffs), lost


def main():
    routes = read("l03/prompt-trial.json")["rows"]
    for arm in ("broad", "literal"):
        print(arm, sum(row[arm] == row["expected"] for row in routes), "correct routes of", len(routes))
    a, b = answer_pair()
    runs = [{i: row_passed(row) for i, row in rows.items()} for rows in (a, b)]
    paired = compare(*runs)
    print(format_result("Saved answer verdicts", paired))
    print("Both pass", paired.both, "baseline only", paired.only_a, "candidate only", paired.only_b, "both fail", paired.neither)
    for arm, rows in (("baseline", a), ("candidate", b)):
        print(arm, Counter((r["cat"] == "unanswerable", row_passed(r)) for r in rows.values()))
    decision = evaluate_gate(*runs, tolerance=0.01)
    print("Release decision:", "PASS" if decision.passed else "HOLD", decision.reasons)
    lenient = evaluate_gate(*({i: row_passed(r, lenient=True) for i, r in rows.items()} for rows in (a, b)),
                            tolerance=0.01)
    print("Release decision if partial replies count as passes:", "PASS" if lenient.passed else "HOLD",
          format_result("lenient", lenient.overall))
    bracketed, handed_off, lost = bracket_only_handoffs(a, b)
    print(f"Handoffs in code {handed_off}; every proposed ID bracketed and supplied: {len(bracketed)}; "
          f"lost answers among them: {len(lost)} of {paired.only_a}")
    bm25 = next(row for row in read("l05/retrieval-all.json") if row["method"] == "BM25")
    for group in ("set:docs", "set:customer"):
        print("BM25", group, bm25[group]["hit@5"], "n =", bm25[group]["n"])
    public = read("l03/mtrag-ratings.json")
    matrix = [[0, 0], [0, 0]]
    for row in public:
        human = median(row["human"]) == 4
        judge = row["judge"] == 1
        matrix[int(human)][int(judge)] += 1
    print("IBM MTRAG faithfulness, strict threshold, rows human [below, full], columns judge [below, full]:", matrix)
    kappa, observed, expected = cohen_kappa(matrix)
    print(f"Agreement {observed:.1%}; expected from margins {expected:.1%}; kappa {kappa:.3f}")


if __name__ == "__main__":
    main()
