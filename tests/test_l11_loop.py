"""The lesson 11 loop, driven by a scripted model so every path is exact."""

import json
from types import SimpleNamespace

from lessons.l11_agent_loop import minimal
from lessons.l11_agent_loop.agent import HAND_OFF, Limits, run_agent


def call(name, arguments="{}", id="c1"):
    return SimpleNamespace(id=id, function=SimpleNamespace(name=name, arguments=arguments))


def reply(text="", *calls):
    return SimpleNamespace(content=text, tool_calls=list(calls) or None)


def scripted(*replies):
    queue = list(replies)
    return lambda messages: queue.pop(0) if len(queue) > 1 else queue[0]


def start():
    return [{"role": "user", "content": "Can I still return my tablet?"}]


def test_a_reply_without_tool_calls_ends_the_loop():
    outcome = run_agent(start(), scripted(reply("Which order?")), lambda name, args: {})
    assert (outcome.reason, outcome.text, outcome.turns) == ("answered", "Which order?", 1)


def test_every_requested_call_gets_one_result_under_its_own_id():
    model = scripted(reply("", call("get_order", id="a"), call("get_tracking", id="b")), reply("Done."))
    outcome = run_agent(start(), model, lambda name, args: {"tool": name})
    requested = [c["id"] for m in outcome.messages for c in m.get("tool_calls", [])]
    answered = [m["tool_call_id"] for m in outcome.messages if m["role"] == "tool"]
    assert requested == answered == ["a", "b"]


def test_a_crashing_tool_still_returns_a_result():
    def broken(name, args):
        raise TimeoutError

    outcome = run_agent(start(), scripted(reply("", call("get_order")), reply("Sorry.")), broken)
    result = json.loads(outcome.messages[-2]["content"])
    assert result == {"error": "get_order failed: TimeoutError"}


def test_the_turn_limit_stops_a_model_that_keeps_asking():
    answers = iter(range(100))
    outcome = run_agent(start(), scripted(reply("", call("get_tracking"))),
                        lambda name, args: {"scan": next(answers)}, Limits(turns=3))
    assert (outcome.reason, outcome.turns, outcome.text) == ("turn_limit", 3, HAND_OFF)


def test_the_same_call_with_the_same_result_stops_early():
    model = scripted(reply("", call("get_tracking", '{"order_id": "KB-300113"}')))
    outcome = run_agent(start(), model, lambda name, args: {"error": "Try again."}, Limits(turns=8))
    assert (outcome.reason, outcome.turns) == ("no_progress", 3)


def test_the_same_call_with_a_new_result_is_progress():
    scans = iter(["picked up", "in transit", "out for delivery", "delivered"])
    replies = [reply("", call("get_tracking"))] * 4 + [reply("Delivered.")]
    outcome = run_agent(start(), scripted(*replies), lambda name, args: {"scan": next(scans)})
    assert (outcome.reason, outcome.turns) == ("answered", 5)


def test_argument_order_does_not_hide_a_repeat():
    replies = [reply("", call("t", '{"a": 1, "b": 2}')), reply("", call("t", '{"b":2,"a":1}'))] * 2
    outcome = run_agent(start(), scripted(*replies), lambda name, args: {"ok": False})
    assert outcome.reason == "no_progress"


def test_no_new_turn_starts_after_the_time_budget():
    clock = iter([0.0, 0.0, 61.0]).__next__
    outcome = run_agent(start(), scripted(reply("", call("t"))), lambda name, args: {}, Limits(), clock)
    assert (outcome.reason, outcome.turns) == ("out_of_time", 1)


def test_the_smallest_loop_shown_first_behaves_the_same_on_the_happy_path():
    messages = start()
    model = scripted(reply("", call("get_order", id="a")), reply("Done."))
    assert minimal.run_agent(messages, model, lambda name, args: {"ok": True}) == "Done."
    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "assistant"]
