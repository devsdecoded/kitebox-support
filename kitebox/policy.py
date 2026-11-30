"""The Kitebox policy engine: the help-center rules as deterministic code.

A model can read "opened laptops get 15 days" and still get the date arithmetic wrong, or
quietly assume the laptop was opened. This module is the part of the policy that has a
right answer, so it is code. Two ground rules:

* Every rule names its source article in a comment, and every decision lists the rule ids
  that produced it, so an answer can be traced back to the policy text.
* It never guesses. When the outcome depends on a fact the system does not hold (was the
  item opened? is it defective?) the decision says ``needs_info`` and leaves the outcome
  open. Rules the articles do not define are reported as ``escalate``, never invented.

"Today" is always a parameter that defaults to the course calendar, never the real clock.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from pydantic import BaseModel, Field

from kitebox.clock import COURSE_NOW, COURSE_TODAY
from kitebox.store.models import (
    Condition,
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
    to_money,
)

D = Decimal

# --- constants taken from the articles -------------------------------------------------------

STANDARD_WINDOW_DAYS = 30            # returns-us, returns-eu
PLUS_WINDOW_DAYS = 60                # kitebox-plus
OPENED_COMPUTER_DAYS = 15            # returns-us, policy-updates (from 2026-10-01)
LEGACY_OPENED_COMPUTER_DAYS = 30     # policy-updates: delivered before the change keeps 30
LAPTOP_RULE_CHANGE = date(2026, 10, 1)
OPEN_BOX_DAYS = 15                   # renewed-and-open-box
WRONG_ITEM_DAYS = 30                 # damaged-or-wrong-item
DAMAGE_REPORT_HOURS = 48             # damaged-or-wrong-item
PRICE_ADJUSTMENT_DAYS = 14           # price-adjustment-and-match
NOT_RECEIVED_WAIT_HOURS = 48         # delivery-problems
NOT_RECEIVED_CLAIM_DAYS = 14         # delivery-problems
STUCK_BUSINESS_DAYS = {"standard": 7, "express": 3, "next_day": 3}  # delivery-problems
HOLIDAY_FIRST_DELIVERY = date(2026, 11, 1)   # holiday-returns-2026
HOLIDAY_LAST_DELIVERY = date(2026, 12, 24)
HOLIDAY_DEADLINE = date(2027, 1, 31)
RESTOCKING_RATE = D("0.15")          # returns-us (US only, opened laptops/tablets, not defective)
RETURN_SHIPPING_FEE = {Region.US: D("6.95"), Region.EU: D("4.95")}   # returns-us, returns-eu
FREE_STANDARD_FROM = {Region.US: D("35"), Region.EU: D("40")}        # shipping-us, shipping-eu
STANDARD_FEE = {Region.US: D("4.99"), Region.EU: D("4.95")}
EXPRESS_FEE = {Region.US: D("12.99"), Region.EU: D("11.95")}
NEXT_DAY_FEE_US = D("24.99")
EU_WITHDRAWAL_DAYS = 14              # returns-eu
COMPUTER_CATEGORIES = frozenset({"laptops", "tablets"})
NON_DISCOUNTABLE_CATEGORIES = frozenset({"gift_card", "care_plan"})  # promo-codes
OUR_MISTAKE = frozenset({Reason.DEFECTIVE, Reason.DAMAGED_IN_TRANSIT, Reason.WRONG_ITEM,
                         Reason.LOST_PACKAGE, Reason.NOT_RECEIVED})  # refunds: original shipping

_CENT = D("0.01")


def money(value: Decimal | int | float | str) -> Decimal:
    return D(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


# --- business days ---------------------------------------------------------------------------

_US_HOLIDAYS = frozenset({  # US federal holidays (shipping-us counts business days without them)
    date(2026, 9, 7), date(2026, 10, 12), date(2026, 11, 11), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15)})
_EU_HOLIDAYS = frozenset({  # days no EU carrier delivers (shipping-eu counts business days)
    date(2026, 5, 1), date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1)})


def is_business_day(day: date, region: Region) -> bool:
    holidays = _US_HOLIDAYS if region == Region.US else _EU_HOLIDAYS
    return day.weekday() < 5 and day not in holidays


def business_days_between(start: date, end: date, region: Region) -> int:
    """Business days after ``start`` up to and including ``end`` (0 when end is not after start)."""
    days = (start + timedelta(days=n) for n in range(1, (end - start).days + 1))
    return sum(1 for day in days if is_business_day(day, region))


def add_business_days(start: date, count: int, region: Region) -> date:
    day = start
    while count > 0:
        day += timedelta(days=1)
        count -= is_business_day(day, region)
    return day


# --- the facts a decision is made from -------------------------------------------------------


class OrderFacts(BaseModel):
    """One order with everything the rules need to know about it."""

    customer: Customer
    order: Order
    shipments: list[Shipment] = Field(default_factory=list)
    returns: list[ReturnRecord] = Field(default_factory=list)
    refunds: list[Refund] = Field(default_factory=list)
    refund_requests: list[RefundRequest] = Field(default_factory=list)

    @property
    def region(self) -> Region:
        return self.order.region

    @property
    def plus(self) -> bool:
        """Plus applies to orders placed while the customer was a member (kitebox-plus)."""
        return self.customer.had_plus_on(self.order.placed_at.date())

    def delivered_at(self, item: OrderItem) -> datetime | None:
        for shipment in self.shipments:
            if shipment.package == item.package:
                return shipment.delivered_at
        return None

    def returned_qty(self, sku: str) -> int:
        return sum(line.qty for r in self.returns if r.status != "rejected" for line in r.items if line.sku == sku)

    def requested_qty(self, sku: str, adjustment: bool = False) -> int:
        """Units covered by a pending or approved request; price adjustments are tracked apart."""
        live = [r for r in self.refund_requests if r.status != "rejected"
                and (r.reason == Reason.PRICE_ADJUSTMENT) == adjustment]
        return sum(line.qty for r in live for line in r.items if line.sku == sku)


class NeedInfo(StrEnum):
    OPENED = "opened"
    REASON = "reason"


class ReturnDecision(BaseModel):
    """Can this order line be returned, by when, and at what cost.

    ``eligible`` is None while a needed fact is missing; fees are None when they cannot be
    known yet. ``needs_info`` lists the questions to ask the customer.
    """

    eligible: bool | None
    deadline: date | None = None
    window_days: int | None = None
    restocking_rate: Decimal = D("0")
    restocking_fee: Decimal | None = None
    return_shipping_fee: Decimal | None = None
    currency: str
    rule_ids: list[str] = Field(default_factory=list)
    needs_info: list[NeedInfo] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


# --- discounts: proportional share and minimum spend ------------------------------------------


class PromoRule(BaseModel):
    code: str
    region: Region
    amount_off: Decimal
    min_spend: Decimal


PROMOS = {  # promo-codes: "$20 off $100"; US codes do not work on the EU store and the reverse
    "SAVE20": PromoRule(code="SAVE20", region=Region.US, amount_off=D("20"), min_spend=D("100")),
    "EUSAVE15": PromoRule(code="EUSAVE15", region=Region.EU, amount_off=D("15"), min_spend=D("100")),
}
STUDENT_RATE = D("0.10")  # student-discount: 10% off Kite-brand products


def _discountable(order: Order, item: OrderItem) -> bool:
    if item.category in NON_DISCOUNTABLE_CATEGORIES:  # promo-codes, student-discount
        return False
    return item.brand == "Kite" if order.promo_code is None else True


def _allocate(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split ``total`` in proportion to ``weights``; the last share absorbs rounding."""
    base, used, shares = sum(weights, D("0")), D("0"), []
    for index, weight in enumerate(weights):
        share = total - used if index == len(weights) - 1 else money(total * weight / base)
        shares.append(share)
        used += share
    return shares


