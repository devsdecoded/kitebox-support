"""How well does the LLM judge agree with a person? (lesson 3, model-free)

Inputs:
- the labeling-page export: {"page": name, "labels": {question_id: {"verdict": ..., "note": ...}}}
  (see evals/labeling/template.html);
- the judge's graded file written by evals/grade_answers.py: a JSON list of rows with at least
  {id, verdict}, where verdict is one of correct / partial / incorrect / abstained / invented / error.

Outputs: the confusion matrix (rows = human, columns = judge), percent agreement, Cohen's kappa with a
bootstrap interval, per-class recall and precision of the judge, the judge's pass-rate bias, and the list
of disagreements.

Run: python -m evals.agreement path/to/kitebox-labels-<name>.json results/<run>.graded.json [--show 20]
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

CLASS_ORDER = ["correct", "partial", "incorrect", "abstained", "invented", "error"]


@dataclass(frozen=True)
class Disagreement:
    id: str
    human: str
    judge: str
    note: str = ""
    reason: str = ""


@dataclass
class AgreementReport:
    n: int
    classes: list[str]
    matrix: list[list[int]]  # matrix[human][judge]
    percent_agreement: float
    chance_agreement: float
    kappa: float
    kappa_ci: tuple[float, float] | None
    per_class: dict[str, dict[str, float | int | None]]
    human_pass_rate: float
    judge_pass_rate: float
    only_in_labels: list[str] = field(default_factory=list)
    only_in_graded: int = 0
    disagreements: list[Disagreement] = field(default_factory=list)


def load_human_labels(path: str | Path) -> dict[str, dict]:
    """Read the labeling-page export. Entries without a verdict (page skipped) are dropped."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    labels = raw["labels"] if isinstance(raw, dict) and "labels" in raw else raw
    return {qid: lab for qid, lab in labels.items() if isinstance(lab, dict) and lab.get("verdict")}


def load_graded(path: str | Path) -> dict[str, dict]:
    """Read a <name>.graded.json file: id -> row (verdict, reason, ...)."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    return {row["id"]: row for row in rows}


def pair_labels(human: dict[str, dict], graded: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Ids present in both files (sorted), and the ids a person labeled that the judge never graded."""
    common = sorted(set(human) & set(graded))
    return common, sorted(set(human) - set(graded))


def confusion_matrix(pairs: list[tuple[str, str]], classes: list[str]) -> list[list[int]]:
    index = {c: i for i, c in enumerate(classes)}
    matrix = [[0] * len(classes) for _ in classes]
    for human, judge in pairs:
        matrix[index[human]][index[judge]] += 1
    return matrix


def percent_agreement(matrix: list[list[int]]) -> float:
    total = sum(map(sum, matrix))
    return sum(matrix[i][i] for i in range(len(matrix))) / total if total else float("nan")


def cohen_kappa(matrix: list[list[int]]) -> tuple[float, float, float]:
    """Return (kappa, observed agreement, chance agreement) from a square confusion matrix.

    kappa = (p_o - p_e) / (1 - p_e), where p_e = sum over classes of (row share * column share).
    When p_e == 1 (both raters always use one class) kappa is undefined; nan is returned.
    """
    total = sum(map(sum, matrix))
    if not total:
        return float("nan"), float("nan"), float("nan")
    observed = sum(matrix[i][i] for i in range(len(matrix))) / total
    rows = [sum(r) / total for r in matrix]
    cols = [sum(matrix[i][j] for i in range(len(matrix))) / total for j in range(len(matrix))]
    expected = sum(r * c for r, c in zip(rows, cols))
    if expected >= 1.0:
        return float("nan"), observed, expected
    return (observed - expected) / (1 - expected), observed, expected


def kappa_bootstrap_ci(pairs: list[tuple[str, str]], classes: list[str], n_boot: int = 2000,
                       seed: int = 7, level: float = 0.95) -> tuple[float, float] | None:
    """Percentile bootstrap over questions. Resamples where kappa is undefined are skipped."""
    if len(pairs) < 2:
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(n_boot):
        sample = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        k = cohen_kappa(confusion_matrix(sample, classes))[0]
        if k == k:  # not nan
            values.append(k)
    if len(values) < n_boot // 2:
        return None
    values.sort()
    lo = values[int(len(values) * (1 - level) / 2)]
    hi = values[min(len(values) - 1, int(len(values) * (1 + level) / 2))]
    return lo, hi


