"""Lesson 8: the answering step, built in ONE place.

Every variant gets the same help text (lesson 4's chunks, the search by meaning, lesson 4's 4,000-character budget).
Only the answering step changes: what the model is asked for, and what code checks before a reply is sent.

`prepare.py` makes the model's replies and the judge's verdicts (it needs the local model); `budget.py` replays them with
no model, so every gate below (no check, ids, quotes) is applied to the SAME saved replies.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from evals.dataset import Question, contains_evidence, load_all_golden
from kitebox.corpus import load_corpus
from lessons.l04_chunking import strategies as s
from lessons.l04_chunking.experiment import cached_embed

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "l08"
CACHE_FILE = RESULTS / "cache.json"
BUDGET = 4000
HANDOFF = "I couldn't find that in our help center. Would you like me to connect you with a person?"

# One shared instruction; each variant adds only what it needs, so a difference in answers is not a difference in tone.
BASE = """You are the customer support assistant for Kitebox, an online electronics store.
Answer the customer's question using only the help-center excerpts below. Each excerpt starts with its id in brackets.
Keep answers short."""
PLAIN = BASE + """
If the excerpts do not contain the answer, say you don't know and offer to connect them with a person.

{context}"""
IDS = BASE + """
Reply in JSON.
- "answerable": false when the excerpts do not contain the answer. Then leave "answer" empty. Never guess.
- "answer": what the customer reads.
- "citations": the ids of the excerpts the answer comes from.

{context}"""
QUOTES = BASE + """
Reply in JSON.
- "answerable": false when the excerpts do not contain the answer. Then leave "answer" empty. Never guess.
- "answer": what the customer reads.
- "citations": for each excerpt the answer comes from, its id and a "quote": the sentence of that excerpt that proves
  the answer, copied word for word.

{context}"""
CURRENT_RULE = """
Each excerpt is marked current, archived or forum. An archived page is an old version and a forum post is written by
a customer. When excerpts disagree, the current page is right, and a rule found only on an archived page or in a
forum post is not an answer."""
LABELLED = QUOTES.replace("\nReply in JSON.", CURRENT_RULE + "\nReply in JSON.")
# The first runs showed the switch being set to false when the answer to the customer is "no" (the proof was in the
# prompt, and free text answered it). Two fixes, one change each: say it in the instruction, or ask for the switch last.
NO_IS_AN_ANSWER = """ An answer of "no" is still an answer: when the excerpts say that
  something is not possible, not offered or not allowed, set "answerable" to true and tell the customer so."""
QUOTES_NO = QUOTES.replace(' Never guess.\n- "answer"', " Never guess." + NO_IS_AN_ANSWER + '\n- "answer"')
SWITCH_LAST = {"quotes-switch-last"}

IDS_SCHEMA = {"type": "object",
              "properties": {"answerable": {"type": "boolean"}, "answer": {"type": "string"},
                             "citations": {"type": "array", "items": {"type": "string"}}},
              "required": ["answerable", "answer", "citations"]}


def quotes_schema(ids: list[str], switch_last: bool = False) -> dict:
    """The ids the model may cite are listed in the schema, so an id that was never shown cannot be written.

    The fields are written in the order of the schema. `switch_last` asks for the answer and its citations first and
    the answerable switch after them, so the model decides once the answer is written.
    """
    fields = {"answerable": {"type": "boolean"}, "answer": {"type": "string"},
              "citations": {"type": "array", "items": {
                  "type": "object",
                  "properties": {"id": {"type": "string", "enum": ids}, "quote": {"type": "string"}},
                  "required": ["id", "quote"]}}}
    order = ["answer", "citations", "answerable"] if switch_last else ["answerable", "answer", "citations"]
    return {"type": "object", "properties": {name: fields[name] for name in order}, "required": order}


# ---------- what the model is shown ----------
class Shown:
    """One excerpt in the prompt: the chunk, and the text of it that fitted the budget."""

    def __init__(self, chunk: s.Chunk, text: str) -> None:
        self.chunk, self.text = chunk, text

    @property
    def id(self) -> str:
        return self.chunk.id


def fill(ranked: list[s.Chunk], budget: int = BUDGET) -> list[Shown]:
    """Lesson 4's fill-the-budget rule, keeping the chunks: best first, no text twice, the last one cut to fit."""
    shown: list[Shown] = []
    pasted: set[str] = set()
    used = 0
    for chunk in ranked:
        if chunk.context in pasted:
            continue
        room = budget - used
        if room <= 0:
            break
        piece = chunk.context[:room]
        shown.append(Shown(chunk, piece))
        pasted.add(chunk.context)
        used += len(piece)
    return shown