def line_discounts(order: Order) -> list[Decimal]:
    """The order discount each line carried, as whole-line amounts (refunds, promo-codes)."""
    weights = [i.line_total if _discountable(order, i) else D("0") for i in order.items]
    if order.discount == 0 or sum(weights, D("0")) == 0:
        return [D("0")] * len(order.items)
    active = [n for n, w in enumerate(weights) if w > 0]
    shares = dict(zip(active, _allocate(order.discount, [weights[n] for n in active]), strict=True))
    return [shares.get(n, D("0")) for n in range(len(order.items))]


def _returned_totals(order: Order, returned: Sequence[LineRef]) -> tuple[Decimal, Decimal]:
    """(discount share, gross price) carried by the returned units."""
    qty = {}
    for ref in returned:
        qty[ref.sku] = qty.get(ref.sku, 0) + ref.qty
    share, gross = D("0"), D("0")
    for item, line_discount in zip(order.items, line_discounts(order), strict=True):
        units = min(qty.get(item.sku, 0), item.qty)
        share += money(line_discount * units / item.qty)
        gross += item.unit_price * units
    return share, gross


def discount_clawback(order: Order, returned: Sequence[LineRef]) -> tuple[Decimal, Decimal]:
    """(proportional share, extra) to deduct for returning these units.

    The extra is the rest of the discount when the units left in the order no longer reach
    the promo's minimum spend (promo-codes: "the full discount is deducted").
    """
    share, gross = _returned_totals(order, returned)
    promo = PROMOS.get(order.promo_code or "")
    if promo is None or not returned or order.discount == 0:
        return share, D("0")
    discountable = sum((i.line_total for i in order.items if _discountable(order, i)), D("0"))
    if discountable - gross < promo.min_spend:
        return share, order.discount - share
    return share, D("0")


