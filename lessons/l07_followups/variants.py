"""The texts lesson 7 searches with, built in ONE place.

`prepare.py` makes the model outputs and the embeddings (it needs the local models); `budget.py` replays them with no
model. Saved embeddings are keyed by the exact list of texts, so both must build every list here.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

import yaml

from evals.dataset import Conversation, Question

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "l07"
CACHE_FILE = RESULTS / "cache.json"
REFERENCE_FILE = ROOT / "evals" / "followup_reference.yaml"

# The first prompt, unchanged from experiment.py: its saved outputs are the lesson's "before".
REWRITE = """Rewrite the customer's LAST message as one standalone question that someone could search a store's
help center with, without seeing the conversation. Keep every detail that matters: product names, the
country or region, dates, what they want. Output only the question.

Conversation:
{history}"""
# The second prompt, written after reading the first one's failures (it kept the old topic beside the new one,
# and it added a country nobody had named).
REWRITE_V2 = """Rewrite the customer's LAST message as one standalone question that someone could search a store's
help center with, without seeing the conversation.

Rules:
- Ask only what the last message asks. Do not repeat a question the assistant has already answered.
- If the last message switches to another product, place or payment method, ask about the new one only.
- Take names, numbers and places from the conversation. Never add a detail that nobody mentioned, such as a country.
- If the last message is already a complete question, output it unchanged.
Output only the question.

Conversation:
{history}"""
SPLIT = """The customer message below may contain more than one question. Write each question on its own line,
each one complete on its own. If there is only one question, write it once. Output only the questions.

Message: {message}"""
HYDE = """Write a short passage (3-4 sentences) from an electronics store's help center that would answer this
customer question. If you do not know the store's real policy, write a plausible one.

Question: {question}"""
PROMPTS = {"rewrite": REWRITE, "rewrite2": REWRITE_V2}


class Cache:
    """Every model output, keyed by task and question id. `ask` is None in the replay, so a missing entry is an error."""

    def __init__(self, ask=None) -> None:
        self.data: dict[str, str] = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
        self.ask = ask

    def llm(self, key: str, prompt: str) -> str:
        if key not in self.data:
            if self.ask is None:
                raise KeyError(f"{key} is not in {CACHE_FILE.name}: run python -m lessons.l07_followups.prepare")
            self.data[key] = self.ask(prompt)
        return self.data[key]

    def save(self) -> None:
        RESULTS.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")


def history_text(conversation: Conversation) -> str:
    return "\n".join(f"{t.role}: {t.content}" for t in conversation.turns)


def customer_turns(conversation: Conversation) -> str:
    return " ".join(t.content for t in conversation.turns if t.role == "user")


def all_turns(conversation: Conversation) -> str:
    return " ".join(t.content for t in conversation.turns)


def last_two_customer_turns(conversation: Conversation) -> str:
    return " ".join([t.content for t in conversation.turns if t.role == "user"][-2:])


def reference_rewrites(conversations: list[Conversation]) -> list[str]:
    reference = yaml.safe_load(REFERENCE_FILE.read_text(encoding="utf-8"))
    return [reference[c.id] for c in conversations]


def split_lines(text: str, fallback: str) -> list[str]:
    return [line.strip("-• ").strip() for line in text.splitlines() if line.strip()] or [fallback]


def first_line(text: str, fallback: str) -> str:
    """A rewrite is one question: the first non-empty line (a model sometimes adds a note under it)."""
    return next((line.strip() for line in text.splitlines() if line.strip()), fallback)


def single_message_history(question: Question) -> str:
    return f"user: {question.q}"


# ---------- typos: one or two small slips in ordinary words, the same for every run ----------
_COMMON = set("about after again their there these those which while would could should where when what with from "
              "have that this your they them then than does doing been being because before between other order".split())


def typo(text: str, key: str, slips: int = 1) -> str:
    """`slips` typing mistakes in words of five letters or more (codes and numbers are left alone).

    Each slip is one of: two neighbouring letters swapped, a letter dropped, a letter doubled. The choice is seeded
    by `key`, so the same question always gets the same mistakes.
    """
    rng = random.Random(int(hashlib.sha256(f"{key}|{slips}".encode()).hexdigest()[:12], 16))
    words = [m for m in re.finditer(r"(?<![\w-])[A-Za-z]{5,}(?![\w-])", text) if m.group().lower() not in _COMMON]
    chosen = sorted(rng.sample(words, min(slips, len(words))), key=lambda m: -m.start())
    for match in chosen:
        word = match.group()
        at = rng.randrange(1, len(word) - 2)
        kind = rng.choice(("swap", "drop", "double"))
        if kind == "swap" and word[at] != word[at + 1]:
            changed = word[:at] + word[at + 1] + word[at] + word[at + 2:]
        elif kind == "double":
            changed = word[:at] + word[at] + word[at:]
        else:
            changed = word[:at] + word[at + 1:]
        text = text[:match.start()] + changed + text[match.end():]
    return text
