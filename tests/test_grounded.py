"""Grounded answers: code, not the model, decides what reaches the customer."""

import json

import pytest

from kitebox import grounded
from lessons.l08_grounded import variants

EXCERPTS = {
    "returns-1": "Returns are accepted within **30 days** of delivery, whichever is longer.",
    "shipping-2": "Standard shipping takes 3-5 days.",
}
QUOTE = "Returns are accepted within 30 days of delivery, whichever is longer."


def reply(content: str):
    return lambda url, body: {"message": {"content": content}}


def reply_json(answerable=True, answer="30 days.", citations=None):
    cited = [{"id": "returns-1", "quote": QUOTE}] if citations is None else citations
    return json.dumps({"answerable": answerable, "answer": answer, "citations": cited})


def ask(monkeypatch: pytest.MonkeyPatch, content: str) -> grounded.CheckedAnswer:
    monkeypatch.setattr(grounded, "post_with_retry", reply(content))
    return grounded.grounded_answer("How long do I have to return it?", EXCERPTS)


def test_valid_cited_answer_with_a_real_quote_is_sent(monkeypatch):
    answer = ask(monkeypatch, reply_json())
    assert (answer.text, answer.abstained, answer.malformed) == ("30 days.", False, False)
    assert answer.citations == ["returns-1"]


def test_bold_marks_in_the_page_do_not_hide_a_quote_that_was_copied_correctly(monkeypatch):
    assert "**30 days**" in EXCERPTS["returns-1"] and "**" not in QUOTE
    assert not ask(monkeypatch, reply_json()).abstained


def test_a_quote_that_is_not_in_its_excerpt_is_handed_off(monkeypatch):
    changed = QUOTE.replace("30 days", "60 days")
    answer = ask(monkeypatch, reply_json(answer="60 days.", citations=[{"id": "returns-1", "quote": changed}]))
    assert answer.abstained and answer.text == grounded.HANDOFF
    assert answer.unverified_quotes == [changed] and answer.citations == []


def test_a_quote_found_in_another_excerpt_does_not_count(monkeypatch):
    answer = ask(monkeypatch, reply_json(citations=[{"id": "shipping-2", "quote": QUOTE}]))
    assert answer.abstained and answer.unverified_quotes == [QUOTE]


def test_invented_citation_is_reported_and_nothing_valid_left_hands_off(monkeypatch):
    answer = ask(monkeypatch, reply_json(answer="60 days.", citations=[{"id": "returns-9", "quote": QUOTE}]))
    assert answer.abstained and answer.text == grounded.HANDOFF
    assert answer.invented_citations == ["returns-9"] and not answer.malformed


def test_an_id_copied_with_its_brackets_is_still_a_valid_citation(monkeypatch):
    answer = ask(monkeypatch, reply_json(citations=[{"id": "[returns-1]", "quote": QUOTE}]))
    assert (answer.text, answer.abstained) == ("30 days.", False)
    assert answer.citations == ["returns-1"] and answer.invented_citations == []


def test_a_real_id_keeps_the_answer_and_an_invented_one_beside_it_is_reported(monkeypatch):
    cited = [{"id": "returns-1", "quote": QUOTE}, {"id": " returns-1 ", "quote": QUOTE}, {"id": "returns-9", "quote": QUOTE}]
    answer = ask(monkeypatch, reply_json(citations=cited))
    assert answer.citations == ["returns-1"] and answer.invented_citations == ["returns-9"] and not answer.abstained


def test_the_switch_set_to_false_is_handed_off(monkeypatch):
    answer = ask(monkeypatch, reply_json(answerable=False, answer="", citations=[]))
    assert answer.abstained and answer.text == grounded.HANDOFF and not answer.malformed


def test_reply_cut_off_at_the_token_limit_is_handed_off_and_flagged(monkeypatch):
    cut = '{"answerable": true, "answer": "Returns are accepted within 30 days and ' + "x" * 900  # the string never closes
    answer = ask(monkeypatch, cut)
    assert answer.abstained and answer.malformed
    assert answer.text == grounded.HANDOFF and answer.citations == []


def test_reply_missing_a_required_field_is_handed_off_and_flagged(monkeypatch):
    answer = ask(monkeypatch, json.dumps({"answer": "30 days."}))
    assert answer.abstained and answer.malformed


def test_a_network_error_is_not_swallowed(monkeypatch):
    def broken(url, body):
        raise ConnectionError("ollama is down")

    monkeypatch.setattr(grounded, "post_with_retry", broken)
    with pytest.raises(ConnectionError):
        grounded.grounded_answer("q", EXCERPTS)


def test_the_model_is_asked_with_the_shown_ids_in_the_schema_and_in_the_prompt(monkeypatch):
    seen = {}

    def capture(url, body):
        seen.update(body)
        return {"message": {"content": reply_json()}}

    monkeypatch.setattr(grounded, "post_with_retry", capture)
    grounded.grounded_answer("How long?", EXCERPTS)
    assert seen["format"]["properties"]["citations"]["items"]["properties"]["id"]["enum"] == ["returns-1", "shipping-2"]
    assert "[returns-1]\nReturns are accepted" in seen["messages"][0]["content"]


def test_an_answer_of_no_is_still_an_answer_in_the_instruction():
    assert 'An answer of "no" is still an answer' in grounded.PROMPT


def test_the_app_asks_with_the_instruction_and_schema_the_lesson_measured():
    assert grounded.PROMPT == variants.QUOTES_NO
    assert grounded.schema(["a#1", "b#2"]) == variants.quotes_schema(["a#1", "b#2"])
    assert grounded.HANDOFF == variants.HANDOFF


@pytest.mark.parametrize("raw", ["[returns-us#2]", " returns-us#2. ", '"returns-us#2"'])
def test_clean_id_matches_the_lessons_rule(raw):
    assert grounded.clean_id(raw) == variants.clean_id(raw) == "returns-us#2"
