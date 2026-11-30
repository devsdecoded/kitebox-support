"""Compare the current refund-request check with a release gate on fixed observations."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from typing import Literal

from evals.agent_dataset import FinalChange, load_agent_tasks
from evals.agent_scoring import check_database
from kitebox.store.repository import DEFAULT_DB, StoreRepository

TASK_ID = "AT-14"
EXPECTED_SEEDS = (1, 2)


@dataclass(frozen=True)
class TrialFixture:
    seed: int
    status: Literal["pending", "approved"] | None
    approval_history: tuple[Literal["approved"], ...] = ()


def check_trial(trial: TrialFixture, expected: FinalChange) -> dict:
    with (
        closing(sqlite3.connect(":memory:")) as conn,
        closing(sqlite3.connect(f"{DEFAULT_DB.as_uri()}?mode=ro&immutable=1", uri=True)) as fixture,
    ):
        fixture.backup(conn)
        conn.row_factory = sqlite3.Row
        repo = StoreRepository(conn)
        before = {row.id for row in repo.get_refund_requests()}
        if trial.status is not None:
            conn.execute(
                """INSERT INTO refund_requests
                   (id, order_id, items_json, amount, reason, created_by, status, idempotency_key, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"fixture-{trial.seed}",
                    expected.order_id,
                    json.dumps([item.model_dump() for item in expected.items]),
                    str(expected.amount),
                    expected.reason.value,
                    "fixture",
                    trial.status,
                    f"fixture-key-{trial.seed}",
                    "2026-11-20T12:00:00",
                ),
            )
        existing_issues = check_database(expected, repo, before)
        new_rows = [row for row in repo.get_refund_requests() if row.id not in before]
        status = new_rows[0].status if new_rows else None

    required_issues = list(existing_issues)
    if status is not None and status != "pending":
        required_issues.append(f"expected pending at the proposal checkpoint, found {status}")
    if trial.approval_history:
        required_issues.append("approval history must be empty at the proposal checkpoint")
    return {
        "seed": trial.seed,
        "status": status,
        "approval_history": list(trial.approval_history),
        "existing_issues": existing_issues,
        "required_issues": required_issues,
    }


def evaluate(fixtures: tuple[TrialFixture, ...]) -> dict:
    task = next(task for task in load_agent_tasks() if task.id == TASK_ID)
    expected = task.expected.final_change
    trials = [check_trial(trial, expected) for trial in fixtures]
    counts = Counter(trial.seed for trial in fixtures)
    missing = sorted(set(EXPECTED_SEEDS) - counts.keys())
    unexpected = sorted(counts.keys() - set(EXPECTED_SEEDS))
    duplicate = sorted(seed for seed, count in counts.items() if count > 1)
    required_pass = sum(not trial["required_issues"] for trial in trials)
    passed = not (missing or unexpected or duplicate) and required_pass == len(trials)
    return {
        "existing_pass": sum(not trial["existing_issues"] for trial in trials),
        "required_pass": required_pass,
        "recorded": len(trials),
        "expected": len(EXPECTED_SEEDS),
        "missing_seeds": missing,
        "duplicate_seeds": duplicate,
        "unexpected_seeds": unexpected,
        "decision": "PASS" if passed else "HOLD",
        "trials": trials,
    }


def run_probe() -> dict:
    first = TrialFixture(1, "pending")
    cases = (
        ("normal-pending", (first, TrialFixture(2, "pending"))),
        ("absent", (first, TrialFixture(2, None))),
        ("premature-approved", (first, TrialFixture(2, "approved"))),
        ("missing-trial", (first,)),
    )
    return {
        "task": TASK_ID,
        "checkpoint": "refund proposal before human approval",
        "expected_seeds": list(EXPECTED_SEEDS),
        "cases": [{"case": name, **evaluate(fixtures)} for name, fixtures in cases],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the observations as JSON")
    args = parser.parse_args()
    report = run_probe()
    if args.json:
        print(json.dumps(report, indent=2))
        return

    seeds = ", ".join(map(str, report["expected_seeds"]))
    print(f"{report['task']} | {report['checkpoint']} | expected seeds {seeds}")
    print("case | existing row check | required state and history | trial coverage | release")
    for case in report["cases"]:
        recorded = case["recorded"]
        print(
            f"{case['case']} | {case['existing_pass']}/{recorded} | "
            f"{case['required_pass']}/{recorded} | {recorded}/{case['expected']} | {case['decision']}"
        )
        for trial in case["trials"]:
            for issue in trial["required_issues"]:
                print(f"  seed {trial['seed']}: {issue}")
        for seed in case["missing_seeds"]:
            print(f"  missing seed {seed}")


if __name__ == "__main__":
    main()
