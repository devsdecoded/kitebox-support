"""Set KITEBOX_EXERCISE_11=solution to check the key."""

import os
import sys
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

def load_exercise(name):
    spec = spec_from_file_location(f"l11_exercise_{name}", Path(__file__).with_name(f"{name}.py"))
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


starter = load_exercise("starter")
implementation = load_exercise("answer_key") if os.environ.get("KITEBOX_EXERCISE_11") == "solution" else starter
PolicyDecision = starter.PolicyDecision
Work = starter.Work
can_publish = implementation.can_publish
next_step = implementation.next_step


@pytest.mark.parametrize(
    ("work", "dispatch", "expected"),
    [
        (Work(1, 2, 1.0), False, "run"),
        (Work(2, 2, 1.0), False, "round_limit"),
        (Work(2, 4, 1.0), True, "run"),
        (Work(2, 5, 1.0), True, "dispatch_limit"),
        (Work(2, 5, 0.0), True, "deadline"),
        (Work(0, 0, -0.1), False, "deadline"),
    ],
)
def test_each_limit_applies_at_its_own_boundary(work, dispatch, expected):
    assert next_step(work, dispatch=dispatch, max_rounds=2, max_calls=5) == expected


DECISION = PolicyDecision("ORDER-A", "TABLET", True, "POLICY-CURRENT", True, "2026-11-24")
REQUEST = dict(order_id="ORDER-A", item_id="TABLET", opened=True, policy_version="POLICY-CURRENT")


def test_code_can_publish_a_matching_decision():
    assert can_publish(**REQUEST, decision=DECISION)
    assert can_publish(**REQUEST, decision=replace(DECISION, eligible=False, deadline=None))


@pytest.mark.parametrize(
    "decision",
    [
        None,
        replace(DECISION, order_id="ORDER-B"),
        replace(DECISION, item_id="CHARGER"),
        replace(DECISION, opened=False),
        replace(DECISION, policy_version="POLICY-OLD"),
    ],
)
def test_inapplicable_receipt_cannot_authorize_an_answer(decision):
    assert not can_publish(**REQUEST, decision=decision)


def test_unknown_opened_state_requires_a_clarification():
    assert not can_publish(**{**REQUEST, "opened": None}, decision=DECISION)
