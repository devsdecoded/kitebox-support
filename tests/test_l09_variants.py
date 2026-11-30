"""Lesson 9's SQL, checked as text (no database)."""

import pytest

from lessons.l09_pgvector import variants as v


def test_the_readme_case_ten_percent_of_forty_is_four_rows():
    assert v.expected_rows(40, 0.10, limit=10) == 4.0


def test_a_query_never_returns_more_than_its_limit_and_a_share_is_a_fraction():
    assert v.expected_rows(40, 0.95, limit=5) == 5.0
    with pytest.raises(ValueError):
        v.expected_rows(40, 10, limit=5)


@pytest.mark.parametrize("name", list(v.ARMS))
def test_every_arm_orders_by_distance_ascending_with_a_limit_so_an_index_can_be_used(name):
    query = v.ARMS[name].statements(v.FILTERS["eu-only"])[-1]
    assert "LIMIT %(k)s" in query and "DESC" not in query and "region = 'eu'" in query
    assert "ORDER BY embedding <=> %(q)s::vector" in query or "ORDER BY distance" in query


def test_every_hnsw_arm_says_what_the_iterative_scan_is_instead_of_trusting_the_server():
    for name, arm in v.ARMS.items():
        if name != "exact":
            assert sum("hnsw.iterative_scan" in s for s in arm.settings) == 1, name


def test_the_exact_arm_uses_no_index_and_needs_none():
    exact = v.ARMS["exact"]
    assert exact.indexes == () and "SET LOCAL enable_indexscan = off" in exact.settings


def test_the_resorted_arm_is_the_readme_form_a_materialized_cte_and_plus_zero():
    query = v.ARMS["hnsw-relaxed-resorted"].statements(v.FILTERS["eu-only"])[-1]
    assert "AS MATERIALIZED" in query and query.rstrip().endswith("ORDER BY distance + 0")


def test_the_partial_index_states_its_filter_as_the_query_does():
    assert f"WHERE ({v.FILTERS['eu-only']})" in v.INDEXES["hnsw-eu"]
    assert all(index in v.INDEXES for arm in v.ARMS.values() for index in arm.indexes)


def test_settings_come_before_the_query_and_are_local_to_the_transaction():
    statements = v.ARMS["hnsw-strict"].statements(v.FILTERS["none"])
    assert all(s.startswith("SET LOCAL ") for s in statements[:-1]) and statements[-1].startswith("SELECT")


def test_a_vector_is_written_the_way_pgvector_reads_it():
    assert v.vector_literal([1, 2.5, -0.25]) == "[1.0,2.5,-0.25]"


def test_recall_is_the_share_of_the_exact_rows_that_came_back():
    assert v.recall(["a", "b"], ["a", "b", "c", "d"]) == 0.5
    assert v.recall([], []) == 1.0
