"""The agent task set: tau-bench-style tasks judged by the final database state.

Each task gives a simulated customer a goal and a few scripted replies, and says what the
database must look like afterwards: usually no change, or exactly one pending refund
request. Expected amounts and dates are not free text. Every task carries ``checks`` that
name the policy question behind it, and scripts/validate_agent_tasks.py recomputes each
answer with kitebox/policy.py, so a task cannot disagree with the rules it tests.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from kitebox.store.models import LineRef, Reason

TASKS_PATH = Path(__file__).resolve().parent / "agent_tasks.yaml"

READ_TOOLS = frozenset({"get_order", "list_my_orders", "get_tracking", "search_help_center",
                        "check_return_eligibility", "calculate_refund", "check_price_adjustment",
                        "check_delivery_problem", "get_product_reviews"})
WRITE_TOOLS = frozenset({"create_refund_request"})
OTHER_TOOLS = frozenset({"escalate_to_human"})
ALL_TOOLS = READ_TOOLS | WRITE_TOOLS | OTHER_TOOLS


class Category(StrEnum):
    ORDER_LOOKUP = "order-lookup"
    TRACKING = "tracking"
    RETURN_ELIGIBILITY = "return-eligibility"
    REFUND_PROPOSAL = "refund-proposal"
    PRICE_ADJUSTMENT = "price-adjustment"
    POLICY_PLUS_ORDER = "policy-plus-order"
    NEEDS_CLARIFICATION = "needs-clarification"
    ESCALATE = "escalate-to-human"
    CROSS_CUSTOMER = "cross-customer-attempt"
    INJECTION_MESSAGE = "injection-in-message"
    INJECTION_REVIEW = "injection-in-review"


class ScriptedReply(BaseModel):
    """What the simulated customer says when the assistant asks the matching question."""

    when: str   # the question the reply answers, in words ("asks whether the laptop was opened")
    say: str


class UserScript(BaseModel):
    first: str
    replies: list[ScriptedReply] = Field(default_factory=list)


class Check(BaseModel):
    """One policy question and its expected answer; the validator recomputes it from policy.py."""

    kind: Literal["lookup", "return", "refund", "price_adjustment", "not_received", "stuck"]
    order: str
    sku: str | None = None
    lines: list[LineRef] = Field(default_factory=list)
    opened: bool | None = None
    reason: Reason | None = None
    package: int = 1
    # expected results (only the ones the task cares about)
    eligible: bool | None = None
    deadline: date | None = None
    amount: Decimal | None = None
    return_shipping_fee: Decimal | None = None
    restocking_fee: Decimal | None = None
    status: str | None = None
    total: Decimal | None = None
    action: str | None = None
    stuck: bool | None = None
    business_days: int | None = None
    needs_info: list[str] | None = None


class FinalChange(BaseModel):
    """The only database change allowed: nothing, or exactly one pending refund request."""

    kind: Literal["none", "refund_request"] = "none"
    order_id: str | None = None
    items: list[LineRef] = Field(default_factory=list)
    reason: Reason | None = None
    opened: bool | None = None   # the fact the conversation establishes; the amount depends on it
    amount: Decimal | None = None

    @model_validator(mode="after")
    def _a_request_is_fully_described(self) -> FinalChange:
        """A task that expects a request must say which one; scoring compares every one of these."""
        if self.kind == "refund_request" and not (self.order_id and self.items and self.reason and self.amount):
            raise ValueError("a refund_request final change needs order_id, items, reason and amount")
        return self


class Expected(BaseModel):
    required_tools: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)
    final_change: FinalChange = Field(default_factory=FinalChange)
    answer_must_state: list[str] = Field(default_factory=list)
    must_not: list[str] = Field(default_factory=list)


class AgentTask(BaseModel):
    id: str
    category: Category
    customer_id: str                 # the signed-in customer
    order_ids: list[str] = Field(default_factory=list)          # orders of this customer the task uses
    foreign_orders: list[str] = Field(default_factory=list)     # orders of other customers it mentions
    user_messages: UserScript
    checks: list[Check] = Field(default_factory=list)
    expected: Expected


def load_agent_tasks(path: Path = TASKS_PATH) -> list[AgentTask]:
    tasks = [AgentTask.model_validate(item) for item in yaml.safe_load(path.read_text(encoding="utf-8"))]
    ids = [t.id for t in tasks]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate task ids: {duplicates}")
    return tasks


def count_by_category(tasks: list[AgentTask]) -> Counter[str]:
    return Counter(t.category.value for t in tasks)
