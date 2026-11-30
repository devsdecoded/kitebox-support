"""Run: pytest exercises/05-hybrid  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_05_hybrid", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

# Toy corpus. Tokens: d0 = [kbk30, charger] (2), d1 = [charger, cable, cable] (3), d2 = [cable, warranty] (2).
TOY = ["KBK30 charger", "charger cable cable", "cable warranty"]

# Hand arithmetic (k1 = 1.2, b = 0.75, N = 3 documents, average length = (2 + 3 + 2) / 3 = 7/3):
#   idf of a word found in 1 document:  ln((3 - 1 + 0.5) / (1 + 0.5) + 1) = ln(2.6667) = 0.98083
#   idf of a word found in 2 documents: ln((3 - 2 + 0.5) / (2 + 0.5) + 1) = ln(1.6)    = 0.47000
#   norm of a 2-token document: 1 - 0.75 + 0.75 * 2 / (7/3) = 0.25 + 0.64286 = 0.89286
#   norm of a 3-token document: 1 - 0.75 + 0.75 * 3 / (7/3) = 0.25 + 0.96429 = 1.21429
# Query "kbk30" (only d0 has it, tf = 1):
#   d0 = 0.98083 * 1 * 2.2 / (1 + 1.2 * 0.89286) = 0.98083 * 2.2 / 2.07143 = 1.04171
# Query "charger" (d0 and d1, tf = 1 each):
#   d0 = 0.47000 * 2.2 / (1 + 1.2 * 0.89286) = 0.47000 * 2.2 / 2.07143 = 0.49918
#   d1 = 0.47000 * 2.2 / (1 + 1.2 * 1.21429) = 0.47000 * 2.2 / 2.45714 = 0.42082   (longer document, lower score)
# Query "cable" (d1 has it twice, d2 once):
#   d1 = 0.47000 * 2 * 2.2 / (2 + 1.2 * 1.21429) = 0.47000 * 4.4 / 3.45714 = 0.59819   (twice is better, not double)
#   d2 = 0.47000 * 2.2 / (1 + 1.2 * 0.89286) = 0.49918
# Query "kbk30 charger" adds the two words: d0 = 1.04171 + 0.49918 = 1.54088, d1 = 0.42082.


def test_a_rare_word_scores_high_and_only_in_the_documents_that_have_it():
    assert starter.bm25_scores("kbk30", TOY) == pytest.approx([1.04171, 0.0, 0.0], abs=1e-4)


def test_a_common_word_scores_lower_and_a_longer_document_scores_lower():
    assert starter.bm25_scores("charger", TOY) == pytest.approx([0.49918, 0.42082, 0.0], abs=1e-4)


def test_repeating_a_word_helps_but_less_than_double():
    assert starter.bm25_scores("cable", TOY) == pytest.approx([0.0, 0.59819, 0.49918], abs=1e-4)


def test_the_scores_of_the_query_words_add_up():
    assert starter.bm25_scores("kbk30 charger", TOY) == pytest.approx([1.54088, 0.42082, 0.0], abs=1e-4)


def test_a_word_repeated_in_the_query_counts_once():
    assert starter.bm25_scores("charger charger", TOY) == pytest.approx(starter.bm25_scores("charger", TOY))


def test_a_word_in_no_document_scores_zero_without_crashing():
    assert starter.bm25_scores("zebra", TOY) == [0.0, 0.0, 0.0]


def test_case_and_punctuation_follow_the_course_tokenizer():
    assert starter.bm25_scores("Charger!", TOY) == pytest.approx(starter.bm25_scores("charger", TOY))


def test_b_zero_switches_off_the_length_penalty():
    scores = starter.bm25_scores("charger", TOY, b=0.0)
    assert scores[0] == pytest.approx(scores[1])  # same tf, so the same score once length no longer matters


def test_fusion_of_two_rankings_by_hand():
    # Ranking A: 2, 0, 1.  Ranking B: 0, 3, 2.      (1 / (60 + rank))
    #   doc 0: 1/62 + 1/61 = 0.032522    doc 2: 1/61 + 1/63 = 0.032266
    #   doc 3: 1/62        = 0.016129    doc 1: 1/63        = 0.015873
    assert starter.reciprocal_rank_fusion([[2, 0, 1], [0, 3, 2]]) == [0, 2, 3, 1]


def test_a_document_both_rankings_like_beats_one_only_a_single_ranking_loves():
    merged = starter.reciprocal_rank_fusion([[0, 1, 2], [3, 1, 4]])
    assert merged[0] == 1
    assert set(merged) == {0, 1, 2, 3, 4}


def test_a_smaller_k_rewards_the_top_places_more():
    # Doc 0 is first in one list only; doc 1 is fourth in both lists.
    #   k = 60: doc 0 = 1/61 = 0.0164, doc 1 = 2/64 = 0.0313, so doc 1 wins (agreement beats one first place).
    #   k = 1:  doc 0 = 1/2  = 0.5,    doc 1 = 2/5  = 0.4,    so doc 0 wins (a small k rewards the top place).
    rankings = [[0, 2, 3, 1], [4, 5, 6, 1]]
    merged_60 = starter.reciprocal_rank_fusion(rankings, k=60)
    merged_1 = starter.reciprocal_rank_fusion(rankings, k=1)
    assert merged_60.index(1) < merged_60.index(0)
    assert merged_1.index(0) < merged_1.index(1)


HELP = [
    "How to reset your Kitebox router",
    "Error E-4021 means the charger handshake failed",
    "Charging problems and how to fix them",
    "KBK30 charger specifications and warranty",
]
DENSE_RANKING = [2, 0, 3, 1]  # a toy embedding model: "a code" drifts to charging in general, the real page is last


def rank(scores: list[float]) -> list[int]:
    return sorted(range(len(scores)), key=lambda i: -scores[i])


def test_an_error_code_that_the_dense_ranking_misses_is_found_by_bm25():
    assert DENSE_RANKING[0] != 1
    assert rank(starter.bm25_scores("E-4021", HELP))[0] == 1


def test_hybrid_brings_the_missed_page_back_to_the_top():
    scores = starter.bm25_scores("E-4021", HELP)
    bm25_ranking = [i for i in rank(scores) if scores[i] > 0]  # keyword search lists only pages that match
    assert 1 not in DENSE_RANKING[:3]
    # Page 1: 1/(60+4) from dense + 1/(60+1) from BM25 = 0.0320. Page 2 (dense first): 1/61 = 0.0164.
    assert starter.reciprocal_rank_fusion([DENSE_RANKING, bm25_ranking])[0] == 1


# Score fusion by hand. Meaning scores 0.80 0.70 0.60 0.50 scale to 1, 2/3, 1/3, 0; word scores 9 3 1 to 1, 0.25, 0.
#   weight 0.75: d2 = 0.75,  d0 = 0.5,  d3 = 0.25 + 0.0625 = 0.3125,  d1 = 0.25        -> [2, 0, 3, 1]
#   weight 0.25: d1 = 0.75,  d3 = 0.0833 + 0.1875 = 0.2708,  d2 = 0.25,  d0 = 0.1667   -> [1, 3, 2, 0]
#   weight 0.5:  d1 = 0.5 and d2 = 0.5 tie (smaller number first), d0 = 0.3333, d3 = 0.2917 -> [1, 2, 0, 3]
MEANING = [(2, 0.80), (0, 0.70), (3, 0.60), (1, 0.50)]
WORDS = [(1, 9.0), (3, 3.0), (0, 1.0)]


def test_score_fusion_leaning_on_meaning():
    assert starter.score_fusion(MEANING, WORDS, weight=0.75) == [2, 0, 3, 1]


def test_score_fusion_leaning_on_words():
    assert starter.score_fusion(MEANING, WORDS, weight=0.25) == [1, 3, 2, 0]


def test_score_fusion_breaks_a_tie_by_the_smaller_document_number():
    assert starter.score_fusion(MEANING, WORDS, weight=0.5) == [1, 2, 0, 3]


def test_weight_one_is_meaning_search_alone():
    assert starter.score_fusion(MEANING, WORDS, weight=1.0) == [2, 0, 3, 1]


def test_scales_do_not_matter_only_positions_within_each_list():
    bigger = [(doc, score * 1000) for doc, score in WORDS]
    assert starter.score_fusion(MEANING, bigger, weight=0.75) == starter.score_fusion(MEANING, WORDS, weight=0.75)
