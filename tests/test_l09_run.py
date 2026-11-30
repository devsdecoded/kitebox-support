"""The parts of lesson 9's run that need no database: reading a plan and summarising what an arm returned."""

import pytest

pytest.importorskip("psycopg")

from lessons.l09_pgvector import run

INDEX_PLAN = {"Node Type": "Limit", "Plans": [{"Node Type": "Index Scan", "Index Name": "chunks_hnsw"}]}
SEQ_PLAN = {"Node Type": "Limit", "Plans": [{"Node Type": "Sort", "Plans": [{"Node Type": "Seq Scan"}]}]}


def test_a_plan_is_read_top_down_and_an_index_scan_names_its_index():
    assert run.plan_nodes(INDEX_PLAN) == ["Limit", "Index Scan using chunks_hnsw"]
    assert run.plan_nodes(SEQ_PLAN) == ["Limit", "Sort", "Seq Scan"]


def test_only_a_plan_that_reads_an_index_counts_as_using_one():
    assert run.reads_an_index(run.plan_nodes(INDEX_PLAN))
    assert not run.reads_an_index(run.plan_nodes(SEQ_PLAN))


def test_a_short_result_is_counted_and_recall_is_taken_against_the_exact_rows():
    reference = [[str(i) for i in range(10)]] * 3
    found = [[str(i) for i in range(10)], ["0", "1", "2", "3", "4"], []]
    summary = run.summarize(found, reference, [10.0, 20.0, 30.0])
    assert summary["rows_mean"] == 5.0 and summary["rows_min"] == 0
    assert summary["short"] == 2 and summary["empty"] == 1
    assert summary["recall_mean"] == pytest.approx(0.5)
    assert summary["ms_median"] == 20.0


def test_an_exact_arm_has_no_short_results():
    rows = [[str(i) for i in range(run.K)]] * 4
    summary = run.summarize(rows, rows, [1.0] * 4)
    assert summary["short"] == 0 and summary["recall_mean"] == 1.0
