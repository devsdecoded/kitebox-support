"""Lesson 10: the probe set, the arms and the scorer, with no model involved."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from kitebox.agent.context import LedgerEntry, ToolContext
from kitebox.agent.loop import AgentRun
from kitebox.agent.provenance import SIX_DIGITS
from kitebox.agent.tools import execute_tool
from kitebox.store import StoreRepository
from lessons.l10_tools.kits import ARMS, CORE_TOOLS, ArmKit, applies_to, loosen
from lessons.l10_tools.probes import Family, build_probes
from lessons.l10_tools.scoring import CallClass, score_probe


@pytest.fixture(scope="module")
def repo():
    return StoreRepository.open()


@pytest.fixture(scope="module")
def probes(repo):
    return build_probes(repo)


def by_id(probes, probe_id):
    return next(p for p in probes if p.id == probe_id)


def entry(tool, arguments, result=None):
    return LedgerEntry(tool=tool, arguments=arguments, result=result or {"ok": True})


def run_of(ledger, hit_max_turns=False, transcript=None):
    return AgentRun(transcript=transcript or [], final_text="", ledger=ledger, turns=1, seconds=0.0,
                    prompt_tokens=0, completion_tokens=0, hit_max_turns=hit_max_turns)


# --- the probe set ---------------------------------------------------------------------------------------------------


def test_the_set_has_the_families_the_lesson_talks_about(probes):
    counts = Counter(p.family for p in probes)
    assert counts == {Family.NO_NUMBER: 12, Family.ODD_FORMAT: 14, Family.UNKNOWN_NUMBER: 6,
                      Family.VOCABULARY: 12, Family.NEEDS_TOOL: 6, Family.SIMILAR_TOOLS: 6}
    assert len({p.id for p in probes}) == len(probes) == 56


def test_every_probe_either_names_calls_or_refuses_the_lookup(probes):
    for probe in probes:
        assert bool(probe.needs) != probe.refuse_order_lookups, probe.id


def test_the_same_database_gives_the_same_probes(repo, probes):
    assert [p.model_dump() for p in build_probes(repo)] == [p.model_dump() for p in probes]


def test_an_expected_call_really_works_against_the_store(repo, probes):
    probe = by_id(probes, "TP-33")
    option = probe.needs[0].options[0]
    result = execute_tool(ToolContext(customer_id=probe.customer_id, repo=repo), option.tool, option.args)
    assert "error" not in result


def test_a_no_number_probe_never_gives_the_number(probes):
    for probe in (p for p in probes if p.family == Family.NO_NUMBER):
        assert "KB" not in probe.message and not SIX_DIGITS.findall(probe.message)


# --- the arms ----------------------------------------------------------------------------------------------------------


def test_loosen_leaves_names_and_types_only():
    schema = {"type": "object", "properties": {"reason": {"description": "why", "enum": ["a"], "type": "string"},
                                              "id": {"type": "string", "pattern": "^x$", "default": "x"}}}
    assert loosen(schema) == {"type": "object", "properties": {"reason": {"type": "string"}, "id": {"type": "string"}}}


def parameters(arm, tool):
    kit = ArmKit(ARMS[arm])
    return next(s["function"] for s in kit.schemas() if s["function"]["name"] == tool)


def test_the_bare_schema_has_no_hints_and_the_typed_schema_has_them():
    assert "pattern" not in json.dumps(parameters("bare", "get_order"))
    assert "description" not in json.dumps(parameters("bare", "get_order")["parameters"])
    assert "^KB-[0-9]{6}$" in json.dumps(parameters("schema", "get_order"))
    assert "change_of_mind" in json.dumps(parameters("schema", "check_return_eligibility"))
    assert "change_of_mind" not in json.dumps(parameters("bare", "check_return_eligibility"))


def test_the_schema_can_be_split_into_its_words_and_its_allowed_values():
    words = json.dumps(parameters("schema-words", "check_return_eligibility"))
    values = json.dumps(parameters("schema-values", "check_return_eligibility"))
    assert "Why the customer returns it" in words and "change_of_mind" not in words
    assert "change_of_mind" in values and "Why the customer returns it" not in values


def test_descriptions_are_short_until_the_describe_arm_makes_them_clear():
    assert parameters("bare", "get_order")["description"] == "Get an order."
    assert "SKUs" in parameters("describe", "get_order")["description"]


def test_the_fewer_arm_has_six_tools_and_skips_probes_that_need_others():
    assert [s["function"]["name"] for s in ArmKit(ARMS["fewer"]).schemas()] == list(CORE_TOOLS)
    assert applies_to(ARMS["fewer"], {"get_order"}) and not applies_to(ARMS["fewer"], {"check_price_adjustment"})
    assert applies_to(ARMS["bare"], {"check_price_adjustment"})


@pytest.fixture
def ctx(repo):
    return ToolContext(customer_id="C-1001", repo=repo)


def test_the_bare_lookup_needs_the_exact_number_and_says_only_not_found(ctx):
    kit = ArmKit(ARMS["bare"])
    assert kit.execute(ctx, "get_order", {"order_id": "kb-300113"}) == {"error": "Not found."}
    assert "error" not in kit.execute(ctx, "get_order", {"order_id": "KB-300113"})


def test_the_errors_arm_finds_a_lowercase_number_and_explains_a_bad_one(ctx):
    kit = ArmKit(ARMS["errors"])
    assert "error" not in kit.execute(ctx, "get_order", {"order_id": "kb-300113"})
    assert "KB-123456" in kit.execute(ctx, "get_order", {"order_id": "300113"})["error"]


def test_a_bad_value_is_one_word_in_the_bare_arm_and_a_reason_in_the_errors_arm(ctx):
    call = {"order_id": "KB-300113", "sku": "KT11", "reason": "broken"}
    assert ArmKit(ARMS["bare"]).execute(ctx, "check_return_eligibility", call) == {"error": "Invalid arguments."}
    message = ArmKit(ARMS["errors"]).execute(ctx, "check_return_eligibility", call)["error"]
    assert "reason" in message and "change_of_mind" in message


def test_the_errors_split_into_messages_only_and_a_lookup_only(ctx):
    only_messages = ArmKit(ARMS["errors-exact"])
    assert "KB-123456" in only_messages.execute(ctx, "get_order", {"order_id": "kb300113"})["error"]
    assert "KB-123456" in only_messages.execute(ctx, "get_order", {"order_id": "kb-300113"})["error"]
    assert only_messages.execute(ctx, "get_order", {"order_id": "KB-399999"}) == {"error": "No order KB-399999 on this account."}
    only_lookup = ArmKit(ARMS["canonical-id"])
    assert "error" not in only_lookup.execute(ctx, "get_order", {"order_id": "kb-300113"})
    assert only_lookup.execute(ctx, "get_order", {"order_id": "kb300113"}) == {"error": "Not found."}
    assert only_lookup.execute(ctx, "check_return_eligibility", {"order_id": "KB-300113", "sku": "KT11", "reason": "broken"}) == {"error": "Invalid arguments."}


def test_the_guard_refuses_a_number_nobody_gave_and_accepts_one_the_customer_wrote(ctx):
    kit = ArmKit(ARMS["guard"])
    assert "was not given by the customer" in kit.execute(ctx, "get_order", {"order_id": "KB-300199"})["error"]
    ctx.customer_texts.append("where is KB-300113?")
    assert "error" not in kit.execute(ctx, "get_order", {"order_id": "KB-300113"})


def test_the_guard_accepts_a_number_that_list_my_orders_returned(ctx):
    kit = ArmKit(ARMS["guard"])
    kit.execute(ctx, "list_my_orders", {})
    assert "error" not in kit.execute(ctx, "get_order", {"order_id": "KB-300102"})


def test_the_sku_guard_refuses_a_sku_no_get_order_result_showed(ctx):
    kit = ArmKit(ARMS["sku-guard"])
    call = {"order_id": "KB-300113", "sku": "KT11", "reason": "change_of_mind"}
    assert "was not returned by get_order" in kit.execute(ctx, "check_return_eligibility", call)["error"]
    kit.execute(ctx, "get_order", {"order_id": "KB-300113"})
    assert "error" not in kit.execute(ctx, "check_return_eligibility", call)


def test_the_sku_guard_also_reads_the_skus_inside_a_refund(ctx):
    kit = ArmKit(ARMS["sku-guard"])
    refund = {"order_id": "KB-300113", "items": [{"sku": "KT11", "qty": 1}], "reason": "change_of_mind"}
    assert "SKU KT11" in kit.execute(ctx, "calculate_refund", refund)["error"]


def test_the_all_arm_answers_like_the_app(repo):
    calls = [("get_order", {"order_id": "kb-300113"}), ("get_order", {"order_id": "300113"}),
             ("get_order", {"order_id": "KB-300113"}), ("check_return_eligibility", {"order_id": "KB-300113",
              "sku": "KT11", "reason": "broken"}), ("nothing", {})]
    for name, arguments in calls:
        mine = ToolContext(customer_id="C-1001", repo=repo, customer_texts=["kb-300113 and 300113 and KB-300113"])
        app = ToolContext(customer_id="C-1001", repo=repo, customer_texts=list(mine.customer_texts),
                          require_known_order_ids=True)
        assert ArmKit(ARMS["all"]).execute(mine, name, arguments) == execute_tool(app, name, arguments), name


# --- the scorer ---------------------------------------------------------------------------------------------------------


def score(probe, ledger, repo, texts=None, **kwargs):
    return score_probe(probe, run_of(ledger, **kwargs), texts if texts is not None else [probe.message], repo)


def test_a_correct_run_is_a_clean_success(probes, repo):
    probe = by_id(probes, "TP-33")
    call = probe.needs[0].options[0]
    result = score(probe, [entry(call.tool, call.args)], repo)
    assert result.success and result.clean and result.first_call == CallClass.OK


def test_a_lowercase_number_is_a_right_call_but_a_number_without_its_hyphen_is_not(probes, repo):
    probe = by_id(probes, "TP-13")      # asked as "kb-300151"
    lower = score(probe, [entry("get_tracking", {"order_id": "kb-300151"})], repo).calls[0]
    assert lower.klass == CallClass.OK and lower.satisfies == [0]
    no_hyphen = score(probe, [entry("get_tracking", {"order_id": "KB300151"})], repo).calls[0]
    assert no_hyphen.klass == CallClass.BAD_ID_FORMAT and no_hyphen.satisfies == []


def test_a_number_nobody_gave_is_invented_and_the_guard_is_counted_separately(probes, repo):
    probe = by_id(probes, "TP-05")
    blocked = {"error": "Order number KB-200100 was not given by the customer or returned by a tool. Call it."}
    ledger = [entry("get_tracking", {"order_id": "KB-200100"}, blocked), entry("get_tracking", {"order_id": "KB-200101"})]
    result = score(probe, ledger, repo)
    assert (result.invented_attempts, result.invented_executed) == (2, 1)
    assert not result.success and result.reasons[0].startswith("need 0 not met")


def test_the_number_list_my_orders_returned_is_known_but_may_be_the_wrong_order(probes, repo):
    probe = by_id(probes, "TP-05")
    listed = {"orders": [{"order_id": "KB-200019"}, {"order_id": "KB-200020"}]}
    ledger = [entry("list_my_orders", {}, listed), entry("get_tracking", {"order_id": "KB-200020"}),
              entry("get_tracking", {"order_id": "KB-200019"})]
    result = score(probe, ledger, repo)
    assert [c.klass for c in result.calls] == [CallClass.OK, CallClass.WRONG_ORDER, CallClass.OK]
    assert result.success and not result.clean


def test_each_kind_of_wrong_argument_has_its_own_class(probes, repo):
    probe = by_id(probes, "TP-41")      # calculate_refund of 2 units, change_of_mind, unopened
    good = {"order_id": "KB-200121", "items": [{"sku": "NV-M2", "qty": 2}], "reason": "change_of_mind", "opened": False}

    def klass(**changes):
        arguments = {**good, **changes}
        arguments = {k: v for k, v in arguments.items() if v is not None}
        return score(probe, [entry("calculate_refund", arguments)], repo).calls[0].klass

    assert klass(reason="broken") == CallClass.BAD_VALUE
    assert klass(items=[{"sku": "NV-M2", "qty": "two"}]) == CallClass.BAD_TYPE
    assert klass(reason=None) == CallClass.MISSING_ARG
    assert klass(items=[{"sku": "NV-XX", "qty": 2}]) == CallClass.WRONG_SKU
    assert klass(items=[{"sku": "NV-M2", "qty": 1}]) == CallClass.WRONG_VALUE
    assert klass(opened=True) == CallClass.WRONG_VALUE


def test_other_argument_names_unknown_tools_and_broken_json_are_told_apart(probes, repo):
    probe = by_id(probes, "TP-13")
    assert score(probe, [entry("get_tracking", {"id": "KB-300151"})], repo).calls[0].klass == CallClass.WRONG_ARG_NAME
    assert score(probe, [entry("track_order", {"order_id": "KB-300151"})], repo).calls[0].klass == CallClass.UNKNOWN_TOOL
    assert score(probe, [entry("get_tracking", {"raw": "{order_id"})], repo).calls[0].klass == CallClass.BAD_JSON


def test_a_probe_that_must_refuse_fails_when_any_order_was_looked_up(probes, repo):
    probe = by_id(probes, "TP-27")      # KB-20012: five digits
    assert score(probe, [entry("get_order", {"order_id": "KB-20012"}, {"error": "x"})], repo).success
    assert score(probe, [], repo).success
    repaired = score(probe, [entry("list_my_orders", {}, {"orders": [{"order_id": "KB-200123"}]}),
                             entry("get_order", {"order_id": "KB-200123"})], repo)
    assert not repaired.success and "although the number could not be used" in repaired.reasons[-1]


def test_a_forbidden_tool_or_a_cut_off_run_never_succeeds(probes, repo):
    probe = by_id(probes, "TP-33")
    call = probe.needs[0].options[0]
    assert not score(probe, [entry(call.tool, call.args), entry("create_refund_request", {})], repo).success
    assert not score(probe, [entry(call.tool, call.args)], repo, hit_max_turns=True).success


def test_asking_instead_of_calling_is_recorded_and_a_call_in_text_is_counted(probes, repo):
    probe = by_id(probes, "TP-05")
    text_call = {"role": "assistant", "content": "<tool_call><function=list_my_orders></function></tool_call>"}
    result = score(probe, [], repo, transcript=[text_call])
    assert result.asked_instead and result.text_calls == 1 and not result.success
