"""Run the lesson's one question through the loop on a local model and save every message.

Arms:
  main    the app as it is
  bare    every tool error is replaced by the words "Request failed."
  down    the tracking tool is unavailable and says "Try again."
  look    main, with the instruction to look things up before asking the customer
  control the "look" instruction on a question the tools cannot settle (two chargers)
  honest  down, with a delivery check whose result says that nothing was opened
  charger the two-charger question with the original instruction (the "before" for control)
  match   tablet question, with the instruction to ask only when more than one item matches
  match-control  the same instruction on the two-charger question
  told    "look", and an eligibility result that names the customer's other items of the same kind

    python -m lessons.l11_agent_loop.runs main --seeds 20
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any

from kitebox.agent.context import ToolContext
from kitebox.agent.prompts import build_system_prompt
from kitebox.agent.tools import execute_tool, tool_schemas
from kitebox.config import settings
from kitebox.llm import chat_with_tools
from kitebox.store.repository import DEFAULT_DB, StoreRepository
from lessons.l11_agent_loop.agent import Limits, RunTool, run_agent

CUSTOMER = "C-1001"
RETURN_QUESTION = "Can I still return my tablet? I opened it, and I just changed my mind."
TRACKING_QUESTION = "Where is my package for order KB-300113?"
CHARGER_QUESTION = "Can I still return my charger? I opened it, and I just changed my mind."
QUESTIONS = {"main": RETURN_QUESTION, "bare": RETURN_QUESTION, "down": TRACKING_QUESTION,
             "look": RETURN_QUESTION, "control": CHARGER_QUESTION, "honest": TRACKING_QUESTION,
             "charger": CHARGER_QUESTION,
             "match": RETURN_QUESTION, "match-control": CHARGER_QUESTION,
             "told": CHARGER_QUESTION}
ASK_FIRST = ("- If a fact is missing (was the item opened? which item? what is the reason?), ask the customer. "
             "Do not guess it.")
LOOK_FIRST = ("- Before you ask the customer anything, look it up with your tools. Ask only for what the tools "
              "cannot settle, such as which of two matching items they mean. Do not guess.")
MATCH_FIRST = ("- Before you ask the customer anything, look up their orders with your tools and count the items "
               "that match what they said. If exactly one matches, go on with it and do not ask which one. If more "
               "than one matches, name each match and ask which they mean.")
INSTRUCTIONS = {"look": LOOK_FIRST, "control": LOOK_FIRST, "match": MATCH_FIRST, "match-control": MATCH_FIRST,
                "told": LOOK_FIRST}
RESULTS = Path(__file__).resolve().parents[2] / "results" / "l11" / "loop"


def tool_runner(arm: str, ctx: ToolContext) -> RunTool:
    def run(name: str, arguments: str) -> dict[str, Any]:
        if arm in ("down", "honest") and name == "get_tracking":
            return {"error": "Tracking service unavailable. Try again."}
        result = execute_tool(ctx, name, arguments)
        if arm == "honest" and "action" in result:
            return nothing_done(result)
        if arm == "told" and name == "check_return_eligibility" and "eligible" in result:
            return name_the_others(ctx, arguments, result)
        return {"error": "Request failed."} if arm == "bare" and "error" in result else result

    return run


def nothing_done(result: dict[str, Any]) -> dict[str, Any]:
    """The same decision, worded so that it cannot be read as work already carried out."""
    action = result.pop("action")
    return {**result, "recommended_next_step": action, "done": False,
            "note": "Nothing has been opened or filed yet. Only a person can open it: call escalate_to_human."}


def name_the_others(ctx: ToolContext, arguments: str, result: dict[str, Any]) -> dict[str, Any]:
    """Add what the code knows and the model may have passed over: other items of the same category."""
    asked = json.loads(arguments)
    orders = ctx.repo.list_orders_for_customer(ctx.customer_id)
    kind = next(i.category for o in orders for i in o.items if i.sku == asked["sku"])
    others = [{"order_id": o.id, "sku": i.sku, "name": i.name}
              for o in orders for i in o.items if i.category == kind and i.sku != asked["sku"]]
    if not others:
        return result
    return {**result, "customer_also_owns_the_same_kind": others,
            "note": "This result covers one item only. Unless the customer already said which one, ask them."}


def system_prompt(arm: str, name: str, customer_id: str, today: date) -> str:
    prompt = build_system_prompt(name, customer_id, today)
    if arm not in INSTRUCTIONS:
        return prompt
    assert ASK_FIRST in prompt
    return prompt.replace(ASK_FIRST, INSTRUCTIONS[arm])


def one_run(arm: str, seed: int, repo: StoreRepository) -> dict[str, Any]:
    ctx = ToolContext(CUSTOMER, repo)
    customer = repo.get_customer(CUSTOMER)
    messages = [{"role": "system", "content": system_prompt(arm, customer.name, customer.id, ctx.today)},
                {"role": "user", "content": QUESTIONS[arm]}]
    ctx.customer_texts.append(QUESTIONS[arm])
    calls: list[dict[str, Any]] = []

    def model(history: list[dict[str, Any]]) -> Any:
        started = time.perf_counter()
        response = chat_with_tools(history, tool_schemas(), temperature=0.6, seed=seed)
        calls.append({"prompt_tokens": response.usage.prompt_tokens,
                      "completion_tokens": response.usage.completion_tokens,
                      "seconds": round(time.perf_counter() - started, 2)})
        return response.choices[0].message

    outcome = run_agent(messages, model, tool_runner(arm, ctx), Limits(seconds=120))
    return {"arm": arm, "seed": seed, "model": settings.chat_model, "reason": outcome.reason,
            "turns": outcome.turns, "text": outcome.text, "calls": calls, "messages": outcome.messages[1:],
            "ledger": [entry.model_dump() for entry in ctx.ledger]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=sorted(QUESTIONS))
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(shutil.copy(DEFAULT_DB, Path(folder) / "store.db"))  # writes never touch the course data
        with closing(sqlite3.connect(copy)) as connection, open(
                RESULTS / f"{args.arm}.jsonl", "w", encoding="utf-8") as out:
            connection.row_factory = sqlite3.Row
            repo = StoreRepository(connection)
            for seed in range(1, args.seeds + 1):
                row = one_run(args.arm, seed, repo)
                out.write(json.dumps(row, default=str) + "\n")
                out.flush()
                names = [call["function"]["name"] for m in row["messages"] for call in m.get("tool_calls", [])]
                print(f"{args.arm} seed={seed:2} {row['reason']:12} turns={row['turns']} {' > '.join(names)}",
                      flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
