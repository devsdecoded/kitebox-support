"""The same loop run by the OpenAI Agents SDK, against the same local model and the same tools.

The SDK owns the loop, the message list and the one-result-per-call pairing. You still own
the tools, their error messages, the turn limit and every check on the final reply.

    uv run --with openai-agents python -m lessons.l11_agent_loop.with_sdk
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from agents import (
    Agent,
    MaxTurnsExceeded,
    ModelSettings,
    OpenAIChatCompletionsModel,
    RunContextWrapper,
    Runner,
    function_tool,
    set_tracing_disabled,
)
from openai import AsyncOpenAI

from kitebox.agent.context import ToolContext
from kitebox.agent.prompts import build_system_prompt
from kitebox.agent.tools import execute_tool
from kitebox.config import settings
from kitebox.store.repository import DEFAULT_DB, StoreRepository
from lessons.l11_agent_loop.agent import HAND_OFF
from lessons.l11_agent_loop.runs import CUSTOMER, RETURN_QUESTION


def _run(wrapper: RunContextWrapper[ToolContext], name: str, **arguments: object) -> str:
    return json.dumps(execute_tool(wrapper.context, name, arguments))


@function_tool
def list_my_orders(wrapper: RunContextWrapper[ToolContext]) -> str:
    """List the signed-in customer's orders with their order numbers and items."""
    return _run(wrapper, "list_my_orders")


@function_tool
def get_order(wrapper: RunContextWrapper[ToolContext], order_id: str) -> str:
    """Get one order, including the SKU of every item.

    Args:
        order_id: Order number, like KB-300113.
    """
    return _run(wrapper, "get_order", order_id=order_id)


@function_tool
def check_return_eligibility(wrapper: RunContextWrapper[ToolContext], order_id: str, sku: str,
                             opened: bool, reason: str) -> str:
    """Ask policy whether one item can be returned, with the deadline and fees.

    Args:
        order_id: Order number, like KB-300113.
        sku: SKU of the item, as shown by get_order.
        opened: Whether the item was opened.
        reason: change_of_mind, defective, damaged_in_transit or wrong_item.
    """
    return _run(wrapper, "check_return_eligibility", order_id=order_id, sku=sku, opened=opened, reason=reason)


def build_agent(instructions: str) -> Agent[ToolContext]:
    client = AsyncOpenAI(base_url=settings.openai_base_url, api_key=settings.api_key)
    return Agent[ToolContext](
        name="Kitebox support",
        instructions=instructions,
        model=OpenAIChatCompletionsModel(model=settings.chat_model, openai_client=client),
        model_settings=ModelSettings(temperature=0.6, store=False, extra_body={"reasoning_effort": "none"}),
        tools=[list_my_orders, get_order, check_return_eligibility],
    )


def ask(ctx: ToolContext, agent: Agent[ToolContext], question: str, max_turns: int = 8) -> str:
    try:
        return Runner.run_sync(agent, question, context=ctx, max_turns=max_turns).final_output
    except MaxTurnsExceeded:
        return HAND_OFF


def main() -> None:
    set_tracing_disabled(True)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(shutil.copy(DEFAULT_DB, Path(folder) / "store.db"))
        with closing(sqlite3.connect(copy, check_same_thread=False)) as connection:
            connection.row_factory = sqlite3.Row
            ctx = ToolContext(CUSTOMER, StoreRepository(connection))
            customer = ctx.repo.get_customer(CUSTOMER)
            agent = build_agent(build_system_prompt(customer.name, customer.id, ctx.today))
            print(ask(ctx, agent, RETURN_QUESTION))
            for entry in ctx.ledger:
                print(entry.tool, entry.arguments, "ERROR" if entry.is_error else "ok")
            print("max_turns=1:", ask(ctx, agent, RETURN_QUESTION, max_turns=1))


if __name__ == "__main__":
    main()
