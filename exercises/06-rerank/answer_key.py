"""Exercise 06 worked solution. Try the starter first."""


def rerank(first: list[int], scores: dict[int, float], depth: int) -> list[int]:
    head = sorted(first[:depth], key=lambda chunk: -scores[chunk])  # sorted() is stable: ties keep their order
    return head + first[depth:]


def reranker_can_help(first: list[int], holders: set[int], depth: int) -> bool:
    return any(chunk in holders for chunk in first[:depth])


def filter_then_rerank(first: list[int], scores: dict[int, float], status: dict[int, str], depth: int) -> list[int]:
    allowed = [chunk for chunk in first if status[chunk] == "current"]
    return rerank(allowed, scores, depth)


def tokens_read(question_tokens: int, chunk_tokens: int, limit: int = 512, special: int = 3) -> int:
    room = limit - special - question_tokens
    return max(0, min(chunk_tokens, room))


def gained_lost(before: list[bool], after: list[bool]) -> tuple[int, int]:
    gained = sum(new and not old for old, new in zip(before, after))
    lost = sum(old and not new for old, new in zip(before, after))
    return gained, lost
