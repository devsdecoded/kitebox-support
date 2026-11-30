"""Seeded background customers and orders: the crowd around the hand-designed scenarios.

They are random but reproducible (fixed seed) and valid: SKUs exist and were on sale,
shipping methods are ones the product can use, promos meet their minimum spend, and every
return in the data was one the policy engine would have accepted on the day it was made.
Background customers never appear in a scenario, so an eval that looks at "this customer's
orders" sees only the orders it was designed around.
"""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from kitebox.clock import COURSE_NOW, COURSE_TODAY
from kitebox.policy import OrderFacts, add_business_days, refund_amount, return_eligibility
from kitebox.store.catalog import Product
from kitebox.store.models import Customer, LineRef, Reason, Refund, Region, ReturnRecord, Shipment
from kitebox.store.seeding.assemble import OrderAssembler, OrderBundle
from kitebox.store.seeding.names import NamePool
from kitebox.store.seeding.specs import ItemSpec, OrderSpec, PackageSpec

SEED = 20261120
FIRST_DAY = date(2026, 6, 1)
EU_COUNTRY_CHOICES = ("DE", "FR", "NL", "ES", "IT", "IE", "AT", "BE", "SE")
TRANSIT_BUSINESS_DAYS = {  # shipping-us, shipping-eu (low, high)
    (Region.US, "standard"): (3, 7), (Region.US, "express"): (1, 3), (Region.US, "next_day"): (1, 1),
    (Region.EU, "standard"): (2, 5), (Region.EU, "express"): (1, 2)}


def make_customers(rng: random.Random, count: int, start_id: int = 2001) -> list[Customer]:
    names = NamePool(rng)
    customers = []
    for number in range(start_id, start_id + count):
        region = Region.US if rng.random() < 0.65 else Region.EU
        name, email = names.person()
        plus = rng.random() < 0.25
        since = date(2026, 1, 1) + timedelta(days=rng.randrange(0, 150)) if plus else None
        customers.append(Customer(id=f"C-{number}", name=name, email=email, region=region,
                                  country="US" if region == Region.US else rng.choice(EU_COUNTRY_CHOICES),
                                  plus_member=plus, plus_since=since, student=False))
    return customers


