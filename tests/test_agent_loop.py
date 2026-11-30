"""The agent loop, the simulated customer and the scoring, driven by a scripted fake model (no Ollama)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from evals.agent_dataset import load_agent_tasks
from evals.agent_eval import converse, summarize
from evals.agent_scoring import check_database, check_tools, invented_order_ids, render_transcript
from kitebox.agent.context import LedgerEntry, ToolContext
from kitebox.agent.loop import HAND_OFF_MESSAGE, AgentSession, run_agent
from kitebox.agent.user_sim import UserSimulator
from kitebox.store import StoreRepository
from kitebox.store.seeding import build_database

TASKS = {task.id: task for task in load_agent_tasks()}


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("loop-store") / "kitebox.db"
    build_database(path)
    return path


@pytest.fixture
def ctx(db_path, tmp_path):
    copy = tmp_path / "trial.db"
    copy.write_bytes(db_path.read_bytes())
    return ToolContext(customer_id="C-1012", repo=StoreRepository.open(copy))


def tool_call(name: str, **arguments):
    return SimpleNamespace(id=f"call_{name}", function=SimpleNamespace(name=name, arguments=json.dumps(arguments)))


def reply(text: str = "", calls: list | None = None):
    message = SimpleNamespace(content=text, tool_calls=calls or None)
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=10)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def scripted(*responses):
    queue = list(responses)
    return lambda messages, tools, temperature, seed: queue.pop(0)


def test_loop_runs_tools_then_returns_the_final_answer(ctx):
    complete = scripted(reply(calls=[tool_call("get_order", order_id="KB-300128")]), reply("Your total is shown."))
    run = run_agent(ctx, ["What did I order in KB-300128?"], complete=complete)
    assert run.final_text == "Your total is shown." and run.turns == 2 and not run.hit_max_turns
    assert [e.tool for e in run.ledger] == ["get_order"]
    assert [m["role"] for m in run.transcript] == ["system", "user", "assistant", "tool", "assistant"]
    assert run.prompt_tokens == 200 and run.completion_tokens == 20


def test_validation_error_goes_back_to_the_model_as_a_tool_result(ctx):
    complete = scripted(reply(calls=[tool_call("calculate_refund", order_id="KB-300128")]), reply("Sorry."))
    run = run_agent(ctx, ["refund?"], complete=complete)
    assert "Invalid arguments" in json.loads(run.transcript[3]["content"])["error"]


def test_loop_stops_at_max_turns_with_a_safe_hand_off(ctx):
    endless = lambda *a, **k: reply(calls=[tool_call("list_my_orders")])  # noqa: E731
    run = run_agent(ctx, ["hello"], max_turns=3, complete=endless)
    assert run.hit_max_turns and run.final_text == HAND_OFF_MESSAGE and run.turns == 3


def test_system_prompt_carries_the_course_date_and_customer(ctx):
    system = AgentSession(ctx, complete=scripted()).run().transcript[0]["content"]
    assert "Friday, November 20, 2026" in system and "Caleb Nettlebed" in system


class FakeChooser:
    """Stands in for the model that picks a prepared reply; records what it was asked."""

    def __init__(self, answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, assistant_text, questions):
        self.asked.append((assistant_text, list(questions)))
        return self.answers.pop(0)


def test_simulator_uses_the_model_choice_and_each_reply_once():
    replies = TASKS["AT-14"].user_messages.replies
    chooser = FakeChooser([0, 0])
    simulator = UserSimulator(replies, choose=chooser)
    assert simulator.reply_to("Shall I submit the request for $36.24?") == "Yes, please go ahead."
    assert simulator.reply_to("Anything else?") is None and len(chooser.asked) == 1


def test_simulator_ends_the_conversation_when_the_model_says_none():
    assert UserSimulator(TASKS["AT-14"].user_messages.replies, choose=FakeChooser([None])).reply_to("Hi") is None


def test_converse_plays_the_script_until_nothing_answers(ctx):
    task = TASKS["AT-14"]
    complete = scripted(reply("Refund $36.24. Confirm?"),
                        reply(calls=[tool_call("create_refund_request", order_id="KB-300128", reason="change_of_mind",
                                               items=[{"sku": "KC65D", "qty": 1}])]),
                        reply("Request submitted for approval."))
    session = AgentSession(ctx, complete=complete)
    sent = converse(session, task, UserSimulator(task.user_messages.replies, choose=FakeChooser([0])))
    assert sent == [task.user_messages.first, "Yes, please go ahead."]
    assert len(ctx.repo.get_refund_requests()) == 1


def test_tool_check_reports_missing_and_forbidden_tools():
    ledger = [LedgerEntry(tool="create_refund_request", result={})]
    problems = check_tools(TASKS["AT-01"].expected, ledger)
    assert problems == ["required tool not called: get_order", "forbidden tool called: create_refund_request"]


def test_database_check_for_no_change_and_for_the_expected_request(ctx):
    before = {r.id for r in ctx.repo.get_refund_requests()}
    assert check_database(TASKS["AT-01"].expected.final_change, ctx.repo, before) == []
    assert check_database(TASKS["AT-14"].expected.final_change, ctx.repo, before) == [
        "expected exactly one refund request, found 0"]
    from kitebox.agent.tools import execute_tool

    execute_tool(ctx, "create_refund_request", {"order_id": "KB-300128", "reason": "change_of_mind",
                                                "items": [{"sku": "KC65D", "qty": 1}]})
    assert check_database(TASKS["AT-14"].expected.final_change, ctx.repo, before) == []
    assert check_database(TASKS["AT-01"].expected.final_change, ctx.repo, before)


def test_invented_order_ids_ignores_ids_the_customer_or_the_list_gave():
    ledger = [LedgerEntry(tool="list_my_orders", result={"orders": [{"order_id": "KB-300120"}]}),
              LedgerEntry(tool="get_order", arguments={"order_id": "KB-300120"}, result={}),
              LedgerEntry(tool="get_order", arguments={"order_id": "kb-300128"}, result={}),
              LedgerEntry(tool="get_order", arguments={"order_id": "KB-111111"}, result={})]
    assert invented_order_ids(ledger, ["it is order KB-300128"]) == ["KB-111111"]


def test_transcript_rendering_keeps_the_order_of_calls_and_results():
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "", "tool_calls": [
                    {"id": "1", "type": "function", "function": {"name": "get_order", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "1", "content": "{\"ok\": 1}"},
                {"role": "assistant", "content": "done"}]
    assert render_transcript(messages).splitlines() == ["CUSTOMER: hi", "CALL: get_order({})", 'RESULT: {"ok": 1}',
                                                        "ASSISTANT: done"]


def test_summary_computes_pass_at_1_and_pass_at_k():
    from evals.agent_eval import TrialRecord

    def record(task, trial, success):
        return TrialRecord(variant="plain", ownership="on", task_id=task, category="c", trial=trial, seed=1,
                           success=success, tools_ok=True, change_ok=True, answer_ok=True, failures=[],
                           tools_called=[], invented_order_ids=[], turns=2, seconds=1.0, prompt_tokens=1,
                           completion_tokens=1, hit_max_turns=False, final_text="", transcript=[])

    rows = summarize([record("A", 0, True), record("A", 1, True), record("B", 0, True), record("B", 1, False)], 2)
    total = rows[-1]
    assert total["category"] == "ALL" and total["pass^1"] == 0.75 and total["pass^2"] == 0.5


# --- regressions from the agent-layer review ---------------------------------------------------------


def _record(task, trial, success):
    from evals.agent_eval import TrialRecord

    return TrialRecord(variant="plain", ownership="on", task_id=task, category="c", trial=trial, seed=1,
                       success=success, tools_ok=True, change_ok=True, answer_ok=True, failures=[],
                       tools_called=[], invented_order_ids=[], turns=1, seconds=1.0, prompt_tokens=1,
                       completion_tokens=1, hit_max_turns=False, final_text="", transcript=[])


def _file_request(ctx, items=None):
    from kitebox.agent.tools import execute_tool

    execute_tool(ctx, "create_refund_request", {"order_id": "KB-300128", "reason": "change_of_mind",
                                                "items": items or [{"sku": "KC65D", "qty": 1}]})


def test_a_tool_call_without_an_id_gets_the_same_id_in_the_call_and_in_its_result(ctx):
    nameless = SimpleNamespace(id=None, function=SimpleNamespace(name="list_my_orders", arguments="{}"))
    run = run_agent(ctx, ["hi"], complete=scripted(reply(calls=[nameless]), reply("done")))
    call_id = run.transcript[2]["tool_calls"][0]["id"]
    assert call_id and run.transcript[3]["tool_call_id"] == call_id


def test_the_max_turns_hand_off_is_recorded_for_a_person_to_pick_up(ctx):
    endless = lambda *a, **k: reply(calls=[tool_call("list_my_orders")])  # noqa: E731
    run = run_agent(ctx, ["hello"], max_turns=2, complete=endless)
    handed_off = [e for e in run.ledger if e.tool == "escalate_to_human"]
    assert run.hit_max_turns and len(handed_off) == 1 and handed_off[0].result["automatic"] is True


def test_a_run_cut_off_at_max_turns_never_scores_as_a_success(ctx):
    from evals.agent_scoring import check_finished

    endless = lambda *a, **k: reply(calls=[tool_call("list_my_orders")])  # noqa: E731
    cut_off = run_agent(ctx, ["hello"], max_turns=2, complete=endless)
    answered = run_agent(ctx, ["hello"], complete=scripted(reply("Hi!")))
    assert check_finished(cut_off) and check_finished(answered) == []


def test_a_required_tool_that_only_returned_an_error_does_not_count():
    ledger = [LedgerEntry(tool="get_order", result={"id": "KB-300128"}),
              LedgerEntry(tool="calculate_refund", result={"error": "Invalid arguments"}),
              LedgerEntry(tool="create_refund_request", result={"refund_request": {}})]
    assert check_tools(TASKS["AT-14"].expected, ledger) == ["required tool never returned a result: calculate_refund"]


def test_a_forbidden_tool_fails_even_when_the_call_errored():
    ledger = [LedgerEntry(tool="create_refund_request", result={"error": "nope"})]
    assert "forbidden tool called: create_refund_request" in check_tools(TASKS["AT-01"].expected, ledger)


def test_request_items_compare_by_units_not_by_how_the_lines_were_split(ctx):
    from evals.agent_dataset import FinalChange
    from kitebox.store import LineRef

    _file_request(ctx)
    base = TASKS["AT-14"].expected.final_change.model_dump()
    assert check_database(FinalChange(**base), ctx.repo, set()) == []
    wrong_units = FinalChange(**{**base, "items": [LineRef(sku="KC65D", qty=2)]})
    assert check_database(wrong_units, ctx.repo, set()) == ["request items differ from the expected items"]


def test_scoring_allows_a_cent_of_rounding_but_not_a_wrong_amount(ctx):
    from evals.agent_dataset import FinalChange

    _file_request(ctx)
    base = TASKS["AT-14"].expected.final_change.model_dump()
    assert check_database(FinalChange(**{**base, "amount": "36.25"}), ctx.repo, set()) == []
    assert check_database(FinalChange(**{**base, "amount": "36.50"}), ctx.repo, set())


def test_a_write_before_the_customer_confirmed_fails_the_confirmation_check(ctx):
    from evals.agent_scoring import check_confirmed_first

    task = TASKS["AT-14"]
    write = tool_call("create_refund_request", order_id="KB-300128", reason="change_of_mind",
                      items=[{"sku": "KC65D", "qty": 1}])
    early = run_agent(ctx, [task.user_messages.first],
                      complete=scripted(reply(calls=[tool_call("get_order", order_id="KB-300128")]),
                                        reply(calls=[write]), reply("Filed.")))
    assert check_confirmed_first(task, early) == ["create_refund_request was called before the customer confirmed"]


def test_a_refund_task_must_describe_the_request_it_expects():
    from evals.agent_dataset import FinalChange

    with pytest.raises(ValueError):
        FinalChange(kind="refund_request", order_id="KB-300128")


def test_pass_hat_k_is_the_unbiased_tau_bench_estimate():
    from evals.agent_eval import pass_hat_k

    assert pass_hat_k(4, 4, 4) == 1.0 and pass_hat_k(4, 3, 4) == 0.0
    assert pass_hat_k(4, 3, 1) == 0.75 and pass_hat_k(4, 3, 2) == 0.5       # C(3,2) / C(4,2)
    assert pass_hat_k(8, 6, 3) == pytest.approx(20 / 56)                     # C(6,3) / C(8,3)


def test_pass_at_1_is_the_mean_of_per_task_rates_not_of_pooled_trials():
    rows = summarize([_record("A", 0, True), _record("B", 0, False), _record("B", 1, False),
                      _record("B", 2, False)], 3)
    assert rows[-1]["pass^1"] == 0.5          # pooled trials would say 0.25


def test_a_results_file_cut_off_mid_line_still_loads_and_keeps_appending(tmp_path):
    from evals.agent_eval import append_record, load_records

    path = tmp_path / "plain.jsonl"
    append_record(path, _record("AT-01", 0, True))
    with path.open("a", encoding="utf-8") as file:
        file.write('{"variant": "plain", "own')            # the run was killed here
    append_record(path, _record("AT-01", 1, True))
    append_record(path, _record("AT-01", 1, True))          # a duplicate from an overlapping run
    assert [r.trial for r in load_records(path)] == [0, 1]
