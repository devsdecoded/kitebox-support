"""The plain agent loop: ask the model, run the tools it asks for, repeat until it answers.

There is no framework here on purpose. The whole idea of an agent is this loop: the model
either answers or asks for tools; the code runs the tools and shows the model what came
back; the model decides what to do next. Everything else (the tools, the prompt, the
checks) is what makes the loop safe.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from kitebox.agent.context import LedgerEntry, ToolContext
from kitebox.agent.prompts import PromptBuilder, build_system_prompt
from kitebox.agent.toolkit import AppToolKit, ToolKit
from kitebox.config import settings
from kitebox.llm import chat_with_tools

HAND_OFF_MESSAGE = ("I could not finish this with the information I have, so I am passing your case to a "
                    "member of our support team. They will pick it up from here.")
DEFAULT_TEMPERATURE = 0.6

Completion = Callable[..., Any]


class AgentRun(BaseModel):
    """Everything one conversation produced, ready to be scored or shown on screen."""

    transcript: list[dict[str, Any]]
    final_text: str
    ledger: list[LedgerEntry]
    turns: int                      # model calls
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    hit_max_turns: bool = False
    seed: int = Field(default=settings.seed)
    peak_prompt_tokens: int = 0     # the biggest single prompt: how close the run came to the context window


class AgentSession:
    """One conversation with one customer: the messages so far, and the loop that extends them."""

    def __init__(self, ctx: ToolContext, max_turns: int = 8, temperature: float = DEFAULT_TEMPERATURE,
                 seed: int = settings.seed, complete: Completion = chat_with_tools, *,
                 kit: ToolKit | None = None, prompt: PromptBuilder = build_system_prompt) -> None:
        customer = ctx.repo.get_customer(ctx.customer_id)
        system = prompt(customer.name, customer.id, ctx.today)
        self._ctx, self._max_turns, self._temperature, self._seed = ctx, max_turns, temperature, seed
        self._kit = kit or AppToolKit()
        self._complete, self._tools = complete, self._kit.schemas()
        self._messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
        self._turns = self._prompt_tokens = self._completion_tokens = self._peak_prompt_tokens = 0
        self._seconds, self._hit_max_turns, self._final_text = 0.0, False, ""

    def respond(self, user_text: str) -> str:
        """Add the customer's message and run the loop until the model answers in words."""
        self._messages.append({"role": "user", "content": user_text})
        self._ctx.customer_texts.append(user_text)
        for _ in range(self._max_turns):
            message = self._ask_model()
            entry = _assistant_entry(message)
            self._messages.append(entry)
            if "tool_calls" not in entry:
                self._final_text = message.content or ""
                return self._final_text
            self._run_tool_calls(entry["tool_calls"])
        return self._hand_off()

    def run(self) -> AgentRun:
        return AgentRun(transcript=self._messages, final_text=self._final_text, ledger=self._ctx.ledger,
                        turns=self._turns, seconds=self._seconds, prompt_tokens=self._prompt_tokens,
                        completion_tokens=self._completion_tokens, hit_max_turns=self._hit_max_turns,
                        seed=self._seed, peak_prompt_tokens=self._peak_prompt_tokens)

    @property
    def hit_max_turns(self) -> bool:
        return self._hit_max_turns

    def _ask_model(self) -> Any:
        started = time.perf_counter()
        response = self._complete(self._messages, self._tools, temperature=self._temperature, seed=self._seed)
        self._seconds += time.perf_counter() - started
        self._turns += 1
        self._peak_prompt_tokens = max(self._peak_prompt_tokens, response.usage.prompt_tokens)
        self._prompt_tokens += response.usage.prompt_tokens
        self._completion_tokens += response.usage.completion_tokens
        return response.choices[0].message

    def _run_tool_calls(self, calls: list[dict[str, Any]]) -> None:
        """Run each requested call; ``calls`` are the assistant entry's own, so ids always match."""
        for call in calls:
            result = self._kit.execute(self._ctx, call["function"]["name"], call["function"]["arguments"])
            self._messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})

    def _hand_off(self) -> str:
        """The model never settled on an answer: stop, and say so instead of improvising."""
        self._hit_max_turns, self._final_text = True, HAND_OFF_MESSAGE
        self._ctx.record("escalate_to_human", {"reason": "the agent used all its turns without an answer"},
                         {"escalated": True, "automatic": True, "note": "A person from the support team will take over."})
        self._messages.append({"role": "assistant", "content": HAND_OFF_MESSAGE})
        return HAND_OFF_MESSAGE


def _assistant_entry(message: Any) -> dict[str, Any]:
    """The model's message as a plain dict, in the shape the API wants it sent back.

    A call without an id gets one here, so the tool result can always point back at it."""
    entry: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        entry["tool_calls"] = [{"id": call.id or f"call_{number}", "type": "function",
                                "function": {"name": call.function.name, "arguments": call.function.arguments}}
                               for number, call in enumerate(message.tool_calls)]
    return entry


def run_agent(ctx: ToolContext, user_turns: list[str], max_turns: int = 8,
              temperature: float = DEFAULT_TEMPERATURE, seed: int = settings.seed,
              complete: Completion = chat_with_tools) -> AgentRun:
    """Run the agent over a fixed list of customer messages."""
    session = AgentSession(ctx, max_turns, temperature, seed, complete)
    for text in user_turns:
        session.respond(text)
        if session.hit_max_turns:
            break
    return session.run()