# --- return eligibility ------------------------------------------------------------------------


def _blocker(facts: OrderFacts, item: OrderItem) -> str | None:
    """A rule that makes the line unreturnable no matter the dates, or None."""
    if facts.order.status == "cancelled":
        return "ORDER_CANCELLED"                      # order-status
    if item.category == "gift_card":
        return "NOT_RETURNABLE_GIFT_CARD"             # returns-us, returns-eu, gift-cards
    if item.category == "care_plan":
        return "NOT_RETURNABLE_CARE_PLAN"             # returns-us: cancel the plan instead
    if item.final_sale and facts.region == Region.US:
        return "NOT_RETURNABLE_FINAL_SALE"            # returns-us (EU: withdrawal only, see _window)
    if facts.returned_qty(item.sku) >= item.qty:
        return "ALREADY_RETURNED"                     # start-a-return: one RMA per order line
    if facts.requested_qty(item.sku) >= item.qty:
        return "REFUND_REQUEST_PENDING"
    return None


def _is_computer(item: OrderItem) -> bool:
    return item.category in COMPUTER_CATEGORIES


def _opened_matters(facts: OrderFacts, item: OrderItem) -> bool:
    """Does the answer depend on whether the customer opened the item?"""
    if item.condition == Condition.OPEN_BOX:
        return False                                  # renewed-and-open-box: flat 15 days
    if _is_computer(item):
        return True                                   # returns-us/eu: opened laptops and tablets
    return item.category == "earbuds" and facts.region == Region.US  # returns-us: unopened only


def _window(facts: OrderFacts, item: OrderItem, delivered_on: date, opened: bool) -> tuple[int, date, list[str]]:
    """(days, deadline, rule ids) for a change-of-mind or defective return."""
    holiday_ok = True
    if item.final_sale and facts.region == Region.EU:
        days, rules, holiday_ok = EU_WITHDRAWAL_DAYS, ["EU_FINAL_SALE_WITHDRAWAL_14_DAYS"], False   # returns-eu
    elif item.condition == Condition.OPEN_BOX:
        days, rules = OPEN_BOX_DAYS, ["OPEN_BOX_15_DAYS"]            # renewed-and-open-box
        holiday_ok = False                                            # holiday-returns-2026: open-box keeps 15 days
    elif _is_computer(item) and opened:
        legacy = delivered_on < LAPTOP_RULE_CHANGE                    # policy-updates
        days = LEGACY_OPENED_COMPUTER_DAYS if legacy else OPENED_COMPUTER_DAYS
        rules, holiday_ok = ["OPENED_COMPUTER_LEGACY_30" if legacy else "OPENED_COMPUTER_15_DAYS"], False
    elif facts.plus:
        days, rules = PLUS_WINDOW_DAYS, ["PLUS_60_DAYS"]              # kitebox-plus
    else:
        days, rules = STANDARD_WINDOW_DAYS, ["STANDARD_30_DAYS"]      # returns-us, returns-eu
    deadline = delivered_on + timedelta(days=days)
    in_holiday = HOLIDAY_FIRST_DELIVERY <= delivered_on <= HOLIDAY_LAST_DELIVERY
    if holiday_ok and in_holiday and HOLIDAY_DEADLINE > deadline:     # holiday-returns-2026
        days, deadline, rules = (HOLIDAY_DEADLINE - delivered_on).days, HOLIDAY_DEADLINE, rules + ["HOLIDAY_2026"]
    return days, deadline, rules


