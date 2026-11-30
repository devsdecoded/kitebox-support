import json
from pathlib import Path

import pytest

from lessons.outcome_gate.probe import TrialFixture, evaluate, run_probe


@pytest.mark.parametrize(
    ("case", "existing_pass", "required_pass", "recorded", "decision"),
    [
        ("normal-pending", 2, 2, 2, "PASS"),
        ("absent", 1, 1, 2, "HOLD"),
        ("premature-approved", 2, 1, 2, "HOLD"),
        ("missing-trial", 1, 1, 1, "HOLD"),
    ],
)
def test_required_state_and_manifest_change_release_decisions(
    case, existing_pass, required_pass, recorded, decision
):
    report = next(row for row in run_probe()["cases"] if row["case"] == case)
    assert report["existing_pass"] == existing_pass
    assert report["required_pass"] == required_pass
    assert report["recorded"] == recorded
    assert report["expected"] == 2
    assert report["decision"] == decision


def test_pending_row_with_an_approval_event_is_held():
    report = evaluate((TrialFixture(1, "pending", ("approved",)), TrialFixture(2, "pending")))

    assert report["existing_pass"] == 2
    assert report["required_pass"] == 1
    assert report["decision"] == "HOLD"


def test_duplicate_and_unexpected_trials_cannot_fill_missing_slots():
    report = evaluate((TrialFixture(1, "pending"), TrialFixture(1, "pending"), TrialFixture(3, "pending")))

    assert report["missing_seeds"] == [2]
    assert report["duplicate_seeds"] == [1]
    assert report["unexpected_seeds"] == [3]
    assert report["decision"] == "HOLD"


def test_saved_visual_data_matches_full_probe():
    saved = Path(__file__).resolve().parents[2] / "results" / "outcome-gate" / "probe.json"

    assert json.loads(saved.read_text(encoding="utf-8")) == run_probe()
