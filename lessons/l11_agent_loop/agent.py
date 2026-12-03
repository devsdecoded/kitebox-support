"""Lesson 11: the agent loop in plain Python.

The model never runs anything. It either writes a reply, which ends the loop, or asks for
tools. The code runs each tool, appends one result per request, and asks the model again.
Three guards stop a loop that would not stop by itself: a turn limit, a time budget and a
check for the same call returning the same result again and again.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from time import monotonic
from typing import Any, Literal

from pydantic import BaseModel

HAND_OFF = "I couldn't finish this, so I'm passing your case to a person."

StopReason = Literal["answered", "turn_limit", "out_of_time", "no_progress"]
Message = dict[str, Any]
Model = Callable[[list[Message]], Any]          # returns a reply with .content and .tool_calls
RunTool = Callable[[str, str], dict[str, Any]]  # (name, raw JSON arguments) -> result
Seen = dict[tuple[str, str], int]
log = logging.getLogger(__name__)


class Limits(BaseModel):
    turns: int = 8
    seconds: float = 60
    same_result: int = 3


class Outcome(BaseModel):
    reason: StopReason
    text: str
    turns: int
    messages: list[Message]


def run_agent(messages: list[Message], model: Model, run_tool: RunTool,
              limits: Limits | None = None, clock: Callable[[], float] = monotonic) -> Outcome:
    """Ask the model, run what it asks for, and repeat until it replies or a guard stops it."""
    limits = limits or Limits()
    deadline = clock() + limits.seconds
    seen: Seen = {}
    for turn in range(1, limits.turns + 1):
        if clock() >= deadline:
            return _stop("out_of_time", turn - 1, messages)
        reply = model(messages)
        messages.append(assistant_message(reply))
        if not reply.tool_calls:
            return Outcome(reason="answered", text=reply.content or "", turns=turn, messages=messages)
        repeats = [_answer(call, run_tool, messages, seen) for call in reply.tool_calls]
        if min(repeats) >= limits.same_result:
            return _stop("no_progress", turn, messages)
    return _stop("turn_limit", limits.turns, messages)


def assistant_message(reply: Any) -> Message:
    """The model's reply as a message, exactly as it must be sent back to it."""
    message: Message = {"role": "assistant", "content": reply.content or ""}
    if reply.tool_calls:
        message["tool_calls"] = [
            {"id": call.id, "type": "function",
             "function": {"name": call.function.name, "arguments": call.function.arguments}}
            for call in reply.tool_calls]
    return message


def _answer(call: Any, run_tool: RunTool, messages: list[Message], seen: Seen) -> int:
    """Run one requested call, append its result under the same id, and count identical repeats."""
    try:
        result = run_tool(call.function.name, call.function.arguments)
    except Exception as problem:  # a crashed tool must still answer its call
        log.exception("tool %s failed", call.function.name)
        result = {"error": f"{call.function.name} failed: {type(problem).__name__}"}
    content = json.dumps(result, sort_keys=True)
    messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
    key = (f"{call.function.name} {_canonical(call.function.arguments)}", content)
    seen[key] = seen.get(key, 0) + 1
    return seen[key]


def _canonical(arguments: str) -> str:
    """The same arguments in a different order or spacing count as the same call."""
    try:
        return json.dumps(json.loads(arguments or "{}"), sort_keys=True)
    except json.JSONDecodeError:
        return arguments


def _stop(reason: StopReason, turns: int, messages: list[Message]) -> Outcome:
    messages.append({"role": "assistant", "content": HAND_OFF})
    return Outcome(reason=reason, text=HAND_OFF, turns=turns, messages=messages)
