"""The five steps and the gate of lesson 8, with a model written out by hand (no model, no corpus)."""

import json
import logging

from lessons.l08_grounded.pipeline import Excerpt, grounded_reply, run_checks
from lessons.l08_grounded.variants import HANDOFF

EXCERPTS = [
    Excerpt("returns-us#2", "Most items can be returned within **30 days** of delivery."),
    Excerpt("promo-codes#1", "Promo codes cannot be used on gift cards or Kitebox Plus memberships."),
]
GOOD = {"answerable": True, "answer": "You have 30 days.", "citations": [{"id": "returns-us#2", "quote": "returned within 30 days of delivery"}]}


def asking(data):
    return lambda instruction, question, schema: data if isinstance(data, str) else json.dumps(data)


def test_a_reply_that_passes_every_check_is_sent():
    assert grounded_reply("How long?", EXCERPTS, asking(GOOD)) == "You have 30 days."


def test_an_id_in_its_brackets_is_cleaned_before_it_is_compared():
    reply = {**GOOD, "citations": [{"id": "[returns-us#2]", "quote": GOOD["citations"][0]["quote"]}]}
    assert grounded_reply("How long?", EXCERPTS, asking(reply)) == "You have 30 days."


def test_an_id_that_was_never_shown_is_handed_off():
    reply = {**GOOD, "citations": [{"id": "returns-us#9", "quote": GOOD["citations"][0]["quote"]}]}
    checks = run_checks(json.dumps(reply), EXCERPTS)
    assert checks.reads and checks.says_yes and not checks.id_shown and not checks.quote_found
    assert grounded_reply("How long?", EXCERPTS, asking(reply)) == HANDOFF


def test_a_quote_that_is_not_in_its_excerpt_is_handed_off():
    reply = {**GOOD, "citations": [{"id": "returns-us#2", "quote": "returned within 60 days of delivery"}]}
    checks = run_checks(json.dumps(reply), EXCERPTS)
    assert checks.id_shown and not checks.quote_found
    assert grounded_reply("How long?", EXCERPTS, asking(reply)) == HANDOFF


def test_the_switch_set_to_false_is_handed_off():
    reply = {"answerable": False, "answer": "", "citations": []}
    assert not run_checks(json.dumps(reply), EXCERPTS).says_yes
    assert grounded_reply("How long?", EXCERPTS, asking(reply)) == HANDOFF


def test_a_reply_that_cannot_be_read_is_handed_off_with_every_light_off():
    assert run_checks("not json", EXCERPTS) == run_checks("{}", EXCERPTS)
    assert not run_checks("not json", EXCERPTS).reads
    assert grounded_reply("How long?", EXCERPTS, asking("not json")) == HANDOFF


def test_the_model_is_asked_with_the_ids_in_the_prompt_and_only_those_ids_in_the_schema():
    seen = {}

    def ask(instruction, question, schema):
        seen.update(instruction=instruction, schema=schema)
        return json.dumps(GOOD)

    grounded_reply("How long?", EXCERPTS, ask)
    assert "[returns-us#2]\nMost items" in seen["instruction"] and "[promo-codes#1]" in seen["instruction"]
    assert seen["schema"]["properties"]["citations"]["items"]["properties"]["id"]["enum"] == ["returns-us#2", "promo-codes#1"]


def test_the_raw_reply_and_every_check_are_logged(caplog):
    with caplog.at_level(logging.INFO, logger="grounded"):
        grounded_reply("How long?", EXCERPTS, asking(GOOD))
    assert "returns-us#2" in caplog.text and "quote_found=True" in caplog.text
