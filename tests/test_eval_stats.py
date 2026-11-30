"""Hand-computed checks for evals/agreement.py, evals/compare.py and evals/gate.py (no model, no GPU)."""

from __future__ import annotations

import json
import math

import pytest

from evals.agreement import (
    build_report,
    cohen_kappa,
    confusion_matrix,
    kappa_band,
    load_graded,
    load_human_labels,
    percent_agreement,
)
from evals.compare import (
    cherry_pick,
    compare,
    compare_by_group,
    mcnemar_exact,
    minimum_detectable_effect,
    outcomes_from_graded,
    outcomes_from_hits,
    required_questions,
)
from evals.gate import evaluate_gate, main as gate_main


# ------------------------------------------------------------------ kappa

def test_kappa_two_classes_hand_computed():
    # rows = human, columns = judge. n=50, agree 20+15=35 -> p_o 0.70.
    # human share 25/25, judge share 30/20 -> p_e = .5*.6 + .5*.4 = 0.50 -> kappa = 0.2/0.5 = 0.40.
    kappa, observed, expected = cohen_kappa([[20, 5], [10, 15]])
    assert observed == pytest.approx(0.70)
    assert expected == pytest.approx(0.50)
    assert kappa == pytest.approx(0.40)


def test_kappa_three_classes_hand_computed():
    # n=100, diagonal 45+20+10=75. rows 50/35/15, columns 55/30/15.
    # p_e = (50*55 + 35*30 + 15*15) / 10000 = 0.4025; kappa = (0.75-0.4025)/(1-0.4025) = 0.58159.
    matrix = [[45, 5, 0], [10, 20, 5], [0, 5, 10]]
    kappa, observed, expected = cohen_kappa(matrix)
    assert percent_agreement(matrix) == pytest.approx(0.75)
    assert expected == pytest.approx(0.4025)
    assert kappa == pytest.approx(0.3475 / 0.5975)


def test_kappa_prevalence_paradox_high_agreement_negative_kappa():
    # 90% agreement, but the judge and the human both say "correct" 95% of the time:
    # p_e = .95*.95 + .05*.05 = 0.905 -> kappa = (0.90-0.905)/0.095 = -0.0526.
    kappa, observed, _ = cohen_kappa([[90, 5], [5, 0]])
    assert observed == pytest.approx(0.90)
    assert kappa == pytest.approx(-0.005 / 0.095)


def test_kappa_perfect_and_undefined():
    assert cohen_kappa([[10, 0], [0, 10]])[0] == pytest.approx(1.0)
    assert math.isnan(cohen_kappa([[10, 0], [0, 0]])[0])  # both raters only ever say one thing


def test_kappa_band_labels():
    assert kappa_band(0.40) == "fair"
    assert kappa_band(0.58) == "moderate"
    assert kappa_band(0.85) == "almost perfect"


# ------------------------------------------------------------------ agreement files

def test_report_from_export_and_graded_files(tmp_path):
    labels = {"page": "demo", "labels": {
        "q1": {"verdict": "correct", "note": ""},
        "q2": {"verdict": "correct", "note": "right"},
        "q3": {"verdict": "incorrect", "note": "wrong date"},
        "q4": {"verdict": "abstained", "note": ""},
        "q5": {"verdict": "partial", "note": "missing region"},
        "q9": {"verdict": "correct", "note": "never graded"},
    }}
    graded = [{"id": "q1", "verdict": "correct", "reason": "r"}, {"id": "q2", "verdict": "partial", "reason": "meh"},
              {"id": "q3", "verdict": "incorrect", "reason": "r"}, {"id": "q4", "verdict": "abstained", "reason": "r"},
              {"id": "q5", "verdict": "partial", "reason": "r"}, {"id": "q6", "verdict": "correct", "reason": "r"}]
    (tmp_path / "labels.json").write_text(json.dumps(labels))
    (tmp_path / "g.graded.json").write_text(json.dumps(graded))
    report = build_report(load_human_labels(tmp_path / "labels.json"), load_graded(tmp_path / "g.graded.json"))
    assert report.n == 5 and report.only_in_labels == ["q9"] and report.only_in_graded == 1
    assert report.percent_agreement == pytest.approx(4 / 5)
    assert [(d.id, d.human, d.judge, d.note) for d in report.disagreements] == [("q2", "correct", "partial", "right")]
    assert report.per_class["correct"]["recall"] == pytest.approx(1 / 2)  # humans said correct twice, judge agreed once
    assert report.per_class["partial"]["precision"] == pytest.approx(1 / 2)  # judge said partial twice, human agreed once
    assert report.human_pass_rate == pytest.approx(2 / 5) and report.judge_pass_rate == pytest.approx(1 / 5)


def test_confusion_matrix_orientation():
    matrix = confusion_matrix([("correct", "partial"), ("correct", "correct")], ["correct", "partial"])
    assert matrix == [[1, 1], [0, 0]]  # row = human, column = judge


