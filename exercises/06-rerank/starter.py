"""Exercise 06 starter: the code around a reranker.

A reranker is a model that reads the question together with one candidate chunk and returns one relevance score.
The model is somebody else's work. Everything around it is yours: which candidates it reads, what happens to the
ones it never reads, what a length limit hides from it, and whether the new order is better.
No model is needed here: the scores come from a small table in the tests.
"""


def rerank(first: list[int], scores: dict[int, float], depth: int) -> list[int]:
    """Return the first search's list with its top `depth` candidates re-sorted by reranker score.

    `first` holds chunk numbers, best first, as the first search ranked them. `scores` gives the reranker's score
    for a chunk, higher is better. Only the top `depth` chunks are read by the reranker:
      - sort those by score, highest first; two chunks with the same score keep the order they had in `first`;
      - every chunk below `depth` keeps its place after them, in the order of `first`.
    depth 0 changes nothing, and a depth larger than the list re-sorts the whole list.
    """
    raise NotImplementedError("your code here")


def reranker_can_help(first: list[int], holders: set[int], depth: int) -> bool:
    """Is at least one chunk that holds the proof line among the top `depth` candidates?

    `holders` is the set of chunk numbers that contain the proof line. If none of them is in the top `depth`,
    no reranker, however good, can bring the answer up: it only re-orders what it is given.
    """
    raise NotImplementedError("your code here")


def filter_then_rerank(first: list[int], scores: dict[int, float], status: dict[int, str], depth: int) -> list[int]:
    """Drop every chunk whose status is not "current", then rerank the top `depth` of what is left.

    The order of the two steps matters: filtering first gives the reranker's `depth` places to pages that are
    allowed to answer, instead of spending them on forum posts and archived copies.
    """
    raise NotImplementedError("your code here")


def tokens_read(question_tokens: int, chunk_tokens: int, limit: int = 512, special: int = 3) -> int:
    """How many of the chunk's tokens does the reranker read?

    The model's input is the question and the chunk in one sequence, plus `special` marker tokens, and it is cut
    at `limit` tokens. The question is kept whole and the END of the chunk is cut. So the chunk gets what is left
    of the limit after the markers and the question, and never less than zero.
    """
    raise NotImplementedError("your code here")


def gained_lost(before: list[bool], after: list[bool]) -> tuple[int, int]:
    """Compare two runs on the same questions: (gained, lost).

    `before[i]` and `after[i]` say whether question i was solved by the old and by the new ranking.
    gained = solved now and not before; lost = solved before and not now.
    """
    raise NotImplementedError("your code here")
