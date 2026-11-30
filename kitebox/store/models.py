"""Pydantic models for the rows of the store database.

Tools and the policy engine pass these around instead of raw dicts or sqlite rows, so a
renamed column fails at validation time and the model never sees a float for money.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator


def to_money(value: Any) -> Decimal:
    """Convert a number or text to Decimal with two places (going through str avoids float noise)."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


Money = Annotated[Decimal, BeforeValidator(to_money)]

EU_COUNTRIES = frozenset({"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU",
                          "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"})


class Region(StrEnum):
    US = "us"
    EU = "eu"


class Reason(StrEnum):
    """Why a customer wants money back; the first four are return reasons."""

    CHANGE_OF_MIND = "change_of_mind"
    DEFECTIVE = "defective"
    DAMAGED_IN_TRANSIT = "damaged_in_transit"
    WRONG_ITEM = "wrong_item"
    PRICE_ADJUSTMENT = "price_adjustment"
    LOST_PACKAGE = "lost_package"
    NOT_RECEIVED = "not_received"


class Condition(StrEnum):
    NEW = "new"
    RENEWED = "renewed"
    OPEN_BOX = "open-box"


class LineRef(BaseModel):
    """A reference to some units of one order line, by SKU."""

    sku: str
    qty: int = Field(default=1, gt=0)


def _parse_json_list(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


class Customer(BaseModel):
    id: str
    name: str
    email: str
    region: Region
    country: str
    plus_member: bool
    plus_since: date | None = None
    plus_until: date | None = None
    student: bool = False

    def had_plus_on(self, day: date) -> bool:
        """Plus on the day an order was placed: cancelled members keep it for orders placed earlier."""
        if self.plus_since is None or day < self.plus_since:
            return False
        return self.plus_until is None or day <= self.plus_until


class OrderItem(BaseModel):
    sku: str
    name: str
    brand: str
    category: str
    qty: int
    unit_price: Money
    final_sale: bool = False
    condition: Condition = Condition.NEW
    package: int = 1

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.qty


class Order(BaseModel):
    id: str
    customer_id: str
    placed_at: datetime
    status: str
    shipping_method: str
    ship_country: str
    subtotal: Money
    discount: Money
    promo_code: str | None = None
    shipping_cost: Money
    tax: Money
    total: Money
    currency: str
    payment_method: str
    items: list[OrderItem] = Field(default_factory=list)

    @property
    def region(self) -> Region:
        return Region.EU if self.ship_country in EU_COUNTRIES else Region.US


class Shipment(BaseModel):
    order_id: str
    package: int
    carrier: str
    tracking: str
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    last_scan_at: datetime | None = None
    status: str


class ReturnRecord(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    rma: str
    order_id: str
    items: list[LineRef] = Field(validation_alias="items_json")
    reason: Reason
    status: str
    created_at: datetime

    _items = field_validator("items", mode="before")(_parse_json_list)


class Refund(BaseModel):
    id: str
    order_id: str
    rma: str | None = None
    amount: Money
    method: str
    issued_at: datetime


class RefundRequest(BaseModel):
    """A pending approval: an agent proposes it, a human approves it, nothing is paid here."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    order_id: str
    items: list[LineRef] = Field(validation_alias="items_json")
    amount: Money
    reason: Reason
    created_by: str
    status: str
    idempotency_key: str
    created_at: datetime

    _items = field_validator("items", mode="before")(_parse_json_list)


class PricePoint(BaseModel):
    sku: str
    effective_date: date
    price_usd: Money
    price_eur: Money
    flash_deal: bool = False

    def price(self, region: Region) -> Decimal:
        return self.price_usd if region == Region.US else self.price_eur


class Review(BaseModel):
    id: int
    sku: str
    author: str
    rating: int
    text: str
