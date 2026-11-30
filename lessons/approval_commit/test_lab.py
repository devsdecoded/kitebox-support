from dataclasses import replace

import pytest

from lessons.approval_commit.lab import (
    APPROVER,
    EXPIRY,
    OPERATION,
    PROPOSAL,
    Prohibited,
    initialize,
    resume,
    run_lab,
    seed,
    snapshot,
)


@pytest.mark.parametrize(
    ("decision", "actor", "proposal", "now", "reason"),
    [
        (None, APPROVER, PROPOSAL, EXPIRY - 1, "missing_approval"),
        ("denied", APPROVER, PROPOSAL, EXPIRY - 1, "denied"),
        ("approved", "operator-other", PROPOSAL, EXPIRY - 1, "actor_mismatch"),
        ("approved", APPROVER, replace(PROPOSAL, order="other"), EXPIRY - 1, "payload_mismatch"),
        ("approved", APPROVER, replace(PROPOSAL, line="other"), EXPIRY - 1, "payload_mismatch"),
        ("approved", APPROVER, replace(PROPOSAL, amount_cents=1999), EXPIRY - 1, "payload_mismatch"),
        ("approved", APPROVER, replace(PROPOSAL, policy_revision="other"), EXPIRY - 1, "payload_mismatch"),
        ("approved", APPROVER, PROPOSAL, EXPIRY, "expired"),
    ],
)
def test_invalid_approval_leaves_effect_and_receipt_unchanged(
    tmp_path, decision, actor, proposal, now, reason
):
    path = tmp_path / "store.sqlite"
    initialize(path)
    if decision is not None:
        seed(path, decision=decision)

    with pytest.raises(Prohibited, match=reason):
        resume(path, OPERATION, actor, proposal, clock=lambda: now)

    assert snapshot(path) == {"consumed": [], "pending_requests": [], "receipts": []}


def test_retry_recovers_receipt_after_expiry_only_for_original_actor_and_payload(tmp_path):
    path = tmp_path / "store.sqlite"
    initialize(path)
    seed(path)
    written = resume(path, OPERATION, APPROVER, PROPOSAL, clock=lambda: EXPIRY - 1)

    def after_expiry():
        return EXPIRY + 1

    assert resume(path, OPERATION, APPROVER, PROPOSAL, clock=after_expiry) == written
    with pytest.raises(Prohibited, match="actor_mismatch"):
        resume(path, OPERATION, "operator-other", PROPOSAL, clock=after_expiry)
    with pytest.raises(Prohibited, match="payload_mismatch"):
        resume(path, OPERATION, APPROVER, replace(PROPOSAL, amount_cents=1), clock=after_expiry)
    assert written["status"] == "pending"
    assert len(snapshot(path)["pending_requests"]) == 1


def test_real_worker_exits_and_competing_processes(tmp_path):
    result = run_lab(tmp_path)
    assert result["before_commit"]["worker_exit"] == 71
    assert result["before_commit"]["after_exit"] == {
        "consumed": [],
        "pending_requests": [],
        "receipts": [],
    }
    assert result["before_commit"]["recovered_receipt"]["status"] == "pending"
    assert result["after_commit"]["worker_exit"] == 72
    assert result["after_commit"]["after_exit"] == result["after_commit"]["after_retry"]
    assert result["after_commit"]["recovered_receipt"] == result["after_commit"]["after_exit"]["receipts"][0]
    assert result["race"]["observed"] == "SQLITE_BUSY"
    assert result["race"]["exitcodes"] == [0, 0]
    assert result["race"]["worker_receipts"][0] == result["race"]["worker_receipts"][1]
    assert len(result["race"]["state"]["pending_requests"]) == 1
    assert result["race"]["state"]["consumed"] == [OPERATION]
    assert len(result["distinct"]["pending_requests"]) == 2
    assert len(result["distinct"]["receipts"]) == 2
