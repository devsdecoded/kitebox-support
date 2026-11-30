"""Run: pytest exercises/07-followups  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_07_followups", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

# One short chat. The last message names no product: on its own it could be about anything.
CHAT = [
    ("user", "How do I reset my Kite Buds 2?"),
    ("assistant", "Put both earbuds in the case and hold the button for 10 seconds."),
    ("user", "What about the Pro version?"),
]


def test_the_last_message_alone():
    assert starter.search_text(CHAT, "last") == "What about the Pro version?"


def test_the_customer_turns_pasted_together_leave_the_assistant_out():
    # two customer messages, joined by one space; the assistant's sentence about the case is not in it
    assert starter.search_text(CHAT, "customer") == "How do I reset my Kite Buds 2? What about the Pro version?"


def test_all_turns_in_order():
    assert starter.search_text(CHAT, "all") == (
        "How do I reset my Kite Buds 2? Put both earbuds in the case and hold the button for 10 seconds. "
        "What about the Pro version?")


def test_a_chat_with_one_message_is_the_same_in_every_mode():
    one = [("user", "Do gift cards expire?")]
    assert {starter.search_text(one, mode) for mode in ("last", "customer", "all")} == {"Do gift cards expire?"}


def test_an_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        starter.search_text(CHAT, "everything")


# By hand: the words said in CHAT (lower case) include how, do, i, reset, my, kite, buds, 2, the, pro, version, in, ...
# Rewrite A uses only those words, so nothing is new.
# Rewrite B adds "united" and "states": nobody named a country. ("in" and "the" were said by the assistant.)
def test_a_rewrite_made_of_the_chat_words_adds_nothing():
    assert starter.new_words("How do I reset the Kite Buds 2 Pro?", CHAT) == []


def test_a_made_up_country_shows_up_as_new_words():
    assert starter.new_words("How do I reset the Kite Buds 2 Pro in the United States?", CHAT) == ["states", "united"]


def test_words_are_compared_in_lower_case_and_without_punctuation():
    chat = [("user", "I'm in the US. Can I return earbuds?")]
    # "US?" in the rewrite is the word "us", which the customer said; "opened" is new.
    assert starter.new_words("Can I return opened earbuds in the US?", chat) == ["opened"]


def test_each_new_word_is_listed_once_and_sorted():
    assert starter.new_words("Pro pro PRO zebra apple zebra", [("user", "nothing here")]) == ["apple", "pro", "zebra"]


def test_a_good_rewrite_is_used():
    assert starter.query_or_fallback("How do I reset the Kite Buds 2 Pro?", CHAT) == "How do I reset the Kite Buds 2 Pro?"


def test_no_rewrite_falls_back_to_the_customer_turns():
    pasted = "How do I reset my Kite Buds 2? What about the Pro version?"
    assert starter.query_or_fallback(None, CHAT) == pasted   # the model call failed
    assert starter.query_or_fallback("", CHAT) == pasted     # it answered with nothing
    assert starter.query_or_fallback(" ?! ", CHAT) == pasted  # no letters or digits at all


# Two searches for the same chat: one with the rewrite, one with the pasted customer turns.
#   place:        1   2   3   4
REWRITE_LIST = [31, 32, 33, 34]
TURNS_LIST = [32, 40, 31, 41]
# By hand: 31 (first, place 1), 32 (second, place 1), then place 2: 32 is already in, 40 is new,
#          place 3: 33 is new, 31 is already in, place 4: 34, 41.  ->  [31, 32, 40, 33, 34, 41]


def test_two_lists_are_merged_place_by_place_without_duplicates():
    assert starter.interleave(REWRITE_LIST, TURNS_LIST) == [31, 32, 40, 33, 34, 41]


def test_the_order_of_the_two_lists_matters_for_ties_in_place():
    # second list first: 32, 31, then place 2: 40, (32 in), place 3: (31 in), 33, place 4: 41, 34
    assert starter.interleave(TURNS_LIST, REWRITE_LIST) == [32, 31, 40, 33, 41, 34]


def test_a_shorter_list_ends_and_the_other_goes_on():
    assert starter.interleave([1, 2, 3, 4], [9]) == [1, 9, 2, 3, 4]
    assert starter.interleave([], [5, 6]) == [5, 6]


# Five conversations, solved or not, before and after adding a rewriter.
IDS = ["c1", "c2", "c3", "c4", "c5"]
BEFORE = [True, False, False, True, True]
AFTER = [True, True, True, False, True]
# By hand: c2 and c3 were not solved and now are (gained); c4 was solved and now is not (lost); c1 and c5 did not change.


def test_gained_and_lost_are_listed_by_id():
    assert starter.gained_lost_ids(IDS, BEFORE, AFTER) == (["c2", "c3"], ["c4"])


def test_the_same_run_twice_changes_nothing():
    assert starter.gained_lost_ids(IDS, BEFORE, BEFORE) == ([], [])