def test_labels_without_verdict_are_dropped(tmp_path):
    (tmp_path / "l.json").write_text(json.dumps({"page": "x", "labels": {"a": {"verdict": "correct"}, "b": {}}}))
    assert list(load_human_labels(tmp_path / "l.json")) == ["a"]


# ------------------------------------------------------------------ McNemar

@pytest.mark.parametrize("b,c,expected", [
    (1, 9, 22 / 1024),  # n=10, P(X<=1) = (1+10)/1024, doubled
    (2, 8, 112 / 1024),  # P(X<=2) = (1+10+45)/1024, doubled
    (5, 5, 1.0),
    (0, 0, 1.0),
    (0, 6, 2 / 64),  # P(X=0) = 1/64, doubled
])
def test_mcnemar_exact_hand_computed(b, c, expected):
    assert mcnemar_exact(b, c) == pytest.approx(expected)
    assert mcnemar_exact(c, b) == pytest.approx(expected)  # symmetric


# ------------------------------------------------------------------ paired comparison

def _outcomes(passing: set[int], n: int) -> dict[str, bool]:
    return {f"q{i}": i in passing for i in range(n)}


def test_compare_counts_and_mcnemar():
    # A passes q0-q4; B passes q0-q2 and q5-q9. only_a = {q3,q4}, only_b = {q5..q9}, both = 3, neither = 0.
    r = compare(_outcomes(set(range(5)), 10), _outcomes({0, 1, 2, 5, 6, 7, 8, 9}, 10), n_boot=2000)
    assert (r.only_a, r.only_b, r.both, r.neither) == (2, 5, 3, 0)
    assert r.rate_a == pytest.approx(0.5) and r.rate_b == pytest.approx(0.8) and r.diff == pytest.approx(0.3)
    assert r.mcnemar_p == pytest.approx(58 / 128)  # P(X<=2 | n=7) = 29/128, doubled
    assert r.ci[0] < r.diff < r.ci[1]


def test_identical_runs_have_zero_width_interval_and_p_one():
    run = _outcomes(set(range(0, 100, 2)), 100)
    r = compare(run, dict(run))
    assert r.ci == (0.0, 0.0) and r.mcnemar_p == 1.0 and not r.significant


def test_clear_difference_is_flagged():
    a = _outcomes(set(), 200)
    b = _outcomes(set(range(100)), 200)  # B passes 100 questions A fails, never the reverse
    r = compare(a, b)
    assert r.diff == pytest.approx(0.5) and r.significant and r.ci[0] > 0.4 and r.mcnemar_p < 1e-20


def test_pairing_is_tighter_than_independent_runs():
    # Same 200 questions, B flips 10 questions up. Paired SE = sqrt(10)/200 ~ 1.6 pts, so the 5-point gain is clear.
    a = _outcomes(set(range(100)), 200)
    b = _outcomes(set(range(100)) | set(range(100, 110)), 200)
    r = compare(a, b)
    assert r.diff == pytest.approx(0.05) and r.significant


def test_groups_use_the_metadata():
    a = _outcomes(set(), 8)
    b = _outcomes({0, 1, 2, 3}, 8)
    meta = {f"q{i}": {"cat": "x" if i < 4 else "y"} for i in range(8)}
    by = compare_by_group(a, b, meta, "cat", n_boot=500)
    assert by["x"].diff == pytest.approx(1.0) and by["y"].diff == pytest.approx(0.0)


def test_graded_rows_to_outcomes_handles_unanswerable_and_partial():
    rows = [{"id": "a", "verdict": "correct", "cat": "direct"}, {"id": "b", "verdict": "partial", "cat": "direct"},
            {"id": "c", "verdict": "abstained", "cat": "unanswerable"}, {"id": "d", "verdict": "invented", "cat": "unanswerable"},
            {"id": "e", "verdict": "abstained", "cat": "direct"}]
    assert outcomes_from_graded(rows) == {"a": True, "b": False, "c": True, "d": False, "e": False}
    assert outcomes_from_graded(rows, lenient=True)["b"] is True


def test_hit_file_shapes():
    assert outcomes_from_hits({"a": 1, "b": 0}) == {"a": True, "b": False}
    assert outcomes_from_hits([{"id": "a", "hit": True}]) == {"a": True}
    budget = {"S": {"2000": ["a", "c"]}}
    assert outcomes_from_hits(budget, "S::2000", universe=["a", "b", "c"]) == {"a": True, "b": False, "c": True}


# ------------------------------------------------------------------ sample size

def test_required_questions_matches_miller_worked_example():
    # Miller (2024), section 5: variance 1/9, difference 0.03, alpha 0.05, power 0.80 -> about 969 questions.
    # required_questions takes the discordant rate: Var = rate - diff^2, so rate = 1/9 + 0.03^2.
    assert required_questions(0.03, 1 / 9 + 0.03**2) == 969


