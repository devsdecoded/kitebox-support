"""Exercise 11: write the agent loop. Read README.md first, then make the tests pass."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

HAND_OFF = "I couldn't finish this, so I'm passing your case to a person."
SAME_RESULT_LIMIT = 3


def run_agent(messages: list[dict], model: Callable[[list[dict]], dict], run_tool: Callable[[str, dict], Any],
              max_turns: int = 8) -> tuple[str, str]:
    """Return ``(reason, text)``. ``messages`` grows in place.

    ``model(messages)`` returns an assistant message:
    ``{"role": "assistant", "content": str, "tool_calls": [{"id", "name", "arguments"}]}``
    (``tool_calls`` is missing or empty when the model is replying).

    reason is "answered", "turn_limit" or "no_progress". The last two use HAND_OFF as the text.
    """
    raise NotImplementedError("write the loop")
