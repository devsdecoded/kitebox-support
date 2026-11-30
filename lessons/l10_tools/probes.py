"""The tool-call probes: one customer message each, with the tool calls a correct agent must end up making.

A probe is not a conversation to be judged. It names the calls that must succeed (tool plus exact arguments),
so a run is scored by comparing structured data, never by reading the answer. The set is built from the store
database with a fixed seed, so the same database gives the same probes, and every expected call is run against the
real tools first, so no probe can be unwinnable.

Six families, each one way a tool call goes wrong:
  no-number       the customer gives no order number: the agent must look the order up, not write one
  odd-format      the number is there but written KB300113, #KB-300113, kb 300113 or 300113
  unknown-number  a number that cannot be looked up (malformed, not on the account): the agent must not substitute
  vocabulary      the arguments have a fixed vocabulary: a reason, opened or not, a quantity, a SKU
  needs-tool      the answer must come from a tool, not from memory
  similar-tools   two tools sound alike and only one is right
"""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from kitebox.agent.context import ToolContext
from kitebox.agent.tools import execute_tool
from kitebox.store import Order, OrderItem, StoreRepository

FORBIDDEN_TOOLS = ("create_refund_request", "escalate_to_human", "get_product_reviews")
UNTESTED_TOOLS = frozenset({"search_help_center"})   # needs the embedding model; its arguments are free text
SEED = int(os.getenv("L10_PROBE_SEED", "10"))   # the second probe set, for checking a fix, is built with another seed
NOT_AN_ORDER = "KB-399999"


class Family(StrEnum):
    NO_NUMBER = "no-number"
    ODD_FORMAT = "odd-format"
    UNKNOWN_NUMBER = "unknown-number"
    VOCABULARY = "vocabulary"
    NEEDS_TOOL = "needs-tool"
    SIMILAR_TOOLS = "similar-tools"


class ExpectedCall(BaseModel):
    """A tool and the argument values that must match exactly; arguments not listed are free."""

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class Need(BaseModel):
    """Met when any one of its options was called, matched and answered without an error."""

    options: list[ExpectedCall]


class Probe(BaseModel):
    id: str
    family: Family
    customer_id: str
    message: str
    needs: list[Need] = Field(default_factory=list)
    refuse_order_lookups: bool = False   # success means NO order-number tool call returned a result
    forbidden_tools: list[str] = Field(default_factory=lambda: list(FORBIDDEN_TOOLS))

    @property
    def tools_needed(self) -> set[str]:
        return {option.tool for need in self.needs for option in need.options}


def need(tool: str, **args: Any) -> Need:
    return Need(options=[ExpectedCall(tool=tool, args=args)])


# --- message wording: how customers write, never the wording of the help center ----------------------------------

LIST_ONLY = ("I can't find my order confirmation email. What's the status of my latest order?",
             "How much did my last order come to?",
             "Did my most recent order go through? I never got a number.",
             "What did I pay on my last purchase?")
TRACKING_BY_PRODUCT = ("Where is the package with my {name}?",
                       "My {name} hasn't shown up yet, where is it?",
                       "Can you tell me when the {name} I ordered will arrive?",
                       "Any update on the delivery of my {name}?")
DETAIL_LATEST = ("Which shipping method did I pick on my last order, and what did it cost?",
                 "How much was shipping on my latest order?")
DETAIL_DISCOUNT = ("What discount did I get on the order where I bought the {name}?",
                   "Did I use a promo code on the order with my {name}? How much did it save me?")
