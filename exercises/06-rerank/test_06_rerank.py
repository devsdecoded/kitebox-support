"""Run: pytest exercises/06-rerank  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_06_rerank", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

# Six candidate chunks, in the order the first search ranked them, and the score a reranker gave each one.
#   place in the first list:   1     2     3     4     5     6
FIRST = [10, 11, 12, 13, 14, 15]
SCORES = {10: 0.20, 11: 0.90, 12: 0.20, 13: 0.95, 14: 0.99, 15: 0.50}
# Chunk 14 holds the proof line and has the best score of all, but the first search put it fifth.
HOLDERS = {14}
STATUS = {10: "current", 11: "community", 12: "current", 13: "archived", 14: "current", 15: "current"}

# By hand, depth 4: the reranker reads 10, 11, 12, 13 only.
#   sorted by score: 13 (0.95), 11 (0.90), then 10 and 12 (both 0.20, so they keep their order: 10 before 12)
#   chunks 14 and 15 were never read, so they stay fifth and sixth: [13, 11, 10, 12, 14, 15]
# By hand, depth 6: every chunk is read: 14 (0.99), 13 (0.95), 11 (0.90), 15 (0.50), 10 (0.20), 12 (0.20)


def test_only_the_top_depth_candidates_are_resorted():
    assert starter.rerank(FIRST, SCORES, 4) == [13, 11, 10, 12, 14, 15]


def test_the_best_scored_chunk_stays_low_when_it_is_below_the_depth():
    ranked = starter.rerank(FIRST, SCORES, 4)
    assert ranked.index(14) == 4  # still fifth: the reranker never saw it


def test_a_deeper_reranker_finds_it():
    assert starter.rerank(FIRST, SCORES, 6) == [14, 13, 11, 15, 10, 12]


def test_equal_scores_keep_the_first_search_order():
    assert starter.rerank([12, 10], SCORES, 2) == [12, 10]
    assert starter.rerank([10, 12], SCORES, 2) == [10, 12]


def test_depth_zero_changes_nothing_and_a_large_depth_reads_everything():
    assert starter.rerank(FIRST, SCORES, 0) == FIRST
    assert starter.rerank(FIRST, SCORES, 100) == [14, 13, 11, 15, 10, 12]


def test_rerank_does_not_change_its_input():
    first = list(FIRST)
    starter.rerank(first, SCORES, 6)
    assert first == FIRST


def test_no_reranker_can_help_when_the_proof_is_below_the_depth():
    assert starter.reranker_can_help(FIRST, HOLDERS, 4) is False
    assert starter.reranker_can_help(FIRST, HOLDERS, 5) is True


def test_a_proof_missing_from_the_list_cannot_be_helped_at_any_depth():
    assert starter.reranker_can_help(FIRST, {99}, 100) is False


def test_filtering_first_gives_the_depth_to_current_pages():
    # After the filter the list is [10, 12, 14, 15]. The reranker reads all four at depth 4:
    #   14 (0.99), 15 (0.50), then 10 and 12 (0.20 each, order kept).
    assert starter.filter_then_rerank(FIRST, SCORES, STATUS, 4) == [14, 15, 10, 12]


def test_filtering_after_the_reranker_wastes_its_places():
    # Rerank first at depth 4 and filter afterwards: two of the four places went to a forum post and an archived
    # page, and the proof chunk was never read. It ends third instead of first.
    late = [chunk for chunk in starter.rerank(FIRST, SCORES, 4) if STATUS[chunk] == "current"]
    assert late == [10, 12, 14, 15]
    assert starter.filter_then_rerank(FIRST, SCORES, STATUS, 4).index(14) < late.index(14)


def test_a_short_chunk_is_read_whole():
    # 512 - 3 markers - 30 question tokens leaves room for 479 chunk tokens; the chunk has only 300.
    assert starter.tokens_read(30, 300) == 300


def test_a_long_chunk_is_cut_at_the_end():
    # The same room of 479 tokens, but the chunk has 900: the last 421 tokens are never read.
    assert starter.tokens_read(30, 900) == 479


def test_a_larger_limit_reads_more():
    assert starter.tokens_read(30, 900, limit=8192, special=4) == 900


def test_a_question_longer_than_the_limit_leaves_no_room():
    assert starter.tokens_read(600, 900) == 0


def test_gained_and_lost_are_counted_per_question():
    #            q0     q1     q2     q3     q4
    before = [True, True, False, False, True]
    after = [True, False, True, True, True]
    # q2 and q3 are gained, q1 is lost; the total went from 3 to 4, which hides that one question got worse.
    assert starter.gained_lost(before, after) == (2, 1)


def test_two_identical_runs_gain_and_lose_nothing():
    assert starter.gained_lost([True, False], [True, False]) == (0, 0)