def _reason_decision(facts: OrderFacts, item: OrderItem, reason: Reason, delivered: datetime,
                     today: date, now: datetime) -> ReturnDecision | None:
    """Decisions that come from the reason alone (damaged-or-wrong-item); None for the normal path."""
    zero = {"restocking_fee": D("0"), "return_shipping_fee": D("0"), "currency": facts.order.currency}
    if reason == Reason.DAMAGED_IN_TRANSIT:
        in_time = now <= delivered + timedelta(hours=DAMAGE_REPORT_HOURS)
        return ReturnDecision(eligible=in_time, deadline=(delivered + timedelta(hours=DAMAGE_REPORT_HOURS)).date(),
                              window_days=2, rule_ids=["DAMAGE_REPORT_48H" if in_time else "DAMAGE_REPORT_LATE"],
                              **zero)
    if reason == Reason.WRONG_ITEM:
        deadline = delivered.date() + timedelta(days=WRONG_ITEM_DAYS)
        return ReturnDecision(eligible=today <= deadline, deadline=deadline, window_days=WRONG_ITEM_DAYS,
                              rule_ids=["WRONG_ITEM_30_DAYS"], **zero)
    return None


def _return_fees(facts: OrderFacts, item: OrderItem, opened: bool | None, reason: Reason | None
                 ) -> tuple[Decimal | None, Decimal | None]:
    """(restocking rate, return shipping fee); None marks a fee that depends on the missing reason."""
    restock_applies = (facts.region == Region.US and _is_computer(item) and item.condition == Condition.NEW
                       and opened is not False)           # returns-us; renewed-and-open-box: never on Renewed
    if not restock_applies:
        rate = D("0")
    elif reason is None:
        rate = None
    else:
        rate = D("0") if reason in OUR_MISTAKE else RESTOCKING_RATE   # damaged-or-wrong-item: never a fee
    if reason in OUR_MISTAKE or facts.plus:               # returns-us/eu: free when it is our mistake; Plus never pays
        return rate, D("0")
    return rate, None if reason is None else RETURN_SHIPPING_FEE[facts.region]


def _line_net(facts: OrderFacts, item: OrderItem) -> Decimal:
    index = facts.order.items.index(item)
    return item.line_total - line_discounts(facts.order)[index]


def return_eligibility(facts: OrderFacts, item: OrderItem, opened: bool | None = None,
                       reason: Reason | None = None, today: date = COURSE_TODAY,
                       now: datetime = COURSE_NOW) -> ReturnDecision:
    """Decide whether ``item`` can be returned today, with deadline, fees and missing facts."""
    currency = facts.order.currency
    blocked = _blocker(facts, item)
    if blocked:
        return ReturnDecision(eligible=False, currency=currency, rule_ids=[blocked])
    delivered = facts.delivered_at(item)
    if delivered is None:
        return ReturnDecision(eligible=False, currency=currency, rule_ids=["NOT_DELIVERED"],
                              notes=["cancel the order or refuse the delivery instead (cancel-or-change-order)"])
    by_reason = _reason_decision(facts, item, reason, delivered, today, now) if reason else None
    if by_reason is not None:
        return by_reason
    return _normal_decision(facts, item, delivered.date(), opened, reason, today)


def _opened_gate(facts: OrderFacts, item: OrderItem, opened: bool | None,
                 reason: Reason | None) -> tuple[bool | None, list[str], list[NeedInfo]]:
    """Does 'opened' (and for earbuds, 'defective') decide the outcome, and do we know it yet?"""
    us_earbuds = item.category == "earbuds" and facts.region == Region.US
    if not _opened_matters(facts, item) or (us_earbuds and reason == Reason.DEFECTIVE):
        return True, [], []
    if opened is None:
        return None, [], [NeedInfo.OPENED]
    if us_earbuds and opened:                              # returns-us: opened earbuds only if defective
        if reason is None:
            return None, [], [NeedInfo.REASON]
        return False, ["US_EARBUDS_UNOPENED_ONLY"], []
    return True, [], []


