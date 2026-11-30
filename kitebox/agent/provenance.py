"""Where an order number may come from: the customer's own words or a tool's answer, never the model's memory.

Asked about "my order" with no number given, a small model sometimes writes a plausible one (KB-300100).
Nothing in a tool's schema can tell a real number from a made-up one, but the code can: a number is known only
when the customer wrote it or ``list_my_orders`` returned it earlier in this conversation.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from kitebox.agent.context import LedgerEntry, ToolContext

SIX_DIGITS = re.compile(r"(?<!\d)(\d{6})(?!\d)")
ORDER_ARGUMENT = re.compile(r"^\D*(\d{6})\D*$")


def digits_of(order_id: Any) -> str | None:
    """The six digits of an order number as the model wrote it ("kb-300113", "KB300113", "#300113"), or None."""
    match = ORDER_ARGUMENT.match(str(order_id).strip())
    return match.group(1) if match else None


def known_order_digits(customer_texts: Sequence[str], ledger: Sequence[LedgerEntry]) -> set[str]:
    """Six-digit runs in the texts the customer wrote or the code showed, plus the orders ``list_my_orders`` returned."""
    known = {digits for text in customer_texts for digits in SIX_DIGITS.findall(text)}
    for entry in ledger:
        if entry.tool == "list_my_orders" and not entry.is_error:
            known |= {digits for order in entry.result.get("orders", []) if (digits := digits_of(order["order_id"]))}
    return known


def unknown_order_problem(ctx: ToolContext, arguments: dict[str, Any]) -> dict[str, Any] | None:
    """An error the model can act on when the call names an order nobody gave it, else None.

    A value that is not an order number at all (no six digits) is left to the tool's own format check.
    """
    digits = digits_of(arguments["order_id"]) if "order_id" in arguments else None
    if digits is None or digits in known_order_digits([*ctx.customer_texts, *ctx.shown_texts], ctx.ledger):
        return None
    return {"error": f"Order number KB-{digits} was not given by the customer or returned by a tool. "
                     "Call list_my_orders to see this customer's orders, or ask the customer for the order number."}


def known_skus(ledger: Sequence[LedgerEntry]) -> set[str]:
    """The SKUs a successful ``get_order`` call showed. A customer rarely knows one, so that is the only source."""
    return {item["sku"] for entry in ledger if entry.tool == "get_order" and not entry.is_error
            for item in entry.result.get("items", [])}


def named_skus(arguments: dict[str, Any]) -> list[str]:
    """Every SKU a call names, whether as ``sku`` or inside the ``items`` of a refund."""
    named = [arguments["sku"]] if isinstance(arguments.get("sku"), str) else []
    lines = arguments.get("items") if isinstance(arguments.get("items"), list) else []
    return named + [line["sku"] for line in lines if isinstance(line, dict) and isinstance(line.get("sku"), str)]


def unknown_sku_problem(ctx: ToolContext, arguments: dict[str, Any]) -> dict[str, Any] | None:
    """An error the model can act on when the call names a SKU no ``get_order`` result showed, else None."""
    known = known_skus(ctx.ledger)
    unknown = [sku for sku in named_skus(arguments) if sku not in known]
    if not unknown:
        return None
    return {"error": f"SKU {unknown[0]} was not returned by get_order. Call get_order with the order number to see "
                     "the SKUs of its items, or ask the customer which item they mean."}