def per_class_results(matrix: list[list[int]], classes: list[str]) -> dict[str, dict[str, float | int | None]]:
    """For each class: how many humans said it, how many the judge said it, recall and precision of the judge.

    recall = of the answers a person put in this class, the share the judge also put there;
    precision = of the answers the judge put in this class, the share a person agreed with.
    """
    out: dict[str, dict[str, float | int | None]] = {}
    for i, name in enumerate(classes):
        human_n = sum(matrix[i])
        judge_n = sum(matrix[r][i] for r in range(len(classes)))
        hit = matrix[i][i]
        out[name] = {"human_n": human_n, "judge_n": judge_n, "agree": hit,
                     "recall": hit / human_n if human_n else None,
                     "precision": hit / judge_n if judge_n else None}
    return out


def build_report(human: dict[str, dict], graded: dict[str, dict], n_boot: int = 2000, seed: int = 7) -> AgreementReport:
    common, only_labels = pair_labels(human, graded)
    pairs = [(human[i]["verdict"], graded[i]["verdict"]) for i in common]
    seen = {v for p in pairs for v in p}
    classes = [c for c in CLASS_ORDER if c in seen] + sorted(seen - set(CLASS_ORDER))
    matrix = confusion_matrix(pairs, classes)
    kappa, observed, expected = cohen_kappa(matrix)
    n = len(pairs)
    return AgreementReport(
        n=n, classes=classes, matrix=matrix, percent_agreement=observed, chance_agreement=expected,
        kappa=kappa, kappa_ci=kappa_bootstrap_ci(pairs, classes, n_boot, seed),
        per_class=per_class_results(matrix, classes),
        human_pass_rate=sum(h == "correct" for h, _ in pairs) / n if n else float("nan"),
        judge_pass_rate=sum(j == "correct" for _, j in pairs) / n if n else float("nan"),
        only_in_labels=only_labels, only_in_graded=len(set(graded) - set(human)),
        disagreements=find_disagreements(human, graded, common),
    )


def find_disagreements(human: dict[str, dict], graded: dict[str, dict], ids: list[str]) -> list[Disagreement]:
    return [Disagreement(i, human[i]["verdict"], graded[i]["verdict"], human[i].get("note", ""),
                         graded[i].get("reason", ""))
            for i in ids if human[i]["verdict"] != graded[i]["verdict"]]


def kappa_band(kappa: float) -> str:
    """Landis & Koch (1977) labels. A convention, not a law: use them as a rough reading only."""
    if kappa != kappa:
        return "undefined"
    for limit, name in [(0.0, "poor"), (0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")]:
        if kappa <= limit:
            return name
    return "almost perfect"


def format_report(report: AgreementReport, show: int = 20) -> str:
    lines = [f"n = {report.n} answers labeled by a person and graded by the judge"]
    if report.only_in_labels:
        lines.append(f"  {len(report.only_in_labels)} labeled ids missing from the graded file: {report.only_in_labels[:5]}")
    width = max(len(c) for c in report.classes) + 2
    lines.append("\nconfusion matrix (rows = human, columns = judge)")
    lines.append(" " * width + "".join(f"{c:>{width}}" for c in report.classes))
    for name, row in zip(report.classes, report.matrix):
        lines.append(f"{name:<{width}}" + "".join(f"{v:>{width}}" for v in row))
    ci = f" [{report.kappa_ci[0]:.2f}, {report.kappa_ci[1]:.2f}] (95% bootstrap)" if report.kappa_ci else ""
    lines.append(f"\npercent agreement {report.percent_agreement:.1%}  (agreement expected by chance {report.chance_agreement:.1%})")
    lines.append(f"Cohen's kappa     {report.kappa:.3f}{ci}  ({kappa_band(report.kappa)} by Landis & Koch)")
    lines.append(f"pass rate (verdict == correct): human {report.human_pass_rate:.1%}, judge {report.judge_pass_rate:.1%}")
    lines.append("\nper class (judge as a predictor of the human label)")
    for name, r in report.per_class.items():
        rec = "n/a" if r["recall"] is None else f"{r['recall']:.0%}"
        prec = "n/a" if r["precision"] is None else f"{r['precision']:.0%}"
        lines.append(f"  {name:<10} human {r['human_n']:>3}  judge {r['judge_n']:>3}  recall {rec:>4}  precision {prec:>4}")
    lines.append(f"\n{len(report.disagreements)} disagreements (showing {min(show, len(report.disagreements))})")
    for d in report.disagreements[:show]:
        lines.append(f"  {d.id}: human={d.human} judge={d.judge} | note: {d.note or '-'} | judge reason: {d.reason or '-'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("labels", help="labeling-page export (kitebox-labels-<name>.json)")
    parser.add_argument("graded", help="<name>.graded.json written by evals.grade_answers")
    parser.add_argument("--show", type=int, default=20, help="how many disagreements to print")
    args = parser.parse_args(argv)
    report = build_report(load_human_labels(args.labels), load_graded(args.graded))
    print(format_report(report, args.show))


if __name__ == "__main__":
    main()

