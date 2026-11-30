"""The golden question set and the text matching used to score retrieval.

Evidence is stored as an exact fragment of a document, not as a chunk id,
so the same golden set scores every chunking strategy fairly: a retrieved
chunk "contains" a piece of evidence if the fragment appears inside it.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator

GOLDEN_PATH = Path(__file__).resolve().parent / "golden.yaml"
CUSTOMER_PATH = GOLDEN_PATH.with_name("golden_customer.yaml")
CUSTOMER_CONVERSATIONS_PATH = GOLDEN_PATH.with_name("conversations_customer.yaml")

_MARKDOWN = re.compile(r"[*_`#>]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, drop Markdown symbols and table pipes, collapse whitespace."""
    text = _MARKDOWN.sub("", text.lower()).replace("|", " ")
    return _SPACES.sub(" ", text).strip()


class Evidence(BaseModel):
    doc: str
    quote: str


class Question(BaseModel):
    id: str
    cat: str
    region: str | None
    q: str
    a: str
    facts: list[str]
    ev: list[Evidence]
    set: str = "docs"  # "docs": written while reading the help center; "customer": written from situations
    tags: list[str] = []  # difficulty and topic tags (customer set)
    trap: dict | None = None  # {doc, claim}: an archived page or community post that states a wrong answer

    @field_validator("ev", mode="before")
    @classmethod
    def _pairs_to_evidence(cls, value: list) -> list:
        """Accept [doc, quote] pairs (the YAML shorthand) as well as Evidence objects or dicts."""
        return [item if isinstance(item, (dict, Evidence)) else {"doc": item[0], "quote": item[1]}
                for item in value]

    @property
    def answerable(self) -> bool:
        return self.cat != "unanswerable"


class Turn(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class Conversation(BaseModel):
    """A chat whose last user message only makes sense with the earlier turns."""

    id: str
    region: str | None
    turns: list[Turn]
    a: str
    facts: list[str]
    ev: list[Evidence]
    set: str = "docs"

    _pairs_to_evidence = field_validator("ev", mode="before")(Question._pairs_to_evidence.__func__)

    @property
    def last_question(self) -> str:
        return self.turns[-1].content

    def as_question(self) -> Question:
        """The conversation scored like a single question (its last message)."""
        return Question(id=self.id, cat="follow-up", region=self.region, q=self.last_question,
                        a=self.a, facts=self.facts, ev=[e.model_dump() for e in self.ev], set=self.set)


def _check_unique(items: list) -> None:
    ids = [item.id for item in items]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"duplicate ids: {sorted(duplicates)}")


def load_golden(path: Path = GOLDEN_PATH, set_name: str = "docs") -> list[Question]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    questions = [Question.model_validate({**item, "set": set_name}) for item in raw]
    _check_unique(questions)
    return questions


def load_all_golden() -> list[Question]:
    """Both question sets: the doc-phrased one and, once it exists, the customer-phrased one."""
    questions = load_golden()
    if CUSTOMER_PATH.exists():
        questions += load_golden(CUSTOMER_PATH, set_name="customer")
    _check_unique(questions)
    return questions


def load_conversations(path: Path = GOLDEN_PATH.with_name("conversations.yaml"),
                       set_name: str = "docs") -> list[Conversation]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    conversations = [Conversation.model_validate({**item, "set": set_name}) for item in raw]
    _check_unique(conversations)
    return conversations


def load_all_conversations() -> list[Conversation]:
    conversations = load_conversations()
    if CUSTOMER_CONVERSATIONS_PATH.exists():
        conversations += load_conversations(CUSTOMER_CONVERSATIONS_PATH, set_name="customer")
    _check_unique(conversations)
    return conversations


def contains_evidence(chunk_text: str, evidence: Evidence) -> bool:
    return normalize(evidence.quote) in normalize(chunk_text)
