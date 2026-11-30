"""Model-free approval and transaction lab for a fictional refund request."""

import json
import multiprocessing
import os
import platform
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Proposal:
    order: str
    line: str
    amount_cents: int
    policy_revision: str


OPERATION = "return-42"
APPROVER = "operator-7"
EXPIRY = 120
PROPOSAL = Proposal("KT-104", "tablet-1", 2000, "returns-2026-10")


class Prohibited(Exception):
    """The approved operation cannot be executed or looked up using this attempt."""


def connect(path: Path, *, timeout: float = 5) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=timeout, autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
    db.execute("PRAGMA foreign_keys = ON")
    db.row_factory = sqlite3.Row
    return db


def initialize(path: Path) -> None:
    with closing(connect(path)) as db:
        db.executescript("""
            CREATE TABLE approvals (
                operation_id TEXT PRIMARY KEY, approver TEXT NOT NULL, payload TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                decision TEXT NOT NULL CHECK(decision IN ('awaiting', 'approved', 'denied')),
                consumed_at INTEGER
            );
            CREATE TABLE pending_requests (
                id INTEGER PRIMARY KEY, operation_id TEXT NOT NULL UNIQUE REFERENCES approvals,
                payload TEXT NOT NULL, status TEXT NOT NULL CHECK(status = 'pending')
            );
            CREATE TABLE receipts (
                operation_id TEXT PRIMARY KEY REFERENCES pending_requests(operation_id),
                payload TEXT NOT NULL
            );
        """)


def seed(path: Path, *, operation: str = OPERATION, decision: str = "approved") -> None:
    with closing(connect(path)) as db, db:
        db.execute(
            "INSERT INTO approvals VALUES (?, ?, ?, ?, ?, NULL)",
            (operation, APPROVER, json.dumps(asdict(PROPOSAL)), EXPIRY, decision),
        )


