"""Run: pytest exercises/01-context  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_01_context", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)


def test_a_prompt_that_fits_is_sent():
    starter.check_before_send(prompt_tokens=3_000, max_tokens=400, num_ctx=4_096)


def test_the_lesson_1_prompt_is_refused_before_sending():
    with pytest.raises(starter.ContextOverflow):
        starter.check_before_send(prompt_tokens=39_052, max_tokens=400, num_ctx=4_096)  # the real lesson-1 numbers


def test_a_reply_that_read_everything_passes():
    starter.assert_fits(sent_tokens=3_500, read_tokens=3_517)  # a few chat-template tokens on top are normal


def test_the_lesson_1_cut_is_caught_after_the_reply():
    with pytest.raises(starter.ContextOverflow):
        starter.assert_fits(sent_tokens=39_052, read_tokens=2_050)
