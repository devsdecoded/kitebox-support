"""Run: pytest exercises/04-chunking  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_04_chunking", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

PAGE = Path(__file__).with_name("help_page.md").read_text(encoding="utf-8")
SIZE = 300
FACTS = [
    "Opened items can be returned within 14 days of delivery, but a 15% restocking fee is deducted from the refund.",
    "Unopened items can be returned within 30 days of delivery.",
    "Loose batteries cannot be returned once opened",
]


def words(pieces: list[str]) -> list[str]:
    return " ".join(pieces).split()


def test_text_that_fits_is_one_piece():
    assert starter.recursive_split("A short note.", 100) == ["A short note."]


def test_paragraphs_are_kept_apart_when_they_do_not_fit_together():
    text = "First paragraph here.\n\nSecond paragraph here."
    assert starter.recursive_split(text, 30) == ["First paragraph here.", "Second paragraph here."]


def test_small_paragraphs_are_packed_together_with_the_same_separator():
    text = "aaaa\n\nbbbb\n\ncccc"
    assert starter.recursive_split(text, 12) == ["aaaa\n\nbbbb", "cccc"]


def test_a_paragraph_that_is_too_long_falls_back_to_lines():
    text = "line one is here\nline two is here\nline three is here"
    assert starter.recursive_split(text, 35) == ["line one is here\nline two is here", "line three is here"]


def test_a_line_that_is_too_long_falls_back_to_whole_sentences():
    a, b, c = "Return it within 14 days.", "We refund the card you paid with.", "Refunds take 5 business days."
    pieces = starter.recursive_split(f"{a} {b} {c}", 70)
    assert pieces == [f"{a} {b}", c]


def test_a_sentence_that_is_too_long_falls_back_to_words():
    text = "alpha beta gamma delta epsilon zeta eta theta"
    assert starter.recursive_split(text, 20) == ["alpha beta gamma", "delta epsilon zeta", "eta theta"]


def test_one_word_longer_than_the_limit_is_cut_by_characters():
    assert starter.recursive_split("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]


def test_every_piece_fits_and_no_word_is_lost():
    for size in (60, 120, 300):
        pieces = starter.recursive_split(PAGE, size)
        assert all(0 < len(p) <= size for p in pieces)
        assert words(pieces) == PAGE.split()


def test_survival_is_the_share_of_quotes_found_whole():
    chunks = ["Returns take 14 days.", "Refunds take 5 days."]
    assert starter.evidence_survival(chunks, ["returns take 14 days"]) == 1.0
    assert starter.evidence_survival(chunks, ["returns take 14 days", "refunds take 9 days"]) == 0.5
    assert starter.evidence_survival(chunks, ["nothing here"]) == 0.0


def test_a_quote_cut_between_two_chunks_does_not_survive():
    chunks = ["Returns take 14", "days. Refunds take 5 days."]
    assert starter.evidence_survival(chunks, ["returns take 14 days"]) == 0.0


def test_survival_ignores_case_markdown_and_spacing():
    assert starter.evidence_survival(["**Returns**  TAKE\n14 days"], ["returns take 14 days"]) == 1.0


def test_the_fixed_cut_splits_a_fact_that_the_recursive_splitter_keeps_whole():
    fixed = starter.evidence_survival(starter.fixed_chunks(PAGE, SIZE), FACTS)
    recursive = starter.evidence_survival(starter.recursive_split(PAGE, SIZE), FACTS)
    assert fixed < 1.0
    assert recursive == pytest.approx(1.0)
