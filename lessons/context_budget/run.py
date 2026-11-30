"""Write the deterministic working-context study and its serialized prompt traces."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from statistics import mean

from lessons.context_budget.fixtures import HELP, panel
from lessons.context_budget.replay import STRATEGIES, assemble, replay, resolve

OUT = Path(__file__).resolve().parents[2] / "results" / "context-budget" / "replay.json"
SOURCES = (
    "delivery-problems", "holiday-returns-2025", "holiday-returns-2026",
    "price-adjustment-and-match", "returns-us", "start-a-return", "warranty-kite",
)


def summarize(rows: list[dict]) -> dict:
    groups: dict[str, dict] = {}
    for kind in ("ordinary", "stress"):
        groups[kind] = {}
        for strategy in STRATEGIES:
            group = [row for row in rows if row["kind"] == kind and row["strategy"] == strategy]
            groups[kind][strategy] = {
                "cases": len(group), "fit": sum(row["fits"] for row in group),
                "ready": sum(row["ready"] for row in group),
                "mean_utf8_bytes": round(mean(row["bytes"] for row in group), 2),
                "scoped_fetch_attempts": sum(row["evidence_fetches"] for row in group),
            }
    return groups


def report() -> dict:
    cases = panel()
    rows = [replay(case, strategy) for case in cases for strategy in STRATEGIES]
    tablet = next(case for case in cases if case.id == "tablet-correction-overflow")
    evidence = tablet.blocks[1].evidence[0]
    store = {evidence.ref: evidence}
    approved = resolve(store, evidence.ref, evidence.scope, evidence.revision)
    wrong_case = resolve(store, evidence.ref, replace(evidence.scope, case="other-case"), evidence.revision)
    wrong_actor = resolve(store, evidence.ref, replace(evidence.scope, actor="other-fixture-owner"),
                          evidence.revision)
    wrong_revision = resolve(store, evidence.ref, evidence.scope, "stale-revision")

    original_messages = assemble(tablet, tablet.blocks)
    last_tool = next(i for i in reversed(range(len(original_messages)))
                     if original_messages[i]["role"] == "tool")
    chopped = original_messages[last_tool:]
    return {
        "schema_version": 1, "unit": "UTF-8 bytes of serialized messages envelope",
        "inference": False, "slices": ["ordinary", "stress"], "strategies": list(STRATEGIES),
        "statement": "Ready means required fields and exact current evidence are in a valid in-budget payload.",
        "source_sha256": {name: hashlib.sha256((HELP / f"{name}.md").read_bytes()).hexdigest()
                          for name in SOURCES},
        "suite": summarize(rows), "rows": rows,
        "scope_probe": {"authorized_current_found": approved is not None,
                        "foreign_case_blocked": wrong_case is None,
                        "foreign_actor_blocked": wrong_actor is None,
                        "wrong_revision_blocked": wrong_revision is None},
        "naive_cut_probe": {"first_retained_role": chopped[0]["role"],
                            "orphaned_tool_id": chopped[0]["tool_call_id"],
                            "remaining_roles": [m["role"] for m in chopped]},
    }


def main() -> None:
    data = report()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(data["suite"], indent=2))


if __name__ == "__main__":
    main()
