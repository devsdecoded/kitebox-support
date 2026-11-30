"""The simulated customer: scripted replies, chosen by the model, never by keywords.

A task gives the customer a few prepared replies, each tagged with the kind of question it
answers ("asks you to confirm the refund request"). Whether the assistant's message IS such
a question is a language-understanding problem, so the local model decides, with a
structured answer: one of the reply numbers, or "none" when the assistant asked nothing the
customer can answer, which ends the conversation.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Protocol

from kitebox.config import settings
from kitebox.llm import post_with_retry

CHOOSE_PROMPT = """A customer is chatting with a support assistant. The customer has prepared some replies, \
each for one kind of question.

Assistant's latest message:
{assistant_text}

Prepared replies:
{options}

If the assistant's message asks the question that one of the replies answers, choose that reply's number. \
If it asks none of these questions (it only gives information, or asks something else), choose "none".
Reply with JSON only."""

Chooser = Callable[[str, Sequence[str]], int | None]


class ScriptedReply(Protocol):
    when: str   # the question the reply answers, in words
    say: str


def choose_with_model(assistant_text: str, questions: Sequence[str]) -> int | None:
    """Ask the local model which prepared reply (0-based) answers the assistant's message, or None."""
    labels = [str(n) for n in range(1, len(questions) + 1)]
    options = "\n".join(f'{label}. The assistant {when}' for label, when in zip(labels, questions))
    schema = {"type": "object", "properties": {"choice": {"type": "string", "enum": [*labels, "none"]}},
              "required": ["choice"]}
    body = {"model": settings.chat_model, "stream": False, "think": False, "format": schema,
            "messages": [{"role": "user", "content": CHOOSE_PROMPT.format(assistant_text=assistant_text,
                                                                          options=options)}],
            "options": {"temperature": 0, "seed": settings.seed, "num_ctx": 8192, "num_predict": 60}}
    data = post_with_retry(f"{settings.ollama_url}/api/chat", body, timeout=600)
    choice = json.loads(data["message"]["content"])["choice"]
    return None if choice == "none" else int(choice) - 1


class UserSimulator:
    """Answers the assistant's questions from the script; each prepared reply is used at most once."""

    def __init__(self, replies: Sequence[ScriptedReply], choose: Chooser = choose_with_model) -> None:
        self._unused = list(replies)
        self._choose = choose

    def reply_to(self, assistant_text: str) -> str | None:
        """The customer's next message, or None when nothing prepared answers what the assistant said."""
        if not self._unused:
            return None
        index = self._choose(assistant_text, [reply.when for reply in self._unused])
        if index is None or not 0 <= index < len(self._unused):
            return None
        return self._unused.pop(index).say
