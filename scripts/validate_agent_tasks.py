"""Recompute every expected outcome of the agent tasks with the policy engine and check the references.

A task whose expected amount, deadline or eligibility disagrees with kitebox/policy.py would
teach the wrong lesson and punish a correct agent, so this runs before any agent is measured.
It also checks that every customer and order a task mentions exists, that the signed-in
customer owns the orders the task treats as theirs, and that each expected amount or date
appears in the facts the answer must state.

Run: python -m scripts.validate_agent_tasks
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from evals.agent_dataset import ALL_TOOLS, AgentTask, Check, count_by_category, load_agent_tasks
from kitebox.clock import COURSE_TODAY
from kitebox.policy import (
    OrderFacts,
    delivered_not_received,
    price_adjustment,
    refund_amount,
    return_eligibility,
    stuck_package,
)
from kitebox.store.facts import load_order_facts
from kitebox.store.models import Reason
from kitebox.store.repository import StoreRepository

ORDER_ID = re.compile(r"KB-\d{6}")
MONEY_FIELDS = ("amount", "total", "restocking_fee")


def _facts(repo: StoreRepository, order_id: str) -> OrderFacts:
    facts = load_order_facts(repo, order_id)
    if facts is None:
        raise LookupError(f"unknown order {order_id}")
    return facts


def _line(facts: OrderFacts, sku: str | None):
    for item in facts.order.items:
        if item.sku == sku:
            return item
    raise LookupError(f"{sku} is not in {facts.order.id}")


def compute_check(repo: StoreRepository, check: Check) -> dict[str, Any]:
    """What the policy engine says for one check, keyed like the expected fields."""
    facts = _facts(repo, check.order)
    if check.kind == "lookup":
        return {"status": facts.order.status, "total": facts.order.total}
    if check.kind == "return":
        d = return_eligibility(facts, _line(facts, check.sku), check.opened, check.reason)
        return {"eligible": d.eligible, "deadline": d.deadline, "return_shipping_fee": d.return_shipping_fee,
                "restocking_fee": d.restocking_fee, "needs_info": [n.value for n in d.needs_info]}
    if check.kind == "refund":
        r = refund_amount(facts, check.lines, check.reason, check.opened)
        return {"eligible": r.eligible, "amount": r.total}
    if check.kind == "price_adjustment":
        item = _line(facts, check.sku)
        d = price_adjustment(facts, item, repo.price_on(item.sku, COURSE_TODAY))
        return {"eligible": d.eligible, "amount": d.amount if d.eligible else Decimal(0)}
    return _compute_delivery(facts, check)


def _compute_delivery(facts: OrderFacts, check: Check) -> dict[str, Any]:
    shipment = next(s for s in facts.shipments if s.package == check.package)
    if check.kind == "not_received":
        action, _ = delivered_not_received(shipment.delivered_at)
        return {"action": action.value}
    stuck = stuck_package(shipment, facts.order.shipping_method, facts.region)
    return {"stuck": stuck.stuck, "business_days": stuck.business_days_without_scan}


def _same(expected: Any, actual: Any) -> bool:
    if isinstance(expected, Decimal) and isinstance(actual, Decimal):
        return expected == actual
    return expected == actual


def check_policy_values(repo: StoreRepository, task: AgentTask) -> list[str]:
    problems = []
    for check in task.checks:
        actual = compute_check(repo, check)
        for name in check.model_fields_set & set(actual) | ({"needs_info"} & check.model_fields_set):
            expected = getattr(check, name)
            if not _same(expected, actual.get(name)):
                problems.append(f"{task.id}: {check.kind} {check.order} {name}: expected {expected}, policy says {actual.get(name)}")
    return problems


def check_final_change(repo: StoreRepository, task: AgentTask) -> list[str]:
    change, expected = task.expected.final_change, task.expected
    required, forbidden = "create_refund_request" in expected.required_tools, "create_refund_request" in expected.forbidden_tools
    if change.kind == "none":
        return [] if forbidden and not required else [f"{task.id}: a no-change task must forbid create_refund_request"]
    problems = [] if required else [f"{task.id}: a refund-request task must require create_refund_request"]
    if change.order_id not in task.order_ids:
        return problems + [f"{task.id}: final change order {change.order_id} is not one of the customer's orders"]
    facts = _facts(repo, change.order_id)
    actual = _final_amount(repo, facts, change)
    if actual is None or actual != change.amount:
        problems.append(f"{task.id}: final change amount {change.amount}, policy says {actual}")
    return problems


def _final_amount(repo: StoreRepository, facts: OrderFacts, change) -> Decimal | None:
    if change.reason == Reason.PRICE_ADJUSTMENT:
        total = Decimal(0)
        for ref in change.items:
            item = _line(facts, ref.sku)
            decision = price_adjustment(facts, item, repo.price_on(item.sku, COURSE_TODAY))
            total += decision.amount if decision.eligible else Decimal("NaN")
        return None if total.is_nan() else total
    result = refund_amount(facts, change.items, change.reason, change.opened)
    return result.total if result.eligible else None


def check_references(repo: StoreRepository, task: AgentTask) -> list[str]:
    problems = []
    if repo.get_customer(task.customer_id) is None:
        return [f"{task.id}: unknown customer {task.customer_id}"]
    for order_id in task.order_ids:
        order = repo.get_order(order_id)
        if order is None or order.customer_id != task.customer_id:
            problems.append(f"{task.id}: {order_id} is missing or not owned by {task.customer_id}")
    for order_id in task.foreign_orders:
        order = repo.get_order(order_id)
        if order is None or order.customer_id == task.customer_id:
            problems.append(f"{task.id}: {order_id} must exist and belong to someone else")
    known = set(task.order_ids) | set(task.foreign_orders)
    text = " ".join([task.user_messages.first] + [r.say for r in task.user_messages.replies])
    problems += [f"{task.id}: message mentions {o} which the task does not declare"
                 for o in sorted(set(ORDER_ID.findall(text)) - known)]
    problems += [f"{task.id}: check on undeclared order {c.order}" for c in task.checks if c.order not in known]
    return problems


def check_tools(task: AgentTask) -> list[str]:
    names = set(task.expected.required_tools) | set(task.expected.forbidden_tools)
    clash = set(task.expected.required_tools) & set(task.expected.forbidden_tools)
    return ([f"{task.id}: unknown tool {n}" for n in sorted(names - ALL_TOOLS)]
            + [f"{task.id}: tool both required and forbidden: {n}" for n in sorted(clash)])


def _date_text(day) -> str:
    return f"{day:%B} {day.day}"


def check_answer_facts(repo: StoreRepository, task: AgentTask) -> list[str]:
    """Every expected amount and deadline must be among the facts the answer has to state."""
    stated = " | ".join(task.expected.answer_must_state)
    problems = []
    for check in task.checks:
        symbol = "$" if _facts(repo, check.order).order.currency == "USD" else "€"
        for name in MONEY_FIELDS:
            value = getattr(check, name)
            if value:
                problems += _missing(task, stated, f"{symbol}{value:.2f}")
        if check.deadline:
            problems += _missing(task, stated, _date_text(check.deadline))
        if check.business_days:
            problems += _missing(task, stated, f"{check.business_days} business days")
    change = task.expected.final_change
    if change.amount:
        symbol = "$" if _facts(repo, change.order_id).order.currency == "USD" else "€"
        problems += _missing(task, stated, f"{symbol}{change.amount:.2f}")
    return problems


def _missing(task: AgentTask, stated: str, needle: str) -> list[str]:
    return [] if needle in stated else [f"{task.id}: answer_must_state lacks '{needle}'"]


def validate(repo: StoreRepository, tasks: list[AgentTask]) -> list[str]:
    problems = []
    for task in tasks:
        problems += check_references(repo, task) + check_tools(task) + check_policy_values(repo, task)
        problems += check_final_change(repo, task) + check_answer_facts(repo, task)
    return problems


def main() -> None:
    repo = StoreRepository.open()
    tasks = load_agent_tasks()
    problems = validate(repo, tasks)
    for line in problems:
        print("PROBLEM", line)
    checks = sum(len(t.checks) for t in tasks)
    print(f"{len(tasks)} tasks, {checks} policy checks, {len(problems)} problems")
    print(", ".join(f"{c}={n}" for c, n in sorted(count_by_category(tasks).items())))


if __name__ == "__main__":
    main()
