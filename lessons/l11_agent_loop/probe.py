"""Reproduce the lesson's tool-count and policy precondition failures without a model."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date, datetime
from types import SimpleNamespace

from kitebox.agent.context import ToolContext
from kitebox.agent.loop import AgentSession
from kitebox.agent.tools import ReturnArgs, execute_tool
from kitebox.store.repository import DEFAULT_DB, StoreRepository
from lessons.l11_agent_loop.loop import SearchLimits, run_search_loop, verify_policy


class ReadStub:
    def __init__(self, max_dispatches: int | None = None):
        self.max_dispatches = max_dispatches
        self.dispatched = 0
        self.rejected = 0

    def schemas(self):
        return []

    def execute(self, ctx, name, raw_arguments):
        if self.max_dispatches is not None and self.dispatched >= self.max_dispatches:
            self.rejected += 1
            result = {"error": "No read dispatches left."}
        else:
            self.dispatched += 1
            result = {"value": raw_arguments}
        ctx.record(name, {"argument": raw_arguments}, result)
        return result


def scripted_batch(*_messages, **_sampling):
    calls = [
        SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name="read_mock", arguments=str(i)))
        for i in range(3)
    ]
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=calls))],
        usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0),
    )


def report() -> dict:
    uri = DEFAULT_DB.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        repo = StoreRepository(connection)
        open_kit = ReadStub()
        baseline = AgentSession(
            ToolContext("C-1001", repo), max_turns=2, complete=scripted_batch, kit=open_kit
        )
        baseline.respond("Tell me what the store records say.")
        recorded = baseline.run()
        guarded_kit = ReadStub(max_dispatches=5)
        guarded = AgentSession(
            ToolContext("C-1001", repo), max_turns=2, complete=scripted_batch, kit=guarded_kit
        )
        guarded.respond("Tell me what the store records say.")
        guarded_recorded = guarded.run()
        batches = iter([["B", "C", "D"], ["E", "F", "G"]])
        bounded = run_search_loop(
            "A", lambda *_: next(batches), lambda query, _remaining: [(query, query)],
            SearchLimits(model_rounds=2, dispatches=5, seconds=10),
        )

        expected = ReturnArgs(order_id="KB-300113", sku="KT11", opened=True, reason="change_of_mind")
        ctx = ToolContext("C-1001", repo)
        order = execute_tool(ctx, "get_order", {"order_id": expected.order_id})
        candidate = "You can send back the opened tablet until December 9."
        before = verify_policy(ctx.ledger, expected)
        need_info = expected.model_copy(update={"opened": None})
        missing_facts = execute_tool(ctx, "check_return_eligibility", need_info.model_dump(mode="json"))
        clarification = verify_policy(ctx.ledger, need_info)
        actual = execute_tool(ctx, "check_return_eligibility", expected.model_dump(mode="json"))
        decision = verify_policy(ctx.ledger, expected)
        tracking = execute_tool(ctx, "get_tracking", {"order_id": expected.order_id})
        delivered_at = datetime.fromisoformat(next(p["delivered_at"] for p in tracking["packages"] if p["delivered_at"]))
        days_since_delivery = (ctx.today - delivered_at.date()).days
        deadline = date.fromisoformat(decision.deadline) if decision.deadline else None

    return {
        "tool_round_limit": {"model_calls": recorded.turns, "read_dispatches": open_kit.dispatched,
                             "stopped_at_round_cap": recorded.hit_max_turns},
        "separate_dispatch_limit": {"model_calls": guarded_recorded.turns,
                                    "read_dispatches": guarded_kit.dispatched,
                                    "requested": guarded_kit.dispatched + guarded_kit.rejected,
                                    "blocked": guarded_kit.rejected},
        "bounded_retrieval": {"planner_calls": bounded.model_rounds,
                              "read_dispatches_including_first_query": len(bounded.queries), "stop": bounded.stop},
        "policy": {"order_id": expected.order_id, "sku": expected.sku, "order_status": order["status"],
                   "order_placed_at": order["placed_at"], "delivered_at": delivered_at.isoformat(),
                   "today": ctx.today.isoformat(), "days_since_delivery": days_since_delivery,
                   "scripted_unsupported_candidate": candidate, "before": asdict(before),
                   "missing_fact_tool": missing_facts, "clarification": asdict(clarification),
                   "checked_tool": actual, "decision": asdict(decision),
                   "days_until_deadline": (deadline - ctx.today).days if deadline else None},
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))