def _normal_decision(facts: OrderFacts, item: OrderItem, delivered_on: date, opened: bool | None,
                     reason: Reason | None, today: date) -> ReturnDecision:
    currency = facts.order.currency
    days, deadline, rules = _window(facts, item, delivered_on, False if opened is None else opened)
    if today > deadline:   # unopened is the most generous window, so late here means late either way
        return ReturnDecision(eligible=False, deadline=deadline, window_days=days, currency=currency,
                              rule_ids=rules + ["WINDOW_EXPIRED"])
    eligible, extra, needs = _opened_gate(facts, item, opened, reason)
    if eligible is False:
        return ReturnDecision(eligible=False, deadline=deadline, window_days=days, currency=currency,
                              rule_ids=rules + extra)
    if NeedInfo.OPENED in needs:
        return ReturnDecision(eligible=None, currency=currency, needs_info=needs)
    rate, ship_fee = _return_fees(facts, item, opened, reason)
    if (rate is None or ship_fee is None) and NeedInfo.REASON not in needs:
        needs.append(NeedInfo.REASON)
    fee = None if rate is None else money(_line_net(facts, item) * rate)
    return ReturnDecision(eligible=eligible if eligible is None else True, deadline=deadline, window_days=days,
                          restocking_rate=rate or D("0"), restocking_fee=fee, return_shipping_fee=ship_fee,
                          currency=currency, rule_ids=rules, needs_info=needs)


# --- refund amounts -----------------------------------------------------------------------------


class RefundBreakdown(BaseModel):
    """What a refund would be and why. ``total`` is None until every needed fact is known."""

    eligible: bool | None
    currency: str
    item_total: Decimal = D("0")
    discount_share: Decimal = D("0")
    minimum_spend_adjustment: Decimal = D("0")
    tax_refund: Decimal = D("0")
    restocking_fee: Decimal = D("0")
    return_shipping_fee: Decimal = D("0")
    shipping_refund: Decimal = D("0")
    total: Decimal | None = None
    destination: str = ""
    rule_ids: list[str] = Field(default_factory=list)
    needs_info: list[NeedInfo] = Field(default_factory=list)
    escalate: str | None = None
    notes: list[str] = Field(default_factory=list)


def refund_destination(payment_method: str) -> str:
    """Where a refund goes (refunds: original payment method; gift cards come back as gift cards)."""
    if payment_method == "gift_card":
        return "new Kitebox gift card, immediately"
    if payment_method == "splitpay":
        return "SplitPay plan adjusted within 3 business days"
    return "original payment method"


def _pick_lines(facts: OrderFacts, lines: Sequence[LineRef]) -> list[tuple[OrderItem, int]]:
    by_sku = {item.sku: item for item in facts.order.items}
    picked = []
    for ref in lines:
        if ref.sku not in by_sku:
            raise ValueError(f"{ref.sku} is not part of order {facts.order.id}")
        picked.append((by_sku[ref.sku], ref.qty))
    return picked


def _synthetic(facts: OrderFacts) -> ReturnDecision:
    """Lost or not-received parcels have no return step, so no return fee or window applies."""
    return ReturnDecision(eligible=True, currency=facts.order.currency, restocking_fee=D("0"),
                          return_shipping_fee=D("0"), rule_ids=["NO_RETURN_NEEDED"])


def _remaining_qty(facts: OrderFacts, item: OrderItem) -> int:
    """Units of a line not yet returned and not yet covered by a live refund request."""
    return item.qty - facts.returned_qty(item.sku) - facts.requested_qty(item.sku)


def _line_decisions(facts: OrderFacts, picked: list[tuple[OrderItem, int]], reason: Reason | None,
                    opened: bool | None, today: date, now: datetime) -> list[ReturnDecision]:
    decisions = []
    for item, qty in picked:
        if qty > _remaining_qty(facts, item):
            decisions.append(ReturnDecision(eligible=False, currency=facts.order.currency,
                                            rule_ids=["QUANTITY_EXCEEDS_REMAINING"]))
        elif reason in (Reason.LOST_PACKAGE, Reason.NOT_RECEIVED):
            decisions.append(_synthetic(facts))
        else:
            decisions.append(return_eligibility(facts, item, opened, reason, today, now))
    return decisions


def _gate(facts: OrderFacts, decisions: list[ReturnDecision]) -> RefundBreakdown | None:
    """A breakdown without a total when any line is blocked or still needs a fact; else None."""
    rules = [r for d in decisions for r in d.rule_ids]
    needs = list(dict.fromkeys(n for d in decisions for n in d.needs_info))
    base = {"currency": facts.order.currency, "rule_ids": rules, "needs_info": needs}
    if any(d.eligible is False for d in decisions):
        return RefundBreakdown(eligible=False, **base)
    if needs or any(d.eligible is None for d in decisions):
        return RefundBreakdown(eligible=None, **base)
    return None


