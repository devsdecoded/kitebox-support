"""The step in front of the search, as lesson 7 shows it on screen: which text does the search get?

A first message is searched as typed. A message with a conversation behind it goes to the rewriter, and when that call
fails, runs out of time or returns nothing, the customer's messages pasted together are searched instead.
"""

from __future__ import annotations

from collections.abc import Callable

Turn = tuple[str, str]  # (role, text), role is "user" or "assistant"


def query_for_search(turns: list[Turn], rewriter: Callable[[list[Turn]], str]) -> str:
    customer = [text for role, text in turns if role == "user"]
    if len(customer) == 1:
        return customer[0]
    try:
        lines = rewriter(turns).strip().splitlines()
    except Exception:  # noqa: BLE001 - any failure of the rewriter must leave the search working
        lines = []
    return lines[0].strip() if lines else " ".join(customer)
