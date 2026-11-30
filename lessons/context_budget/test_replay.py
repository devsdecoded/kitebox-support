from dataclasses import replace

from lessons.context_budget.fixtures import panel
from lessons.context_budget.replay import STRATEGIES, Evidence, Scope, resolve, replay


def test_evidence_resolution_checks_authorized_case_actor_and_revision():
    scope = Scope("case-1", "actor-1")
    evidence = Evidence("ref-1", scope, "v2", "A synthetic controlled excerpt.")
    assert resolve({"ref-1": evidence}, "ref-1", scope, "v2") == evidence
    assert resolve({"ref-1": evidence}, "ref-1", Scope("case-2", "actor-1"), "v2") is None
    assert resolve({"ref-1": evidence}, "ref-1", Scope("case-1", "actor-2"), "v2") is None
    assert resolve({"ref-1": evidence}, "ref-1", scope, "v1") is None
    assert resolve({"ref-1": evidence}, "missing", scope, "v2") is None


def test_over_budget_replay_cannot_report_success():
    case = next(case for case in panel() if case.kind == "stress")
    row = replay(case, "full")
    assert row["bytes"] > row["budget"]
    assert not row["fits"] and not row["ready"]


def test_pinned_state_picks_latest_customer_correction_and_preserves_quote():
    case = next(case for case in panel() if case.id == "tablet-correction-overflow")
    row = replay(case, "pinned")
    assert row["ready"]
    assert row["stale_fact_count"] == 0
    assert row["evidence_fetches"] == 1
    assert row["visible_facts"]["opened"] is True
    assert row["visible_evidence"] == [case.evidence_ref]


def test_recent_only_never_breaks_tool_exchange():
    case = next(case for case in panel() if case.kind == "stress")
    row = replay(case, "recent")
    assert row["fits"]
    assert row["orphan_calls"] == 0
    assert len(row["included_blocks"]) < len(case.blocks)

def test_pinned_state_rejects_stale_reference_and_an_impossible_budget():
    case = next(case for case in panel() if case.id == "holiday-version-overflow")
    old, _current = case.blocks[1].evidence
    stale = replay(replace(case, selected_ref=old.ref), "pinned")
    assert stale["fits"] and not stale["ready"]
    assert stale["visible_evidence"] == []
    assert not replay(replace(case, budget=300), "pinned")["ready"]


def test_foreign_fixture_evidence_does_not_enter_the_request():
    case = next(case for case in panel() if case.id == "holiday-version-overflow")
    policy = case.blocks[1]
    foreign = Evidence("unrelated", Scope("other", "other"), case.revision, "An unrelated support excerpt.")
    expanded = replace(policy, evidence=(foreign, *policy.evidence))
    prepared = replace(case, blocks=(case.blocks[0], expanded, *case.blocks[2:]))
    for name in STRATEGIES:
        assert "An unrelated support excerpt." not in str(replay(prepared, name)["messages"])

def test_anchored_quote_adds_only_the_exact_governing_sentence():
    from lessons.context_budget.live_check import anchor_flash_quote, prepare_input

    case = next(case for case in panel() if case.id == "flash-sale")
    anchored = anchor_flash_quote(case)
    governing = "Price adjustments are not available for:\n\n"
    assert anchored.blocks[1].evidence[0].quote == governing + case.blocks[1].evidence[0].quote
    for strategy in ("full", "compact", "pinned"):
        before, expected, choices, _ = prepare_input(case, strategy, 2)
        after, same_expected, same_choices, _ = prepare_input(anchored, strategy, 2)
        assert before["fits"] and after["fits"]
        assert after["bytes"] - before["bytes"] == 46
        assert choices == same_choices and expected == same_expected
