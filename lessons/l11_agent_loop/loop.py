"""A bounded read-only search loop and the order-policy receipt check used in Lesson 11."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Literal

from pydantic import ValidationError

from kitebox.agent.context import LedgerEntry
from kitebox.agent.tools import ReturnArgs

Evidence = dict[str, str]
Select = Callable[[str, Evidence, int, float], list[str] | None]
Search = Callable[[str, float], Iterable[tuple[str, str]]]
Stop = Literal["finished", "dispatch_limit", "model_round_limit", "deadline", "no_progress"]


@dataclass(frozen=True)
class SearchLimits:
    model_rounds: int = 2
    dispatches: int = 3
    seconds: float = 60


@dataclass
class SearchRun:
    queries: list[str] = field(default_factory=list)
    evidence: Evidence = field(default_factory=dict)
    model_rounds: int = 0
    stop: Stop = "finished"


def run_search_loop(
    question: str,
    select: Select,
    search: Search,
    limits: SearchLimits = SearchLimits(),
    clock: Callable[[], float] = perf_counter,
) -> SearchRun:
    """Start from the user's query, then let a selector inspect evidence and propose the next read."""
    deadline = clock() + limits.seconds
    run = SearchRun()
    existing_queries = set()
    requests = [question]

    while requests:
        progress = False
        for query in requests:
            key = " ".join(query.casefold().split())
            if not key or key in existing_queries:
                continue
            remaining = deadline - clock()
            if remaining <= 0:
                run.stop = "deadline"
                return run
            if len(run.queries) >= limits.dispatches:
                run.stop = "dispatch_limit"
                return run
            existing_queries.add(key)
            run.queries.append(query.strip())
            hits = dict(search(query.strip(), remaining))
            if clock() >= deadline:
                run.stop = "deadline"
                return run
            progress |= bool(hits.keys() - run.evidence.keys())
            run.evidence.update(hits)

        if not progress:
            run.stop = "no_progress"
            return run
        remaining = deadline - clock()
        if remaining <= 0:
            run.stop = "deadline"
            return run
        if len(run.queries) >= limits.dispatches:
            run.stop = "dispatch_limit"
            return run
        if run.model_rounds >= limits.model_rounds:
            run.stop = "model_round_limit"
            return run
        run.model_rounds += 1
        requests = select(question, dict(run.evidence), limits.dispatches - len(run.queries), remaining)
        if clock() >= deadline:
            run.stop = "deadline"
            return run

    return run


@dataclass(frozen=True)
class PolicyOutcome:
    kind: Literal["decision", "clarify", "missing_policy"]
    eligible: bool | None = None
    deadline: str | None = None
    questions: list[str] = field(default_factory=list)


def verify_policy(calls: Iterable[LedgerEntry], expected: ReturnArgs) -> PolicyOutcome:
    """Accept an order decision from the current run's matching checked receipt."""
    for call in reversed(list(calls)):
        if call.tool != "check_return_eligibility" or call.is_error:
            continue
        try:
            args = ReturnArgs.model_validate(call.arguments)
        except ValidationError:
            continue
        if args != expected:
            continue

        result = call.result
        questions = result.get("ask_customer") or []
        if questions:
            return PolicyOutcome(kind="clarify", questions=questions)
        if isinstance(result.get("eligible"), bool):
            return PolicyOutcome(kind="decision", eligible=result["eligible"], deadline=result.get("deadline"))

    return PolicyOutcome(kind="missing_policy")
