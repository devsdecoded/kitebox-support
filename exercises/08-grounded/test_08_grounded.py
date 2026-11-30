"""Run: pytest exercises/08-grounded  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_08_grounded", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

# Two excerpts were shown for one question. Nothing else was.
EXCERPTS = {
    "returns-us#2": "Most items can be returned within 30 days of delivery.",
    "promo-codes#1": "Promo codes cannot be used on gift cards or Kitebox Plus memberships.",
}
SHOWN = list(EXCERPTS)


def test_brackets_and_spaces_around_an_id_are_not_part_of_it():
    assert starter.clean_id("[returns-us#2]") == "returns-us#2"
    assert starter.clean_id("  returns-us#2. ") == "returns-us#2"
    assert starter.clean_id('"(promo-codes#1)"') == "promo-codes#1"


def test_the_inside_of_an_id_is_left_alone():
    # the dash, the hash sign and the digit are the id itself
    assert starter.clean_id("returns-us#2") == "returns-us#2"


def test_a_real_id_in_brackets_is_a_known_id():
    # an exact comparison would call "[returns-us#2]" an id that was never shown
    assert starter.known_ids(["[returns-us#2]"], SHOWN) == (["returns-us#2"], [])


def test_an_id_that_was_never_shown_is_kept_as_the_model_wrote_it():
    assert starter.known_ids(["returns-us#2", "[returns-eu#9]"], SHOWN) == (["returns-us#2"], ["[returns-eu#9]"])


def test_an_id_cited_twice_is_listed_once_and_the_order_is_kept():
    cited = ["promo-codes#1", "[returns-us#2]", "promo-codes#1"]
    assert starter.known_ids(cited, SHOWN) == (["promo-codes#1", "returns-us#2"], [])


def test_a_quote_copied_from_the_excerpt_is_found():
    assert starter.quote_found("returned within 30 days of delivery", EXCERPTS["returns-us#2"])


def test_case_and_extra_spaces_do_not_hide_a_quote():
    assert starter.quote_found("Returned   within 30 DAYS of delivery", EXCERPTS["returns-us#2"])


def test_bold_marks_in_the_page_do_not_hide_a_quote():
    # the page writes "**90 days**," and the model copied it without the asterisks: deleting the marks (not turning them
    # into spaces) is what keeps "90 days," together
    page = "A replacement is covered for the rest of the original warranty, or for **90 days**, whichever is longer."
    assert starter.quote_found("for the rest of the original warranty, or for 90 days, whichever is longer.", page)


def test_a_changed_number_is_not_a_quote():
    # 60 instead of 30: the words around it are right, the quote is not in the excerpt
    assert not starter.quote_found("returned within 60 days of delivery", EXCERPTS["returns-us#2"])


def test_a_very_short_quote_proves_nothing():
    # "30 days" is 7 characters: it is in the excerpt, and in many others
    assert not starter.quote_found("30 days", EXCERPTS["returns-us#2"])
    assert not starter.quote_found("  30 days    ", EXCERPTS["returns-us#2"])


GOOD = {"answerable": True, "answer": "You have 30 days from delivery.",
        "citations": [{"id": "[returns-us#2]", "quote": "returned within 30 days of delivery"}]}
# the id is real, the quote is from the OTHER excerpt
WRONG_PLACE = {"answerable": True, "answer": "You have 30 days from delivery.",
               "citations": [{"id": "promo-codes#1", "quote": "returned within 30 days of delivery"}]}
# the id was never shown
UNKNOWN = {"answerable": True, "answer": "You have 60 days.",
           "citations": [{"id": "returns-eu#9", "quote": "returned within 60 days of delivery"}]}
NOT_ANSWERABLE = {"answerable": False, "answer": "", "citations": []}


def test_with_no_gate_every_answer_is_sent():
    for reply in (GOOD, WRONG_PLACE, UNKNOWN):
        assert starter.what_to_send(reply, EXCERPTS, "none") == reply["answer"]


def test_the_id_gate_stops_only_an_id_that_was_never_shown():
    assert starter.what_to_send(GOOD, EXCERPTS, "id") == GOOD["answer"]
    assert starter.what_to_send(WRONG_PLACE, EXCERPTS, "id") == WRONG_PLACE["answer"]  # the id is real
    assert starter.what_to_send(UNKNOWN, EXCERPTS, "id") == starter.HANDOFF


def test_the_quote_gate_needs_the_quote_in_the_excerpt_it_names():
    assert starter.what_to_send(GOOD, EXCERPTS, "quote") == GOOD["answer"]
    assert starter.what_to_send(WRONG_PLACE, EXCERPTS, "quote") == starter.HANDOFF
    assert starter.what_to_send(UNKNOWN, EXCERPTS, "quote") == starter.HANDOFF


def test_one_good_citation_is_enough_for_the_quote_gate():
    mixed = {"answerable": True, "answer": "You have 30 days from delivery.",
             "citations": WRONG_PLACE["citations"] + GOOD["citations"]}
    assert starter.what_to_send(mixed, EXCERPTS, "quote") == mixed["answer"]


def test_not_answerable_or_an_empty_answer_is_a_hand_off_under_every_gate():
    empty = {"answerable": True, "answer": "   ", "citations": GOOD["citations"]}
    for gate in ("none", "id", "quote"):
        assert starter.what_to_send(NOT_ANSWERABLE, EXCERPTS, gate) == starter.HANDOFF
        assert starter.what_to_send(empty, EXCERPTS, gate) == starter.HANDOFF


def test_an_unknown_gate_is_an_error():
    with pytest.raises(ValueError):
        starter.what_to_send(GOOD, EXCERPTS, "everything")


# Six replies as the judge graded them, and whether a gate let each one through.
VERDICTS = ["correct", "correct", "incorrect", "partial", "incorrect", "correct"]
SENT = [True, False, False, True, True, True]
# By hand: right sent = replies 1 and 6 (2); right lost = reply 2 (1); wrong stopped = reply 3 (1);
#          wrong sent = reply 5 (1); reply 4 is partial and is in none of the four.


def test_a_gate_is_judged_by_what_it_stops_and_what_it_costs():
    assert starter.gate_report(VERDICTS, SENT) == {"right sent": 2, "wrong sent": 1, "right lost": 1, "wrong stopped": 1}


def test_with_no_gate_nothing_is_lost_and_nothing_is_stopped():
    assert starter.gate_report(VERDICTS, [True] * 6) == {"right sent": 3, "wrong sent": 2, "right lost": 0, "wrong stopped": 0}