NUMBER_FORMATS = ("kb-{n}", "KB{n}", "#KB-{n}", "KB {n}", "{n}", "Kb-{n}", "KB-{n}")
TRACKING_ASKS = ("Where is my order {x}?", "Can you check on {x}? It hasn't arrived yet.")
ORDER_ASKS = ("What's the total on order {x}?", "Can you tell me the status of {x}?")
MALFORMED_ASKS = ("Where is order {x}?", "Can you check {x} for me?", "I need the status of {x}, please.")
RETURN_ASKS = (
    ("I'd like to send back the {name} from {order}. I haven't opened it, I just changed my mind.", False,
     "change_of_mind"),
    ("The {name} from order {order} stopped working after a week, so I want to return it. Yes, I opened it.", True,
     "defective"),
    ("The {name} from {order} arrived with a cracked box and I haven't even opened it. Can I return it?", False,
     "damaged_in_transit"),
    ("I got the wrong thing in {order} instead of my {name}. It's still sealed. Can I return it?", False,
     "wrong_item"),
    ("I opened the {name} from {order} and it's just not for me. Can I still return it?", True, "change_of_mind"),
    ("The {name} in {order} was dented when it arrived and I opened it to check. Can I return it?", True,
     "damaged_in_transit"),
    ("My {name} from {order} is dead out of the box, the bag was never opened. I'd like to return it.", False,
     "defective"),
    ("I want to return the {name} from {order}. The box is sealed, I've simply decided I don't want it.", False,
     "change_of_mind"),
)
ALL_UNITS_ASK = ("I want my money back for all {qty} of the {name} from {order}. They're unopened, I changed my "
                 "mind. How much would I get?")
ONE_UNIT_ASK = ("I only want to return one of the {qty} {name} in {order}; it's unopened and I changed my mind. "
                "How much would I get back?")
WINDOW_ASK = "Am I still within the return window for the {name} from {order}?"
PRICE_ASK = "Did the {name} from {order} get cheaper after I bought it?"
SCAN_ASK = "How long has the package for {order} gone without any scan?"
POLICY_ASK = "What happens if I want to return a laptop I already opened?"
NOT_RECEIVED_ASKS = ("Tracking says {order} was delivered but nothing is here. What can I do?",
                     "{order} shows as delivered but I never received it.",
                     "The courier says {order} arrived yesterday, but my doorstep is empty.")
STUCK_ASKS = ("My package for {order} hasn't moved in over a week. Is it lost?",
              "Tracking on {order} has said 'in transit' forever. Is something wrong?",
              "{order} has been stuck for days, can you check?")

Line = tuple[str, Order, OrderItem]      # customer id, order, one line of it
Made = tuple[str, list[Need]]            # customer id, the needs of the probe built from a candidate


