"""Paired comparison of two runs on the SAME questions (lesson 3, model-free).

Two kinds of run file are understood:
- a graded file (<name>.graded.json: list of rows with id, verdict, cat, set). A row passes when the
  verdict is "correct" (or "partial" too with lenient=True); on an unanswerable question (cat ==
  "unanswerable") it passes when the verdict is "abstained".
- a retrieval hit file: {id: 0/1 or bool}, or a list of {id, hit}, or the lesson-4 budget-hits.json shape
  {strategy: {budget: [ids that hit]}} selected as "strategy::budget"; the ids missing from a hit list are
  misses, so the question universe (the answerable questions) is taken from the dataset.

Statistics, all on question-level pairs (same question, run A vs run B):
- difference in pass rate with a paired bootstrap interval (resample questions, keep each pair together);
- McNemar's exact test on the discordant pairs (b = A passes and B fails, c = A fails and B passes);
- a cherry-pick demo: choose the 3 questions where B looks best and see what that "proves".

Run: python -m evals.compare results/a.graded.json results/b.graded.json [--by cat]
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from math import comb
from pathlib import Path
from statistics import NormalDist

import numpy as np

Outcomes = dict[str, bool]


# ---------------------------------------------------------------- loading

def row_passed(row: dict, lenient: bool = False) -> bool:
    if row.get("cat") == "unanswerable" or row.get("answerable") is False:
        return row["verdict"] == "abstained"
    return row["verdict"] in (("correct", "partial") if lenient else ("correct",))


def outcomes_from_graded(rows: list[dict], lenient: bool = False) -> Outcomes:
    return {row["id"]: row_passed(row, lenient) for row in rows}


def graded_meta(rows: list[dict]) -> dict[str, dict[str, str]]:
    return {row["id"]: {"cat": row.get("cat", "?"), "set": row.get("set", "docs")} for row in rows}


def dataset_meta() -> dict[str, dict[str, str]]:
    """Category and question set for every answerable question (needs the YAML files, no model)."""
    from evals.dataset import load_all_conversations, load_all_golden

    questions = load_all_golden() + [c.as_question() for c in load_all_conversations()]
    return {q.id: {"cat": q.cat, "set": q.set} for q in questions if q.answerable}


def outcomes_from_hits(raw, selector: str | None = None, universe: list[str] | None = None) -> Outcomes:
    if isinstance(raw, list):
        return {row["id"]: bool(row["hit"]) for row in raw}
    if raw and all(isinstance(v, (bool, int)) for v in raw.values()):
        return {i: bool(v) for i, v in raw.items()}
    if selector is None or "::" not in selector:
        raise ValueError("budget-hits files need a selector like 'markdown sections 1500 (heading path)::4000'")
    strategy, budget = selector.rsplit("::", 1)
    hits = set(raw[strategy][budget])
    ids = universe if universe is not None else sorted(dataset_meta())
    return {i: i in hits for i in ids}


def load_run(path: str | Path, lenient: bool = False, selector: str | None = None) -> tuple[Outcomes, dict]:
    """Return (outcomes, meta) where meta maps id -> {cat, set} when the file knows it (else empty)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, list) and raw and "verdict" in raw[0]:
        return outcomes_from_graded(raw, lenient), graded_meta(raw)
    return outcomes_from_hits(raw, selector), {}


# ---------------------------------------------------------------- statistics

@dataclass(frozen=True)
class PairedResult:
    n: int
    rate_a: float
    rate_b: float
    diff: float  # B minus A
    ci: tuple[float, float]
    only_a: int  # b: A passes, B fails
    only_b: int  # c: A fails, B passes
    both: int
    neither: int
    mcnemar_p: float

    @property
    def significant(self) -> bool:
        return self.ci[0] > 0 or self.ci[1] < 0


def mcnemar_exact(only_a: int, only_b: int) -> float:
    """Two-sided exact McNemar p-value: under 'no difference' each discordant pair is a fair coin flip,
    so the smaller discordant count follows Binomial(b + c, 0.5); p = min(1, 2 * P(X <= min(b, c)))."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_bootstrap(a: np.ndarray, b: np.ndarray, n_boot: int = 10000, seed: int = 7,
                     level: float = 0.95) -> tuple[float, float]:
    """Percentile interval for mean(b) - mean(a); resamples whole questions so each pair stays together."""
    d = b.astype(float) - a.astype(float)
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    chunk = 1000
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        idx = rng.integers(0, len(d), size=(size, len(d)))
        means[start:start + size] = d[idx].mean(axis=1)
    lo, hi = np.quantile(means, [(1 - level) / 2, (1 + level) / 2])
    return float(lo), float(hi)


def common_ids(a: Outcomes, b: Outcomes) -> list[str]:
    return sorted(set(a) & set(b))


def compare(a: Outcomes, b: Outcomes, ids: list[str] | None = None, n_boot: int = 10000, seed: int = 7,
            level: float = 0.95) -> PairedResult:
    ids = ids if ids is not None else common_ids(a, b)
    if not ids:
        raise ValueError("the two runs share no question ids")
    va = np.array([a[i] for i in ids], dtype=bool)
    vb = np.array([b[i] for i in ids], dtype=bool)
    only_a, only_b = int((va & ~vb).sum()), int((~va & vb).sum())
    return PairedResult(
        n=len(ids), rate_a=float(va.mean()), rate_b=float(vb.mean()), diff=float(vb.mean() - va.mean()),
        ci=paired_bootstrap(va, vb, n_boot, seed, level), only_a=only_a, only_b=only_b,
        both=int((va & vb).sum()), neither=int((~va & ~vb).sum()), mcnemar_p=mcnemar_exact(only_a, only_b),
    )


def compare_by_group(a: Outcomes, b: Outcomes, meta: dict, key: str, min_n: int = 1,
                     n_boot: int = 5000, seed: int = 7, level: float = 0.95) -> dict[str, PairedResult]:
    groups: dict[str, list[str]] = {}
    for i in common_ids(a, b):
        groups.setdefault(meta.get(i, {}).get(key, "?"), []).append(i)
    return {g: compare(a, b, ids, n_boot, seed, level) for g, ids in sorted(groups.items()) if len(ids) >= min_n}


# ---------------------------------------------------------------- how many questions do you need?

def required_questions(diff: float, discordant_rate: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Paired sample size, normal approximation (Miller 2024, eq. 9 with one answer per question).

    Per-question difference d_i is +1 (B only), -1 (A only) or 0, so Var(d_i) = discordant_rate - diff**2.
    n = (z_{alpha/2} + z_{power})**2 * Var(d_i) / diff**2.
    """
    z = NormalDist().inv_cdf
    variance = discordant_rate - diff**2
    return int(np.ceil((z(1 - alpha / 2) + z(power)) ** 2 * variance / diff**2))


