"""Load everything the policy engine needs to decide about one order."""

from __future__ import annotations

from kitebox.policy import OrderFacts
from kitebox.store.repository import StoreRepository


def load_order_facts(repo: StoreRepository, order_id: str) -> OrderFacts | None:
    """The order with its customer, parcels, returns, refunds and refund requests, or None if unknown."""
    order = repo.get_order(order_id)
    customer = repo.get_customer(order.customer_id) if order else None
    if order is None or customer is None:
        return None
    return OrderFacts(customer=customer, order=order, shipments=repo.get_shipments(order_id),
                      returns=repo.get_returns(order_id), refunds=repo.get_refunds(order_id),
                      refund_requests=repo.get_refund_requests(order_id))
