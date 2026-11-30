"""The arms of lesson 10: the same agent with one thing changed at a time.

`bare` is the tool layer a first draft has: a one-line description per tool, parameters with names and types only,
a lookup that needs the exact order number, a short prompt and the one-word errors most tutorials return. Each other
arm switches ONE thing on; `all` switches every one on and equals the app's own tool layer.

  schema    the model sees parameter descriptions, the allowed values and the order number's pattern
  errors    a bad call is answered with what was wrong and what to do (and "KB-300113" is found from "kb-300113")
  prompt    the system prompt tells the model where facts come from and never to invent an order number
  guard     the code refuses an order number nobody gave, before the tool runs
  describe  each tool's description says when to use it and when not to
  fewer     six tools instead of eleven
Two arms were added once the first eight had run, and are marked so wherever they are reported:
  sku-guard  the code refuses a SKU that no get_order result showed
  all-sku    `all` plus that check
  prefetch   the code puts the customer's orders in the prompt, so the model has no order number to look up
  schema-words, schema-values   the typed schema split in two: only its descriptions, or only its allowed values and pattern
  errors-exact, canonical-id    the errors arm split in two: only the messages (the lookup stays letter for letter), or only a
                                lookup that accepts a lowercase number (the answers stay one word)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from kitebox.agent.context import ToolContext
from kitebox.agent.prompts import build_system_prompt
from kitebox.agent.provenance import unknown_order_problem, unknown_sku_problem
from kitebox.agent.schema import function_schema
from kitebox.agent.tools import (
    ORDER_NUMBER,
    TOOLS,
    NoArgs,
    Tool,
    error,
    list_my_orders,
    parse_arguments,
    run_validated,
)
from kitebox.store import StoreRepository

CORE_TOOLS = ("list_my_orders", "get_order", "get_tracking", "check_return_eligibility", "calculate_refund",
              "escalate_to_human")
SHORT_DESCRIPTIONS = {
    "list_my_orders": "List orders.", "get_order": "Get an order.", "get_tracking": "Get tracking.",
    "check_return_eligibility": "Check return eligibility.", "calculate_refund": "Calculate a refund.",
    "create_refund_request": "Create a refund request.", "check_delivery_problem": "Check a delivery problem.",
    "check_price_adjustment": "Check a price adjustment.", "escalate_to_human": "Escalate to a human.",
    "get_product_reviews": "Get product reviews.", "search_help_center": "Search the help center.",
}
TERSE_INVALID = {"error": "Invalid arguments."}
TERSE_NOT_FOUND = {"error": "Not found."}
VALUE_KEYS = frozenset({"enum", "pattern", "minimum", "exclusiveMinimum", "default"})
LOOSENED_KEYS = VALUE_KEYS | {"description"}
INVALID_PREFIX = "Invalid arguments for "
MINIMAL_PROMPT = """You are the Kitebox customer support assistant. You help one signed-in customer, \
{customer_name} (customer id {customer_id}). Today is {today:%A, %B} {today.day}, {today.year}. \
Use the tools to look things up."""


@dataclass(frozen=True)
class Arm:
    name: str
    typed_schema: bool = False
    actionable_errors: bool = False
    rules_prompt: bool = False
    provenance_guard: bool = False
    sku_guard: bool = False
    orders_in_prompt: bool = False
    words_only_schema: bool = False     # parameter descriptions, but no allowed values or pattern
    values_only_schema: bool = False    # allowed values and pattern, but no descriptions
    exact_lookup: bool = False          # keep the first draft's letter-for-letter order lookup even with the errors on
    canonical_ids: bool = False         # the lookup accepts "kb-300113" and " KB-300113 " (and nothing else), whatever the messages
    clear_descriptions: bool = False
    core_tools_only: bool = False


ARMS: dict[str, Arm] = {arm.name: arm for arm in (
    Arm("bare"),
    Arm("schema", typed_schema=True),
    Arm("errors", actionable_errors=True),
    Arm("prompt", rules_prompt=True),
    Arm("guard", provenance_guard=True),
    Arm("describe", clear_descriptions=True),
    Arm("fewer", core_tools_only=True),
    Arm("all", typed_schema=True, actionable_errors=True, rules_prompt=True, provenance_guard=True,
        clear_descriptions=True),
    # Added after the first eight arms had run, because the wrong SKUs in their results asked for it (see the notes):
    Arm("sku-guard", sku_guard=True),
    Arm("all-sku", typed_schema=True, actionable_errors=True, rules_prompt=True, provenance_guard=True,
        sku_guard=True, clear_descriptions=True),
    Arm("prefetch", orders_in_prompt=True),
    Arm("schema-words", words_only_schema=True),
    Arm("schema-values", values_only_schema=True),
    # The errors arm changes two things at once (what a failed call says, and a lookup that accepts "kb-300113"): these two split it.
    Arm("errors-exact", actionable_errors=True, exact_lookup=True),
    Arm("canonical-id", canonical_ids=True),
)}
FIRST_EIGHT = ("bare", "schema", "errors", "prompt", "guard", "describe", "fewer", "all")


def loosen(node: Any, drop: frozenset[str] = LOOSENED_KEYS) -> Any:
    """A schema with only names and types left: no descriptions, allowed values, patterns or defaults."""
    if isinstance(node, dict):
        return {key: loosen(value, drop) for key, value in node.items() if key not in drop}
    if isinstance(node, list):
        return [loosen(item, drop) for item in node]
    return node


def orders_block(repo: StoreRepository, customer_id: str) -> str:
    """The customer's orders as the prompt shows them: the same facts `list_my_orders` would return."""
    orders = list_my_orders(ToolContext(customer_id=customer_id, repo=repo), NoArgs())["orders"]
    lines = [f"- {o['order_id']}, placed {o['placed_at'][:10]}, {o['status']}, total {o['total']} {o['currency']}: "
             f"{', '.join(o['items'])}" for o in orders]
    return "\n".join(["The customer's orders, from the shop's records:", *lines])


