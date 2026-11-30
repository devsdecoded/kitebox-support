"""Exercise 08 starter: the checks around a grounded answer.

The model is asked for a reply in JSON: is the question answerable from the excerpts, the answer, and for each excerpt
it used, the excerpt's id and a quote copied from it. The model's writing is not yours to fix here. The checks are:
which ids were really shown, whether a quote is really in the excerpt it names, what reaches the customer, and what a
check costs in right answers. No model is needed: the "replies" in the tests are plain dictionaries.
"""

HANDOFF = "I couldn't find that in our help center. Would you like me to connect you with a person?"


def clean_id(raw: str) -> str:
    """An excerpt id as the model wrote it, without what it may have copied around it.

    Remove spaces, square brackets, round brackets, quotation marks and a full stop or comma from both ends:
    "[returns-us#2]" and " returns-us#2. " are both the id "returns-us#2". The inside of the id is left alone.
    """
    raise NotImplementedError("your code here")


def known_ids(cited: list[str], shown: list[str]) -> tuple[list[str], list[str]]:
    """Split the ids a reply cites into (ids that were shown, ids that were never shown).

    Compare CLEANED ids. The first list holds the cleaned ids, in the order they were cited, each one once.
    The second list holds the ids as the model wrote them, so you can read them in your log.
    """
    raise NotImplementedError("your code here")


def quote_found(quote: str, excerpt: str) -> bool:
    """Is the quote really in the excerpt?

    Upper and lower case, the amount of white space and the markdown marks "*", "_" and "`" do not count as a
    difference. A mark is DELETED, not replaced by a space: the page text "for **90 days**, whichever" must match the
    quote "for 90 days, whichever". A quote shorter than 12 characters (after trimming spaces) proves nothing and is
    never accepted.
    """
    raise NotImplementedError("your code here")


def what_to_send(reply: dict, excerpts: dict[str, str], gate: str) -> str:
    """The text the customer gets: the model's answer, or HANDOFF.

    `reply` is {"answerable": bool, "answer": str, "citations": [{"id": str, "quote": str}, ...]} and `excerpts` maps
    each shown id to its text. HANDOFF is sent when "answerable" is false or the answer is empty, and otherwise:
    gate "none":  never (the answer is always sent);
    gate "id":    when no cited id was shown;
    gate "quote": when no citation has BOTH a shown id and a quote found in THAT excerpt.
    Any other gate is a mistake: raise ValueError.
    """
    raise NotImplementedError("your code here")


def gate_report(verdicts: list[str], sent: list[bool]) -> dict[str, int]:
    """What a gate did to a set of replies.

    `verdicts[i]` is the judge's word for what the model wrote ("correct", "partial" or "incorrect") and `sent[i]`
    says whether the gate let it through. Return {"right sent": ..., "wrong sent": ..., "right lost": ...,
    "wrong stopped": ...}, where right means "correct" and wrong means "incorrect". Partial answers are in none of
    the four: count them separately when you need them.
    """
    raise NotImplementedError("your code here")
