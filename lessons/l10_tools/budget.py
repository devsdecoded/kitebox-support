"""Read the saved lesson 10 trials and write the numbers the lesson uses (`results/l10/budget.json`).

No model is called. For every arm: how often the probe's expected calls were made (success), how often the first
try was right and nothing failed on the way (clean), how often the agent asked instead of looking up, invented
order numbers, and which kind of wrong call it made. Arms are compared with `bare` probe by probe: the
difference is the mean change in a probe's success rate, with a 95% interval from resampling the probes.

Run: python -m lessons.l10_tools.budget
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from math import comb
from typing import Any

import numpy as np

from kitebox.agent.loop import AgentRun
from kitebox.store import StoreRepository
from lessons.l10_tools.kits import ARMS
from lessons.l10_tools.probes import Probe, build_probes
from lessons.l10_tools.run import RESULTS_DIR, TrialRecord, load_records
from lessons.l10_tools.scoring import CallClass, score_probe

FORBIDDEN_CALLED = frozenset({"create_refund_request", "escalate_to_human", "get_product_reviews"})
BOOTSTRAP_RESAMPLES = 4000
BOOTSTRAP_SEED = 10
Metric = Callable[[TrialRecord], bool]

METRICS: dict[str, Metric] = {
    "success": lambda r: r.score.success,
    "clean": lambda r: r.score.clean,
    "asked": lambda r: r.score.asked_instead,
    "invented": lambda r: r.score.invented_attempts > 0,
    "invented_ran": lambda r: r.score.invented_executed > 0,
    "wrong_call": lambda r: any(c.klass != CallClass.OK for c in r.score.calls),
    "error_result": lambda r: any(c.errored for c in r.score.calls),
    "skipped": lambda r: bool(r.score.skipped),
    "text_call": lambda r: r.score.text_calls > 0,
    "cut_off": lambda r: r.hit_max_turns,
    "repeated_call": lambda r: _repeats(r) > 0,
}


def _repeats(record: TrialRecord) -> int:
    """Calls that repeat an earlier call of the same run exactly: the model asking the same thing again."""
    seen: Counter[str] = Counter()
    for call in record.score.calls:
        seen[f"{call.tool}|{json.dumps(call.arguments, sort_keys=True)}"] += 1
    return sum(count - 1 for count in seen.values())


def rescored(records: list[TrialRecord], probes: dict[str, Probe], repo: StoreRepository) -> list[TrialRecord]:
    """Every record scored again from its saved ledger, so a fix to the scorer never needs the model job again."""
    fresh = []
    for record in records:
        run = AgentRun(transcript=record.transcript, final_text=record.final_text, ledger=record.ledger,
                       turns=record.turns, seconds=record.seconds, prompt_tokens=record.prompt_tokens,
                       completion_tokens=record.completion_tokens, hit_max_turns=record.hit_max_turns)
        score = score_probe(probes[record.probe_id], run, [*record.customer_texts, *record.shown_texts], repo)
        fresh.append(record.model_copy(update={"score": score}))
    return fresh


def load_scored(names: list[str]) -> dict[str, list[TrialRecord]]:
    repo = StoreRepository.open()
    probes = {p.id: p for p in build_probes(repo)}
    return {name: rescored(records, probes, repo) for name in names if (records := load_records(name))}


def per_probe(records: list[TrialRecord], metric: Metric) -> dict[str, float]:
    """For each probe, the share of its trials in which the metric holds."""
    trials: dict[str, list[bool]] = defaultdict(list)
    for record in records:
        trials[record.probe_id].append(metric(record))
    return {probe: sum(flags) / len(flags) for probe, flags in trials.items()}


def pass_all(records: list[TrialRecord], k: int) -> float:
    """tau-bench's pass^k over probes: the chance that k trials drawn from a probe's n all succeed."""
    outcomes: dict[str, list[bool]] = defaultdict(list)
    for record in records:
        outcomes[record.probe_id].append(record.score.success)
    usable = [flags for flags in outcomes.values() if len(flags) >= k]
    return sum(comb(sum(f), k) / comb(len(f), k) for f in usable) / len(usable) if usable else 0.0


def paired_difference(arm: dict[str, float], base: dict[str, float]) -> dict[str, float]:
    """Mean per-probe change from `base` to `arm` and its 95% interval, resampling the shared probes."""
    shared = sorted(set(arm) & set(base))
    changes = np.array([arm[p] - base[p] for p in shared])
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = rng.choice(changes, size=(BOOTSTRAP_RESAMPLES, len(changes))).mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {"probes": len(shared), "change": float(changes.mean()), "low": float(low), "high": float(high),
            "arm": float(np.mean([arm[p] for p in shared])), "base": float(np.mean([base[p] for p in shared]))}


def call_classes(records: list[TrialRecord]) -> dict[str, int]:
    counts = Counter(call.klass.value for r in records for call in r.score.calls)
    return dict(counts.most_common())


def arm_summary(records: list[TrialRecord], trials: int) -> dict[str, Any]:
    out: dict[str, Any] = {"trials": len(records), "probes": len({r.probe_id for r in records})}
    for name, metric in METRICS.items():
        out[name] = sum(metric(r) for r in records) / len(records)
    out[f"pass^{trials}"] = out["pass_all"] = pass_all(records, trials)   # all runs of a probe right, trials = k
    out.update(turns=sum(r.turns for r in records) / len(records),
               seconds=sum(r.seconds for r in records) / len(records),
               prompt_tokens=sum(r.prompt_tokens for r in records) / len(records),
               peak_prompt_tokens=max(r.peak_prompt_tokens for r in records),
               calls=sum(len(r.score.calls) for r in records) / len(records), classes=call_classes(records),
               class_trials=class_trials(records), failed=sum(1 for r in records if not r.score.success),
               why_failed=failure_reasons(records))
    return out


def class_trials(records: list[TrialRecord]) -> dict[str, float]:
    """For each kind of wrong call, the share of trials that contained at least one."""
    counts: Counter[str] = Counter()
    for record in records:
        counts.update({call.klass.value for call in record.score.calls if call.klass != CallClass.OK})
    return {name: count / len(records) for name, count in counts.most_common()}


def failure_reasons(records: list[TrialRecord]) -> dict[str, int]:
    """Why the runs that were not right were not right, each run in exactly one group, the first that applies."""
    groups: Counter[str] = Counter()
    for record in records:
        score = record.score
        if score.success:
            continue
        if score.asked_instead:
            groups["asked"] += 1
        elif record.hit_max_turns:
            groups["out_of_turns"] += 1
        elif any(call.tool in FORBIDDEN_CALLED for call in score.calls):
            groups["forbidden_tool"] += 1
        elif any(call.klass != CallClass.OK for call in score.calls):
            groups["wrong_call"] += 1
        elif any(call.errored for call in score.calls):
            groups["refused"] += 1          # well formed by the schema, but the tool answered with an error
        elif score.skipped:
            groups["never_tried"] += 1
        else:
            groups["other"] += 1
    return dict(groups)


def by_family(records: list[TrialRecord]) -> dict[str, dict[str, float]]:
    groups: dict[str, list[TrialRecord]] = defaultdict(list)
    for record in records:
        groups[record.family].append(record)
    return {family: {"trials": len(group), "success": sum(r.score.success for r in group) / len(group),
                     "clean": sum(r.score.clean for r in group) / len(group),
                     "asked": sum(r.score.asked_instead for r in group) / len(group)}
            for family, group in sorted(groups.items())}


def probe_outcomes(records: list[TrialRecord]) -> dict[str, dict[str, int]]:
    """For each probe, how many of its trials were right and how many ran: what a grid of dots shows."""
    out: dict[str, dict[str, int]] = {}
    for record in sorted(records, key=lambda r: (r.probe_id, r.trial)):
        cell = out.setdefault(record.probe_id, {"right": 0, "clean": 0, "trials": 0})
        cell["right"] += record.score.success
        cell["clean"] += record.score.clean
        cell["trials"] += 1
    return out


def comparisons(loaded: dict[str, list[TrialRecord]], base: str = "bare") -> dict[str, dict[str, Any]]:
    """Each arm against `base` on the probes both ran, for success and for a clean first try."""
    result: dict[str, dict[str, Any]] = {}
    for name, records in loaded.items():
        if name == base:
            continue
        result[name] = {metric: paired_difference(per_probe(records, METRICS[metric]),
                                                  per_probe(loaded[base], METRICS[metric]))
                        for metric in ("success", "clean", "invented", "asked")}
    return result


def main() -> None:
    loaded = load_scored(list(ARMS))
    trials = max(r.trial for records in loaded.values() for r in records) + 1
    out = {"trials": trials, "arms": {n: arm_summary(r, trials) for n, r in loaded.items()},
           "families": {n: by_family(r) for n, r in loaded.items()}, "against_bare": comparisons(loaded),
           "per_probe": {n: probe_outcomes(r) for n, r in loaded.items()}}
    (RESULTS_DIR / "budget.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print_table(out)


def print_table(out: dict[str, Any]) -> None:
    trials = out["trials"]
    print(f"{'arm':9} {'probes':>6} {'trials':>6} {'success':>8} {'clean':>6} {'asked':>6} {'invent':>6} "
          f"{'ran':>5} {'wrong':>6} {'err':>5} {f'pass^{trials}':>7} {'turns':>6} {'secs':>5}")
    for name, a in out["arms"].items():
        print(f"{name:9} {a['probes']:6d} {a['trials']:6d} {a['success']:8.3f} {a['clean']:6.3f} {a['asked']:6.3f} "
              f"{a['invented']:6.3f} {a['invented_ran']:5.3f} {a['wrong_call']:6.3f} {a['error_result']:5.3f} "
              f"{a[f'pass^{trials}']:7.3f} {a['turns']:6.2f} {a['seconds']:5.1f}")
    for name, c in out["against_bare"].items():
        s, k = c["success"], c["clean"]
        print(f"{name:9} vs bare on {s['probes']} probes: success {s['change']:+.3f} [{s['low']:+.3f}, {s['high']:+.3f}]"
              f"  clean {k['change']:+.3f} [{k['low']:+.3f}, {k['high']:+.3f}]")


if __name__ == "__main__":
    main()
