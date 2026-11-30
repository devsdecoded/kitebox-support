"""The product catalog as typed objects, shared by the seed builder and the tests."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel

from kitebox.store.models import Condition, Money, Region

CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "catalog" / "products.json"
GIFT_CARD_PREFIX = "GC-"


class Product(BaseModel):
    """One catalog entry (only the fields the store database needs)."""

    sku: str
    name: str
    brand: str
    category: str
    price_usd: Money
    price_eur: Money
    released: date
    final_sale: bool = False
    renewed: bool = False
    open_box: bool = False
    preorder: bool = False
    battery_wh: int | None = None

    @property
    def condition(self) -> Condition:
        if self.renewed:
            return Condition.RENEWED
        return Condition.OPEN_BOX if self.open_box else Condition.NEW

    def price(self, region: Region) -> Decimal:
        return self.price_usd if region == Region.US else self.price_eur


def load_catalog(path: Path = CATALOG_PATH) -> dict[str, Product]:
    """Catalog products by SKU."""
    products = [Product.model_validate(item) for item in json.loads(path.read_text(encoding="utf-8"))]
    return {p.sku: p for p in products}


def gift_card(sku: str, region: Region) -> Product:
    """A Kitebox gift card line, such as GC-50 (gift-cards: $10 to $500)."""
    amount = Decimal(sku.removeprefix(GIFT_CARD_PREFIX))
    symbol = "$" if region == Region.US else "EUR "
    return Product(sku=sku, name=f"Kitebox Gift Card ({symbol}{amount})", brand="Kitebox",
                   category="gift_card", price_usd=amount, price_eur=amount, released=date(2023, 1, 1))
