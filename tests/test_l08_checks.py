"""The checks lesson 8 makes in code, on replies written out by hand (no model, no corpus)."""

import json
from types import SimpleNamespace

from lessons.l08_grounded import variants as v


def shown(*pairs):
    return [v.Shown(SimpleNamespace(id=cid, doc_id=cid.split("#")[0], context=text, status="current"), text) for cid, text in pairs]


EXCERPTS = shown(("returns-us#2", "Most items can be returned within 30 days of delivery."),
                 ("promo-codes#1", "Promo codes cannot be used on gift cards or Kitebox Plus memberships."))


def reply(data, kind="quotes"):
    return v.Reply(json.dumps(data), EXCERPTS, kind)


def test_an_id_copied_with_its_brackets_is_still_the_same_id():
    assert v.clean_id("[returns-us#2]") == "returns-us#2"
    assert v.clean_id(" returns-us#2. ") == "returns-us#2"


def test_an_exact_match_rejects_a_real_id_in_brackets_and_the_cleaned_match_keeps_it():
    r = reply({"answerable": True, "answer": "30 days.", "citations": ["[returns-us#2]"]}, kind="ids")
    assert r.exact == [] and r.valid == ["returns-us#2"] and r.unknown == []
    assert not r.sent("exact-id") and r.sent("id")


def test_an_id_that_was_never_shown_is_unknown():
    r = reply({"answerable": True, "answer": "30 days.", "citations": ["returns-eu#9"]}, kind="ids")
    assert r.valid == [] and r.unknown == ["returns-eu#9"] and not r.sent("id") and r.sent("none")


def test_a_quote_counts_only_when_it_is_in_the_cited_excerpt():
    good = {"id": "returns-us#2", "quote": "returned within 30 days of delivery"}
    wrong_place = {"id": "promo-codes#1", "quote": "returned within 30 days of delivery"}
    made_up = {"id": "returns-us#2", "quote": "returned within 60 days of delivery"}
    assert reply({"answerable": True, "answer": "30 days.", "citations": [good]}).sent("quote")
    assert not reply({"answerable": True, "answer": "30 days.", "citations": [wrong_place]}).sent("quote")
    assert not reply({"answerable": True, "answer": "60 days.", "citations": [made_up]}).sent("quote")
    both = reply({"answerable": True, "answer": "30 days.", "citations": [good, made_up]})
    assert both.sent("quote") and not both.sent("every-quote")


def test_case_spacing_and_curly_quotes_do_not_break_a_quote():
    assert v.quote_found("Returned  within 30 days of delivery.", EXCERPTS[0].text)
    assert v.quote_found("“Promo codes cannot be used on gift cards”", EXCERPTS[1].text)


def test_bold_marks_in_the_page_do_not_split_a_word_from_its_comma():
    page = "A replacement is covered for the rest of the original warranty, or for **90 days**, whichever is longer."
    assert v.quote_found("covered for the rest of the original warranty, or for 90 days, whichever is longer.", page)
    assert v.quote_found("Reset: switch it off and on **5 times**, until the bulb flashes yellow.", "Reset: switch it off and on 5 times , until the bulb flashes yellow")


def test_a_table_row_quote_matches_its_cells():
    assert v.quote_found("American Express, Discover | Yes | No", "| American Express, Discover | Yes | No |")


def test_a_very_short_quote_proves_nothing():
    assert not v.quote_found("30 days", EXCERPTS[0].text)


def test_not_answerable_an_empty_answer_and_broken_json_are_never_sent():
    assert not reply({"answerable": False, "answer": "", "citations": []}).sent("none")
    assert not reply({"answerable": True, "answer": " ", "citations": []}).sent("none")
    broken = v.Reply('{"answerable": true, "answer": "30 da', EXCERPTS, "quotes")
    assert broken.malformed and not broken.sent("none")


def test_a_plain_reply_is_always_sent_because_code_has_nothing_to_check():
    assert v.Reply("You have 30 days.", EXCERPTS, "plain").sent("none")


def test_the_budget_takes_the_best_first_and_cuts_the_last_one():
    chunks = [SimpleNamespace(id=f"d#{i}", doc_id="d", context="x" * 60, status="current") for i in range(3)]
    chunks[1].context = "y" * 60
    chunks[2].context = "z" * 60
    filled = v.fill(chunks, budget=100)
    assert [x.id for x in filled] == ["d#0", "d#1"] and [len(x.text) for x in filled] == [60, 40]


def test_the_switch_can_be_asked_for_last_and_the_default_order_is_unchanged():
    first, last = v.quotes_schema(["a#1"]), v.quotes_schema(["a#1"], switch_last=True)
    assert list(first["properties"]) == first["required"] == ["answerable", "answer", "citations"]
    assert list(last["properties"]) == last["required"] == ["answer", "citations", "answerable"]
    assert first["properties"]["citations"] == last["properties"]["citations"]


def test_each_fix_run_changes_one_thing():
    assert v.QUOTES_NO != v.QUOTES and v.QUOTES_NO.replace(v.NO_IS_AN_ANSWER, "") == v.QUOTES
    assert v.RUNS["quotes-no-is-answer"][0] == v.QUOTES_NO and v.RUNS["quotes-switch-last"][0] == v.QUOTES
    assert list(v.schema("quotes-switch-last", EXCERPTS)["properties"])[-1] == "answerable"
    assert next(iter(v.schema("quotes-no-is-answer", EXCERPTS)["properties"])) == "answerable"
    assert v.schema("plain", EXCERPTS) is None and v.schema("ids", EXCERPTS) == v.IDS_SCHEMA


def test_how_a_reference_answer_begins():
    assert v.begins("No. Gift cards cannot be returned.") == "no"
    assert v.begins("Yes. Sales tax is refunded.") == "yes"
    assert v.begins("None of the plans cover loss.") == "other" and v.begins("$130 plus the sales tax.") == "other"


def test_the_schema_lists_the_ids_that_were_shown():
    assert v.quotes_schema(["a#1", "b#2"])["properties"]["citations"]["items"]["properties"]["id"]["enum"] == ["a#1", "b#2"]
