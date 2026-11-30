"""Price history for the store: launch prices plus a few dated changes.

The changes are what the price-adjustment lessons are built on, so they are written out
explicitly. Everything else keeps its launch price for the whole period.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from kitebox.store.catalog import Product
from kitebox.store.models import PricePoint, Region, to_money


class PriceChange(BaseModel):
    sku: str
    on: date
    usd: Decimal
    eur: Decimal
    flash: bool = False


PRICE_CHANGES = (
    PriceChange(sku="KSX1", on=date(2026, 11, 15), usd=Decimal(119), eur=Decimal(119)),  # list price drop
    PriceChange(sku="KWS1", on=date(2026, 9, 14), usd=Decimal(129), eur=Decimal(129)),   # older list price drop
    PriceChange(sku="KC65D", on=date(2026, 11, 17), usd=Decimal(35), eur=Decimal(35), flash=True),
    PriceChange(sku="KC65D", on=date(2026, 11, 19), usd=Decimal(45), eur=Decimal(45)),   # flash deal ended
    PriceChange(sku="KSM1", on=date(2026, 11, 19), usd=Decimal(39), eur=Decimal(39), flash=True),  # still running
)


def build_price_history(catalog: dict[str, Product]) -> list[PricePoint]:
    """Launch price for every product, then each dated change, oldest first per SKU."""
    points = [PricePoint(sku=p.sku, effective_date=p.released, price_usd=p.price_usd, price_eur=p.price_eur)
              for p in catalog.values()]
    points += [PricePoint(sku=c.sku, effective_date=c.on, price_usd=to_money(c.usd), price_eur=to_money(c.eur),
                          flash_deal=c.flash) for c in PRICE_CHANGES]
    return sorted(points, key=lambda p: (p.sku, p.effective_date))


class PriceBook:
    """In-memory lookup over the price history, used while the orders are built."""

    def __init__(self, points: list[PricePoint]) -> None:
        self._by_sku: dict[str, list[PricePoint]] = {}
        for point in points:
            self._by_sku.setdefault(point.sku, []).append(point)

    def point_on(self, sku: str, day: date) -> PricePoint | None:
        rows = [p for p in self._by_sku.get(sku, []) if p.effective_date <= day]
        return rows[-1] if rows else None

    def price_on(self, sku: str, day: date, region: Region) -> Decimal | None:
        point = self.point_on(sku, day)
        return point.price(region) if point else None
