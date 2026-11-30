"""Unit tests for the policy engine. Every rule is tested against the article that states it."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from kitebox.clock import COURSE_NOW, COURSE_TODAY
from kitebox.policy import (
    DeliveryClaim,
    NeedInfo,
    OrderFacts,
    add_business_days,
    business_days_between,
    cancellation_options,
    delivered_not_received,
    line_discounts,
    price_adjustment,
    refund_amount,
    refund_arrival,
    return_eligibility,
    shipping_cost,
    undelivered_order_refund,
    stuck_package,
)
from kitebox.store.models import (
    Customer,
    LineRef,
    Order,
    OrderItem,
    PricePoint,
    Reason,
    Refund,
    RefundRequest,
    Region,
    ReturnRecord,
    Shipment,
)

D = Decimal
CHANGE = Reason.CHANGE_OF_MIND


def item(sku: str, category: str, price: int | str, qty: int = 1, brand: str = "Kite", **extra) -> OrderItem:
    return OrderItem(sku=sku, name=sku, brand=brand, category=category, qty=qty, unit_price=price, **extra)


LAPTOP = ("KL14", "laptops", 899)
EARBUDS = ("KB2P", "earbuds", 129)
SPEAKER = ("KSX1", "speakers", 149)


def make_facts(items: list[OrderItem], *, region: str = "us", plus: bool = False, plus_until: date | None = None,
               delivered: datetime | None = datetime(2026, 11, 5, 12, 0), placed: datetime = datetime(2026, 11, 1, 10, 0),
               promo: str | None = None, discount: int | str = 0, shipping: int | str = 0, payment: str = "card",
               tax: int | str = 0, student: bool = False, status: str = "delivered", returns=(), requests=()) -> OrderFacts:
    eu = region == "eu"
    customer = Customer(id="C-9001", name="Test Customer", email="t@example.com", region=region,
                        country="DE" if eu else "US", plus_member=plus and plus_until is None,
                        plus_since=date(2026, 1, 1) if plus else None, plus_until=plus_until, student=student)
    subtotal = sum((i.line_total for i in items), D(0))
    order = Order(id="KB-999001", customer_id="C-9001", placed_at=placed, status=status, shipping_method="standard",
                  ship_country="DE" if eu else "US", subtotal=subtotal, discount=discount, promo_code=promo,
                  shipping_cost=shipping, tax=tax, total=subtotal - D(str(discount)) + D(str(shipping)),
                  currency="EUR" if eu else "USD", payment_method=payment, items=items)
    shipments = [Shipment(order_id=order.id, package=1, carrier="ParcelPoint", tracking="PP0000000001",
                          delivered_at=delivered, status="delivered" if delivered else "in_transit")]
    return OrderFacts(customer=customer, order=order, shipments=shipments, returns=list(returns),
                      refund_requests=list(requests))


def check(facts: OrderFacts, line: OrderItem | None = None, **kwargs):
    return return_eligibility(facts, line or facts.order.items[0], **kwargs)


# ---------------------------------------------------------------- return windows (returns-us, returns-eu)

def test_standard_window_is_30_days_from_delivery():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 10, 25, 9, 0))
    decision = check(facts, opened=None, reason=CHANGE)
    assert (decision.eligible, decision.deadline, decision.window_days) == (True, date(2026, 11, 24), 30)
    assert decision.rule_ids == ["STANDARD_30_DAYS"]


def test_outside_30_days_is_not_eligible():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 10, 10, 9, 0))
    decision = check(facts, reason=CHANGE)
    assert decision.eligible is False
    assert "WINDOW_EXPIRED" in decision.rule_ids


def test_last_day_of_window_is_inclusive():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 10, 21, 9, 0))   # + 30 = Nov 20
    assert check(facts, reason=CHANGE).eligible is True
    assert check(facts, reason=CHANGE, today=date(2026, 11, 21)).eligible is False


def test_plus_members_get_60_days():  # kitebox-plus
    facts = make_facts([item(*SPEAKER)], plus=True, delivered=datetime(2026, 10, 1, 9, 0))
    decision = check(facts, reason=CHANGE)
    assert (decision.eligible, decision.deadline, decision.window_days) == (True, date(2026, 11, 30), 60)


def test_plus_that_started_after_the_order_does_not_count():
    facts = make_facts([item(*SPEAKER)], plus=True, placed=datetime(2025, 12, 1, 10, 0),
                       delivered=datetime(2026, 10, 1, 9, 0))
    assert check(facts, reason=CHANGE).eligible is False


def test_cancelled_plus_keeps_the_window_for_orders_placed_as_a_member():  # kitebox-plus: Cancelling
    facts = make_facts([item(*SPEAKER)], plus=True, plus_until=date(2026, 11, 5), placed=datetime(2026, 10, 5, 10),
                       delivered=datetime(2026, 10, 12, 9, 0))
    assert check(facts, reason=CHANGE).deadline == date(2026, 12, 11)


# ------------------------------------------------------------------------ holiday window (holiday-returns-2026)

def test_holiday_article_example_returns_until_jan_31():
    facts = make_facts([item(*SPEAKER)], placed=datetime(2026, 11, 10, 9), delivered=datetime(2026, 11, 12, 13))
    decision = check(facts, reason=CHANGE)
    assert decision.deadline == date(2027, 1, 31)
    assert decision.rule_ids == ["STANDARD_30_DAYS", "HOLIDAY_2026"]


@pytest.mark.parametrize(("delivered", "holiday"), [
    (datetime(2026, 10, 31, 23, 0), False), (datetime(2026, 11, 1, 0, 5), True),
    (datetime(2026, 12, 24, 18, 0), True), (datetime(2026, 12, 25, 9, 0), False)])
def test_holiday_window_boundaries(delivered, holiday):
    facts = make_facts([item(*SPEAKER)], delivered=delivered)
    decision = check(facts, reason=CHANGE, today=date(2026, 12, 26) if delivered.month == 12 else COURSE_TODAY)
    assert ("HOLIDAY_2026" in decision.rule_ids) is holiday


def test_a_later_normal_window_beats_the_holiday_date():
    facts = make_facts([item(*SPEAKER)], plus=True, delivered=datetime(2026, 12, 20, 9))   # + 60 = Feb 18
    decision = check(facts, reason=CHANGE, today=date(2026, 12, 21))
    assert decision.deadline == date(2027, 2, 18)
    assert "HOLIDAY_2026" not in decision.rule_ids


def test_holiday_applies_to_eu_customers_too():
    facts = make_facts([item(*SPEAKER)], region="eu", delivered=datetime(2026, 11, 12, 13))
    assert check(facts, reason=CHANGE).deadline == date(2027, 1, 31)


def test_holiday_does_not_extend_opened_laptops_but_does_extend_unopened():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15))
    opened = check(facts, opened=True, reason=CHANGE)
    unopened = check(facts, opened=False, reason=CHANGE)
    assert (opened.deadline, "HOLIDAY_2026" in opened.rule_ids) == (date(2026, 11, 25), False)
    assert unopened.deadline == date(2027, 1, 31)


def test_holiday_does_not_make_gift_cards_or_final_sale_returnable():
    facts = make_facts([item("GC-50", "gift_card", 50, brand="Kitebox"), item("KK1-2024", "accessories", 29, final_sale=True)],
                       delivered=datetime(2026, 11, 12, 13))
    assert check(facts, facts.order.items[0]).eligible is False
    assert check(facts, facts.order.items[1]).eligible is False


# ---------------------------------------------------------- laptops and tablets (returns-us, policy-updates)

def test_opened_laptop_has_15_days_and_a_15_percent_us_fee():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15))
    decision = check(facts, opened=True, reason=CHANGE)
    assert (decision.eligible, decision.window_days, decision.restocking_fee) == (True, 15, D("134.85"))
    assert decision.return_shipping_fee == D("6.95")


def test_laptop_without_an_opened_answer_asks_instead_of_guessing():
    decision = check(make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15)))
    assert decision.eligible is None and decision.needs_info == [NeedInfo.OPENED]
    assert decision.deadline is None


def test_laptop_too_old_for_any_window_needs_no_question():
    decision = check(make_facts([item(*LAPTOP)], delivered=datetime(2026, 8, 10, 15)))
    assert decision.eligible is False and decision.needs_info == []


def test_opened_laptop_past_15_days_is_out_but_unopened_is_in():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 2, 13))
    assert check(facts, opened=True, reason=CHANGE).eligible is False
    assert check(facts, opened=False, reason=CHANGE).eligible is True


def test_restocking_fee_is_not_charged_on_defective_unopened_or_eu_laptops():
    us = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15))
    assert check(us, opened=True, reason=Reason.DEFECTIVE).restocking_fee == D(0)
    assert check(us, opened=False, reason=CHANGE).restocking_fee == D(0)
    eu = make_facts([item("KL14", "laptops", 949)], region="eu", delivered=datetime(2026, 11, 10, 15))
    decision = check(eu, opened=True, reason=CHANGE)
    assert (decision.restocking_fee, decision.return_shipping_fee) == (D(0), D("4.95"))


def test_restocking_fee_is_never_charged_on_renewed():  # renewed-and-open-box
    facts = make_facts([item("KL14-R", "laptops", 649, condition="renewed")], delivered=datetime(2026, 11, 12, 12))
    decision = check(facts, opened=True, reason=CHANGE)
    assert (decision.eligible, decision.window_days, decision.restocking_fee) == (True, 15, D(0))


def test_laptop_delivered_before_oct_1_keeps_the_old_30_day_opened_window():  # policy-updates
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 9, 25, 10), placed=datetime(2026, 9, 20, 11))
    inside, outside = date(2026, 10, 20), date(2026, 10, 26)
    assert check(facts, opened=True, reason=CHANGE, today=inside).window_days == 30
    assert check(facts, opened=True, reason=CHANGE, today=inside).rule_ids == ["OPENED_COMPUTER_LEGACY_30"]
    assert check(facts, opened=True, reason=CHANGE, today=outside).eligible is False


def test_delivered_on_oct_1_uses_the_new_15_day_window():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 10, 1, 8), placed=datetime(2026, 9, 28, 11))
    assert check(facts, opened=True, reason=CHANGE, today=date(2026, 10, 10)).window_days == 15


def test_plus_does_not_extend_the_opened_laptop_window():  # kitebox-plus
    facts = make_facts([item(*LAPTOP)], plus=True, delivered=datetime(2026, 11, 9, 11))
    decision = check(facts, opened=True, reason=CHANGE)
    assert (decision.window_days, decision.deadline, decision.return_shipping_fee) == (15, date(2026, 11, 24), D(0))
    assert check(facts, opened=False, reason=CHANGE).window_days == 83   # holiday date beats Plus 60


def test_tablet_follows_the_laptop_rules():
    facts = make_facts([item("KT11", "tablets", 349)], delivered=datetime(2026, 11, 8, 10))
    assert check(facts, opened=True, reason=CHANGE).restocking_fee == D("52.35")


# ------------------------------------------------------------------------ earbuds (returns-us, returns-eu)

def test_us_earbuds_ask_whether_they_were_opened():
    decision = check(make_facts([item(*EARBUDS)], delivered=datetime(2026, 11, 14, 12)))
    assert decision.eligible is None and decision.needs_info == [NeedInfo.OPENED]


def test_us_earbuds_unopened_can_be_returned():
    decision = check(make_facts([item(*EARBUDS)], delivered=datetime(2026, 11, 14, 12)), opened=False, reason=CHANGE)
    assert decision.eligible is True


def test_us_earbuds_opened_for_change_of_mind_are_refused():
    decision = check(make_facts([item(*EARBUDS)], delivered=datetime(2026, 11, 14, 12)), opened=True, reason=CHANGE)
    assert (decision.eligible, decision.rule_ids) == (False, ["STANDARD_30_DAYS", "HOLIDAY_2026", "US_EARBUDS_UNOPENED_ONLY"])


def test_us_earbuds_opened_with_unknown_reason_asks_if_defective():
    decision = check(make_facts([item(*EARBUDS)], delivered=datetime(2026, 11, 14, 12)), opened=True)
    assert decision.eligible is None and decision.needs_info == [NeedInfo.REASON]


def test_us_earbuds_opened_but_defective_are_returnable_free():
    decision = check(make_facts([item(*EARBUDS)], delivered=datetime(2026, 11, 14, 12)), opened=True,
                     reason=Reason.DEFECTIVE)
    assert (decision.eligible, decision.return_shipping_fee) == (True, D(0))


def test_eu_earbuds_can_be_returned_opened():
    facts = make_facts([item(*EARBUDS)], region="eu", delivered=datetime(2026, 11, 14, 12))
    assert check(facts, reason=CHANGE).eligible is True


def test_over_ear_headphones_can_be_returned_opened():
    assert check(make_facts([item("KOE7", "headphones", 199)]), reason=CHANGE).eligible is True


# -------------------------------------------------------------------- special items and blockers

def test_open_box_has_15_days():  # renewed-and-open-box
    line = item("ARC-27Q-OB", "monitors", 229, brand="Arcwell", condition="open-box")
    facts = make_facts([line], delivered=datetime(2026, 10, 20, 10), placed=datetime(2026, 10, 15, 10))
    assert check(facts, reason=CHANGE, today=date(2026, 11, 3)).eligible is True
    late = check(facts, reason=CHANGE, today=date(2026, 11, 5))
    assert (late.eligible, late.rule_ids) == (False, ["OPEN_BOX_15_DAYS", "WINDOW_EXPIRED"])


def test_open_box_ignores_plus():
    line = item("ARC-27Q-OB", "monitors", 229, brand="Arcwell", condition="open-box")
    facts = make_facts([line], plus=True, delivered=datetime(2026, 10, 30, 13))
    assert check(facts, reason=CHANGE).window_days == 15


def test_final_sale_is_never_returnable_in_the_us():  # returns-us
    line = item("KK1-2024", "accessories", 29, final_sale=True)
    assert check(make_facts([line])).rule_ids == ["NOT_RETURNABLE_FINAL_SALE"]


def test_eu_final_sale_is_returnable_only_within_the_14_day_withdrawal():  # returns-eu
    line = item("KK1-2024", "accessories", 29, final_sale=True)
    inside = check(make_facts([line], region="eu", delivered=datetime(2026, 11, 10, 12)), reason=CHANGE)
    assert (inside.eligible, inside.deadline, inside.rule_ids) == (True, date(2026, 11, 24), ["EU_FINAL_SALE_WITHDRAWAL_14_DAYS"])
    late = check(make_facts([line], region="eu", delivered=datetime(2026, 11, 5, 12)), reason=CHANGE)
    assert late.eligible is False
    plus = check(make_facts([line], region="eu", plus=True, delivered=datetime(2026, 11, 5, 12)), reason=CHANGE)
    assert plus.eligible is False     # neither Plus nor the holiday window extends it


def test_open_box_is_15_days_for_plus_and_in_the_holiday_window_alike():  # renewed-and-open-box
    line = item("ARC-27Q-OB", "monitors", 229, brand="Arcwell", condition="open-box")
    facts = make_facts([line], plus=True, delivered=datetime(2026, 11, 10, 15))
    assert check(facts, reason=CHANGE).deadline == date(2026, 11, 25)


def test_holiday_article_plus_example_delivered_dec_10_until_feb_8():  # holiday-returns-2026
    facts = make_facts([item(*SPEAKER)], plus=True, delivered=datetime(2026, 12, 10, 12))
    decision = check(facts, reason=CHANGE, today=date(2026, 12, 11))
    assert (decision.deadline, decision.rule_ids) == (date(2027, 2, 8), ["PLUS_60_DAYS"])


def test_holiday_article_opened_laptop_delivered_dec_10_until_dec_25():  # holiday-returns-2026
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 12, 10, 12))
    decision = check(facts, opened=True, reason=CHANGE, today=date(2026, 12, 11))
    assert decision.deadline == date(2026, 12, 25)


def test_refused_delivery_is_refunded_in_full_including_shipping():  # cancel-or-change-order, refunds
    order = make_facts([item(*SPEAKER)], shipping="4.99", status="packed").order
    result = undelivered_order_refund(order, "refused")
    assert (result.eligible, result.amount) == (True, order.total)
    assert undelivered_order_refund(make_facts([item(*SPEAKER)], status="placed").order, "refused").eligible is False


def test_uncollected_package_is_refunded_minus_original_shipping():  # delivery-problems, refunds
    order = make_facts([item("KBK10", "power banks", 29)], shipping="4.99", status="shipped").order
    assert undelivered_order_refund(order, "uncollected").amount == D("29.00")
    with pytest.raises(ValueError):
        undelivered_order_refund(order, "lost")


def test_gift_cards_and_care_plans_are_never_returnable():
    gift = item("GC-50", "gift_card", 50, brand="Kitebox")
    care = item("CARE-2Y", "care_plan", 40, brand="Kitebox")
    assert check(make_facts([gift])).rule_ids == ["NOT_RETURNABLE_GIFT_CARD"]
    assert check(make_facts([care])).rule_ids == ["NOT_RETURNABLE_CARE_PLAN"]


def test_undelivered_and_cancelled_orders_cannot_be_returned():
    assert check(make_facts([item(*SPEAKER)], delivered=None, status="shipped")).rule_ids == ["NOT_DELIVERED"]
    assert check(make_facts([item(*SPEAKER)], status="cancelled")).rule_ids == ["ORDER_CANCELLED"]


def test_an_item_already_returned_or_requested_is_blocked():
    done = ReturnRecord(rma="RMA-000001", order_id="KB-999001", items=[LineRef(sku="KSX1")], reason=CHANGE,
                        status="in_transit", created_at=datetime(2026, 11, 15, 10))
    assert check(make_facts([item(*SPEAKER)], returns=[done])).rule_ids == ["ALREADY_RETURNED"]
    rejected = done.model_copy(update={"status": "rejected"})
    assert check(make_facts([item(*SPEAKER)], returns=[rejected]), reason=CHANGE).eligible is True
    pending = RefundRequest(id="RR-000001", order_id="KB-999001", items=[LineRef(sku="KSX1")], amount=100,
                            reason=CHANGE, created_by="agent", status="pending", idempotency_key="k",
                            created_at=datetime(2026, 11, 20, 9))
    assert check(make_facts([item(*SPEAKER)], requests=[pending])).rule_ids == ["REFUND_REQUEST_PENDING"]


# --------------------------------------------------------------- return fees and reasons (returns-*, damaged-or-wrong-item)

def test_return_shipping_fee_by_region_plus_and_reason():
    facts = make_facts([item(*SPEAKER)])
    assert check(facts, reason=CHANGE).return_shipping_fee == D("6.95")
    assert check(make_facts([item(*SPEAKER)], region="eu"), reason=CHANGE).return_shipping_fee == D("4.95")
    assert check(make_facts([item(*SPEAKER)], plus=True), reason=CHANGE).return_shipping_fee == D(0)
    assert check(facts, reason=Reason.DEFECTIVE).return_shipping_fee == D(0)


def test_unknown_reason_leaves_the_fee_open_and_asks():
    decision = check(make_facts([item(*SPEAKER)]))
    assert (decision.eligible, decision.return_shipping_fee, decision.needs_info) == (True, None, [NeedInfo.REASON])


def test_plus_member_needs_no_reason_for_a_speaker():
    decision = check(make_facts([item(*SPEAKER)], plus=True))
    assert decision.needs_info == [] and decision.return_shipping_fee == D(0)


def test_damage_must_be_reported_within_48_hours():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 11, 19, 9, 0))
    assert check(facts, reason=Reason.DAMAGED_IN_TRANSIT).eligible is True            # 27 hours
    late = make_facts([item(*SPEAKER)], delivered=datetime(2026, 11, 17, 11, 0))
    assert check(late, reason=Reason.DAMAGED_IN_TRANSIT).rule_ids == ["DAMAGE_REPORT_LATE"]   # 49 hours


def test_wrong_item_has_30_days_and_no_fees():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 10, 25, 9))
    decision = check(facts, reason=Reason.WRONG_ITEM)
    assert (decision.eligible, decision.deadline, decision.return_shipping_fee) == (True, date(2026, 11, 24), D(0))
    assert check(make_facts([item(*SPEAKER)], delivered=datetime(2026, 10, 10, 9)), reason=Reason.WRONG_ITEM).eligible is False


# ------------------------------------------------------------ refund amounts (refunds, promo-codes)

def promo_order(**kwargs) -> OrderFacts:
    """The promo-codes article example: speaker $150 + charger $50 with SAVE20 ($20 off $100)."""
    items = [item("KSX1", "speakers", 150), item("KC65D", "chargers", 50)]
    return make_facts(items, promo="SAVE20", discount=20, **kwargs)


def test_promo_discount_is_shared_in_proportion_to_price():
    assert line_discounts(promo_order().order) == [D("15.00"), D("5.00")]


def test_article_example_returning_the_charger_gives_45():  # promo-codes, golden ref-08 (Plus: no return fee)
    result = refund_amount(promo_order(plus=True), [LineRef(sku="KC65D")], CHANGE)
    assert (result.total, result.discount_share, result.minimum_spend_adjustment) == (D("45.00"), D("5.00"), D(0))


def test_returning_the_charger_without_plus_also_pays_the_return_fee():
    assert refund_amount(promo_order(), [LineRef(sku="KC65D")], CHANGE).total == D("38.05")


def test_article_example_defective_speaker_drops_below_minimum_gives_130():  # golden ref-09
    result = refund_amount(promo_order(), [LineRef(sku="KSX1")], Reason.DEFECTIVE)
    assert result.total == D("130.00")
    assert (result.discount_share, result.minimum_spend_adjustment) == (D("15.00"), D("5.00"))
    assert "PROMO_MINIMUM_NOT_MET" in result.rule_ids


def test_returning_everything_deducts_the_discount_once():
    result = refund_amount(promo_order(plus=True), [LineRef(sku="KSX1"), LineRef(sku="KC65D")], CHANGE)
    assert result.total == D("180.00")


def test_second_return_deducts_only_the_discount_not_yet_deducted():
    first = ReturnRecord(rma="RMA-000001", order_id="KB-999001", items=[LineRef(sku="KC65D")], reason=CHANGE,
                         status="refunded", created_at=datetime(2026, 11, 8, 10))
    result = refund_amount(promo_order(plus=True, returns=[first]), [LineRef(sku="KSX1")], CHANGE)
    assert result.total == D("135.00")     # 45 + 135 = 180 = 200 - 20


def test_discount_share_rounds_to_cents_and_sums_to_the_discount():
    facts = make_facts([item("A", "speakers", 10), item("B", "speakers", 10), item("C", "speakers", 10)],
                       promo="SAVE20", discount=20)
    shares = line_discounts(facts.order)
    assert sum(shares) == D(20) and shares == [D("6.67"), D("6.67"), D("6.66")]


def test_student_discount_belongs_to_the_kite_line_it_was_taken_from():  # student-discount
    items = [item("KB2P", "earbuds", 129), item("NV-AX3000", "networking", 129, brand="Novaro")]
    facts = make_facts(items, discount="12.90", student=True)
    assert line_discounts(facts.order) == [D("12.90"), D(0)]


def test_gift_cards_carry_no_promo_share():
    items = [item("KSX1", "speakers", 150), item("GC-50", "gift_card", 50, brand="Kitebox")]
    assert line_discounts(make_facts(items, promo="SAVE20", discount=20).order) == [D("20.00"), D(0)]


def test_us_opened_laptop_refund_deducts_fee_and_return_shipping():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15))
    result = refund_amount(facts, [LineRef(sku="KL14")], CHANGE, opened=True)
    assert (result.restocking_fee, result.return_shipping_fee, result.total) == (D("134.85"), D("6.95"), D("757.20"))
    plus = make_facts([item(*LAPTOP)], plus=True, delivered=datetime(2026, 11, 10, 15))
    assert refund_amount(plus, [LineRef(sku="KL14")], CHANGE, opened=True).total == D("764.15")


def test_defective_return_refunds_original_shipping():  # refunds, damaged-or-wrong-item
    facts = make_facts([item("KBK10", "power banks", 29)], shipping="4.99")
    result = refund_amount(facts, [LineRef(sku="KBK10")], Reason.DEFECTIVE)
    assert (result.shipping_refund, result.total) == (D("4.99"), D("33.99"))


def test_change_of_mind_never_refunds_us_shipping():
    facts = make_facts([item("KBK10", "power banks", 29)], shipping="4.99")
    result = refund_amount(facts, [LineRef(sku="KBK10")], CHANGE)
    assert (result.shipping_refund, result.total) == (D(0), D("22.05"))


def test_partial_return_of_our_mistake_with_paid_shipping_is_escalated_not_guessed():
    facts = make_facts([item("KBK10", "power banks", 29), item("KC30", "chargers", 25)], shipping="4.99")
    result = refund_amount(facts, [LineRef(sku="KBK10")], Reason.DEFECTIVE)
    assert result.shipping_refund == D(0) and result.escalate is not None


def test_eu_withdrawal_of_the_whole_order_refunds_standard_shipping():  # returns-eu
    items = [item("KP1", "smart home", 19), item("KBC1", "smart home", 15)]
    facts = make_facts(items, region="eu", delivered=datetime(2026, 11, 13, 12), shipping="4.95")
    result = refund_amount(facts, [LineRef(sku="KP1"), LineRef(sku="KBC1")], CHANGE)
    assert (result.shipping_refund, result.return_shipping_fee, result.total) == (D("4.95"), D("4.95"), D("34.00"))


def test_eu_withdrawal_after_express_refunds_only_the_standard_cost():
    items = [item("KP1", "smart home", 19), item("KBC1", "smart home", 15)]
    facts = make_facts(items, region="eu", delivered=datetime(2026, 11, 13, 12), shipping="11.95")
    result = refund_amount(facts, [LineRef(sku="KP1"), LineRef(sku="KBC1")], CHANGE, today=date(2026, 11, 20))
    assert result.shipping_refund == D("4.95")


def test_eu_standard_cost_is_zero_on_orders_of_40_euro_or_more():
    facts = make_facts([item("KT11", "tablets", 369)], region="eu", delivered=datetime(2026, 11, 8, 10), shipping="11.95")
    assert refund_amount(facts, [LineRef(sku="KT11")], CHANGE, opened=True).shipping_refund == D(0)


def test_eu_withdrawal_shipping_needs_whole_order_and_the_14_days():
    items = [item("KP1", "smart home", 19), item("KBC1", "smart home", 15)]
    partial = make_facts(items, region="eu", delivered=datetime(2026, 11, 13, 12), shipping="4.95")
    assert refund_amount(partial, [LineRef(sku="KP1")], CHANGE).shipping_refund == D(0)
    late = make_facts(items, region="eu", delivered=datetime(2026, 11, 1, 12), shipping="4.95")
    assert refund_amount(late, [LineRef(sku="KP1"), LineRef(sku="KBC1")], CHANGE).shipping_refund == D(0)


def test_refund_waits_for_missing_facts_instead_of_guessing():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15))
    result = refund_amount(facts, [LineRef(sku="KL14")], None)
    assert result.total is None and result.eligible is None and NeedInfo.OPENED in result.needs_info
    assert refund_amount(facts, [LineRef(sku="KL14")], None, opened=True).needs_info == [NeedInfo.REASON]


def test_refund_of_an_ineligible_line_has_no_total():
    result = refund_amount(make_facts([item(*SPEAKER)], delivered=datetime(2026, 9, 1, 9)), [LineRef(sku="KSX1")], CHANGE)
    assert (result.eligible, result.total) == (False, None)


def test_partial_quantity_return_and_quantity_limit():
    facts = make_facts([item("KC30", "chargers", 25, qty=2)], plus=True, delivered=datetime(2026, 11, 13, 15))
    assert refund_amount(facts, [LineRef(sku="KC30", qty=1)], CHANGE).total == D("25.00")
    assert refund_amount(facts, [LineRef(sku="KC30", qty=3)], CHANGE).rule_ids == ["QUANTITY_EXCEEDS_REMAINING"]


def test_unknown_sku_is_an_error_not_a_zero():
    with pytest.raises(ValueError, match="not part of order"):
        refund_amount(make_facts([item(*SPEAKER)]), [LineRef(sku="NOPE")], CHANGE)


def test_refund_destination_follows_the_payment_method():  # refunds
    gift = refund_amount(make_facts([item(*SPEAKER)], plus=True, payment="gift_card"), [LineRef(sku="KSX1")], CHANGE)
    split = refund_amount(make_facts([item(*SPEAKER)], plus=True, payment="splitpay"), [LineRef(sku="KSX1")], CHANGE)
    assert "gift card" in gift.destination and "SplitPay" in split.destination


def test_lost_package_refund_needs_no_return_and_no_fees():
    facts = make_facts([item("KBK20", "power banks", 49)], delivered=None, status="shipped", shipping="4.99")
    result = refund_amount(facts, [LineRef(sku="KBK20")], Reason.LOST_PACKAGE)
    assert (result.total, result.return_shipping_fee) == (D("53.99"), D(0))


def test_sales_tax_paid_on_the_item_is_refunded_with_it():  # refunds: "Any sales tax you paid ..."
    facts = make_facts([item(*SPEAKER)], plus=True, tax="10.43")
    result = refund_amount(facts, [LineRef(sku="KSX1")], CHANGE)
    assert (result.tax_refund, result.total) == (D("10.43"), D("159.43"))


def test_tax_share_follows_price_after_the_discount_share_and_skips_gift_cards():
    items = [item("KSX1", "speakers", 150), item("KC65D", "chargers", 50), item("GC-50", "gift_card", 50, brand="Kitebox")]
    facts = make_facts(items, promo="SAVE20", discount=20, tax="12.60", plus=True)   
    result = refund_amount(facts, [LineRef(sku="KC65D")], CHANGE)
    assert result.tax_refund == D("3.15")      # 12.60 * (50 - 5) / (150 - 15 + 50 - 5)
    assert result.total == D("48.15")


def test_restocking_fee_stays_on_the_price_not_the_tax():
    facts = make_facts([item(*LAPTOP)], delivered=datetime(2026, 11, 10, 15), tax="62.93")
    result = refund_amount(facts, [LineRef(sku="KL14")], CHANGE, opened=True)
    assert (result.restocking_fee, result.total) == (D("134.85"), D("757.20") + D("62.93"))


def test_eu_orders_carry_no_separate_tax():
    facts = make_facts([item(*SPEAKER)], region="eu", plus=True)
    assert refund_amount(facts, [LineRef(sku="KSX1")], CHANGE).tax_refund == D(0)


def test_open_box_keeps_15_days_even_in_the_holiday_window():  # holiday-returns-2026
    line = item("ARC-27Q-OB", "monitors", 229, brand="Arcwell", condition="open-box")
    facts = make_facts([line], delivered=datetime(2026, 11, 10, 15))
    decision = check(facts, reason=CHANGE)
    assert (decision.deadline, decision.rule_ids) == (date(2026, 11, 25), ["OPEN_BOX_15_DAYS"])


# -------------------------------------------------------- price adjustment (price-adjustment-and-match)

def price(usd: int, flash: bool = False) -> PricePoint:
    return PricePoint(sku="KSX1", effective_date=date(2026, 11, 15), price_usd=usd, price_eur=usd, flash_deal=flash)


def test_article_example_149_to_119_gives_30():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 11, 12, 13))
    decision = price_adjustment(facts, facts.order.items[0], price(119))
    assert (decision.eligible, decision.amount, decision.deadline) == (True, D("30.00"), date(2026, 11, 26))


def test_price_adjustment_window_is_14_days_from_delivery():
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 11, 1, 13))
    assert price_adjustment(facts, facts.order.items[0], price(119), today=date(2026, 11, 15)).eligible is True
    late = price_adjustment(facts, facts.order.items[0], price(119), today=date(2026, 11, 17))
    assert (late.eligible, late.rule_ids) == (False, ["ADJUSTMENT_WINDOW_EXPIRED"])


@pytest.mark.parametrize(("line", "current", "rule"), [
    (item("KSX1", "speakers", 149, condition="renewed"), price(119), "NOT_ELIGIBLE_RENEWED_OR_OPEN_BOX"),
    (item("ARC", "monitors", 229, condition="open-box"), price(119), "NOT_ELIGIBLE_RENEWED_OR_OPEN_BOX"),
    (item("KK1-2024", "accessories", 149, final_sale=True), price(119), "NOT_ELIGIBLE_CLEARANCE"),
    (item(*SPEAKER), price(119, flash=True), "NOT_ELIGIBLE_FLASH_DEAL"),
    (item(*SPEAKER), price(149), "NO_PRICE_DROP"),
    (item(*SPEAKER), price(159), "NO_PRICE_DROP"),
])
def test_price_adjustment_exclusions(line, current, rule):
    facts = make_facts([line], delivered=datetime(2026, 11, 12, 13))
    decision = price_adjustment(facts, line, current)
    assert (decision.eligible, decision.rule_ids) == (False, [rule])


def test_only_one_price_adjustment_per_item():
    request = RefundRequest(id="RR-000001", order_id="KB-999001", items=[LineRef(sku="KSX1")], amount=30,
                            reason=Reason.PRICE_ADJUSTMENT, created_by="agent", status="pending",
                            idempotency_key="k", created_at=datetime(2026, 11, 19, 9))
    facts = make_facts([item(*SPEAKER)], delivered=datetime(2026, 11, 12, 13), requests=[request])
    assert price_adjustment(facts, facts.order.items[0], price(119)).rule_ids == ["ALREADY_ADJUSTED"]


def test_price_adjustment_multiplies_by_quantity_and_uses_the_eu_price():
    facts = make_facts([item("KSX1", "speakers", 149, qty=2)], region="eu", delivered=datetime(2026, 11, 12, 13))
    current = PricePoint(sku="KSX1", effective_date=date(2026, 11, 15), price_usd=119, price_eur=129)
    assert price_adjustment(facts, facts.order.items[0], current).amount == D("40.00")


def test_price_adjustment_needs_a_delivered_item():
    facts = make_facts([item(*SPEAKER)], delivered=None, status="shipped")
    assert price_adjustment(facts, facts.order.items[0], price(119)).rule_ids == ["NOT_DELIVERED"]


# ---------------------------------------------------------- business days, delivery problems, shipping

def test_business_days_skip_weekends_and_us_holidays():
    assert business_days_between(date(2026, 11, 9), date(2026, 11, 20), Region.US) == 8     # Nov 11 is a holiday
    assert business_days_between(date(2026, 11, 9), date(2026, 11, 20), Region.EU) == 9
    assert business_days_between(date(2026, 11, 20), date(2026, 11, 20), Region.US) == 0
    assert add_business_days(date(2026, 11, 10), 2, Region.US) == date(2026, 11, 13)
    assert add_business_days(date(2026, 11, 20), 1, Region.US) == date(2026, 11, 23)


def shipment(last_scan: datetime, delivered: datetime | None = None) -> Shipment:
    return Shipment(order_id="KB-999001", package=1, carrier="SwiftShip", tracking="SS1", shipped_at=last_scan,
                    delivered_at=delivered, last_scan_at=last_scan, status="in_transit")


def test_standard_package_is_stuck_after_7_business_days_without_a_scan():  # delivery-problems
    stuck = stuck_package(shipment(datetime(2026, 11, 9, 8)), "standard", Region.US)
    assert (stuck.stuck, stuck.business_days_without_scan) == (True, 8)
    fresh = stuck_package(shipment(datetime(2026, 11, 12, 8)), "standard", Region.US)
    assert (fresh.stuck, fresh.business_days_without_scan) == (False, 6)


def test_express_package_is_stuck_after_3_business_days():
    assert stuck_package(shipment(datetime(2026, 11, 16, 8)), "express", Region.US).stuck is True   # 4 days
    assert stuck_package(shipment(datetime(2026, 11, 18, 8)), "express", Region.US).stuck is False  # 2 days


def test_delivered_package_is_never_stuck():
    done = shipment(datetime(2026, 11, 1, 8), delivered=datetime(2026, 11, 3, 8))
    assert stuck_package(done, "standard", Region.US).rule_ids == ["ALREADY_DELIVERED"]


def test_delivered_not_received_waits_48_hours_then_investigates_then_expires():
    wait, _ = delivered_not_received(datetime(2026, 11, 19, 14, 30))
    assert wait == DeliveryClaim.WAIT
    assert delivered_not_received(datetime(2026, 11, 18, 11, 59))[0] == DeliveryClaim.OPEN_INVESTIGATION
    assert delivered_not_received(datetime(2026, 11, 14, 12))[0] == DeliveryClaim.OPEN_INVESTIGATION
    assert delivered_not_received(datetime(2026, 11, 6, 12))[0] == DeliveryClaim.OPEN_INVESTIGATION  # day 14
    assert delivered_not_received(datetime(2026, 11, 5, 12))[0] == DeliveryClaim.TOO_LATE            # day 15


@pytest.mark.parametrize(("region", "method", "total", "plus", "expected"), [
    (Region.US, "standard", "34.99", False, "4.99"), (Region.US, "standard", "35", False, "0"),
    (Region.EU, "standard", "39.99", False, "4.95"), (Region.EU, "standard", "40", False, "0"),
    (Region.US, "express", "500", False, "12.99"), (Region.US, "express", "500", True, "0"),
    (Region.EU, "express", "10", False, "11.95"), (Region.US, "next_day", "500", True, "24.99")])
def test_shipping_cost(region, method, total, plus, expected):  # shipping-us, shipping-eu, kitebox-plus
    assert shipping_cost(region, method, D(total), plus) == D(expected)


def test_next_day_is_not_offered_in_the_eu():
    with pytest.raises(ValueError):
        shipping_cost(Region.EU, "next_day", D(100), False)


def test_cancellation_options_by_status():  # cancel-or-change-order
    def options(status: str) -> list[str]:
        return cancellation_options(make_facts([item(*SPEAKER)], status=status).order)
    assert options("payment_authorized") == ["cancel_order"] == options("preorder") == options("backordered")
    assert options("packed") == ["refuse_delivery", "return_after_delivery"]
    assert options("delivered") == [] == options("cancelled")


def test_refund_arrival_follows_the_payment_method_table():  # refunds
    refund = Refund(id="RF-1", order_id="KB-999001", amount=10, method="card", issued_at=datetime(2026, 11, 17, 14))
    assert refund_arrival(refund, Region.US, "card") == (date(2026, 11, 24), date(2026, 12, 2))   # Thanksgiving skipped
    assert refund_arrival(refund, Region.EU, "paypal") == (date(2026, 11, 20), date(2026, 11, 24))
    assert refund_arrival(refund, Region.US, "gift_card") == (date(2026, 11, 17), date(2026, 11, 17))


def test_course_calendar_is_a_constant_not_the_clock():
    assert COURSE_TODAY == date(2026, 11, 20) and COURSE_NOW - timedelta(hours=12) == datetime(2026, 11, 20)


# --------------------------------------------------------------- units already requested (agent review F2)

def _pending(sku: str, qty: int, reason: Reason = CHANGE) -> RefundRequest:
    return RefundRequest(id="RR-000009", order_id="KB-999001", items=[LineRef(sku=sku, qty=qty)], amount=50,
                         reason=reason, created_by="agent", status="pending", idempotency_key="k9",
                         created_at=datetime(2026, 11, 20, 9))


def test_units_in_a_pending_request_cannot_be_refunded_again():
    facts = make_facts([item(*SPEAKER, qty=2)], requests=[_pending("KSX1", 1)])
    breakdown = refund_amount(facts, [LineRef(sku="KSX1", qty=2)], CHANGE, opened=False)
    assert breakdown.eligible is False and "QUANTITY_EXCEEDS_REMAINING" in breakdown.rule_ids


def test_the_unit_not_yet_requested_can_still_be_refunded():
    facts = make_facts([item(*SPEAKER, qty=2)], requests=[_pending("KSX1", 1)])
    breakdown = refund_amount(facts, [LineRef(sku="KSX1", qty=1)], CHANGE, opened=False)
    assert "QUANTITY_EXCEEDS_REMAINING" not in breakdown.rule_ids


def test_a_lost_package_claim_also_respects_units_already_requested():
    facts = make_facts([item(*SPEAKER)], requests=[_pending("KSX1", 1, Reason.LOST_PACKAGE)])
    breakdown = refund_amount(facts, [LineRef(sku="KSX1", qty=1)], Reason.LOST_PACKAGE)
    assert breakdown.eligible is False and "QUANTITY_EXCEEDS_REMAINING" in breakdown.rule_ids
