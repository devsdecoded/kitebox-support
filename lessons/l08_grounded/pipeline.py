"""The answering step as lesson 8 shows it on screen: five steps, and a gate of four checks made in code.

Label each excerpt with its id, build a schema that allows only those ids, ask the model, run the checks, and send either the
model's answer or the fixed hand-off sentence. The raw reply and the result of every check are logged, because tracing a bad
reply needs that record.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from lessons.l08_grounded.variants import HANDOFF, QUOTES_NO, clean_id, quote_found, quotes_schema

log = logging.getLogger("grounded")

Ask = Callable[[str, str, dict], str]  # (instruction with the excerpts, question, JSON schema) -> the model's raw reply


@dataclass(frozen=True)
class Excerpt:
    id: str
    text: str


@dataclass(frozen=True)
class Checks:
    """One light per check of the gate. A check that did not run stays False."""

    reads: bool = False
    says_yes: bool = False
    id_shown: bool = False
    quote_found: bool = False
    answer: str = ""

    @property
    def passed(self) -> bool:
        return self.reads and self.says_yes and self.id_shown and self.quote_found


def run_checks(raw: str, excerpts: list[Excerpt]) -> Checks:
    texts = {e.id: e.text for e in excerpts}
    try:
        reply = json.loads(raw)
        answer = str(reply["answer"]).strip()
        says_yes = reply["answerable"] is True and bool(answer)
        cited = [(clean_id(c["id"]), str(c["quote"])) for c in reply["citations"]]
    except (ValueError, KeyError, TypeError):
        return Checks()
    shown = [(cid, quote) for cid, quote in cited if cid in texts]
    found = [cid for cid, quote in shown if quote_found(quote, texts[cid])]
    return Checks(reads=True, says_yes=says_yes, id_shown=bool(shown), quote_found=bool(found), answer=answer)


def grounded_reply(question: str, excerpts: list[Excerpt], ask: Ask) -> str:
    context = "\n\n".join(f"[{e.id}]\n{e.text}" for e in excerpts)  # 1. label each excerpt with its id
    schema = quotes_schema([e.id for e in excerpts])  # 2. only these ids can be written
    raw = ask(QUOTES_NO.format(context=context), question, schema)  # 3. ask the model, with the schema
    checks = run_checks(raw, excerpts)  # 4. run the checks
    log.info("reply=%r checks=%s", raw, checks)  # and keep the record
    return checks.answer if checks.passed else HANDOFF  # 5. the answer, or the hand-off