def minimum_detectable_effect(n: int, discordant_rate: float, alpha: float = 0.05, power: float = 0.8) -> float:
    """Smallest true difference detected with the given power (Miller eq. 10), solved by fixed-point steps
    because Var(d_i) itself depends on the difference."""
    z = NormalDist().inv_cdf
    k = z(1 - alpha / 2) + z(power)
    diff = k * (discordant_rate / n) ** 0.5
    for _ in range(50):
        diff = k * (max(discordant_rate - diff**2, 1e-12) / n) ** 0.5
    return float(diff)


# ---------------------------------------------------------------- the cherry-pick trap

@dataclass(frozen=True)
class CherryPick:
    k: int
    b_best: list[str]  # questions where B passes and A fails: "B wins 3-0"
    a_best: list[str]  # the mirror image: "A wins 3-0"
    random_b_ahead: float  # share of random k-question samples where B is strictly ahead
    random_a_ahead: float
    random_tied: float


def cherry_pick(a: Outcomes, b: Outcomes, k: int = 3, trials: int = 10000, seed: int = 7) -> CherryPick:
    """Show the trap. Hand-pick the k questions where B looks best and B 'wins' k-0, yet the same data holds
    k questions where A wins k-0. Also: how often does a RANDOM k-question sample favor each run?"""
    ids = common_ids(a, b)
    rng = random.Random(seed)
    b_only = [i for i in ids if b[i] and not a[i]]
    a_only = [i for i in ids if a[i] and not b[i]]
    ahead_b = ahead_a = tied = 0
    for _ in range(trials):
        sample = rng.sample(ids, k)
        delta = sum(int(b[i]) - int(a[i]) for i in sample)
        ahead_b += delta > 0
        ahead_a += delta < 0
        tied += delta == 0
    return CherryPick(k, b_only[:k], a_only[:k], ahead_b / trials, ahead_a / trials, tied / trials)


# ---------------------------------------------------------------- report

def format_result(name: str, r: PairedResult, level: float = 0.95) -> str:
    verdict = "difference outside the noise band" if r.significant else "inside the noise band (no clear difference)"
    return (f"{name}: n={r.n}  A {r.rate_a:.3f}  B {r.rate_b:.3f}  B-A {100 * r.diff:+.1f} pts "
            f"[{100 * r.ci[0]:+.1f}, {100 * r.ci[1]:+.1f}] ({level:.0%} paired bootstrap)  "
            f"b={r.only_a} c={r.only_b}  McNemar exact p={r.mcnemar_p:.4f}  -> {verdict}")


def format_cherry(c: CherryPick) -> str:
    return "\n".join([
        f"Cherry-pick demo (k={c.k}):",
        f"  the {len(c.b_best)} questions where B looks best (B pass, A fail): {c.b_best}  -> 'B wins {len(c.b_best)}-0'",
        f"  the {len(c.a_best)} questions where A looks best (A pass, B fail): {c.a_best}  -> 'A wins {len(c.a_best)}-0'",
        f"  random {c.k}-question samples: B ahead {c.random_b_ahead:.1%}, A ahead {c.random_a_ahead:.1%}, "
        f"tied {c.random_tied:.1%}",
    ])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_a")
    parser.add_argument("run_b")
    parser.add_argument("--by", choices=["cat", "set"], help="also compare inside each category / question set")
    parser.add_argument("--lenient", action="store_true", help="count partial as a pass")
    parser.add_argument("--select-a", help="'strategy::budget' for a budget-hits.json file")
    parser.add_argument("--select-b")
    parser.add_argument("--cherry", action="store_true", help="run the 3-question cherry-pick demo")
    args = parser.parse_args(argv)
    a, meta_a = load_run(args.run_a, args.lenient, args.select_a)
    b, meta_b = load_run(args.run_b, args.lenient, args.select_b)
    print(format_result("ALL", compare(a, b)))
    if args.by:
        meta = meta_a or meta_b or dataset_meta()
        for group, result in compare_by_group(a, b, meta, args.by).items():
            print(format_result(f"  {args.by}={group}", result))
    if args.cherry:
        print(format_cherry(cherry_pick(a, b)))


if __name__ == "__main__":
    main()