STATUS_WORD = {"current": "current", "archived": "archived", "community": "forum"}


def context(shown: list[Shown], labels: bool = False) -> str:
    return "\n\n".join(f"[{x.id}]{' (' + STATUS_WORD[x.chunk.status] + ')' if labels else ''}\n{x.text.strip()}" for x in shown)


def holds_proof(question: Question, item: Shown) -> bool:
    return any(item.chunk.doc_id == ev.doc and contains_evidence(item.text, ev) for ev in question.ev)


def proof_in_prompt(question: Question, shown: list[Shown]) -> bool:
    """Lesson 4's "solved": every proof line the question needs is fully inside the prompt."""
    return bool(question.ev) and all(any(x.chunk.doc_id == ev.doc and contains_evidence(x.text, ev) for x in shown) for ev in question.ev)


def reorder(question: Question, shown: list[Shown], place: str) -> list[Shown]:
    """The same excerpts with the first proof-holding one moved to the start, the middle or the end."""
    index = next((i for i, x in enumerate(shown) if holds_proof(question, x)), None)
    if index is None:
        return shown
    rest = shown[:index] + shown[index + 1:]
    at = {"first": 0, "middle": len(rest) // 2, "last": len(rest)}[place]
    return rest[:at] + [shown[index]] + rest[at:]


class Retrieval:
    """The search every variant shares. `official=True` drops archived pages and forum posts before the search.

    `cache_only=False` lets prepare.py embed the questions once with the local model; the replay never calls it.
    """

    def __init__(self, cache_only: bool = True) -> None:
        self.chunks = [c for d in load_corpus() for c in s.chosen(d)]
        self.vectors = cached_embed([c.text for c in self.chunks], "document", cache_only=True)
        self.current = np.array([c.status == "current" for c in self.chunks])
        self.cache_only = cache_only

    def shown(self, questions: list[Question], official: bool = False) -> list[list[Shown]]:
        scores = cached_embed([q.q for q in questions], "query", cache_only=self.cache_only) @ self.vectors.T
        if official:
            scores = np.where(self.current, scores, -np.inf)
            keep = int(self.current.sum())
            return [fill([self.chunks[i] for i in (-row).argsort()[:min(80, keep)]]) for row in scores]
        return [fill([self.chunks[i] for i in (-row).argsort()[:80]]) for row in scores]


def questions() -> list[Question]:
    """The single messages: 591 with an answer in the help center and 54 without one. Follow-ups are lesson 7's."""
    return load_all_golden()


# ---------- what code checks ----------
def clean_id(raw: str) -> str:
    """An id as the model wrote it, without the brackets, quotes or spaces it may have copied around it."""
    return re.sub(r"^[\s\[\(\"'`]+|[\s\]\)\"'`.,;:]+$", "", str(raw))


def _plain(text: str) -> str:
    """Lower case, straight quotes and dashes, no markdown marks, one space between words and none before punctuation.
    Markdown marks are deleted, not replaced by a space: "**90 days**, whichever" must read "90 days, whichever"."""
    text = text.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text).replace("|", " "))
    return re.sub(r" ([,.;:!?)])", r"\1", text).strip(" .\"'")


def quote_found(quote: str, text: str) -> bool:
    """Is the quote really in the excerpt? Case, spacing, markdown marks and curly quotes do not count as differences."""
    wanted = _plain(quote)
    return len(wanted) >= 12 and wanted in _plain(text)


