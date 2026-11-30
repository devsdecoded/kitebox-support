"""Build data/store/kitebox.db from the catalog, the scenarios and the seeded background."""

from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from kitebox.store.catalog import load_catalog
from kitebox.store.models import Customer, PricePoint
from kitebox.store.repository import DEFAULT_DB
from kitebox.store.schema import TABLES, create_schema
from kitebox.store.seeding.assemble import OrderAssembler, OrderBundle, check_not_future
from kitebox.store.seeding.background import SEED, BackgroundOrders, make_customers
from kitebox.store.seeding.prices import PriceBook, build_price_history
from kitebox.store.seeding.reviews import seed_reviews
from kitebox.store.seeding.specs import Scenarios, load_scenarios

BACKGROUND_CUSTOMERS = 60
BACKGROUND_ORDERS = 200


def _insert(conn: sqlite3.Connection, table: str, rows: Iterable[dict]) -> None:
    rows = list(rows)
    if not rows:
        return
    columns = ", ".join(rows[0])
    marks = ", ".join("?" for _ in rows[0])
    conn.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})", [tuple(r.values()) for r in rows])


def _flat(model: BaseModel, exclude: tuple[str, ...] = (), **extra: object) -> dict:
    """A model as a row: enums to text, dates to ISO, Decimal to numeric text, booleans to 0/1."""
    row = {}
    for key, value in {**model.model_dump(mode="json", exclude=set(exclude)), **extra}.items():
        row[key] = int(value) if isinstance(value, bool) else value
    return row


def _write_customers(conn: sqlite3.Connection, customers: list[Customer]) -> None:
    _insert(conn, "customers", (_flat(c) for c in customers))


def _write_bundle(conn: sqlite3.Connection, bundle: OrderBundle) -> None:
    order = bundle.order
    _insert(conn, "orders", [_flat(order, exclude=("items",))])
    _insert(conn, "order_items", (_flat(i, order_id=order.id, line_no=n) for n, i in enumerate(order.items, 1)))
    _insert(conn, "shipments", (_flat(s) for s in bundle.shipments))
    _insert(conn, "returns", (_flat(r, exclude=("items",), items_json=json.dumps([i.model_dump() for i in r.items]))
                              for r in bundle.returns))
    _insert(conn, "refunds", (_flat(r) for r in bundle.refunds))


def _write_prices(conn: sqlite3.Connection, points: list[PricePoint]) -> None:
    _insert(conn, "price_history", (_flat(p) for p in points))


def _bundles(scenarios: Scenarios, assembler: OrderAssembler, rng: random.Random,
             customers: list[Customer]) -> list[OrderBundle]:
    by_id = {c.id: c for c in scenarios.customers}
    bundles = [assembler.build(spec, by_id[spec.customer]) for spec in scenarios.orders]
    background = BackgroundOrders(rng, assembler, assembler.catalog, customers)
    return bundles + background.generate(BACKGROUND_ORDERS)


def build_database(path: Path = DEFAULT_DB) -> dict[str, int]:
    """Create ``path`` from scratch and return the row count of every table."""
    rng = random.Random(SEED)
    catalog = load_catalog()
    points = build_price_history(catalog)
    assembler = OrderAssembler(catalog, PriceBook(points))
    scenarios = load_scenarios()
    crowd = make_customers(rng, BACKGROUND_CUSTOMERS)
    bundles = _bundles(scenarios, assembler, rng, crowd)
    for bundle in bundles:
        check_not_future(bundle)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    create_schema(conn)
    _write_customers(conn, scenarios.customers + crowd)
    for bundle in bundles:
        _write_bundle(conn, bundle)
    _write_prices(conn, points)
    reviews = [(r.sku, r.author, r.rating, r.text) for _, r in seed_reviews(rng, catalog)]
    reviews += [(r.sku, r.author, r.rating, r.text) for r in scenarios.reviews]
    conn.executemany("INSERT INTO reviews (sku, author, rating, text) VALUES (?, ?, ?, ?)", reviews)
    conn.commit()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    conn.close()
    return counts
