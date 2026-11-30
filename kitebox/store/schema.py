"""SQLite DDL for the Kitebox store.

Money is stored as REAL with two decimals (the Pydantic models turn it into Decimal on
the way out). Dates are ISO-8601 text, which sorts correctly as text. CHECK constraints
carry the enumerations so that a bad seed row fails at build time, not in a lesson.
"""

from __future__ import annotations

import sqlite3

STATUSES = ("placed", "payment_authorized", "packed", "shipped", "out_for_delivery", "delivered",
            "backordered", "preorder", "cancelled", "return_started", "returned", "refunded",
            "partially_refunded")
REASONS = ("change_of_mind", "defective", "damaged_in_transit", "wrong_item", "price_adjustment",
           "lost_package", "not_received")


def _in(values: tuple[str, ...]) -> str:
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


DDL = f"""
CREATE TABLE customers (
    id TEXT PRIMARY KEY CHECK (id GLOB 'C-[0-9][0-9][0-9][0-9]'),
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE CHECK (email LIKE '%@example.com'),
    region TEXT NOT NULL CHECK (region IN ('us', 'eu')),
    country TEXT NOT NULL,
    plus_member INTEGER NOT NULL CHECK (plus_member IN (0, 1)),
    plus_since TEXT,
    plus_until TEXT,
    student INTEGER NOT NULL CHECK (student IN (0, 1))
);

CREATE TABLE orders (
    id TEXT PRIMARY KEY CHECK (id GLOB 'KB-[0-9][0-9][0-9][0-9][0-9][0-9]'),
    customer_id TEXT NOT NULL REFERENCES customers(id),
    placed_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN {_in(STATUSES)}),
    shipping_method TEXT NOT NULL CHECK (shipping_method IN ('standard', 'express', 'next_day')),
    ship_country TEXT NOT NULL,
    subtotal REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0,
    promo_code TEXT,
    shipping_cost REAL NOT NULL,
    tax REAL NOT NULL,
    total REAL NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'EUR')),
    payment_method TEXT NOT NULL
        CHECK (payment_method IN ('card', 'paypal', 'apple_pay', 'google_pay', 'gift_card', 'splitpay'))
);
CREATE INDEX idx_orders_customer ON orders(customer_id, placed_at);

CREATE TABLE order_items (
    order_id TEXT NOT NULL REFERENCES orders(id),
    line_no INTEGER NOT NULL,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK (qty > 0),
    unit_price REAL NOT NULL,
    final_sale INTEGER NOT NULL DEFAULT 0,
    condition TEXT NOT NULL DEFAULT 'new' CHECK (condition IN ('new', 'renewed', 'open-box')),
    package INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (order_id, line_no)
);

CREATE TABLE shipments (
    order_id TEXT NOT NULL REFERENCES orders(id),
    package INTEGER NOT NULL,
    carrier TEXT NOT NULL CHECK (carrier IN ('ParcelPoint', 'SwiftShip')),
    tracking TEXT NOT NULL UNIQUE,
    shipped_at TEXT,
    delivered_at TEXT,
    last_scan_at TEXT,
    status TEXT NOT NULL
        CHECK (status IN ('label_created', 'in_transit', 'out_for_delivery', 'delivered')),
    PRIMARY KEY (order_id, package)
);

CREATE TABLE returns (
    rma TEXT PRIMARY KEY CHECK (rma GLOB 'RMA-[0-9][0-9][0-9][0-9][0-9][0-9]'),
    order_id TEXT NOT NULL REFERENCES orders(id),
    items_json TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (reason IN {_in(REASONS)}),
    status TEXT NOT NULL CHECK (status IN ('started', 'in_transit', 'received', 'refunded', 'rejected')),
    created_at TEXT NOT NULL
);

CREATE TABLE refunds (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    rma TEXT REFERENCES returns(rma),
    amount REAL NOT NULL CHECK (amount > 0),
    method TEXT NOT NULL,
    issued_at TEXT NOT NULL
);

CREATE TABLE refund_requests (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    items_json TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    reason TEXT NOT NULL CHECK (reason IN {_in(REASONS)}),
    created_by TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE price_history (
    sku TEXT NOT NULL,
    effective_date TEXT NOT NULL,
    price_usd REAL NOT NULL,
    price_eur REAL NOT NULL,
    flash_deal INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (sku, effective_date)
);

CREATE TABLE reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL,
    author TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    text TEXT NOT NULL
);
CREATE INDEX idx_reviews_sku ON reviews(sku);
"""

TABLES = ("customers", "orders", "order_items", "shipments", "returns", "refunds",
          "refund_requests", "price_history", "reviews")


def create_schema(conn: sqlite3.Connection) -> None:
    """Create every table in an empty database."""
    conn.executescript(DDL)
