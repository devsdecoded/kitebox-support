"""Turn an order spec into the rows of an order: lines, totals, parcels, returns and refunds."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from kitebox.clock import COURSE_NOW
from kitebox.policy import PROMOS, money, shipping_cost
from kitebox.store.catalog import GIFT_CARD_PREFIX, Product, gift_card
from kitebox.store.models import (
    EU_COUNTRIES,
    Customer,
    Order,
    OrderItem,
    Refund,
    Region,
    ReturnRecord,
    Shipment,
)
from kitebox.store.seeding.prices import PriceBook
from kitebox.store.seeding.specs import ItemSpec, OrderSpec, PackageSpec

US_TAX_RATE = Decimal("0.07")   # one flat sales tax; EU prices already include VAT (terms-of-sale 3.1)
CARRIERS = ("ParcelPoint", "SwiftShip")


@dataclass
class OrderBundle:
    """Everything one order contributes to the database."""

    order: Order
    shipments: list[Shipment] = field(default_factory=list)
    returns: list[ReturnRecord] = field(default_factory=list)
    refunds: list[Refund] = field(default_factory=list)


class OrderAssembler:
    """Builds consistent orders: catalog prices on the order date, policy-correct totals."""

    def __init__(self, catalog: dict[str, Product], prices: PriceBook) -> None:
        self._catalog, self._prices = catalog, prices

    @property
    def catalog(self) -> dict[str, Product]:
        return self._catalog

    def product(self, sku: str, region: Region) -> Product:
        if sku.startswith(GIFT_CARD_PREFIX):
            return gift_card(sku, region)
        return self._catalog[sku]

    def lines(self, specs: list[ItemSpec], placed: datetime, region: Region) -> list[OrderItem]:
        lines = []
        for spec in specs:
            product = self.product(spec.sku, region)
            price = spec.price
            if price is None:
                price = self._prices.price_on(spec.sku, placed.date(), region) or product.price(region)
            lines.append(OrderItem(sku=product.sku, name=product.name, brand=product.brand,
                                   category=product.category, qty=spec.qty, unit_price=price,
                                   final_sale=product.final_sale, condition=product.condition,
                                   package=spec.package))
        return lines

    def build(self, spec: OrderSpec, customer: Customer) -> OrderBundle:
        country = spec.country or customer.country
        region = Region.EU if country in EU_COUNTRIES else Region.US
        lines = self.lines(spec.items, spec.placed, region)
        order = self.price_order(spec, customer, region, country, lines)
        return OrderBundle(order=order, shipments=self.shipments(spec, order),
                           returns=self.returns(spec), refunds=self.refunds(spec))

    def price_order(self, spec: OrderSpec, customer: Customer, region: Region, country: str,
                    lines: list[OrderItem]) -> Order:
        draft = Order(id=spec.id, customer_id=customer.id, placed_at=spec.placed, status=spec.status,
                      shipping_method=spec.method, ship_country=country, subtotal=0, discount=0,
                      promo_code=spec.promo, shipping_cost=0, tax=0, total=0,
                      currency="USD" if region == Region.US else "EUR", payment_method=spec.payment, items=lines)
        subtotal = sum((i.line_total for i in lines), Decimal(0))
        discount = self.discount(draft, customer, subtotal)
        plus = customer.had_plus_on(spec.placed.date())
        shipping = shipping_cost(region, spec.method, subtotal - discount, plus)
        taxable = sum((i.line_total for i in lines if i.category != "gift_card"), Decimal(0)) - discount
        tax = money(taxable * US_TAX_RATE) if region == Region.US else Decimal(0)
        return draft.model_copy(update={"subtotal": subtotal, "discount": discount, "shipping_cost": shipping,
                                        "tax": tax, "total": money(subtotal - discount + shipping + tax)})

    @staticmethod
    def discount(draft: Order, customer: Customer, subtotal: Decimal) -> Decimal:
        """A promo takes its amount off when the minimum spend is met; otherwise students get 10% off Kite."""
        if draft.promo_code:
            promo = PROMOS[draft.promo_code]
            if promo.region != draft.region or subtotal < promo.min_spend:
                raise ValueError(f"{draft.id}: code {promo.code} does not apply")
            return promo.amount_off
        if not customer.student:
            return Decimal(0)
        return money(sum((i.line_total for i in draft.items if i.brand == "Kite"), Decimal(0)) * Decimal("0.10"))

    def shipments(self, spec: OrderSpec, order: Order) -> list[Shipment]:
        return [self.shipment(order, package, index) for index, package in enumerate(spec.packages)]

    @staticmethod
    def shipment(order: Order, package: PackageSpec, index: int) -> Shipment:
        digest = hashlib.sha1(f"{order.id}-{package.package}".encode()).hexdigest()
        carrier = package.carrier or CARRIERS[int(digest[0], 16) % 2]
        prefix = "PP" if carrier == "ParcelPoint" else "SS"
        tracking = prefix + str(int(digest[:12], 16))[:10].ljust(10, "0")
        last_scan = package.last_scan or package.delivered or package.shipped
        status = package.status or ("delivered" if package.delivered else "in_transit")
        return Shipment(order_id=order.id, package=package.package, carrier=carrier, tracking=tracking,
                        shipped_at=package.shipped, delivered_at=package.delivered, last_scan_at=last_scan,
                        status=status)

    @staticmethod
    def returns(spec: OrderSpec) -> list[ReturnRecord]:
        return [ReturnRecord(rma=r.rma, order_id=spec.id, items=r.items, reason=r.reason, status=r.status,
                             created_at=datetime.combine(r.created, datetime.min.time().replace(hour=10)))
                for r in spec.returns]

    @staticmethod
    def refunds(spec: OrderSpec) -> list[Refund]:
        return [Refund(id=r.id, order_id=spec.id, rma=r.rma, amount=r.amount, method=r.method, issued_at=r.issued)
                for r in spec.refunds]


def check_not_future(bundle: OrderBundle) -> None:
    """Seed data must not describe events after the course 'now'."""
    stamps = [s.delivered_at or s.shipped_at for s in bundle.shipments if (s.delivered_at or s.shipped_at)]
    if bundle.order.placed_at > COURSE_NOW or any(t > COURSE_NOW for t in stamps):
        raise ValueError(f"{bundle.order.id}: has events after the course date")
