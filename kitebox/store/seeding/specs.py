"""The shape of data/store/scenarios.yaml: hand-designed customers and orders.

A spec states only what the scenario is about (who, what, when, what happened). Prices,
totals, shipping cost and tracking numbers are filled in by assemble.py from the catalog
and the policy, so a scenario cannot drift out of step with the rules it is testing.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from kitebox.store.models import Customer, LineRef, Reason

SCENARIOS_PATH = Path(__file__).resolve().parents[3] / "data" / "store" / "scenarios.yaml"


class ItemSpec(BaseModel):
    sku: str
    qty: int = 1
    package: int = 1
    price: Decimal | None = None   # override the price in force on the order date


class PackageSpec(BaseModel):
    package: int = 1
    carrier: str | None = None
    shipped: datetime | None = None
    delivered: datetime | None = None
    last_scan: datetime | None = None
    status: str | None = None


class ReturnSpec(BaseModel):
    rma: str
    items: list[LineRef]
    reason: Reason
    status: str
    created: date


class RefundSpec(BaseModel):
    id: str
    rma: str | None = None
    amount: Decimal
    method: str
    issued: datetime


class OrderSpec(BaseModel):
    id: str
    edge: str                       # the policy edge case this order exists to exercise
    customer: str
    placed: datetime
    status: str
    method: str = "standard"
    payment: str = "card"
    promo: str | None = None
    country: str | None = None      # defaults to the customer's country
    items: list[ItemSpec]
    packages: list[PackageSpec] = Field(default_factory=list)
    returns: list[ReturnSpec] = Field(default_factory=list)
    refunds: list[RefundSpec] = Field(default_factory=list)


class ReviewSpec(BaseModel):
    sku: str
    author: str
    rating: int
    text: str


class Scenarios(BaseModel):
    customers: list[Customer]
    orders: list[OrderSpec]
    reviews: list[ReviewSpec] = Field(default_factory=list)


def load_scenarios(path: Path = SCENARIOS_PATH) -> Scenarios:
    return Scenarios.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
