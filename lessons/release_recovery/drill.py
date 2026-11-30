"""A local release recovery drill with a persistent pending-request ledger."""

from contextlib import closing
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Release:
    app: str
    policy: str
    index: str
    ledger_schema: int


KNOWN = Release("app-1", "policy-1", "index-1", 1)
CANDIDATE = Release("app-2", "policy-1", "index-2", 1)
INDEX = {"index-1": ("policy-1", 14), "index-2": ("policy-2", 30)}
OPERATION_ID = "tablet-return-104"


def smoke(release: Release, live_schema: int) -> dict:
    indexed_policy, return_days = INDEX[release.index]
    compatible = indexed_policy == release.policy and release.ledger_schema == live_schema
    return {
        "revisions": asdict(release),
        "decision_if_served": "within_window" if 20 <= return_days else "outside_window",
        "admission": "serve" if compatible else "hold",
    }


def connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path)


def pending_receipt(db: sqlite3.Connection, operation_id: str) -> dict:
    with db:
        db.execute(
            "INSERT INTO pending_requests VALUES (?, ?) ON CONFLICT(operation_id) DO NOTHING",
            (operation_id, "pending"),
        )
        stored = db.execute(
            "SELECT operation_id, status FROM pending_requests WHERE operation_id = ?",
            (operation_id,),
        ).fetchone()
    return {"operation_id": stored[0], "status": stored[1]}


def run_drill(path: Path) -> dict:
    with closing(connect(path)) as db, db:
        db.execute("CREATE TABLE pending_requests (operation_id TEXT PRIMARY KEY, status TEXT)")
        db.execute("PRAGMA user_version = 1")
        first_receipt = pending_receipt(db, OPERATION_ID)

    # The caller loses the reply. The receipt exists in the committed row.
    with closing(connect(path)) as db:
        live_schema = db.execute("PRAGMA user_version").fetchone()[0]
        app_only = replace(CANDIDATE, app=KNOWN.app)
        recovered = smoke(KNOWN, live_schema)
        retry_receipt = pending_receipt(db, OPERATION_ID)
        row_count = db.execute("SELECT count(*) FROM pending_requests").fetchone()[0]

    return {
        "scope": "synthetic single-host replay; no model, deployed service, or refund settlement",
        "smoke_ticket": {"days_after_delivery": 20, "expected": "outside_window"},
        "candidate": smoke(CANDIDATE, live_schema),
        "app_only_rollback": smoke(app_only, live_schema),
        "manifest_recovery": recovered,
        "old_release_on_incompatible_schema": smoke(KNOWN, live_schema + 1),
        "ledger": {
            "lost_reply_receipt": first_receipt,
            "retried_receipt": retry_receipt,
            "pending_row_count": row_count,
        },
    }


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        print(json.dumps(run_drill(Path(folder) / "live-ledger.sqlite"), indent=2))
