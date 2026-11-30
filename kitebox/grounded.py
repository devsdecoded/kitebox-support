"""Grounded answers: the model says which excerpt each claim came from and quotes the sentence; code checks it.

The model answers in JSON, in a schema that Ollama enforces (structured output):
  answerable  true when the excerpts answer the question (an answer of "no" is still an answer)
  answer      what the customer reads
  citations   for each excerpt used: its id, which can only be an id that was shown, and a quote copied word for word
Code runs four checks and sends the model's answer only when all four pass: the reply can be read, the model says it
is answerable, a cited id was shown, and a quote is really in the excerpt it names. Otherwise the customer gets one fixed
sentence, the hand-off. The model proposes; code decides what reaches the customer.

What lesson 8 measured about this format: the checks catch pointers that lead nowhere and not wrong claims (a quote that
is really in its excerpt can still support a different answer than the one given), and every field changes what the model
writes, so a format is measured like any other change.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

from kitebox.config import settings
from kitebox.llm import post_with_retry

HANDOFF = "I couldn't find that in our help center. Would you like me to connect you with a person?"

# The same instruction as the lesson's measured runs (tests/test_grounded.py keeps the two equal).
PROMPT = """You are the customer support assistant for Kitebox, an online electronics store.
Answer the customer's question using only the help-center excerpts below. Each excerpt starts with its id in brackets.
Keep answers short.
Reply in JSON.
- "answerable": false when the excerpts do not contain the answer. Then leave "answer" empty. Never guess. An answer of "no" is still an answer: when the excerpts say that
  something is not possible, not offered or not allowed, set "answerable" to true and tell the customer so.
- "answer": what the customer reads.
- "citations": for each excerpt the answer comes from, its id and a "quote": the sentence of that excerpt that proves
  the answer, copied word for word.

{context}"""

MIN_QUOTE_CHARS = 12  # a shorter quote proves nothing


def schema(ids: list[str]) -> dict:
    """The reply's shape. The id field lists the excerpts that were shown, so an id that was never shown cannot be written."""
    return {
        "type": "object",
        "properties": {
            "answerable": {"type": "boolean"},
            "answer": {"type": "string"},
            "citations": {"type": "array", "items": {
                "type": "object",
                "properties": {"id": {"type": "string", "enum": ids}, "quote": {"type": "string"}},
                "required": ["id", "quote"]}},
        },
        "required": ["answerable", "answer", "citations"],
    }


class Citation(BaseModel):
    id: str
    quote: str


class ModelAnswer(BaseModel):
    answerable: bool
    answer: str
    citations: list[Citation]


class CheckedAnswer(BaseModel):
    text: str  # what the customer sees
    citations: list[str]  # ids that were shown, with a quote really found in that excerpt
    invented_citations: list[str]  # ids the model cited but was never shown
    unverified_quotes: list[str]  # quotes that are not in the excerpt they name
    abstained: bool
    malformed: bool = False  # the reply was not valid JSON, so nothing the model wrote reached the customer


class MalformedAnswer(ValueError):
    """The model's reply could not be parsed as the answer schema."""


def ask_model(question: str, excerpts: dict[str, str]) -> ModelAnswer:
    context = "\n\n".join(f"[{cid}]\n{text}" for cid, text in excerpts.items())
    body = {
        "model": settings.chat_model,
        "messages": [{"role": "system", "content": PROMPT.format(context=context)},
                     {"role": "user", "content": question}],
        "stream": False,
        "think": False,
        "format": schema(list(excerpts)),
        "options": {"temperature": 0, "presence_penalty": 0, "seed": settings.seed, "num_ctx": 8192, "num_predict": 500},
    }
    data = post_with_retry(f"{settings.ollama_url}/api/chat", body)
    try:
        return ModelAnswer.model_validate(json.loads(data["message"]["content"]))
    except ValueError as error:  # JSONDecodeError and pydantic's ValidationError are both ValueErrors
        raise MalformedAnswer(f"{type(error).__name__}: {error}") from error


def clean_id(raw: str) -> str:
    """An id as the model wrote it, without the brackets, quotes or spaces it may have copied around it."""
    return re.sub(r"^[\s\[\(\"'`]+|[\s\]\)\"'`.,;:]+$", "", raw)


def _plain(text: str) -> str:
    """Lower case, straight quotes and dashes, no markdown marks, one space between words and none before punctuation.
    Markdown marks are deleted, not replaced by a space: "**90 days**, whichever" must read "90 days, whichever"."""
    text = text.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", re.sub(r"[*_`]", "", text).replace("|", " "))
    return re.sub(r" ([,.;:!?)])", r"\1", text).strip(" .\"'")


def quote_found(quote: str, text: str) -> bool:
    """Is the quote really in the excerpt? Case, spacing, markdown marks and curly quotes do not count as differences."""
    wanted = _plain(quote)
    return len(wanted) >= MIN_QUOTE_CHARS and wanted in _plain(text)


def check(model_answer: ModelAnswer, excerpts: dict[str, str]) -> CheckedAnswer:
    """The gate. A cited id is compared after cleaning ("[returns-us#2]" is the excerpt returns-us#2, not an invented id),
    and a quote counts only when it is found in the excerpt its own citation names."""
    cited = [(c.id, clean_id(c.id), c.quote) for c in model_answer.citations]
    invented = [raw for raw, cid, _ in cited if cid not in excerpts]
    shown = [(cid, quote) for _, cid, quote in cited if cid in excerpts]
    found = list(dict.fromkeys(cid for cid, quote in shown if quote_found(quote, excerpts[cid])))
    unverified = [quote for cid, quote in shown if not quote_found(quote, excerpts[cid])]
    grounded = model_answer.answerable and bool(model_answer.answer.strip()) and bool(found)
    return CheckedAnswer(text=model_answer.answer if grounded else HANDOFF, citations=found, invented_citations=invented,
                         unverified_quotes=unverified, abstained=not grounded)


def grounded_answer(question: str, excerpts: dict[str, str]) -> CheckedAnswer:
    """A reply that is not valid JSON (for example cut off at the token limit) is never sent: hand off and flag it."""
    try:
        return check(ask_model(question, excerpts), excerpts)
    except MalformedAnswer:
        return CheckedAnswer(text=HANDOFF, citations=[], invented_citations=[], unverified_quotes=[], abstained=True, malformed=True)