def _shipping_refund(facts: OrderFacts, picked: list[tuple[OrderItem, int]], reason: Reason | None,
                     today: date) -> tuple[Decimal, str | None, list[str]]:
    """(amount, escalation text, rule ids) for the original shipping cost."""
    order = facts.order
    whole = not facts.returns and all(qty == item.qty for item, qty in picked) and len(picked) == len(order.items)
    if order.shipping_cost == 0:
        return D("0"), None, []
    if reason in OUR_MISTAKE:                               # refunds, damaged-or-wrong-item
        if whole:
            return order.shipping_cost, None, ["SHIPPING_REFUND_OUR_MISTAKE"]
        return D("0"), "partial return of our mistake: the articles do not say if shipping is refunded", []
    if facts.region == Region.EU and whole and _all_within_withdrawal(facts, picked, today):
        standard = standard_shipping_cost(Region.EU, order.subtotal - order.discount)   # returns-eu
        return min(order.shipping_cost, standard), None, ["EU_WITHDRAWAL_STANDARD_SHIPPING"]
    return D("0"), None, []


def _all_within_withdrawal(facts: OrderFacts, picked: list[tuple[OrderItem, int]], today: date) -> bool:
    for item, _ in picked:
        delivered = facts.delivered_at(item)
        if delivered is None or today > delivered.date() + timedelta(days=EU_WITHDRAWAL_DAYS):
            return False
    return True


def refund_amount(facts: OrderFacts, lines: Sequence[LineRef], reason: Reason | None,
                  opened: bool | None = None, today: date = COURSE_TODAY,
                  now: datetime = COURSE_NOW) -> RefundBreakdown:
    """The refund for returning ``lines`` of an order, or what is missing to know it.

    Price paid, plus the sales tax paid on the returned units (refunds), minus the returned units' share of the order discount (and the whole discount
    when the rest of the order no longer meets the promo minimum), minus restocking fee and
    return shipping fee, plus the original shipping cost only when it is our mistake.
    """
    if reason == Reason.PRICE_ADJUSTMENT:
        raise ValueError("price adjustments are computed by price_adjustment()")
    picked = _pick_lines(facts, lines)
    decisions = _line_decisions(facts, picked, reason, opened, today, now)
    gated = _gate(facts, decisions)
    if gated is not None:
        return gated
    return _price_refund(facts, picked, decisions, reason, today)


def _price_refund(facts: OrderFacts, picked: list[tuple[OrderItem, int]], decisions: list[ReturnDecision],
                  reason: Reason | None, today: date) -> RefundBreakdown:
    order = facts.order
    now_lines = [LineRef(sku=i.sku, qty=q) for i, q in picked]
    prior = [line for r in facts.returns if r.status != "rejected" for line in r.items]
    before, after = discount_clawback(order, prior), discount_clawback(order, prior + now_lines)
    share, _ = _returned_totals(order, now_lines)
    deduction = sum(after, D("0")) - sum(before, D("0"))
    item_total = sum((i.unit_price * q for i, q in picked), D("0"))
    restocking = _restocking_total(facts, picked, decisions)
    tax = _tax_refund(order, now_lines)
    ship_fee = max((d.return_shipping_fee or D("0") for d in decisions), default=D("0"))
    refund_ship, escalate, ship_rules = _shipping_refund(facts, picked, reason, today)
    total = max(D("0"), item_total + tax - deduction - restocking - ship_fee + refund_ship)
    rules = list(dict.fromkeys([r for d in decisions for r in d.rule_ids] + ship_rules))
    if deduction > share:
        rules.append("PROMO_MINIMUM_NOT_MET")                  # promo-codes
    return RefundBreakdown(
        eligible=True, currency=order.currency, item_total=item_total, discount_share=share,
        minimum_spend_adjustment=deduction - share, tax_refund=tax, restocking_fee=restocking, return_shipping_fee=ship_fee,
        shipping_refund=refund_ship, total=money(total), destination=refund_destination(order.payment_method),
        rule_ids=rules, escalate=escalate, notes=_refund_notes(order, restocking))


def line_taxes(order: Order) -> list[Decimal]:
    """The sales tax each line carried: the order's tax split by price after the line's discount share."""
    discounts = line_discounts(order)
    weights = [D("0") if i.category == "gift_card" else i.line_total - d for i, d in zip(order.items, discounts, strict=True)]
    if order.tax == 0 or sum(weights, D("0")) <= 0:
        return [D("0")] * len(order.items)
    active = [n for n, w in enumerate(weights) if w > 0]
    shares = dict(zip(active, _allocate(order.tax, [weights[n] for n in active]), strict=True))
    return [shares.get(n, D("0")) for n in range(len(order.items))]


