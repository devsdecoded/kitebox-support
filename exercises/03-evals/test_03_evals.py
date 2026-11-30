"""Instructor's check for the release decision made in Exercise 03."""
from evals.compare import row_passed
from evals.gate import evaluate_gate
from lessons.l03_evals.report import answer_pair


def test_release_decision_on_the_saved_pairs():
    plain, checked = answer_pair()
    baseline = {qid: row_passed(row) for qid, row in plain.items()}
    candidate = {qid: row_passed(row) for qid, row in checked.items()}

    assert baseline["ret-02"] and not candidate["ret-02"]
    assert not baseline["un-05"] and candidate["un-05"]
    result = evaluate_gate(baseline, candidate, tolerance=0.01)
    assert result.coverage == 1
    assert result.overall.n == 705
    assert (result.overall.only_b, result.overall.only_a) == (32, 131)
    assert result.overall.ci[1] < -0.01
    assert not result.passed


def test_the_hold_depends_on_the_partial_credit_rule():
    plain, checked = answer_pair()
    baseline = {qid: row_passed(row, lenient=True) for qid, row in plain.items()}
    candidate = {qid: row_passed(row, lenient=True) for qid, row in checked.items()}

    result = evaluate_gate(baseline, candidate, tolerance=0.01)
    assert result.passed
    assert result.overall.ci[0] < -0.01 < 0 < result.overall.ci[1] + 0.01
