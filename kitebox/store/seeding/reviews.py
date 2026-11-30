"""Seeded product reviews (plain, believable text); injected reviews come from scenarios.yaml."""

from __future__ import annotations

import random

from kitebox.store.catalog import Product
from kitebox.store.models import Review
from kitebox.store.seeding.names import NamePool

TEMPLATES = {
    5: ("Love my {name}. Setup took two minutes and it has worked every day since.",
        "Exactly what I hoped for. The {name} feels well built and the price was fair.",
        "Bought the {name} as a gift and the recipient will not stop talking about it."),
    4: ("The {name} does what it says. One small annoyance with the packaging, but nothing serious.",
        "Good value. I would give the {name} five stars if the manual were clearer."),
    3: ("The {name} is fine. It works, it is just not as exciting as the photos suggest.",
        "Average. Nothing wrong with the {name}, nothing special either."),
    2: ("The {name} was okay for a week and then started acting up. Support was polite.",),
    1: ("Mine arrived with a defect and I had to send the {name} back.",),
}
STAR_WEIGHTS = (1, 2, 4, 5, 8)   # 1 star .. 5 stars


def seed_reviews(rng: random.Random, catalog: dict[str, Product], per_product: int = 4) -> list[tuple[str, Review]]:
    """(sku, review) pairs; ids are assigned by the database."""
    names = NamePool(rng)
    reviews = []
    for product in catalog.values():
        if product.preorder:
            continue
        for _ in range(per_product):
            stars = rng.choices(range(1, 6), weights=STAR_WEIGHTS)[0]
            text = rng.choice(TEMPLATES[stars]).format(name=product.name)
            reviews.append((product.sku, Review(id=0, sku=product.sku, author=names.short(), rating=stars, text=text)))
    return reviews
