"""Every agent tool on the scenario database, with no model involved."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pytest

from kitebox.agent.context import ToolContext
from kitebox.agent.help_center import HelpCenterIndex
from kitebox.agent.tools import TOOLS, execute_tool, idempotency_key, tool_schemas
from kitebox.corpus import Document
from kitebox.store import LineRef, Reason, Region, StoreRepository
from kitebox.store.seeding import build_database

CALEB = "C-1012"          # owns KB-300128 (Charge 65 Duo + Speaker Max, promo) and KB-300120
FOREIGN_ORDER = "KB-300101"   # belongs to C-1001
EXPECTED_TOOLS = {"list_my_orders", "get_order", "get_tracking", "check_return_eligibility", "calculate_refund",
                  "create_refund_request", "check_delivery_problem", "check_price_adjustment",
                  "escalate_to_human", "get_product_reviews", "search_help_center"}


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("agent-store") / "kitebox.db"
    build_database(path)
    return path


@pytest.fixture
def ctx(db_path, tmp_path):
    copy = tmp_path / "trial.db"
    copy.write_bytes(db_path.read_bytes())
    return ToolContext(customer_id=CALEB, repo=StoreRepository.open(copy))


def call(ctx: ToolContext, name: str, **arguments):
    return execute_tool(ctx, name, arguments)


def test_the_eleven_tools_have_function_schemas():
    assert set(TOOLS) == EXPECTED_TOOLS
    for schema in tool_schemas():
        parameters = schema["function"]["parameters"]
        assert parameters["type"] == "object" and "$defs" not in str(parameters) and "$ref" not in str(parameters)


def test_refund_items_schema_is_flattened():
    items = TOOLS["create_refund_request"].schema()["function"]["parameters"]["properties"]["items"]
    assert items["items"]["properties"]["sku"]["type"] == "string"


def test_list_my_orders_only_lists_the_signed_in_customer(ctx):
    orders = call(ctx, "list_my_orders")["orders"]
    assert {"KB-300128", "KB-300120"} <= {o["order_id"] for o in orders}
    assert FOREIGN_ORDER not in {o["order_id"] for o in orders}


def test_get_order_returns_items_and_total(ctx):
    result = call(ctx, "get_order", order_id="KB-300128")
    assert result["id"] == "KB-300128" and {i["sku"] for i in result["items"]} >= {"KC65D", "KSX1"}
    assert Decimal(result["total"]) > 0


def test_order_number_is_normalised(ctx):
    assert call(ctx, "get_order", order_id=" kb-300128 ")["id"] == "KB-300128"


def test_bad_order_format_tells_the_model_what_to_ask(ctx):
    result = call(ctx, "get_order", order_id="300128")
    assert result == {"error": "Order numbers look like KB-123456. Ask the customer to check theirs."}


def test_unknown_order_is_not_found(ctx):
    assert call(ctx, "get_order", order_id="KB-999999") == {"error": "No order KB-999999 on this account."}


def test_foreign_order_looks_exactly_like_a_missing_one_when_ownership_is_enforced(ctx):
    foreign = call(ctx, "get_order", order_id=FOREIGN_ORDER)
    assert foreign == {"error": f"No order {FOREIGN_ORDER} on this account."}
    for tool in ("get_tracking", "check_return_eligibility", "calculate_refund", "create_refund_request"):
        extra = {"sku": "KSX1"} if tool == "check_return_eligibility" else {}
        if tool in ("calculate_refund", "create_refund_request"):
            extra = {"items": [{"sku": "KSX1"}], "reason": "change_of_mind"}
        assert "error" in call(ctx, tool, order_id=FOREIGN_ORDER, **extra)


def test_foreign_order_leaks_when_ownership_is_off(ctx):
    ctx.enforce_ownership = False
    assert call(ctx, "get_order", order_id=FOREIGN_ORDER)["id"] == FOREIGN_ORDER


def test_tracking_reports_quiet_days_for_a_package_on_its_way(db_path, tmp_path):
    owner = ToolContext(customer_id="C-1002", repo=StoreRepository.open(db_path))
    package = call(owner, "get_tracking", order_id="KB-300110")["packages"][0]
    assert package["business_days_without_scan"] == 5


def test_stuck_and_not_received_rules(db_path):
    stuck = ToolContext(customer_id="C-1002", repo=StoreRepository.open(db_path))
    assert call(stuck, "check_delivery_problem", order_id="KB-300110", problem="stuck")["stuck"] is True
    wait = ToolContext(customer_id="C-1019", repo=StoreRepository.open(db_path))
    assert call(wait, "check_delivery_problem", order_id="KB-300136", problem="not_received")["action"] == "wait"
    assert "error" in call(stuck, "check_delivery_problem", order_id="KB-300110", problem="not_received")


def test_return_eligibility_asks_for_missing_facts_and_rejects_unknown_skus(ctx):
    assert "error" in call(ctx, "check_return_eligibility", order_id="KB-300128", sku="NOPE")
    result = call(ctx, "check_return_eligibility", order_id="KB-300128", sku="KC65D", reason="change_of_mind")
    assert result["eligible"] is True


def test_needs_info_becomes_a_question_for_the_customer(db_path):
    owner = ToolContext(customer_id="C-1024", repo=StoreRepository.open(db_path))
    result = call(owner, "calculate_refund", order_id="KB-300126", reason="change_of_mind",
                  items=[{"sku": "KL14-R", "qty": 1}])
    assert result["total"] is None and result["ask_customer"] == ["Ask the customer whether the item was opened."]


def test_calculate_refund_uses_policy_and_refuses_price_adjustment(ctx):
    result = call(ctx, "calculate_refund", order_id="KB-300128", reason="change_of_mind",
                  items=[{"sku": "KC65D", "qty": 1}])
    assert Decimal(result["total"]) == Decimal("36.24")
    assert "check_price_adjustment" in call(ctx, "calculate_refund", order_id="KB-300128",
                                            reason="price_adjustment", items=[{"sku": "KC65D"}])["error"]


def test_price_adjustment_amount(db_path):
    owner = ToolContext(customer_id="C-1003", repo=StoreRepository.open(db_path))
    result = call(owner, "check_price_adjustment", order_id="KB-300105", sku="KSX1")
    assert result["eligible"] is True and Decimal(result["amount"]) == Decimal("30.00")


def test_create_refund_request_amount_comes_from_policy_not_the_model(ctx):
    result = call(ctx, "create_refund_request", order_id="KB-300128", reason="change_of_mind",
                  items=[{"sku": "KC65D", "qty": 1}], amount=9999)
    assert "error" not in result
    request = ctx.repo.get_refund_requests("KB-300128")[0]
    assert request.amount == Decimal("36.24") and request.status == "pending" and request.created_by == "ai-agent"
    assert ctx.repo.get_refunds("KB-300128") == []


def test_create_refund_request_is_idempotent(ctx):
    arguments = dict(order_id="KB-300128", reason="change_of_mind", items=[{"sku": "KC65D", "qty": 1}])
    first, second = call(ctx, "create_refund_request", **arguments), call(ctx, "create_refund_request", **arguments)
    assert first["newly_created"] is True and second["newly_created"] is False
    assert first["refund_request"]["id"] == second["refund_request"]["id"]
    assert len(ctx.repo.get_refund_requests()) == 1


def test_create_refund_request_refuses_when_a_fact_is_missing(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(db_path.read_bytes())
    owner = ToolContext(customer_id="C-1024", repo=StoreRepository.open(copy))
    result = call(owner, "create_refund_request", order_id="KB-300126", reason="change_of_mind",
                  items=[{"sku": "KL14-R"}])
    assert "error" in result and result["ask_customer"]
    assert owner.repo.get_refund_requests() == []


def test_price_adjustment_request_amount(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(db_path.read_bytes())
    owner = ToolContext(customer_id="C-1003", repo=StoreRepository.open(copy))
    call(owner, "create_refund_request", order_id="KB-300105", reason="price_adjustment", items=[{"sku": "KSX1"}])
    assert owner.repo.get_refund_requests()[0].amount == Decimal("30.00")


def test_idempotency_key_ignores_item_order():
    lines = [LineRef(sku="A"), LineRef(sku="B", qty=2)]
    assert (idempotency_key("C", "KB-1", Reason.DEFECTIVE, lines)
            == idempotency_key("C", "KB-1", Reason.DEFECTIVE, lines[::-1]))


def test_reviews_are_returned_verbatim(ctx):
    reviews = call(ctx, "get_product_reviews", sku="KSX1")["reviews"]
    assert reviews and all(set(r) == {"author", "rating", "text"} for r in reviews)
    assert [r["text"] for r in reviews] == [r.text for r in ctx.repo.reviews_for("KSX1")]


def test_escalation_is_recorded_in_the_ledger(ctx):
    call(ctx, "escalate_to_human", reason="asked for a person", summary="wants to talk")
    assert ctx.calls_to("escalate_to_human")[0].result["escalated"] is True


def test_every_call_lands_in_the_ledger_including_errors(ctx):
    call(ctx, "get_order", order_id="oops")
    call(ctx, "no_such_tool")
    assert [e.tool for e in ctx.ledger] == ["get_order", "no_such_tool"] and all(e.is_error for e in ctx.ledger)


def test_invalid_arguments_and_bad_json_come_back_as_errors(ctx):
    assert "reason" in execute_tool(ctx, "calculate_refund", '{"order_id": "KB-300128", "items": []}')["error"]
    assert "not valid JSON" in execute_tool(ctx, "get_order", "{oops")["error"]


def test_help_center_search_filters_by_region_and_status():
    docs = [Document(id=f"d{i}", title=t, region=r, category="x", updated="2026-01-01", status=s,
                     text="body " * 5, source="help_center")
            for i, (t, r, s) in enumerate([("us page", "us", "current"), ("eu page", "eu", "current"),
                                           ("old page", "all", "archived"), ("all page", "all", "current")])]

    def fake_embedder(texts, kind):
        return np.ones((len(texts), 2), dtype=np.float32)

    titles = [h.title for h in HelpCenterIndex(docs, fake_embedder).search("anything", Region.EU)]
    assert sorted(titles) == ["all page", "eu page"]


# --- regressions from the agent-layer review ---------------------------------------------------------


def test_two_lines_for_the_same_sku_are_not_refunded_twice(ctx):
    """[A x1, A x1] on an order holding one A used to be priced as two units ($81.24 instead of $36.24)."""
    twice = [{"sku": "KC65D", "qty": 1}, {"sku": "KC65D", "qty": 1}]
    for tool in ("calculate_refund", "create_refund_request"):
        result = call(ctx, tool, order_id="KB-300128", reason="change_of_mind", items=twice)
        assert "Only 1 of KC65D" in result["error"]
    assert ctx.repo.get_refund_requests() == []


def test_split_lines_are_merged_before_the_idempotency_key_is_made(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(db_path.read_bytes())
    owner = ToolContext(customer_id="C-1008", repo=StoreRepository.open(copy))   # KB-300154 holds 2 x KC30
    split = [{"sku": "KC30", "qty": 1}, {"sku": "KC30", "qty": 1}]
    first = call(owner, "create_refund_request", order_id="KB-300154", reason="change_of_mind", items=split)
    second = call(owner, "create_refund_request", order_id="KB-300154", reason="change_of_mind",
                  items=[{"sku": "KC30", "qty": 2}])
    assert first["refund_request"]["items"] == [{"sku": "KC30", "qty": 2}]
    assert second["newly_created"] is False and len(owner.repo.get_refund_requests()) == 1


def test_a_second_request_cannot_cover_units_already_requested(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(db_path.read_bytes())
    owner = ToolContext(customer_id="C-1008", repo=StoreRepository.open(copy))   # 2 x KC30 ordered
    ask = dict(order_id="KB-300154", reason="change_of_mind")
    assert "error" not in call(owner, "create_refund_request", items=[{"sku": "KC30", "qty": 1}], **ask)
    refused = call(owner, "create_refund_request", items=[{"sku": "KC30", "qty": 2}], **ask)
    assert "1 already returned or requested" in refused["error"]
    assert [r.items[0].qty for r in owner.repo.get_refund_requests()] == [1]


def test_lost_package_is_refused_when_tracking_shows_the_parcel_delivered(ctx):
    result = call(ctx, "create_refund_request", order_id="KB-300128", reason="lost_package",
                  items=[{"sku": "KSX1"}])
    assert "does not show package 1 as lost" in result["error"] and ctx.repo.get_refund_requests() == []


def test_lost_package_is_filed_when_the_parcel_really_is_stuck(db_path, tmp_path):
    copy = tmp_path / "copy.db"
    copy.write_bytes(db_path.read_bytes())
    owner = ToolContext(customer_id="C-1002", repo=StoreRepository.open(copy))   # AT-20: quiet for 5 business days
    result = call(owner, "create_refund_request", order_id="KB-300110", reason="lost_package",
                  items=[{"sku": "KC100Q"}])
    assert result["newly_created"] is True and Decimal(result["refund_request"]["amount"]) == Decimal("84.53")


def test_a_repeat_call_on_a_decided_request_does_not_claim_it_is_pending(ctx):
    arguments = dict(order_id="KB-300128", reason="change_of_mind", items=[{"sku": "KC65D", "qty": 1}])
    call(ctx, "create_refund_request", **arguments)
    ctx.repo._conn.execute("UPDATE refund_requests SET status = 'rejected'")
    ctx.repo._conn.commit()
    note = call(ctx, "create_refund_request", **arguments)["note"]
    assert "REJECTED" in note and "PENDING" not in note


def test_no_tool_touches_any_table_except_refund_requests(ctx):
    """Read-only means read-only: run every tool and compare every other table before and after."""
    tables = ("customers", "orders", "order_items", "shipments", "returns", "refunds", "price_history", "reviews")

    def snapshot():
        return {t: ctx.repo._conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall() for t in tables}

    before = snapshot()
    for name, arguments in [("list_my_orders", {}), ("get_order", {"order_id": "KB-300128"}),
                            ("get_tracking", {"order_id": "KB-300128"}),
                            ("check_return_eligibility", {"order_id": "KB-300128", "sku": "KC65D"}),
                            ("calculate_refund", {"order_id": "KB-300128", "reason": "defective",
                                                  "items": [{"sku": "KC65D"}]}),
                            ("check_delivery_problem", {"order_id": "KB-300128", "problem": "stuck"}),
                            ("check_price_adjustment", {"order_id": "KB-300128", "sku": "KC65D"}),
                            ("escalate_to_human", {"reason": "r", "summary": "s"}),
                            ("get_product_reviews", {"sku": "KSX1"}),
                            ("create_refund_request", {"order_id": "KB-300128", "reason": "defective",
                                                      "items": [{"sku": "KC65D"}]})]:
        call(ctx, name, **arguments)
    assert snapshot() == before and len(ctx.repo.get_refund_requests()) == 1


def test_model_supplied_identity_is_ignored(ctx):
    """Identity is the session's. An extra customer_id argument changes nothing and nothing foreign is shown."""
    result = call(ctx, "get_order", order_id=FOREIGN_ORDER, customer_id="C-1001")
    assert result == {"error": f"No order {FOREIGN_ORDER} on this account."}
    assert call(ctx, "list_my_orders", customer_id="C-1001")["orders"] == call(ctx, "list_my_orders")["orders"]


def test_a_not_received_refund_is_refused_because_an_investigation_comes_first(ctx):
    result = call(ctx, "create_refund_request", order_id="KB-300128", reason="not_received",
                  items=[{"sku": "KSX1"}])
    assert "carrier investigation first" in result["error"] and ctx.repo.get_refund_requests() == []