def _tax_refund(order: Order, returned: Sequence[LineRef]) -> Decimal:
    """Sales tax paid on the returned units (refunds: refunded with the item). EU orders carry none."""
    qty: dict[str, int] = {}
    for ref in returned:
        qty[ref.sku] = qty.get(ref.sku, 0) + ref.qty
    return sum((money(tax * min(qty.get(i.sku, 0), i.qty) / i.qty)
                for i, tax in zip(order.items, line_taxes(order), strict=True)), D("0"))


def _restocking_total(facts: OrderFacts, picked: list[tuple[OrderItem, int]],
                      decisions: list[ReturnDecision]) -> Decimal:
    total = D("0")
    discounts = line_discounts(facts.order)
    for (item, qty), decision in zip(picked, decisions, strict=True):
        if decision.restocking_rate:
            net = item.unit_price * qty - money(discounts[facts.order.items.index(item)] * qty / item.qty)
            total += money(net * decision.restocking_rate)
    return total


def _refund_notes(order: Order, restocking: Decimal) -> list[str]:
    notes = []
    if restocking > 0 and order.discount > 0:
        notes.append("restocking fee taken on the price paid after the discount share (the articles do not say)")
    return notes


# --- price adjustment ---------------------------------------------------------------------------


class PriceAdjustmentDecision(BaseModel):
    eligible: bool
    currency: str
    paid_price: Decimal
    current_price: Decimal | None = None
    amount: Decimal = D("0")
    deadline: date | None = None
    rule_ids: list[str] = Field(default_factory=list)


def price_adjustment(facts: OrderFacts, item: OrderItem, current: PricePoint | None,
                     today: date = COURSE_TODAY) -> PriceAdjustmentDecision:
    """Refund of the difference when the list price dropped (price-adjustment-and-match).

    ``current`` is the price row in force today (repository.price_on). One adjustment per item.
    """
    region, order = facts.region, facts.order
    delivered = facts.delivered_at(item)
    base = {"currency": order.currency, "paid_price": item.unit_price,
            "current_price": current.price(region) if current else None}
    deadline = delivered.date() + timedelta(days=PRICE_ADJUSTMENT_DAYS) if delivered else None
    refusal = _adjustment_refusal(facts, item, current, delivered, today)
    if refusal:
        return PriceAdjustmentDecision(eligible=False, deadline=deadline, rule_ids=[refusal], **base)
    drop = item.unit_price - current.price(region)
    return PriceAdjustmentDecision(eligible=True, amount=money(drop * item.qty), deadline=deadline,
                                   rule_ids=["PRICE_ADJUSTMENT_14_DAYS"], **base)


def _adjustment_refusal(facts: OrderFacts, item: OrderItem, current: PricePoint | None,
                        delivered: datetime | None, today: date) -> str | None:
    if delivered is None:
        return "NOT_DELIVERED"
    if item.condition != Condition.NEW:
        return "NOT_ELIGIBLE_RENEWED_OR_OPEN_BOX"          # price-adjustment, renewed-and-open-box
    if item.final_sale:
        return "NOT_ELIGIBLE_CLEARANCE"                     # the only clearance product is Final Sale
    if today > delivered.date() + timedelta(days=PRICE_ADJUSTMENT_DAYS):
        return "ADJUSTMENT_WINDOW_EXPIRED"
    if facts.requested_qty(item.sku, adjustment=True) > 0:
        return "ALREADY_ADJUSTED"                           # one adjustment per item
    if current is None or current.price(facts.region) >= item.unit_price:
        return "NO_PRICE_DROP"
    return "NOT_ELIGIBLE_FLASH_DEAL" if current.flash_deal else None


# --- delivery problems -----------------------------------------------------------------------------


class DeliveryClaim(StrEnum):
    WAIT = "wait"                          # still inside the 48-hour wait
    OPEN_INVESTIGATION = "open_investigation"
    TOO_LATE = "too_late"


def delivered_not_received(delivered_at: datetime, now: datetime = COURSE_NOW) -> tuple[DeliveryClaim, str]:
    """Tracking says delivered, the customer has nothing (delivery-problems)."""
    if now < delivered_at + timedelta(hours=NOT_RECEIVED_WAIT_HOURS):
        return DeliveryClaim.WAIT, "WAIT_48_HOURS"
    if now.date() <= delivered_at.date() + timedelta(days=NOT_RECEIVED_CLAIM_DAYS):
        return DeliveryClaim.OPEN_INVESTIGATION, "INVESTIGATION_WITHIN_14_DAYS"
    return DeliveryClaim.TOO_LATE, "CLAIM_WINDOW_EXPIRED"


