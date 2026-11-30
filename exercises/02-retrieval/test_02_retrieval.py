"""Run: pytest exercises/02-retrieval  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_02_retrieval", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

CHUNKS = [
    "**Returns** | Opened items can be returned within 14 days.",
    "Shipping is free on orders over $50.",
    "Refunds go back to the card you paid with.\nThey take 5 business days.",
    "KBK30 charger: 30 W, USB-C.",
]


def test_the_closest_direction_wins_even_when_another_vector_is_longer():
    vectors = np.array([[10.0, 10.0], [1.0, 0.1], [0.0, 3.0]])
    query = np.array([1.0, 0.0])
    # A plain dot product would put row 0 first (10 > 1). Cosine ignores length: row 1 points almost the same way.
    assert starter.cosine_top_k(query, vectors, k=1) == [1]


def test_results_come_best_first():
    vectors = np.array([[0.0, 1.0], [1.0, 0.0], [1.0, 1.0]])
    query = np.array([1.0, 0.2])
    assert starter.cosine_top_k(query, vectors, k=3) == [1, 2, 0]


def test_asking_for_more_than_exists_returns_every_row():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]])
    assert sorted(starter.cosine_top_k(np.array([1.0, 1.0]), vectors, k=10)) == [0, 1]


def test_the_ranking_does_not_change_when_every_vector_is_scaled():
    vectors = np.array([[0.2, 0.9, 0.1], [0.9, 0.1, 0.1], [0.5, 0.5, 0.5]])
    query = np.array([0.8, 0.3, 0.1])
    assert starter.cosine_top_k(query, vectors, 3) == starter.cosine_top_k(query * 7, vectors * 0.01, 3)


def test_a_hit_needs_the_quote_inside_the_top_k():
    assert starter.hit_at_k(["returned within 14 days"], CHUNKS, k=1)


def test_evidence_ranked_below_k_is_a_miss():
    ranked = [CHUNKS[1], CHUNKS[3], CHUNKS[0]]
    assert not starter.hit_at_k(["returned within 14 days"], ranked, k=2)
    assert starter.hit_at_k(["returned within 14 days"], ranked, k=3)


def test_every_quote_must_be_found_not_just_one():
    quotes = ["returned within 14 days", "5 business days"]
    assert not starter.hit_at_k(quotes, [CHUNKS[0], CHUNKS[1], CHUNKS[2]], k=2)
    assert starter.hit_at_k(quotes, [CHUNKS[0], CHUNKS[1], CHUNKS[2]], k=3)


def test_two_quotes_in_the_same_chunk_count():
    assert starter.hit_at_k(["card you paid with", "5 business days"], CHUNKS, k=3)


def test_a_quote_cut_between_two_chunks_is_a_miss():
    halves = ["Opened items can be returned", "within 14 days. Shipping is free."]
    assert not starter.hit_at_k(["returned within 14 days"], halves, k=2)


def test_case_markdown_and_spacing_do_not_matter():
    assert starter.hit_at_k(["OPENED items   can be RETURNED"], CHUNKS, k=1)
    assert starter.hit_at_k(["returns opened items"], CHUNKS, k=1)  # the "**" and "|" are ignored
    assert starter.hit_at_k(["Refunds go back to the card you paid with. They take 5 business days."], CHUNKS, k=3)


def test_search_then_check_end_to_end():
    vectors = np.array([[0.9, 0.1, 0.0], [0.0, 0.2, 0.9], [0.1, 0.9, 0.2], [0.3, 0.0, 0.8]])
    question_vector = np.array([0.0, 1.0, 0.1])
    order = starter.cosine_top_k(question_vector, vectors, k=2)
    ranked = [CHUNKS[i] for i in order]
    assert starter.hit_at_k(["5 business days"], ranked, k=1)
    assert not starter.hit_at_k(["returned within 14 days"], ranked, k=2)
