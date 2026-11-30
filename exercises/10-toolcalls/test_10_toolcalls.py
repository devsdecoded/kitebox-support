"""Run: pytest exercises/10-toolcalls  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_10_toolcalls", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

SCHEMA = {
    "properties": {
        "order_id": {"type": "string"},
        "reason": {"type": "string", "enum": ["defective", "wrong_item", "change_of_mind"]},
        "qty": {"type": "integer"},
        "opened": {"type": "boolean"},
    },
    "required": ["order_id", "reason"],
}
KNOWN = {"300113", "300102"}


# --- order_digits ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written", ["KB-300113", "kb-300113", "KB300113", "#KB-300113", "KB 300113", "300113",
                                     " KB-300113 ", "Kb-300113."])
def test_every_way_of_writing_an_order_number_gives_its_six_digits(written):
    assert starter.order_digits(written) == "300113"


@pytest.mark.parametrize("written", ["KB-30011", "KB-3001134", "KB-30O113", "KB-", "", "order", "KB-300 113"])
def test_a_number_that_is_not_six_digits_long_is_not_repaired(written):
    assert starter.order_digits(written) is None


# --- known_order_digits ----------------------------------------------------------------------------------------------


def test_the_customer_and_the_order_list_are_the_two_places_a_number_may_come_from():
    known = starter.known_order_digits(["where is KB-300113?", "and 300105 too"], ["KB-300102"])
    assert known == {"300113", "300105", "300102"}


def test_seven_digits_do_not_hide_a_six_digit_number():
    assert starter.known_order_digits(["KB-3001134 please"], []) == set()


def test_nothing_is_known_before_anyone_said_anything():
    assert starter.known_order_digits([], []) == set()


# --- check_order_number ----------------------------------------------------------------------------------------------


def test_a_known_number_may_be_used_however_it_is_written():
    assert starter.check_order_number("kb-300113", KNOWN) is None


def test_a_number_in_the_wrong_shape_gets_the_format_message():
    kind, message = starter.check_order_number("KB-30011", KNOWN)
    assert kind == "bad-id-format"
    assert message == "Order numbers look like KB-123456. Ask the customer to check theirs."


def test_a_number_nobody_gave_names_itself_and_says_what_to_do():
    kind, message = starter.check_order_number("KB-300199", KNOWN)
    assert kind == "invented-id"
    assert message.startswith("Order number KB-300199 was not given by the customer or returned by a tool.")
    assert "list_my_orders" in message and "ask the customer" in message


# --- argument_problems -----------------------------------------------------------------------------------------------


def test_a_correct_call_has_no_problems():
    assert starter.argument_problems({"order_id": "KB-300113", "reason": "defective", "qty": 2, "opened": False},
                                     SCHEMA) == []


def test_a_wrong_argument_name_lists_the_names_that_exist():
    problems = starter.argument_problems({"id": "KB-300113", "reason": "defective"}, SCHEMA)
    assert problems[0] == ("wrong-arg-name", "id: unknown argument, the arguments are order_id, reason, qty, opened")


def test_a_missing_required_argument_is_named_and_an_optional_one_may_be_missing():
    problems = starter.argument_problems({"order_id": "KB-300113"}, SCHEMA)
    assert problems == [("missing-arg", "reason: required")]


def test_a_value_outside_the_allowed_list_shows_the_list():
    problems = starter.argument_problems({"order_id": "KB-300113", "reason": "broken"}, SCHEMA)
    assert problems == [("bad-value", "reason: 'broken' is not one of defective, wrong_item, change_of_mind")]


def test_text_for_a_number_is_a_type_problem():
    problems = starter.argument_problems({"order_id": "KB-300113", "reason": "defective", "qty": "two"}, SCHEMA)
    assert problems == [("bad-type", "qty: expected integer")]


def test_a_boolean_is_not_an_integer_even_though_python_says_it_is():
    problems = starter.argument_problems({"order_id": "KB-300113", "reason": "defective", "qty": True}, SCHEMA)
    assert problems == [("bad-type", "qty: expected integer")]


def test_a_number_is_not_text_and_text_is_not_a_boolean():
    problems = starter.argument_problems({"order_id": 300113, "reason": "defective", "opened": "yes"}, SCHEMA)
    assert problems == [("bad-type", "order_id: expected string"), ("bad-type", "opened: expected boolean")]


def test_problems_come_in_the_documented_order():
    # unknown names first, then missing arguments, then each property in the schema's order (reason before qty)
    kinds = [kind for kind, _ in starter.argument_problems({"id": 1, "qty": "x", "reason": "broken"}, SCHEMA)]
    assert kinds == ["wrong-arg-name", "missing-arg", "bad-value", "bad-type"]


# --- classify_call ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("arguments, kind", [
    ({"order_id": "KB-300113", "reason": "defective"}, "ok"),
    ({"order_id": "kb300113", "reason": "defective"}, "ok"),
    ({"id": "KB-300113", "reason": "defective"}, "wrong-arg-name"),
    ({"order_id": "KB-300113"}, "missing-arg"),
    ({"order_id": "KB-300113", "reason": "defective", "qty": "2"}, "bad-type"),
    ({"order_id": "KB-300113", "reason": "broken"}, "bad-value"),
    ({"order_id": "KB-30011", "reason": "defective"}, "bad-id-format"),
    ({"order_id": "KB-300199", "reason": "defective"}, "invented-id"),
])
def test_each_call_gets_exactly_one_class(arguments, kind):
    assert starter.classify_call(arguments, SCHEMA, KNOWN) == kind


def test_the_earliest_kind_wins_when_a_call_has_several_problems():
    assert starter.classify_call({"id": "KB-300199", "reason": "broken"}, SCHEMA, KNOWN) == "wrong-arg-name"
    assert starter.classify_call({"order_id": "KB-300199", "reason": "broken"}, SCHEMA, KNOWN) == "bad-value"


def test_a_call_without_an_order_number_is_not_checked_for_one():
    schema = {"properties": {"query": {"type": "string"}}, "required": ["query"]}
    assert starter.classify_call({"query": "return window"}, schema, set()) == "ok"