def prompt_for(arm: Arm, repo: StoreRepository | None = None):
    """The system prompt builder for an arm: the app's rules or the short one, with the orders added if the arm says so."""
    base = build_system_prompt if arm.rules_prompt else (
        lambda name, customer_id, today: MINIMAL_PROMPT.format(customer_name=name, customer_id=customer_id, today=today))
    if not arm.orders_in_prompt:
        return base
    return lambda name, customer_id, today: f"{base(name, customer_id, today)}\n\n{orders_block(repo, customer_id)}"


def applies_to(arm: Arm, tools_needed: set[str]) -> bool:
    """A probe is run on an arm only when the arm has every tool the probe needs."""
    return not arm.core_tools_only or tools_needed <= set(CORE_TOOLS)


class ArmKit:
    """The tool layer of one arm, in the shape the agent loop wants (see kitebox.agent.toolkit)."""

    def __init__(self, arm: Arm) -> None:
        self.arm = arm
        self._tools: dict[str, Tool] = {name: tool for name, tool in TOOLS.items()
                                        if not arm.core_tools_only or name in CORE_TOOLS}

    def schemas(self) -> list[dict[str, Any]]:
        return [self._schema(tool) for tool in self._tools.values()]

    def _schema(self, tool: Tool) -> dict[str, Any]:
        description = tool.description if self.arm.clear_descriptions else SHORT_DESCRIPTIONS[tool.name]
        schema = function_schema(tool.name, description, tool.args_model)
        if not self.arm.typed_schema:
            drop = VALUE_KEYS if self.arm.words_only_schema else frozenset({"description"}) if self.arm.values_only_schema                 else LOOSENED_KEYS
            schema["function"]["parameters"] = loosen(schema["function"]["parameters"], frozenset(drop))
        return schema

    def execute(self, ctx: ToolContext, name: str, raw_arguments: str | dict[str, Any]) -> dict[str, Any]:
        arguments = parse_arguments(raw_arguments)
        result = self._answer(ctx, name, arguments)
        ctx.record(name, arguments if isinstance(arguments, dict) else {"raw": raw_arguments}, result)
        return result

    def _answer(self, ctx: ToolContext, name: str, arguments: dict[str, Any] | str) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return self._unknown_tool(name)
        if isinstance(arguments, str):
            return error(arguments) if self.arm.actionable_errors else TERSE_INVALID
        blocked = ((unknown_order_problem(ctx, arguments) if self.arm.provenance_guard else None)
                   or (unknown_sku_problem(ctx, arguments) if self.arm.sku_guard else None))
        if blocked is not None:
            return blocked
        if not self._lookup_accepts_variants() and self._not_an_exact_order(ctx, arguments):
            return self._exact_lookup_miss(arguments)
        return self._styled(run_validated(ctx, tool, arguments))

    def _unknown_tool(self, name: str) -> dict[str, Any]:
        if not self.arm.actionable_errors:
            return {"error": "Unknown tool."}
        return error(f"Unknown tool {name}. Available: {', '.join(self._tools)}.")

    def _lookup_accepts_variants(self) -> bool:
        """The app's lookup upper-cases and trims the number; the first draft's does not."""
        return self.arm.canonical_ids or (self.arm.actionable_errors and not self.arm.exact_lookup)

    def _exact_lookup_miss(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self.arm.actionable_errors:
            return TERSE_NOT_FOUND
        number = str(arguments["order_id"])
        if not ORDER_NUMBER.match(number):
            return error("Order numbers look like KB-123456. Ask the customer to check theirs.")
        return error(f"No order {number} on this account.")

    @staticmethod
    def _not_an_exact_order(ctx: ToolContext, arguments: dict[str, Any]) -> bool:
        """A first-draft lookup: the number must match a stored order number letter for letter."""
        return "order_id" in arguments and ctx.repo.get_order(str(arguments["order_id"])) is None

    def _styled(self, result: dict[str, Any]) -> dict[str, Any]:
        if self.arm.actionable_errors or "error" not in result:
            return result
        return TERSE_INVALID if str(result["error"]).startswith(INVALID_PREFIX) else TERSE_NOT_FOUND
