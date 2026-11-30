"""Exercise 07 worked solution. Try the starter first."""

import re

Turn = tuple[str, str]


def search_text(turns: list[Turn], mode: str) -> str:
    customer = [text for role, text in turns if role == "user"]
    if mode == "last":
        return customer[-1]
    if mode == "customer":
        return " ".join(customer)
    if mode == "all":
        return " ".join(text for _, text in turns)
    raise ValueError(f"unknown mode: {mode}")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def new_words(rewrite: str, turns: list[Turn]) -> list[str]:
    said = set().union(*(_words(text) for _, text in turns)) if turns else set()
    return sorted(_words(rewrite) - said)


def query_or_fallback(rewrite: str | None, turns: list[Turn]) -> str:
    if rewrite is None or not _words(rewrite):
        return search_text(turns, "customer")
    return rewrite


def interleave(first: list[int], second: list[int]) -> list[int]:
    merged: list[int] = []
    for place in range(max(len(first), len(second))):
        for ranked in (first, second):
            if place < len(ranked) and ranked[place] not in merged:
                merged.append(ranked[place])
    return merged


def gained_lost_ids(ids: list[str], before: list[bool], after: list[bool]) -> tuple[list[str], list[str]]:
    gained = [i for i, old, new in zip(ids, before, after) if new and not old]
    lost = [i for i, old, new in zip(ids, before, after) if old and not new]
    return gained, lost
