from kitebox.agent.context import LedgerEntry
from kitebox.agent.tools import ReturnArgs
from lessons.l11_agent_loop.loop import PolicyOutcome, SearchLimits, run_search_loop, verify_policy


def test_model_round_and_search_dispatch_limits_are_separate():
    searched = []

    def search(query, _remaining):
        searched.append(query)
        return [(query, query)]

    batches = iter([["a", "b"], ["c", "d"]])
    run = run_search_loop(
        question="First", select=lambda *_: next(batches), search=search,
        limits=SearchLimits(model_rounds=2, dispatches=4, seconds=10),
    )
    assert run.model_rounds == 2
    assert run.queries == searched == ["First", "a", "b", "c"]
    assert run.stop == "dispatch_limit"


def test_repeat_query_creates_no_progress_without_second_dispatch():
    run = run_search_loop(
        question="widgets", select=lambda *_: ["  WIDGETS "], search=lambda *_: [("a", "a")],
    )
    assert run.queries == ["widgets"]
    assert run.stop == "no_progress"


def test_late_tool_results_are_not_used():
    times = iter([0.0, 0.0, 2.0])
    run = run_search_loop(
        question="widgets", select=lambda *_: None, search=lambda *_: [("a", "a")],
        limits=SearchLimits(seconds=1), clock=lambda: next(times),
    )
    assert run.queries == ["widgets"]
    assert run.evidence == {}
    assert run.stop == "deadline"


def test_no_matching_policy_receipt_never_releases_model_verdict():
    expected = ReturnArgs(order_id="KB-300113", sku="KT11", opened=True)
    calls = [
        LedgerEntry(tool="check_return_eligibility", arguments={"order_id": "KB-300113", "sku": "KC30"},
                    result={"eligible": True, "deadline": "2026-12-07", "ask_customer": []}),
        LedgerEntry(tool="check_return_eligibility",
                    arguments={"order_id": "KB-300113", "sku": "KT11", "opened": False},
                    result={"eligible": True, "deadline": "2026-12-07", "ask_customer": []}),
    ]
    assert verify_policy(calls, expected) == PolicyOutcome(kind="missing_policy")


def test_matching_receipt_is_authoritative_or_requests_clarification():
    expected = ReturnArgs(order_id="KB-300113", sku="KT11")
    calls = [
        LedgerEntry(tool="check_return_eligibility", arguments=expected.model_dump(),
                    result={"eligible": None, "ask_customer": ["Was it opened?"]})
    ]
    assert verify_policy(calls, expected) == PolicyOutcome(kind="clarify", questions=["Was it opened?"])
    calls[0].result = {"eligible": False, "deadline": "2026-11-18", "ask_customer": []}
    assert verify_policy(calls, expected) == PolicyOutcome(kind="decision", eligible=False, deadline="2026-11-18")
