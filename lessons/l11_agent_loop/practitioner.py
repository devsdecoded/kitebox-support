"""Read-only evidence for the Lesson 11 diagnosis and repair walkthrough."""

from __future__ import annotations

import json
import platform
import sqlite3
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from kitebox.agent.context import ToolContext
from kitebox.agent.loop import AgentSession
from kitebox.agent.tools import ReturnArgs, execute_tool
from kitebox.store.repository import DEFAULT_DB, StoreRepository
from lessons.l11_agent_loop.loop import SearchLimits, run_search_loop, verify_policy
from lessons.l11_agent_loop.probe import ReadStub

ROOT = Path(__file__).resolve().parents[2]
QUESTION = "Can I return this tablet?"


def completion(*, text: str = "", call_ids: tuple[str, ...] = ()) -> SimpleNamespace:
    calls = [
        SimpleNamespace(id=key, function=SimpleNamespace(name="read_mock", arguments=str(index)))
        for index, key in enumerate(call_ids, start=1)
    ]
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=calls))],
        usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0),
    )


def matched_exchange(repo: StoreRepository) -> dict:
    """Record the actual runner input on its next model call, including a refused read."""
    inputs: list[list[dict[str, Any]]] = []

    def ask(messages, _tools, **_sampling):
        inputs.append(json.loads(json.dumps(messages[1:])))
        if len(inputs) == 1:
            return completion(call_ids=("call_order", "call_policy"))
        return completion(text="Only the first read completed.")

    tool = ReadStub(max_dispatches=1)
    session = AgentSession(ToolContext("C-1001", repo), complete=ask, kit=tool)
    session.respond(QUESTION)
    run = session.run()
    actual = inputs[1]
    proposed = [call["id"] for call in actual[1]["tool_calls"]]
    returned = {message["tool_call_id"] for message in actual if message["role"] == "tool"}
    incomplete = actual[:-1]
    missing = [
        key
        for key in proposed
        if key not in {message["tool_call_id"] for message in incomplete if message["role"] == "tool"}
    ]
    assert missing == ["call_policy"]
    assert returned == set(proposed) and tool.dispatched == tool.rejected == 1
    return {
        "scope": "scripted replay, one admitted mock read, one refusal",
        "input_on_next_call": actual,
        "deliberately_dropped_result": {"input": incomplete, "missing_result_ids": missing},
        "fixed_missing_result_ids": [key for key in proposed if key not in returned],
        "model_calls": run.turns,
        "dispatches": tool.dispatched,
        "refusals": tool.rejected,
    }


def policy_replay(repo: StoreRepository) -> dict:
    ctx = ToolContext("C-1001", repo)
    expected = ReturnArgs(order_id="KB-300113", sku="KT11", opened=True, reason="change_of_mind")
    execute_tool(ctx, "get_order", {"order_id": expected.order_id})
    wrong = "You can send back the opened tablet until December 9."
    candidate_reply = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=wrong, tool_calls=[]))],
        usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0),
    )

    runner = AgentSession(ctx, complete=lambda *_args, **_kwargs: candidate_reply)
    actual_reply = runner.respond(QUESTION)
    skipped = verify_policy(ctx.ledger, expected)
    before = [row.model_dump() for row in ctx.ledger]
    for opened in (False, None, True):
        args = expected.model_copy(update={"opened": opened})
        execute_tool(ctx, "check_return_eligibility", args.model_dump(mode="json"))
        if opened is False:
            mismatch = verify_policy(ctx.ledger, expected)
        elif opened is None:
            clarify = verify_policy(ctx.ledger, args)
    corrected = verify_policy(ctx.ledger, expected)
    assert actual_reply == wrong
    assert skipped.kind == mismatch.kind == "missing_policy"
    assert clarify.kind == "clarify" and corrected.eligible is True
    assert corrected.deadline == "2026-11-24"
    return {
        "plain_reply": actual_reply,
        "plain_ledger": before,
        "gate_missing_receipt": asdict(skipped),
        "gate_wrong_condition": asdict(mismatch),
        "gate_missing_condition": asdict(clarify),
        "checked_decision": asdict(corrected),
        "repaired_ledger": [row.model_dump() for row in ctx.ledger],
    }


