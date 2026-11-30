"""Run: pytest exercises/09-pgvector  (it fails until starter.py is done)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Every exercise has its own starter.py, so each test file loads the one next to it by path.
_spec = spec_from_file_location("starter_09_pgvector", Path(__file__).with_name("starter.py"))
starter = module_from_spec(_spec)
_spec.loader.exec_module(starter)

# A table of eight chunks, nearest to the question first. Small numbers so every answer can be done by hand.
RANKED = ["a", "b", "c", "d", "e", "f", "g", "h"]


def test_the_readme_case_ten_percent_of_forty_candidates_is_four_rows():
    assert starter.expected_rows(40, 0.10, limit=10) == 4.0


def test_a_filter_that_keeps_two_percent_leaves_the_query_under_one_row():
    # 40 candidates x 0.0225 = 0.9 rows, far under the LIMIT of 10
    assert starter.expected_rows(40, 0.0225, limit=10) == pytest.approx(0.9)


def test_a_query_never_returns_more_than_its_limit():
    assert starter.expected_rows(40, 0.95, limit=5) == 5.0


def test_a_share_is_a_fraction():
    with pytest.raises(ValueError):
        starter.expected_rows(40, 10, limit=5)
    with pytest.raises(ValueError):
        starter.expected_rows(40, -0.1, limit=5)


def test_without_iterative_scans_only_the_nearest_ef_search_rows_are_looked_at():
    # ef_search 4 looks at a, b, c, d. Of those only "c" passes the filter, so the query is one row short of its limit
    assert starter.filtered_search(RANKED, {"c", "f", "h"}, limit=2, ef_search=4) == ["c"]


def test_an_iterative_scan_keeps_looking_until_the_limit_is_met():
    # c is found in the first step (a to d), f in the second (e to h)
    assert starter.filtered_search(RANKED, {"c", "f", "h"}, limit=2, ef_search=4, iterative=True) == ["c", "f"]


def test_an_iterative_scan_returns_no_more_than_the_limit():
    assert starter.filtered_search(RANKED, {"c", "f", "h"}, limit=1, ef_search=4, iterative=True) == ["c"]


def test_an_iterative_scan_stops_at_max_scan_tuples():
    # only the nearest 4 rows may be looked at in total: it behaves like the plain scan
    assert starter.filtered_search(RANKED, {"c", "f", "h"}, limit=2, ef_search=4,
                                   iterative=True, max_scan_tuples=4) == ["c"]


def test_an_iterative_scan_gives_up_when_the_list_ends():
    # only "h" passes and it is the last row; the limit of 2 can never be met
    assert starter.filtered_search(RANKED, {"h"}, limit=2, ef_search=4, iterative=True) == ["h"]


def test_a_filter_that_keeps_everything_is_not_short_without_an_iterative_scan():
    assert starter.filtered_search(RANKED, set(RANKED), limit=2, ef_search=4) == ["a", "b"]


def test_dead_rows_in_the_candidates_make_the_result_short():
    # a, b and c were deleted but not yet vacuumed: they still take three of the four candidate places.
    # keep is the rows that are alive, so the query returns only "d"
    alive = set(RANKED) - {"a", "b", "c"}
    assert starter.filtered_search(RANKED, alive, limit=2, ef_search=4) == ["d"]


def test_the_dead_row_line_is_where_fewer_than_limit_candidates_are_alive():
    # 40 candidates, 10 needed: short once fewer than 10 are alive, that is more than 30 dead, 75%
    assert starter.dead_row_line(40, 10) == pytest.approx(0.75)
    assert starter.dead_row_line(4, 2) == pytest.approx(0.5)


def test_when_the_limit_reaches_ef_search_one_dead_row_is_enough():
    assert starter.dead_row_line(10, 10) == 0.0
    assert starter.dead_row_line(5, 10) == 0.0


def test_recall_is_the_share_of_the_exact_rows_that_were_found():
    assert starter.recall(["a", "b"], ["a", "b", "c", "d"]) == pytest.approx(0.5)


def test_rows_that_are_not_in_the_exact_answer_do_not_change_recall():
    assert starter.recall(["a", "b", "z"], ["a", "b"]) == 1.0


def test_an_empty_exact_answer_is_recalled_completely():
    assert starter.recall([], []) == 1.0


# What EXPLAIN (FORMAT JSON) gave for the same question on a table of 1,912 rows, and for a table with a btree index.
SEQ_PLAN = {"Node Type": "Limit", "Plans": [{"Node Type": "Sort", "Plans": [{"Node Type": "Seq Scan"}]}]}
HNSW_PLAN = {"Node Type": "Limit", "Plans": [{"Node Type": "Index Scan", "Index Name": "chunks_hnsw"}]}
NESTED_PLAN = {"Node Type": "Limit", "Plans": [{"Node Type": "Sort", "Plans": [
    {"Node Type": "Bitmap Heap Scan", "Plans": [{"Node Type": "Bitmap Index Scan", "Index Name": "chunks_region"}]}]}]}


def test_a_plan_that_reads_the_whole_table_reads_no_index():
    # an HNSW index may exist and still not be used: then the trap cannot show, and neither can the fix
    assert starter.index_names(SEQ_PLAN) == []


def test_a_plan_names_the_index_it_reads():
    assert starter.index_names(HNSW_PLAN) == ["chunks_hnsw"]


def test_an_index_inside_a_deeper_node_is_found():
    assert starter.index_names(NESTED_PLAN) == ["chunks_region"]
