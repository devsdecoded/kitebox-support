from lessons.l07_followups.pipeline import query_for_search

CHAT = [
    ("user", "how many devices can the Kite Buds 2 remember?"),
    ("assistant", "Kite Buds 2 remember 4 devices."),
    ("user", "and the over-ear headphones?"),
]
PASTED = "how many devices can the Kite Buds 2 remember? and the over-ear headphones?"


def boom(turns):
    raise TimeoutError("the rewriter did not answer in time")


def test_a_first_message_is_searched_as_typed_and_calls_no_model():
    assert query_for_search(CHAT[:1], boom) == "how many devices can the Kite Buds 2 remember?"


def test_a_follow_up_is_searched_with_the_first_line_of_the_rewrite():
    rewriter = lambda turns: "How many devices can the over-ear headphones remember?\n(note: switched product)"
    assert query_for_search(CHAT, rewriter) == "How many devices can the over-ear headphones remember?"


def test_a_failed_rewriter_falls_back_to_the_pasted_messages():
    assert query_for_search(CHAT, boom) == PASTED


def test_an_empty_rewrite_falls_back_to_the_pasted_messages():
    assert query_for_search(CHAT, lambda turns: "  \n ") == PASTED


def test_the_rewriter_gets_the_whole_conversation():
    seen = []
    query_for_search(CHAT, lambda turns: seen.append(turns) or "q")
    assert seen == [CHAT]