def validation_replay(repo: StoreRepository) -> list[dict]:
    session_calls = []
    proposals = (
        ("call_unknown", "look_up_order", '{"order_id": "KB-300128"}'),
        ("call_bad_json", "get_order", '{"order_id":'),
        ("call_bad_input", "get_order", "{}"),
        ("call_other_order", "get_order", '{"order_id": "KB-300101"}'),
        ("call_owned_order", "get_order", '{"order_id": "KB-300128"}'),
    )

    def ask(messages, _tools, **_sampling):
        session_calls.append(json.loads(json.dumps(messages[1:])))
        response = completion(text="Finished scripted validation replay.")
        if len(session_calls) == 1:
            response.choices[0].message.tool_calls = [
                SimpleNamespace(id=identifier, function=SimpleNamespace(name=name, arguments=arguments))
                for identifier, name, arguments in proposals
            ]
        return response

    session = AgentSession(ToolContext("C-1012", repo), complete=ask)
    session.respond("Could you help with my order KB-300128?")
    results = [
        {"call_id": message["tool_call_id"], "result": json.loads(message["content"])}
        for message in session_calls[1]
        if message["role"] == "tool"
    ]
    assert [item["call_id"] for item in results] == [proposal[0] for proposal in proposals]
    assert all("error" in row["result"] for row in results[:-1])
    assert results[-1]["result"]["id"] == "KB-300128"
    return results


def retrieval_replay(mode: str) -> dict:
    trace = []
    simulated = 0.0
    catalog = {
        "tablet return": [("returns-overview", "Check the product-specific exception.")],
        "tablet exchange": [("returns-overview", "Check the product-specific exception.")],
        "opened tablet exception": [("tablet-rule", "Opened tablet window: 15 calendar days.")],
    }

    def select(_question, evidence, capacity, remaining):
        first = {
            "duplicate_query": "  Tablet   Return  ",
            "duplicate_evidence": "tablet exchange",
            "new_evidence": "opened tablet exception",
        }.get(mode)
        proposal = [first] if first and "tablet-rule" not in evidence else []
        trace.append(
            {
                "event": "model_proposes",
                "queries": proposal,
                "seen_ids": list(evidence),
                "remaining_dispatches": capacity,
                "seconds_left": remaining,
            }
        )
        return proposal

    def search(query, remaining):
        nonlocal simulated
        trace.append({"event": "read_started", "query": query, "seconds_left": remaining})
        if mode == "late_result":
            simulated = 1.25  # The fake clock advances while the cooperative tool is running.
        result = catalog[query]
        trace.append(
            {"event": "read_returned", "ids": [chunk for chunk, _ in result], "simulated_seconds": simulated}
        )
        return result

    run = run_search_loop("tablet return", select, search, SearchLimits(seconds=1), clock=lambda: simulated)
    trace.append({"event": "run_stopped", "reason": run.stop, "retained_ids": list(run.evidence)})
    if mode == "new_evidence":
        assert run.stop == "finished" and "tablet-rule" in run.evidence and len(run.queries) == 2
    elif mode == "late_result":
        assert run.stop == "deadline" and not run.evidence and len(run.queries) == 1
    else:
        assert run.stop == "no_progress" and len(run.evidence) == 1
        assert len(run.queries) == (1 if mode == "duplicate_query" else 2)
    return {"trace": trace, **asdict(run)}


def report() -> dict:
    uri = DEFAULT_DB.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        repo = StoreRepository(connection)
        return {
            "environment": {
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "pydantic": version("pydantic"),
                "store_sha256": sha256(DEFAULT_DB.read_bytes()).hexdigest(),
                "sources_sha256": {
                    name: sha256((ROOT / name).read_bytes()).hexdigest()
                    for name in (
                        "kitebox/agent/loop.py",
                        "lessons/l11_agent_loop/loop.py",
                        "lessons/l11_agent_loop/practitioner.py",
                    )
                },
            },
            "exchange": matched_exchange(repo),
            "validation": validation_replay(repo),
            "policy": policy_replay(repo),
            "retrieval": {
                mode: retrieval_replay(mode)
                for mode in ("duplicate_query", "duplicate_evidence", "new_evidence", "late_result")
            },
        }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
