from lessons.release_recovery.drill import run_drill


def test_app_only_rollback_preserves_the_incompatible_index(tmp_path):
    report = run_drill(tmp_path / "ledger.sqlite")
    candidate = report["candidate"]
    app_only = report["app_only_rollback"]
    assert candidate["revisions"]["app"] != app_only["revisions"]["app"]
    assert candidate["revisions"]["index"] == app_only["revisions"]["index"]
    assert app_only["admission"] == "hold"
    assert app_only["decision_if_served"] != report["smoke_ticket"]["expected"]


def test_compatible_release_matches_smoke_outcome_and_preserves_committed_row(tmp_path):
    report = run_drill(tmp_path / "ledger.sqlite")
    recovered = report["manifest_recovery"]
    assert recovered["admission"] == "serve"
    assert recovered["decision_if_served"] == report["smoke_ticket"]["expected"]
    assert report["old_release_on_incompatible_schema"]["admission"] == "hold"
    assert report["ledger"]["lost_reply_receipt"] == report["ledger"]["retried_receipt"]
    assert report["ledger"]["retried_receipt"]["status"] == "pending"
    assert report["ledger"]["pending_row_count"] == 1
