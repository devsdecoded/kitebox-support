"""Shared plumbing for the lesson 13 demos: scratch paths, a fresh store copy, the refund call, process helpers."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from kitebox.store.models import LineRef, Reason, RefundRequest
from kitebox.store.repository import DEFAULT_DB, StoreRepository

SCRATCH = Path(tempfile.gettempdir()) / "kitebox-scratch" / "l13"
ORDER_ID, SKU, AMOUNT = "KB-300101", "KSX1", "149.00"
REPO_ROOT = Path(__file__).resolve().parents[2]


def fresh_store(name: str) -> Path:
    """Copy the course store into the scratch folder under `name`, replacing any earlier copy."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    target = SCRATCH / f"{name}.db"
    for leftover in SCRATCH.glob(f"{name}.db*"):
        leftover.unlink()
    shutil.copyfile(DEFAULT_DB, target)
    return target


def open_store(db: Path) -> StoreRepository:
    assert SCRATCH in db.parents, f"refusing to open a store outside the scratch folder: {db}"
    return StoreRepository.open(db)


def file_refund_request(repo: StoreRepository, key: str) -> RefundRequest:
    """The one refund write the course allows: a PENDING request, idempotent on `key`."""
    return repo.create_refund_request(ORDER_ID, [LineRef(sku=SKU, qty=1)], AMOUNT, Reason.DEFECTIVE,
                                      created_by="agent", idempotency_key=key)


def request_rows(db: Path) -> list[tuple[str, str, float]]:
    repo = open_store(db)
    return [(r.id, r.idempotency_key, float(r.amount)) for r in repo.get_refund_requests(ORDER_ID)]


def show_rows(label: str, db: Path) -> int:
    rows = request_rows(db)
    print(f"  [{label}] refund_requests for {ORDER_ID}: {len(rows)}")
    for row in rows:
        print(f"      {row}")
    return len(rows)


def run_phase(module: str, *args: str) -> None:
    """Run one phase of a demo in its own Python process, so a 'restart' is a real one."""
    print(f"--- new process: python -m {module} {' '.join(args)}", flush=True)
    done = subprocess.run([sys.executable, "-m", module, *args], cwd=REPO_ROOT, check=False)
    if done.returncode != 0:
        print(f"--- process exited with code {done.returncode}")