def test_minimum_detectable_effect_inverts_required_questions():
    rate = 0.15
    mde = minimum_detectable_effect(651, rate)
    assert required_questions(mde, rate) == pytest.approx(651, abs=2)
    assert 0.03 < mde < 0.06


# ------------------------------------------------------------------ cherry-pick

def test_cherry_pick_finds_wins_for_both_runs():
    a = _outcomes({0, 1, 2, 3, 4, 5, 6, 7, 8, 9}, 30)
    b = _outcomes({5, 6, 7, 8, 9, 10, 11, 12, 13, 14}, 30)
    c = cherry_pick(a, b, k=3, trials=2000)
    assert c.b_best == ["q10", "q11", "q12"] and c.a_best == ["q0", "q1", "q2"]
    assert all(b[i] and not a[i] for i in c.b_best)
    assert all(a[i] and not b[i] for i in c.a_best)
    assert c.random_b_ahead + c.random_a_ahead + c.random_tied == pytest.approx(1.0)
    assert abs(c.random_b_ahead - c.random_a_ahead) < 0.05  # symmetric toy: neither run is better


# ------------------------------------------------------------------ gate

def _graded_rows(passing: set[int], n: int, cat=lambda i: "direct") -> list[dict]:
    return [{"id": f"q{i}", "verdict": "correct" if i in passing else "incorrect", "cat": cat(i), "set": "docs"}
            for i in range(n)]


def test_gate_fails_on_a_clear_regression():
    base = outcomes_from_graded(_graded_rows(set(range(150)), 200))
    new = outcomes_from_graded(_graded_rows(set(range(110)), 200))  # 40 questions lost, none gained
    result = evaluate_gate(base, new)
    assert not result.passed and "overall" in result.reasons[0]


def test_gate_ignores_noise():
    # 6 questions flip down and 5 flip up: the interval around -0.5 pts contains 0, so the gate passes.
    base_pass = set(range(150))
    new_pass = (base_pass - set(range(0, 6))) | set(range(150, 155))
    result = evaluate_gate(outcomes_from_graded(_graded_rows(base_pass, 200)),
                           outcomes_from_graded(_graded_rows(new_pass, 200)))
    assert result.passed and result.overall.diff == pytest.approx(-0.005)


def test_gate_passes_an_improvement():
    base = outcomes_from_graded(_graded_rows(set(range(100)), 200))
    new = outcomes_from_graded(_graded_rows(set(range(140)), 200))
    assert evaluate_gate(base, new).passed


def test_gate_tolerance_allows_a_small_clear_drop():
    base = outcomes_from_graded(_graded_rows(set(range(150)), 400))
    new = outcomes_from_graded(_graded_rows(set(range(150)) - set(range(0, 12)), 400))  # -3 pts, clear
    assert not evaluate_gate(base, new).passed
    assert evaluate_gate(base, new, tolerance=0.05).passed


def test_gate_fails_when_questions_disappear():
    base = outcomes_from_graded(_graded_rows(set(range(100)), 200))
    new = {k: v for k, v in list(base.items())[:150]}  # 75% coverage, all passes: looks perfect but is not
    result = evaluate_gate(base, new)
    assert not result.passed and "coverage" in result.reasons[0]


def test_gate_floor():
    base = outcomes_from_graded(_graded_rows(set(range(60)), 200))
    assert not evaluate_gate(base, dict(base), floor=0.5).passed  # no regression, but 30% is under the floor
    assert evaluate_gate(base, dict(base), floor=0.25).passed


def test_gate_group_check_catches_a_hidden_category_regression():
    cat = lambda i: "x" if i < 100 else "y"  # noqa: E731
    base_pass = set(range(0, 100)) | set(range(100, 150))
    new_pass = (base_pass - set(range(20))) | set(range(150, 170))  # x loses 20, y gains 20: overall unchanged
    base_rows, new_rows = _graded_rows(base_pass, 200, cat), _graded_rows(new_pass, 200, cat)
    base, new = outcomes_from_graded(base_rows), outcomes_from_graded(new_rows)
    meta = {r["id"]: {"cat": r["cat"], "set": "docs"} for r in base_rows}
    assert evaluate_gate(base, new).passed
    grouped = evaluate_gate(base, new, meta, "cat", min_group=30)
    assert not grouped.passed and "cat=x" in grouped.reasons[0]


def test_gate_cli_exit_codes(tmp_path, capsys):
    (tmp_path / "base.json").write_text(json.dumps(_graded_rows(set(range(150)), 200)))
    (tmp_path / "bad.json").write_text(json.dumps(_graded_rows(set(range(100)), 200)))
    (tmp_path / "same.json").write_text(json.dumps(_graded_rows(set(range(150)), 200)))
    assert gate_main([str(tmp_path / "base.json"), str(tmp_path / "same.json")]) == 0
    assert gate_main([str(tmp_path / "base.json"), str(tmp_path / "bad.json")]) == 1
    assert "GATE FAILED" in capsys.readouterr().out
