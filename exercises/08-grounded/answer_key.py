"""Exercise 08, one worked solution. Try starter.py first."""

import re

HANDOFF = "I couldn't find that in our help center. Would you like me to connect you with a person?"
AROUND = " \t\n[]()\"'.,"


def clean_id(raw: str) -> str:
    return raw.strip(AROUND)


def known_ids(cited: list[str], shown: list[str]) -> tuple[list[str], list[str]]:
    known: list[str] = []
    unknown: list[str] = []
    for raw in cited:
        cleaned = clean_id(raw)
        if cleaned not in shown:
            unknown.append(raw)
        elif cleaned not in known:
            known.append(cleaned)
    return known, unknown


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[*_`]", "", text.lower()).split())


def quote_found(quote: str, excerpt: str) -> bool:
    wanted = _plain(quote)
    return len(wanted) >= 12 and wanted in _plain(excerpt)


def what_to_send(reply: dict, excerpts: dict[str, str], gate: str) -> str:
    if gate not in ("none", "id", "quote"):
        raise ValueError(f"unknown gate: {gate}")
    if not reply["answerable"] or not reply["answer"].strip():
        return HANDOFF
    cited = [(clean_id(c["id"]), c["quote"]) for c in reply["citations"]]
    if gate == "id" and not any(cid in excerpts for cid, _ in cited):
        return HANDOFF
    if gate == "quote" and not any(cid in excerpts and quote_found(quote, excerpts[cid]) for cid, quote in cited):
        return HANDOFF
    return reply["answer"]


def gate_report(verdicts: list[str], sent: list[bool]) -> dict[str, int]:
    pairs = list(zip(verdicts, sent))
    return {"right sent": sum(v == "correct" and s for v, s in pairs),
            "wrong sent": sum(v == "incorrect" and s for v, s in pairs),
            "right lost": sum(v == "correct" and not s for v, s in pairs),
            "wrong stopped": sum(v == "incorrect" and not s for v, s in pairs)}