def resume(
    path: Path,
    operation: str,
    actor: str,
    proposal: Proposal,
    *,
    clock: Callable[[], int],
    before_commit: Callable[[], None] | None = None,
    timeout: float = 5,
) -> dict:
    with closing(connect(path, timeout=timeout)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        approval = db.execute("SELECT * FROM approvals WHERE operation_id = ?", (operation,)).fetchone()
        if approval is None or approval["decision"] == "awaiting":
            raise Prohibited("missing_approval")
        if actor != approval["approver"]:
            raise Prohibited("actor_mismatch")
        if asdict(proposal) != json.loads(approval["payload"]):
            raise Prohibited("payload_mismatch")
        if approval["decision"] == "denied":
            raise Prohibited("denied")

        saved = db.execute("SELECT payload FROM receipts WHERE operation_id = ?", (operation,)).fetchone()
        if saved is not None:
            return json.loads(saved["payload"])

        now = clock()
        if now >= approval["expires_at"]:
            raise Prohibited("expired")
        request = db.execute(
            "INSERT INTO pending_requests (operation_id, payload, status) VALUES (?, ?, 'pending')",
            (operation, approval["payload"]),
        )
        receipt = {"operation_id": operation, "request_id": request.lastrowid, "status": "pending"}
        db.execute("UPDATE approvals SET consumed_at = ? WHERE operation_id = ?", (now, operation))
        db.execute("INSERT INTO receipts VALUES (?, ?)", (operation, json.dumps(receipt)))
        if before_commit is not None:
            before_commit()
        return receipt


def snapshot(path: Path) -> dict:
    with closing(connect(path)) as db, db:
        db.execute("BEGIN")
        consumed = db.execute(
            "SELECT operation_id FROM approvals WHERE consumed_at IS NOT NULL ORDER BY operation_id"
        )
        requests = db.execute("SELECT * FROM pending_requests ORDER BY id")
        receipts = db.execute("SELECT payload FROM receipts ORDER BY operation_id")
        return {
            "consumed": [row["operation_id"] for row in consumed],
            "pending_requests": [dict(row) | {"payload": json.loads(row["payload"])} for row in requests],
            "receipts": [json.loads(row["payload"]) for row in receipts],
        }


def valid_time() -> int:
    return EXPIRY - 1


def fault_worker(path: Path, before_commit: bool) -> None:
    hook = (lambda: os._exit(71)) if before_commit else None
    resume(path, OPERATION, APPROVER, PROPOSAL, clock=valid_time, before_commit=hook)
    os._exit(72)


def first_worker(path, inserted, observed_busy, committed, output) -> None:
    def hold_before_commit() -> None:
        inserted.set()
        if not observed_busy.wait(10):
            raise TimeoutError("The second worker did not observe the competing write.")

    receipt = resume(path, OPERATION, APPROVER, PROPOSAL, clock=valid_time, before_commit=hold_before_commit)
    committed.set()
    output.put(("first", receipt))


def second_worker(path, inserted, observed_busy, committed, output) -> None:
    if not inserted.wait(10):
        raise TimeoutError("The first worker did not reach the commit boundary.")
    try:
        resume(path, OPERATION, APPROVER, PROPOSAL, clock=valid_time, timeout=0)
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
            raise
        output.put(("observed", error.sqlite_errorname))
    else:
        raise AssertionError("The overlapping attempt did not observe the write lock.")
    observed_busy.set()
    if not committed.wait(10):
        raise TimeoutError("The first worker did not commit.")
    output.put(("second", resume(path, OPERATION, APPROVER, PROPOSAL, clock=valid_time)))


def join_workers(*workers) -> list[int]:
    try:
        for worker in workers:
            worker.join(20)
        if any(worker.is_alive() for worker in workers):
            raise TimeoutError("An approval lab worker timed out.")
        return [worker.exitcode for worker in workers]
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
                worker.join(5)
            worker.close()


def run_lab(folder: Path) -> dict:
    context = multiprocessing.get_context("spawn")

    def fresh(name: str, *, decision: str | None = "approved") -> Path:
        path = folder / f"{name}.sqlite"
        initialize(path)
        if decision is not None:
            seed(path, decision=decision)
        return path

    observations = {"runtime": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version}}
    for scenario, before in (("before_commit", True), ("after_commit", False)):
        path = fresh(scenario)
        worker = context.Process(target=fault_worker, args=(path, before))
        worker.start()
        (exitcode,) = join_workers(worker)
        if exitcode != (71 if before else 72):
            raise RuntimeError(f"Unexpected worker exit {exitcode} in {scenario}")
        after_exit = snapshot(path)
        retry_at = valid_time if before else lambda: EXPIRY + 1
        receipt = resume(path, OPERATION, APPROVER, PROPOSAL, clock=retry_at)
        observations[scenario] = {
            "worker_exit": exitcode,
            "after_exit": after_exit,
            "recovered_receipt": receipt,
            "after_retry": snapshot(path),
        }

    path = fresh("race")
    events = [context.Event() for _ in range(3)]
    with closing(context.Queue()) as output:
        first = context.Process(target=first_worker, args=(path, *events, output))
        second = context.Process(target=second_worker, args=(path, *events, output))
        first.start()
        second.start()
        exitcodes = join_workers(first, second)
        if exitcodes != [0, 0]:
            raise RuntimeError(f"Unexpected racing worker exits {exitcodes}")
        replies = dict(output.get(timeout=2) for _ in range(3))
    observations["race"] = {
        "observed": replies["observed"],
        "worker_receipts": [replies["first"], replies["second"]],
        "exitcodes": exitcodes,
        "state": snapshot(path),
    }
    second_operation = "return-43"
    seed(path, operation=second_operation)
    resume(path, second_operation, APPROVER, PROPOSAL, clock=valid_time)
    observations["distinct"] = snapshot(path)

    negative = {}
    for name, decision, actor, proposal, now in (
        ("missing_approval", None, APPROVER, PROPOSAL, valid_time()),
        ("awaiting_decision", "awaiting", APPROVER, PROPOSAL, valid_time()),
        ("denied", "denied", APPROVER, PROPOSAL, valid_time()),
        ("actor_mismatch", "approved", "operator-other", PROPOSAL, valid_time()),
        ("payload_mismatch", "approved", APPROVER, replace(PROPOSAL, amount_cents=1), valid_time()),
        ("expired", "approved", APPROVER, PROPOSAL, EXPIRY),
    ):
        path = fresh(name, decision=decision)
        try:
            resume(path, OPERATION, actor, proposal, clock=lambda: now)
        except Prohibited as error:
            negative[name] = {"result": str(error), "state": snapshot(path)}
        else:
            raise AssertionError(f"Disallowed scenario committed: {name}")
    observations["negative"] = negative
    return observations


if __name__ == "__main__":
    with TemporaryDirectory() as workspace:
        print(json.dumps(run_lab(Path(workspace)), indent=2))
