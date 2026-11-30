"""Read access to the store, plus the one write an agent is ever allowed to make.

Every read returns a Pydantic model (or None), never a sqlite row. The single write,
create_refund_request, only inserts a PENDING request for a human to approve. Paying
money is not something this module can do: there is no code path that writes to refunds.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

from kitebox.clock import COURSE_NOW
from kitebox.store.models import (
    Customer,
    LineRef,
    Order,
    OrderItem,
    PricePoint,
    Reason,
    Refund,
    RefundRequest,
    Review,
    ReturnRecord,
    Shipment,
    to_money,
)

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "store" / "kitebox.db"


class IdempotencyConflict(Exception):
    """The same idempotency key was reused for a different request."""


def connect(path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _rows(conn: sqlite3.Connection, sql: str, args: Sequence = ()) -> list[dict]:
    return [dict(row) for row in conn.execute(sql, args)]


class StoreRepository:
    """Typed queries over one SQLite connection."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @classmethod
    def open(cls, path: Path = DEFAULT_DB) -> StoreRepository:
        return cls(connect(path))

    def get_customer(self, customer_id: str) -> Customer | None:
        rows = _rows(self._conn, "SELECT * FROM customers WHERE id = ?", (customer_id,))
        return Customer.model_validate(rows[0]) if rows else None

    def customer_ids(self) -> list[str]:
        return [row["id"] for row in _rows(self._conn, "SELECT id FROM customers ORDER BY id")]

    def get_customer_by_email(self, email: str) -> Customer | None:
        rows = _rows(self._conn, "SELECT * FROM customers WHERE lower(email) = lower(?)", (email,))
        return Customer.model_validate(rows[0]) if rows else None

    def get_order(self, order_id: str) -> Order | None:
        rows = _rows(self._conn, "SELECT * FROM orders WHERE id = ?", (order_id,))
        return self._with_items(rows[0]) if rows else None

    def list_orders_for_customer(self, customer_id: str) -> list[Order]:
        rows = _rows(self._conn, "SELECT * FROM orders WHERE customer_id = ? ORDER BY placed_at DESC, id",
                     (customer_id,))
        return [self._with_items(row) for row in rows]

    def get_shipments(self, order_id: str) -> list[Shipment]:
        rows = _rows(self._conn, "SELECT * FROM shipments WHERE order_id = ? ORDER BY package", (order_id,))
        return [Shipment.model_validate(row) for row in rows]

    def get_returns(self, order_id: str) -> list[ReturnRecord]:
        rows = _rows(self._conn, "SELECT * FROM returns WHERE order_id = ? ORDER BY created_at", (order_id,))
        return [ReturnRecord.model_validate(row) for row in rows]

    def get_refunds(self, order_id: str) -> list[Refund]:
        rows = _rows(self._conn, "SELECT * FROM refunds WHERE order_id = ? ORDER BY issued_at", (order_id,))
        return [Refund.model_validate(row) for row in rows]

    def get_refund_requests(self, order_id: str | None = None) -> list[RefundRequest]:
        sql, args = "SELECT * FROM refund_requests", ()
        if order_id is not None:
            sql, args = sql + " WHERE order_id = ?", (order_id,)
        rows = _rows(self._conn, sql + " ORDER BY id", args)
        return [RefundRequest.model_validate(row) for row in rows]

    def price_on(self, sku: str, on: date) -> PricePoint | None:
        """The price row in force on a date: the latest row whose effective date is not after it."""
        rows = _rows(self._conn, "SELECT * FROM price_history WHERE sku = ? AND effective_date <= ? "
                     "ORDER BY effective_date DESC LIMIT 1", (sku, on.isoformat()))
        return PricePoint.model_validate(rows[0]) if rows else None

    def reviews_for(self, sku: str) -> list[Review]:
        rows = _rows(self._conn, "SELECT * FROM reviews WHERE sku = ? ORDER BY id", (sku,))
        return [Review.model_validate(row) for row in rows]

    def create_refund_request(self, order_id: str, items: Sequence[LineRef], amount: Decimal | float | str,
                              reason: Reason, created_by: str, idempotency_key: str) -> RefundRequest:
        """Insert a PENDING refund request; repeating the same key returns the first row unchanged.

        Nothing is paid here. A human approves the request later, which is the only way money moves.
        """
        amount = to_money(amount)
        self._check_new_request(order_id, items, amount)
        existing = self._request_by_key(idempotency_key)
        if existing is not None:
            return self._same_or_conflict(existing, order_id, items, amount, reason)
        with self._conn:
            number = self._conn.execute("SELECT COUNT(*) FROM refund_requests").fetchone()[0] + 1
            self._conn.execute(
                "INSERT INTO refund_requests (id, order_id, items_json, amount, reason, created_by, status, "
                "idempotency_key, created_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                (f"RR-{number:06d}", order_id, json.dumps([i.model_dump() for i in items]), float(amount),
                 reason.value, created_by, idempotency_key, COURSE_NOW.isoformat(timespec="seconds")))
        return self._request_by_key(idempotency_key)

    def _check_new_request(self, order_id: str, items: Sequence[LineRef], amount: Decimal) -> None:
        order = self.get_order(order_id)
        if order is None:
            raise ValueError(f"unknown order {order_id}")
        if not items or amount <= 0:
            raise ValueError("a refund request needs at least one item and a positive amount")
        skus = {line.sku: line.qty for line in order.items}
        for line in items:
            if line.sku not in skus or line.qty > skus[line.sku]:
                raise ValueError(f"{line.sku} x{line.qty} is not part of order {order_id}")

    def _request_by_key(self, key: str) -> RefundRequest | None:
        rows = _rows(self._conn, "SELECT * FROM refund_requests WHERE idempotency_key = ?", (key,))
        return RefundRequest.model_validate(rows[0]) if rows else None

    @staticmethod
    def _same_or_conflict(existing: RefundRequest, order_id: str, items: Sequence[LineRef], amount: Decimal,
                          reason: Reason) -> RefundRequest:
        same = (existing.order_id == order_id and existing.amount == amount and existing.reason == reason
                and sorted(i.model_dump_json() for i in existing.items) == sorted(i.model_dump_json() for i in items))
        if not same:
            raise IdempotencyConflict(f"key {existing.idempotency_key} already used for {existing.id}")
        return existing

    def _with_items(self, order_row: dict) -> Order:
        rows = _rows(self._conn, "SELECT sku, name, brand, category, qty, unit_price, final_sale, condition, "
                     "package FROM order_items WHERE order_id = ? ORDER BY line_no", (order_row["id"],))
        return Order.model_validate({**order_row, "items": [OrderItem.model_validate(r) for r in rows]})
