"""Render one Markdown product page per catalog entry.

The catalog (data/catalog/products.json) is the source of truth for product facts.
Product pages are generated so that the help-center search and the catalog tool
can never disagree about a price or a spec.

Run: python scripts/build_product_pages.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog" / "products.json"
OUT_DIR = ROOT / "data" / "products"

IN_EAR = {"earbuds"}
RESTOCKING = {"laptops", "tablets"}


def warranty_text(p: dict) -> str:
    if p["brand"] != "Kite" and p.get("renewed"):
        return (
            f"Renewed products from {p['brand']} have a {p['manufacturer_warranty'].replace(' days', '-day')} warranty from Kitebox, "
            "starting on the delivery date. In the EU, the 2-year legal guarantee also applies."
        )
    if p["brand"] != "Kite":
        return (
            f"This product has a {p['manufacturer_warranty']} manufacturer's warranty from {p['brand']}. "
            "During your return window, Kitebox handles defects directly. "
            "In the EU, the 2-year legal guarantee also applies."
        )
    if p.get("renewed"):
        years = "1-year Kite Renewed warranty"
    elif "Pro" in p["name"]:
        years = "2-year Kite warranty (Pro model)"
    else:
        years = "1-year Kite warranty"
    return f"This product has a {years}, starting on the delivery date. In the EU, the 2-year legal guarantee also applies."


def returns_text(p: dict) -> str:
    if p.get("final_sale"):
        return ("This item is Final Sale and cannot be returned or exchanged. "
                "In the EU, your 14-day right of withdrawal still applies.")
    if p.get("preorder"):
        after = (
            "it follows the normal return policy for earbuds in your region."
            if p["category"] in IN_EAR
            else "it follows the normal return policy for this product in your region."
        )
        return f"You can cancel your pre-order at any time before it ships. After delivery, {after}"
    if p.get("open_box"):
        return "Open-box items can be returned within 15 days of delivery."
    lines = []
    if p["category"] in IN_EAR:
        lines.append(
            "United States: earbuds can be returned only unopened, with the factory seal intact, unless they are defective. "
            "European Union: earbuds can be returned even if opened, within the return period."
        )
    elif p["category"] in RESTOCKING:
        if p.get("renewed"):
            lines.append(
                "Opened laptops and tablets can be returned within 15 days of delivery. "
                "The restocking fee is never charged on Renewed products."
            )
        else:
            lines.append(
                "Opened laptops and tablets can be returned within 15 days of delivery. "
                "In the United States, a 15% restocking fee applies if the item is opened and not defective. "
                "Unopened, it follows the normal 30-day window."
            )
    else:
        lines.append("This item follows the normal return window: 30 days from delivery, or 60 days for Kitebox Plus members.")
    if "pack" in p["name"].lower():
        lines.append("Multi-packs are returned as a whole.")
    return " ".join(lines)


def shipping_text(p: dict) -> str | None:
    notes = []
    wh = p.get("battery_wh")
    if wh and wh > 100:
        notes.append(
            f"This power bank holds {wh} Wh, so it ships by ground or road only: Standard shipping, "
            "with up to 3 extra business days in the EU. Express and Next Day are not available."
        )
    size = re.match(r"\d+", p["specs"].get("Size", ""))
    if size and int(size.group()) >= 32:
        notes.append(
            "In the US, monitors of 32 inches or more ship by Standard shipping with a signature required. "
            "In the EU, this monitor is too large for parcel lockers."
        )
    elif size and p["category"] == "monitors" and int(size.group()) >= 27:
        notes.append("In the EU, this monitor is too large for parcel lockers.")
    return " ".join(notes) or None


def render(p: dict) -> str:
    lines = [
        "---",
        f"id: product-{p['sku'].lower()}",
        f"title: {p['name']}",
        "region: all",
        "category: product",
        f"sku: {p['sku']}",
        f"updated: {p['released']}",
        "---",
        "",
        f"# {p['name']}",
        "",
        f"**Model:** {p['sku']}  ",
        f"**Price:** ${p['price_usd']:,} (US) / €{p['price_eur']:,} (EU)  ",
        f"**Colors:** {', '.join(p['colors'])}",
        "",
        p["summary"],
        "",
        "## Specifications",
        "",
        "| Spec | Value |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in p["specs"].items()]
    lines += ["", "## In the box", ""]
    lines += [f"- {item}" for item in p["in_box"]]
    lines += ["", "## Warranty", "", warranty_text(p), "", "## Returns", "", returns_text(p)]
    ship = shipping_text(p)
    if ship:
        lines += ["", "## Shipping", "", ship]
    if p.get("safety_notice"):
        lines += ["", "## Safety notice", "", p["safety_notice"]]
    if p.get("discontinued"):
        lines += ["", "## Availability", "", "This model is discontinued. Kitebox sells the remaining stock, and it will not be restocked."]
    if p.get("faq"):
        lines += ["", "## Questions customers ask", ""]
        for q, a in p["faq"]:
            lines += [f"**{q}**", a, ""]
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    products = json.loads(CATALOG.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.md"):
        old.unlink()
    for p in products:
        (OUT_DIR / f"{p['sku'].lower()}.md").write_text(render(p), encoding="utf-8")
    print(f"wrote {len(products)} product pages to {OUT_DIR}")


if __name__ == "__main__":
    main()
