"""Exercise 07 starter: the code around a query rewriter.

In a chat, the customer's last message is often not a search on its own ("and the Pro version?"). Something has to
decide what text the search gets: the last message, the customer's turns pasted together, or a standalone question
written by a model. The model's writing is not yours to fix here. The code around it is: what is searched, what
happens when the rewriter fails, what the rewrite added that nobody said, and whether the change helped.
No model is needed: the "rewrites" in the tests are plain strings.
"""

Turn = tuple[str, str]  # (role, text), role is "user" or "assistant"


def search_text(turns: list[Turn], mode: str) -> str:
    """The text the search is given for a conversation.

    mode "last":     only the last message of the customer (role "user").
    mode "customer": every customer message, in order, joined by one space. The assistant's turns are left out.
    mode "all":      every turn, in order, joined by one space.
    Any other mode is a mistake: raise ValueError.
    """
    raise NotImplementedError("your code here")


def new_words(rewrite: str, turns: list[Turn]) -> list[str]:
    """The words of a rewrite that nobody said in the conversation, sorted, each one once.

    A word is a run of letters or digits, compared in lower case ("US." and "us" are the same word). A rewriter may
    reorder and drop words freely. A word that appears in no turn at all is a detail it made up, such as a country,
    and it is what you want to see in your log.
    """
    raise NotImplementedError("your code here")


def query_or_fallback(rewrite: str | None, turns: list[Turn]) -> str:
    """What to search with when the rewriter may have failed.

    Use the rewrite when there is one. When it is None (the model call failed or timed out) or holds no letters or
    digits at all, fall back to the customer's turns pasted together (search_text(turns, "customer")), so a rewriter
    outage is never an outage of the search.
    """
    raise NotImplementedError("your code here")


def interleave(first: list[int], second: list[int]) -> list[int]:
    """Merge two ranked lists of chunk numbers into one, without duplicates.

    Take place 1 of `first`, then place 1 of `second`, then place 2 of `first`, and so on. A chunk that is already
    in the merged list is skipped. When one list ends, the rest of the other follows in its order.
    """
    raise NotImplementedError("your code here")


def gained_lost_ids(ids: list[str], before: list[bool], after: list[bool]) -> tuple[list[str], list[str]]:
    """Compare two runs on the same conversations: (ids gained, ids lost), each in the order of `ids`.

    gained = solved now and not before; lost = solved before and not now. The lost ones are the ones to read:
    a rewriter that fixes sixteen conversations can break eight others.
    """
    raise NotImplementedError("your code here")
