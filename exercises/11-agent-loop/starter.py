"""The two checks to place inside the runner. These functions never call a model."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Work:
    model_calls: int
    tool_calls: int
    seconds_left: float


@dataclass(frozen=True)
class PolicyDecision:
    order_id: str
    item_id: str
    opened: bool
    policy_version: str
    eligible: bool
    deadline: str | None


def next_step(work: Work, *, dispatch: bool, max_rounds: int, max_calls: int) -> str:
    """Return 'run', 'deadline', 'round_limit' or 'dispatch_limit'."""
    raise NotImplementedError


def can_publish(
    *,
    order_id: str,
    item_id: str,
    opened: bool | None,
    policy_version: str,
    decision: PolicyDecision | None,
) -> bool:
    """Check whether the runner may publish an eligibility decision for this exact case."""
    raise NotImplementedError
