"""Demo 4: a refund call retried after a timeout. Without a stable key: two requests. With one: exactly one.

The store column idempotency_key is NOT NULL UNIQUE, so "no idempotency key" means what a naive caller
really does: a fresh key (uuid4) for every attempt. The timeout is simulated by a client whose write
succeeds but whose answer is lost, which is the case that makes retrying dangerous.

Run: python -m lessons.l13_human_approval.d4_idempotent_retry
"""

from __future__ import annotations

import uuid

from kitebox.store.models import LineRef, Reason
from kitebox.store.repository import IdempotencyConflict, StoreRepository

from lessons.l13_human_approval.common import (AMOUNT, ORDER_ID, SKU, fresh_store, open_store,
                                               file_refund_request, show_rows)


class LossyClient:
    """Writes the refund request, then 'times out' on the first call: the caller never sees the answer."""

    def __init__(self, repo: StoreRepository) -> None:
        self._repo, self._calls = repo, 0

    def refund(self, key: str):
        self._calls += 1
        request = file_refund_request(self._repo, key)
        if self._calls == 1:
            raise TimeoutError("response lost after the write was committed")
        return request


def call_with_retry(client: LossyClient, make_key) -> None:
    for attempt in (1, 2):
        try:
            request = client.refund(make_key(attempt))
            print(f"  attempt {attempt}: ok -> {request.id}")
            return
        except TimeoutError as err:
            print(f"  attempt {attempt}: TimeoutError ({err}); retrying")


def main() -> None:
    print("A) naive retry: a new key per attempt")
    db = fresh_store("d4_naive")
    call_with_retry(LossyClient(open_store(db)), lambda _attempt: f"req-{uuid.uuid4()}")
    naive = show_rows("naive", db)

    print("B) retry with ONE key made before the first attempt")
    db = fresh_store("d4_keyed")
    key = f"refund:{ORDER_ID}:{SKU}:thread-42"
    call_with_retry(LossyClient(open_store(db)), lambda _attempt: key)
    keyed = show_rows("keyed", db)

    print("C) the same key reused for a different amount is refused, not silently merged")
    repo = open_store(db)
    try:
        repo.create_refund_request(ORDER_ID, [LineRef(sku=SKU, qty=1)], "10.00", Reason.DEFECTIVE, "agent", key)
    except IdempotencyConflict as err:
        print(f"  IdempotencyConflict: {err}")
    print(f"RESULT naive={naive} requests (expected 2), keyed={keyed} (expected 1)")
    assert (naive, keyed) == (2, 1)


if __name__ == "__main__":
    main()
