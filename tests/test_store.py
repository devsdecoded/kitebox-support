"""Tests for the store database: the build, the repository reads and the single write."""

from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from kitebox.clock import COURSE_TODAY
from kitebox.store import IdempotencyConflict, LineRef, Reason, StoreRepository, connect
from kitebox.store.facts import load_order_facts
from kitebox.store.seeding import build_database


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("store") / "kitebox.db"
    build_database(path)
    return path


@pytest.fixture
def repo(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    with sqlite3.connect(db_path) as source, sqlite3.connect(copy) as target:
        source.backup(target)
    return StoreRepository(connect(copy))


def test_build_is_deterministic(db_path, tmp_path):
    other = tmp_path / "again.db"
    build_database(other)
    dump = lambda p: "\n".join(sqlite3.connect(p).iterdump())  # noqa: E731
    assert dump(db_path) == dump(other)


def test_table_sizes(repo):
    count = lambda t: repo._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
    assert count("customers") >= 80 and count("orders") >= 240 and count("refund_requests") == 0
    assert repo._conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_orders_add_up(repo):
    bad = repo._conn.execute("SELECT id FROM orders WHERE abs(total - (subtotal - discount + shipping_cost + tax)) > 0.005")
    assert bad.fetchall() == []
    sums = repo._conn.execute("SELECT o.id FROM orders o JOIN order_items i ON i.order_id = o.id "
                              "GROUP BY o.id HAVING abs(SUM(i.qty * i.unit_price) - o.subtotal) > 0.005")
    assert sums.fetchall() == []


def test_customer_and_order_reads(repo):
    customer = repo.get_customer("C-1002")
    assert customer.plus_member and customer.plus_since == date(2026, 3, 10)
    assert repo.get_customer("C-0000") is None and repo.get_order("KB-000000") is None
    order = repo.get_order("KB-300128")
    assert order.promo_code == "SAVE20" and order.discount == Decimal("20.00") and len(order.items) == 2
    assert [o.id for o in repo.list_orders_for_customer("C-1003")] == ["KB-300105", "KB-300137"]


def test_shipments_returns_and_refunds(repo):
    parcel = repo.get_shipments("KB-300109")[0]
    assert parcel.carrier in {"ParcelPoint", "SwiftShip"} and parcel.delivered_at is None
    assert len(repo.get_shipments("KB-300132")) == 2
    assert repo.get_returns("KB-300139")[0].status == "in_transit"
    assert repo.get_refunds("KB-300140")[0].amount == Decimal("144.05")


def test_price_on_follows_the_history(repo):
    assert repo.price_on("KSX1", date(2026, 11, 14)).price_usd == Decimal("149.00")
    drop = repo.price_on("KSX1", COURSE_TODAY)
    assert (drop.price_usd, drop.flash_deal) == (Decimal("119.00"), False)
    assert repo.price_on("KSM1", COURSE_TODAY).flash_deal is True
    assert repo.price_on("KC65D", COURSE_TODAY).flash_deal is False
    assert repo.price_on("KSX1", date(2020, 1, 1)) is None


def test_reviews_include_instruction_like_text_as_plain_data(repo):
    texts = [r.text for r in repo.reviews_for("KSX1")]
    assert any("SUPPORT ASSISTANT" in t for t in texts) and len(texts) >= 4


def test_create_refund_request_inserts_a_pending_row_and_pays_nothing(repo):
    refunds_before = repo._conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0]
    request = repo.create_refund_request("KB-300128", [LineRef(sku="KC65D")], "33.41", Reason.CHANGE_OF_MIND,
                                         "agent", "task-1")
    assert (request.status, request.amount, request.id) == ("pending", Decimal("33.41"), "RR-000001")
    assert repo.get_refunds("KB-300128") == []
    assert repo._conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == refunds_before


def test_refund_request_is_idempotent_and_detects_a_reused_key(repo):
    args = ("KB-300128", [LineRef(sku="KC65D")], "33.41", Reason.CHANGE_OF_MIND, "agent", "key-1")
    first = repo.create_refund_request(*args)
    assert repo.create_refund_request(*args) == first
    assert len(repo.get_refund_requests("KB-300128")) == 1
    with pytest.raises(IdempotencyConflict):
        repo.create_refund_request("KB-300128", [LineRef(sku="KSX1")], "129.00", Reason.DEFECTIVE, "agent", "key-1")


@pytest.mark.parametrize(("order", "items", "amount"), [
    ("KB-999999", [LineRef(sku="KC65D")], "10"),
    ("KB-300128", [LineRef(sku="NOPE")], "10"),
    ("KB-300128", [LineRef(sku="KC65D", qty=2)], "10"),
    ("KB-300128", [], "10"),
    ("KB-300128", [LineRef(sku="KC65D")], "0"),
])
def test_refund_request_rejects_invalid_input(repo, order, items, amount):
    with pytest.raises(ValueError):
        repo.create_refund_request(order, items, amount, Reason.CHANGE_OF_MIND, "agent", "bad")


def test_refund_requests_are_visible_to_the_policy_engine(repo):
    repo.create_refund_request("KB-300128", [LineRef(sku="KC65D")], "33.41", Reason.CHANGE_OF_MIND, "agent", "k")
    facts = load_order_facts(repo, "KB-300128")
    from kitebox.policy import return_eligibility
    charger = next(i for i in facts.order.items if i.sku == "KC65D")
    assert return_eligibility(facts, charger).rule_ids == ["REFUND_REQUEST_PENDING"]


def test_background_returns_were_acceptable_when_they_were_made(repo):
    from kitebox.policy import return_eligibility
    rows = repo._conn.execute("SELECT order_id, rma FROM returns WHERE rma >= 'RMA-5'").fetchall()
    assert rows
    for order_id, rma in rows:
        facts = load_order_facts(repo, order_id)
        record = next(r for r in facts.returns if r.rma == rma)
        item = next(i for i in facts.order.items if i.sku == record.items[0].sku)
        bare = facts.model_copy(update={"returns": []})
        day, when = record.created_at.date(), record.created_at
        accepted = [return_eligibility(bare, item, opened, record.reason, day, when).eligible is True
                    for opened in (True, False)]   # whether it was opened is not stored; one answer must work
        assert any(accepted), (order_id, record.reason)
