"""Worked solution for exercise 11: the agent loop with its guards."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

HAND_OFF = "I couldn't finish this, so I'm passing your case to a person."
SAME_RESULT_LIMIT = 3


def run_agent(messages: list[dict], model: Callable[[list[dict]], dict], run_tool: Callable[[str, dict], Any],
              max_turns: int = 8) -> tuple[str, str]:
    """Return ``(reason, text)``. ``messages`` grows in place."""
    seen: dict[str, int] = {}
    for _ in range(max_turns):
        reply = model(messages)
        messages.append(reply)
        if not reply.get("tool_calls"):
            return "answered", reply["content"]
        repeats = [answer(call, run_tool, messages, seen) for call in reply["tool_calls"]]
        if min(repeats) >= SAME_RESULT_LIMIT:
            return "no_progress", HAND_OFF
    return "turn_limit", HAND_OFF


def answer(call: dict, run_tool: Callable[[str, dict], Any], messages: list[dict],
           seen: dict[str, int]) -> int:
    """Append exactly one result for this call and return how often it has been seen."""
    try:
        result = run_tool(call["name"], call["arguments"])
    except Exception as problem:  # noqa: BLE001 - a crashed tool must still answer its call
        result = {"error": f"{call['name']} failed: {type(problem).__name__}"}
    content = json.dumps(result, sort_keys=True)
    messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})
    key = json.dumps([call["name"], call["arguments"], content], sort_keys=True)
    seen[key] = seen.get(key, 0) + 1
    return seen[key]
