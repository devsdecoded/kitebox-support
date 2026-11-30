"""Demo 1: an approval held only in process memory is lost when the process restarts.

Phase "propose": the agent proposes a refund and parks it, waiting for a person.
Phase "approve": hours later, the person clicks Approve. In between, the server restarted
(a separate Python process). Two ways to park the proposal:
  memory   a dict in the running process (the simple version)
  durable  a row in a small SQLite table, plus an idempotency key (the fix)

Run: python -m lessons.l13_human_approval.d1_memory_approval        (runs both modes, 2 processes each)
"""

from __future__ import annotations

import json
import sqlite3
import sys

from lessons.l13_human_approval.common import (AMOUNT, ORDER_ID, SCRATCH, SKU, file_refund_request, fresh_store,
                                               open_store, run_phase, show_rows)

MODULE = "lessons.l13_human_approval.d1_memory_approval"
TICKET = "T-1001"
PENDING_IN_MEMORY: dict[str, dict] = {}  # the simple version: lives and dies with this process


def durable_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(SCRATCH / "d1_approvals.db")
    conn.execute("CREATE TABLE IF NOT EXISTS pending_approvals (ticket TEXT PRIMARY KEY, proposal TEXT NOT NULL, "
                 "status TEXT NOT NULL DEFAULT 'pending')")
    return conn


def propose(mode: str) -> None:
    proposal = {"order_id": ORDER_ID, "sku": SKU, "amount": AMOUNT, "key": f"refund:{TICKET}"}
    if mode == "memory":
        PENDING_IN_MEMORY[TICKET] = proposal
    else:
        with durable_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO pending_approvals (ticket, proposal) VALUES (?, ?)",
                         (TICKET, json.dumps(proposal)))
    print(f"  proposed refund of {AMOUNT} for {ORDER_ID}; waiting for a person ({mode}). Process now 'restarts'.")


def approve(mode: str) -> None:
    db = SCRATCH / f"d1_{mode}.db"
    if mode == "memory":
        proposal = PENDING_IN_MEMORY.get(TICKET)
    else:
        with durable_conn() as conn:
            row = conn.execute("SELECT proposal FROM pending_approvals WHERE ticket = ? AND status = 'pending'",
                               (TICKET,)).fetchone()
            proposal = json.loads(row[0]) if row else None
    if proposal is None:
        print(f"  person clicks Approve on {TICKET}: no such pending proposal (it was only in the old process).")
        print("  -> nothing is filed, and the customer would have to be asked again.")
    else:
        print(f"  person clicks Approve on {TICKET}: proposal found -> filing the refund request")
        file_refund_request(open_store(db), proposal["key"])
        with durable_conn() as conn:
            conn.execute("UPDATE pending_approvals SET status = 'done' WHERE ticket = ?", (TICKET,))
    show_rows(mode, db)


def main() -> None:
    for mode in ("memory", "durable"):
        print(f"=== mode: {mode}")
        fresh_store(f"d1_{mode}")
        if mode == "durable":
            (SCRATCH / "d1_approvals.db").unlink(missing_ok=True)
        run_phase(MODULE, "propose", mode)
        run_phase(MODULE, "approve", mode)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        {"propose": propose, "approve": approve}[sys.argv[1]](sys.argv[2])
    else:
        main()