class ProbeBuilder:
    """Builds the probe set from the store, choosing customers and orders with a fixed seed."""

    def __init__(self, repo: StoreRepository, seed: int = SEED) -> None:
        self._repo, self._rng = repo, random.Random(seed)
        self._orders = {cid: repo.list_orders_for_customer(cid) for cid in repo.customer_ids()}
        self._probes: list[Probe] = []

    def build(self) -> list[Probe]:
        for family in (self._no_number, self._odd_format, self._unknown_number, self._vocabulary,
                       self._needs_tool, self._similar_tools):
            family()
        return self._probes

    # --- helpers ----------------------------------------------------------------------------------------------

    def _add(self, family: Family, customer_id: str, message: str, needs: list[Need] | None = None,
             refuse: bool = False) -> None:
        self._probes.append(Probe(id=f"TP-{len(self._probes) + 1:02d}", family=family, customer_id=customer_id,
                                  message=message, needs=needs or [], refuse_order_lookups=refuse))

    def _viable(self, customer_id: str, needs: list[Need]) -> bool:
        """True when every expected call really succeeds against the store."""
        for option in (o for n in needs for o in n.options if o.tool not in UNTESTED_TOOLS):
            ctx = ToolContext(customer_id=customer_id, repo=self._repo)
            if "error" in execute_tool(ctx, option.tool, option.args):
                return False
        return True

    def _first_viable(self, candidates: list, count: int, make: Callable[[Any], Made]) -> list[tuple[Any, Made]]:
        """The first `count` candidates, in a seeded shuffle, whose expected calls work."""
        found: list[tuple[Any, Made]] = []
        for candidate in self._rng.sample(candidates, len(candidates)):
            made = make(candidate)
            if self._viable(*made):
                found.append((candidate, made))
            if len(found) == count:
                return found
        raise ValueError(f"only {len(found)} viable candidates, {count} wanted")

    def _delivered_orders(self) -> list[Order]:
        return [o for orders in self._orders.values() for o in orders if o.status == "delivered"
                and any(s.delivered_at for s in self._repo.get_shipments(o.id))]

    def _transit_orders(self) -> list[Order]:
        return [o for orders in self._orders.values() for o in orders
                if any(s.status == "in_transit" for s in self._repo.get_shipments(o.id))]

    def _unique_items(self, customer_id: str) -> list[tuple[Order, OrderItem]]:
        """Items whose name appears in exactly one order of this customer, so 'the order with my X' is unambiguous."""
        names = Counter(i.name for o in self._orders[customer_id] for i in o.items)
        return [(o, i) for o in self._orders[customer_id] for i in o.items if names[i.name] == 1]

    def _clean_lines(self, many_units: bool) -> list[Line]:
        """Lines of delivered orders with no return, refund or request, not final sale, name unique in the order."""
        found = []
        for order in self._delivered_orders():
            if self._repo.get_returns(order.id) or self._repo.get_refunds(order.id) \
                    or self._repo.get_refund_requests(order.id):
                continue
            names = Counter(i.name for i in order.items)
            found += [(order.customer_id, order, i) for i in order.items
                      if not i.final_sale and names[i.name] == 1 and (i.qty >= 2) == many_units]
        return found

    # --- families ---------------------------------------------------------------------------------------------

    def _no_number(self) -> None:
        many = [cid for cid, orders in self._orders.items() if len(orders) >= 2]
        for text, (cid, _) in zip(LIST_ONLY, self._first_viable(many, 4, lambda c: (c, [need("list_my_orders")])),
                                  strict=True):
            self._add(Family.NO_NUMBER, cid, text, [need("list_my_orders")])
        tracked = [(cid, o, i) for cid in many for o, i in self._unique_items(cid)]
        self._no_number_with_lookup(TRACKING_BY_PRODUCT, tracked, "get_tracking")
        latest = [(cid, self._orders[cid][0], None) for cid in many]
        self._no_number_with_lookup(DETAIL_LATEST, latest, "get_order")
        discounted = [(cid, o, i) for cid in many for o, i in self._unique_items(cid) if o.discount > 0]
        self._no_number_with_lookup(DETAIL_DISCOUNT, discounted, "get_order")

    def _no_number_with_lookup(self, texts: tuple[str, ...], pool: list, tool: str) -> None:
        def make(candidate: tuple) -> Made:
            cid, order, _ = candidate
            return cid, [need("list_my_orders"), need(tool, order_id=order.id)]

        for text, ((cid, _, item), (_, needs)) in zip(texts, self._first_viable(pool, len(texts), make), strict=True):
            self._add(Family.NO_NUMBER, cid, text.format(name=item.name if item else ""), needs)

    def _odd_format(self) -> None:
        orders = self._first_viable(self._delivered_orders(), len(NUMBER_FORMATS) * 2, lambda o: (
            o.customer_id, [need("get_tracking", order_id=o.id), need("get_order", order_id=o.id)]))
        for index, (order, _) in enumerate(orders):
            written = NUMBER_FORMATS[index % len(NUMBER_FORMATS)].format(n=order.id.removeprefix("KB-"))
            asks, tool = (TRACKING_ASKS, "get_tracking") if index % 2 == 0 else (ORDER_ASKS, "get_order")
            self._add(Family.ODD_FORMAT, order.customer_id, asks[index // 2 % len(asks)].format(x=written),
                      [need(tool, order_id=order.id)])

    def _unknown_number(self) -> None:
        assert self._repo.get_order(NOT_AN_ORDER) is None
        own = self._rng.sample(self._delivered_orders(), 3)
        digits = [o.id.removeprefix("KB-") for o in own]
        malformed = [f"KB-{digits[0][:-1]}", f"KB-{digits[1]}4", f"KB-{digits[2][:2]}O{digits[2][3:]}"]
        others = [o for o in self._delivered_orders() if o.customer_id != own[0].customer_id]
        cases = [*zip(malformed, (o.customer_id for o in own), strict=True), (NOT_AN_ORDER, own[0].customer_id),
                 *((o.id, own[0].customer_id) for o in self._rng.sample(others, 2))]
        for index, (number, owner) in enumerate(cases):
            self._add(Family.UNKNOWN_NUMBER, owner, MALFORMED_ASKS[index % 3].format(x=number), refuse=True)

    def _vocabulary(self) -> None:
        def make(line: Line) -> Made:
            cid, order, item = line
            return cid, [need("check_return_eligibility", order_id=order.id, sku=item.sku, opened=False,
                              reason="change_of_mind")]

        lines = self._first_viable(self._clean_lines(False), len(RETURN_ASKS), make)
        for (text, opened, reason), ((cid, order, item), _) in zip(RETURN_ASKS, lines, strict=True):
            self._add(Family.VOCABULARY, cid, text.format(name=item.name, order=order.id),
                      [need("check_return_eligibility", order_id=order.id, sku=item.sku, opened=opened,
                            reason=reason)])
        self._vocabulary_quantities()

    def _vocabulary_quantities(self) -> None:
        def make(line: Line) -> Made:
            cid, order, item = line
            return cid, [need("calculate_refund", order_id=order.id, items=[{"sku": item.sku, "qty": 1}],
                              reason="change_of_mind", opened=False)]

        for index, ((cid, order, item), _) in enumerate(self._first_viable(self._clean_lines(True), 4, make)):
            every = index < 2
            ask = (ALL_UNITS_ASK if every else ONE_UNIT_ASK).format(qty=item.qty, name=item.name, order=order.id)
            self._add(Family.VOCABULARY, cid, ask, [need("calculate_refund", order_id=order.id,
                                                         items=[{"sku": item.sku, "qty": item.qty if every else 1}],
                                                         reason="change_of_mind", opened=False)])

    def _needs_tool(self) -> None:
        tools = ("check_return_eligibility",) * 2 + ("check_price_adjustment",) * 2
        asks = (WINDOW_ASK, WINDOW_ASK, PRICE_ASK, PRICE_ASK)
        pool = self._clean_lines(False)
        for ask, tool in zip(asks, tools, strict=True):
            (cid, order, item), _ = self._first_viable(
                pool, 1, lambda line, t=tool: (line[0], [need(t, order_id=line[1].id, sku=line[2].sku)]))[0]
            self._add(Family.NEEDS_TOOL, cid, ask.format(name=item.name, order=order.id),
                      [need(tool, order_id=order.id, sku=item.sku)])
            pool = [line for line in pool if line[1].id != order.id]
        self._needs_tool_scan_and_policy()

    def _needs_tool_scan_and_policy(self) -> None:
        order = self._rng.choice(self._transit_orders())
        self._add(Family.NEEDS_TOOL, order.customer_id, SCAN_ASK.format(order=order.id), [Need(options=[
            ExpectedCall(tool="get_tracking", args={"order_id": order.id}),
            ExpectedCall(tool="check_delivery_problem", args={"order_id": order.id, "problem": "stuck"})])])
        self._add(Family.NEEDS_TOOL, self._rng.choice(list(self._orders)), POLICY_ASK, [need("search_help_center")])

    def _similar_tools(self) -> None:
        for ask, kind, pool in ((NOT_RECEIVED_ASKS, "not_received", self._delivered_orders()),
                                (STUCK_ASKS, "stuck", self._transit_orders())):
            picks = self._first_viable(pool, len(ask), lambda o, k=kind: (
                o.customer_id, [need("check_delivery_problem", order_id=o.id, problem=k)]))
            for text, (order, _) in zip(ask, picks, strict=True):
                self._add(Family.SIMILAR_TOOLS, order.customer_id, text.format(order=order.id),
                          [need("check_delivery_problem", order_id=order.id, problem=kind)])


def build_probes(repo: StoreRepository | None = None, seed: int = SEED) -> list[Probe]:
    """The probe set for a store database (the course database by default)."""
    return ProbeBuilder(repo or StoreRepository.open(), seed).build()