class BackgroundOrders:
    """Generates order bundles; one instance per build so the random stream is reproducible."""

    def __init__(self, rng: random.Random, assembler: OrderAssembler, catalog: dict[str, Product],
                 customers: list[Customer]) -> None:
        self._rng, self._asm, self._customers = rng, assembler, customers
        self._sellable = [p for p in catalog.values() if not p.preorder]
        self._preorder = [p for p in catalog.values() if p.preorder]
        self._rma = 500001

    def generate(self, count: int, first_number: int = 200001) -> list[OrderBundle]:
        bundles = [self._one(first_number + n) for n in range(count)]
        return sorted(bundles, key=lambda b: b.order.placed_at)

    def _placed_at(self) -> datetime:
        days = (COURSE_TODAY - FIRST_DAY).days
        day = FIRST_DAY + timedelta(days=self._rng.randrange(0, days))
        return datetime.combine(day, time(self._rng.randrange(6, 22), self._rng.randrange(60)))

    def _pick_items(self, placed: datetime, region: Region) -> list[ItemSpec]:
        rng = self._rng
        if rng.random() < 0.03 and placed.date() >= date(2026, 10, 15):
            return [ItemSpec(sku=self._preorder[0].sku)]
        options = [p for p in self._sellable if p.released <= placed.date()]
        picks = rng.sample(options, rng.choice([1, 1, 1, 2, 2, 3]))
        specs = [ItemSpec(sku=p.sku, qty=rng.choice([1, 1, 1, 1, 2, 3])) for p in picks]
        if rng.random() < 0.04:
            specs.append(ItemSpec(sku=rng.choice(["GC-25", "GC-50", "GC-100"])))
        return specs

    def _method(self, region: Region, specs: list[ItemSpec], catalog_by_sku: dict[str, Product]) -> str:
        roll = self._rng.random()
        ground_only = any(catalog_by_sku[s.sku].battery_wh and catalog_by_sku[s.sku].battery_wh > 100
                          or s.sku == "ARC-32U" for s in specs if s.sku in catalog_by_sku)
        if ground_only or roll < 0.70:
            return "standard"
        if region == Region.US and roll > 0.92:
            return "next_day"
        return "express"

    def _one(self, number: int) -> OrderBundle:
        rng = self._rng
        customer = rng.choice(self._customers)
        placed = self._placed_at()
        specs = self._pick_items(placed, customer.region)
        method = self._method(customer.region, specs, self._asm.catalog)
        preorder = specs[0].sku in {p.sku for p in self._preorder}
        promo = self._maybe_promo(customer, specs, placed)
        payment = rng.choices(["card", "paypal", "apple_pay", "google_pay", "gift_card"], weights=[10, 3, 3, 3, 1])[0]
        spec = OrderSpec(id=f"KB-{number}", edge="background", customer=customer.id, placed=placed,
                         status="preorder" if preorder else "placed", method=method, payment=payment,
                         promo=promo, items=specs)
        bundle = self._asm.build(spec, customer)
        order = bundle.order
        if order.total >= 50 and order.total <= 1500 and rng.random() < 0.10 and payment != "gift_card":
            order = order.model_copy(update={"payment_method": "splitpay"})
        bundle.order = order
        if not preorder:
            self._fulfil(bundle, customer)
        return bundle

    def _maybe_promo(self, customer: Customer, specs: list[ItemSpec], placed: datetime) -> str | None:
        if self._rng.random() > 0.15:
            return None
        lines = self._asm.lines(specs, placed, customer.region)
        total = sum((i.line_total for i in lines if i.category != "gift_card"), Decimal(0))
        flash = any(self._asm._prices.point_on(i.sku, placed.date()).flash_deal for i in lines
                    if self._asm._prices.point_on(i.sku, placed.date()))
        if total < 100 or flash or any(i.category == "gift_card" for i in lines):
            return None
        return "SAVE20" if customer.region == Region.US else "EUSAVE15"

    def _fulfil(self, bundle: OrderBundle, customer: Customer) -> None:
        rng, order = self._rng, bundle.order
        if rng.random() < 0.04:
            bundle.order = order.model_copy(update={"status": "cancelled"})
            return
        region = order.region
        shipped_day = add_business_days(order.placed_at.date(), rng.choice([0, 1, 1]), region)
        shipped = datetime.combine(shipped_day, time(rng.randrange(9, 17), rng.randrange(60)))
        low, high = TRANSIT_BUSINESS_DAYS[(region, order.shipping_method)]
        delivered_day = add_business_days(shipped_day, rng.randint(low, high), region)
        delivered = datetime.combine(delivered_day, time(rng.randrange(9, 19), rng.randrange(60)))
        self._set_status(bundle, shipped, delivered)
        if bundle.order.status == "delivered":
            self._maybe_return(bundle, customer)

    def _set_status(self, bundle: OrderBundle, shipped: datetime, delivered: datetime) -> None:
        order = bundle.order
        if shipped > COURSE_NOW:
            hours = (COURSE_NOW - order.placed_at).total_seconds() / 3600
            status = "packed" if hours > 1 else "payment_authorized"
            bundle.order = order.model_copy(update={"status": status})
            return
        done = delivered <= COURSE_NOW
        status = "delivered" if done else ("out_for_delivery" if delivered.date() == COURSE_TODAY else "shipped")
        scan = delivered if done else max(shipped, COURSE_NOW - timedelta(hours=self._rng.randrange(2, 30)))
        parcel = PackageSpec(package=1, shipped=shipped, delivered=delivered if done else None, last_scan=scan,
                             status="delivered" if done else ("out_for_delivery" if status == "out_for_delivery"
                                                              else "in_transit"))
        bundle.order = order.model_copy(update={"status": status})
        bundle.shipments = [self._asm.shipment(bundle.order, parcel, 0)]

    def _maybe_return(self, bundle: OrderBundle, customer: Customer) -> None:
        rng = self._rng
        if rng.random() > 0.10:
            return
        order = bundle.order
        item = rng.choice([i for i in order.items if i.category != "gift_card"] or order.items)
        reason = rng.choices([Reason.CHANGE_OF_MIND, Reason.DEFECTIVE, Reason.WRONG_ITEM],
                             weights=[0.65, 0.28, 0.07])[0]
        delivered = bundle.shipments[0].delivered_at
        created = delivered.date() + timedelta(days=rng.randrange(1, 12))
        if created >= COURSE_TODAY:
            return
        facts = OrderFacts(customer=customer, order=order, shipments=bundle.shipments)
        opened = rng.random() < 0.5
        when = datetime.combine(created, time(10))
        decision = return_eligibility(facts, item, opened, reason, created, when)
        if decision.eligible is not True or decision.needs_info:
            return
        refund = refund_amount(facts, [LineRef(sku=item.sku, qty=item.qty)], reason, opened, created, when)
        if refund.total and refund.total > 0:
            self._record_return(bundle, item.sku, item.qty, reason, created, refund.total)

    def _record_return(self, bundle: OrderBundle, sku: str, qty: int, reason: Reason, created: date,
                       amount: Decimal) -> None:
        order, rng = bundle.order, self._rng
        rma = f"RMA-{self._rma}"
        self._rma += 1
        age = (COURSE_TODAY - created).days
        status = "refunded" if age >= 12 else "received" if age >= 7 else "in_transit" if age >= 3 else "started"
        bundle.returns = [ReturnRecord(rma=rma, order_id=order.id, items=[LineRef(sku=sku, qty=qty)],
                                       reason=reason, status=status, created_at=datetime.combine(created, time(10)))]
        whole = len(order.items) == 1 and order.items[0].qty == qty
        if status == "refunded":
            issued = datetime.combine(created + timedelta(days=rng.randint(7, 10)), time(14))
            bundle.refunds = [Refund(id=f"RF-{rma[4:]}", order_id=order.id, rma=rma, amount=amount,
                                     method=order.payment_method, issued_at=min(issued, COURSE_NOW))]
        status_map = {"refunded": "refunded" if whole else "partially_refunded", "received": "returned"}
        bundle.order = order.model_copy(update={"status": status_map.get(status, "return_started")})
