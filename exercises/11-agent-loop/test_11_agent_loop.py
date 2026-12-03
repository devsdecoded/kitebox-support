"""Set KITEBOX_EXERCISE_11=solution to check the key."""

import json
import os
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

NAME = "answer_key" if os.environ.get("KITEBOX_EXERCISE_11") == "solution" else "starter"
spec = spec_from_file_location(f"l11_exercise_{NAME}", Path(__file__).with_name(f"{NAME}.py"))
exercise = module_from_spec(spec)
spec.loader.exec_module(exercise)


def wants(*calls, id_prefix="c"):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"{id_prefix}{i}", "name": name, "arguments": args} for i, (name, args) in enumerate(calls)]}


def says(text):
    return {"role": "assistant", "content": text}


def scripted(*replies):
    queue = list(replies)
    return lambda messages: queue.pop(0) if len(queue) > 1 else queue[0]


def test_a_reply_without_tool_calls_ends_the_loop():
    assert exercise.run_agent([], scripted(says("Which order?")), lambda n, a: {}) == ("answered", "Which order?")


def test_the_model_sees_its_request_and_one_result_per_call():
    messages = []
    model = scripted(wants(("get_order", {}), ("get_tracking", {})), says("Done."))
    exercise.run_agent(messages, model, lambda name, args: {"tool": name})
    assert [m["role"] for m in messages] == ["assistant", "tool", "tool", "assistant"]
    assert [m["tool_call_id"] for m in messages if m["role"] == "tool"] == ["c0", "c1"]


def test_a_crashing_tool_is_reported_to_the_model():
    def broken(name, args):
        raise TimeoutError

    messages = []
    reason, _ = exercise.run_agent(messages, scripted(wants(("get_order", {})), says("Sorry.")), broken)
    assert reason == "answered"
    assert "error" in json.loads(messages[1]["content"])


def test_the_turn_limit_stops_a_model_that_never_replies():
    number = iter(range(100))
    result = exercise.run_agent([], scripted(wants(("t", {}))), lambda n, a: {"n": next(number)}, max_turns=3)
    assert result == ("turn_limit", exercise.HAND_OFF)
    assert next(number) == 3


def test_the_same_call_and_result_three_times_is_no_progress():
    calls = []
    result = exercise.run_agent([], scripted(wants(("t", {}))), lambda n, a: calls.append(n) or {"error": "down"})
    assert result == ("no_progress", exercise.HAND_OFF)
    assert len(calls) == 3


def test_a_repeated_call_with_new_results_may_continue():
    scans = iter(["picked up", "in transit", "out for delivery", "delivered"])
    model = scripted(*([wants(("t", {}))] * 4), says("Delivered."))
    assert exercise.run_agent([], model, lambda n, a: {"scan": next(scans)}) == ("answered", "Delivered.")
