"""Regression gate: fail when a new run is clearly worse than the baseline (lesson 3, model-free).

CI runs this on SAVED result files, so no model is needed at gate time. The rule, in plain words:

1. Coverage: the new run must answer (almost) every question the baseline answered. A question that
   silently disappeared would otherwise look like "no regression".
2. Overall: compute the paired bootstrap interval of (new - baseline). FAIL when the whole interval lies
   below -tolerance, i.e. we are 95% sure the new run is worse by more than the tolerance. A drop that sits
   inside the noise band does not fail the gate (it cannot be told apart from re-running the same system).
3. Optional floor: FAIL when the new pass rate is under an absolute floor.
4. Groups (category or set) with at least --min-group questions get the same test at a stricter level
   (Bonferroni: alpha / number of groups tested) so that checking 16 categories does not cry wolf.

Exit code 0 = pass, 1 = fail, so it works as a CI step or from pytest (call evaluate_gate).

Run: python -m evals.gate results/baseline.graded.json results/new.graded.json [--by cat] [--tolerance 0.01]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field

from evals.compare import (
    Outcomes,
    PairedResult,
    common_ids,
    compare,
    compare_by_group,
    dataset_meta,
    load_run,
)


@dataclass
class GateResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    overall: PairedResult | None = None
    groups: dict[str, PairedResult] = field(default_factory=dict)
    coverage: float = 1.0

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1, default=str)


def worse_than(result: PairedResult, tolerance: float) -> bool:
    """True when even the optimistic end of the interval is below -tolerance."""
    return result.ci[1] < -tolerance


def evaluate_gate(baseline: Outcomes, new: Outcomes, meta: dict | None = None, group_key: str | None = None,
                  tolerance: float = 0.0, floor: float | None = None, min_coverage: float = 0.98,
                  min_group: int = 30, level: float = 0.95, n_boot: int = 10000, seed: int = 7) -> GateResult:
    ids = common_ids(baseline, new)
    coverage = len(ids) / len(baseline) if baseline else 0.0
    result = GateResult(passed=True, coverage=coverage)
    if coverage < min_coverage or not ids:
        result.passed = False
        result.reasons.append(f"coverage {coverage:.1%} of the baseline questions is below {min_coverage:.0%}")
        return result
    result.overall = compare(baseline, new, ids, n_boot, seed, level)
    if worse_than(result.overall, tolerance):
        result.passed = False
        result.reasons.append(
            f"overall: {100 * result.overall.diff:+.1f} pts, interval upper end {100 * result.overall.ci[1]:+.1f} "
            f"is below -{100 * tolerance:.1f}")
    if floor is not None and result.overall.rate_b < floor:
        result.passed = False
        result.reasons.append(f"pass rate {result.overall.rate_b:.3f} is under the floor {floor:.3f}")
    if group_key and meta:
        _check_groups(result, baseline, new, meta, group_key, tolerance, min_group, level, n_boot, seed)
    return result


def _check_groups(result: GateResult, baseline: Outcomes, new: Outcomes, meta: dict, key: str, tolerance: float,
                  min_group: int, level: float, n_boot: int, seed: int) -> None:
    sizes = compare_by_group(baseline, new, meta, key, min_n=min_group, n_boot=200, seed=seed)
    if not sizes:
        return
    strict_level = 1 - (1 - level) / len(sizes)  # Bonferroni
    result.groups = compare_by_group(baseline, new, meta, key, min_n=min_group, n_boot=n_boot, seed=seed,
                                     level=strict_level)
    for name, r in result.groups.items():
        if worse_than(r, tolerance):
            result.passed = False
            result.reasons.append(f"{key}={name}: {100 * r.diff:+.1f} pts (n={r.n}), "
                                  f"interval upper end {100 * r.ci[1]:+.1f} at level {strict_level:.4f}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("baseline")
    parser.add_argument("new")
    parser.add_argument("--by", choices=["cat", "set"])
    parser.add_argument("--tolerance", type=float, default=0.0, help="allowed drop as a fraction (0.01 = 1 point)")
    parser.add_argument("--floor", type=float, help="absolute minimum pass rate for the new run")
    parser.add_argument("--min-coverage", type=float, default=0.98)
    parser.add_argument("--min-group", type=int, default=30)
    parser.add_argument("--lenient", action="store_true", help="count partial as a pass")
    parser.add_argument("--select-baseline")
    parser.add_argument("--select-new")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    base, meta_a = load_run(args.baseline, args.lenient, args.select_baseline)
    new, meta_b = load_run(args.new, args.lenient, args.select_new)
    meta = meta_a or meta_b or (dataset_meta() if args.by else {})
    result = evaluate_gate(base, new, meta, args.by, args.tolerance, args.floor, args.min_coverage, args.min_group)
    if args.json:
        print(result.to_json())
    else:
        o = result.overall
        if o:
            print(f"baseline {o.rate_a:.3f} -> new {o.rate_b:.3f}  ({100 * o.diff:+.1f} pts, "
                  f"[{100 * o.ci[0]:+.1f}, {100 * o.ci[1]:+.1f}], b={o.only_a} c={o.only_b}, McNemar p={o.mcnemar_p:.4f})")
        print("GATE PASSED" if result.passed else "GATE FAILED: " + "; ".join(result.reasons))
    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