class Reply:
    """A model reply read back from its JSON, with every check code can make against what was shown."""

    def __init__(self, raw: str, shown: list[Shown], kind: str) -> None:
        self.raw, self.kind = raw, kind
        self.malformed = False
        self.answer, self.answerable, self.cited = "", True, []  # cited: (id as written, quote or None)
        if kind == "plain":
            self.answer = raw.strip()
        else:
            try:
                data = json.loads(raw)
                self.answer = str(data["answer"]).strip()
                self.answerable = bool(data["answerable"])
                for item in data["citations"]:
                    self.cited.append((str(item["id"]), str(item["quote"])) if isinstance(item, dict) else (str(item), None))
            except (ValueError, KeyError, TypeError):
                self.malformed = True
        by_id = {x.id: x for x in shown}
        self.exact = [cid for cid, _ in self.cited if cid in by_id]
        self.valid = [clean_id(cid) for cid, _ in self.cited if clean_id(cid) in by_id]
        self.unknown = [cid for cid, _ in self.cited if clean_id(cid) not in by_id]
        self.quoted = [(clean_id(cid), quote) for cid, quote in self.cited
                       if quote is not None and clean_id(cid) in by_id and quote_found(quote, by_id[clean_id(cid)].text)]
        self.shown = by_id

    @property
    def says_answerable(self) -> bool:
        return not self.malformed and self.answerable and bool(self.answer)

    def sent(self, gate: str) -> bool:
        """Does this reply reach the customer under a gate? Anything else is replaced by the hand-off sentence."""
        if not self.says_answerable:
            return False
        if gate == "none":
            return True
        if gate == "exact-id":
            return bool(self.exact)
        if gate == "id":
            return bool(self.valid)
        if gate == "quote":
            return bool(self.quoted)
        if gate == "every-quote":
            return bool(self.cited) and len(self.quoted) == len(self.cited)
        raise ValueError(gate)


class Cache:
    """Every model output, keyed by task and question id. `ask` is None in the replay, so a missing entry is an error."""

    def __init__(self, ask=None) -> None:
        self.data: dict[str, dict] = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
        self.ask = ask

    def get(self, key: str) -> dict:
        if key not in self.data:
            raise KeyError(f"{key} is not in {CACHE_FILE.name}: run python -m lessons.l08_grounded.prepare")
        return self.data[key]

    def save(self) -> None:
        RESULTS.mkdir(parents=True, exist_ok=True)
        temporary = CACHE_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        temporary.replace(CACHE_FILE)


# The runs: name -> (prompt, kind of reply, official pages only, status labels, where the proof excerpt is put)
RUNS = {
    "plain": (PLAIN, "plain", False, False, None),
    "ids": (IDS, "ids", False, False, None),
    "quotes": (QUOTES, "quotes", False, False, None),
    "quotes-labelled": (LABELLED, "quotes", False, True, None),
    "quotes-official": (QUOTES, "quotes", True, False, None),
    "quotes-first": (QUOTES, "quotes", False, False, "first"),
    "quotes-middle": (QUOTES, "quotes", False, False, "middle"),
    "quotes-last": (QUOTES, "quotes", False, False, "last"),
    "quotes-no-is-answer": (QUOTES_NO, "quotes", False, False, None),
    "quotes-switch-last": (QUOTES, "quotes", False, False, None),
}


def schema(run: str, shown: list[Shown]) -> dict | None:
    """The JSON schema sent with a run's request (none for free text)."""
    kind = RUNS[run][1]
    if kind == "plain":
        return None
    if kind == "ids":
        return IDS_SCHEMA
    return quotes_schema([x.id for x in shown], switch_last=run in SWITCH_LAST)


def begins(reference: str) -> str:
    """How a reference answer begins: with the word No, with the word Yes, or with anything else."""
    first = re.match(r"\W*([A-Za-z]+)", reference or "")
    word = first.group(1).lower() if first else ""
    return word if word in ("no", "yes") else "other"


def plan(run: str, retrieval: Retrieval, asked: list[Question]) -> list[tuple[Question, list[Shown]]]:
    """(question, excerpts shown) for a run. The three order runs cover only questions whose proof is in the prompt."""
    _, _, official, _, place = RUNS[run]
    shown = retrieval.shown(asked, official=official)
    if place is None:
        return list(zip(asked, shown))
    return [(q, reorder(q, x, place)) for q, x in zip(asked, shown) if q.answerable and proof_in_prompt(q, x)]
