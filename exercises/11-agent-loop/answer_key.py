"""Worked solution. The runner applies these checks before calls and before answering."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from starter import PolicyDecision, Work


def next_step(work: Work, *, dispatch: bool, max_rounds: int, max_calls: int) -> str:
    if work.seconds_left <= 0:
        return "deadline"
    if dispatch and work.tool_calls >= max_calls:
        return "dispatch_limit"
    if not dispatch and work.model_calls >= max_rounds:
        return "round_limit"
    return "run"


def can_publish(
    *,
    order_id: str,
    item_id: str,
    opened: bool | None,
    policy_version: str,
    decision: PolicyDecision | None,
) -> bool:
    if opened is None or decision is None:
        return False
    return (
        decision.order_id == order_id
        and decision.item_id == item_id
        and decision.opened == opened
        and decision.policy_version == policy_version
    )