class StuckDecision(BaseModel):
    stuck: bool
    business_days_without_scan: int
    threshold: int
    rule_ids: list[str]


def stuck_package(shipment: Shipment, shipping_method: str, region: Region,
                  today: date = COURSE_TODAY) -> StuckDecision:
    """A package with no tracking change for 7 (Standard) or 3 (Express, Next Day) business days is lost."""
    threshold = STUCK_BUSINESS_DAYS[shipping_method]
    last = shipment.last_scan_at or shipment.shipped_at
    if shipment.delivered_at is not None or last is None:
        return StuckDecision(stuck=False, business_days_without_scan=0, threshold=threshold,
                             rule_ids=["ALREADY_DELIVERED" if shipment.delivered_at else "NOT_SHIPPED"])
    quiet = business_days_between(last.date(), today, region)
    return StuckDecision(stuck=quiet >= threshold, business_days_without_scan=quiet, threshold=threshold,
                         rule_ids=["STUCK_PACKAGE" if quiet >= threshold else "NOT_STUCK_YET"])


# --- shipping cost, refund timing, cancellation -------------------------------------------------------


def standard_shipping_cost(region: Region, product_total_after_discounts: Decimal) -> Decimal:
    """Free Standard from $35 / EUR 40 of product total after discounts, before tax (shipping-us, shipping-eu)."""
    return D("0") if product_total_after_discounts >= FREE_STANDARD_FROM[region] else STANDARD_FEE[region]


def shipping_cost(region: Region, method: str, product_total_after_discounts: Decimal, plus: bool) -> Decimal:
    """What checkout charges for shipping (shipping-us, shipping-eu, kitebox-plus: free Express)."""
    if method == "standard":
        return standard_shipping_cost(region, product_total_after_discounts)
    if method == "express":
        return D("0") if plus else EXPRESS_FEE[region]
    if method == "next_day" and region == Region.US:
        return NEXT_DAY_FEE_US
    raise ValueError(f"{method} is not offered in {region}")


REFUND_BUSINESS_DAYS = {"card": (5, 10), "paypal": (3, 5), "apple_pay": (3, 5), "google_pay": (3, 5),
                        "gift_card": (0, 0), "splitpay": (0, 3)}  # refunds: how long the money takes


def refund_arrival(refund: Refund, region: Region, payment_method: str) -> tuple[date, date]:
    """(earliest, latest) date the money should show up (refunds)."""
    low, high = REFUND_BUSINESS_DAYS[payment_method]
    issued = refund.issued_at.date()
    return add_business_days(issued, low, region), add_business_days(issued, high, region)


def cancellation_options(order: Order) -> list[str]:
    """What the customer can still do about an order that has not been delivered (cancel-or-change-order)."""
    if order.status in {"placed", "payment_authorized", "backordered", "preorder"}:
        return ["cancel_order"]
    if order.status in {"packed", "shipped", "out_for_delivery"}:
        return ["refuse_delivery", "return_after_delivery"]
    return []


# --- orders that never reached the customer (cancel-or-change-order, delivery-problems, refunds) ---------


class UndeliveredRefund(BaseModel):
    eligible: bool
    amount: Decimal = D("0")
    currency: str
    rule_ids: list[str] = Field(default_factory=list)


def undelivered_order_refund(order: Order, outcome: str) -> UndeliveredRefund:
    """Refund when the package came back to us: ``refused`` or ``uncollected``.

    A refused delivery of an order that could no longer be cancelled is refunded in full, shipping
    included. A package nobody collected is refunded minus the original shipping cost.
    """
    base = {"currency": order.currency}
    if outcome == "refused":
        if order.status not in {"packed", "shipped", "out_for_delivery"}:
            return UndeliveredRefund(eligible=False, rule_ids=["REFUSAL_NOT_APPLICABLE"], **base)
        return UndeliveredRefund(eligible=True, amount=order.total, rule_ids=["REFUSED_DELIVERY_FULL_REFUND"], **base)
    if outcome == "uncollected":
        return UndeliveredRefund(eligible=True, amount=max(D("0"), order.total - order.shipping_cost),
                                 rule_ids=["UNCOLLECTED_MINUS_SHIPPING"], **base)
    raise ValueError(f"unknown outcome {outcome}")
